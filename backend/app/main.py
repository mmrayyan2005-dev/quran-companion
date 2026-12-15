import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import verses, memorization, auth, bookmarks, hadith, sources
from app.db.config import settings

@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Build the Ask-search index in the background so the first person to use
    # it does not wait ~2 seconds. If it fails, it simply builds on first use.
    threading.Thread(target=verses.warm_up_search_index, daemon=True).start()
    yield


app = FastAPI(
    lifespan=lifespan,
    title="Quran Study Companion API",
    version="0.1.0",
    description="Backend for verse search, bookmarking, tafsir lookup, and memorization tracking.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(verses.router)
app.include_router(bookmarks.router)
app.include_router(memorization.router)
app.include_router(hadith.router)
app.include_router(sources.router)


@app.get("/health")
def health_check():
    return {"status": "ok"}
