"""Customer health: each customer judged against their OWN buying history.

Retail and distribution teams call this RFM (recency, frequency, monetary):
how recently a customer bought, how often they usually buy, and how much.
Every flag is explainable in one plain sentence, and nothing is guessed for
customers without enough history.

Rules (as of today):
* Ordering rhythm: the gaps between a customer's order days over the last
  12 months. "Usual range" = middle half of those gaps (25th-75th percentile),
  needs 3+ order days.
* Not ordering: days since the last order are well past the usual range:
  more than max(1.5 x top of range, typical gap + 14, 21) days. With only two
  orders so far, no order for 60+ days. Customers silent for over a year are
  history, not follow-ups.
* Buying less / more: purchases per 30 days in a recent window (60 days, or
  two of their order cycles, up to 120) against the window before it. Flags
  only when the usual month is at least Rs 2,000, the change is at least
  Rs 2,000 a month and below 60% (less) or above 140% (more) of usual.
* Rows: buying problems first, then paying late only; biggest money first.
* Paying late: money past the credit period (credit.py: 40 days, 60 for
  distributors), or 2+ bounced / reversed payments in 6 months while owing.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from statistics import median

from .credit import credit_days, days_past_credit, is_overdue

MIN_MONTH = 2000          # ignore customers who usually buy less than this a month
MIN_CHANGE = 2000         # and changes smaller than this a month
LESS_RATIO = 0.6
MORE_RATIO = 1.4
OPEN = 0.5


def _hundreds(value: float) -> float:
    """Monthly figures are estimates: show them to the nearest Rs 100."""
    return float(round(value / 100) * 100)


def _pct(sorted_values: list[int], q: float) -> int:
    """Simple percentile of a sorted list (nearest rank)."""
    index = min(len(sorted_values) - 1, max(0, round(q * (len(sorted_values) - 1))))
    return sorted_values[index]


def profile(invs: list, group: str | None, today: date) -> dict:
    """Buying habit of one customer from their invoices (any order)."""
    dated = [i for i in invs if i.date and i.date <= today]
    days = sorted({i.date for i in dated})
    out = {"orders": len(days), "last_order": days[-1] if days else None,
           "days_since": (today - days[-1]).days if days else None,
           "gap_low": None, "gap_high": None, "gap": None, "next_expected": None,
           "usual_month": None, "recent_month": None, "quiet": False, "less": False, "more": False}
    if not days:
        return out

    year_ago = today - timedelta(days=365)
    recent_days = [d for d in days if d >= year_ago]
    gaps = sorted((b - a).days for a, b in zip(recent_days, recent_days[1:]))
    if len(gaps) >= 2:
        out["gap"] = round(median(gaps))
        out["gap_low"], out["gap_high"] = _pct(gaps, 0.25), _pct(gaps, 0.75)
        out["next_expected"] = days[-1] + timedelta(days=out["gap"])
        limit = max(round(out["gap_high"] * 1.5), out["gap"] + 14, 21)
        out["quiet"] = out["days_since"] > limit and days[-1] >= year_ago
    elif len(days) == 2:
        out["quiet"] = 60 < out["days_since"] and days[-1] >= year_ago

    # Purchases per 30 days: recent window vs the window before it.
    window = max(60, min(2 * (out["gap"] or 0), 120))
    split = today - timedelta(days=window)
    history = (split - days[0]).days
    if history >= 30:
        base_len = min(2 * window, history)
        base_start = split - timedelta(days=base_len)
        recent = sum(i.total for i in dated if i.date > split)
        base = sum(i.total for i in dated if base_start < i.date <= split)
        out["recent_month"] = round(recent / window * 30, 2)
        out["usual_month"] = round(base / base_len * 30, 2)
        usual, now = out["usual_month"], out["recent_month"]
        if usual >= MIN_MONTH and not out["quiet"]:
            out["less"] = now < usual * LESS_RATIO and usual - now >= MIN_CHANGE
            out["more"] = now > usual * MORE_RATIO and now - usual >= MIN_CHANGE
    if out["usual_month"] is None and len(recent_days) >= 2:
        # Short history: average month over the time they have been buying.
        span = max(30, (recent_days[-1] - recent_days[0]).days + (out["gap"] or 30))
        out["usual_month"] = round(sum(i.total for i in dated if i.date >= year_ago) / span * 30, 2)
    return out


# ---------- Customers to watch: ordering rhythm ----------
# Only for Insights > Customers to watch. `profile` above (MR screens, the
# customer panel) keeps its own rules.
#
# * Order days: bills on the same day are one order. Last 12 months.
# * Small top-up: an order under a quarter of the customer's usual (median)
#   order. Still drawn, but it does not count as "ordered again".
# * Usual gap (4+ real orders): weighted median of the gaps between counted
#   orders (the newer half counts double). Irregular: the 90th-percentile gap
#   is well above the median, then "usually within N days" (that gap).
# * Few orders (2-3 real orders): their longest gap so far, at least 14 days.
#   Only the customer's own orders are used, never other customers'.
# * Stocking up: when the last order (with any order just before it, within a
#   third of the usual gap) is bigger than the usual order, the next order is
#   expected later, in proportion, at most 2x the usual gap.
# * Due: 3 days past the expected date. Late: 7 days past it, or half the gap
#   if that is longer.
# * Others (not in All or the totals): Stopped (quiet 3x the gap or 90+ days),
#   Small buyer (under Rs 2,000 a month), One order (single order, 30+ days ago).
# * Overdue: money past the credit period (credit.py).
SMALL_ORDER = 0.25
MAX_STOCK_UP = 2.0
OWN_GAPS = 3          # 4+ real orders: judged by their own usual gap
FEW_MIN_GAP = 14      # 2-3 real orders: their longest gap, at least this
DUE_AFTER = 3         # days past the expected date
LATE_AFTER = 7        # days past it (or half the gap, if longer)
ONE_ORDER_AFTER = 30  # one order only: listed under Others after this
STRIP_DAYS = 183


def _weighted_median(gaps: list[int]) -> int:
    """Median where the newer half of the gaps counts twice."""
    half = len(gaps) // 2
    values = sorted(g for k, g in enumerate(gaps) for _ in range(2 if k >= half else 1))
    return round(median(values))


def _order_days(invs: list, today: date) -> list[tuple[date, float]]:
    year_ago = today - timedelta(days=365)
    days = defaultdict(float)
    for i in invs:
        if i.date and year_ago <= i.date <= today:
            days[i.date] += i.total
    return sorted(days.items())


def _rhythm(days: list[tuple[date, float]]) -> dict:
    """Usual bill, which orders are small top-ups, and the usual gap (own history)."""
    usual_bill = median(a for _d, a in days) if days else 0
    small = {d for d, a in days if len(days) >= 3 and a < usual_bill * SMALL_ORDER}
    counted = [(d, a) for d, a in days if d not in small]
    gaps = [(b[0] - a[0]).days for a, b in zip(counted, counted[1:])]
    out = {"usual_bill": usual_bill, "small": small, "counted": counted, "gaps": gaps, "gap": None, "within": None}
    if len(gaps) >= OWN_GAPS:
        out["gap"] = max(1, _weighted_median(gaps))
        p90 = _pct(sorted(gaps), 0.9)
        if p90 >= out["gap"] * 1.6 and p90 - out["gap"] >= 7:
            out["within"] = p90
    return out


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def follow_ups(book, invs: list, today: date) -> dict:
    """Customers to watch: not ordering (against their own rhythm) and overdue
    (past the credit period), with a plain reason and Rs at stake.
    `growing` (buying more than usual) is kept for later use."""
    by_customer = defaultdict(list)
    for i in invs:
        if i.customer_id:
            by_customer[i.customer_id].append(i)

    rows, others, growing = [], [], []
    for cid, mine in by_customer.items():
        c = book.customers.get(cid)
        group = c.group if c else None
        days = _order_days(mine, today)
        r = _rhythm(days)
        base = {"customer_id": cid, "name": c.name if c else "—", "type": group or "Other",
                "mr": book.mr_names.get(c.mr_id) if c and c.mr_id else None}
        reasons, score = [], 0.0
        shown = [{"date": d.isoformat(), "amount": round(a, 2), "small": d in r["small"]}
                 for d, a in days if (today - d).days <= STRIP_DAYS]

        counted = r["counted"]
        usual_month = 0.0
        if len(counted) >= 2:
            first, last = counted[0][0], counted[-1][0]
            few = r["gap"] is None
            gap = max(max(r["gaps"]), FEW_MIN_GAP) if few else r["gap"]
            within = r["within"]
            base_gap = within or gap
            span = max(30, (last - first).days + gap)
            usual_month = sum(a for _d, a in counted) / span * 30
            # Stocking up: the last order (and any just before it) vs the usual order.
            cluster = sum(a for d, a in counted if (last - d).days <= gap / 3)
            stock = min(MAX_STOCK_UP, max(1.0, cluster / r["usual_bill"])) if r["usual_bill"] else 1.0
            expected_gap = round(base_gap * stock)
            expected = last + timedelta(days=expected_gap)
            days_since = (today - last).days
            over = days_since - expected_gap
            if over >= DUE_AFTER:
                stage = "late" if over >= max(LATE_AFTER, round(base_gap / 2)) else "due"
                if few:
                    longest = max(r["gaps"])
                    habit = f"Longest gap so far {longest} days" if gap == longest else f"Orders close together, judged on {gap} days"
                else:
                    habit = f"Usually within {within} days" if within else f"Usually every ~{gap} days"
                tail = _plural(over, "day") + " late" if stage == "late" else f"due {_plural(over, 'day')} ago"
                why = {
                    "kind": "quiet", "stage": stage, "text": f"No order for {days_since} days",
                    "sub": f"{habit} · {tail}", "few": few,
                    "amount": _hundreds(usual_month), "unit": "usual / month",
                    "days_since": days_since, "gap": gap, "within": within,
                    "last_order": last.isoformat(), "expected": expected.isoformat(), "days_late": over,
                    "orders": len(counted), "usual_bill": _hundreds(r["usual_bill"]), "history": shown,
                }
                stopped = days_since > max(3 * expected_gap, 90)
                if stopped or usual_month < MIN_MONTH:
                    others.append({**base, "reasons": [{**why, "kind": "other", "tag": "stopped" if stopped else "small",
                                                        "sub": why["sub"] if stopped else f"{habit} · ₹{_hundreds(usual_month):,.0f} a month"}],
                                   "score": _hundreds(usual_month), "usual_month": _hundreds(usual_month)})
                else:
                    reasons.append(why)
                    score = max(score, usual_month * ((1 + min(over / max(expected_gap, 1), 2)) if stage == "late" else 0.5))
        elif len(counted) == 1:
            last, amount = counted[0]
            days_since = (today - last).days
            if days_since >= ONE_ORDER_AFTER:
                others.append({**base, "score": round(amount, 2), "usual_month": 0, "reasons": [{
                    "kind": "other", "tag": "one", "text": f"One order, {days_since} days ago",
                    "sub": f"Only order on {last.day} {last.strftime('%b')} · ₹{amount:,.0f}",
                    "amount": round(amount, 2), "unit": "one order", "days_since": days_since,
                    "last_order": last.isoformat(), "expected": None, "orders": 1,
                    "usual_bill": round(amount, 2), "history": shown, "few": True, "gap": None, "within": None,
                }]})

        late = [i for i in mine if i.pending > OPEN and is_overdue(i.date, group, today)]
        overdue = sum(i.pending for i in late)
        if overdue > OPEN:
            oldest = min(late, key=lambda i: i.date)
            past = days_past_credit(oldest.date, group, today)
            credit = credit_days(group)
            reasons.append({
                "kind": "overdue", "text": "Due today" if past == 0 else f"{_plural(past, 'day')} past credit",
                "sub": f"Oldest bill {(today - oldest.date).days} days · {_plural(len(late), 'bill')} unpaid",
                "amount": round(overdue, 2), "unit": "overdue",
                "credit_days": credit, "days_past": past, "bill_age": (today - oldest.date).days, "bills": len(late),
            })
            score = max(score, overdue * (1 + min(past / credit, 2)))

        if reasons:
            rows.append({**base, "reasons": reasons, "score": round(score, 2),
                         "overdue": round(overdue, 2), "usual_month": _hundreds(usual_month)})

        p = profile(mine, group, today)
        if p["more"]:
            growing.append({**base, "change": _hundreds(p["recent_month"] - p["usual_month"]),
                            "recent_month": _hundreds(p["recent_month"]), "usual_month": _hundreds(p["usual_month"])})

    # Most money x most late first.
    rows.sort(key=lambda x: -x["score"])
    growing.sort(key=lambda x: -x["change"])
    quiet = [x for x in rows if any(y["kind"] == "quiet" for y in x["reasons"])]
    counts = {"quiet": len(quiet), "overdue": sum(1 for x in rows if x["overdue"] > OPEN)}
    totals = {"quiet_month": _hundreds(sum(x["usual_month"] for x in quiet)),
              "overdue": round(sum(x["overdue"] for x in rows), 2)}
    others.sort(key=lambda x: -x["score"])
    counts["others"] = len(others)
    return {"rows": rows, "counts": counts, "totals": totals, "others": others, "growing": growing}
