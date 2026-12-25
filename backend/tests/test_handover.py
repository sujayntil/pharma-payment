"""An MR leaves: account closed, customers handed over, history kept."""
import io
import unittest
from datetime import date, datetime, timedelta
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.database import Base, get_db
from app.insights import today_ist
from app.month_clear import trophy_summary
from app.mr_watch import losing_customers
from app.routers import admin, auth, customers, handover, imports, insights, invoices, mr
from app.security import hash_password

PASSWORD = "Test-Pass-2026"
app = FastAPI()
for module in (auth, invoices, insights, customers, admin, handover, imports, mr):
    app.include_router(module.router)


class HandoverTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(bind=self.engine)()
        hashed = hash_password(PASSWORD)
        self.admin, self.khalil, self.faiyaz = (
            models.User(name=n, employee_code=c, role=r, password_hash=hashed)
            for n, c, r in (("Sujay", "A1", "ADMIN"), ("Khalil", "M1", "MR"), ("Faiyaz", "M2", "MR")))
        self.db.add_all([self.admin, self.khalil, self.faiyaz])
        self.db.flush()
        self.manal = models.Customer(name="Manal Pharma", mr_id=self.khalil.id)
        self.roots = models.Customer(name="Roots Pharmacy", mr_id=self.khalil.id)
        self.own = models.Customer(name="City Care", mr_id=self.faiyaz.id)
        self.db.add_all([self.manal, self.roots, self.own])
        self.db.commit()
        self.today = today_ist()
        self.old = (self.today.replace(day=1) - timedelta(days=40)).replace(day=5)
        app.dependency_overrides[get_db] = lambda: self.db
        self.client = TestClient(app)
        self.push = patch("app.routers.handover.send_user_notification").start()
        for name in ("send_office_payment_notification", "send_payment_notification"):
            patch(f"app.routers.payments.{name}").start()
        patch("app.routers.admin.send_office_payment_notification").start()
        self.boss = self.login("A1")

    def tearDown(self):
        patch.stopall()
        app.dependency_overrides.clear()
        self.db.close()
        self.engine.dispose()

    def login(self, code, password=PASSWORD, status=200):
        r = self.client.post("/auth/login", data={"username": code, "password": password})
        self.assertEqual(r.status_code, status, r.text)
        return {"Authorization": f"Bearer {r.json()['access_token']}"} if status == 200 else r.json()["detail"]

    def bill(self, number, customer, paid=0, total=1000, day=None, mr="same"):
        inv = models.Invoice(invoice_number=number, invoice_date=day or self.old, customer_id=customer.id,
                             mr_id=customer.mr_id if mr == "same" else mr, total_amount=total, paid_amount=paid,
                             pending_amount=total - paid, status="PAID" if paid == total else "PARTIAL" if paid else "UNPAID")
        self.db.add(inv)
        self.db.flush()
        if paid:
            self.db.add(models.Payment(invoice_id=inv.id, amount=paid, mode="UPI", collected_by=inv.mr_id or self.admin.id,
                                       recorded_by=inv.mr_id or self.admin.id, payment_date=datetime.combine(inv.invoice_date, datetime.min.time())))
        self.db.commit()
        return inv

    def mr_of(self, inv):
        self.db.refresh(inv)
        return inv.mr_id

    def leave(self, to=None, bills="open", user=None, status=200):
        r = self.client.post(f"/admin/users/{(user or self.khalil).id}/leave", json={"to_mr_id": to, "bills": bills}, headers=self.boss)
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def test_leaving_signs_out_and_moves_only_open_bills(self):
        paid, open_, part = self.bill("P", self.manal, paid=1000), self.bill("O", self.manal), self.bill("H", self.roots, paid=400)
        self.db.add(models.PushSubscription(user_id=self.khalil.id, endpoint="e", p256dh="p", auth="a"))
        self.db.commit()
        phone = self.login("M1")
        preview = self.client.get("/admin/handover", params={"from_mr_id": self.khalil.id}, headers=self.boss).json()
        self.assertEqual(preview, {"customers": 2, "open_bills": 2, "open_amount": 1600, "bills": 3})
        moved = self.leave(self.faiyaz.id)
        self.assertEqual((moved["customers"], moved["open_bills"], moved["open_amount"], moved["to"]), (2, 2, 1600, "Faiyaz"))
        self.assertEqual([self.mr_of(i) for i in (paid, open_, part)], [self.khalil.id, self.faiyaz.id, self.faiyaz.id])
        self.assertEqual(self.client.get("/mr/dashboard", headers=phone).status_code, 401)
        self.assertIn("closed", self.login("M1", status=403))
        self.assertEqual(self.login("M1", "wrong-password", status=401), "Invalid employee code or password")
        self.assertEqual(self.db.query(models.PushSubscription).count(), 0)
        self.assertEqual(self.push.call_args.args[0], self.faiyaz.id)
        self.assertIn("2 customers handed over from Khalil", self.push.call_args.args[1]["title"])
        self.leave(self.faiyaz.id, status=409)

    def test_all_bills_can_move_too(self):
        paid = self.bill("P", self.manal, paid=1000)
        self.leave(self.faiyaz.id, bills="all")
        self.assertEqual(self.mr_of(paid), self.faiyaz.id)

    def test_office_holds_then_new_mr_gets_everything_at_once(self):
        open_, paid = self.bill("O", self.manal), self.bill("P", self.manal, paid=1000)
        self.leave(None)
        self.push.assert_not_called()
        self.assertEqual((self.mr_of(open_), self.mr_of(paid)), (None, self.khalil.id))
        office = self.client.get("/admin/handover", params={"from_mr_id": 0}, headers=self.boss).json()
        self.assertEqual((office["customers"], office["open_bills"]), (2, 1))
        r = self.client.post("/admin/handover", json={"from_mr_id": 0, "to_mr_id": self.faiyaz.id}, headers=self.boss)
        self.assertEqual((r.status_code, r.json()["customers"]), (200, 2), r.text)
        self.assertEqual((self.mr_of(open_), self.mr_of(paid)), (self.faiyaz.id, self.khalil.id))

    def test_some_customers_only(self):
        a, b = self.bill("A", self.manal), self.bill("B", self.roots)
        r = self.client.post("/admin/handover", json={"customer_ids": [self.manal.id], "to_mr_id": self.faiyaz.id}, headers=self.boss)
        self.assertEqual(r.json()["customers"], 1)
        self.assertEqual((self.mr_of(a), self.mr_of(b)), (self.faiyaz.id, self.khalil.id))

    def test_later_edits_and_reupload_keep_paid_bills_with_the_old_mr(self):
        paid = self.bill("P1", self.manal, paid=1000)
        self.leave(self.faiyaz.id)
        r = self.client.put(f"/customers/{self.manal.id}", json={"address": "Pune", "mr_id": self.faiyaz.id}, headers=self.boss)
        self.assertEqual((r.status_code, self.mr_of(paid)), (200, self.khalil.id))
        book = Workbook()
        book.active.append(["Date", "Bill No", "Party Name", "Bill Amt"])
        book.active.append([self.old, "P1", "Manal Pharma", 1000])
        data = io.BytesIO()
        book.save(data)
        def upload():
            return self.client.post("/admin/import-invoices", headers=self.boss, files={"file": ("dec.xlsx", data.getvalue())}).json()
        upload()
        self.assertEqual((self.mr_of(paid), paid.paid_amount), (self.khalil.id, 1000))
        self.assertEqual(upload()["duplicates"], 1)

    def test_bounced_payment_goes_to_the_current_mr(self):
        paid = self.bill("P", self.manal, paid=1000)
        self.leave(self.faiyaz.id)
        payment = self.db.query(models.Payment).filter_by(invoice_id=paid.id).one()
        r = self.client.post(f"/admin/payments/{payment.id}/reverse", json={"reason": "Cheque bounced"}, headers=self.boss)
        self.assertLess(r.status_code, 300, r.text)
        self.assertEqual((self.mr_of(paid), paid.pending_amount), (self.faiyaz.id, 1000))

    def test_new_mr_can_open_old_paid_bills_but_others_cannot(self):
        paid = self.bill("P", self.manal, paid=1000)
        self.leave(self.faiyaz.id)
        phone = self.login("M2")
        self.assertEqual(self.client.get(f"/invoices/{paid.id}/history", headers=phone).status_code, 200)
        self.manal.mr_id = None
        self.db.commit()
        self.assertEqual(self.client.get(f"/invoices/{paid.id}/history", headers=phone).status_code, 403)

    def test_handover_gives_nobody_a_trophy(self):
        self.bill("P", self.manal, paid=1000)
        self.bill("O", self.manal)
        self.bill("N", self.roots, paid=1000, mr=None)  # paid while the office held it
        self.leave(self.faiyaz.id)
        self.assertEqual(trophy_summary(self.db, self.khalil.id)["count"], 0)
        self.assertEqual(trophy_summary(self.db, self.faiyaz.id)["count"], 0)

    def test_losing_list_uses_the_full_order_history(self):
        for n in range(3):
            self.bill(f"P{n}", self.manal, paid=1000, day=self.today - timedelta(days=200 - n * 20))
        self.leave(self.faiyaz.id)
        self.assertEqual([r["customer"] for r in losing_customers(self.db, self.faiyaz.id)], ["Manal Pharma"])
        self.assertEqual(losing_customers(self.db, self.khalil.id), [])

    def test_left_mr_cannot_get_customers_and_guards(self):
        self.leave(self.faiyaz.id)
        for call in (
            self.client.put(f"/admin/customers/{self.own.id}/mr", json={"mr_id": self.khalil.id}, headers=self.boss),
            self.client.put(f"/customers/{self.own.id}", json={"mr_id": self.khalil.id}, headers=self.boss),
            self.client.post("/customers", json={"name": "New", "mr_id": self.khalil.id}, headers=self.boss),
            self.client.post("/admin/handover", json={"from_mr_id": 0, "to_mr_id": self.khalil.id}, headers=self.boss),
            self.client.put(f"/admin/users/{self.faiyaz.id}", json={"role": "ADMIN"}, headers=self.boss),
        ):
            self.assertIn(call.status_code, (400, 422), call.text)
        self.assertEqual(self.own.mr_id, self.faiyaz.id)
        self.leave(user=self.admin, status=400)
        phone = self.login("M2")
        self.assertEqual(self.client.post(f"/admin/users/{self.faiyaz.id}/leave", json={}, headers=phone).status_code, 403)
        self.assertEqual(self.client.get("/admin/handover", params={"from_mr_id": 0}, headers=phone).status_code, 403)

    def test_bring_back(self):
        self.leave(None)
        url = f"/admin/users/{self.khalil.id}/bring-back"
        self.assertEqual(self.client.post(url, json={"password": "12345678"}, headers=self.boss).status_code, 400)
        self.assertIsNone(self.client.post(url, json={"password": "Brand-New-77x"}, headers=self.boss).json()["left_at"])
        self.login("M1", "Brand-New-77x")
        self.assertEqual(self.client.get("/admin/handover", params={"from_mr_id": self.khalil.id}, headers=self.boss).json()["customers"], 0)

    def test_performance_lists_someone_who_left_only_with_figures(self):
        self.bill("P", self.manal, paid=1000)
        self.leave(self.faiyaz.id)
        rows = self.client.get("/admin/mr-performance", headers=self.boss).json()
        self.assertEqual([(r["name"], r["left"], r["sales"]) for r in rows], [("Faiyaz", False, 0), ("Khalil", True, 1000)])
        day = self.today.isoformat()
        rows = self.client.get("/admin/mr-performance", params={"date_from": day, "date_to": day}, headers=self.boss).json()
        self.assertNotIn("Khalil", [r["name"] for r in rows])
        targets = self.client.get(insights.router.url_path_for("get_targets"), headers=self.boss).json()
        self.assertEqual([m["name"] for m in targets["mrs"]], ["Faiyaz"])


if __name__ == "__main__":
    unittest.main()
