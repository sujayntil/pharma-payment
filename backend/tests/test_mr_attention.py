"""MR Home "Needs your attention": Losing list (own customers only) and
overdue rows with phone + days past credit."""
import unittest
from datetime import timedelta
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.database import Base
from app.insights import today_ist
from app.mr_watch import losing_customers
from app.overdue import overdue_customer_summaries


class MrAttentionTests(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(engine)
        self.db = sessionmaker(bind=engine)()
        self.mr = models.User(name="Amit", employee_code="MR1", role="MR", password_hash="x")
        self.other = models.User(name="Neha", employee_code="MR2", role="MR", password_hash="x")
        self.db.add_all([self.mr, self.other])
        self.db.flush()
        self.today = today_ist()
        self.mine = self._customer("Gupta Medicals", self.mr, "9800000001")
        self.theirs = self._customer("Shah Pharma", self.other, "9800000002")
        # Both used to buy ~Rs 10,000 every 10 days, then stopped 90 days ago.
        for cust in (self.mine, self.theirs):
            for n in range(30):
                self._bill(cust, 90 + n * 10, 10000, paid=True)
        # An overdue bill: 100 days old, chemist credit 40 days -> 60 days late.
        self._bill(self.mine, 100, 5000)
        self.db.commit()

    def _customer(self, name, mr, phone):
        c = models.Customer(name=name, type="Chemist", mr_id=mr.id, phone=phone)
        self.db.add(c)
        self.db.flush()
        return c

    def _bill(self, cust, days_ago, total, paid=False):
        n = self.db.query(models.Invoice).count() + 1
        self.db.add(models.Invoice(
            invoice_number=f"B{n}", customer_id=cust.id, mr_id=cust.mr_id, total_amount=total,
            paid_amount=total if paid else 0, pending_amount=0 if paid else total,
            status="PAID" if paid else "UNPAID", invoice_date=self.today - timedelta(days=days_ago)))

    def tearDown(self):
        self.db.close()

    def test_losing_is_only_this_mrs_customers(self):
        with patch("app.mr_watch.today_ist", return_value=self.today):
            rows = losing_customers(self.db, self.mr.id)
        self.assertEqual([r["customer"] for r in rows], ["Gupta Medicals"])
        row = rows[0]
        self.assertEqual(row["kind"], "quiet")
        self.assertTrue(row["reason"].startswith("No order for 90 days"))
        self.assertEqual(row["phone"], "9800000001")
        self.assertEqual(len(row["months"]), 6)

    def test_new_customers_with_one_or_two_bills(self):
        one = self._customer("Dr Akanksha", self.mr, None)
        two = self._customer("Alpha Chemist", self.mr, None)
        fresh = self._customer("Dr Patil", self.mr, None)
        self._bill(one, 86, 5235)
        self._bill(two, 120, 900, paid=True)
        self._bill(two, 76, 996, paid=True)
        self._bill(fresh, 20, 1592)          # ordered 20 days ago: not losing yet
        self.db.commit()
        with patch("app.mr_watch.today_ist", return_value=self.today):
            rows = {r["customer"]: r for r in losing_customers(self.db, self.mr.id)}
        self.assertEqual(rows["Dr Akanksha"]["reason"], "No order for 86 days")
        self.assertEqual(rows["Alpha Chemist"]["reason"], "No order for 76 days")
        self.assertNotIn("Dr Patil", rows)
        self.assertEqual(rows["Dr Akanksha"]["stake"], 5200)

    def test_overdue_rows_have_phone_and_days_late(self):
        (row,) = overdue_customer_summaries(self.db, today=self.today, mr_id=self.mr.id)
        self.assertEqual((row["customer"], row["overdue_amount"]), ("Gupta Medicals", 5000))
        self.assertEqual((row["days_overdue"], row["days_late"]), (100, 70))
        self.assertEqual(row["phone"], "9800000001")


if __name__ == "__main__":
    unittest.main()
