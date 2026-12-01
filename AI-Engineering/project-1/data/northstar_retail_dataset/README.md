# Northstar Retail sample dataset

Fictional business data for learning Day 43: RAG over Structured Data / Text-to-SQL.

Files:
- customers.csv: 10 customers
- products.csv: 10 products
- orders.csv: 24 order line records

Relationships:
- orders.customer_id -> customers.customer_id
- orders.product_id -> products.product_id

Notes:
- order_id identifies an order line in this simplified dataset.
- unit_price_at_sale is the historical price used for that order line.
- products.unit_price is the current catalog price and may differ from historical sale price.
- Revenue exercise convention: count only status='completed'; exclude cancelled and refunded rows.
- Dates span October and November 2025.
