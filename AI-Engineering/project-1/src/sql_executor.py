import os

import psycopg
import sqlglot
from sqlglot import exp
from dotenv import load_dotenv

load_dotenv()

ALLOWED_TABLES = {"customers", "products", "orders"}
MAX_ROWS = 100

def validate_sql(sql: str) -> str:
    statements = sqlglot.parse(sql, read="postgres")

    if len(statements) != 1 or statements[0] is None:
        raise ValueError("Only one SQL statement is allowed.")

    tree = statements[0]

    if not isinstance(tree, (exp.Select, exp.Union)):
        raise ValueError("Only SELECT queries are allowed.")

    tables = {
        table.name.lower()
        for table in tree.find_all(exp.Table)
    }

    if not tables:
        raise ValueError("Query must reference an allowed table.")

    if not tables.issubset(ALLOWED_TABLES):
        raise ValueError("Query references a disallowed table.")
    
    if tree.args.get("limit") is None:
        tree = tree.limit(MAX_ROWS)

    return tree.sql(dialect="postgres")

def execute_sql(sql: str):
    safe_sql = validate_sql(sql)

    database_url = os.environ["DATABASE_URL"]

    with psycopg.connect(database_url, autocommit=False) as conn:
        with conn.cursor() as cur:
            cur.execute("SET TRANSACTION READ ONLY")
            cur.execute(safe_sql)

            columns = [desc.name for desc in cur.description]
            rows = cur.fetchall()

    return [
        dict(zip(columns, row))
        for row in rows
    ]


if __name__ == "__main__":
    query = """
    SELECT SUM(quantity * unit_price_at_sale) AS revenue
    FROM orders
    WHERE status = 'completed'
    """

    print(execute_sql(query))