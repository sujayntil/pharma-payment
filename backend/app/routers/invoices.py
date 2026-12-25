import os
import uuid
from datetime import date, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from .. import models, schemas
from ..collection_info import RECORDER_ID, last_collection_fields, latest_collections, payment_row, reversed_invoice_ids
from ..ai.extractor import extract_invoice_from_image  # noqa: F401  (used by the disabled extract route)
from ..invoice_history import build_invoice_history
from ..audit import invoice_snapshot, write_audit
from ..credit import credit_days, days_past_credit, due_filter_condition
from ..customer_groups import invoice_type_filter
from ..insights import today_ist
from ..database import get_db
from ..excel_export import EXPORT_MAX_ROWS, to_ist
from ..reports import Col, Report, Sheet, check_format, describe, file_name, report_response
from ..deps import get_current_user, require_admin
from ..handover import reopened_to_current_mr
from ..utils import INVOICE_STATUSES, clean_search, clean_status, compute_status, page_result, query_page

router = APIRouter(prefix="/invoices", tags=["invoices"])

UPLOAD_DIR = os.getenv("UPLOAD_DIR", "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)


def _to_out(invoice: models.Invoice, latest: dict | None = None) -> schemas.InvoiceOut:
    out = schemas.InvoiceOut.model_validate(invoice)
    out.mr_name = invoice.mr.name if invoice.mr else None
    out.customer_name = invoice.customer.name if invoice.customer else None
    if invoice.customer:
        out.customer_phone = invoice.customer.phone
        out.customer_alternate_phone = invoice.customer.alternate_phone
        out.customer_whatsapp_on = invoice.customer.whatsapp_on
        out.customer_type = invoice.customer.type
    for key, value in last_collection_fields(latest).items():
        setattr(out, key, value)
    return out


def _to_out_many(db: Session, invoices) -> list[schemas.InvoiceOut]:
    latest = latest_collections(db, [invoice.id for invoice in invoices])
    return [_to_out(invoice, latest.get(invoice.id)) for invoice in invoices]


# Disabled: "Add Invoice" (MR upload/extract + save) is removed everywhere.
# Re-enable if needed: uncomment both routes below and the "Upload Invoice"
# tab/button in vite-project/src/pages/mr/MrLayout.jsx and MrDashboard.jsx.
# @router.post("/extract", response_model=schemas.ExtractResult)
# async def extract_invoice(
#     file: UploadFile = File(...), user: models.User = Depends(get_current_user)
# ):
#     """MR uploads a photo of the invoice; this runs AI extraction and returns
#     a draft for the MR to review. Nothing is saved to the invoices table yet."""
#     content = await file.read()
#     filename = f"{uuid.uuid4().hex}_{file.filename or 'invoice.jpg'}"
#     path = os.path.join(UPLOAD_DIR, filename)
#     with open(path, "wb") as f:
#         f.write(content)
#
#     result = await extract_invoice_from_image(content, file.content_type or "image/jpeg")
#     result["image_path"] = path
#     return result
#
#
# @router.post("", response_model=schemas.InvoiceOut)
# def create_invoice(
#     payload: schemas.InvoiceCreate,
#     db: Session = Depends(get_db),
#     user: models.User = Depends(get_current_user),
# ):
#     """Confirm & save a reviewed invoice. Looks up (or creates) the customer
#     by name, computes status/pending from total vs paid, and records the
#     initial payment if any amount was already paid."""
#     existing = (
#         db.query(models.Invoice)
#         .filter(models.Invoice.invoice_number.ilike(payload.invoice_number.strip()))
#         .first()
#     )
#     if existing:
#         if existing.external_key:
#             raise HTTPException(
#                 409,
#                 f"Invoice number '{payload.invoice_number}' is already present from the Tally import. "
#                 "Record collections against that invoice instead of entering it again.",
#             )
#         if not payload.confirm_duplicate:
#             other_mr = existing.mr.name if existing.mr else "someone"
#             other_customer = existing.customer.name if existing.customer else "a customer"
#             raise HTTPException(
#                 409,
#                 f"Invoice number '{payload.invoice_number}' was already entered by "
#                 f"{other_mr} for {other_customer} (₹{existing.total_amount}). "
#                 "Submit again to confirm this is intentional (e.g. a legitimately reused "
#                 "number), or change the invoice number if it was a mistake.",
#             )
#
#     customer = (
#         db.query(models.Customer)
#         .filter(models.Customer.name.ilike(payload.customer_name.strip()))
#         .first()
#     )
#     if not customer:
#         customer = models.Customer(
#             name=payload.customer_name.strip(), type=payload.customer_type
#         )
#         db.add(customer)
#         db.commit()
#         db.refresh(customer)
#
#     status_, pending = compute_status(payload.total_amount, payload.paid_amount)
#
#     invoice = models.Invoice(
#         invoice_number=payload.invoice_number,
#         invoice_date=payload.invoice_date,
#         customer_id=customer.id,
#         mr_id=user.id,
#         total_amount=payload.total_amount,
#         paid_amount=payload.paid_amount,
#         pending_amount=pending,
#         status=status_,
#         payment_mode=payload.payment_mode,
#         remarks=payload.remarks,
#         image_path=payload.image_path,
#         ai_confidence=payload.ai_confidence,
#     )
#     db.add(invoice)
#     db.commit()
#     db.refresh(invoice)
#
#     for item in payload.items or []:
#         db.add(models.InvoiceItem(invoice_id=invoice.id, **item.model_dump()))
#
#     if payload.paid_amount and payload.paid_amount > 0:
#         db.add(
#             models.Payment(
#                 invoice_id=invoice.id,
#                 amount=payload.paid_amount,
#                 mode=payload.payment_mode,
#                 collected_by=user.id,
#             )
#         )
#     db.commit()
#     db.refresh(invoice)
#
#     return _to_out(invoice)


@router.get("/first-date")
def first_invoice_date(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    """Earliest invoice date: the date lists show months from here on."""
    return {"first_invoice_date": db.query(func.min(models.Invoice.invoice_date)).scalar()}


@router.get("/mine")
def my_invoices(
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    status: Optional[str] = None,
    search: Optional[str] = None,
    limit: Optional[int] = None,
    offset: Optional[int] = None,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "date_from must be on or before date_to")
    if status and status.upper() not in {"PAID", "PARTIAL", "UNPAID"}:
        raise HTTPException(422, "status must be PAID, PARTIAL, or UNPAID")
    search = clean_search(search)
    q = db.query(models.Invoice).filter(models.Invoice.mr_id == user.id)
    if date_from:
        q = q.filter(models.Invoice.invoice_date >= date_from)
    if date_to:
        q = q.filter(models.Invoice.invoice_date <= date_to)
    if status:
        q = q.filter(models.Invoice.status == status.upper())
    if search and search.strip():
        term = f"%{search.strip()}%"
        q = q.outerjoin(models.Customer, models.Customer.id == models.Invoice.customer_id).filter(
            or_(
                models.Invoice.invoice_number.ilike(term),
                models.Customer.name.ilike(term),
                models.Invoice.payment_mode.ilike(term),
            )
        )
    q = q.order_by(models.Invoice.invoice_date.desc(), models.Invoice.id.desc())
    paged, total, page_size, page_offset = query_page(q, limit, offset, search)
    items = _to_out_many(db, paged)
    if limit is None and offset is None and search is None:
        return items
    return page_result(items, total, page_size, page_offset)


@router.get("")
def list_invoices(
    mr_id: Optional[int] = None,
    status: Optional[str] = None,
    customer_id: Optional[int] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    search: Optional[str] = None,
    limit: Optional[int] = None,
    offset: Optional[int] = None,
    # Additive, all optional (calls without them behave exactly as before):
    pending_only: bool = False,          # "Pending" tab: invoices with a balance
    sort_order: Optional[str] = None,    # newest (default) | oldest | amount
    customer_type: Optional[str] = None,  # Distributor / Chemist / Doctor / Hospital / Other
    due: Optional[str] = None,            # overdue | notdue (past / within the credit period)
    overdue_days: Optional[int] = None,   # with due=overdue: more than this many days past due
    db: Session = Depends(get_db),
    user: models.User = Depends(require_admin),
):
    q, search = _admin_invoice_query(
        db, mr_id, status, customer_id, date_from, date_to, search, pending_only, sort_order, customer_type, due, overdue_days
    )
    # Pending total for exactly this filtered set (paged responses only).
    filtered_outstanding = q.with_entities(
        func.coalesce(func.sum(models.Invoice.pending_amount), 0)
    ).order_by(None).scalar()
    q = _order_invoices(q, sort_order)
    paged, total, page_size, page_offset = query_page(q, limit, offset, search)
    items = _to_out_many(db, paged)
    if limit is None and offset is None and search is None:
        return items
    return {**page_result(items, total, page_size, page_offset), "filtered_outstanding": filtered_outstanding}


def _admin_invoice_query(db, mr_id, status, customer_id, date_from, date_to, search, pending_only, sort_order, customer_type=None,
                         due=None, overdue_days=None):
    """Validates the Admin invoice filters and returns (unordered query,
    cleaned search). One builder for the list and the Excel export, so both
    always cover exactly the same rows."""
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "date_from must be on or before date_to")
    try:
        status = clean_status(status, INVOICE_STATUSES | {"REVERSED"})
    except ValueError:
        raise HTTPException(422, "status must be PAID, PARTIAL, UNPAID, or REVERSED")
    if sort_order not in (None, "", "newest", "oldest", "amount"):
        raise HTTPException(422, "sort_order must be newest, oldest, or amount")
    search = clean_search(search)
    q = db.query(models.Invoice)
    if mr_id == 0:
        q = q.filter(models.Invoice.mr_id.is_(None))  # "Unassigned" in the MR filter
    elif mr_id:
        q = q.filter(models.Invoice.mr_id == mr_id)
    if pending_only:
        q = q.filter(models.Invoice.pending_amount > 0)
    if status == "REVERSED":
        q = q.filter(models.Invoice.id.in_(reversed_invoice_ids()))
    elif status:
        q = q.filter(models.Invoice.status == status.upper())
    if customer_id:
        q = q.filter(models.Invoice.customer_id == customer_id)
    if customer_type and customer_type.strip():
        q = q.filter(invoice_type_filter(db, customer_type))
    q = apply_due_filter(q, due, overdue_days)
    if date_from:
        q = q.filter(models.Invoice.invoice_date >= date_from)
    if date_to:
        q = q.filter(models.Invoice.invoice_date <= date_to)
    if search and search.strip():
        term = f"%{search.strip()}%"
        q = q.outerjoin(models.Customer, models.Customer.id == models.Invoice.customer_id).outerjoin(
            models.User, models.User.id == models.Invoice.mr_id
        ).filter(
            or_(
                models.Invoice.invoice_number.ilike(term),
                models.Customer.name.ilike(term),
                models.User.name.ilike(term),
                models.Invoice.payment_mode.ilike(term),
            )
        )
    return q, search


def _order_invoices(q, sort_order):
    if sort_order == "oldest":
        return q.order_by(models.Invoice.invoice_date.asc().nullslast(), models.Invoice.id.asc())
    if sort_order == "amount":
        return q.order_by(models.Invoice.pending_amount.desc(), models.Invoice.id.desc())
    return q.order_by(models.Invoice.invoice_date.desc(), models.Invoice.id.desc())


@router.get("/export")
def export_invoices(
    request: Request,
    mr_id: Optional[int] = None,
    status: Optional[str] = None,
    customer_id: Optional[int] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    search: Optional[str] = None,
    pending_only: bool = False,
    sort_order: Optional[str] = None,
    customer_type: Optional[str] = None,
    due: Optional[str] = None,
    overdue_days: Optional[int] = None,
    fmt: str = Query("xlsx", alias="format"),
    db: Session = Depends(get_db),
    user: models.User = Depends(require_admin),
):
    """Admin-only Excel or PDF download of the invoice list with the same filters,
    search and sort as GET /invoices (all matching rows, not just one page)."""
    fmt = check_format(fmt)
    q, _search = _admin_invoice_query(
        db, mr_id, status, customer_id, date_from, date_to, search, pending_only, sort_order, customer_type, due, overdue_days
    )
    total = q.order_by(None).count()
    today = today_ist()
    if total > EXPORT_MAX_ROWS:
        raise HTTPException(
            413, f"{total} invoices match. Narrow the filters to {EXPORT_MAX_ROWS} or fewer to export."
        )
    invoices = (
        _order_invoices(q, sort_order)
        .options(joinedload(models.Invoice.customer), joinedload(models.Invoice.mr))
        .all()
    )
    latest: dict = {}
    ids = [invoice.id for invoice in invoices]
    for start in range(0, len(ids), 500):
        latest.update(latest_collections(db, ids[start:start + 500]))

    def rows():
        for invoice in invoices:
            last = latest.get(invoice.id) or {}
            recorder = last.get("recorded_by")
            if recorder and last.get("recorded_by_admin"):
                recorder = f"Admin - {recorder}"
            yield [
                invoice.invoice_number,
                invoice.invoice_date,
                invoice.customer.name if invoice.customer else None,
                invoice.mr.name if invoice.mr else "Unassigned",
                invoice.customer.type if invoice.customer else None,
                float(invoice.total_amount or 0),
                float(invoice.paid_amount or 0),
                float(invoice.pending_amount or 0),
                _STATUS_WORDS.get(invoice.status, invoice.status),
                *_due_cells(invoice, today),
                "Yes" if last.get("is_reversal") else "",
                recorder,
                to_ist(last["payment_date"]) if last.get("payment_date") else None,
            ]

    # Audit log: who downloaded which data (the filters they used).
    write_audit(db, "invoices_exported", user, new={"rows": len(ids), "format": fmt, "filters": dict(request.query_params)})
    db.commit()
    filters = describe(db, date_from=date_from, date_to=date_to, date_word="Invoice date", mr_id=mr_id, customer_id=customer_id,
                       customer_type=customer_type, status=status, search=search, due=due, overdue_days=overdue_days,
                       more=["Unpaid & part paid only"] if pending_only else [])
    if fmt == "pdf":
        # PDF: the columns a reader needs on paper.
        columns = [Col("Invoice", width=12), Col("Date", "date", 12), Col("Customer", width=27), Col("MR", width=10), Col("Type", width=10),
                   Col("Bill", "money", 12, True), Col("Collected", "money", 12, True), Col("Pending", "money", 12, True),
                   Col("Status", width=10), Col("Due date", "date", 13), Col("Days overdue", "int", 9)]
        data = [r[:11] for r in rows()]
    else:
        columns = [Col("Invoice", width=16), Col("Invoice date", "date", 14), Col("Customer", width=32), Col("MR", width=20), Col("Customer type", width=14),
                   Col("Bill", "money", 15, True), Col("Collected", "money", 15, True), Col("Pending", "money", 15, True),
                   Col("Status", width=12), Col("Due date", "date", 14), Col("Days overdue", "int", 13),
                   Col("Last entry reversed", width=18), Col("Last recorded by", width=24), Col("Last recorded at", "datetime", 20)]
        data = list(rows())
    report = Report("Invoices", filters, user.name, [Sheet("Invoices", columns, data)])
    return report_response(report, file_name("Invoices", *filters[:3], ext=fmt), fmt)


_STATUS_WORDS = {"PAID": "Paid", "PARTIAL": "Part paid", "UNPAID": "Unpaid"}


def apply_due_filter(q, due, overdue_days):
    """The Overdue filter (Invoices, MR Invoices, ledgers): 422 on bad input."""
    try:
        condition = due_filter_condition((due or "").strip().lower() or None, overdue_days, today_ist())
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return q if condition is None else q.filter(condition)


def _due_cells(invoice, today):
    """Due date and days overdue for the Excel (blank when paid or no date)."""
    if not invoice.invoice_date:
        return [None, None]
    ctype = invoice.customer.type if invoice.customer else None
    due_on = invoice.invoice_date + timedelta(days=credit_days(ctype))
    late = days_past_credit(invoice.invoice_date, ctype, today)
    return [due_on, late if (invoice.pending_amount or 0) > 0.009 and late is not None and late >= 0 else None]


def _is_theirs(invoice: models.Invoice, user: models.User) -> bool:
    """Their own bill, or an older one of a customer they look after now
    (the ledger lists it, so it opens too; read-only)."""
    return invoice.mr_id == user.id or (invoice.customer is not None and invoice.customer.mr_id == user.id)


@router.get("/{invoice_id}", response_model=schemas.InvoiceOut)
def get_invoice(
    invoice_id: int,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    invoice = db.query(models.Invoice).filter(models.Invoice.id == invoice_id).first()
    if not invoice:
        raise HTTPException(404, "Invoice not found")
    if user.role == models.RoleEnum.MR.value and not _is_theirs(invoice, user):
        raise HTTPException(403, "You can only view your own invoices")
    return _to_out(invoice)


@router.get("/{invoice_id}/payments")
def invoice_payments(
    invoice_id: int,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    """Full collection history for one invoice, newest first, including
    who recorded each entry (MR or Admin) and any reversals."""
    invoice = db.query(models.Invoice).filter(models.Invoice.id == invoice_id).first()
    if not invoice:
        raise HTTPException(404, "Invoice not found")
    if user.role == models.RoleEnum.MR.value and not _is_theirs(invoice, user):
        raise HTTPException(403, "You can only view your own invoices")
    rows = (
        db.query(models.Payment, models.User)
        .outerjoin(models.User, models.User.id == RECORDER_ID)
        .filter(models.Payment.invoice_id == invoice.id)
        .order_by(models.Payment.payment_date.desc(), models.Payment.id.desc())
        .all()
    )
    return {
        "invoice": _to_out(invoice),
        "payments": [payment_row(payment, collector) for payment, collector in rows],
    }


@router.get("/{invoice_id}/history")
def invoice_history(
    invoice_id: int,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    """Full, oldest-first timeline for one invoice: created, every collection
    (MR or Admin), every reversal and any later collections. Built from the
    payments ledger plus the invoice_events log, so invoices from before the
    log existed still get a complete timeline. MRs only see their own."""
    invoice = db.query(models.Invoice).filter(models.Invoice.id == invoice_id).first()
    if not invoice:
        raise HTTPException(404, "Invoice not found")
    if user.role == models.RoleEnum.MR.value and not _is_theirs(invoice, user):
        raise HTTPException(403, "You can only view your own invoices")
    return build_invoice_history(db, invoice)


@router.put("/{invoice_id}", response_model=schemas.InvoiceOut)
def update_invoice(
    invoice_id: int,
    payload: schemas.InvoiceUpdate,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    """Correct header-level details on an invoice. An MR can only edit their
    own invoices; Admin can edit any. paid_amount isn't editable here --
    that flows through POST /payments so the collection history stays
    trustworthy -- but changing total_amount still recomputes status/pending
    against whatever's already been paid."""
    invoice = db.query(models.Invoice).filter(models.Invoice.id == invoice_id).first()
    if not invoice:
        raise HTTPException(404, "Invoice not found")
    # Disabled for MR: re-enable if needed (MRs could edit their own invoices).
    # if user.role == models.RoleEnum.MR.value and invoice.mr_id != user.id:
    #     raise HTTPException(403, "You can only edit your own invoices")
    if user.role == models.RoleEnum.MR.value:
        raise HTTPException(403, "Only an Admin can edit invoices")

    before = invoice_snapshot(invoice)
    data = payload.model_dump(exclude_unset=True)

    if "customer_name" in data:
        new_name = (data.pop("customer_name") or "").strip()
        new_type = data.pop("customer_type", None)
        if new_name:
            customer = (
                db.query(models.Customer)
                .filter(models.Customer.name.ilike(new_name))
                .first()
            )
            if not customer:
                customer = models.Customer(name=new_name, type=new_type)
                db.add(customer)
                db.commit()
                db.refresh(customer)
            invoice.customer_id = customer.id
    else:
        data.pop("customer_type", None)

    if "invoice_number" in data:
        invoice_number = data["invoice_number"].strip()
        duplicate = db.query(models.Invoice).filter(
            models.Invoice.id != invoice.id,
            models.Invoice.invoice_number.ilike(invoice_number),
        ).first()
        if duplicate:
            raise HTTPException(409, f"Invoice number '{invoice_number}' already exists")
        invoice.invoice_number = invoice_number
    if "invoice_date" in data:
        invoice.invoice_date = data["invoice_date"]
    if "payment_mode" in data:
        invoice.payment_mode = data["payment_mode"]
    if "remarks" in data:
        invoice.remarks = data["remarks"]
    if "total_amount" in data and data["total_amount"] is not None:
        invoice.total_amount = data["total_amount"]
        status_, pending = compute_status(invoice.total_amount, invoice.paid_amount)
        invoice.status = status_
        invoice.pending_amount = pending

    # Another customer, or money to collect again: the bill follows the MR.
    customer = db.get(models.Customer, invoice.customer_id) if invoice.customer_id else None
    if invoice.customer_id != before["customer_id"]:
        invoice.mr_id = customer.mr_id if customer else None
    elif "total_amount" in data:
        reopened_to_current_mr(db, [invoice])
    db.flush()
    write_audit(db, "invoice_updated", user, old=before, new=invoice_snapshot(invoice))
    db.commit()
    db.refresh(invoice)
    return _to_out(invoice)


def _delete_reason(invoices, reason):
    """A reason is required when money was collected on any of them (that
    money drops out of the totals); otherwise it is optional."""
    reason = (reason or "").strip() or None
    collected = round(sum(max(i.paid_amount or 0, 0) for i in invoices), 2)
    if collected > 0 and not reason:
        raise HTTPException(422, f"Give a reason: ₹{collected:,.0f} has been collected on {'this invoice' if len(invoices) == 1 else 'these invoices'}.")
    return reason


@router.post("/bulk-delete", status_code=204)
def delete_invoices(
    payload: schemas.BulkDelete,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_admin),
):
    """Admin multi-delete (up to 20): all or nothing. Each invoice and its
    payment history is copied to the audit log first, as for one delete."""
    ids = list(dict.fromkeys(payload.ids))
    invoices = db.query(models.Invoice).filter(models.Invoice.id.in_(ids)).all()
    if len(invoices) != len(ids):
        raise HTTPException(404, "Some of these invoices no longer exist. Refresh and try again.")
    reason = _delete_reason(invoices, payload.reason)
    bulk_id = str(uuid.uuid4())  # one "3 invoices removed" line in the MR's bell
    for invoice in invoices:
        write_audit(db, "invoice_deleted", user, old=invoice_snapshot(invoice, with_payments=True),
                    new={"bulk_id": bulk_id, **({"reason": reason} if reason else {})})
        db.delete(invoice)
    db.commit()
    return None


@router.delete("/{invoice_id}", status_code=204)
def delete_invoice(
    invoice_id: int,
    reason: Optional[str] = Query(default=None, max_length=300),
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    """Deletes an invoice along with its items and payment history
    (cascades). An MR can only delete their own invoices; Admin can delete
    any."""
    invoice = db.query(models.Invoice).filter(models.Invoice.id == invoice_id).first()
    if not invoice:
        raise HTTPException(404, "Invoice not found")
    # Disabled for MR: re-enable if needed (MRs could delete their own invoices).
    # if user.role == models.RoleEnum.MR.value and invoice.mr_id != user.id:
    #     raise HTTPException(403, "You can only delete your own invoices")
    if user.role == models.RoleEnum.MR.value:
        raise HTTPException(403, "Only an Admin can delete invoices")

    # The invoice and its full payment history are copied to the audit log
    # first, so deleting never erases the record of what was collected.
    reason = _delete_reason([invoice], reason)
    write_audit(db, "invoice_deleted", user, old=invoice_snapshot(invoice, with_payments=True),
                new={"reason": reason} if reason else None)
    db.delete(invoice)
    db.commit()
    return None
