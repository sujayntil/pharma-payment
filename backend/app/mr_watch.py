"""MR Home "Needs your attention": the MR's customers who are buying less or
stopped ordering ("Losing"), with a 6-month sales sparkline each.

Same buying-habit rules as Insights > Customers to watch (customer_health.profile),
for the customers this MR looks after now, on their full order history (after
a handover the earlier orders are under the previous MR).
Read-only.
"""
from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy.orm import Session

from . import models
from .customer_health import _hundreds, profile
from .insights import Book, today_ist

SPARK_MONTHS = 6
# Customers with only 1-2 order days have no habit to compare with yet (the
# Insights rule needs 3+). For MR Home they count as stopped ordering after
# this many days with no order (last order within the past year).
NEW_QUIET_DAYS = 30


def _months_back(today: date, n: int) -> list[date]:
    first = today.replace(day=1)
    out = []
    for _ in range(n):
        out.append(first)
        first = (first - timedelta(days=1)).replace(day=1)
    return list(reversed(out))


def losing_customers(db: Session, mr_id: int, today: date | None = None) -> list[dict]:
    today = today or today_ist()
    book = Book(db)
    mine = defaultdict(list)
    for inv in book.invoices.values():
        cust = book.customers.get(inv.customer_id)
        if cust is not None and cust.mr_id == mr_id:
            mine[inv.customer_id].append(inv)
    if not mine:
        return []
    contacts = {
        c.id: c for c in db.query(models.Customer.id, models.Customer.phone, models.Customer.alternate_phone,
                                  models.Customer.whatsapp_on)
        .filter(models.Customer.id.in_(list(mine))).all()
    }
    months = _months_back(today, SPARK_MONTHS)
    rows = []
    for cid, invs in mine.items():
        cust = book.customers.get(cid)
        p = profile(invs, cust.group if cust else None, today)
        order_days = {inv.date for inv in invs if inv.date}
        if (not p["quiet"] and len(order_days) <= 2 and p["days_since"] is not None
                and NEW_QUIET_DAYS < p["days_since"] <= 365):
            p["quiet"], p["less"] = True, False
        if not (p["quiet"] or p["less"]):
            continue
        usual = p["usual_month"] or 0
        if p["quiet"]:
            # New customers have no usual month yet: rank by what they bought.
            reason, stake = f"No order for {p['days_since']} days", usual or sum(inv.total for inv in invs)
        else:
            drop = round((1 - (p["recent_month"] or 0) / usual) * 100) if usual else 0
            reason, stake = f"Buying {drop}% less than usual", usual - (p["recent_month"] or 0)
        by_month = defaultdict(float)
        for inv in invs:
            if inv.date:
                by_month[inv.date.replace(day=1)] += inv.total
        c = contacts.get(cid)
        rows.append({
            "customer_id": cid,
            "customer": cust.name if cust else "—",
            "type": cust.group if cust else None,
            "phone": c.phone if c else None,
            "alternate_phone": c.alternate_phone if c else None,
            "whatsapp_on": c.whatsapp_on if c else None,
            "kind": "quiet" if p["quiet"] else "less",
            "reason": reason,
            "usual_month": _hundreds(usual),
            "months": [round(by_month[m], 2) for m in months],
            "stake": _hundreds(stake),
        })
    rows.sort(key=lambda r: (-r["stake"], r["customer"].lower()))
    return rows
