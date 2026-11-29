"""Customer-level overdue reminders (40 days; 60 for distributors, see credit.py)."""

import logging
import os
from datetime import date, datetime, timedelta, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import models
from .credit import CREDIT_DAYS_BY_TYPE, DEFAULT_CREDIT_DAYS, credit_days, is_overdue
from .database import SessionLocal
from .push import send_admin_notification

log = logging.getLogger(__name__)
_IST = timezone(timedelta(hours=5, minutes=30))
_REMINDER_INTERVAL_DAYS = 2
_CLAIM_TIMEOUT = timedelta(minutes=15)


def overdue_customer_summaries(db: Session, today: date | None = None, mr_id: int | None = None) -> list[dict]:
    """Customers with overdue invoices (past their credit period). Pass mr_id to
    limit the result to invoices assigned to one MR (used by the MR dashboard)."""
    today = today or datetime.now(_IST).date()
    # The shortest credit period; longer ones are checked per invoice below.
    cutoff = today - timedelta(days=min(DEFAULT_CREDIT_DAYS, *CREDIT_DAYS_BY_TYPE.values()))
    query = (
        db.query(models.Invoice, models.Customer, models.User)
        .join(models.Customer, models.Invoice.customer_id == models.Customer.id)
        .outerjoin(models.User, models.Invoice.mr_id == models.User.id)
        .filter(
            models.Invoice.pending_amount > 0,
            models.Invoice.invoice_date.isnot(None),
            models.Invoice.invoice_date <= cutoff,
        )
    )
    if mr_id is not None:
        query = query.filter(models.Invoice.mr_id == mr_id)
    rows = query.order_by(models.Customer.name, models.Invoice.invoice_date, models.Invoice.id).all()
    grouped: dict[int, dict] = {}
    for invoice, customer, mr in rows:
        if not is_overdue(invoice.invoice_date, customer.type, today):
            continue
        summary = grouped.setdefault(customer.id, {
            "customer_id": customer.id,
            "customer": customer.name,
            "mr": mr.name if mr else None,
            # For the call button on MR Home (additive).
            "phone": customer.phone,
            "alternate_phone": customer.alternate_phone,
            "whatsapp_on": customer.whatsapp_on,
            "credit_days": credit_days(customer.type),
            "oldest_invoice_id": invoice.id,
            "oldest_invoice_number": invoice.invoice_number,
            "oldest_invoice_date": invoice.invoice_date,
            "invoice_count": 0,
            "overdue_amount": 0,
        })
        summary["invoice_count"] += 1
        summary["overdue_amount"] += invoice.pending_amount or 0

    for summary in grouped.values():
        summary["days_overdue"] = (today - summary["oldest_invoice_date"]).days
        # Days past the credit period of the oldest overdue bill ("8 months late").
        summary["days_late"] = summary["days_overdue"] - summary["credit_days"]
    return sorted(grouped.values(), key=lambda item: (-item["overdue_amount"], item["customer"].lower()))


def _claim_reminder(db: Session, customer_id: int, invoice_id: int, reminder_date: date, now: datetime) -> int | None:
    query = db.query(models.CustomerOverdueReminder).filter_by(
        customer_id=customer_id,
        anchor_invoice_id=invoice_id,
        reminder_date=reminder_date,
    )
    reminder = query.with_for_update().first()
    if reminder is None:
        reminder = models.CustomerOverdueReminder(
            customer_id=customer_id,
            anchor_invoice_id=invoice_id,
            reminder_date=reminder_date,
        )
        db.add(reminder)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()

    reminder = query.with_for_update().first()
    if not reminder or reminder.sent_at:
        return None
    if reminder.attempted_at and now - reminder.attempted_at < _CLAIM_TIMEOUT:
        return None
    reminder.attempted_at = now
    db.commit()
    return reminder.id


def process_due_overdue_reminders() -> None:
    if not all(os.getenv(key) for key in ("VAPID_PRIVATE_KEY", "VAPID_SUBJECT")):
        log.warning("Overdue push reminders are inactive: configure VAPID_PRIVATE_KEY and VAPID_SUBJECT")
        return
    today = datetime.now(_IST).date()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    with SessionLocal() as db:
        summaries = overdue_customer_summaries(db, today)

    for summary in summaries:
        crossed_date = summary["oldest_invoice_date"] + timedelta(days=summary["credit_days"])
        elapsed = (today - crossed_date).days
        reminder_date = crossed_date + timedelta(
            days=(elapsed // _REMINDER_INTERVAL_DAYS) * _REMINDER_INTERVAL_DAYS
        )
        with SessionLocal() as db:
            try:
                reminder_id = _claim_reminder(
                    db,
                    summary["customer_id"],
                    summary["oldest_invoice_id"],
                    reminder_date,
                    now,
                )
            except Exception:
                db.rollback()
                log.exception("Could not claim overdue reminder for customer %s", summary["customer_id"])
                continue
        if reminder_id is None:
            continue

        payload = {
            "title": "Payment overdue",
            "body": (
                f"{summary['customer']} has ₹{summary['overdue_amount']:,.2f} outstanding "
                f"across {summary['invoice_count']} overdue invoice(s) "
                f"(past {summary['credit_days']} days' credit)."
            ),
            "url": "admin.html",
            "tag": f"overdue-{summary['customer_id']}-{reminder_date.isoformat()}",
        }
        sent = send_admin_notification(payload, ttl=24 * 60 * 60)
        with SessionLocal() as db:
            reminder = db.get(models.CustomerOverdueReminder, reminder_id)
            if reminder:
                reminder.sent_at = now if sent else None
                reminder.attempted_at = now if sent else None
                db.commit()
