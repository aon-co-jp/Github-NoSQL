#!/usr/bin/env python3
"""Copy files that the websites already link to into PUBLIC "OpenNoSQL-date-URL-TYPE" repositories.

A file is published only if (1) it can be downloaded from a configured site without any login, and
(2) its text could be read and holds no private word, e-mail address, phone number or postal code,
or (3) its SHA-256 is written in data/approve.txt. Everything else is listed in data/review.md.
Off unless config.json has public.enabled = true and public.private_words is not empty.
"""
import hashlib, io, json, re, sys, tempfile, time, unicodedata, urllib.parse, zipfile
import nosql

PATTERNS = {
    "e-mail": re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"),
    "phone": re.compile(r"(?<![\d-])0\d{1,4}-\d{1,4}-\d{3,4}(?![\d-])|(?<!\d)0[789]0\d{8}(?!\d)"),
    "postal code": re.compile(r"〒\s*\d{3}-?\d{4}"),
}


def squeeze(text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text)).casefold()


def read_text(data, ext):
    """All text and metadata of the file, or None if it cannot be checked (pictures, sound, video, unknown)."""
    try:
        if ext == "pdf":
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(data))
            body = "\n".join(page.extract_text() or "" for page in reader.pages)
            meta = " ".join(str(v) for v in (reader.metadata or {}).values())
            return f"{body}\n{meta}" if body.strip() else None
        if ext in ("docx", "xlsx", "pptx", "odt", "ods", "odp"):
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                names = [n for n in z.namelist() if not n.endswith("/")]
                if any(not n.endswith((".xml", ".rels")) and n != "mimetype" for n in names):
                    return None  # embedded pictures or other files
                raw = "".join(z.read(n).decode("utf-8", "replace") for n in names if not n.endswith(".rels"))
            return re.sub(r"<[^>]+>", "", raw) + " " + raw
    except Exception:
        return None
    return None


def check(data, ext, name, words):
    """Reason to hold the file back, or None."""
    text = read_text(data, ext)
    if text is None:
        return "中身を自動で確認できない"
    text = unicodedata.normalize("NFKC", f"{name}\n{text}")
    if any(squeeze(w) in squeeze(text) for w in words):
        return "非公開の言葉を含む"
    return next((f"{label} を含む" for label, p in PATTERNS.items() if p.search(text)), None)


def main():
    cfg = nosql.CFG.get("public", {})
    words = [w for w in cfg.get("private_words", []) if squeeze(w)]
    if cfg.get("enabled") is not True:
        print("publishing is off")
        return
    if not words:
        raise SystemExit("public.private_words is empty: nothing is published")
    nosql.CFG["shard_prefix"] = "OpenNoSQL"
    approve = nosql.ROOT / "data/approve.txt"
    approved = set(approve.read_text("utf-8").split()) if approve.exists() else set()
    state = nosql.load("data/public-shards.json", {"shards": []})
    listed = nosql.ROOT / "data/public.jsonl"
    done = {json.loads(x)["sha256"] for x in listed.read_text("utf-8").splitlines() if x} if listed.exists() else set()
    held, added, checkouts = [], 0, {}
    (nosql.ROOT / "data").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as work:
        for site in nosql.CFG["sites"]:
            for url in nosql.crawl(site):
                if added >= nosql.CFG["max_new_per_run"]:
                    break
                try:
                    data = nosql.fetch(nosql.safe_url(url), nosql.CFG["max_file_bytes"])[2]  # no login, no token
                except Exception as e:
                    print(f"skip a link: {type(e).__name__}")
                    continue
                name = urllib.parse.unquote(url.split("?")[0].rsplit("/", 1)[-1])
                kind = nosql.file_type(name)
                sha = hashlib.sha256(data).hexdigest()
                if not data or not kind or sha in done or b"PRIVATE KEY-----" in data:
                    continue
                ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
                reason = None if sha in approved else check(data, ext, name, words)
                if reason:
                    held.append(f"- {reason}: {url}\n  `{sha}`")
                    continue
                title = name.rsplit(".", 1)[0][:200]
                row = {"sha256": sha, "title": title, "type": kind, "ext": ext, "source": url,
                       "bytes": len(data), "added": time.strftime("%Y-%m-%d")}
                nosql.add_to_shard(state, work, checkouts, data, row, "")
                with open(listed, "a", encoding="utf-8") as f:
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
                nosql.save("data/public-shards.json", state)
                done.add(sha)
                added += 1
    nosql.prepare_next(state)
    nosql.save("data/public-shards.json", state)
    (nosql.ROOT / "data/review.md").write_text("\n".join(
        ["# 公開を保留したファイル", "公開してよければ、下の英数字(SHA-256)を `data/approve.txt` に1行で足してください。", ""] + held) + "\n", "utf-8")
    print(f"published {added}, held {len(held)}")


if __name__ == "__main__":
    main()
