"""One rule for Collected everywhere: a reversed payment never counts.

Scenario (the real case that prompted it): a Rs 13,900 payment on 15 Nov is
reversed on 28 Nov; three other payments come in during 23-29 Nov.
That week must show Rs 14,288 (not 14,288 - 13,900 = 388), and the week of
15 Nov must not count the 13,900 either.
"""
import unittest
from datetime import date, datetime
from io import BytesIO

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.collected import kept_amounts
from app.database import Base, get_db
from app.deps import get_current_user, require_admin
from app.insights import Filters, invoice_list, summary
from app.routers import admin


def ist_noon(d):  # 12:00 IST stored as naive UTC (06:30)
    return datetime(d.year, d.month, d.day, 6, 30)


class CollectedRuleTests(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(engine)
        self.db = sessionmaker(bind=engine)()
        self.admin = models.User(name="Sujay", employee_code="ADM", role="ADMIN", password_hash="x")
        self.mr = models.User(name="Faiyaz", employee_code="MR1", role="MR", password_hash="x")
        self.db.add_all([self.admin, self.mr])
        self.db.flush()
        cust = models.Customer(name="Roots Pharmacy", type="Chemist", mr_id=self.mr.id)
        self.db.add(cust)
        self.db.flush()

        def bill(no, total):
            inv = models.Invoice(invoice_number=no, customer_id=cust.id, mr_id=self.mr.id, invoice_date=date(2026, 10, 1),
                                 total_amount=total, paid_amount=0, pending_amount=total, status="UNPAID")
            self.db.add(inv)
            self.db.flush()
            return inv

        a = bill("A626", 13900)
        bounced = models.Payment(invoice_id=a.id, amount=13900, mode="Cheque", payment_date=ist_noon(date(2026, 11, 15)),
                                 collected_by=self.mr.id)
        self.db.add(bounced)
        self.db.flush()
        self.db.add(models.Payment(invoice_id=a.id, amount=-13900, mode="Reversal", reversal_of_id=bounced.id,
                                   payment_date=ist_noon(date(2026, 11, 28)), collected_by=self.admin.id, reason="Cheque bounced"))
        for no, amt, day in [("A611", 4080, 28), ("A625", 5424, 27), ("A982", 4784, 27)]:
            inv = bill(no, amt)
            self.db.add(models.Payment(invoice_id=inv.id, amount=amt, mode="Cheque",
                                       payment_date=ist_noon(date(2026, 11, day)), collected_by=self.mr.id))
        self.db.commit()

        app = FastAPI()
        app.include_router(admin.router)
        app.dependency_overrides[get_db] = lambda: self.db
        app.dependency_overrides[get_current_user] = lambda: self.admin
        app.dependency_overrides[require_admin] = lambda: self.admin
        self.client = TestClient(app)
        self.week = {"date_from": "2026-11-23", "date_to": "2026-11-29"}
        self.earlier = {"date_from": "2026-11-09", "date_to": "2026-11-15"}

    def tearDown(self):
        self.db.close()

    def test_dashboard(self):
        week = self.client.get("/admin/dashboard", params=self.week).json()
        earlier = self.client.get("/admin/dashboard", params=self.earlier).json()
        collected = lambda d: d.get("collected", d.get("kpis", {}).get("collected"))
        self.assertEqual(collected(week), 14288)
        self.assertEqual(collected(earlier), 0)

    def test_collections_page_and_export(self):
        data = self.client.get("/admin/collections", params=self.week).json()
        self.assertEqual(data["total_amount"], 14288)
        self.assertEqual(data["total_count"], 4)  # the reversal is still listed
        earlier = self.client.get("/admin/collections", params=self.earlier).json()
        self.assertEqual(earlier["total_amount"], 0)
        self.assertTrue(earlier["rows"][0]["fully_reversed"])

        ws = load_workbook(BytesIO(self.client.get("/admin/collections/export", params=self.week).content)).active
        self.assertIn("Collected ₹14,288", ws["A4"].value)
        self.assertIn("1 reversed entry not counted", ws["A4"].value)

    def test_insights(self):
        week = summary(self.db, date(2026, 11, 23), date(2026, 11, 29), Filters())
        self.assertEqual(week["kpis"]["collected"]["value"], 14288)
        drill = invoice_list(self.db, "collected", date(2026, 11, 23), date(2026, 11, 29), Filters())
        self.assertEqual(round(drill["total"], 2), 14288)
        greyed = [r for r in drill["items"] if r["not_counted"]]
        self.assertEqual([(r["invoice_number"], r["original"]) for r in greyed], [("A626", -13900)])

    def test_partial_reversal_keeps_the_rest(self):
        kept = kept_amounts([(1, 10000, None), (2, -4000, 1), (3, -500, None)])
        self.assertEqual(kept, {1: 6000, 2: 0, 3: -500})  # 3 = old unlinked reversal


if __name__ == "__main__":
    unittest.main()
