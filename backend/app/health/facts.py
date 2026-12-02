"""Customer health, step 1: the exact fact sheet for one customer "as of" a day.

Everything here is plain arithmetic on the books, so every number the AI
reads (and every number a person sees) is the same as the rest of the app.
The sheet carries no name, phone or GSTIN: only a customer code, so almost
nothing personal leaves the server when it is sent to the AI.

As of a past day D the sheet only looks at bills dated on or before D and at
money recorded on or before D (each payment's own amount on its own day;
a later reversal is not known yet on D). That is what makes the back-test
honest: the AI sees what you could have seen on D, nothing from after.

`outcome()` is the other half of the back-test: what really happened in the
days after D (did they order again, how much, was the overdue paid).
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
from datetime import date, timedelta
from statistics import median

from ..credit import credit_days, days_past_credit, is_overdue
from ..customer_health import MIN_MONTH, profile
from ..insights import Book, Inv

OPEN = 0.5


def _month_key(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def _months_back(as_of: date, count: int) -> list[date]:
    """First days of the last `count` months up to as_of's month, oldest first."""
    out, y, m = [], as_of.year, as_of.month
    for _ in range(count):
        out.append(date(y, m, 1))
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return out[::-1]


def _r100(value: float) -> int:
    return int(round(value / 100.0) * 100)


def paid_by(inv: Inv, day: date) -> float:
    """Money recorded against a bill on or before `day` (reversals on their own day)."""
    total = 0.0
    for (d, _kept, _mode, _rev), raw in zip(inv.payments, inv.raw_amounts):
        if d and d <= day:
            total += raw
    return total


def cleared_on(inv: Inv, by: date) -> date | None:
    """Day the bill was first fully paid, counting money up to `by`."""
    running = 0.0
    for d, raw in sorted(((d, raw) for (d, _k, _m, _r), raw in zip(inv.payments, inv.raw_amounts) if d and d <= by),
                         key=lambda x: x[0]):
        running += raw
        if running >= inv.total - OPEN:
            return d
    return None


def as_of_view(invs: list[Inv], day: date) -> list[Inv]:
    """The customer's bills as they stood on `day`: only bills dated by then,
    pending = total minus money recorded by then. (For the old follow-up rules.)"""
    out = []
    for inv in invs:
        if inv.date and inv.date <= day:
            pending = max(0.0, inv.total - paid_by(inv, day))
            payments = [p for p in inv.payments if p[0] and p[0] <= day]
            out.append(replace(inv, pending=pending, paid=inv.total - pending, payments=payments))
    return out


def fact_sheet(book: Book, customer_id: int, invs: list[Inv], as_of: date) -> dict:
    """Exact facts for one customer on `as_of` (no name). `invs` = all their bills."""
    c = book.customers.get(customer_id)
    group = c.group if c else "Other"
    credit = credit_days(group)
    dated = sorted((i for i in invs if i.date and i.date <= as_of), key=lambda i: i.date)
    first = dated[0].date if dated else None

    # Buying by month: last 12 months, and the same 12 months a year earlier.
    months = _months_back(as_of, 24)
    by_month = defaultdict(float)
    for i in dated:
        by_month[_month_key(i.date)] += i.total
    last12 = months[12:]
    prev12 = months[:12]
    monthly = [{"month": _month_key(m), "amount": _r100(by_month[_month_key(m)])} for m in last12]
    monthly[-1]["days_so_far"] = as_of.day
    same_last_year = [{"month": _month_key(m), "amount": _r100(by_month[_month_key(m)])} for m in prev12]

    # Ordering rhythm (same rules as today's follow-ups, so both agree on the basics).
    p = profile(invs, group, as_of)
    year_ago = as_of - timedelta(days=365)
    order_days = sorted({i.date for i in dated if i.date > year_ago})
    last_90 = sum(1 for d in order_days if d > as_of - timedelta(days=90))
    prev_90 = sum(1 for d in order_days if as_of - timedelta(days=180) < d <= as_of - timedelta(days=90))

    # Order size: average bill in the last 3 months vs the 9 months before.
    recent = [i.total for i in dated if i.date > as_of - timedelta(days=91)]
    earlier = [i.total for i in dated if as_of - timedelta(days=365) < i.date <= as_of - timedelta(days=91)]

    # Paying: days from bill to fully paid, for bills cleared by as_of.
    def pay_days(lo: date, hi: date) -> list[int]:
        out = []
        for i in dated:
            if lo < i.date <= hi:
                done = cleared_on(i, as_of)
                if done:
                    out.append((done - i.date).days)
        return out
    pay_recent = pay_days(as_of - timedelta(days=120), as_of)
    pay_before = pay_days(as_of - timedelta(days=365), as_of - timedelta(days=120))
    pay_year = pay_days(as_of - timedelta(days=365), as_of)
    on_time = sum(1 for d in pay_year if d <= credit)
    six_months = as_of - timedelta(days=183)
    bounced = sum(1 for i in dated for (d, _k, _m, rev) in i.payments if rev and d and six_months <= d <= as_of)

    # Money owed and overdue, as it stood that day.
    open_bills = [(i, i.total - paid_by(i, as_of)) for i in dated]
    open_bills = [(i, pending) for i, pending in open_bills if pending > OPEN]
    late = [(i, pending) for i, pending in open_bills if is_overdue(i.date, group, as_of)]
    oldest = max(late, key=lambda x: (as_of - x[0].date).days)[0] if late else None

    return {
        "customer": f"C{customer_id}",
        "type": group,
        "as_of": as_of.isoformat(),
        "credit_days": credit,
        "customer_since": _month_key(first) if first else None,
        "months_as_customer": ((as_of - first).days // 30) if first else 0,
        "monthly_buying_last_12_months": monthly,
        "same_months_last_year": same_last_year,
        "usual_month": _r100(p["usual_month"]) if p["usual_month"] else None,
        "recent_month": _r100(p["recent_month"]) if p["recent_month"] is not None else None,
        "ordering": {
            "order_days_last_12_months": len(order_days),
            "days_since_last_order": p["days_since"],
            "usual_gap_days": [p["gap_low"], p["gap_high"]] if p["gap_low"] is not None else None,
            "typical_gap_days": p["gap"],
            "orders_last_90_days": last_90,
            "orders_previous_90_days": prev_90,
        },
        "order_size": {
            "average_bill_last_3_months": _r100(sum(recent) / len(recent)) if recent else None,
            "average_bill_previous_9_months": _r100(sum(earlier) / len(earlier)) if earlier else None,
            "bills_last_3_months": len(recent),
        },
        "paying": {
            "average_days_to_pay_last_4_months": round(sum(pay_recent) / len(pay_recent)) if pay_recent else None,
            "average_days_to_pay_before_that": round(sum(pay_before) / len(pay_before)) if pay_before else None,
            "paid_within_credit_share_12_months": round(100 * on_time / len(pay_year)) if pay_year else None,
            "bounced_or_reversed_payments_6_months": bounced,
        },
        "money": {
            "owed": round(sum(pending for _i, pending in open_bills)),
            "overdue": round(sum(pending for _i, pending in late)),
            "overdue_bills": len(late),
            "oldest_overdue_bill_days": (as_of - oldest.date).days if oldest else None,
            "oldest_days_past_credit": days_past_credit(oldest.date, group, as_of) if oldest else None,
        },
    }


def outcome(customer_invs: list[Inv], group: str, as_of: date, usual_month: float | None, days: int = 60) -> dict:
    """What really happened in the `days` after as_of (for the back-test)."""
    end = as_of + timedelta(days=days)
    after = sorted((i for i in customer_invs if i.date and as_of < i.date <= end), key=lambda i: i.date)
    bought = sum(i.total for i in after)
    late_then = [i for i in customer_invs if i.date and i.date <= as_of
                 and i.total - paid_by(i, as_of) > OPEN and is_overdue(i.date, group, as_of)]
    still_owing = sum(max(0.0, i.total - paid_by(i, end)) for i in late_then)
    usual_window = (usual_month or 0) * days / 30
    stopped = not after
    slowed = (not stopped) and (usual_month or 0) >= MIN_MONTH and bought < 0.5 * usual_window
    still_overdue = still_owing > 1000
    return {
        "window_days": days,
        "ordered_again": bool(after),
        "days_to_next_order": (after[0].date - as_of).days if after else None,
        "bought": round(bought),
        "usual_for_window": round(usual_window),
        "still_overdue_after": round(still_owing),
        "stopped": stopped,
        "slowed": slowed,
        "still_overdue": still_overdue,
        "problem": stopped or slowed or still_overdue,
        "label": ("Stopped ordering" if stopped else "Bought much less" if slowed else "Kept buying")
                 + (" · overdue not cleared" if still_overdue else ""),
    }


def active_customers(book: Book, by_customer: dict[int, list[Inv]], as_of: date) -> list[int]:
    """Customers worth judging on as_of: at least 2 order days in the year before it."""
    year_ago = as_of - timedelta(days=365)
    out = []
    for cid, invs in by_customer.items():
        days = {i.date for i in invs if i.date and year_ago < i.date <= as_of}
        if len(days) >= 2:
            out.append(cid)
    return sorted(out)


def median_or_none(values: list[float]):
    return median(values) if values else None
