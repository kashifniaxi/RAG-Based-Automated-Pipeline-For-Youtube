# YouTube RAG Chat (Extension + Backend)

A Chrome extension that lets you ask questions about the currently opened YouTube video. It automatically:

1. Extracts the video ID from the page URL
2. Retrieves the video transcript (with a Whisper fallback when captions are unavailable)
3. Builds a local retrieval index (FAISS) over transcript chunks
4. Uses an LLM to answer strictly from retrieved context

---

## What problems this solves

- **“I watched the video, but I can’t find the exact answer.”**  
  Converts long-form video content into searchable text and answers directly from relevant transcript passages.

- **Transcripts are missing or blocked on many videos.**  
  Attempts to fetch captions via `youtube-transcript-api`. If that fails, it falls back to **Whisper** transcription (via `faster-whisper`) using **yt-dlp + ffmpeg**.

- **Repeated questions waste time.**  
  - Transcript text is cached on disk under `.rag_data/transcripts/`
  - Vector stores are cached in-memory by `video_id`

- **LLM responses hallucinate or drift.**  
  The prompt instructs the model to answer *based only on the retrieved context*.

---

## Architecture overview

### Frontend (Chrome extension)
- `extension/content.js`
  - Injects a floating “Ask Video” button and a small chat UI
  - Sends questions to the backend at:
    - `POST http://127.0.0.1:8000/ask`
  - Uses the current tab URL as `video_url`

### Backend (FastAPI)
- `backend/main.py`
  - Defines `/ask` and `/answer` endpoints (aliasing `/ask` to the same logic)
  - Extracts `video_id` from request payload (`video_id` or `video_url`)
  - Calls `rag_answer(video_id, question)`

- `backend/utils.py`
  - `extract_video_id(url)` parses YouTube URLs in multiple formats
  - `get_transcript(video_id)`:
    1. tries `YouTubeTranscriptApi`
    2. if unavailable, transcribes audio via Whisper fallback
  - Transcript caching + audio download utilities

- `backend/rag_pipeline.py`
  - `rag_answer(video_id, question)`:
    1. builds/loads a FAISS vector store from transcript chunks
    2. retrieves top-k relevant chunks
    3. asks `ChatOpenAI` with a context-only prompt

---

## Use cases

### 1) Q&A while studying a course
- Open a lecture on YouTube
- Ask: “What is the key difference between X and Y?”
- The extension retrieves the most relevant transcript segments and answers.

### 2) Finding a specific explanation quickly
- Open a technical walkthrough
- Ask: “Where does it mention the limitation of approach Z?”
- The response is grounded in transcript context instead of guessing.

### 3) Summarizing or extracting decisions
- Ask: “What were the main conclusions?”
- The assistant composes an answer using retrieved transcript chunks.

### 4) Dealing with videos that don’t have captions
- When `youtube-transcript-api` can’t fetch captions, Whisper fallback transcribes audio.
- This makes the extension usable even for creator content without accessible captions.

---

## Setup

### Prerequisites
- **Python 3.10+** (recommended)
- **FastAPI** + dependencies (installed via your Python environment)
- **FFmpeg** installed (required for audio extraction/decoding)
- **yt-dlp** installed (required for Whisper fallback audio download)

On Ubuntu/Debian:
```bash
sudo apt-get update
sudo apt-get install -y ffmpeg yt-dlp
```

### Environment variables
Create/set variables used by the backend:

- `OPENAI_API_KEY` *(required)*
- `OPENAI_ADMIN_KEY` *(optional for this project, but backend checks for either API key)*

Whisper fallback configuration (optional):
- `WHISPER_MODEL_SIZE` (default: `small`)
- `WHISPER_DEVICE` (default: `cpu`)
- `WHISPER_COMPUTE_TYPE` (default: `int8` on CPU, `float16` on GPU)
- `WHISPER_BEAM_SIZE` (default: `1`)
- `WHISPER_VAD_FILTER` (default: `1`)
- `WHISPER_LANGUAGE` (optional)

Proxy support (optional):
- `YOUTUBE_PROXY` or `HTTP_PROXY` / `http_proxy`

Transcript/vector storage (optional):
- `RAG_DATA_DIR` (default: `.rag_data`)

> Note: `backend/main.py` loads `.env` from `backend/venv/.env`.

---

## Run backend

Start the API server:
```bash
uvicorn backend.main:app --reload --port 8000
```

The API will expose:
- `POST /ask`
- `POST /answer`

Request payload:
```json
{
  "video_url": "https://www.youtube.com/watch?v=VIDEO_ID",
  "question": "Your question here"
}
```

Response:
```json
{
  "answer": "..."
}
```

---

## Load the Chrome extension

1. Open Chrome → `chrome://extensions`
2. Enable **Developer mode**
3. Click **Load unpacked**
4. Select the `extension/` folder

Then:
- Navigate to a YouTube video URL (matches `https://www.youtube.com/*`)
- Use the floating **📌 Ask Video** UI

---

## How retrieval and answering works

1. **Transcript acquisition**
   - Attempts captions retrieval via `youtube-transcript-api`
   - If not available: downloads audio via `yt-dlp`, extracts/decodes with `ffmpeg`, transcribes with `faster-whisper`
   - Saves transcript to `.rag_data/transcripts/<video_id>.txt`

2. **Indexing**
   - Transcript is split into overlapping chunks (chunk size 500, overlap 100)
   - Each chunk is embedded using OpenAI embeddings
   - Stored in an in-memory FAISS index per `video_id`

3. **Question answering**
   - Retrieves the top 4 most similar chunks
   - Concatenates them into a single context string
   - Prompts the LLM to answer based only on retrieved context

---

## Troubleshooting

### `yt-dlp` or `ffmpeg` not found
The Whisper fallback requires both tools on PATH.
- Verify:
```bash
which yt-dlp
which ffmpeg
```

### Transcript fetch fails
This is expected for some videos.
- Ensure captions exist OR rely on Whisper fallback
- Install Whisper dependencies and confirm ffmpeg/yt-dlp

### Backend won’t start / missing OpenAI keys
- Set `OPENAI_API_KEY` in the environment (or the `.env` loaded by `backend/main.py`).

### Extension calls fail
- Ensure backend is running and listening on `http://127.0.0.1:8000`
- Check CORS/network assumptions (the extension directly calls localhost)

---

## Notes / limitations

- **First question for a new video may be slow** because transcript retrieval and indexing happens before answering.
- **Vector store caching is in-memory**: restarting the backend clears the in-memory cache.
- The “answer grounded in context” behavior depends on the quality of transcript chunk retrieval.

---

## File map

- `extension/content.js` – UI + calls backend `/ask`
- `extension/manifest.json` – content script registration
- `backend/main.py` – FastAPI endpoints
- `backend/utils.py` – transcript fetching + Whisper fallback + caching
- `backend/rag_pipeline.py` – FAISS retrieval + LLM answering


