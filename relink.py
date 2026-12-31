#!/usr/bin/env python3
"""Rewrite links in web pages so that they point to the copies kept in the private repositories.

usage: relink.py            preview (writes data/relink.md, changes nothing)
       relink.py --apply    change the pages; originals are kept in data/backup/

mode "github"  : link to github.com. Only people who can see the private repository can open it.
mode "gateway" : link to gateway.php on your server, which reads the file with a token. Visitors can open it.
Only <a href> links in .html / .htm files are changed. Files on the server are never deleted.
"""
import io, json, posixpath, re, sys, urllib.parse
from pathlib import Path
import nosql, sources

LINK = re.compile(rb"""(<a\b[^<>]*?\bhref\s*=\s*)(["'])(.*?)\2""", re.I | re.S)


def index():
    """source (decoded) -> catalog row, including other places where the same file was found."""
    rows = nosql.catalog_rows()
    by_sha = {r["sha256"]: r for r in rows}
    listed = nosql.ROOT / "data/public.jsonl"
    public = [json.loads(x) for x in listed.read_text("utf-8").splitlines() if x] if listed.exists() else []
    public = {r["sha256"]: {**r, "public": True} for r in public}
    by_sha.update(public)
    found = {urllib.parse.unquote(r["source"]): by_sha[r["sha256"]] for r in rows + list(public.values())}
    for source, sha in nosql.load("data/aliases.json", {}).items():
        if sha in by_sha:
            found.setdefault(urllib.parse.unquote(source), by_sha[sha])
    return found


def lookup(found, href, prefix, root, page, site):
    """href as written on page (a path under root) -> catalog row or None."""
    parts = urllib.parse.urlsplit(href.strip())
    host = urllib.parse.urlsplit(site).hostname if site else None
    if parts.scheme not in ("", "http", "https") or (parts.netloc and parts.hostname not in (host, f"www.{host}")):
        return None
    path = urllib.parse.unquote(parts.path)
    if not path:
        return None
    if not path.startswith("/"):
        path = posixpath.join("/" + posixpath.dirname(page), path)
        path = posixpath.normpath(path)
    else:
        path = posixpath.normpath(path)
    web = []
    if site:
        web = [f"{s}://{h}{path}" for s in ("https", "http") for h in (host, f"www.{host}")]
    for key in [prefix + posixpath.join(root, path.lstrip("/")).lstrip("/")] + web:
        if key in found:
            return found[key]
    return None


def target(cfg, row, used):
    if row.get("public"):
        return f"https://github.com/{nosql.CFG['owner']}/{row['shard']}/raw/main/{urllib.parse.quote(row['path'])}"
    if cfg.get("mode") == "gateway":
        used[row["sha256"]] = row
        return f"{cfg['gateway_url']}?f={row['sha256']}"
    name = urllib.parse.quote(row["path"])
    return f"https://github.com/{nosql.CFG['owner']}/{row['shard']}/blob/main/{name}"


def rewrite(cfg, found, html, prefix, root, page, site, used):
    changes = []

    def one(m):
        raw = m.group(3)
        try:
            href = raw.decode("utf-8")
        except UnicodeDecodeError:
            href = raw.decode("cp932", "replace")
        href = href.replace("&amp;", "&")
        row = lookup(found, href, prefix, root, page, site)
        # A file kept in several parts can only be opened through the gateway.
        parts = (row or {}).get("parts", 1)
        # With publishing on, a link is changed only when visitors can open the new address.
        hidden = row and not row.get("public") and cfg.get("mode") != "gateway" and nosql.CFG.get("public", {}).get("enabled")
        if not row or hidden or (parts > 1 and (row.get("public") or cfg.get("mode") != "gateway")):
            return m.group(0)
        new = target(cfg, row, used)
        changes.append((href, new))
        return m.group(1) + m.group(2) + new.encode("ascii") + m.group(2)

    return LINK.sub(one, html), changes


def gateway_map(used):
    """PHP file read by gateway.php: only these files can be requested."""
    lines = ["<?php", "// made by relink.py", "return array("]
    for sha, r in used.items():
        stem = r["path"].split(".part")[0]
        paths = [r["path"]] if r.get("parts", 1) == 1 else [f"{stem}.part{i:03d}" for i in range(r["parts"])]
        name = re.sub(r"[^\w.-]", "_", r["title"])[:80] + (f".{r['ext']}" if r.get("ext") else "")
        item = {"repo": f"{nosql.CFG['owner']}/{r['shard']}", "paths": paths, "name": name, "ext": r.get("ext", ""),
                "title": r["title"], "category": r.get("category", "その他")}
        lines.append(f"'{sha}' => json_decode(base64_decode('{sources.b64(json.dumps(item))}'), true),")
    return ("\n".join(lines + [");"]) + "\n").encode()


def pages_folder(folder):
    base = Path(folder["dir"]).expanduser()
    for p in sorted(base.rglob("*")):
        if p.suffix.lower() in (".html", ".htm") and p.is_file() and not p.is_symlink():
            yield p.relative_to(base).as_posix(), p.read_bytes(), lambda data, p=p: p.write_bytes(data)


def pages_ftp(ftp, top):
    todo = [top.rstrip("/") or "/"]
    while todo:
        here = todo.pop()
        for name, facts in list(ftp.get().mlsd(here)):
            if name in (".", ".."):
                continue
            path = here.rstrip("/") + "/" + name
            if facts.get("type") == "dir":
                todo.append(path)
            elif facts.get("type") == "file" and name.lower().endswith((".html", ".htm")):
                yield (path.lstrip("/"), ftp.read(path, 5 << 20),
                       lambda data, p=path: ftp.get().storbinary(f"STOR {p}", io.BytesIO(data)))


def main(apply):
    cfg = nosql.CFG.get("relink", {})
    if cfg.get("mode") == "gateway" and not str(cfg.get("gateway_url", "")).startswith("https://"):
        raise SystemExit('relink.gateway_url must be an https:// address')
    found, used, report = index(), {}, ["# リンク書き換えの結果" if apply else "# リンク書き換えの予定(まだ変更していません)", ""]
    jobs = [("folder", s, pages_folder(s)) for s in nosql.CFG.get("folders", [])]
    for server in nosql.CFG.get("ftp", []):
        login = [sources.env("FTP", server["name"], k) for k in ("HOST", "USER", "PASS")]
        if all(login):
            ftp = sources.Ftps(*login)
            jobs += [("ftp", server, pages_ftp(ftp, top)) for top in server["dirs"]]
    for kind, server, pages in jobs:
        name, url = server["name"], server.get("url", "")
        site = url if "//" in url else f"https://{url}" if url else ""
        # "webroot": the folder (inside the FTP or local top) that the web address "/" shows.
        root = server.get("webroot", "").strip("/")
        for rel, html, write in pages:
            page = rel[len(root):].lstrip("/") if root and rel.startswith(root + "/") else rel
            new, changes = rewrite(cfg, found, html, f"{kind}:{name}/", root, page, site, used)
            if not changes:
                continue
            report += [f"## {kind}:{name}/{rel}"] + [f"- `{a}` → {b}" for a, b in changes]
            if apply:
                keep = nosql.ROOT / "data/backup" / kind / name / rel
                keep.parent.mkdir(parents=True, exist_ok=True)
                if not keep.exists():
                    keep.write_bytes(html)
                write(new)
    (nosql.ROOT / "data").mkdir(exist_ok=True)
    (nosql.ROOT / "data/relink.md").write_text("\n".join(report) + "\n", "utf-8")
    if used:  # keep earlier entries: pages rewritten before still point to them
        all_used = nosql.load("data/gateway.json", {})
        all_used.update(used)
        nosql.save("data/gateway.json", all_used)
        (nosql.ROOT / "data/gateway-map.php").write_bytes(gateway_map(all_used))
    print("see data/relink.md")


if __name__ == "__main__":
    main("--apply" in sys.argv[1:])
