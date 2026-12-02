import os
from dotenv import load_dotenv
from src.sql_executor import execute_sql
from groq import Groq
load_dotenv()
client = Groq(api_key=os.environ["GROQ_API_KEY"])

SCHEMA_CONTEXT = """
Database: Northstar Retail

TABLE: customers
- customer_id: unique customer ID (primary key)
- customer_name: customer's full name
- city: customer's city
- signup_date: registration date

TABLE: products
- product_id: unique product ID (primary key)
- product_name: product name
- category: product category
- unit_price: current product price

TABLE: orders
- order_id: unique order ID (primary key)
- customer_id: customer reference (foreign key)
- product_id: product reference (foreign key)
- quantity: units purchased
- order_date: date of purchase
- status: completed, cancelled, or refunded
- unit_price_at_sale: historical price per unit at purchase time

RELATIONSHIPS:
- orders.customer_id = customers.customer_id
- orders.product_id = products.product_id

BUSINESS RULES:
- Historical revenue = SUM(quantity * unit_price_at_sale)
- Only completed orders count toward completed sales revenue.
- products.unit_price is the current price, not historical price.
- Customers may have multiple orders.
- Products may appear in multiple orders.

EXAMPLE 1:
Question: What was the total value of completed orders?
SQL:
SELECT SUM(quantity * unit_price_at_sale)
FROM orders
WHERE status = 'completed';

EXAMPLE 2:
Question: How many customers are in each city?
SQL:
SELECT city, COUNT(*)
FROM customers
GROUP BY city;

EXAMPLE 3:
Question: Which products generated the highest revenue?
SQL:
SELECT p.product_name,
       SUM(o.quantity * o.unit_price_at_sale) AS revenue
FROM orders o
JOIN products p ON o.product_id = p.product_id
WHERE o.status = 'completed'
GROUP BY p.product_name
ORDER BY revenue DESC
LIMIT 5;
"""

def generate_sql(question: str) -> str:
    response = client.chat.completions.create(
        model=os.environ["GROQ_MODEL"],
        temperature=0,
        messages=[
            {
                "role": "system",
                "content": f"""
You translate questions into PostgreSQL SQL.

Use only the tables and columns in this schema:
{SCHEMA_CONTEXT}

Return exactly one read-only SELECT statement.
Do not use INSERT, UPDATE, DELETE, DROP, ALTER, CREATE, or multiple statements.
Do not include markdown fences or explanations.
If the question cannot be answered from this schema, return:
-- CANNOT_ANSWER
""",
            },
            {"role": "user", "content": question},
        ],
    )

    return response.choices[0].message.content.strip()


def ask_database(question: str, max_retries: int = 2):
    sql = generate_sql(question)

    if "-- CANNOT_ANSWER" in sql:
        return {"error": "Cannot answer using this database."}

    for attempt in range(max_retries + 1):
        try:
            results = execute_sql(sql)

            return {
                "question": question,
                "sql": sql,
                "results": results,
                "attempts": attempt + 1,
            }

        except Exception as error:
            if attempt == max_retries:
                return {
                    "question": question,
                    "error": str(error),
                    "attempts": attempt + 1,
                }

            sql = generate_sql(
                f"""
                Original question: {question}

                Previous SQL:
                {sql}

                Database error:
                {error}

                Correct the SQL. Return only one PostgreSQL SELECT statement.
                """
            )

    return {"error": "Query failed."}


if __name__ == "__main__":
    result = ask_database(
        "What was the total value of completed orders?"
    )
    print(result)