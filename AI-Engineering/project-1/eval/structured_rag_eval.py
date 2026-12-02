
from src.text_to_sql import ask_database

questions = [
    "How many orders are there?",
    "What is the total value of completed orders?",
    "How many orders were cancelled?",
    "What is the total completed order value for each product category?",
    "Which customer placed the most orders?",
]

for i, question in enumerate(questions, start=1):
    print(f"\n{'=' * 60}")
    print(f"Q{i}: {question}")

    result = ask_database(question)

    print("SQL:", result.get("sql", "Failed"))
    print("Results:", result.get("results", result.get("error")))
    print("Attempts:", result.get("attempts", "N/A"))
