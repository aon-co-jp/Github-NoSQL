"""PDF files that are not linked from a web page: local folders, FTPS (rental server), SSH (VPS).

Each source yields (name, stamp, read). `stamp` is size and time: unchanged files are not downloaded again.
Connection settings come from environment variables only (GitHub Actions secrets), never from files.
"""
import base64, ftplib, io, os, shlex, ssl, subprocess, tempfile
from pathlib import Path


# Files without an extension that often hold passwords or keys: never collected.
SECRET_NAMES = ("id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", "authorized_keys", "known_hosts", "passwd", "shadow",
                "credential", "password", "secret", "token", "apikey", "api_key", "private")


def file_type(cfg, name):
    """"PDF", "IMAGE" ..., the extension itself for the "OTHER" list (DWG, GDS ...), "OTHER" for a name without an
    extension, or None (not collected: unlisted extensions, hidden files and likely secrets)."""
    name = name.rsplit("/", 1)[-1]
    if name.startswith("."):
        return None
    if "." not in name:
        return None if any(w in name.lower() for w in SECRET_NAMES) else "OTHER"
    ext = name.rsplit(".", 1)[-1].lower()
    kind = next((k for k, exts in cfg["types"].items() if ext in exts), None)
    return ext.upper() if kind == "OTHER" else kind


def b64(text):
    return base64.b64encode(text.encode()).decode()


def env(kind, name, key):
    return os.environ.get(f"NOSQL_{kind}_{name}_{key}".upper().replace("-", "_"), "")


def folder_files(folder, cfg):
    base = Path(folder["dir"]).expanduser()
    for p in sorted(base.rglob("*")):
        if file_type(cfg, p.name) and p.is_file() and not p.is_symlink():
            st = p.stat()
            yield f"folder:{folder['name']}/{p.relative_to(base).as_posix()}", f"{st.st_size}:{int(st.st_mtime)}", p.read_bytes


class Ftps:
    """FTP over TLS with certificate checking. Plain FTP is not used."""

    def __init__(self, host, user, password):
        self.login, self.conn = (host, user, password), None

    def get(self):
        if self.conn:
            try:
                self.conn.voidcmd("NOOP")
                return self.conn
            except ftplib.all_errors:
                self.conn = None
        host, user, password = self.login
        conn = ftplib.FTP_TLS(context=ssl.create_default_context(), timeout=60, encoding="utf-8")
        conn.connect(host, 21)
        conn.login(user, password)
        conn.prot_p()
        self.conn = conn
        return conn

    def walk(self, cfg, top, limit=200000):
        todo, count = [top.rstrip("/") or "/"], 0
        while todo and count < limit:
            here = todo.pop()
            for name, facts in list(self.get().mlsd(here)):
                if name in (".", ".."):
                    continue
                path = here.rstrip("/") + "/" + name
                count += 1
                if facts.get("type") == "dir":
                    todo.append(path)
                elif facts.get("type") == "file" and file_type(cfg, name):
                    yield path, f"{facts.get('size', '')}:{facts.get('modify', '')}"

    def read(self, path, limit):
        buf = io.BytesIO()

        def take(chunk):
            buf.write(chunk)
            if buf.tell() > limit:
                self.conn = None      # drop the half-read connection
                raise ValueError("too large")

        self.get().retrbinary(f"RETR {path}", take)
        return buf.getvalue()


def ftp_files(server, cfg):
    name = server["name"]
    login = [env("FTP", name, k) for k in ("HOST", "USER", "PASS")]
    if not all(login):
        print(f"ftp {name}: secrets are not set, skipped")
        return
    ftp = Ftps(*login)
    for top in server["dirs"]:
        for path, stamp in ftp.walk(cfg, top):
            yield f"ftp:{name}{path}", stamp, lambda p=path: ftp.read(p, cfg["max_file_bytes"])


def ssh_files(server, cfg):
    name = server["name"]
    host, user, key, known = (env("SSH", name, k) for k in ("HOST", "USER", "KEY", "KNOWN_HOSTS"))
    if not all((host, user, key, known)):
        print(f"ssh {name}: secrets are not set, skipped")
        return
    with tempfile.TemporaryDirectory() as tmp:      # removed after the run
        for file, text in (("key", key), ("known_hosts", known)):
            fd = os.open(f"{tmp}/{file}", os.O_WRONLY | os.O_CREAT, 0o600)
            with os.fdopen(fd, "w") as f:
                f.write(text.strip() + "\n")
        base = ["ssh", "-i", f"{tmp}/key", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
                "-o", f"UserKnownHostsFile={tmp}/known_hosts", f"{user}@{host}"]

        def remote(command):
            return subprocess.run([*base, command], check=True, capture_output=True, timeout=600).stdout

        dirs = " ".join(shlex.quote(d) for d in server["dirs"])
        names = " -o ".join(f"-iname {shlex.quote('*.' + e)}" for exts in cfg["types"].values() for e in exts)
        listing = remote(f"find {dirs} -type f \\( {names} -o ! -name '*.*' \\) -printf '%s:%T@\\t%p\\0' 2>/dev/null || true")
        for item in listing.decode("utf-8", "replace").split("\0"):
            if "\t" in item:
                stamp, path = item.split("\t", 1)
                if not file_type(cfg, path):
                    continue
                yield f"ssh:{name}{path}", stamp, lambda p=path: remote(f"cat -- {shlex.quote(p)}")


def remote_files(cfg):
    """All configured sources. One failing server does not stop the others."""
    jobs = [("folder", s, lambda s=s: folder_files(s, cfg)) for s in cfg.get("folders", [])]
    jobs += [("ftp", s, lambda s=s: ftp_files(s, cfg)) for s in cfg.get("ftp", [])]
    jobs += [("ssh", s, lambda s=s: ssh_files(s, cfg)) for s in cfg.get("ssh", [])]
    for kind, server, job in jobs:
        try:
            yield from job()
        except Exception as e:      # never print the message: it may contain the login
            print(f"{kind} {server['name']}: failed ({type(e).__name__})")
