from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .api import router
from .config import get_settings
from .db import create_all_tables
from .jobs import run_periodic_jobs
from .logging_config import configure_logging
from .security import RateLimiter
from .telegram import TelegramPollingWorker, configure_bot_commands


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    if settings.auto_create_tables:
        create_all_tables()
    stop_event = asyncio.Event()
    tasks: list[asyncio.Task] = []
    telegram_worker: TelegramPollingWorker | None = None

    if settings.telegram_bot_token:
        # Bootstrap command menus & chat menu button once at startup
        try:
            await asyncio.to_thread(configure_bot_commands, settings)
        except Exception:
            logging.getLogger(__name__).warning("Failed to configure Telegram bot commands during startup", exc_info=True)

    if settings.telegram_bot_token and settings.telegram_mode == "polling":
        telegram_worker = TelegramPollingWorker(settings)
        tasks.append(asyncio.create_task(telegram_worker.run(), name="telegram-polling"))
    tasks.append(asyncio.create_task(run_periodic_jobs(settings, stop_event), name="periodic-jobs"))
    app.state.background_tasks = tasks
    try:
        yield
    finally:
        stop_event.set()
        if telegram_worker:
            await telegram_worker.stop()
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)


app = FastAPI(title="Subzone Store Bot", version=get_settings().app_version, lifespan=lifespan)
app.include_router(router)
rate_limiter = RateLimiter(get_settings().rate_limit_requests, get_settings().rate_limit_window_seconds)


@app.middleware("http")
async def request_rate_limit(request: Request, call_next):
    client_host = request.client.host if request.client else "unknown"
    if not rate_limiter.allow(client_host):
        return JSONResponse(status_code=429, content={"detail": "Too many requests"})
    return await call_next(request)
