#!/usr/bin/env python3
"""Write data/viewer-map.php (PDF and video files of the catalog) for the viewer. Upload it to viewer/private/."""
import nosql, relink


def main():
    rows = [r for r in nosql.catalog_rows() if r.get("ext") in ("pdf", "mp4", "webm", "mov")]
    rows.sort(key=lambda r: (r.get("category", ""), r.get("reading", "")))
    (nosql.ROOT / "data").mkdir(exist_ok=True)
    (nosql.ROOT / "data/viewer-map.php").write_bytes(relink.gateway_map({r["sha256"]: r for r in rows}))
    print(f"{len(rows)} files")


if __name__ == "__main__":
    main()
