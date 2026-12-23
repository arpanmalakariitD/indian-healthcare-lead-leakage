from pathlib import Path
import sqlite3
import pandas as pd


DB_PATH = Path("data/clean/audit.db")
SQL_PATH = Path("sql/01_business_queries.sql")


def load_queries(sql_path: Path) -> list[tuple[str, str]]:
    text = sql_path.read_text(encoding="utf-8")
    parsed = []

    for idx, raw_block in enumerate(text.split(";"), start=1):
        block = raw_block.strip()
        if not block:
            continue

        lines = block.splitlines()
        if lines[0].lstrip().startswith("--"):
            title = lines[0].lstrip("- ").strip()
            query = "\n".join(
                line for line in lines if not line.lstrip().startswith("--")
            ).strip()
        else:
            title = f"Query {idx}"
            query = block

        if query:
            parsed.append((title, query))

    return parsed


def main() -> None:
    if not DB_PATH.exists():
        raise FileNotFoundError(f"Database not found: {DB_PATH}. Run 01_clean_and_load.py first.")
    if not SQL_PATH.exists():
        raise FileNotFoundError(f"SQL file not found: {SQL_PATH}")

    queries = load_queries(SQL_PATH)

    with sqlite3.connect(DB_PATH) as conn:
        for title, query in queries:
            df = pd.read_sql_query(query, conn)
            print(f"\n[{title}]")
            print(df.to_string(index=False))


if __name__ == "__main__":
    main()