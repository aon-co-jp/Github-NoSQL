import json, sys, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import sources


class Test(unittest.TestCase):
    def test_other_and_secrets(self):
        cfg = json.loads((ROOT / "config.example.json").read_text("utf-8"))
        for name in ("a.DWG", "b.s2k", "c.kicad_sch", "d.vhdl"):
            self.assertEqual(sources.file_type(cfg, name), name.rsplit(".", 1)[-1].upper())
        for name in (".env", "id_rsa", "server.key", "cert.pem", "a.php", "config.json"):
            self.assertIsNone(sources.file_type(cfg, name))


if __name__ == "__main__":
    unittest.main()
