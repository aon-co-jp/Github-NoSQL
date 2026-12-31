import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sources


class Test(unittest.TestCase):
    def test_twelve_levels_and_below(self):
        with tempfile.TemporaryDirectory() as t:
            deep = Path(t).joinpath(*["d"] * 12)
            deep.mkdir(parents=True)
            (deep / "a.PDF").write_bytes(b"%PDF-")
            self.assertEqual(len(list(sources.folder_files({"name": "t", "dir": t}, {"types": {"PDF": ["pdf"]}}))), 1)


if __name__ == "__main__":
    unittest.main()
