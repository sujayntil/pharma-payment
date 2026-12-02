"""Customer health, step 3: the back-test.

Pick a past day D (at least `window` days ago). For a sample of the customers
who were active then, build each fact sheet as of D, let the AI judge it,
and replay today's follow-up rules as of D too. Then look at what really
happened in the `window` days after D (stopped / bought much less / overdue
not cleared). The summary says how many real problems each method caught,
missed, and how many alarms were false. Nothing is saved to customers.

Runs in the background on the server (it needs Gemini, which only the
server can reach). Admins start it, watch progress, stop it, and download an
Excel report. A cost cap stops it before spending more than allowed.
"""
from __future__ import annotations

import io
import random
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from sqlalchemy.orm import Session

from .. import models
from ..customer_health import follow_ups
from ..excel_export import _safe
from ..insights import Book
from .facts import active_customers, as_of_view, fact_sheet, outcome
from .reviewer import REASONS, SEVERITY, ConfigError, Gemini

FLAGGED = ("at_risk", "critical")
BAND_LABEL = {"healthy": "Healthy", "watch": "Watch", "at_risk": "At risk", "critical": "Critical",
              "not_enough_data": "Not enough data"}
LEVEL_LABEL = {"good": "Good", "slipping": "Slipping", "weak": "Weak", "bad": "Bad", "unknown": "—"}
WORKERS = 4


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _verdict(flagged: bool, problem: bool) -> str:
    return ("Caught" if problem else "False alarm") if flagged else ("Missed" if problem else "Correct (fine)")


def summarize(rows: list[dict]) -> dict:
    """How the AI and the old rules did against what really happened."""
    def score(key: str) -> dict:
        c = Counter(r[key] for r in rows)
        caught, missed, false = c["Caught"], c["Missed"], c["False alarm"]
        flagged = caught + false
        problems = caught + missed
        return {"caught": caught, "missed": missed, "false_alarms": false, "flagged": flagged,
                "catch_rate": round(100 * caught / problems) if problems else None,
                "precision": round(100 * caught / flagged) if flagged else None}
    kinds = Counter()
    for r in rows:
        o = r["outcome"]
        if o["stopped"]:
            kinds["stopped"] += 1
        elif o["slowed"]:
            kinds["slowed"] += 1
        if o["still_overdue"]:
            kinds["still_overdue"] += 1
    bands = Counter(r["review"]["band"] for r in rows)
    return {"customers": len(rows), "problems": sum(1 for r in rows if r["outcome"]["problem"]),
            "problem_kinds": dict(kinds), "ai": score("result_ai"), "old": score("result_old"),
            "bands": {b: bands.get(b, 0) for b in ("critical", "at_risk", "watch", "healthy", "not_enough_data")},
            "texts_replaced": sum(1 for r in rows if not r.get("text_checked", True)),
            "floored": sum(1 for r in rows if r.get("floored"))}


def prepare(db: Session, as_of, sample: int, seed: int, window: int) -> tuple[list[dict], set[int]]:
    """Fact sheets, old-rule flags and real outcomes for the chosen customers."""
    book = Book(db)
    by_customer = defaultdict(list)
    for inv in book.invoices.values():
        if inv.customer_id:
            by_customer[inv.customer_id].append(inv)
    pool = active_customers(book, by_customer, as_of)
    chosen = sorted(random.Random(seed).sample(pool, sample)) if sample and len(pool) > sample else pool
    # Today's follow-up rules replayed on that day (money as it stood then).
    then = [v for cid in chosen for v in as_of_view(by_customer[cid], as_of)]
    old = {r["customer_id"]: [x["kind"] for x in r["reasons"]] for r in follow_ups(book, then, as_of)["rows"]}
    items = []
    for cid in chosen:
        facts = fact_sheet(book, cid, by_customer[cid], as_of)
        group = book.customers[cid].group if cid in book.customers else "Other"
        items.append({"customer_id": cid, "facts": facts,
                      "outcome": outcome(by_customer[cid], group, as_of, facts["usual_month"], window),
                      "old_flag": cid in old, "old_reasons": old.get(cid, [])})
    return items, set(old)


def run(run_id: int, session_factory, gemini: Gemini | None = None) -> None:
    """Background job. Updates the run row as it goes; never raises."""
    gemini = gemini or Gemini()
    db = session_factory()
    try:
        row = db.get(models.HealthBacktestRun, run_id)
        if row is None:
            return
        try:
            items, _ = prepare(db, row.as_of, row.sample, run_id, row.window_days)
        except Exception as e:     # pragma: no cover - data problems
            row.status, row.error, row.finished_at = "failed", f"Could not read the books: {e}", _now()
            db.commit()
            return
        row.total, row.done, row.cost_inr = len(items), 0, 0.0
        db.commit()
        cap = row.cap_inr
        results, models_used, cost = [], Counter(), 0.0
        status = "done"
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            pending = {}
            queue = list(items)

            def submit():
                while queue and len(pending) < WORKERS * 2:
                    item = queue.pop(0)
                    pending[pool.submit(gemini.review, item["facts"])] = item
            submit()
            while pending:
                future = next(as_completed(list(pending)))
                item = pending.pop(future)
                try:
                    result = future.result()
                except ConfigError as e:
                    status = "failed"
                    row.error = f"Gemini refused the key or project: {e}"
                    queue.clear()
                    for f in pending:
                        f.cancel()
                    pending.clear()
                    break
                cost += result.cost_inr
                models_used[result.model if result.source == "ai" else "rules (AI unavailable)"] += 1
                review = result.review
                flagged = review["band"] in FLAGGED
                results.append({**item, "review": review, "source": result.source, "model": result.model,
                                "text_checked": result.text_checked, "floored": result.floored,
                                "result_ai": _verdict(flagged, item["outcome"]["problem"]),
                                "result_old": _verdict(item["old_flag"], item["outcome"]["problem"])})
                if len(results) % 5 == 0 or not pending:
                    db.refresh(row)
                    if row.status == "stopping":
                        status = "stopped"
                        queue.clear()
                    row.done, row.cost_inr = len(results), round(cost, 2)
                    db.commit()
                if cost >= cap and queue:
                    status = "capped"
                    queue.clear()
                submit()
        results.sort(key=lambda r: (-SEVERITY.get(r["review"]["band"], 0), -(r["facts"]["usual_month"] or 0)))
        row.rows = results
        row.summary = summarize(results)
        row.models_used = dict(models_used)
        row.done, row.cost_inr = len(results), round(cost, 2)
        row.status = status if row.status != "failed" else "failed"
        row.finished_at = _now()
        db.commit()
    except Exception as e:         # pragma: no cover - last resort, keep the row honest
        db.rollback()
        row = db.get(models.HealthBacktestRun, run_id)
        if row is not None:
            row.status, row.error, row.finished_at = "failed", str(e)[:500], _now()
            db.commit()
    finally:
        db.close()


def export_xlsx(db: Session, row: models.HealthBacktestRun) -> bytes:
    """The report: a summary sheet and one line per customer (names added here, never sent to the AI)."""
    names = {c.id: (c.name, c.mr_id) for c in db.query(models.Customer.id, models.Customer.name, models.Customer.mr_id)}
    mrs = {u.id: u.name for u in db.query(models.User.id, models.User.name)}
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    s = row.summary or {}
    bold = Font(bold=True)
    lines = [
        ("Customer health back-test", ""),
        ("As of", row.as_of.strftime("%d %b %Y")),
        ("Checked what happened in the next", f"{row.window_days} days"),
        ("Customers reviewed", s.get("customers", 0)),
        ("Real problems after that day", s.get("problems", 0)),
        ("  Stopped ordering", (s.get("problem_kinds") or {}).get("stopped", 0)),
        ("  Bought much less", (s.get("problem_kinds") or {}).get("slowed", 0)),
        ("  Overdue not cleared", (s.get("problem_kinds") or {}).get("still_overdue", 0)),
        ("", ""),
        ("", "AI health", "Old rules"),
    ]
    for label, key in (("Flagged (At risk / Critical vs follow-up list)", "flagged"), ("Caught real problems", "caught"),
                       ("Missed real problems", "missed"), ("False alarms", "false_alarms"),
                       ("Catch rate %", "catch_rate"), ("Alarms that were right %", "precision")):
        lines.append((label, (s.get("ai") or {}).get(key), (s.get("old") or {}).get(key)))
    lines += [("", ""), ("AI texts replaced by the number check", s.get("texts_replaced", 0)),
              ("Bands raised by safety floors", s.get("floored", 0)),
              ("Models used", ", ".join(f"{k}: {v}" for k, v in (row.models_used or {}).items())),
              ("Estimated cost (₹)", row.cost_inr), ("Status", row.status)]
    for line in lines:
        ws.append([_safe(x) for x in line])
    ws["A1"].font = Font(bold=True, size=14)
    for cell in ws[10]:
        cell.font = bold
    ws.column_dimensions["A"].width = 46
    ws.column_dimensions["B"].width = 18
    ws.column_dimensions["C"].width = 18

    ws2 = wb.create_sheet("Customers")
    head = ["Customer", "Type", "MR", "Usual / month", "AI band", "AI score", "Buying", "Ordering", "Paying", "Risk",
            "AI reasons", "AI line", "AI story", "Old rules flagged", "What happened", "Ordered again after (days)",
            "Bought in window", "Usual for window", "AI result", "Old rules result", "Model", "Texts checked"]
    ws2.append(head)
    fill = PatternFill("solid", fgColor="F1F3F5")
    for cell in ws2[1]:
        cell.font, cell.fill = bold, fill
    for r in row.rows or []:
        name, mr_id = names.get(r["customer_id"], (f"#{r['customer_id']}", None))
        rv, f, o = r["review"], r["facts"], r["outcome"]
        ws2.append([_safe(x) for x in [
            name, f["type"], mrs.get(mr_id, "—"), f["usual_month"], BAND_LABEL.get(rv["band"], rv["band"]), rv["score"],
            *(LEVEL_LABEL.get(rv["measures"][k], rv["measures"][k]) for k in ("buying", "ordering", "paying", "risk")),
            ", ".join(REASONS.get(x, x) for x in rv["reasons"]), rv["line"], rv["story"],
            "Yes" if r["old_flag"] else "No", o["label"], o["days_to_next_order"], o["bought"], o["usual_for_window"],
            r["result_ai"], r["result_old"], r["model"] or "rules", "Yes" if r.get("text_checked", True) else "Replaced",
        ]])
    widths = [30, 11, 14, 13, 13, 9, 10, 10, 10, 10, 30, 60, 80, 12, 30, 14, 14, 14, 14, 14, 22, 12]
    for i, w in enumerate(widths, start=1):
        ws2.column_dimensions[ws2.cell(row=1, column=i).column_letter].width = w
    for line in ws2.iter_rows(min_row=2):
        for cell in line[11:13]:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    ws2.freeze_panes = "B2"
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
