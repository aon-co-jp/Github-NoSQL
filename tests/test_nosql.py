import json, os, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
TMP = tempfile.mkdtemp()
os.environ.update(NOSQL_ROOT=TMP, NOSQL_REMOTE_BASE=TMP + "/remotes")
Path(TMP, "config.json").write_text(json.dumps({
    "owner": "o", "shard_prefix": "d", "sites": [], "repos": [], "prepare_bytes": 50, "rotate_bytes": 100,
    "part_bytes": 40, "max_pdf_bytes": 1000, "max_pages": 5, "max_new_per_run": 10,
    "categories": {"金融": ["投資"]}}), "utf-8")
import nosql


class Store(unittest.TestCase):
    def test_rotation_split_and_order(self):
        state = {"shards": [{"name": "d-0001", "bytes": 0}]}
        checkouts = {}
        with tempfile.TemporaryDirectory() as work:
            for i, size in enumerate((60, 30, 70)):
                row = {"sha256": f"{i}" * 64}
                nosql.add_to_shard(state, work, checkouts, b"x" * size, row, "")
                if i == 0:
                    nosql.prepare_next(state)
                    self.assertTrue(Path(TMP, "remotes/d-0002.git").exists())
                    self.assertEqual(len(state["shards"]), 1)
            self.assertEqual((row["shard"], row["parts"]), ("d-0002", 2))
        self.assertEqual([s["bytes"] for s in state["shards"]], [90, 70])
        names = nosql.git("--git-dir", f"{TMP}/remotes/d-0001.git", "ls-tree", "-r", "--name-only", "main").split()
        self.assertEqual(len(names), 3)  # 60 bytes in two parts + one file

    def test_category_and_order(self):
        self.assertEqual(nosql.category("投資の話", ""), "金融")
        self.assertEqual(nosql.category("x", ""), "その他")
        rows = [{"title": t, "reading": nosql.reading(t), "category": "金融", "shard": "d-0001", "path": "p"}
                for t in ("がっこう", "Beta", "あめ", "alpha", "1号", "カメラ")]
        self.assertEqual([r["title"] for r in sorted(rows, key=nosql.sort_key)],
                         ["alpha", "Beta", "あめ", "カメラ", "がっこう", "1号"])
        nosql.write_catalog(rows)
        self.assertIn("### か行", Path(TMP, "data/CATALOG.md").read_text("utf-8"))


if __name__ == "__main__":
    unittest.main()
