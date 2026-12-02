SCHEMA_CONTEXT = """
Tables:

customers(
    customer_id INTEGER PRIMARY KEY,
    customer_name TEXT,
    city TEXT,
    signup_date DATE
)

products(
    product_id INTEGER PRIMARY KEY,
    product_name TEXT,
    category TEXT,
    unit_price NUMERIC
)

orders(
    order_id INTEGER PRIMARY KEY,
    customer_id INTEGER REFERENCES customers.customer_id,
    product_id INTEGER REFERENCES products.product_id,
    quantity INTEGER,
    order_date DATE,
    status TEXT,
    unit_price_at_sale NUMERIC
)

Relationships:
- orders.customer_id -> customers.customer_id
- orders.product_id -> products.product_id

Important:
- Historical sales totals must use orders.unit_price_at_sale * orders.quantity.
- products.unit_price is the current product price.
- Valid order statuses: completed, cancelled, refunded.
"""
