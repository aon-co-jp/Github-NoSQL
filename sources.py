"""Find PDFs inside server folders, down to `depth` directory levels below the start folder.

folder: a folder on this machine / ssh: a VPS such as ConoHa / ftp: a rental server such as Lolipop (FTPS).
Each source yields (name, stamp, read) where stamp changes when the file changes. Nothing is written or deleted
on the server. Passwords and keys come only from environment variables (GitHub Actions secrets).
"""
import ftplib, io, os, posixpath, shlex, subprocess
from pathlib import Path


def is_pdf(name):
    return name.lower().endswith(".pdf")


def need(*names):
    missing = [n for n in names if not os.environ.get(n)]
    if missing:
        print(f"source skipped: not set: {', '.join(missing)}")
    return not missing


def folder(src, depth, limit):
    root = Path(src["path"])
    for current, dirs, files in os.walk(root, onerror=lambda e: print(f"skip folder: {type(e).__name__}")):
        level = len(Path(current).relative_to(root).parts)
        dirs[:] = sorted(d for d in dirs if level < depth)
        for name in sorted(files):
            path = Path(current) / name
            if is_pdf(name) and not path.is_symlink():
                st = path.stat()
                if st.st_size <= limit:
                    yield (f"folder:{src['name']}/{path.relative_to(root).as_posix()}",
                           f"{st.st_size}-{int(st.st_mtime)}", path.read_bytes)


def ssh(src, depth, limit):
    env = [src["env"] + s for s in ("_HOST", "_USER", "_KEY_FILE", "_KNOWN_HOSTS_FILE")]
    if not need(*env):
        return
    host, user, key, known = (os.environ[n] for n in env)
    base = ["ssh", "-i", key, "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
            "-o", f"UserKnownHostsFile={known}", "-o", "ConnectTimeout=30", f"{user}@{host}"]
    for root in src["paths"]:
        command = (f"find {shlex.quote(root)} -maxdepth {depth + 1} -type f -iname '*.pdf' "
                   f"-size -{limit + 1}c -printf '%s-%T@\\t%p\\0'")
        done = subprocess.run([*base, command], capture_output=True, timeout=900)
        if done.returncode:  # unreadable folders also end up here; keep what was found
            print(f"ssh {src['name']}: find ended with {done.returncode}")
        for item in done.stdout.decode("utf-8", "replace").split("\0"):
            if "\t" in item:
                stamp, path = item.split("\t", 1)
                yield (f"ssh:{src['name']}{path}", stamp.split(".")[0],
                       lambda p=path: subprocess.run([*base, f"cat -- {shlex.quote(p)}"], capture_output=True,
                                                     check=True, timeout=900).stdout)


def walk_ftp(ftp, root, depth):
    stack = [(root, 0)]
    while stack:
        current, level = stack.pop()
        try:
            entries = sorted(ftp.mlsd(current))
        except ftplib.error_perm as e:
            print(f"skip folder {current}: {e}")
            continue
        for name, facts in entries:
            kind, path = facts.get("type", "").lower(), posixpath.join(current, name)
            if kind == "dir" and name not in (".", "..") and level < depth:
                stack.append((path, level + 1))
            elif kind == "file" and is_pdf(name):
                yield path, int(facts.get("size", 0)), facts.get("modify", "")


def ftp(src, depth, limit):
    env = [src["env"] + s for s in ("_HOST", "_USER", "_PASSWORD")]
    if not need(*env):
        return
    host, user, password = (os.environ[n] for n in env)
    conn = ftplib.FTP_TLS(host, timeout=120)
    conn.login(user, password)
    conn.prot_p()  # encrypt file contents too
    conn.encoding = "utf-8"

    def read(path):
        buffer = io.BytesIO()
        conn.retrbinary(f"RETR {path}", buffer.write)
        return buffer.getvalue()

    for root in src["paths"]:
        for path, size, modified in list(walk_ftp(conn, root, depth)):
            if size <= limit:
                yield f"ftp:{src['name']}/{path.lstrip('/')}", f"{size}-{modified}", lambda p=path: read(p)


def scan(config):
    kinds = {"folder": folder, "ssh": ssh, "ftp": ftp}
    for src in config.get("sources", []):
        try:
            yield from kinds[src["type"]](src, config.get("max_depth", 12), config["max_pdf_bytes"])
        except Exception as e:  # one unreachable server must not stop the others
            print(f"source {src['name']} failed: {type(e).__name__}")
