#!/usr/bin/env python3
"""Delete server files whose backup on GitHub has been checked. OFF unless asked.

usage: cleanup.py            list what could be deleted (data/cleanup.md), delete nothing
       cleanup.py --delete   delete those files

A file is deleted only if (1) its copy is downloaded again from GitHub and has the same SHA-256, and
(2) no web page, style sheet or script on the configured servers still mentions its name.
Works on FTPS servers and "folders". Never on SSH servers (the key is read-only).
"""
import hashlib, sys, tempfile, urllib.parse, json
from pathlib import Path
import nosql, sources

PAGES = (".html", ".htm", ".php", ".css", ".js", ".json", ".xml", ".txt", ".htaccess")


def rows_by_sha():
    out = {}
    for name in ("data/catalog.jsonl", "data/public.jsonl"):
        p = nosql.ROOT / name
        for line in p.read_text("utf-8").splitlines() if p.exists() else []:
            if line.strip():
                row = json.loads(line)
                out[row["sha256"]] = row
    return out


def backed_up(row, work, checkouts):
    """Download the stored copy again and compare."""
    name = row["shard"]
    if name not in checkouts:
        dest = Path(work) / name
        nosql.git("clone", "-q", "--filter=blob:none", "--sparse", nosql.remote(name), str(dest))
        checkouts[name] = dest
    dest, path = checkouts[name], row["path"]
    nosql.git("sparse-checkout", "add", path.rsplit("/", 1)[0], cwd=dest)
    stem = path.split(".part")[0]
    parts = [path] if row.get("parts", 1) == 1 else [f"{stem}.part{i:03d}" for i in range(row["parts"])]
    digest = hashlib.sha256()
    for part in parts:
        digest.update((dest / part).read_bytes())
    return digest.hexdigest() == row["sha256"]


def mentions(name):
    forms = {name, urllib.parse.quote(name)}
    out = set()
    for f in forms:
        for enc in ("utf-8", "cp932", "euc-jp"):
            try:
                out.add(f.encode(enc).lower())
            except UnicodeError:
                pass
    return out


def tree_folder(folder):
    base = Path(folder["dir"]).expanduser()
    for p in sorted(base.rglob("*")):
        if p.is_file() and not p.is_symlink():
            yield p.relative_to(base).as_posix(), p.read_bytes, p.unlink


def tree_ftp(ftp, top, limit):
    todo = [top.rstrip("/") or "/"]
    while todo:
        here = todo.pop()
        for name, facts in list(ftp.get().mlsd(here)):
            if name in (".", ".."):
                continue
            path = here.rstrip("/") + "/" + name
            if facts.get("type") == "dir":
                todo.append(path)
            elif facts.get("type") == "file":
                yield path.lstrip("/"), lambda p=path: ftp.read(p, limit), lambda p=path: ftp.get().delete(p)


def servers():
    for s in nosql.CFG.get("folders", []):
        yield f"folder:{s['name']}", list(tree_folder(s))
    for s in nosql.CFG.get("ftp", []):
        login = [sources.env("FTP", s["name"], k) for k in ("HOST", "USER", "PASS")]
        if all(login):
            ftp = sources.Ftps(*login)
            yield f"ftp:{s['name']}", [f for top in s["dirs"] for f in tree_ftp(ftp, top, nosql.CFG["max_file_bytes"])]


def main(delete):
    rows = rows_by_sha()
    trees = list(servers())
    # Any read error here stops the run before anything is deleted.
    pages = [read().lower() for _, files in trees for rel, read, _ in files if rel.lower().endswith(PAGES)]
    report = ["# 削除した元ファイル" if delete else "# 削除できる元ファイル(まだ削除していません)", ""]
    done, checkouts = 0, {}
    with tempfile.TemporaryDirectory() as work:
        for server, files in trees:
            for rel, read, remove in files:
                name = rel.rsplit("/", 1)[-1]
                if "." not in name or name.lower().endswith(PAGES) or not nosql.file_type(name):
                    continue
                try:
                    row = rows.get(hashlib.sha256(read()).hexdigest())
                    if not row:
                        continue  # not backed up yet
                    if any(m in page for m in mentions(name) for page in pages):
                        report.append(f"- 残した(ページから参照あり): {server}/{rel}")
                    elif not backed_up(row, work, checkouts):
                        report.append(f"- 残した(控えが一致しない): {server}/{rel}")
                    else:
                        if delete:
                            remove()
                            done += 1
                        report.append(f"- {'削除' if delete else '削除可能'}: {server}/{rel} → {row['shard']}/{row['path']}")
                except Exception as e:
                    report.append(f"- 残した(確認に失敗 {type(e).__name__}): {server}/{rel}")
    (nosql.ROOT / "data").mkdir(exist_ok=True)
    (nosql.ROOT / "data/cleanup.md").write_text("\n".join(report) + "\n", "utf-8")
    print(f"deleted {done}; see data/cleanup.md")


if __name__ == "__main__":
    wanted = "--delete" in sys.argv[1:] or nosql.CFG.get("cleanup", {}).get("delete_after_backup") is True
    main(wanted)
