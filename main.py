"""Compatibility entrypoint for running the backend with uvicorn.

The FastAPI app lives in `backend/main.py`.
This file re-exports `app` so `uvicorn main:app --reload` works.
"""

from backend.main import app  # noqa: F401

