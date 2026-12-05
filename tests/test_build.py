"""Unit tests for scripts/build_ics.py  (run: python -m unittest discover -s tests -v)"""
import csv, importlib.util, tempfile, unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("build_ics", ROOT / "scripts" / "build_ics.py")
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)

HEAD = "uid,status,category,emoji,title,start,end,timezone,location,url,notes,recurrence,exceptions,geo".split(",")
CATS = [("Football", "football", "Foot"), ("Concert", "concerts", "Concerts"), ("Sport", "sports", "Sport")]


def write(rows, name="events.csv"):
    d = tempfile.mkdtemp()
    p = Path(d) / name
    with open(p, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=HEAD)
        w.writeheader()
        for r in rows:
            w.writerow({**{k: "" for k in HEAD}, "status": "approved", "timezone": "Europe/Paris", **r})
    return str(p)


class Tests(unittest.TestCase):
    def test_valarm_timed_and_allday(self):
        p = write([dict(uid="a", category="Football", title="A", start="2027-01-01 20:00"),
                   dict(uid="b", category="Concert", title="B", start="2027-01-02")])
        ev, err = b.load_events(p, CATS, {"Football": (["-PT30M"], []), "Concert": (["-P1D"], ["-PT15H"])})
        self.assertEqual(err, [])
        got = {e["uid"]: e["alarms"] for e in ev}
        self.assertEqual(got, {"a": ["-PT30M"], "b": ["-PT15H"]})
        ics = b.calendar("x", ev)
        self.assertIn("BEGIN:VALARM\r\nACTION:DISPLAY", ics)
        self.assertIn("TRIGGER:-PT30M", ics)

    def test_bad_alarm_is_error(self):
        p = write([dict(uid="a", category="Football", title="A", start="2027-01-01 20:00")])
        _, err = b.load_events(p, CATS, {"Football": (["30 minutes"], [])})
        self.assertTrue(any("bad alarm" in e for e in err))

    def test_geo_apple_line(self):
        p = write([dict(uid="a", category="Concert", title="A", start="2027-01-01 20:00", location="Salle, Lyon", geo="45.7,4.8")])
        ev, err = b.load_events(p, CATS)
        self.assertEqual(err, [])
        self.assertIn("X-APPLE-STRUCTURED-LOCATION;VALUE=URI", b.calendar("x", ev))
        self.assertIn("GEO:45.700000;4.800000", b.calendar("x", ev).replace("\r\n ", ""))

    def test_bad_geo(self):
        p = write([dict(uid="a", category="Concert", title="A", start="2027-01-01 20:00", geo="95,4")])
        _, err = b.load_events(p, CATS)
        self.assertTrue(any("bad geo" in e for e in err))

    def test_sorted_and_sort(self):
        p = write([dict(uid="b", category="Sport", title="B", start="2027-02-01 10:00"),
                   dict(uid="a", category="Football", title="A", start="2027-01-01 10:00"),
                   dict(uid="c", category="Concert", title="C", start="2027-01-01")])
        self.assertTrue(b.check_sorted(p, CATS))
        b.sort_file(p, CATS)
        self.assertEqual(b.check_sorted(p, CATS), [])
        rows, _ = b.read_rows(p)
        # all-day = 00:00 comes first, then category order, then uid
        self.assertEqual([r["uid"] for r in rows], ["c", "a", "b"])

    def test_duplicates(self):
        p = write([dict(uid="a", category="Sport", title="Same", start="2027-01-01 10:00"),
                   dict(uid="b", category="Sport", title="same", start="2027-01-01 10:00"),
                   dict(uid="c", category="Sport", title="Other", start="2027-01-01 10:00")])
        self.assertEqual(len(b.find_duplicates(p)), 1)

    def test_audit(self):
        today = date(2027, 1, 10)
        p = write([dict(uid="old", category="Football", title="A – B", start="2027-01-05 20:00", end="2027-01-05 22:00"),
                   dict(uid="ok", category="Football", title="A 1-0 B", start="2027-01-05 20:00", end="2027-01-05 22:00"),
                   dict(uid="ok2", category="Football", title="A – C", start="2027-01-05 20:00", end="2027-01-05 22:00", notes="✅ Résultat : A 2-0 C"),
                   dict(uid="soon", category="Football", title="D – E", start="2027-01-20 20:00", end="2027-01-20 22:00", notes="Horaire à confirmer"),
                   dict(uid="concert", category="Concert", title="Gig", start="2027-01-01 20:00", end="2027-01-01 22:00")])
        tc, miss = b.audit(p, 60, today)
        self.assertEqual([x["uid"] for x in tc], ["soon"])
        self.assertEqual([x["uid"] for x in miss], ["old"])
        self.assertEqual(miss[0]["recent"], "oui")

    def test_repo_files_are_valid(self):
        cats = b.load_categories(ROOT / "categories.csv")
        ev, err = b.load_events(ROOT / "events.csv", cats, b.load_alarms(ROOT / "categories.csv"))
        self.assertEqual(err, [])
        self.assertEqual(b.check_sorted(ROOT / "events.csv", cats), [])
        self.assertEqual(b.find_duplicates(ROOT / "events.csv"), [])


if __name__ == "__main__":
    unittest.main()
