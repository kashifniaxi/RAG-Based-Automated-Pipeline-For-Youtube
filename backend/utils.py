from urllib.parse import urlparse, parse_qs


def extract_video_id(url):
    if not url:
        return None

    # If someone accidentally passes full URL inside v=
    if "watch?v=https://" in url:
        url = url.split("watch?v=")[-1]

    parsed = urlparse(url)

    # Standard YouTube URL
    if "youtube.com" in parsed.netloc:
        video_id = parse_qs(parsed.query).get("v", [None])[0]
        if video_id and len(video_id) == 11:
            return video_id

    # Shortened URL
    if "youtu.be" in parsed.netloc:
        video_id = parsed.path.strip("/")
        if len(video_id) == 11:
            return video_id

    # Shorts / embed / v
    parts = parsed.path.split("/")
    for part in parts:
        if len(part) == 11:
            return part

    return None


# --- Transcript + Whisper fallback utilities ---

from pathlib import Path
import os
import re
import shutil
import subprocess

from dotenv import load_dotenv
from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import (
    NoTranscriptFound,
    TranscriptsDisabled,
    RequestBlocked,
    CouldNotRetrieveTranscript,
)

from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_openai import OpenAIEmbeddings, ChatOpenAI
from langchain_community.vectorstores import FAISS

# Ensure .env is loaded when this module is imported directly
load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), "venv", ".env"))

# Cache for storing vector stores
CACHE = {}

# Proxy configuration - can be set via environment variables
# Format: "http://user:pass@host:port" or "http://host:port"
PROXY = os.getenv("YOUTUBE_PROXY") or os.getenv("HTTP_PROXY") or os.getenv("http_proxy")

# Where we cache audio/transcripts to avoid rework
DATA_DIR = Path(os.getenv("RAG_DATA_DIR", ".rag_data"))
AUDIO_DIR = DATA_DIR / "audio"
TRANSCRIPT_DIR = DATA_DIR / "transcripts"
AUDIO_DIR.mkdir(parents=True, exist_ok=True)
TRANSCRIPT_DIR.mkdir(parents=True, exist_ok=True)


def _sanitize_filename(s: str) -> str:
    return re.sub(r"[^a-zA-Z0-9._-]+", "_", s)


def _transcript_cache_path(video_id: str) -> Path:
    return TRANSCRIPT_DIR / f"{_sanitize_filename(video_id)}.txt"


def _download_youtube_audio(video_id: str) -> Path:
    """Download audio as an mp3 file via yt-dlp.

    Requires: yt-dlp + ffmpeg installed.
    """

    if shutil.which("yt-dlp") is None:
        raise RuntimeError(
            "yt-dlp is not installed or not on PATH. "
            "Install it (e.g. `sudo apt-get install yt-dlp` or `pip install yt-dlp`) "
            "and ensure `yt-dlp` is available in your PATH."
        )

    if shutil.which("ffmpeg") is None:
        raise RuntimeError(
            "ffmpeg is not installed or not on PATH. "
            "Install ffmpeg (e.g. `sudo apt-get install ffmpeg`) and ensure it is in PATH."
        )

    out_tmpl = str(AUDIO_DIR / f"{_sanitize_filename(video_id)}.%(ext)s")

    cmd = [
        "yt-dlp",
        "-f",
        "bestaudio",
        "--extract-audio",
        "--audio-format",
        "mp3",
        "--no-playlist",
        "-o",
        out_tmpl,
        f"https://www.youtube.com/watch?v={video_id}",
        "--quiet",
    ]

    subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    mp3_path = AUDIO_DIR / f"{_sanitize_filename(video_id)}.mp3"
    if not mp3_path.exists():
        candidates = list(AUDIO_DIR.glob(f"{_sanitize_filename(video_id)}.*"))
        for c in candidates:
            if c.suffix.lower() == ".mp3":
                return c
        raise FileNotFoundError(f"Audio download failed for video_id={video_id}")

    return mp3_path


def _whisper_transcribe(video_id: str) -> str:
    """Robust Whisper transcription using faster-whisper (efficient)."""

    try:
        from faster_whisper import WhisperModel
    except Exception as e:
        raise RuntimeError(
            "faster-whisper is not installed. Install it to enable Whisper fallback. "
            f"Original import error: {e}"
        )

    # CPU-first default; override via env
    model_size = os.getenv("WHISPER_MODEL_SIZE", "small")
    device = os.getenv("WHISPER_DEVICE", "cpu")  # set to "cuda" if you have GPU

    if shutil.which("ffmpeg") is None:
        raise RuntimeError(
            "ffmpeg not found in PATH. Please install ffmpeg for audio extraction/decoding."
        )

    mp3_path = _download_youtube_audio(video_id)

    model = WhisperModel(
        model_size,
        device=device,
        compute_type=os.getenv(
            "WHISPER_COMPUTE_TYPE",
            "int8" if device == "cpu" else "float16",
        ),
    )

    segments, _info = model.transcribe(
        str(mp3_path),
        beam_size=int(os.getenv("WHISPER_BEAM_SIZE", "1")),
        vad_filter=bool(int(os.getenv("WHISPER_VAD_FILTER", "1"))),
        language=os.getenv("WHISPER_LANGUAGE"),
    )

    parts = [seg.text.strip() for seg in segments if getattr(seg, "text", None)]
    text = " ".join(parts).strip()

    if not text:
        raise RuntimeError(f"Whisper produced empty transcript for video_id={video_id}")

    return text


def get_transcript(video_id, proxy=None) -> str:
    """Fetch transcript for a YouTube video; fallback to Whisper if unavailable."""

    cache_path = _transcript_cache_path(video_id)
    if cache_path.exists():
        return cache_path.read_text(encoding="utf-8", errors="ignore")

    active_proxy = proxy or PROXY

    transcript_list = None

    # 1) Try youtube-transcript-api
    if active_proxy:
        try:
            transcript_list = YouTubeTranscriptApi().fetch(
                video_id,
                proxies={"http": active_proxy, "https": active_proxy},
            )
        except Exception as e:
            print(f"Proxy attempt failed: {e}")

    if transcript_list is None:
        try:
            transcript_list = YouTubeTranscriptApi().fetch(video_id)
        except NoTranscriptFound as e:
            print(f"No transcript via youtube-transcript-api for {video_id}: {e}")
            transcript_list = None
        except TranscriptsDisabled as e:
            print(f"Transcripts disabled via youtube-transcript-api for {video_id}: {e}")
            transcript_list = None
        except (RequestBlocked, CouldNotRetrieveTranscript) as e:
            print(
                f"Blocked/retrieval issue via youtube-transcript-api for {video_id}: {e}"
            )
            transcript_list = None
        except Exception as e:
            print(f"Failed fetching transcript via youtube-transcript-api for {video_id}: {e}")
            transcript_list = None

    if transcript_list is not None:
        def _get_text(item):
            if isinstance(item, dict):
                return item.get("text", "")
            return getattr(item, "text", "")

        text = " ".join([_get_text(t) for t in transcript_list]).strip()
        if text:
            cache_path.write_text(text, encoding="utf-8")
            return text

    # 2) Whisper fallback
    text = _whisper_transcribe(video_id)
    cache_path.write_text(text, encoding="utf-8")
    return text


def build_vector_store(text):
    splitter = RecursiveCharacterTextSplitter(chunk_size=500, chunk_overlap=100)
    docs = splitter.create_documents([text])

    embeddings = OpenAIEmbeddings()
    db = FAISS.from_documents(docs, embeddings)
    return db


def rag_answer(video_id, question):
    if video_id in CACHE:
        db = CACHE[video_id]
    else:
        text = get_transcript(video_id)
        db = build_vector_store(text)
        CACHE[video_id] = db

    docs = db.similarity_search(question, k=4)
    context = " ".join([d.page_content for d in docs])

    llm = ChatOpenAI(temperature=0)
    prompt = f"""
    Answer the question based only on the context below:

    {context}

    Question: {question}
    """

    response = llm.predict(prompt)
    return response

