"""Unittest GPS tracking + auto checkout 08:30/17:30 + OT suggested."""

import os
import tempfile
import unittest

import tracking


def _w(d, name, text):
    with open(os.path.join(d, name), "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


PEOPLE = "id,name,role,created_at\n1,Ali,Staff,2026-11-27 09:00:00\n"
ATT_H = ",".join(tracking.ATTENDANCE_FIELDS) + "\n"


class TrackingTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="mim-track-")
        _w(self.dir, "people.csv", PEOPLE)
        _w(self.dir, "attendance.csv", ATT_H)
        _w(self.dir, "location_logs.csv", ",".join(tracking.LOCATION_FIELDS) + "\n")
        _w(self.dir, "consent.csv", ",".join(tracking.CONSENT_FIELDS) + "\n")

    def test_consent_required_for_location(self):
        with self.assertRaises(PermissionError):
            tracking.record_location(self.dir, "1", 3.139, 101.6869)
        tracking.set_gps_consent(self.dir, "1", "1")
        self.assertTrue(tracking.has_gps_consent(self.dir, "1"))
        row = tracking.record_location(self.dir, "1", 3.139, 101.6869, 5, "2026-11-27 08:30:00", event="clock_in")
        self.assertEqual(row["event"], "clock_in")
        self.assertEqual(row["day"], "2026-11-27")

    def test_invalid_location_rejected(self):
        tracking.set_gps_consent(self.dir, "1", "1")
        for lat, lng in [("x", 101), (95, 101), (3, 999), (None, None)]:
            with self.assertRaises(ValueError):
                tracking.record_location(self.dir, "1", lat, lng)

    def test_unknown_event_defaults_periodic(self):
        tracking.set_gps_consent(self.dir, "1", "1")
        row = tracking.record_location(self.dir, "1", 3.1, 101.6, event="hack")
        self.assertEqual(row["event"], "periodic")

    def test_map_points_latest_and_history(self):
        tracking.set_gps_consent(self.dir, "1", "1")
        tracking.record_location(self.dir, "1", 3.10, 101.60, 10, "2026-11-27 08:30:00", event="clock_in")
        tracking.record_location(self.dir, "1", 3.11, 101.61, 8, "2026-11-27 12:00:00", event="periodic")
        data = tracking.map_points(self.dir, day="2026-11-27")
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["history_count"], 2)
        self.assertEqual(data["latest"][0]["lat"], 3.11)
        self.assertEqual(data["latest"][0]["name"], "Ali")

    def test_auto_checkout_17_30_and_no_ot_auto(self):
        _w(self.dir, "attendance.csv", ATT_H + "1,1,2026-11-27,2026-11-27 08:30:00,,x\n2,1,2026-11-28,2026-11-28 08:30:00,2026-11-28 18:00:00,y\n")
        res = tracking.apply_auto_checkout(self.dir, "2026-11-27")
        self.assertEqual(res["count"], 1)
        self.assertEqual(res["changed_ids"], ["1"])
        rows = tracking._read(os.path.join(self.dir, "attendance.csv"), tracking.ATTENDANCE_FIELDS)
        self.assertEqual(rows[0]["check_out"], "2026-11-27 17:30:00")
        self.assertIn("auto checkout 17:30", rows[0]["note"])
        self.assertEqual(rows[1]["check_out"], "2026-11-28 18:00:00")  # sudah ada checkout tidak sentuh

    def test_standard_times_and_ot_suggested(self):
        self.assertEqual(tracking.STANDARD_START, "08:30")
        self.assertEqual(tracking.STANDARD_END, "17:30")
        self.assertEqual(tracking.STANDARD_HOURS_PER_DAY, 9)
        self.assertEqual(tracking.AUTO_CHECKOUT_TIME, "17:30")
        # selepas 17:30 OT; sebelum tidak
        self.assertEqual(tracking.suggested_ot_hours("2026-11-27 08:30:00", "2026-11-27 17:30:00", "2026-11-27"), 0.0)
        self.assertEqual(tracking.suggested_ot_hours("2026-11-27 08:30:00", "2026-11-27 18:45:00", "2026-11-27"), 1.25)
        self.assertEqual(tracking.worked_hours("2026-11-27 08:30:00", "2026-11-27 17:30:00"), 9.0)

    def test_working_time_report(self):
        tracking.set_gps_consent(self.dir, "1", "1")
        _w(self.dir, "attendance.csv", ATT_H + "1,1,2026-11-27,2026-11-27 08:30:00,2026-11-27 18:30:00,x\n")
        tracking.record_location(self.dir, "1", 3.1, 101.6, 5, "2026-11-27 18:30:00", event="clock_out")
        rows = tracking.working_time_report(self.dir, day="2026-11-27")
        self.assertEqual(rows[0]["worked_hours"], 10.0)
        self.assertEqual(rows[0]["suggested_ot_hours"], 1.0)
        self.assertEqual(rows[0]["last_event"], "clock_out")
        self.assertEqual(rows[0]["name"], "Ali")

    def test_retention_default(self):
        r = tracking.retention_policy(self.dir)
        self.assertEqual(r["location_logs_days"], 30)


if __name__ == "__main__":
    unittest.main()
