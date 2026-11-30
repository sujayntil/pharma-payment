"""One rule for every "Collected" total: a reversed payment never counts.

A payment counts as what stayed with you: its amount minus anything later
reversed against it (a full reversal leaves 0, a partial one the rest). It
counts on its own payment date. The reversal entries themselves count 0, so
a bounced cheque disappears from Collected in every period instead of being
netted off in the week it bounced.

Old reversal entries without a link to the payment they undo (from before
links existed) keep their own negative amount, since there is nothing to
match them with.

Invoice balances (paid / pending) and customer ledgers are not affected:
they always show the full history.
"""
from sqlalchemy import case, func, select
from sqlalchemy.orm import aliased

from . import models

_Rev = aliased(models.Payment)

# Total reversed against each payment (a negative number, or 0).
REVERSED = (
    select(func.coalesce(func.sum(_Rev.amount), 0))
    .where(_Rev.reversal_of_id == models.Payment.id)
    .correlate(models.Payment)
    .scalar_subquery()
)

# What this payment row adds to Collected.
KEPT = case(
    (models.Payment.reversal_of_id.isnot(None), 0),
    else_=models.Payment.amount + REVERSED,
)


def kept_sum():
    """SUM(...) for any query over Payment rows: Collected under the rule."""
    return func.coalesce(func.sum(KEPT), 0)


def kept_amounts(rows) -> dict[int, float]:
    """In memory: {payment id: what it adds to Collected} for (id, amount,
    reversal_of_id) rows covering a payment and its reversals."""
    rows = list(rows)
    reversed_by: dict[int, float] = {}
    for pid, amount, rev_of in rows:
        if rev_of is not None:
            reversed_by[rev_of] = reversed_by.get(rev_of, 0.0) + float(amount or 0)
    return {
        pid: 0.0 if rev_of is not None else round(float(amount or 0) + reversed_by.get(pid, 0.0), 2)
        for pid, amount, rev_of in rows
    }
