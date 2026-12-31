import os

# Hermetic imports: app.py constructs ChatGroq clients at import time.
# Unit tests monkeypatch those models, so fake credentials are enough.
os.environ.setdefault("GROQ_API_KEY", "test-key")
os.environ.setdefault("GROQ_MODEL", "test-model")
