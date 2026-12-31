import hashlib, json, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cleanup, nosql


class Test(unittest.TestCase):
    def test_only_checked_and_unreferenced(self):
        with tempfile.TemporaryDirectory() as t:
            root, site = Path(t, "root"), Path(t, "site")
            (root / "data").mkdir(parents=True)
            site.mkdir()
            for n in ("free.pdf", "linked.pdf", "nobackup.pdf"):
                (site / n).write_bytes(b"%PDF-" + n.encode())
            (site / "index.html").write_text('<a href="linked.pdf">x</a>')
            rows = [{"sha256": hashlib.sha256((site / n).read_bytes()).hexdigest(), "shard": "S", "path": n}
                    for n in ("free.pdf", "linked.pdf")]
            (root / "data/catalog.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
            old = nosql.ROOT, dict(nosql.CFG), cleanup.backed_up
            nosql.ROOT = root
            nosql.CFG.clear()
            nosql.CFG.update(folders=[{"name": "s", "dir": str(site)}], max_file_bytes=999, types={"PDF": ["pdf"]})
            cleanup.backed_up = lambda *a: True
            try:
                cleanup.main(False)
                self.assertTrue((site / "free.pdf").exists())
                cleanup.main(True)
                self.assertEqual(sorted(p.name for p in site.iterdir()), ["index.html", "linked.pdf", "nobackup.pdf"])
                cleanup.backed_up = lambda *a: False
                (site / "linked.pdf").write_bytes((site / "linked.pdf").read_bytes())
                (site / "index.html").unlink()
                cleanup.main(True)
                self.assertTrue((site / "linked.pdf").exists())
            finally:
                nosql.ROOT, cleanup.backed_up = old[0], old[2]
                nosql.CFG.clear()
                nosql.CFG.update(old[1])


if __name__ == "__main__":
    unittest.main()
