"""Who looks after a customer, and what happens when that changes.

One rule, used everywhere a customer's MR changes (handover, Customers,
Import & mapping, the Tally import, undo / reversal):

* The customer has one current MR, or none: "Office (no MR)".
* Bills still to be collected belong to the customer's current MR.
* Fully paid bills stay with the MR they were under, so past months in MR
  performance don't move to someone else.
* Bills that never had an MR go to whoever takes the customer.
* "All bills" (an explicit choice) moves the paid ones too, e.g. to correct
  a customer that was under the wrong MR.

An MR who leaves keeps the account (their name stays on old bills and
collections) but can't sign in: users.left_at.
"""
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from . import models
from .month_clear import OPEN, _all_paid, _key, _month_invoices, _now_utc, _today

MR = models.RoleEnum.MR.value
ADMIN = models.RoleEnum.ADMIN.value
CHUNK = 500  # ids per query


def check_mr(db: Session, mr_id: int | None, status: int = 422, message: str = "mr_id must refer to an MR"):
    """The MR a customer is being given to (None = office). Must be an MR
    who still works here."""
    if mr_id is None:
        return None
    mr = db.get(models.User, mr_id)
    if not mr or mr.role != MR:
        raise HTTPException(status, message)
    if mr.left_at is not None:
        raise HTTPException(status, f"{mr.name} has left. Choose another MR.")
    return mr


def owner_of(invoice: models.Invoice, customer: models.Customer | None) -> int | None:
    """The MR a bill belongs to under the rule above."""
    if customer is None:
        return invoice.mr_id
    if invoice.mr_id is None or (invoice.pending_amount or 0) > OPEN:
        return customer.mr_id
    return invoice.mr_id


def reopened_to_current_mr(db: Session, invoices) -> None:
    """A paid bill that is open again (undo, reversal, bounced cheque) goes
    to the customer's current MR: the old one can no longer collect it."""
    for invoice in invoices:
        customer = invoice.customer
        if customer is None or invoice.mr_id is None or (invoice.pending_amount or 0) <= OPEN:
            continue
        if customer.mr_id is None:
            holder = db.get(models.User, invoice.mr_id)
            if holder is not None and holder.left_at is None:
                continue
        invoice.mr_id = customer.mr_id


def _chunks(ids):
    ids = list(ids)
    for start in range(0, len(ids), CHUNK):
        yield ids[start:start + CHUNK]


def _month_of(day):
    return (day.year, day.month) if day else None


def move_customers(db: Session, customer_ids, to_mr_id: int | None, all_bills: bool = False, from_leaver_id: int | None = None) -> dict:
    """Give these customers (and their bills, by the rule) to an MR, or to
    the office (None). from_leaver_id: also bills to collect still under an MR
    who is leaving, whatever customer they are on. Not committed here."""
    moved_customers, bills = 0, []
    for ids in _chunks(customer_ids):
        moved_customers += (
            db.query(models.Customer).filter(models.Customer.id.in_(ids), models.Customer.mr_id.is_distinct_from(to_mr_id))
            .update({models.Customer.mr_id: to_mr_id}, synchronize_session="fetch")
        )
        query = db.query(models.Invoice).filter(
            models.Invoice.customer_id.in_(ids), models.Invoice.mr_id.is_distinct_from(to_mr_id))
        if not all_bills:
            query = query.filter(or_(models.Invoice.mr_id.is_(None), models.Invoice.pending_amount > OPEN))
        bills += [(invoice, to_mr_id) for invoice in query.all()]
    if from_leaver_id is not None:
        seen = {invoice.id for invoice, _ in bills}
        strays = db.query(models.Invoice).filter(models.Invoice.mr_id == from_leaver_id, models.Invoice.pending_amount > OPEN).all()
        for invoice in strays:
            if invoice.id not in seen:
                current = invoice.customer.mr_id if invoice.customer else None
                bills.append((invoice, current if current not in (None, from_leaver_id) else to_mr_id))

    # Trophies are earned by collecting. A month must not turn "cleared"
    # just because its open bills went to someone else, or paid ones arrived.
    today = _today()
    touched = {(mr, _month_of(invoice.invoice_date)) for invoice, to in bills for mr in (invoice.mr_id, to)}
    touched = {(mr, month) for mr, month in touched if mr and month and month < (today.year, today.month)}
    cleared_before = {(mr, month) for mr, month in touched if _all_paid(_month_invoices(db, mr, *month))}

    for invoice, to in bills:
        invoice.mr_id = to
    db.flush()

    now = _now_utc()
    for mr, month in touched - cleared_before:
        rows = _month_invoices(db, mr, *month)
        if _all_paid(rows) and not db.query(models.MonthClearance.id).filter_by(user_id=mr, month=_key(*month)).first():
            db.add(models.MonthClearance(user_id=mr, month=_key(*month), on_time=False, invoice_count=len(rows),
                                         cleared_at=now, undone_at=now, shown_at=now, notified_at=now))
    open_bills = [invoice for invoice, _ in bills if (invoice.pending_amount or 0) > OPEN]
    return {
        "customers": moved_customers,
        "bills": len(bills),
        "open_bills": len(open_bills),
        "open_amount": round(sum(invoice.pending_amount for invoice in open_bills), 2),
    }


def customers_under(db: Session, mr_id: int | None) -> list[int]:
    condition = models.Customer.mr_id.is_(None) if mr_id is None else models.Customer.mr_id == mr_id
    return [cid for (cid,) in db.query(models.Customer.id).filter(condition).all()]


def preview(db: Session, customer_condition) -> dict:
    """What a handover would move, before anything changes."""
    customers = db.query(func.count(models.Customer.id)).filter(customer_condition).scalar()
    bills = db.query(models.Invoice).join(models.Customer, models.Customer.id == models.Invoice.customer_id).filter(customer_condition)
    open_count, open_amount = bills.filter(models.Invoice.pending_amount > OPEN).with_entities(
        func.count(models.Invoice.id), func.coalesce(func.sum(models.Invoice.pending_amount), 0)).one()
    return {"customers": customers, "open_bills": open_count, "open_amount": round(float(open_amount or 0), 2), "bills": bills.count()}


def close_account(db: Session, user: models.User) -> None:
    """Signed out on every device at once, and no more phone alerts."""
    now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
    user.left_at = now
    user.tokens_valid_after = now
    db.query(models.PushSubscription).filter(models.PushSubscription.user_id == user.id).delete(synchronize_session=False)


def other_working_admins(db: Session, user_id: int) -> int:
    return db.query(models.User).filter(
        models.User.role == ADMIN, models.User.id != user_id, models.User.left_at.is_(None)).count()
