#!/usr/bin/env python3
"""Make data/viewer-map.php (the file list of the admin viewer). With viewer.deploy = true in config.json,
upload admin.php and the list to the rental server over FTPS."""
import io, json, re
from pathlib import Path
import nosql, sources


def build(rows):
    lines = ["<?php", "// made by viewer_map.py", "return array("]
    for r in sorted(rows, key=nosql.sort_key):
        n = r.get("parts", 1)
        stem = r["path"].split(".part")[0]
        name = re.sub(r"[\x00-\x1f/\\\\]", "_", r["title"])[:120] + (f".{r['ext']}" if r.get("ext") else "")
        item = {"repo": f"{nosql.CFG['owner']}/{r['shard']}", "name": name, "ext": r.get("ext", ""),
                "category": r.get("category", ""), "size": r["bytes"], "part": nosql.CFG["part_bytes"],
                "paths": [r["path"]] if n == 1 else [f"{stem}.part{i:03d}" for i in range(n)]}
        lines.append(f"'{r['sha256']}' => json_decode(base64_decode('{sources.b64(json.dumps(item))}'), true),")
    return ("\n".join(lines + [");"]) + "\n").encode()


def main():
    data = build(nosql.catalog_rows())
    (nosql.ROOT / "data").mkdir(exist_ok=True)
    (nosql.ROOT / "data/viewer-map.php").write_bytes(data)
    cfg = nosql.CFG.get("viewer", {})
    if cfg.get("deploy") is not True:
        print("viewer: not uploaded (viewer.deploy is off)")
        return
    login = [sources.env("FTP", cfg["server"], k) for k in ("HOST", "USER", "PASS")]
    if not all(login):
        print("viewer: FTP secrets are not set")
        return
    ftp, folder = sources.Ftps(*login), cfg["dir"].rstrip("/")
    try:
        ftp.get().mkd(folder)
    except Exception:
        pass  # already there
    admin = (Path(__file__).resolve().parent / "template/viewer/admin.php").read_bytes()
    for name, body in (("viewer-map.php", data), ("admin.php", admin)):
        ftp.get().storbinary(f"STOR {folder}/{name}", io.BytesIO(body))
    print("viewer uploaded")


if __name__ == "__main__":
    main()
