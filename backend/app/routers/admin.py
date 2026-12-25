from datetime import date, datetime, time, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from sqlalchemy import and_, case, false, func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from .. import models, schemas
from ..collection_info import (
    RECORDER_ID,
    REVERSAL_MODE,
    apply_ledger_delta,
    as_utc,
    credited_mr_id,
    log_event,
    linked_reversal_totals,
    net_collected,
    payment_row,
    reversal_fields,
    reversible_amount,
    mode_label,
)
from ..audit import customer_snapshot, invoice_snapshot, user_snapshot, write_audit
from ..database import get_db
from ..month_clear import months_cleared, reopen_months, trophy_summary
from ..excel_export import EXPORT_MAX_ROWS, to_ist
from ..type_export import build_report, collect_rows
from ..reports import Col, Report, Sheet, check_format, date_range, describe, file_name, report_response
from ..ledger_pdf import money
from ..deps import require_admin
from ..handover import check_mr, other_working_admins, reopened_to_current_mr
from ..push import send_office_payment_notification
from ..credit import is_overdue
from ..collected import kept_sum
from ..insights import NOT_SET
from ..customer_groups import customer_group_condition, parse_types
from ..overdue import overdue_customer_summaries
from ..quick_search import quick_search_results
from ..security import hash_password, password_problem
from ..utils import clean_search, compute_status, page_result, query_page, set_customer_numbers

router = APIRouter(prefix="/admin", tags=["admin"])
_IST = timezone(timedelta(hours=5, minutes=30))


def _date_range_filter(date_from: Optional[date], date_to: Optional[date]):
    """Builds the invoice_date range conditions shared by dashboard and
    mr-performance. Both bounds are optional and inclusive."""
    conditions = []
    if date_from:
        conditions.append(models.Invoice.invoice_date >= date_from)
    if date_to:
        conditions.append(models.Invoice.invoice_date <= date_to)
    return conditions


def _payment_date_range_filter(date_from: Optional[date], date_to: Optional[date]):
    """Build payment timestamp bounds for dates selected in India."""
    conditions = []
    if date_from:
        start = datetime.combine(date_from, time.min, tzinfo=_IST).astimezone(timezone.utc).replace(tzinfo=None)
        conditions.append(models.Payment.payment_date >= start)
    if date_to:
        end = datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=_IST).astimezone(timezone.utc).replace(tzinfo=None)
        conditions.append(models.Payment.payment_date < end)
    return conditions


def _customer_type_filter(customer_type: str):
    """Customer-type filter (one or more groups, as Insights counts them) for
    queries that outer-join Customer."""
    types = parse_types(customer_type)

    def apply(query):
        return query.filter(customer_group_condition(types)) if types else query
    return apply


@router.get("/dashboard/export-by-type")
def export_by_customer_type(
    request: Request,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    customer_type: Optional[str] = None,
    fmt: str = Query("xlsx", alias="format"),
    db: Session = Depends(get_db),
    user: models.User = Depends(require_admin),
):
    """Excel or PDF for the Dashboard: customers by type with their totals.
    One type picked: one sheet with every customer of that type; several:
    a Summary sheet, then one sheet per type. Follows the Dashboard's date
    (invoice date) and customer-type filters."""
    fmt = check_format(fmt)
    type_filter = _customer_type_filter(customer_type)
    conditions = _date_range_filter(date_from, date_to)
    count_q = type_filter(db.query(models.Invoice).outerjoin(models.Customer, models.Invoice.customer_id == models.Customer.id))
    for condition in conditions:
        count_q = count_q.filter(condition)
    if count_q.count() > EXPORT_MAX_ROWS:
        raise HTTPException(413, f"Too many invoices in these dates. Narrow the dates to export.")
    grouped = collect_rows(db, conditions, type_filter)
    write_audit(db, "customers_exported", user, new={"customers": sum(len(rows) for rows in grouped.values()), "format": fmt,
                                                    "filters": dict(request.query_params)})
    db.commit()
    filters = describe(db, date_from=date_from, date_to=date_to, date_word="Invoice date", customer_type=customer_type)
    report = build_report(grouped, filters, user.name)
    return report_response(report, file_name("Customers by type", *filters, ext=fmt), fmt)


@router.get("/dashboard")
def dashboard(
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    customer_type: Optional[str] = None,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_admin),
):
    """Invoice KPIs plus collections received during the selected dates."""
    apply_type_filter = _customer_type_filter(customer_type)

    q = apply_type_filter(
        db.query(models.Invoice).outerjoin(models.Customer, models.Invoice.customer_id == models.Customer.id)
    )
    conditions = _date_range_filter(date_from, date_to)
    if conditions:
        q = q.filter(and_(*conditions))

    total_sales = q.with_entities(func.coalesce(func.sum(models.Invoice.total_amount), 0)).scalar()
    # Collected: a reversed payment never counts (app/collected.py).
    collected = apply_type_filter(
        db.query(kept_sum())
        .join(models.Invoice, models.Payment.invoice_id == models.Invoice.id)
        .outerjoin(models.Customer, models.Invoice.customer_id == models.Customer.id)
    )
    payment_conditions = _payment_date_range_filter(date_from, date_to)
    if payment_conditions:
        collected = collected.filter(and_(*payment_conditions))
    collected = collected.scalar()

    # Outstanding remains the balance for invoices dated in this period.
    invoice_collected = q.with_entities(func.coalesce(func.sum(models.Invoice.paid_amount), 0)).scalar()

    # Cash received in these dates, split into "for bills dated in these
    # dates" (current) and the rest (old dues). Only meaningful with a start date.
    collected_current = None
    if date_from:
        current = apply_type_filter(
            db.query(kept_sum())
            .join(models.Invoice, models.Payment.invoice_id == models.Invoice.id)
            .outerjoin(models.Customer, models.Invoice.customer_id == models.Customer.id)
        )
        for condition in payment_conditions + conditions:
            current = current.filter(condition)
        collected_current = current.scalar()

    # What customers owe today, whatever the dates: not yet due vs overdue
    # (past 30 days' credit; 45 for distributors). Follows the type filter only.
    today = datetime.now(_IST).date()
    owed_not_due = owed_overdue = 0.0
    owed_rows = apply_type_filter(
        db.query(models.Invoice.invoice_date, models.Invoice.pending_amount, models.Customer.type)
        .outerjoin(models.Customer, models.Invoice.customer_id == models.Customer.id)
        .filter(models.Invoice.pending_amount > 0)
    ).all()
    for invoice_date, pending, ctype in owed_rows:
        if is_overdue(invoice_date, ctype, today):
            owed_overdue += float(pending)
        else:
            owed_not_due += float(pending)

    total_invoices = q.count()
    paid = q.filter(models.Invoice.status == "PAID").count()
    partial = q.filter(models.Invoice.status == "PARTIAL").count()
    unpaid = q.filter(models.Invoice.status == "UNPAID").count()

    return {
        "total_sales": total_sales,
        "collected": collected,
        "outstanding": total_sales - invoice_collected,
        # Sales recovery: paid so far on the invoices dated in these dates.
        "recovered": invoice_collected,
        "collected_current": collected_current,
        "collected_older": None if collected_current is None else collected - collected_current,
        # Earliest invoice: the date lists start their months from here.
        "first_invoice_date": db.query(func.min(models.Invoice.invoice_date)).scalar(),
        "owed": round(owed_not_due + owed_overdue, 2),
        "owed_not_due": round(owed_not_due, 2),
        "owed_overdue": round(owed_overdue, 2),
        "total_invoices": total_invoices,
        "paid": paid,
        "partial": partial,
        "unpaid": unpaid,
    }


@router.get("/overdue-alerts")
def overdue_alerts(
    db: Session = Depends(get_db),
    user: models.User = Depends(require_admin),
):
    """Customers with overdue invoices (past 30 days' credit; 45 for distributors)."""
    return overdue_customer_summaries(db)


@router.get("/mr-performance")
def mr_performance(
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_admin),
):
    query = db.query(
        models.User.id,
        models.User.name,
        models.User.left_at,
        func.coalesce(func.sum(models.Invoice.total_amount), 0).label("sales"),
        func.coalesce(func.sum(models.Invoice.paid_amount), 0).label("collected"),
        func.coalesce(func.sum(models.Invoice.pending_amount), 0).label("pending"),
    ).outerjoin(models.Invoice, models.Invoice.mr_id == models.User.id)

    conditions = _date_range_filter(date_from, date_to)
    if conditions:
        # outerjoin + date filter: only filter rows where an invoice exists,
        # so MRs with zero invoices in range still show up with zeros
        # rather than disappearing entirely.
        query = query.filter(
            (models.Invoice.id.is_(None)) | (and_(*conditions))
        )

    rows = (
        query.filter(models.User.role == models.RoleEnum.MR.value)
        .group_by(models.User.id, models.User.name, models.User.left_at)
        .order_by(models.User.left_at.isnot(None), models.User.name)
        .all()
    )
    # Someone who left is listed only for periods they have figures in.
    rows = [r for r in rows if r.left_at is None or r.sales or r.collected or r.pending]
    return [
        {
            "mr_id": r.id,
            "name": r.name,
            "left": r.left_at is not None,
            "sales": r.sales,
            "collected": r.collected,
            "pending": r.pending,
            "trophies": trophy_summary(db, r.id)["count"],
        }
        for r in rows
    ]


@router.get("/outstanding-alerts")
def outstanding_alerts(
    threshold: float = 50000,
    search: Optional[str] = None,
    limit: Optional[int] = None,
    offset: Optional[int] = None,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_admin),
):
    query = db.query(models.Invoice).filter(models.Invoice.pending_amount >= threshold)
    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(or_(
            models.Invoice.invoice_number.ilike(term),
            models.Invoice.customer.has(models.Customer.name.ilike(term)),
            models.Invoice.mr.has(models.User.name.ilike(term)),
        ))
    query = query.order_by(models.Invoice.pending_amount.desc(), models.Invoice.id.desc())
    invoices, total, page_size, page_offset = query_page(query, limit, offset, search)
    items = [
        {
            "invoice_id": i.id,  # additive: lets the dashboard open the invoice
            "invoice_number": i.invoice_number,
            "customer": i.customer.name if i.customer else None,
            "pending_amount": i.pending_amount,
            "mr": i.mr.name if i.mr else None,
        }
        for i in invoices
    ]
    if limit is None and offset is None and search is None:
        return items
    return page_result(items, total, page_size, page_offset)


@router.get("/recent-payments")
def recent_payments(
    limit: int = 20,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_admin),
):
    """Recent collection activity from the existing payment ledger."""
    limit = min(max(limit, 1), 100)
    rows = (
        db.query(models.Payment, models.Invoice, models.Customer, models.User)
        .join(models.Invoice, models.Payment.invoice_id == models.Invoice.id)
        .outerjoin(models.Customer, models.Invoice.customer_id == models.Customer.id)
        .outerjoin(models.User, RECORDER_ID == models.User.id)
        .order_by(models.Payment.payment_date.desc(), models.Payment.id.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            **payment_row(payment, collector),
            "invoice_number": invoice.invoice_number,
            "customer_name": customer.name if customer else None,
            "collected_by": collector.name if collector else None,
        }
        for payment, invoice, customer, collector in rows
    ]


@router.get("/collections")
def collections(
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    mr_id: Optional[int] = None,
    mode: Optional[str] = None,
    recorded_by: Optional[str] = None,
    entry_type: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
    customer_type: Optional[str] = None,
    area: Optional[str] = Query(default=None, max_length=80),
    invoice_date_from: Optional[date] = None,
    invoice_date_to: Optional[date] = None,
    sort: Optional[str] = None,
    summary: bool = False,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_admin),
):
    """Collections ledger. Also behind Insights' "How customers pay" panel:
    customer_type / area / mr_id=0 match Insights' filters, sort=amount lists
    the biggest first, and summary=true adds the customer count and the
    split by MR (the invoice's MR, as Insights counts it)."""
    if sort not in (None, "", "date", "amount"):
        raise HTTPException(422, "sort must be date or amount")
    query, search = _collections_query(db, date_from, date_to, mr_id, mode, recorded_by, entry_type, search, customer_type, area,
                                       invoice_date_from, invoice_date_to)

    total_count = query.with_entities(func.count(models.Payment.id)).scalar()
    # Collected under the one rule: reversed payments and their reversals count 0.
    total_amount = query.with_entities(kept_sum()).scalar()
    extra = {}
    if summary:
        extra["customer_count"] = query.with_entities(func.count(func.distinct(models.Invoice.customer_id))).scalar() or 0
        split = (
            query.with_entities(models.Invoice.mr_id, kept_sum(), func.count(models.Payment.id))
            .group_by(models.Invoice.mr_id).all()
        )
        names = dict(db.query(models.User.id, models.User.name).filter(models.User.id.in_([m for m, _a, _c in split if m])).all())
        extra["by_mr"] = sorted(
            ({"mr_id": m or 0, "name": names.get(m) if m else "No MR", "amount": float(a or 0), "count": c} for m, a, c in split),
            key=lambda r: -r["amount"],
        )
    if sort == "amount":
        ordered = query.order_by(models.Payment.amount.desc(), models.Payment.payment_date.desc(), models.Payment.id.desc())
    else:
        ordered = query.order_by(models.Payment.payment_date.desc(), models.Payment.id.desc())
    if search and search.strip():
        rows = ordered.all()
        page_size, page_offset = None, 0
    else:
        page_size = min(max(limit, 1), 100)
        page_offset = max(offset, 0)
        rows = ordered.offset(page_offset).limit(page_size).all()
    reversed_totals = linked_reversal_totals(db, [row[0].id for row in rows])
    return {
        **extra,
        "total_count": total_count,
        "total_amount": total_amount,
        "limit": page_size,
        "offset": page_offset,
        "rows": [
            {
                **payment_row(payment, collector),
                **reversal_fields(payment, reversed_totals),
                "invoice_number": invoice.invoice_number,
                "invoice_date": invoice.invoice_date.isoformat() if invoice.invoice_date else None,
                "customer_id": customer.id if customer else None,
                "customer_name": customer.name if customer else None,
                "mr_name": assigned_mr.name if assigned_mr else None,
                "invoice_amount": invoice.total_amount,
                "pending_amount": invoice.pending_amount,
                "paid_amount": invoice.paid_amount,
                "invoice_status": invoice.status,
            }
            for payment, invoice, customer, collector, assigned_mr in rows
        ],
    }


@router.get("/collections/export")
def export_collections(
    request: Request,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    mr_id: Optional[int] = None,
    mode: Optional[str] = None,
    recorded_by: Optional[str] = None,
    entry_type: Optional[str] = None,
    search: Optional[str] = None,
    customer_type: Optional[str] = None,
    area: Optional[str] = Query(default=None, max_length=80),
    invoice_date_from: Optional[date] = None,
    invoice_date_to: Optional[date] = None,
    fmt: str = Query("xlsx", alias="format"),
    db: Session = Depends(get_db),
    user: models.User = Depends(require_admin),
):
    """Admin-only Excel or PDF download of the collections ledger with the same
    filters and search as GET /admin/collections (all matching rows)."""
    fmt = check_format(fmt)
    query, _search = _collections_query(db, date_from, date_to, mr_id, mode, recorded_by, entry_type, search, customer_type, area,
                                       invoice_date_from, invoice_date_to)
    total = query.with_entities(func.count(models.Payment.id)).scalar() or 0
    if total > EXPORT_MAX_ROWS:
        raise HTTPException(
            413, f"{total} entries match. Narrow the filters to {EXPORT_MAX_ROWS} or fewer to export."
        )
    rows = query.order_by(models.Payment.payment_date.desc(), models.Payment.id.desc()).all()
    reversed_totals = linked_reversal_totals(db, [row[0].id for row in rows])

    def counted(payment):
        """What the entry adds to Collected (app/collected.py): reversed
        payments and linked reversals 0, old unlinked reversals their amount."""
        amount = float(payment.amount or 0)
        if payment.reversal_of_id is not None:
            return 0.0
        return round(amount - reversed_totals.get(payment.id, 0.0), 2) if amount > 0 else amount

    def sheet_rows():
        for payment, invoice, customer, collector, assigned_mr in rows:
            is_reversal = (payment.amount or 0) < 0
            recorder = collector.name if collector else None
            if recorder and collector.role == models.RoleEnum.ADMIN.value:
                recorder = f"Admin - {recorder}"
            yield [
                to_ist(payment.payment_date),
                invoice.invoice_number,
                invoice.invoice_date,
                customer.name if customer else None,
                assigned_mr.name if assigned_mr else "Unassigned",
                "Reversal" if is_reversal else "Collection",
                float(payment.amount or 0),
                payment.mode,
                None if is_reversal else payment.transaction_reference,
                payment.reason,
                recorder,
                _STATUS_WORDS.get(invoice.status, invoice.status),
                counted(payment),
            ]

    # Audit log: who downloaded which data (the filters they used).
    write_audit(db, "collections_exported", user, new={"rows": len(rows), "format": fmt, "filters": dict(request.query_params)})
    db.commit()
    entry_words = {"collection": "Collections only", "reversal": "Reversals only"}
    filters = describe(db, date_from=date_from, date_to=date_to, date_word="Paid on", mr_id=mr_id, customer_type=customer_type,
                       area=area, search=search,
                       more=[date_range(invoice_date_from, invoice_date_to, "Bill date") if (invoice_date_from or invoice_date_to) else "",
                             f"Mode: {mode_label(mode)}" if mode and mode.strip() else "",
                             entry_words.get((entry_type or "").strip().lower(), ""),
                             f"Recorded by: {recorded_by}" if recorded_by else ""])
    data = list(sheet_rows())
    collected = sum(r[12] for r in data)
    reversed_entries = sum(1 for r in data if r[12] == 0 and r[6] != 0)
    note = f"Collected {money(collected)}" + (
        f" · {reversed_entries} reversed {'entry' if reversed_entries == 1 else 'entries'} not counted" if reversed_entries else "")
    if fmt == "pdf":
        columns = [Col("Collection date", "datetime", 17), Col("Invoice", width=10), Col("Bill date", "date", 9), Col("Customer", width=22), Col("MR", width=10), Col("Entry", width=9),
                   Col("Amount", "money", 11), Col("Counted", "money", 11, True), Col("Mode", width=8), Col("Reference / reason", width=18),
                   Col("Recorded by", width=13)]
        data = [[r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[12], r[7], r[8] or r[9], r[10]] for r in data]
    else:
        columns = [Col("Collection date (IST)", "datetime", 22), Col("Invoice", width=16), Col("Bill date", "date", 12), Col("Customer", width=32), Col("Assigned MR", width=20),
                   Col("Entry", width=12), Col("Amount", "money", 15), Col("Mode", width=14), Col("Reference", width=26),
                   Col("Reversal reason", width=30), Col("Recorded by", width=24), Col("Invoice status", width=14),
                   Col("Counted in Collected", "money", 18, True)]
    report = Report("Collections", filters, user.name, [Sheet("Collections", columns, data, note=note)])
    return report_response(report, file_name("Collections", *filters[:3], ext=fmt), fmt)


_STATUS_WORDS = {"PAID": "Paid", "PARTIAL": "Part paid", "UNPAID": "Unpaid"}


def _collections_query(db, date_from, date_to, mr_id, mode, recorded_by, entry_type, search, customer_type=None, area=None,
                       invoice_date_from=None, invoice_date_to=None):
    """Validates the collections filters and returns (unordered query, cleaned
    search). One builder for the list and the Excel export, so the totals,
    the rows on screen and the exported rows always match."""
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "date_from must be on or before date_to")
    search = clean_search(search)
    if invoice_date_from and invoice_date_to and invoice_date_from > invoice_date_to:
        raise HTTPException(422, "invoice_date_from must be on or before invoice_date_to")

    collector = aliased(models.User)
    assigned_mr = aliased(models.User)
    query = (
        db.query(models.Payment, models.Invoice, models.Customer, collector, assigned_mr)
        .join(models.Invoice, models.Payment.invoice_id == models.Invoice.id)
        .outerjoin(models.Customer, models.Invoice.customer_id == models.Customer.id)
        # "collector" is whoever recorded the row (Admin or MR).
        .outerjoin(collector, RECORDER_ID == collector.id)
        .outerjoin(assigned_mr, models.Invoice.mr_id == assigned_mr.id)
    )

    payment_conditions = _payment_date_range_filter(date_from, date_to)
    if payment_conditions:
        query = query.filter(and_(*payment_conditions))
    # Bill date: the invoice's own date (a plain date, no time zone).
    if invoice_date_from:
        query = query.filter(models.Invoice.invoice_date >= invoice_date_from)
    if invoice_date_to:
        query = query.filter(models.Invoice.invoice_date <= invoice_date_to)
    if mr_id == 0:
        # From Insights: 0 = invoices with no MR.
        query = query.filter(models.Invoice.mr_id.is_(None))
    elif mr_id:
        query = query.filter(models.Invoice.mr_id == mr_id)
    if mode and mode.strip():
        # Grouped exactly like Insights' "How customers pay": every spelling
        # that mode_label() turns into the chosen name ("upi", "UPI " -> UPI;
        # blank or none -> Other).
        wanted = mode_label(mode).lower()
        raws = [raw for (raw,) in db.query(models.Payment.mode).distinct().all()
                if raw is not None and mode_label(raw).lower() == wanted]
        condition = models.Payment.mode.in_(raws) if raws else false()
        if wanted == "other":
            condition = or_(condition, models.Payment.mode.is_(None))
        query = query.filter(condition)
    if customer_type:
        # Same groups as Insights; several allowed ("Chemist,Doctor").
        types = parse_types(customer_type)
        if types:
            query = query.filter(customer_group_condition(types))
    if area and area.strip():
        if area.strip() == NOT_SET:
            query = query.filter(or_(models.Customer.id.is_(None), models.Customer.area.is_(None),
                                     func.trim(models.Customer.area) == ""))
        else:
            query = query.filter(func.lower(func.trim(models.Customer.area)) == area.strip().lower())
    if recorded_by:
        role = recorded_by.strip().upper()
        if role not in (models.RoleEnum.ADMIN.value, models.RoleEnum.MR.value):
            raise HTTPException(422, "recorded_by must be ADMIN or MR")
        query = query.filter(collector.role == role)
    if entry_type:
        if entry_type == "reversal":
            query = query.filter(models.Payment.amount < 0)
        elif entry_type == "collection":
            query = query.filter(models.Payment.amount > 0)
        else:
            raise HTTPException(422, "entry_type must be collection or reversal")
    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(or_(
            models.Invoice.invoice_number.ilike(term),
            models.Customer.name.ilike(term),
            assigned_mr.name.ilike(term),
            collector.name.ilike(term),
            models.Payment.transaction_reference.ilike(term),
        ))
    return query, search


@router.put("/invoices/{invoice_id}/collection-status")
def override_collection_status(
    invoice_id: int,
    payload: schemas.CollectionStatusUpdate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_admin),
):
    status = payload.status.upper()
    if status not in (models.StatusEnum.PAID.value, models.StatusEnum.UNPAID.value):
        raise HTTPException(422, "status must be PAID or UNPAID")
    invoice = db.get(models.Invoice, invoice_id, with_for_update=True)
    if not invoice:
        raise HTTPException(404, "Invoice not found")

    old_value = {
        "invoice_id": invoice.id,
        "status": invoice.status,
        "paid_amount": invoice.paid_amount,
        "pending_amount": invoice.pending_amount,
    }
    # Every change goes through the payments ledger so collection totals
    # (dashboard, collections page, MR views) move with the invoice status.
    ledger_entry = None
    event_type = None
    if status == models.StatusEnum.PAID.value:
        settle = round((invoice.total_amount or 0) - (invoice.paid_amount or 0), 2)
        if settle > 0:
            ledger_entry = models.Payment(
                invoice_id=invoice.id,
                amount=settle,
                mode=(payload.mode or "").strip() or "Admin adjustment",
                transaction_reference=(payload.transaction_reference or "").strip() or None,
                collected_by=credited_mr_id(invoice, user),
                recorded_by=user.id,
            )
            event_type = models.InvoiceEventType.COLLECTED.value
        if ledger_entry and ledger_entry.mode:
            invoice.payment_mode = ledger_entry.mode
        target_paid = invoice.total_amount
    else:
        # Reverse whatever the ledger currently holds for this invoice. Older
        # overrides changed paid_amount without a ledger row; those have
        # nothing to reverse, so the totals stay consistent either way.
        collected = round(net_collected(db, invoice.id), 2)
        if collected > 0:
            reason = (payload.reason or "").strip()
            ledger_entry = models.Payment(
                invoice_id=invoice.id,
                amount=-collected,
                mode=REVERSAL_MODE,
                transaction_reference=f"Marked unpaid by {user.name}" + (f": {reason}" if reason else ""),
                # Deducted from the MR the invoice's collections sit under.
                collected_by=credited_mr_id(invoice, user),
                recorded_by=user.id,
                reason=reason or "Marked unpaid",
            )
            event_type = models.InvoiceEventType.REVERSED.value
        target_paid = 0
    if ledger_entry:
        db.add(ledger_entry)
        db.flush()
        log_event(db, invoice.id, event_type, user, payment=ledger_entry)
    # Same balance helper as every other collection/reversal.
    apply_ledger_delta(invoice, round((target_paid or 0) - (invoice.paid_amount or 0), 2))
    # Month-cleared moments for the invoice's MR (shown when they next open the app).
    if status == models.StatusEnum.PAID.value:
        months_cleared(db, user, [invoice])
    else:
        reopen_months(db, [invoice])
        reopened_to_current_mr(db, [invoice])
    db.add(models.AuditLog(
        action="admin_collection_status_override",
        user_id=user.id,
        old_value=old_value,
        new_value={
            "invoice_id": invoice.id,
            "status": invoice.status,
            "paid_amount": invoice.paid_amount,
            "pending_amount": invoice.pending_amount,
            "ledger_amount": ledger_entry.amount if ledger_entry else 0,
        },
    ))
    db.commit()
    if ledger_entry:
        background_tasks.add_task(send_office_payment_notification, [ledger_entry.id])
    return {
        "invoice_id": invoice.id,
        "status": invoice.status,
        "paid_amount": invoice.paid_amount,
        "pending_amount": invoice.pending_amount,
        "ledger_amount": ledger_entry.amount if ledger_entry else 0,
    }


@router.patch("/payments/{payment_id}/mode")
def change_payment_mode(
    payment_id: int,
    payload: schemas.PaymentModeUpdate,
    db: Session = Depends(get_db),
    admin_user: models.User = Depends(require_admin),
):
    """Admin only: fix how a collection was paid (Cash / UPI / Cheque... and
    its reference). Amount, date and who collected never change here; MRs
    can't do this (the server refuses them)."""
    payment = db.get(models.Payment, payment_id, with_for_update=True)
    if not payment:
        raise HTTPException(404, "Collection not found")
    if payment.reversal_of_id is not None or (payment.amount or 0) < 0:
        raise HTTPException(400, "A reversal line can't be edited")
    before = {"mode": payment.mode, "reference": payment.transaction_reference}
    payment.mode = payload.mode
    payment.transaction_reference = (payload.transaction_reference or "").strip() or None
    invoice = db.get(models.Invoice, payment.invoice_id)
    latest = (
        db.query(models.Payment)
        .filter(models.Payment.invoice_id == payment.invoice_id, models.Payment.amount > 0)
        .order_by(models.Payment.payment_date.desc(), models.Payment.id.desc())
        .first()
    )
    if invoice and latest and latest.id == payment.id:
        invoice.payment_mode = payment.mode   # the invoice shows its latest payment's mode
    write_audit(db, "payment_mode_changed", admin_user, old=before, new={
        "payment_id": payment.id, "invoice_id": payment.invoice_id,
        "invoice_number": invoice.invoice_number if invoice else None,
        "amount": payment.amount, "mode": payment.mode, "reference": payment.transaction_reference,
    })
    db.commit()
    return {"payment_id": payment.id, "mode": payment.mode, "transaction_reference": payment.transaction_reference}


@router.patch("/payments/{payment_id}/date")
def change_payment_date(
    payment_id: int,
    payload: schemas.PaymentDateUpdate,
    db: Session = Depends(get_db),
    admin_user: models.User = Depends(require_admin),
):
    """Admin only: move a collection to the day it really happened (e.g. a
    cheque received yesterday, entered today). Any day from the bill date up
    to today; a reason is required. A "Collect from customer" payment (one
    amount over several bills) moves together. Reversed collections and
    reversal lines can't be moved. Amount, mode and who collected never
    change; the time of day is kept. MRs can't do this."""
    payment = db.get(models.Payment, payment_id, with_for_update=True)
    if not payment:
        raise HTTPException(404, "Collection not found")
    if payment.reversal_of_id is not None or (payment.amount or 0) <= 0:
        raise HTTPException(400, "A reversal line can't be edited")
    group = (
        db.query(models.Payment)
        .filter(models.Payment.batch_id == payment.batch_id, models.Payment.amount > 0, models.Payment.reversal_of_id.is_(None))
        .order_by(models.Payment.id)
        .all()
        if payment.batch_id else [payment]
    )
    ids = [p.id for p in group]
    if db.query(models.Payment.id).filter(models.Payment.reversal_of_id.in_(ids)).first():
        raise HTTPException(409, "This collection has been reversed, so its date can't change.")
    new_day = payload.payment_date
    if new_day > datetime.now(_IST).date():
        raise HTTPException(422, "The date can't be in the future.")
    invoices = {i.id: i for i in db.query(models.Invoice).filter(models.Invoice.id.in_({p.invoice_id for p in group})).all()}
    bill_days = [i.invoice_date for i in invoices.values() if i.invoice_date]
    if bill_days and new_day < max(bill_days):
        raise HTTPException(422, f"The date can't be before the bill date ({max(bill_days):%d %b %Y}).")
    old_day = as_utc(payment.payment_date).astimezone(_IST).date()
    if new_day == old_day:
        raise HTTPException(422, "That's already the collection date.")

    moved = []
    for p in group:
        local = as_utc(p.payment_date).astimezone(_IST)
        before = local.date()
        p.payment_date = datetime.combine(new_day, local.time(), tzinfo=_IST).astimezone(timezone.utc).replace(tzinfo=None)
        inv = invoices.get(p.invoice_id)
        moved.append({"payment_id": p.id, "invoice_id": p.invoice_id, "invoice_number": inv.invoice_number if inv else None,
                      "amount": p.amount, "old_date": before.isoformat(), "new_date": new_day.isoformat()})
    db.flush()
    # Each bill shows its latest payment's mode: moving a date can change which one is latest.
    for inv in invoices.values():
        latest = (
            db.query(models.Payment)
            .filter(models.Payment.invoice_id == inv.id, models.Payment.amount > 0)
            .order_by(models.Payment.payment_date.desc(), models.Payment.id.desc())
            .first()
        )
        if latest:
            inv.payment_mode = latest.mode
    first = invoices.get(payment.invoice_id)
    customer = db.get(models.Customer, first.customer_id) if first and first.customer_id else None
    numbers = [m["invoice_number"] for m in moved if m["invoice_number"]]
    write_audit(db, "payment_date_changed", admin_user, old={"payment_date": old_day.isoformat()}, new={
        "payment_id": payment.id, "invoice_id": payment.invoice_id,
        "invoice_number": numbers[0] if len(numbers) == 1 else (f"{numbers[0]} +{len(numbers) - 1}" if numbers else None),
        "customer_id": customer.id if customer else None, "customer_name": customer.name if customer else None,
        "amount": round(sum(p.amount or 0 for p in group), 2), "mode": payment.mode,
        "payment_date": new_day.isoformat(), "reason": payload.reason, "payments": moved,
    })
    db.commit()
    return {"payment_ids": ids, "payment_date": new_day.isoformat(), "moved": len(moved)}


@router.post("/payments/{payment_id}/reverse")
def reverse_payment(
    payment_id: int,
    payload: schemas.PaymentReversalCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_admin),
):
    """Admin-only. Reverses one collection by adding a linked negative ledger
    entry -- the original row is never changed or deleted. A payment can be
    re-collected and reversed any number of times; each action is its own
    entry. A single reversal can never exceed what is still collected."""
    payment = db.get(models.Payment, payment_id)
    if not payment:
        raise HTTPException(404, "Payment not found")
    if (payment.amount or 0) <= 0:
        raise HTTPException(400, "A reversal entry cannot itself be reversed")
    reason = (payload.reason or "").strip()
    if not reason:
        raise HTTPException(422, "A reason is required to reverse a collection")
    invoice = db.get(models.Invoice, payment.invoice_id, with_for_update=True)
    if not invoice:
        raise HTTPException(404, "Invoice not found")

    available = reversible_amount(db, payment)
    if available <= 0:
        raise HTTPException(400, "Nothing left to reverse on this collection")
    amount = round(payload.amount, 2) if payload.amount is not None else available
    if amount <= 0:
        raise HTTPException(422, "Reversal amount must be greater than zero")
    if amount > available + 0.01:
        raise HTTPException(
            400, f"Reversal (₹{amount}) exceeds the amount still collected on this entry (₹{available})"
        )
    amount = min(amount, available)

    old_value = {
        "invoice_id": invoice.id,
        "status": invoice.status,
        "paid_amount": invoice.paid_amount,
        "pending_amount": invoice.pending_amount,
    }
    reversal = models.Payment(
        invoice_id=invoice.id,
        amount=-amount,
        mode=REVERSAL_MODE,
        transaction_reference=f"Reversal of payment #{payment.id}: {reason}",
        # Deducted from the same MR the collection was saved under.
        collected_by=payment.collected_by,
        recorded_by=user.id,
        reversal_of_id=payment.id,
        reason=reason,
    )
    db.add(reversal)
    db.flush()
    apply_ledger_delta(invoice, -amount)
    log_event(db, invoice.id, models.InvoiceEventType.REVERSED.value, user, payment=reversal)
    reopen_months(db, [invoice])
    reopened_to_current_mr(db, [invoice])
    db.add(models.AuditLog(
        action="admin_payment_reversal",
        user_id=user.id,
        old_value=old_value,
        new_value={
            "invoice_id": invoice.id,
            "payment_id": payment.id,
            "reversal_id": reversal.id,
            "amount": -amount,
            "reason": reason,
            "status": invoice.status,
            "paid_amount": invoice.paid_amount,
            "pending_amount": invoice.pending_amount,
        },
    ))
    db.commit()
    background_tasks.add_task(send_office_payment_notification, [reversal.id])
    return {
        "invoice_id": invoice.id,
        "payment_id": payment.id,
        "reversal_id": reversal.id,
        "reversed_amount": amount,
        "status": invoice.status,
        "paid_amount": invoice.paid_amount,
        "pending_amount": invoice.pending_amount,
    }


# Admin "Add invoice" (Import & mapping). Re-enabled: Add Invoice stays
# removed for MRs only (see invoices.py).
@router.post("/manual-invoices", status_code=201)
def create_manual_invoice(
    payload: schemas.ManualInvoiceCreate,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_admin),
):
    invoice_number = payload.invoice_number.strip()
    customer_name = (payload.customer_name or "").strip()
    if not invoice_number or (not payload.customer_id and not customer_name):
        raise HTTPException(422, "Invoice number and customer are required")

    existing = (
        db.query(models.Invoice)
        .filter(func.lower(func.trim(models.Invoice.invoice_number)) == invoice_number.lower())
        .first()
    )
    if existing:
        raise HTTPException(409, f"Invoice {invoice_number} already exists")

    customer = db.get(models.Customer, payload.customer_id) if payload.customer_id else None
    if payload.customer_id and not customer:
        raise HTTPException(404, "Customer not found")
    matching_customers = [] if customer else (
        db.query(models.Customer)
        .filter(func.lower(func.trim(models.Customer.name)) == customer_name.lower())
        .all()
    )
    if len(matching_customers) > 1:
        raise HTTPException(409, f"Multiple customer records match '{customer_name}'. Resolve the duplicate customer records before adding this invoice.")
    customer = customer or (matching_customers[0] if matching_customers else None)
    check_mr(db, payload.mr_id)
    numbers_given = bool((payload.phone or "").strip() or (payload.alternate_phone or "").strip())
    whatsapp_given = "whatsapp_on" in payload.model_fields_set
    if customer is None:
        customer = models.Customer(
            name=customer_name,
            type=(payload.customer_type or "").strip() or None,
            mr_id=payload.mr_id,
        )
        try:
            set_customer_numbers(customer, payload.phone, payload.alternate_phone, payload.whatsapp_on, whatsapp_given)
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        db.add(customer)
        db.flush()
        write_audit(db, "customer_created", user, new=customer_snapshot(customer))
    elif numbers_given and not customer.phone and not customer.alternate_phone:
        # Existing customer with no number yet: fill it in. Saved numbers are
        # never overwritten from here (that is what Edit customer is for).
        before = customer_snapshot(customer)
        try:
            set_customer_numbers(customer, payload.phone, payload.alternate_phone, payload.whatsapp_on, whatsapp_given)
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        write_audit(db, "customer_updated", user, old=before, new=customer_snapshot(customer))

    status, pending = compute_status(payload.total_amount, 0)
    invoice = models.Invoice(
        invoice_number=invoice_number,
        invoice_date=payload.invoice_date,
        customer_id=customer.id,
        mr_id=customer.mr_id,
        total_amount=payload.total_amount,
        paid_amount=0,
        pending_amount=pending,
        status=status,
    )
    db.add(invoice)
    db.flush()
    # Invoice history: "Invoice created" (by this Admin).
    log_event(db, invoice.id, models.InvoiceEventType.CREATED.value, user, amount=invoice.total_amount)
    db.flush()
    db.refresh(invoice)
    write_audit(db, "invoice_created", user, new=invoice_snapshot(invoice))
    db.commit()
    db.refresh(invoice)

    return {
        "invoice_id": invoice.id,
        "invoice_number": invoice.invoice_number,
        "customer_name": customer.name,
        "total_amount": invoice.total_amount,
        "mr_name": customer.mr.name if customer.mr else None,
    }


def _check_password(password: str, employee_code: str | None = None) -> None:
    """New users and password resets: at least 8 characters, not an
    easy-to-guess one (admin123, 12345678, the employee code...)."""
    problem = password_problem(password, employee_code)
    if problem:
        raise HTTPException(400, problem)


@router.post("/users", response_model=schemas.UserOut)
def create_user(
    payload: schemas.UserCreate,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_admin),
):
    if payload.role not in (models.RoleEnum.MR.value, models.RoleEnum.ADMIN.value):
        raise HTTPException(400, "role must be MR or ADMIN")
    _check_password(payload.password, payload.employee_code)
    existing = (
        db.query(models.User)
        .filter(models.User.employee_code == payload.employee_code)
        .first()
    )
    if existing:
        raise HTTPException(400, "employee_code already exists")

    new_user = models.User(
        name=payload.name,
        employee_code=payload.employee_code,
        role=payload.role,
        phone=payload.phone,
        title=_clean_title(payload.title),
        password_hash=hash_password(payload.password),
    )
    db.add(new_user)
    db.flush()
    write_audit(db, "user_created", user, new=user_snapshot(new_user))
    db.commit()
    db.refresh(new_user)
    return new_user


@router.get("/users", response_model=List[schemas.UserOut])
def list_users(db: Session = Depends(get_db), user: models.User = Depends(require_admin)):
    return db.query(models.User).order_by(models.User.name).all()


@router.put("/users/{user_id}", response_model=schemas.UserOut)
def update_user(
    user_id: int,
    payload: schemas.UserUpdate,
    db: Session = Depends(get_db),
    admin_user: models.User = Depends(require_admin),
):
    target = db.query(models.User).filter(models.User.id == user_id).first()
    if not target:
        raise HTTPException(404, "User not found")

    data = payload.model_dump(exclude_unset=True)
    before = user_snapshot(target)
    password_changed = False

    if "role" in data and data["role"] is not None:
        new_role = data["role"]
        if new_role not in (models.RoleEnum.MR.value, models.RoleEnum.ADMIN.value):
            raise HTTPException(400, "role must be MR or ADMIN")
        if target.role == models.RoleEnum.ADMIN.value and new_role != models.RoleEnum.ADMIN.value:
            if other_working_admins(db, target.id) == 0:
                raise HTTPException(400, "Can't demote the only remaining Admin")
        if target.role != new_role:
            if target.left_at is not None:
                raise HTTPException(400, f"{target.name} has left. Bring them back first.")
            # An Admin can't hold customers: they would drop out of every MR list.
            held = db.query(models.Customer).filter(models.Customer.mr_id == target.id).count()
            if held:
                raise HTTPException(400, f"{target.name} still has {held} customer(s). Give them to another MR first.")
        target.role = new_role

    if "name" in data and data["name"]:
        target.name = data["name"]
    if "phone" in data:
        target.phone = data["phone"]
    if data.get("title"):
        target.title = _clean_title(data["title"])
    if "password" in data and data["password"]:
        _check_password(data["password"], target.employee_code)
        target.password_hash = hash_password(data["password"])
        # A password reset signs that user out everywhere: sessions issued
        # before now are refused (see deps.get_current_user).
        target.tokens_valid_after = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
        password_changed = True

    write_audit(db, "user_updated", admin_user, old=before,
                new={**user_snapshot(target), "password_changed": password_changed})
    db.commit()
    db.refresh(target)
    return target


def _clean_title(title) -> str:
    """King or Queen for the crown on Home; anything else means King."""
    return "QUEEN" if str(title or "").upper() == "QUEEN" else "KING"


@router.post("/users/clear-bells")
def clear_mr_bells(user_id: Optional[int] = None, db: Session = Depends(get_db), user: models.User = Depends(require_admin)):
    """Empty MRs' "Updates from office" bells: one MR (user_id) or all of them."""
    from .notifications import clear_bell
    query = db.query(models.User).filter(models.User.role == models.RoleEnum.MR.value)
    if user_id is not None:
        query = query.filter(models.User.id == user_id)
    mrs = query.all()
    if user_id is not None and not mrs:
        raise HTTPException(404, "MR not found")
    for mr in mrs:
        clear_bell(db, mr)
    write_audit(db, "mr_bells_cleared", user, new={"mrs": [mr.employee_code for mr in mrs]})
    db.commit()
    return {"cleared": len(mrs)}


@router.delete("/users/{user_id}", status_code=204)
def delete_user(
    user_id: int,
    db: Session = Depends(get_db),
    admin_user: models.User = Depends(require_admin),
):
    target = db.query(models.User).filter(models.User.id == user_id).first()
    if not target:
        raise HTTPException(404, "User not found")
    if target.id == admin_user.id:
        raise HTTPException(400, "You can't delete your own account while logged in as it")
    if target.role == models.RoleEnum.ADMIN.value:
        if target.left_at is None and other_working_admins(db, target.id) == 0:
            raise HTTPException(400, "Can't delete the only remaining Admin")

    invoice_count = db.query(models.Invoice).filter(models.Invoice.mr_id == target.id).count()
    if invoice_count > 0:
        raise HTTPException(
            400,
            f"Can't delete {target.name} -- they have {invoice_count} invoice(s) on record. "
            "Deleting them would break that history. Use \"Mark as left\" instead.",
        )

    write_audit(db, "user_deleted", admin_user, old=user_snapshot(target))
    db.query(models.MonthClearance).filter(models.MonthClearance.user_id == target.id).delete(synchronize_session=False)
    db.delete(target)
    try:
        db.commit()
    except IntegrityError:
        # Collections or audit entries still point at this account.
        db.rollback()
        raise HTTPException(
            400,
            f"Can't delete {target.name} -- they have activity on record (collections or changes they made). "
            "Use \"Mark as left\" instead.",
        )
    return None


@router.get("/search")
def quick_search(
    q: str = Query(min_length=1, max_length=60),
    db: Session = Depends(get_db),
    user: models.User = Depends(require_admin),
):
    """Dashboard search box (kept for older app versions; the top-bar search
    uses /customers/search)."""
    return quick_search_results(db, q)
