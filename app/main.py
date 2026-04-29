from fastapi import FastAPI
from app.api import chat
from app.api import auth
from app.core.database import engine, Base

from fastapi.middleware.cors import CORSMiddleware

app = FastAPI()

# 👇 ADD CORS HERE (after app = FastAPI())
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # allow all (for development)
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat.router, prefix="/api")
app.include_router(auth.router, prefix="/api")

@app.on_event("startup")
async def on_startup():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

@app.get("/")
async def root():
    return {"message": "API is running 🚀"}