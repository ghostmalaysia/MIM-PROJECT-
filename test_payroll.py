"""Unittest salary engine MIM ATTENDENCE (tiada LLM; bukan undang-undang)."""

import os
import tempfile
import unittest

import payroll

PEOPLE = "id,name,role,created_at\n1,Ali,Staff,2026-11-27 09:00:00\n2,Siti,Admin,2026-11-27 09:00:00\n"
ATT = ("id,person_id,day,check_in,check_out,note\n"
       "1,1,2026-11-27,2026-11-27 08:00:00,2026-11-27 17:00:00,\n"   # 9 jam
       "2,1,2026-11-28,2026-11-28 08:00:00,2026-11-28 18:00:00,\n"   # 10 jam
       "3,2,2026-11-27,2026-11-27 09:00:00,2026-11-27 17:00:00,\n")
SAL = (",".join(payroll.SALARY_FIELDS) + "\n"
       "1,1,MYR,monthly,2000.00,10.00,8,2026-11-01,\n"
       "2,2,MYR,daily,100.00,12.00,8,2026-11-01,\n")
OT = (",".join(payroll.OT_FIELDS) + "\n"
      "1,1,2026-11-27,2.50,1,Admin,diluluskan\n"
      "2,1,2026-11-28,3.00,0,Admin,belum lulus\n")


def _w(d, name, text):
    with open(os.path.join(d, name), "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


class PayrollTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="mim-pay-")
        _w(self.dir, "people.csv", PEOPLE)
        _w(self.dir, "attendance.csv", ATT)
        _w(self.dir, "salary.csv", SAL)
        _w(self.dir, "ot.csv", OT)

    def _row(self, rows, pid="1"):
        return next(r for r in rows if r["person_id"] == pid)

    def test_monthly_base_plus_approved_ot_only(self):
        rows = payroll.calculate_payroll(self.dir, "2026-11-01", "2026-11-30")
        r = self._row(rows, "1")
        self.assertEqual(r["salary_type"], "monthly")
        self.assertEqual(r["base_pay"], 2000.0)                 # flat, no prorate
        self.assertEqual(r["worked_hours"], 19.0)               # 9 + 10
        self.assertEqual(r["approved_ot_hours"], 2.5)           # approved sahaja
        self.assertEqual(r["unapproved_ot_hours"], 3.0)         # ditampil, tidak dibayar
        self.assertEqual(r["ot_rate_per_hour"], 10.0)
        self.assertEqual(r["ot_pay"], 25.0)                     # 2.5 * 10
        self.assertEqual(r["gross_pay"], 2025.0)                # 2000 + 25; net=gross; no statutory
        self.assertEqual(r["suggested_ot_hours"], 0.5)          # selepas 17:30; cadangan sahaja; admin approve
        self.assertIn("OT belum diluluskan", r["admin_review_required"])

    def test_daily_base(self):
        rows = payroll.calculate_payroll(self.dir, "2026-11-01", "2026-11-30")
        r = self._row(rows, "2")
        self.assertEqual(r["salary_type"], "daily")
        self.assertEqual(r["days_present"], 1)
        self.assertEqual(r["base_pay"], 100.0)

    def test_hourly_base(self):
        _w(self.dir, "salary.csv", ",".join(payroll.SALARY_FIELDS) + "\n1,1,MYR,hourly,15.00,5.00,8,2026-11-01,\n")
        rows = payroll.calculate_payroll(self.dir, "2026-11-01", "2026-11-30")
        r = self._row(rows, "1")
        self.assertEqual(r["base_pay"], round(15.0 * r["worked_hours"], 2))

    def test_no_salary_admin_review(self):
        _w(self.dir, "salary.csv", ",".join(payroll.SALARY_FIELDS) + "\n")
        rows = payroll.calculate_payroll(self.dir, "2026-11-01", "2026-11-30")
        r = self._row(rows, "1")
        self.assertIn("tiada rekod salary", r["admin_review_required"])
        self.assertEqual(r["gross_pay"], "")

    def test_ot_only_paid_if_approved(self):
        _w(self.dir, "ot.csv", ",".join(payroll.OT_FIELDS) + "\n1,1,2026-11-27,5.00,0,Admin,belum lulus\n")
        rows = payroll.calculate_payroll(self.dir, "2026-11-01", "2026-11-30")
        r = self._row(rows, "1")
        self.assertEqual(r["approved_ot_hours"], 0.0)
        self.assertEqual(r["ot_pay"], 0.0)
        self.assertEqual(r["unapproved_ot_hours"], 5.0)

    def test_invalid_attendance_not_counted(self):
        _w(self.dir, "attendance.csv", ",".join(["id","person_id","day","check_in","check_out","note"]) + "\n"
           + "1,1,2026-11-27,2026-11-27 18:00:00,2026-11-27 08:00:00,x\n"  # checkout sebelum checkin
           + "2,1,2026-11-28,2026-11-28 08:00:00,,x\n")                    # checkout kosong
        rows = payroll.calculate_payroll(self.dir, "2026-11-01", "2026-11-30")
        r = self._row(rows, "1")
        self.assertEqual(r["worked_hours"], 0.0)

    def test_period_filter_and_person_filter(self):
        rows = payroll.calculate_payroll(self.dir, "2026-11-27", "2026-11-27", person_id="1")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["worked_hours"], 9.0)

    def test_payroll_csv(self):
        csv_text = payroll.payroll_csv(self.dir, "2026-11-01", "2026-11-30")
        self.assertTrue(csv_text.startswith(",".join(payroll.PAYROLL_FIELDS)))
        self.assertIn("Ali", csv_text)
        self.assertIn("2025.0", csv_text)

    def test_worked_hours(self):
        self.assertEqual(payroll.worked_hours("2026-11-27 08:00:00", "2026-11-27 17:30:00"), 9.5)
        self.assertEqual(payroll.worked_hours("bad", "2026-11-27 17:00:00"), 0.0)


if __name__ == "__main__":
    unittest.main()
