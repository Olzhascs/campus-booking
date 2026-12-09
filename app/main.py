from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.database import close_db, init_db
from app.routes import router


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()      # открыть пул + применить миграции
    yield
    close_db()


app = FastAPI(title="Campus Booking — Booking Module", version="1.0", lifespan=lifespan)
app.include_router(router)


@app.get("/health", tags=["system"])
def health():
    return {"status": "ok"}
