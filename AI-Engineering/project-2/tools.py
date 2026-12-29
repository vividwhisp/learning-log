import sqlite3
import random
from uuid import uuid4
from datetime import datetime, timezone
from langchain_community.tools import DuckDuckGoSearchRun
from langchain_core.tools import tool
from huggingface_hub import list_models


ddg = DuckDuckGoSearchRun()


@tool("web_search")
def search_tool(query: str) -> str:
    """
    Search the internet for external information.

    Use for current events, recent developments, obscure topics,
    and information requiring external research or verification.
    Do not use for ordinary general knowledge questions.
    """

    try:
        result = ddg.invoke(query)
        return f"SEARCH_SUCCESS:\n{result}"

    except Exception as e:
        return f"SEARCH_ERROR: {type(e).__name__}: {str(e)}"


@tool("get_weather_info")
def weather_info_tool(location: str) -> str:
    """
    Get mock weather information for a specified location.

    This tool returns simulated weather data, not a real forecast.
    """

    weather_conditions = [
        {"condition": "Rainy", "temp_c": 15},
        {"condition": "Clear", "temp_c": 25},
        {"condition": "Windy", "temp_c": 20}
    ]

    data = random.choice(weather_conditions)

    return (
        f"MOCK WEATHER DATA for {location}: "
        f"{data['condition']}, {data['temp_c']}°C. "
        "This is simulated data, not a real forecast."
    )


@tool("get_hub_stats")
def hub_stats_tool(author: str) -> str:
    """
    Find the most downloaded Hugging Face model from an author.

    Requires the Hugging Face username or organization name.
    """

    try:
        models = list(
            list_models(
                author=author,
                sort="downloads",
                direction=-1,
                limit=1
            )
        )

        if not models:
            return f"No models found for author '{author}'."

        model = models[0]

        return (
            f"The most downloaded model by {author} is "
            f"{model.id} with {model.downloads:,} downloads."
        )

    except Exception as e:
        return f"HF_API_ERROR: {type(e).__name__}: {str(e)}"

@tool("create_gala_request")
def create_gala_request(
    request_details: str,
    idempotency_key: str= "",
) -> str:
    """Create a new gala event request.

    Use this when the host explicitly asks to create or register
    a request. Provide a concise description and a stable
    idempotency key for the logical operation.
    """

    if not idempotency_key.strip():
        raise ValueError("Idempotency key cannot be empty.")

    if not request_details.strip():
        raise ValueError("Request details cannot be empty.")

    request_id = f"REQ-{uuid4().hex[:8].upper()}"

    conn = sqlite3.connect("gala_requests.sqlite")

    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS gala_requests (
                request_id TEXT PRIMARY KEY,
                request_details TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)

        # Migrate an existing database without deleting its records.
        columns = {
            row[1]
            for row in conn.execute(
                "PRAGMA table_info(gala_requests)"
            ).fetchall()
        }

        if "idempotency_key" not in columns:
            conn.execute("""
                ALTER TABLE gala_requests
                ADD COLUMN idempotency_key TEXT
            """)

        conn.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS
            idx_gala_requests_idempotency_key
            ON gala_requests(idempotency_key)
            WHERE idempotency_key IS NOT NULL
        """)

        existing = conn.execute(
            """
            SELECT request_id, request_details
            FROM gala_requests
            WHERE idempotency_key = ?
            """,
            (idempotency_key,),
        ).fetchone()

        if existing:
            existing_id, existing_details = existing

            if existing_details != request_details:
                raise ValueError(
                    "This idempotency key was already used "
                    "for a different request."
                )

            return (
                f"Request already exists. "
                f"Original Request ID: {existing_id}"
            )

        conn.execute(
            """
            INSERT OR IGNORE INTO gala_requests
            (request_id, request_details, created_at, idempotency_key)
            VALUES (?, ?, ?, ?)
            """,
            (
                request_id,
                request_details,
                datetime.now(timezone.utc).isoformat(),
                idempotency_key,
            ),
        )

        # Fetch the winning record, including if another
        # concurrent call inserted the same key.
        result = conn.execute(
            """
            SELECT request_id, request_details
            FROM gala_requests
            WHERE idempotency_key = ?
            """,
            (idempotency_key,),
        ).fetchone()

        if result is None:
            raise RuntimeError("Failed to create or retrieve request.")

        existing_id, existing_details = result

        if existing_details != request_details:
            raise ValueError(
                "This idempotency key was already used "
                "for a different request."
            )

        conn.commit()

        return f"Request created successfully. Request ID: {existing_id}"

    finally:
        conn.close()