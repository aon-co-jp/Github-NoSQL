import json, sqlite3, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import convert

DOCS = [{"id": 1, "name": "O'Brien \\ 日本", "ok": True, "tags": ["a"], "v": 1.5, "m": 1, "b": {"$base64": "AAE="}},
        {"id": 2, "name": None, "ok": False, "tags": {"x": 1}, "v": 2, "m": "one", "b": None}]


class Test(unittest.TestCase):
    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            (t / "items.jsonl").write_text("".join(json.dumps(d) + "\n" for d in DOCS), "utf-8")
            for target in ("a.db", "a.sql"):
                convert.to_sql(t / "items.jsonl", t / target)
                out = t / (target + ".out")
                convert.to_nosql(t / target, out)
                got = [json.loads(x) for x in (out / "items.jsonl").read_text("utf-8").splitlines()]
                self.assertEqual(got, DOCS)

    def test_dialects_and_safety(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            (t / "i.jsonl").write_text(json.dumps(DOCS[0]) + "\n", "utf-8")
            for d in ("postgres", "mysql"):
                convert.to_sql(t / "i.jsonl", t / f"{d}.sql", d)
            self.assertIn("`name` LONGTEXT", (t / "mysql.sql").read_text("utf-8"))
            self.assertIn('"tags" JSONB', (t / "postgres.sql").read_text("utf-8"))
            with self.assertRaises(SystemExit):
                convert.to_sql(t / "i.jsonl", t / "mysql.sql")
            (t / "bad.sql").write_text(f"ATTACH DATABASE '{t}/evil.db' AS e;", "utf-8")
            with self.assertRaises(sqlite3.DatabaseError):
                convert.to_nosql(t / "bad.sql", t / "o")
            self.assertFalse((t / "evil.db").exists())


if __name__ == "__main__":
    unittest.main()
