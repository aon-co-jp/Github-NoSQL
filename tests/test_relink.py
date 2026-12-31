import json, os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import nosql, relink


class Test(unittest.TestCase):
    def test_rewrite(self):
        row = {"sha256": "a" * 64, "shard": "S", "path": "docs/aa/x.pdf", "parts": 1, "title": "資料", "ext": "pdf"}
        found = {"ftp:l/site/d/資料.pdf": row}
        nosql.CFG["owner"] = "o"
        page = ('<p><a class="x" href="%E8%B3%87%E6%96%99.pdf">a</a> <a href=\'https://www.ion.tokyo/d/資料.pdf\'>b</a>'
                ' <a href="https://other.example/d/資料.pdf">c</a> <img src="資料.pdf"></p>').encode()
        new, changes = relink.rewrite({"mode": "github"}, found, page, "ftp:l/", "site", "d/i.html", "https://ion.tokyo/", {})
        self.assertEqual(len(changes), 2)
        self.assertIn(b"https://github.com/o/S/blob/main/docs/aa/x.pdf", new)
        self.assertIn(b"other.example", new)
        used = {}
        new, _ = relink.rewrite({"mode": "gateway", "gateway_url": "https://ion.tokyo/gateway.php"}, found, page,
                                "ftp:l/", "site", "d/i.html", "https://ion.tokyo/", used)
        self.assertIn(b"gateway.php?f=" + b"a" * 64, new)
        self.assertIn(b"json_decode", relink.gateway_map(used))


if __name__ == "__main__":
    unittest.main()
