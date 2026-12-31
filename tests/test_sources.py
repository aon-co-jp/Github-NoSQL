import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sources


class FakeFtp:
    def mlsd(self, path):
        level = path.count("d")
        return [("d", {"type": "dir"}), (f"{level}.PDF", {"type": "file", "size": "5", "modify": "1"})]


class Test(unittest.TestCase):
    def test_depth_12(self):
        with tempfile.TemporaryDirectory() as t:
            here = Path(t)
            for level in range(15):
                (here / f"{level}.pdf").write_bytes(b"%PDF-")
                here = here / "d"
                here.mkdir()
            found = list(sources.folder({"name": "t", "path": t}, 12, 100))
            self.assertEqual(len(found), 13)  # the start folder and 12 levels below it
        self.assertEqual(len(list(sources.walk_ftp(FakeFtp(), "/", 12))), 13)


if __name__ == "__main__":
    unittest.main()
