from contextlib import asynccontextmanager

from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.responses import FileResponse

from app.api import router
from app.config import PROJECT_ROOT, get_settings


def run_migrations() -> None:
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    config.attributes["configure_logger"] = False
    command.upgrade(config, "head")


@asynccontextmanager
async def lifespan(_: FastAPI):
    if get_settings().auto_migrate:
        run_migrations()
    yield


app = FastAPI(title="AQG - Automatic Question Generation", lifespan=lifespan)
app.include_router(router)


@app.get("/", include_in_schema=False)
def home() -> FileResponse:
    return FileResponse(PROJECT_ROOT / "app" / "static" / "index.html")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
