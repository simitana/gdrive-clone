from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.routers import auth, files, folders, shares, sync, uploads, users

settings = get_settings()

app = FastAPI(title="Drive Clone API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(folders.router)
app.include_router(files.router)
app.include_router(uploads.router)
app.include_router(shares.router)
app.include_router(sync.router)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}
