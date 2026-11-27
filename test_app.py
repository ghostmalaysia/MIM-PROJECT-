"""Unittest untuk MIM ATTENDENCE CSV-first (stdlib sahaja; tiada pytest perlu)."""

import os
import tempfile
import unittest

# Guna data dir sementara sebelum import app.
_tmp = tempfile.mkdtemp(prefix="mim-attendence-test-")
os.environ["MIM_ATTENDENCE_DATA"] = _tmp

import app  # noqa: E402


class AttendenceCsvTest(unittest.TestCase):
    def setUp(self):
        # reset CSV sementara
        with open(app.PEOPLE_CSV, "w", encoding="utf-8", newline="") as fh:
            fh.write(",".join(app.PEOPLE_FIELDS) + "\n")
        with open(app.ATTENDANCE_CSV, "w", encoding="utf-8", newline="") as fh:
            fh.write(",".join(app.ATTENDANCE_FIELDS) + "\n")
        self.client = app.app.test_client()

    def _add(self, name, role=""):
        return self.client.post("/add", data={"name": name, "role": role}, follow_redirects=True)

    def _pid(self, name):
        for p in app.load_people():
            if p["name"] == name:
                return p["id"]
        raise AssertionError("person not found: " + name)

    def test_index_ok(self):
        self.assertEqual(self.client.get("/").status_code, 200)

    def test_data_files_and_admin_docs_created(self):
        for fn in ["people.csv", "attendance.csv", "people.example.csv", "attendance.example.csv", "README.md"]:
            self.assertTrue(os.path.exists(os.path.join(_tmp, fn)), fn)
        with open(app.PEOPLE_CSV, encoding="utf-8") as fh:
            self.assertTrue(fh.readline().startswith("id,name,role,created_at"))

    def test_add_person_and_empty_name_ignored(self):
        self.assertEqual(self._add("Ali", "staff").status_code, 200)
        self.assertEqual(self._add("").status_code, 200)
        self.assertEqual(self._add("   ").status_code, 200)
        names = [p["name"] for p in app.load_people()]
        self.assertEqual(names, ["Ali"])

    def test_duplicate_name_ignored_case_insensitive(self):
        self._add("Ali")
        self._add("ali")
        self.assertEqual(len(app.load_people()), 1)

    def test_name_length_capped(self):
        self._add("X" * 500)
        self.assertLessEqual(len(app.load_people()[0]["name"]), app.MAX_NAME)

    def test_checkin_checkout_and_unique_per_day(self):
        self._add("Siti")
        pid = self._pid("Siti")
        day = app.today_str()
        self.client.post(f"/person/{pid}/checkin", data={"day": day})
        self.client.post(f"/person/{pid}/checkout", data={"day": day})
        rows = [a for a in app.load_attendance() if a["person_id"] == pid and a["day"] == day]
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["check_in"])
        self.assertTrue(rows[0]["check_out"])

    def test_invalid_day_falls_back_to_today(self):
        self.assertEqual(app.valid_day("not-a-date"), app.today_str())
        self.assertEqual(app.valid_day(""), app.today_str())
        self.assertEqual(app.valid_day("2026-01-02"), "2026-01-02")

    def test_note_saved(self):
        self._add("Ahmad")
        pid = self._pid("Ahmad")
        day = app.today_str()
        self.client.post(f"/person/{pid}/note", data={"day": day, "note": "lewat 10 minit"})
        rows = [a for a in app.load_attendance() if a["person_id"] == pid and a["day"] == day]
        self.assertEqual(rows[0]["note"], "lewat 10 minit")

    def test_edit_person_and_duplicate_name_ignored(self):
        self._add("Ali")
        self._add("Bob")
        ali = self._pid("Ali")
        self.client.post(f"/person/{ali}/edit", data={"name": "Ali Bin", "role": "ketua"})
        self.assertEqual(self._pid("Ali Bin"), ali)
        self.client.post(f"/person/{ali}/edit", data={"name": "Bob", "role": "x"})
        names = [p["name"] for p in app.load_people()]
        self.assertIn("Ali Bin", names)
        self.assertIn("Bob", names)

    def test_delete_person_removes_attendance(self):
        self._add("Temp")
        pid = self._pid("Temp")
        self.client.post(f"/person/{pid}/checkin", data={"day": app.today_str()})
        self.client.post(f"/person/{pid}/delete")
        self.assertEqual(len(app.load_people()), 0)
        self.assertEqual(len(app.load_attendance()), 0)

    def test_report_and_csv(self):
        self._add("Zara")
        pid = self._pid("Zara")
        day = app.today_str()
        self.client.post(f"/person/{pid}/checkin", data={"day": day})
        rep = self.client.get("/report?day=" + day)
        self.assertEqual(rep.status_code, 200)
        self.assertIn(b"Zara", rep.data)
        csv_resp = self.client.get("/export.csv")
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn(b"name,role,day,check_in,check_out,note", csv_resp.data)
        self.assertIn(b"Zara", csv_resp.data)

    def test_html_escaping_xss(self):
        self._add("<script>alert(1)</script>")
        resp = self.client.get("/")
        self.assertNotIn(b"<script>alert(1)</script>", resp.data)

    def test_admin_can_edit_plain_csv_manually(self):
        # admin edit manual seperti notepad/Excel, tiada DB tool
        with open(app.PEOPLE_CSV, "w", encoding="utf-8", newline="") as fh:
            fh.write("id,name,role,created_at\n5,Manual Admin,Boss,2026-11-27 09:00:00\n")
        with open(app.ATTENDANCE_CSV, "w", encoding="utf-8", newline="") as fh:
            fh.write("id,person_id,day,check_in,check_out,note\n1,5,2026-11-27,2026-11-27 08:00:00,,manual\n")
        resp = self.client.get("/?day=2026-11-27")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Manual Admin", resp.data)
        self.assertIn(b"manual", resp.data)


if __name__ == "__main__":
    unittest.main()
