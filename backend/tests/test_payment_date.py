import unittest
from datetime import date, datetime, timedelta, timezone
from unittest import mock

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.database import Base, get_db
from app.routers import activity, admin, auth, invoices, payments
from app.security import hash_password

IST = timezone(timedelta(hours=5, minutes=30))


class PaymentDateTests(unittest.TestCase):
    """Admin-only "Change date" on a collection: any day from the bill date
    to today, reason required, batches move together, reversed ones can't,
    and it shows in the invoice history and the Audit log."""

    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, autoflush=False)
        self.today = datetime.now(IST).date()
        self.bill_day = self.today - timedelta(days=30)
        with self.Session() as db:
            db.add_all([
                models.User(name="Sujay", employee_code="ADMIN01", role="ADMIN", password_hash=hash_password("admin-pass")),
                models.User(name="Rahul", employee_code="MR001", role="MR", password_hash=hash_password("rahul-pass")),
            ])
            db.commit()
            rahul = db.query(models.User).filter_by(employee_code="MR001").one()
            customer = models.Customer(name="Palak Medical", mr_id=rahul.id)
            db.add(customer)
            db.commit()
            self.customer_id = customer.id
            for number in ("A1", "A2"):
                db.add(models.Invoice(invoice_number=number, invoice_date=self.bill_day, customer_id=customer.id, mr_id=rahul.id,
                                      total_amount=1000, paid_amount=0, pending_amount=1000, status="UNPAID"))
            db.commit()
            self.inv1, self.inv2 = [i.id for i in db.query(models.Invoice).order_by(models.Invoice.id)]

        for target in ("app.routers.payments.send_payment_notification", "app.routers.payments.send_batch_notification",
                       "app.routers.admin.send_office_payment_notification"):
            patcher = mock.patch(target)
            patcher.start()
            self.addCleanup(patcher.stop)

        app = FastAPI()
        for router in (activity, admin, auth, invoices, payments):
            app.include_router(router.router)

        def db_override():
            db = self.Session()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = db_override
        self.client = TestClient(app)
        self.admin = self.auth("ADMIN01", "admin-pass")
        self.rahul = self.auth("MR001", "rahul-pass")

    def tearDown(self):
        self.client.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def auth(self, code, password):
        response = self.client.post("/auth/login", data={"username": code, "password": password})
        self.assertEqual(response.status_code, 200, response.text)
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    def collect(self, invoice_id, amount=400):
        saved = self.client.post("/payments", json={"invoice_id": invoice_id, "amount": amount, "mode": "UPI"}, headers=self.rahul)
        self.assertEqual(saved.status_code, 200, saved.text)
        return saved.json()["payment_id"]

    def move(self, payment_id, day, reason="Cheque received a day earlier", headers=None):
        return self.client.patch(f"/admin/payments/{payment_id}/date", json={"payment_date": day.isoformat(), "reason": reason},
                                 headers=headers or self.admin)

    def local_day(self, payment_id):
        with self.Session() as db:
            stored = db.get(models.Payment, payment_id).payment_date
        return stored.replace(tzinfo=timezone.utc).astimezone(IST).date()

    def test_admin_moves_the_date_and_it_shows_in_history_and_audit(self):
        pid = self.collect(self.inv1)
        with self.Session() as db:
            before = db.get(models.Payment, pid).payment_date.replace(tzinfo=timezone.utc).astimezone(IST)
        new_day = self.today - timedelta(days=3)
        moved = self.move(pid, new_day)
        self.assertEqual(moved.status_code, 200, moved.text)
        with self.Session() as db:
            after = db.get(models.Payment, pid).payment_date.replace(tzinfo=timezone.utc).astimezone(IST)
        self.assertEqual(after.date(), new_day)
        self.assertEqual((after.hour, after.minute), (before.hour, before.minute))   # time of day kept

        events = self.client.get(f"/invoices/{self.inv1}/history", headers=self.rahul).json()["events"]
        line = next(e for e in events if e["type"] == "COLLECTED")
        self.assertEqual(line["date_changed_from"], before.date().isoformat())
        step = next(e for e in events if e["type"] == "DATE_CHANGED")
        self.assertEqual((step["old_date"], step["new_date"], step["reason"], step["actor"]["name"]),
                         (before.date().isoformat(), new_day.isoformat(), "Cheque received a day earlier", "Sujay"))

        feed = self.client.get("/admin/audit", headers=self.admin).json()["items"]
        entry = next(i for i in feed if i["action"] == "payment_date_changed")
        self.assertEqual((entry["invoice"]["number"], entry["customer"]["name"], entry["info"]["new_date"], entry["reason"]),
                         ("A1", "Palak Medical", new_day.isoformat(), "Cheque received a day earlier"))
        only = self.client.get("/admin/audit", params={"type": "collections"}, headers=self.admin).json()["items"]
        self.assertTrue(any(i["action"] == "payment_date_changed" for i in only))

    def test_mode_changes_now_show_in_the_audit_log(self):
        pid = self.collect(self.inv1)
        self.assertEqual(self.client.patch(f"/admin/payments/{pid}/mode", json={"mode": "Cash"}, headers=self.admin).status_code, 200)
        feed = self.client.get("/admin/audit", headers=self.admin).json()["items"]
        self.assertTrue(any(i["action"] == "payment_mode_changed" for i in feed))

    def test_mr_cannot_change_a_date(self):
        pid = self.collect(self.inv1)
        self.assertEqual(self.move(pid, self.today - timedelta(days=1), headers=self.rahul).status_code, 403)
        self.assertEqual(self.local_day(pid), self.today)

    def test_rules(self):
        pid = self.collect(self.inv1)
        self.assertEqual(self.move(pid, self.today + timedelta(days=1)).status_code, 422)          # future
        self.assertEqual(self.move(pid, self.bill_day - timedelta(days=1)).status_code, 422)      # before the bill
        self.assertEqual(self.move(pid, self.bill_day).status_code, 200)                          # the bill day itself is fine
        self.assertEqual(self.move(pid, self.today, reason="  ").status_code, 422)                # reason required
        self.assertEqual(self.move(pid, self.bill_day).status_code, 422)                          # already that day
        self.assertEqual(self.move(999, self.today).status_code, 404)

    def test_reversed_collections_and_reversal_lines_cannot_move(self):
        pid = self.collect(self.inv1)
        reversed_ = self.client.post(f"/admin/payments/{pid}/reverse", json={"reason": "Cheque bounced"}, headers=self.admin)
        self.assertEqual(reversed_.status_code, 200, reversed_.text)
        self.assertEqual(self.move(pid, self.today - timedelta(days=1)).status_code, 409)
        with self.Session() as db:
            line = db.query(models.Payment).filter(models.Payment.reversal_of_id == pid).one().id
        self.assertEqual(self.move(line, self.today - timedelta(days=1)).status_code, 400)

    def test_collect_from_customer_moves_together(self):
        saved = self.client.post("/payments/batch", json={"customer_id": self.customer_id, "amount": 1500, "invoice_ids": [self.inv1, self.inv2], "mode": "Cash"},
                                 headers=self.rahul)
        self.assertEqual(saved.status_code, 200, saved.text)
        with self.Session() as db:
            ids = [p.id for p in db.query(models.Payment).order_by(models.Payment.id)]
        self.assertEqual(len(ids), 2)
        new_day = self.today - timedelta(days=2)
        moved = self.move(ids[1], new_day)
        self.assertEqual((moved.status_code, moved.json()["moved"]), (200, 2))
        self.assertEqual([self.local_day(i) for i in ids], [new_day, new_day])
        for invoice_id in (self.inv1, self.inv2):
            events = self.client.get(f"/invoices/{invoice_id}/history", headers=self.admin).json()["events"]
            self.assertEqual(sum(1 for e in events if e["type"] == "DATE_CHANGED"), 1)


if __name__ == "__main__":
    unittest.main()
