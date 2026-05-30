from fastapi import FastAPI, UploadFile, File, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import socketio
import os

from app.core.config import settings
from app.core.database import engine, Base, get_db
from app.api import documents, analysis, collaboration, export
from app.websocket.handlers import sio

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Academic Review System API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/uploads", StaticFiles(directory=settings.UPLOAD_DIR), name="uploads")

app.include_router(documents.router, prefix="/api/documents", tags=["documents"])
app.include_router(analysis.router, prefix="/api/analysis", tags=["analysis"])
app.include_router(collaboration.router, prefix="/api/collaboration", tags=["collaboration"])
app.include_router(export.router, prefix="/api/export", tags=["export"])

sio_app = socketio.ASGIApp(sio, app)

@app.on_event("startup")
async def startup_event():
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

@app.get("/")
async def root():
    return {"message": "Academic Review System API"}

@app.get("/health")
async def health_check():
    return {"status": "healthy"}
