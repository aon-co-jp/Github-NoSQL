import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import nosql, viewer_map


class Test(unittest.TestCase):
    def test_map(self):
        nosql.CFG.update(owner="o", part_bytes=10)
        row = {"sha256": "a" * 64, "shard": "S", "path": "d/x.mp4.part000", "parts": 2, "title": "t", "reading": "t",
               "ext": "mp4", "bytes": 15, "category": "c"}
        self.assertIn(b"json_decode", viewer_map.build([row]))


if __name__ == "__main__":
    unittest.main()
