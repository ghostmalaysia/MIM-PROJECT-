"""Unittest untuk check_data CSV validator."""

import os
import tempfile
import unittest

import check_data

PEOPLE_HEADER = "id,name,role,created_at\n"
PEOPLE_FULL_HEADER = ("id,name,role,created_at,full_name,ic_no,phone_no,email,bank_name,"
                      "bank_account,certificate_name,certificate_issued_at,certificate_expires_at,"
                      "photo_file\n")
ATT_HEADER = "id,person_id,day,check_in,check_out,note\n"


class CheckDataTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="mim-check-")
        self.people = os.path.join(self.dir, "people.csv")
        self.att = os.path.join(self.dir, "attendance.csv")

    def _write(self, people=PEOPLE_HEADER, attendance=ATT_HEADER):
        with open(self.people, "w", encoding="utf-8", newline="") as fh:
            fh.write(people)
        with open(self.att, "w", encoding="utf-8", newline="") as fh:
            fh.write(attendance)

    def test_empty_ok(self):
        self._write()
        self.assertEqual(check_data.check_data(self.dir), [])

    def test_valid_sample_ok(self):
        self._write(
            people=PEOPLE_HEADER + "1,Ali,Staff,2026-11-27 09:00:00\n",
            attendance=ATT_HEADER + "1,1,2026-11-27,2026-11-27 08:55:00,2026-11-27 17:05:00,\n",
        )
        self.assertEqual(check_data.check_data(self.dir), [])

    def test_header_wrong(self):
        self._write(people="name,id\nAli,1\n")
        probs = check_data.check_data(self.dir)
        self.assertTrue(any("header salah" in p for p in probs))

    def test_duplicate_person_id_and_name(self):
        self._write(people=PEOPLE_HEADER + "1,Ali,,2026-11-27 09:00:00\n1,ali,,2026-11-27 09:00:00\n")
        probs = check_data.check_data(self.dir)
        self.assertTrue(any("id duplicate" in p for p in probs))
        self.assertTrue(any("name duplicate" in p for p in probs))

    def test_empty_name(self):
        self._write(people=PEOPLE_HEADER + "1,,,2026-11-27 09:00:00\n")
        self.assertTrue(any("name kosong" in p for p in check_data.check_data(self.dir)))

    def test_missing_person_id_and_duplicate_day(self):
        self._write(
            people=PEOPLE_HEADER + "1,Ali,,2026-11-27 09:00:00\n",
            attendance=ATT_HEADER
            + "1,9,2026-11-27,2026-11-27 08:00:00,,x\n"
            + "2,1,2026-11-27,2026-11-27 09:00:00,,y\n"
            + "3,1,2026-11-27,2026-11-27 10:00:00,,z\n",
        )
        probs = check_data.check_data(self.dir)
        self.assertTrue(any("tiada dalam people.csv" in p for p in probs))
        self.assertTrue(any("duplicate person_id+day" in p for p in probs))

    def test_bad_day_and_bad_time_and_order(self):
        self._write(
            people=PEOPLE_HEADER + "1,Ali,,2026-11-27 09:00:00\n",
            attendance=ATT_HEADER + "1,1,27-11-2026,2026-11-27 08:00:00,bad,x\n"
            + "2,1,2026-11-28,2026-11-28 10:00:00,2026-11-28 09:00:00,y\n",
        )
        probs = check_data.check_data(self.dir)
        self.assertTrue(any("day salah" in p for p in probs))
        self.assertTrue(any("check_out salah" in p for p in probs))
        self.assertTrue(any("check_out sebelum check_in" in p for p in probs))

    def test_non_integer_id(self):
        self._write(people=PEOPLE_HEADER + "x,Ali,,2026-11-27 09:00:00\n")
        self.assertTrue(any("bukan integer" in p for p in check_data.check_data(self.dir)))

    def test_photo_file_must_exist_and_be_safe(self):
        row = "1,Ali,Staff,2026-11-27 09:00:00,,,,,,,,,,1.png\n"
        self._write(people=PEOPLE_FULL_HEADER + row)
        self.assertTrue(any("photo_file tiada" in p for p in check_data.check_data(self.dir)))
        photos = os.path.join(self.dir, "photos")
        os.makedirs(photos, exist_ok=True)
        with open(os.path.join(photos, "1.png"), "wb") as fh:
            fh.write(b"\x89PNG\r\n\x1a\n")
        self.assertEqual(check_data.check_data(self.dir), [])
        self._write(people=PEOPLE_FULL_HEADER + row.replace("1.png", "../escape.png"))
        self.assertTrue(any("photo_file tidak sah" in p for p in check_data.check_data(self.dir)))


if __name__ == "__main__":
    unittest.main()
