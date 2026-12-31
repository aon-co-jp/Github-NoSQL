#!/usr/bin/env python3
"""Github-NoSQL: documents and media kept in private GitHub repositories (shards), with a catalog.

usage: nosql.py ingest | catalog | find WORD | status
"""
import base64, hashlib, html.parser, io, json, os, re, subprocess, sys, tempfile, time
import unicodedata, urllib.error, urllib.parse, urllib.request
from pathlib import Path

import sources

ROOT = Path(os.environ.get("NOSQL_ROOT") or Path(__file__).resolve().parent)
UA = "Github-NoSQL/1 (+owner's own sites)"


def load(name, default):
    p = ROOT / name
    return json.loads(p.read_text("utf-8")) if p.exists() else default


CFG = load("config.json", {})


def save(name, value):
    (ROOT / name).parent.mkdir(parents=True, exist_ok=True)
    (ROOT / name).write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", "utf-8")


def catalog_rows():
    p = ROOT / "data/catalog.jsonl"
    return [json.loads(x) for x in p.read_text("utf-8").splitlines() if x.strip()] if p.exists() else []


# ---------------- git and repositories ----------------
def git(*args, cwd=None):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    token = os.environ.get("GH_NOSQL_TOKEN")
    if token:  # passed in the environment, never in a URL or an argument
        basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        env.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="http.https://github.com/.extraheader",
                   GIT_CONFIG_VALUE_0=f"AUTHORIZATION: basic {basic}")
    return subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout


def remote(name):
    base = os.environ.get("NOSQL_REMOTE_BASE")  # tests: local bare repositories
    return f"{base}/{name}.git" if base else f"https://github.com/{CFG['owner']}/{name}.git"


def api(method, path, body=None):
    req = urllib.request.Request("https://api.github.com" + path, method=method,
                                 data=json.dumps(body).encode() if body else None,
                                 headers={"Authorization": "Bearer " + os.environ["GH_NOSQL_TOKEN"],
                                          "Accept": "application/vnd.github+json", "User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, {}


def create_shard(name):
    """Make the repository if it is missing. Only OpenNoSQL-* is public; a wrong visibility is refused."""
    private = not name.startswith("OpenNoSQL-")
    if os.environ.get("NOSQL_REMOTE_BASE"):
        path = Path(remote(name))
        if not path.exists():
            git("init", "-q", "--bare", "-b", "main", str(path))
        return
    code, repo = api("GET", f"/repos/{CFG['owner']}/{name}")
    if code == 404:
        body = {"name": name, "private": private, "auto_init": True, "description": "Github-NoSQL data"}
        code, repo = api("POST", f"/orgs/{CFG['owner']}/repos", body)
        if code == 404:  # the owner is a person, not an organization
            code, repo = api("POST", "/user/repos", body)
    if code not in (200, 201):
        raise SystemExit(f"cannot use repository {name}: HTTP {code}. Check the token's permissions.")
    if repo.get("private") is not private:
        raise SystemExit(f"{name} must be {'private' if private else 'public'}; refusing to store data in it")


def site_label(source):
    """The URL part of a repository name: the web host, or the "url" set for that server in config.json."""
    kind, _, rest = source.partition(":")
    if kind in ("http", "https"):
        host = urllib.parse.urlsplit(source).hostname or "web"
    elif kind == "repo":
        host = "github.com"
    else:
        name = rest.split("/", 1)[0]
        server = next((x for x in CFG.get({"folder": "folders"}.get(kind, kind), []) if x["name"] == name), {})
        host = server.get("url") or name
    host = urllib.parse.urlsplit(host).hostname or host if "//" in host else host.strip("/")
    try:
        host = host.encode("idna").decode()
    except UnicodeError:
        pass
    return re.sub(r"[^a-z0-9.-]+", "-", host.lower()).strip("-.")[:60] or "site"


def new_shard_name(state, site, kind):
    """SecretNoSQL-YYYYMMDD-URL-TYPE (-2, -3 ... when more are made on one day)."""
    used = {s["name"] for s in state["shards"]} | set(state.get("next", {}).values())
    base = f"{CFG['shard_prefix']}-{time.strftime('%Y%m%d')}-{site}-{kind}"
    name, n = base, 1
    while name in used:
        n += 1
        name = f"{base}-{n}"
    return name


def choose_shard(state, site, kind, size):
    """The open repository of this URL and type, or a new one if this file would pass the rotate limit."""
    cur = next((s for s in reversed(state["shards"]) if s["type"] == kind and s.get("site") == site), None)
    if cur and not (cur["bytes"] and cur["bytes"] + size > CFG["rotate_bytes"]):
        return cur
    name = state.setdefault("next", {}).pop(f"{site}/{kind}", None) or new_shard_name(state, site, kind)
    create_shard(name)
    if cur:
        cur["full"] = True
    state["shards"].append({"name": name, "site": site, "type": kind, "bytes": 0})
    return state["shards"][-1]


def prepare_next(state):
    """Create the next repository of each URL and type well before the current one is full."""
    newest = {(s.get("site"), s["type"]): s for s in state["shards"]}
    for (site, kind), cur in newest.items():
        key = f"{site}/{kind}"
        if cur["bytes"] >= CFG["prepare_bytes"] and key not in state.setdefault("next", {}):
            name = new_shard_name(state, site, kind)
            create_shard(name)
            state["next"][key] = name


# ---------------- collecting ----------------
def fetch(url, limit):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read(limit + 1)
        if len(data) > limit:
            raise ValueError("too large")
        return r.geturl(), r.headers.get_content_type(), data


class Links(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.found = []

    def handle_starttag(self, tag, attrs):
        for k, v in attrs:
            if v and k in ("href", "src", "data"):
                self.found.append(v)


def safe_url(u):
    p = urllib.parse.urlsplit(u)
    q = urllib.parse.quote
    return urllib.parse.urlunsplit((p.scheme, p.netloc, q(p.path, safe="/%:@!$&'()*+,;=-._~"), q(p.query, safe="=&%+"), ""))


def crawl(start):
    """PDF URLs linked from pages of the same host."""
    host = urllib.parse.urlsplit(start).hostname
    queue, seen, pdfs = [start], {start}, []
    pages = 0
    while queue and pages < CFG["max_pages"]:
        url = queue.pop(0)
        pages += 1
        try:
            final, kind, data = fetch(safe_url(url), 5 << 20)
        except Exception as e:
            print(f"skip page {url}: {type(e).__name__}")
            continue
        if urllib.parse.urlsplit(final).hostname != host or kind != "text/html":
            continue
        parser = Links()
        parser.feed(data.decode("utf-8", "replace"))
        for link in parser.found:
            u = urllib.parse.urldefrag(urllib.parse.urljoin(final, link.strip()))[0]
            p = urllib.parse.urlsplit(u)
            if p.scheme not in ("http", "https") or p.hostname != host or u in seen:
                continue
            seen.add(u)
            last = p.path.rsplit("/", 1)[-1]
            if "." in last and file_type(last):
                pdfs.append(u)
            elif "." not in last or last.lower().endswith((".html", ".htm", ".php")):
                queue.append(u)
        time.sleep(0.5)
    return pdfs


def repo_files(repo, work):
    """(source, path) for the PDF files inside one of the owner's repositories."""
    if not re.fullmatch(re.escape(CFG["owner"]) + r"/[\w.-]+", repo):
        raise SystemExit(f"only {CFG['owner']} repositories: {repo}")
    dest = Path(work) / repo.split("/")[1]
    git("clone", "-q", "--depth", "1", f"https://github.com/{repo}.git", str(dest))
    for p in sorted(dest.rglob("*")):
        if p.is_file() and not p.is_symlink() and file_type(p.name):
            yield f"repo:{repo}/{p.relative_to(dest)}", p


# ---------------- reading, category, order ----------------
def file_type(name):
    return sources.file_type(CFG, name)


def extract(data):
    try:
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(data))
        title = str((reader.metadata or {}).get("/Title") or "").strip()
        text = "\n".join((page.extract_text() or "") for page in reader.pages[:50])
        return title, text[:200_000]
    except Exception:
        return "", ""


def category(title, text):
    hay = unicodedata.normalize("NFKC", title + " " + text[:20_000]).lower()
    best, score = "その他", 0
    for name, words in CFG["categories"].items():
        n = sum(hay.count(w.lower()) for w in words) + 5 * sum(w.lower() in title.lower() for w in words)
        if n > score:
            best, score = name, n
    return best


def reading(title):
    s = unicodedata.normalize("NFKC", title).strip()
    try:
        import pykakasi
        s = "".join(x["hira"] for x in pykakasi.kakasi().convert(s))
    except ImportError:  # without pykakasi, kanji keep their code order
        s = "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in s)
    return s.casefold()


def sort_key(row):
    r = row["reading"]
    c = r[:1]
    group = 0 if c.isascii() and c.isalpha() else 1 if "ぁ" <= c <= "ん" else 2
    return group, unicodedata.normalize("NFD", r), row["title"]


def heading(row):
    group = sort_key(row)[0]
    c = row["reading"][:1]
    if group == 0:
        return c.upper()
    if group == 1:
        c = unicodedata.normalize("NFD", c)[0]
        for start, label in zip("ぁかさたなはまやらわ", "あかさたなはまやらわ"):
            if c >= start:
                best = label
        return best + "行"
    return "数字・記号・その他"


# ---------------- commands ----------------
def write_catalog(rows):
    out = ["# 資料一覧(自動作成)", f"全 {len(rows)} 件", ""]
    for cat in sorted({r["category"] for r in rows}):
        out += [f"## {cat}", ""]
        last = None
        for r in sorted((r for r in rows if r["category"] == cat), key=sort_key):
            if heading(r) != last:
                last = heading(r)
                out += ["", f"### {last}", ""]
            name = re.sub(r"[\[\]\r\n<>]", " ", r["title"])
            url = f"https://github.com/{CFG['owner']}/{r['shard']}/blob/main/{r['path']}"
            out.append(f"- [{name}]({url})")
        out.append("")
    (ROOT / "data").mkdir(exist_ok=True)
    (ROOT / "data/CATALOG.md").write_text("\n".join(out) + "\n", "utf-8")


def add_to_shard(state, work, checkouts, data, row, text):
    shard = choose_shard(state, site_label(row["source"]), row["type"], len(data) + len(text.encode()))
    name = shard["name"]
    if name not in checkouts:
        create_shard(name)
        dest = Path(work) / name
        git("clone", "-q", "--filter=blob:none", "--sparse", remote(name), str(dest))
        checkouts[name] = dest
    sha, dest = row["sha256"], checkouts[name]
    folder = f"docs/{sha[:2]}"
    (dest / folder).mkdir(parents=True, exist_ok=True)
    part, ext = CFG["part_bytes"], row["ext"]
    dot = f".{ext}" if ext else ""
    if len(data) > part:  # GitHub refuses files over 100 MiB
        files = [f"{folder}/{sha}{dot}.part{i:03d}" for i in range((len(data) + part - 1) // part)]
        for i, f in enumerate(files):
            (dest / f).write_bytes(data[i * part:(i + 1) * part])
    else:
        files = [f"{folder}/{sha}{dot}"]
        (dest / files[0]).write_bytes(data)
    stored = len(files)
    if text:
        (dest / f"{folder}/{sha}.index.txt").write_text(text, "utf-8")
        files.append(f"{folder}/{sha}.index.txt")
    git("add", "--sparse", "--", *files, cwd=dest)
    if git("status", "--porcelain", "--untracked-files=no", cwd=dest).strip():
        git("-c", "user.name=github-nosql", "-c", "user.email=actions@users.noreply.github.com",
            "commit", "-qm", f"add {sha[:12]}", cwd=dest)
        git("push", "-q", "origin", "HEAD:main", cwd=dest)
    shard["bytes"] += len(data) + len(text.encode())
    row.update(shard=name, path=files[0], parts=stored)


def ingest():
    state = load("data/shards.json", {"shards": []})
    rows = catalog_rows()
    have = {r["sha256"] for r in rows}
    added, failed, checkouts = 0, 0, {}
    seen, stamps = load("data/seen.json", {}), {}
    aliases = load("data/aliases.json", {})
    with tempfile.TemporaryDirectory() as work:
        def candidates():
            for site in CFG["sites"]:
                found = crawl(site)
                print(f"{site}: {len(found)} file link(s)")
                for url in found:
                    yield url, lambda u=url: fetch(safe_url(u), CFG["max_file_bytes"])[2]
            for repo in CFG.get("repos", []):
                for source, path in repo_files(repo, work):
                    yield source, lambda p=path: p.read_bytes()
            for source, stamp, read in sources.remote_files(CFG):
                if seen.get(source) != stamp:
                    stamps[source] = stamp
                    yield source, read

        for source, read in candidates():
            if added >= CFG["max_new_per_run"]:
                break
            try:
                data = read()
                name = urllib.parse.unquote(urllib.parse.urlsplit(source).path.rsplit("/", 1)[-1] if source.startswith("http")
                                            else source.rsplit("/", 1)[-1])
                kind = file_type(name)
                if not data or not kind or b"PRIVATE KEY-----" in data or len(data) > CFG["max_file_bytes"] or (kind == "PDF" and not data.startswith(b"%PDF-")):
                    continue
                sha = hashlib.sha256(data).hexdigest()
                if sha in have:
                    aliases[source] = sha   # same file, another place: its links can be rewritten too
                    if source in stamps:
                        seen[source] = stamps[source]
                    continue
                title, text = extract(data) if kind == "PDF" else ("", "")
                title = (title or name.rsplit(".", 1)[0]).replace("\n", " ")[:200]
                row = {"sha256": sha, "title": title, "reading": reading(title), "category": category(title, text),
                       "type": kind, "ext": name.rsplit(".", 1)[-1].lower() if "." in name else "", "source": source, "bytes": len(data), "added": time.strftime("%Y-%m-%d")}
                add_to_shard(state, work, checkouts, data, row, text)
                (ROOT / "data").mkdir(exist_ok=True)
                with open(ROOT / "data/catalog.jsonl", "a", encoding="utf-8") as f:
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
                save("data/shards.json", state)
                rows.append(row)
                have.add(sha)
                added += 1
                if source in stamps:
                    seen[source] = stamps[source]
            except subprocess.CalledProcessError as e:
                raise SystemExit("git failed: " + e.stderr[-300:])
            except Exception as e:
                failed += 1
                print(f"skip {source}: {type(e).__name__}")
    prepare_next(state)
    save("data/seen.json", seen)
    save("data/aliases.json", aliases)
    save("data/shards.json", state)
    write_catalog(rows)
    print(f"added {added}, failed {failed}, total {len(rows)}")


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "status"
    if cmd == "ingest":
        ingest()
    elif cmd == "catalog":
        write_catalog(catalog_rows())
    elif cmd == "status":
        print(json.dumps(load("data/shards.json", {}), indent=1), f"\ndocuments: {len(catalog_rows())}")
    elif cmd == "find" and len(argv) > 2:
        word = unicodedata.normalize("NFKC", argv[2]).casefold()
        for r in sorted(catalog_rows(), key=sort_key):
            if word in unicodedata.normalize("NFKC", f"{r['title']} {r['reading']} {r['category']} {r['source']}").casefold():
                print(f"{r['category']}\t{r['title']}\t{r['shard']}/{r['path']}")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
