"""Runs admin.php with PHP's own web server, a fake GitHub and a fake mail program."""
import http.cookiejar, http.server, json, os, re, shutil, socket, subprocess, tempfile, threading, time, unittest
import urllib.error, urllib.parse, urllib.request
from pathlib import Path

ADMIN = Path(__file__).resolve().parents[1] / "template/admin"
DATA = bytes(range(100))
ROW = {"sha256": "a" * 64, "title": "動画", "reading": "どうが", "category": "その他", "type": "VIDEO",
       "ext": "mp4", "shard": "S", "path": "docs/aa/x.mp4.part000", "parts": 3, "bytes": 100}


class Fake(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        path = urllib.parse.unquote(self.path)
        if path.endswith("catalog.jsonl"):
            body = (json.dumps(ROW) + "\n").encode()
        else:
            i = int(path[-3:])
            body = DATA[i * 40:(i + 1) * 40]
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


@unittest.skipUnless(shutil.which("php"), "php is not installed")
class Test(unittest.TestCase):
    def test_login_and_range(self):
        fake = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=fake.serve_forever, daemon=True).start()
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "nosql-admin-config.php").write_text(
                "<?php return array('emails'=>array('me@example.com'),'from'=>'x@example.com','owner'=>'o','index'=>'I',"
                f"'token'=>'t','part_bytes'=>40,'api'=>'http://127.0.0.1:{fake.server_port}');")
            mail = Path(tmp, "mail.txt")
            php = subprocess.Popen(["php", "-d", f"sendmail_path=cat >> {mail}", "-S", f"127.0.0.1:{port}", "-t", str(ADMIN)],
                                   env=dict(os.environ, NOSQL_ADMIN_DIR=tmp, no_proxy="127.0.0.1"),
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

                def call(query="", data=None, headers={}):
                    req = urllib.request.Request(f"http://127.0.0.1:{port}/admin.php{query}",
                                                 urllib.parse.urlencode(data).encode() if data else None, headers)
                    try:
                        with opener.open(req, timeout=20) as r:
                            return r.status, r.read()
                    except urllib.error.HTTPError as e:
                        return e.code, e.read()

                for _ in range(50):
                    try:
                        page = call()[1]
                        break
                    except OSError:
                        time.sleep(0.1)
                csrf = re.search(rb'name="csrf" value="(\w+)"', page).group(1).decode()
                self.assertEqual(call("?a=file&id=" + "a" * 64)[0], 403)
                call("?a=send", {"csrf": csrf, "email": "other@example.com"})
                self.assertFalse(mail.exists())
                call("?a=send", {"csrf": csrf, "email": "me@example.com"})
                code = re.search(r": (\d{6})", mail.read_text("utf-8", "replace")).group(1)
                wrong = "000000" if code != "000000" else "111111"
                self.assertIn("違う", call("?a=login", {"csrf": csrf, "code": wrong})[1].decode())
                self.assertIn("ログアウト", call("?a=login", {"csrf": csrf, "code": code})[1].decode())
                self.assertEqual(call("?a=file&id=" + "a" * 64), (200, DATA))
                self.assertEqual(call("?a=file&id=" + "a" * 64, headers={"Range": "bytes=35-84"}), (206, DATA[35:85]))
                self.assertIn(b"<video", call("?a=view&id=" + "a" * 64)[1])
            finally:
                php.terminate()
                php.wait()
                fake.shutdown()
                fake.server_close()


if __name__ == "__main__":
    unittest.main()
