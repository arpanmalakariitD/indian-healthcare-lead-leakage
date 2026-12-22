import sqlite3
from pathlib import Path
import pandas as pd

DB_PATH = Path("data/clean/audit.db")
SQL_PATH = Path("sql/01_business_queries.sql")

sql_text = SQL_PATH.read_text(encoding="utf-8")

# Split the file on semicolons so each query runs and prints cleanly
queries = [q.strip() for q in sql_text.split(";") if q.strip()]

with sqlite3.connect(DB_PATH) as conn:
    for idx, query in enumerate(queries, start=1):
        # Skip pure comment blocks
        code_lines = [line for line in query.splitlines() if not line.strip().startswith("--")]
        if not "".join(code_lines).strip():
            continue
        title_line = next((l.strip() for l in query.splitlines() if l.strip().startswith("-- Q")), f"-- Query {idx}")
        print(f"\n{'='*70}\n{title_line}\n{'='*70}")
        result = pd.read_sql_query(query, conn)
        print(result.to_string(index=False))