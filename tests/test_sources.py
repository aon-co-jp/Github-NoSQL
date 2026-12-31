import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sources


class FakeConn:
    tree = {"/": [("a", {"type": "dir"}), ("..", {"type": "pdir"}), ("x.txt", {"type": "file"})],
            "/a": [("b", {"type": "dir"})], "/a/b": [("深い.PDF", {"type": "file", "size": "3", "modify": "1"})]}

    def mlsd(self, path):
        return iter(self.tree[path])

    def voidcmd(self, _):
        pass


class Test(unittest.TestCase):
    def test_deep_folders(self):
        with tempfile.TemporaryDirectory() as t:
            Path(t, "a/b").mkdir(parents=True)
            Path(t, "a/b/c.PDF").write_bytes(b"%PDF-")
            found = list(sources.remote_files({"folders": [{"name": "pc", "dir": t}], "max_file_bytes": 9, "types": {"PDF": ["pdf"]}}))
            self.assertEqual([f[0] for f in found], ["folder:pc/a/b/c.PDF"])
        ftp = sources.Ftps("h", "u", "p")
        ftp.conn = FakeConn()
        self.assertEqual(list(ftp.walk({"types": {"PDF": ["pdf"]}}, "/")), [("/a/b/深い.PDF", "3:1")])

    def test_no_secrets_is_skipped(self):
        cfg = {"ftp": [{"name": "none", "dirs": ["/"]}], "ssh": [{"name": "none", "dirs": ["/"]}], "max_file_bytes": 9, "types": {"PDF": ["pdf"]}}
        self.assertEqual(list(sources.remote_files(cfg)), [])


if __name__ == "__main__":
    unittest.main()
