import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sources

CFG = {"types": {"PDF": ["pdf"], "OTHER": ["dwg", "gds"]}}


class Test(unittest.TestCase):
    def test_suffix(self):
        for name, kind in [("a.PDF", "PDF"), ("b/plan.dwg", "DWG"), ("chip.gds", "GDS"), ("README", "OTHER"),
                           ("id_rsa", None), (".env", None), ("wp-config.php", None), ("my_token", None)]:
            self.assertEqual(sources.file_type(CFG, name), kind, name)


if __name__ == "__main__":
    unittest.main()
