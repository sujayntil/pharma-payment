import io
import json
import os
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest import mock

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.database import Base, get_db
from app.health import backtest
from app.health.facts import fact_sheet, outcome
from app.health.reviewer import ConfigError, Gemini, numbers_ok, rules_review
from app.insights import Book
from app.routers import auth, health
from app.security import hash_password

IST = timezone(timedelta(hours=5, minutes=30))
AS_OF = date(2026, 8, 31)


def at(day: date) -> datetime:
    """Noon India time on `day`, stored as naive UTC like the app does."""
    return datetime(day.year, day.month, day.day, 12, tzinfo=IST).astimezone(timezone.utc).replace(tzinfo=None)


class HealthTests(unittest.TestCase):
    """Customer-health back-test: exact facts as of a past day, the reviewer's
    checks (retries, fallback models, number check, safety floors), and the
    Admin-only back-test run and report."""

    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, autoflush=False)
        with self.Session() as db:
            db.add_all([
                models.User(name="Sujay", employee_code="ADMIN01", role="ADMIN", password_hash=hash_password("admin-pass")),
                models.User(name="Rahul", employee_code="MR001", role="MR", password_hash=hash_password("rahul-pass")),
            ])
            db.commit()
            rahul = db.query(models.User).filter_by(employee_code="MR001").one()
            self.ids = {}
            for name, kind in (("Palak Medical", "Chemist"), ("Steady Chemist", "Chemist"),
                               ("Shree Medico", "Chemist"), ("City Care", "Hospital")):
                c = models.Customer(name=name, type=kind, mr_id=rahul.id)
                db.add(c)
                db.commit()
                self.ids[name] = c.id
            start = AS_OF - timedelta(days=360)
            n = 0

            def bill(cid, day, amount, paid_after=20, bounce=False):
                nonlocal n
                n += 1
                inv = models.Invoice(invoice_number=f"B{n}", invoice_date=day, customer_id=cid, mr_id=rahul.id,
                                     total_amount=amount, paid_amount=0, pending_amount=amount, status="UNPAID")
                db.add(inv)
                db.flush()
                if paid_after is not None:
                    pay = models.Payment(invoice_id=inv.id, amount=amount, mode="UPI", payment_date=at(day + timedelta(days=paid_after)))
                    db.add(pay)
                    db.flush()
                    if bounce:
                        db.add(models.Payment(invoice_id=inv.id, amount=-amount, mode="Reversal", reversal_of_id=pay.id,
                                              reason="Cheque bounced", payment_date=at(day + timedelta(days=paid_after + 2))))
            day = start
            while day <= AS_OF + timedelta(days=60):
                # Palak: every 14 days until 41 days before AS_OF, then nothing ever again.
                if day <= AS_OF - timedelta(days=41):
                    bill(self.ids["Palak Medical"], day, 14000)
                # Steady: every 14 days throughout.
                bill(self.ids["Steady Chemist"], day, 10000)
                # Shree: every 14 days, half-size bills in the last 3 months and after.
                bill(self.ids["Shree Medico"], day, 4000 if day > AS_OF - timedelta(days=90) else 11000)
                day += timedelta(days=14)
            # City Care: monthly, recent bills unpaid, two bounced cheques.
            d2 = start
            while d2 <= AS_OF:
                old = d2 < AS_OF - timedelta(days=150)
                bill(self.ids["City Care"], d2, 20000, paid_after=30 if old else None)
                d2 += timedelta(days=30)
            bill(self.ids["City Care"], AS_OF - timedelta(days=120), 5000, paid_after=10, bounce=True)
            bill(self.ids["City Care"], AS_OF - timedelta(days=100), 5000, paid_after=10, bounce=True)
            db.commit()
        os.environ.pop("GEMINI_API_KEY", None)

    def tearDown(self):
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def sheets(self):
        with self.Session() as db:
            book = Book(db)
        by = {}
        for inv in book.invoices.values():
            by.setdefault(inv.customer_id, []).append(inv)
        return book, by

    # ------------------------------------------------------------ facts

    def test_fact_sheet_is_exact_and_has_no_name(self):
        book, by = self.sheets()
        palak = fact_sheet(book, self.ids["Palak Medical"], by[self.ids["Palak Medical"]], AS_OF)
        self.assertEqual(palak["customer"], f"C{self.ids['Palak Medical']}")
        self.assertNotIn("Palak", json.dumps(palak))
        self.assertEqual(palak["ordering"]["typical_gap_days"], 14)
        self.assertGreaterEqual(palak["ordering"]["days_since_last_order"], 41)
        self.assertEqual(palak["money"]["overdue"], 0)
        city = fact_sheet(book, self.ids["City Care"], by[self.ids["City Care"]], AS_OF)
        self.assertEqual(city["paying"]["bounced_or_reversed_payments_6_months"], 2)
        self.assertGreater(city["money"]["oldest_days_past_credit"], 60)     # hospitals get 40 days' credit
        shree = fact_sheet(book, self.ids["Shree Medico"], by[self.ids["Shree Medico"]], AS_OF)
        self.assertEqual(shree["order_size"]["average_bill_last_3_months"], 4000)

    def test_as_of_sees_nothing_from_later(self):
        book, by = self.sheets()
        steady = fact_sheet(book, self.ids["Steady Chemist"], by[self.ids["Steady Chemist"]], AS_OF)
        self.assertEqual(steady["monthly_buying_last_12_months"][-1]["month"], "2026-08")
        self.assertLessEqual(steady["ordering"]["days_since_last_order"], 14)

    def test_outcome_reads_what_happened_after(self):
        book, by = self.sheets()
        palak = outcome(by[self.ids["Palak Medical"]], "Chemist", AS_OF, 28000, 60)
        self.assertTrue(palak["stopped"] and palak["problem"])
        steady = outcome(by[self.ids["Steady Chemist"]], "Chemist", AS_OF, 21000, 60)
        self.assertFalse(steady["problem"])

    # ------------------------------------------------------------ rules + checks

    def test_rules_review_bands(self):
        book, by = self.sheets()
        band = lambda name: rules_review(fact_sheet(book, self.ids[name], by[self.ids[name]], AS_OF))["band"]
        self.assertEqual(band("Steady Chemist"), "healthy")
        self.assertIn(band("Palak Medical"), ("at_risk", "critical"))
        self.assertIn(band("Shree Medico"), ("watch", "at_risk"))
        self.assertIn(band("City Care"), ("at_risk", "critical"))

    def test_number_check(self):
        facts = {"money": {"overdue": 18400}, "usual_month": 28000, "ordering": {"days_since_last_order": 41}}
        self.assertTrue(numbers_ok(["₹18,400 overdue, no order for 41 days, usually 28k a month."], facts))
        self.assertFalse(numbers_ok(["₹55,000 overdue."], facts))          # invented amount

    # ------------------------------------------------------------ Gemini client

    def gemini_with(self, handler, models=("main-model", "backup-model")):
        transport = httpx.MockTransport(handler)
        return Gemini(key="test-key", models=list(models), sleep=lambda s: None, fake=False,
                      client=httpx.Client(transport=transport))

    def answer(self, **change):
        body = {"measures": {"buying": "weak", "ordering": "bad", "paying": "good", "risk": "good"},
                "band": "critical", "score": 22, "reasons": ["stopped_ordering"],
                "factors": [{"text": "No order for 41 days", "impact": -30}],
                "line": "No order for 41 days after ordering every 14 days.", "mr_line": "Ask why orders stopped.",
                "story": "This customer ordered every 14 days and has now gone quiet.", "confidence": "high"}
        body.update(change)
        return {"candidates": [{"content": {"parts": [{"text": json.dumps(body)}]}}],
                "usageMetadata": {"promptTokenCount": 1000, "candidatesTokenCount": 200}, "modelVersion": "main-model-001"}

    def palak_facts(self):
        book, by = self.sheets()
        return fact_sheet(book, self.ids["Palak Medical"], by[self.ids["Palak Medical"]], AS_OF)

    def test_busy_model_falls_back_to_next(self):
        calls = []

        def handler(request):
            calls.append(request.url.path)
            if "main-model" in request.url.path:
                return httpx.Response(503, json={"error": {"message": "high demand"}})
            return httpx.Response(200, json=self.answer())
        result = self.gemini_with(handler).review(self.palak_facts())
        self.assertEqual((result.source, result.review["band"]), ("ai", "critical"))
        self.assertEqual(sum(1 for c in calls if "main-model" in c), 3)        # retried, then moved on
        self.assertGreater(result.cost_inr, 0)

    def test_invented_numbers_are_replaced(self):
        result = self.gemini_with(lambda r: httpx.Response(200, json=self.answer(line="₹99,999 lost this year."))).review(self.palak_facts())
        self.assertFalse(result.text_checked)
        self.assertNotIn("99,999", result.review["line"])
        self.assertEqual(result.review["band"], "critical")                    # judgement kept, text replaced

    def test_safety_floor_and_bad_answers(self):
        book, by = self.sheets()
        city = fact_sheet(book, self.ids["City Care"], by[self.ids["City Care"]], AS_OF)
        result = self.gemini_with(lambda r: httpx.Response(200, json=self.answer(band="healthy", score=90, line="Fine.",
                                                                                 story="Fine.", factors=[]))).review(city)
        self.assertTrue(result.floored)
        self.assertEqual(result.review["band"], "at_risk")
        self.assertLessEqual(result.review["score"], 54)                       # score always inside its band
        broken = self.gemini_with(lambda r: httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "not json"}]}}]})).review(city)
        self.assertEqual(broken.source, "rules")                               # never breaks

    def test_rejected_key_stops(self):
        with self.assertRaises(ConfigError):
            self.gemini_with(lambda r: httpx.Response(403, json={"error": {"message": "API key not valid"}})).review(self.palak_facts())

    # ------------------------------------------------------------ the run (Admin only)

    def client(self):
        app = FastAPI()
        app.include_router(auth.router)
        app.include_router(health.router)

        def db_override():
            db = self.Session()
            try:
                yield db
            finally:
                db.close()
        app.dependency_overrides[get_db] = db_override
        patcher = mock.patch.object(health, "session_factory", self.Session)
        patcher.start()
        self.addCleanup(patcher.stop)
        return TestClient(app)

    def login(self, c, code, pw):
        r = c.post("/auth/login", data={"username": code, "password": pw})
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    def test_backtest_run_summary_and_report(self):
        c = self.client()
        admin = self.login(c, "ADMIN01", "admin-pass")
        mr = self.login(c, "MR001", "rahul-pass")
        self.assertEqual(c.get("/admin/health/backtests", headers=mr).status_code, 403)

        with mock.patch.dict(os.environ, {"HEALTH_AI_FAKE": ""}):
            off = c.get("/admin/health/backtests", headers=admin).json()
            self.assertFalse(off["ready"])
            self.assertEqual(c.post("/admin/health/backtests", json={"as_of": AS_OF.isoformat()}, headers=admin).status_code, 409)

        with mock.patch.dict(os.environ, {"HEALTH_AI_FAKE": "1"}):
            too_recent = c.post("/admin/health/backtests", json={"as_of": date.today().isoformat()}, headers=admin)
            self.assertEqual(too_recent.status_code, 422)
            started = c.post("/admin/health/backtests", json={"as_of": AS_OF.isoformat(), "sample": 0}, headers=admin)
            self.assertEqual(started.status_code, 200, started.text)
            run = c.get(f"/admin/health/backtests/{started.json()['id']}", headers=admin).json()
        self.assertEqual(run["status"], "done", run)
        with self.Session() as db:
            for r in db.get(models.HealthBacktestRun, run["id"]).rows:
                band, score = r["review"]["band"], r["review"]["score"]
                self.assertTrue({"critical": score <= 34, "at_risk": 35 <= score <= 54, "watch": 55 <= score <= 74,
                                 "healthy": score >= 75, "not_enough_data": True}[band], (band, score))
        self.assertEqual(run["total"], 4)
        s = run["summary"]
        self.assertGreaterEqual(s["problems"], 2)                 # Palak stopped; City Care still overdue
        self.assertGreaterEqual(s["ai"]["caught"], 2)
        self.assertEqual(c.get(f"/admin/health/backtests/{run['id']}/export", headers=mr).status_code, 403)
        report = c.get(f"/admin/health/backtests/{run['id']}/export", headers=admin)
        self.assertEqual(report.status_code, 200)
        wb = load_workbook(io.BytesIO(report.content))
        names = [r[0].value for r in wb["Customers"].iter_rows(min_row=2)]
        self.assertIn("Palak Medical", names)                      # names added on export only
        with self.Session() as db:
            stored = db.get(models.HealthBacktestRun, run["id"])
            self.assertNotIn("Palak", json.dumps([r["facts"] for r in stored.rows]))

    def test_one_run_at_a_time_and_stop(self):
        c = self.client()
        admin = self.login(c, "ADMIN01", "admin-pass")
        with self.Session() as db:
            db.add(models.HealthBacktestRun(as_of=AS_OF, status="running"))
            db.commit()
            rid = db.query(models.HealthBacktestRun).one().id
        with mock.patch.dict(os.environ, {"HEALTH_AI_FAKE": "1"}):
            self.assertEqual(c.post("/admin/health/backtests", json={"as_of": AS_OF.isoformat()}, headers=admin).status_code, 409)
        self.assertEqual(c.post(f"/admin/health/backtests/{rid}/stop", headers=admin).json()["status"], "stopping")


if __name__ == "__main__":
    unittest.main()
