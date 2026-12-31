#!/usr/bin/env python3
"""Convert between NoSQL (JSON Lines documents) and SQL. Works without GitHub.

  convert.py to-sql IN.jsonl|FOLDER OUT.db          SQLite database (one table per file)
  convert.py to-sql IN.jsonl|FOLDER OUT.sql [--dialect sqlite|postgres|mysql]
  convert.py to-nosql IN.db|IN.sql FOLDER           one JSON Lines file per table

Existing output is never overwritten.
"""
import base64, json, math, re, sqlite3, sys
from pathlib import Path

TYPES = {
    "sqlite": {"bool": "BOOLEAN", "int": "INTEGER", "float": "REAL", "str": "TEXT", "json": "JSON", "bytes": "BLOB", "mixed": ""},
    "postgres": {"bool": "BOOLEAN", "int": "BIGINT", "float": "DOUBLE PRECISION", "str": "TEXT", "json": "JSONB", "bytes": "BYTEA", "mixed": "JSONB"},
    "mysql": {"bool": "BOOLEAN", "int": "BIGINT", "float": "DOUBLE", "str": "LONGTEXT", "json": "JSON", "bytes": "LONGBLOB", "mixed": "JSON"},
}


def kind_of(value):
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int" if -2**63 <= value < 2**63 else "str"
    if isinstance(value, float):
        return "float"
    if isinstance(value, str):
        return "str"
    if isinstance(value, dict) and set(value) == {"$base64"}:
        return "bytes"
    return "json"


def column_kind(values):
    kinds = {kind_of(v) for v in values if v is not None}
    if kinds == {"int", "float"}:
        return "float"
    return kinds.pop() if len(kinds) == 1 else ("str" if not kinds else "mixed")


def read_jsonl(path):
    docs = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if line.strip():
            doc = json.loads(line)
            if not isinstance(doc, dict):
                raise SystemExit(f"{path}:{n}: each line must be a JSON object")
            docs.append(doc)
    return docs


def tables_from(source):
    """name -> (columns, kinds, rows) from a .jsonl file or a folder of them."""
    files = sorted(source.glob("*.jsonl")) if source.is_dir() else [source]
    if not files:
        raise SystemExit(f"no .jsonl files in {source}")
    out = {}
    for path in files:
        docs = read_jsonl(path)
        columns = list(dict.fromkeys(k for d in docs for k in d))
        if not columns:
            continue
        if len({c.lower() for c in columns}) != len(columns):
            raise SystemExit(f"{path}: two keys differ only by upper/lower case")
        kinds = [column_kind(d.get(c) for d in docs) for c in columns]
        out[path.stem] = (columns, kinds, [[d.get(c) for c in columns] for d in docs])
    return out


def cell(value, kind, dialect):
    """Python value to store. In a mixed column of PostgreSQL/MySQL every value is JSON."""
    if value is None:
        return None
    if kind == "bytes":
        return base64.b64decode(value["$base64"])
    if kind == "mixed":
        if dialect == "sqlite":
            return json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
        return json.dumps(value, ensure_ascii=False)
    if kind == "json":
        return json.dumps(value, ensure_ascii=False)
    if kind == "str" and not isinstance(value, str):
        return str(value)
    return value


def ident(name, dialect):
    q = "`" if dialect == "mysql" else '"'
    return q + name.replace(q, q * 2) + q


def literal(value, dialect):
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)):
        if isinstance(value, float) and not math.isfinite(value):
            raise SystemExit("NaN and Infinity cannot be written to SQL")
        return repr(value)
    if isinstance(value, bytes):
        return f"'\\x{value.hex()}'" if dialect == "postgres" else f"X'{value.hex()}'"
    if "\0" in value:
        raise SystemExit("a text value contains a NUL character")
    if dialect == "mysql":
        value = value.replace("\\", "\\\\")
    return "'" + value.replace("'", "''") + "'"


def statements(tables, dialect):
    for name, (columns, kinds, rows) in tables.items():
        cols = ", ".join(f"{ident(c, dialect)} {TYPES[dialect][k]}".rstrip() for c, k in zip(columns, kinds))
        yield f"CREATE TABLE {ident(name, dialect)} ({cols});"
        names = ", ".join(ident(c, dialect) for c in columns)
        for row in rows:
            values = ", ".join(literal(cell(v, k, dialect), dialect) for v, k in zip(row, kinds))
            yield f"INSERT INTO {ident(name, dialect)} ({names}) VALUES ({values});"


def to_sql(source, target, dialect="sqlite"):
    source, target = Path(source), Path(target)
    if target.exists():
        raise SystemExit(f"{target} already exists")
    tables = tables_from(source)
    if target.suffix == ".sql":
        target.write_text("\n".join(statements(tables, dialect)) + "\n", encoding="utf-8")
        return
    if dialect != "sqlite":
        raise SystemExit("for PostgreSQL or MySQL write a .sql file")
    db = sqlite3.connect(target)
    with db:
        for name, (columns, kinds, rows) in tables.items():
            db.execute(next(statements({name: (columns, kinds, [])}, "sqlite")))
            marks = ",".join("?" * len(columns))
            db.executemany(f"INSERT INTO {ident(name, 'sqlite')} VALUES ({marks})",
                           [[cell(v, k, "sqlite") for v, k in zip(row, kinds)] for row in rows])
    db.close()


def open_sql(source):
    if source.suffix != ".sql":
        return sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)
    db = sqlite3.connect(":memory:")
    # A dump file must not reach other files.
    db.set_authorizer(lambda action, *_: sqlite3.SQLITE_DENY if action == sqlite3.SQLITE_ATTACH else sqlite3.SQLITE_OK)
    db.executescript(source.read_text(encoding="utf-8"))
    return db


def from_sql(value, declared):
    if isinstance(value, bytes):
        return {"$base64": base64.b64encode(value).decode()}
    if "BOOL" in declared and value in (0, 1):
        return bool(value)
    if "JSON" in declared and isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return value
    return value


def to_nosql(source, folder):
    source, folder = Path(source), Path(folder)
    if not source.is_file():
        raise SystemExit(f"{source} not found")
    db = open_sql(source)
    names = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite\\_%' ESCAPE '\\'")]
    folder.mkdir(parents=True, exist_ok=True)
    for name in names:
        info = db.execute(f"PRAGMA table_info({ident(name, 'sqlite')})").fetchall()
        columns, declared = [r[1] for r in info], [r[2].upper() for r in info]
        out = folder / (re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", name).lstrip(".") or "table")
        with open(f"{out}.jsonl", "x", encoding="utf-8") as f:
            for row in db.execute(f"SELECT * FROM {ident(name, 'sqlite')}"):
                doc = {c: from_sql(v, d) for c, v, d in zip(columns, row, declared)}
                f.write(json.dumps(doc, ensure_ascii=False) + "\n")
    db.close()


def main(argv):
    args, dialect = argv[1:], "sqlite"
    if "--dialect" in args:
        i = args.index("--dialect")
        dialect = args[i + 1] if i + 1 < len(args) else ""
        del args[i:i + 2]
    if len(args) != 3 or args[0] not in ("to-sql", "to-nosql") or dialect not in TYPES:
        raise SystemExit(__doc__)
    to_sql(args[1], args[2], dialect) if args[0] == "to-sql" else to_nosql(args[1], args[2])


if __name__ == "__main__":
    main(sys.argv)
