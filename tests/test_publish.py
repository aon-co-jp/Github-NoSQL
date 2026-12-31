import io, sys, unittest, zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import publish


def docx(text, extra=None):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", f"<w:t>{text}</w:t>")
        if extra:
            z.writestr(extra, "x")
    return buf.getvalue()


class Test(unittest.TestCase):
    def test_checks(self):
        words = ["山田 太郎"]
        check = lambda data, ext="docx": publish.check(data, ext, "a." + ext, words)
        self.assertIsNone(check(docx("製品の説明")))
        for bad in ("山田　太郎", "<w:r>山</w:r>田太郎", "a@example.com", "090-1234-5678", "〒197-0000"):
            self.assertIsNotNone(check(docx(bad)), bad)
        self.assertIsNotNone(check(docx("ok", "word/media/1.png")))
        self.assertIsNotNone(check(b"\x89PNG", "png"))


if __name__ == "__main__":
    unittest.main()
