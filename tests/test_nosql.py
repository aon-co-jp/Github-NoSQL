import json, os, sys, tempfile, time, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
TMP = tempfile.mkdtemp()
os.environ.update(NOSQL_ROOT=TMP, NOSQL_REMOTE_BASE=TMP + "/remotes")
Path(TMP, "config.json").write_text(json.dumps({
    "owner": "o", "shard_prefix": "d", "sites": [], "repos": [], "prepare_bytes": 50, "rotate_bytes": 100,
    "part_bytes": 40, "max_file_bytes": 1000, "max_pages": 5, "max_new_per_run": 10,
    "categories": {"金融": ["投資"]}, "types": {"PDF": ["pdf"], "IMAGE": ["png"]}}), "utf-8")
import nosql


class Store(unittest.TestCase):
    def test_names_types_rotation_and_split(self):
        state, checkouts, day = {"shards": []}, {}, time.strftime("%Y%m%d")
        first, second = f"d-{day}-ion.tokyo-PDF", f"d-{day}-ion.tokyo-PDF-2"
        with tempfile.TemporaryDirectory() as work:
            def add(i, kind, ext, size):
                row = {"sha256": f"{i}" * 64, "type": kind, "ext": ext, "source": "https://ion.tokyo/a"}
                nosql.add_to_shard(state, work, checkouts, b"x" * size, row, "")
                return row
            self.assertEqual(add(0, "PDF", "pdf", 60)["shard"], first)
            nosql.prepare_next(state)
            self.assertEqual(state["next"], {"ion.tokyo/PDF": second})
            self.assertTrue(Path(TMP, f"remotes/{second}.git").exists())
            add(1, "PDF", "pdf", 30)
            row = add(2, "PDF", "pdf", 70)
            self.assertEqual((row["shard"], row["parts"]), (second, 2))
            self.assertEqual(add(3, "IMAGE", "png", 5)["shard"], f"d-{day}-ion.tokyo-IMAGE")
        self.assertEqual([s["bytes"] for s in state["shards"]], [90, 70, 5])
        names = nosql.git("--git-dir", f"{TMP}/remotes/{first}.git", "ls-tree", "-r", "--name-only", "main").split()
        self.assertEqual(len(names), 3)  # 60 bytes in two parts + one file

    def test_url_in_name(self):
        nosql.CFG["ftp"] = [{"name": "lolipop", "url": "https://ion.tokyo/"}]
        self.assertEqual(nosql.site_label("ftp:lolipop/a/b.pdf"), "ion.tokyo")
        self.assertEqual(nosql.site_label("ssh:conoha/var/www/a.pdf"), "conoha")
        self.assertEqual(nosql.site_label("https://日本.jp/x.pdf"), "xn--wgv71a.jp")

    def test_only_listed_types(self):
        self.assertEqual(nosql.file_type("A.PDF"), "PDF")
        self.assertIsNone(nosql.file_type(".env"))
        self.assertIsNone(nosql.file_type("token.txt"))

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
