from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from .rag_pipeline import rag_answer
from .utils import extract_video_id
import os
from dotenv import load_dotenv

# Explicitly load .env used by this project (it lives under backend/venv/.env)
load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), "venv", ".env"))

missing = [k for k in ("OPENAI_API_KEY", "OPENAI_ADMIN_KEY") if not os.getenv(k)]

# Debug: verify env loading at startup (do NOT print secrets)
print(
    "[startup] OPENAI_API_KEY is",
    "present" if os.getenv("OPENAI_API_KEY") else "missing",
    "| OPENAI_ADMIN_KEY is",
    "present" if os.getenv("OPENAI_ADMIN_KEY") else "missing",
)

# If neither user nor admin key exists, fail early with actionable message
if not os.getenv("OPENAI_API_KEY") and not os.getenv("OPENAI_ADMIN_KEY"):
    raise RuntimeError(
        "Missing OpenAI credentials. Set OPENAI_API_KEY (or OPENAI_ADMIN_KEY) "
        "in environment variables, or in backend/venv/.env."
    )


app = FastAPI()


class QuestionRequest(BaseModel):
    video_id: str | None = None
    question: str
    video_url: str | None = None


@app.post("/answer")
async def get_answer(q: QuestionRequest):
    print('entered /answer endpoint')  # 👈 ADD THIS
    print("Received question request:", q)  # 👈 ADD THIS
    try:
        # Prefer explicitly provided `video_id`
        video_id = (q.video_id or "").strip() if q.video_id else None

        # Fallback to extracting from URL
        if not video_id:
            video_id = extract_video_id(q.video_url)

        print(f"Extracted video ID: {video_id}")

        if not video_id:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Could not extract video ID from provided URL or video_id. "
                    f"Received video_id={q.video_id!r}, video_url={q.video_url!r}"
                ),
            )

        answer = rag_answer(video_id, q.question)
        return {"answer": answer}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/ask")
async def ask_question(q: QuestionRequest):
    print('entered /ask endpoint')  # 👈 ADD THIS
    print("Received question request:", q)  # 👈 ADD THIS
    print("RAW INPUT:", q.video_url)   # 👈 ADD THIS

    """Alias endpoint for /answer - matches extension expectations"""
    try:
        # Prefer explicitly provided `video_id`
        video_id = (q.video_id or "").strip() if q.video_id else None

        # Fallback to extracting from URL
        if not video_id:
            video_id = extract_video_id(q.video_url)

        print(f"Extracted video ID: {video_id}")

        if not video_id:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Could not extract video ID from provided URL or video_id. "
                    f"Received video_id={q.video_id!r}, video_url={q.video_url!r}"
                ),
            )

        answer = rag_answer(video_id, q.question)
        return {"answer": answer}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
