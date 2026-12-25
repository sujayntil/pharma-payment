"""An MR leaves, customers change hands, someone comes back (Admin only)."""
from typing import List, Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import models, schemas
from ..audit import user_snapshot, write_audit
from ..database import get_db
from ..deps import require_admin
from ..handover import MR, check_mr, close_account, customers_under, move_customers, other_working_admins, preview
from ..push import send_user_notification
from ..security import hash_password, password_problem

router = APIRouter(prefix="/admin", tags=["handover"])


class Handover(BaseModel):
    to_mr_id: Optional[int] = None  # None = keep with the office (no MR)
    bills: Literal["open", "all"] = "open"


class CustomerHandover(Handover):
    # Either everyone under one MR (0 = office) or these customers.
    from_mr_id: Optional[int] = None
    customer_ids: Optional[List[int]] = Field(default=None, max_length=1000)


class BringBack(BaseModel):
    password: str


def _tell_new_mr(tasks: BackgroundTasks, mr, moved: dict, from_name: str):
    if mr is None or not moved["customers"]:
        return
    count = moved["customers"]
    body = f"{moved['open_bills']} pending bill{'' if moved['open_bills'] == 1 else 's'} · ₹{moved['open_amount']:,.0f} to collect" if moved["open_bills"] else "Nothing pending on them"
    tasks.add_task(send_user_notification, mr.id, {
        "title": f"{count} customer{'' if count == 1 else 's'} handed over from {from_name}",
        "body": body, "url": "/#/mr/customers", "tag": f"handover-{mr.id}",
    }, 24 * 3600)


@router.get("/handover")
def handover_preview(
    from_mr_id: int = Query(ge=0), db: Session = Depends(get_db), user: models.User = Depends(require_admin),
):
    """Customers and bills under one MR (0 = office), for the confirm box."""
    return preview(db, models.Customer.mr_id.is_(None) if from_mr_id == 0 else models.Customer.mr_id == from_mr_id)


@router.post("/handover")
def hand_over(
    payload: CustomerHandover, tasks: BackgroundTasks,
    db: Session = Depends(get_db), user: models.User = Depends(require_admin),
):
    if (payload.from_mr_id is None) == (not payload.customer_ids):
        raise HTTPException(422, "Give from_mr_id or customer_ids")
    to = check_mr(db, payload.to_mr_id)
    if payload.customer_ids:
        ids = list(dict.fromkeys(payload.customer_ids))
        rows = db.query(models.Customer.id, models.Customer.mr_id).filter(models.Customer.id.in_(ids)).all()
        if len(rows) != len(ids):
            raise HTTPException(404, "Some of these customers no longer exist. Refresh and try again.")
        sources = {mr_id for _, mr_id in rows}
        source_id = sources.pop() if len(sources) == 1 else None
        from_name = "several MRs" if sources else None
    else:
        source_id = payload.from_mr_id or None
        if source_id is not None and source_id == payload.to_mr_id:
            raise HTTPException(422, "Choose a different MR")
        ids, from_name = customers_under(db, source_id), None
    if not from_name:
        source = db.get(models.User, source_id) if source_id else None
        from_name = source.name if source else "Office"
    moved = move_customers(db, ids, to.id if to else None, payload.bills == "all")
    write_audit(db, "customers_handed_over", user, new={
        "from": from_name, "to": to.name if to else "Office", **moved, "all_bills": payload.bills == "all", "customer_ids": ids})
    db.commit()
    _tell_new_mr(tasks, to, moved, from_name)
    return {**moved, "to": to.name if to else None}


@router.post("/users/{user_id}/leave", response_model=dict)
def mark_as_left(
    user_id: int, payload: Handover, tasks: BackgroundTasks,
    db: Session = Depends(get_db), user: models.User = Depends(require_admin),
):
    """Close the account and hand over the customers, all or nothing."""
    target = db.query(models.User).filter(models.User.id == user_id).with_for_update().first()
    if not target:
        raise HTTPException(404, "User not found")
    if target.id == user.id:
        raise HTTPException(400, "You can't mark yourself as left")
    if target.left_at is not None:
        raise HTTPException(409, f"{target.name} is already marked as left")
    if target.role != MR and other_working_admins(db, target.id) == 0:
        raise HTTPException(400, "Can't close the only remaining Admin")
    if payload.to_mr_id == target.id:
        raise HTTPException(422, "Choose a different MR")
    to = check_mr(db, payload.to_mr_id)
    before = user_snapshot(target)
    close_account(db, target)
    moved = {"customers": 0, "bills": 0, "open_bills": 0, "open_amount": 0}
    ids = []
    if target.role == MR:
        ids = customers_under(db, target.id)
        moved = move_customers(db, ids, to.id if to else None, payload.bills == "all", from_leaver_id=target.id)
    write_audit(db, "user_left", user, old=before, new={
        **before, "to": to.name if to else "Office", **moved, "all_bills": payload.bills == "all", "customer_ids": ids})
    db.commit()
    _tell_new_mr(tasks, to, moved, target.name)
    return {**moved, "to": to.name if to else None}


@router.post("/users/{user_id}/bring-back", response_model=schemas.UserOut)
def bring_back(
    user_id: int, payload: BringBack, db: Session = Depends(get_db), user: models.User = Depends(require_admin),
):
    """Opens the account again with a new password. Customers don't move back."""
    target = db.query(models.User).filter(models.User.id == user_id).with_for_update().first()
    if not target:
        raise HTTPException(404, "User not found")
    if target.left_at is None:
        raise HTTPException(409, f"{target.name} is already active")
    problem = password_problem(payload.password, target.employee_code)
    if problem:
        raise HTTPException(400, problem)
    target.password_hash = hash_password(payload.password)
    target.left_at = None
    write_audit(db, "user_returned", user, new=user_snapshot(target))
    db.commit()
    db.refresh(target)
    return target
