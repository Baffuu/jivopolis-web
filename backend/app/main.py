import asyncio
import contextlib
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlparse

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand, MenuButtonWebApp, WebAppInfo
import importlib.util

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, ORJSONResponse

_DEFAULT_RESPONSE_CLASS = (
    ORJSONResponse if importlib.util.find_spec("orjson") is not None else JSONResponse
)
from fastapi.staticfiles import StaticFiles
from loguru import logger
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .api.routes import (
    activities,
    admin,
    auth,
    bootstrap,
    clans,
    club,
    content,
    economy,
    events,
    expansion,
    fun,
    life,
    mega,
    player,
    social,
    story,
    travel,
    world,
)
from .bot import router as bot_router
from .core.config import get_settings
from .db import async_session_factory, init_db
from .services.notify_service import set_active_bot, tglog
from .services.user_service import ensure_world_initialized
from .services.world_updater import run_world_tick

FRONTEND_DIST_DIR = Path(__file__).resolve().parents[2] / "frontend" / "dist"


async def _world_updater_loop() -> None:
    while True:
        try:
            async with async_session_factory() as db:
                await run_world_tick(db)
        except Exception as exc:
            logger.exception(f"World updater error: {exc}")
        await asyncio.sleep(60)


@asynccontextmanager
async def lifespan(app_instance: FastAPI) -> AsyncGenerator[None, None]:
    settings = get_settings()
    await init_db()
    async with async_session_factory() as db:
        await ensure_world_initialized(db)
        await run_world_tick(db)

    updater_task = asyncio.create_task(_world_updater_loop())
    bot: Bot | None = None
    dp: Dispatcher | None = None
    polling_task: asyncio.Task[None] | None = None

    if settings.bot_token:
        bot = Bot(
            token=settings.bot_token,
            default=DefaultBotProperties(parse_mode=ParseMode.HTML),
        )
        set_active_bot(bot)
        try:
            me = await bot.get_me()
            app_instance.state.bot_username = me.username
            if settings.webapp_url.startswith("https://"):
                await bot.set_chat_menu_button(
                    menu_button=MenuButtonWebApp(
                        text="🎮 Живополис",
                        web_app=WebAppInfo(url=settings.webapp_url),
                    )
                )
            await bot.set_my_commands(
                [
                    BotCommand(command="start", description="Открыть игру Живополис"),
                    BotCommand(command="id", description="Узнать свой Telegram ID"),
                    BotCommand(command="donate", description="Угостить тюленей чаем ☕"),
                    BotCommand(command="help", description="Справка и команды"),
                ]
            )
            logger.info(
                f"Bot @{me.username} ready | webapp={settings.webapp_url} | beta_ids={len(settings.beta_user_ids) or 'OPEN'}"
            )
        except Exception as exc:
            logger.warning(f"Telegram bot metadata/menu setup failed: {exc}")

        dp = Dispatcher()
        dp.include_router(bot_router)
        polling_task = asyncio.create_task(
            dp.start_polling(bot, handle_signals=False)
        )
        logger.info("aiogram 3 bot polling started")
        await tglog("🚀 Живополис запущен!", tag="#restart")
    else:
        logger.info("BOT_TOKEN is empty; running API without Telegram bot polling")

    try:
        yield
    finally:
        await tglog("🛑 Остановка сервера Живополиса", tag="#shutdown")
        updater_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await updater_task
        if polling_task is not None and dp is not None:
            polling_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await polling_task
        set_active_bot(None)
        if bot is not None:
            await bot.session.close()


_SKIP_GZIP_EXTS = (
    ".webp",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".ico",
    ".woff2",
    ".mp3",
    ".ogg",
    ".mp4",
)


class _SmartGZipMiddleware:
    """Apply fast GZip (level 5) to text/JSON/JS/CSS while bypassing SSE and pre-compressed binaries."""

    def __init__(self, app: ASGIApp, minimum_size: int = 500) -> None:
        self.app = app
        self.gzip = GZipMiddleware(app, minimum_size=minimum_size, compresslevel=5)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            path = scope.get("path", "").lower()
            if (
                path.startswith("/api/events/stream")
                or path.startswith("/api/world/radio/audio")
                or path.endswith(_SKIP_GZIP_EXTS)
            ):
                await self.app(scope, receive, send)
                return
        await self.gzip(scope, receive, send)


class _CacheControlMiddleware:
    """Set aggressive caching for hashed bundles and art assets; no-cache for SPA shell."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "")
        cache_header: bytes | None = None
        if path.startswith("/assets/"):
            cache_header = b"public, max-age=31536000, immutable"
        elif path.startswith("/art/"):
            cache_header = b"public, max-age=604800, stale-while-revalidate=86400"
        elif not path.startswith("/api/") and not path.startswith("/health"):
            cache_header = b"no-cache"

        if cache_header is None:
            await self.app(scope, receive, send)
            return

        async def send_with_cache(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers") or [])
                if not any(k.lower() == b"cache-control" for k, _ in headers):
                    headers.append((b"cache-control", cache_header))
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_cache)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Jivopolis Mini App API",
        version="2.0.0",
        default_response_class=_DEFAULT_RESPONSE_CLASS,
        lifespan=lifespan,
    )

    cors_origins = list(settings.cors_origin_list)
    if settings.webapp_url.startswith(("http://", "https://")):
        parsed = urlparse(settings.webapp_url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if parsed.netloc and origin not in cors_origins:
            cors_origins.append(origin)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"] if settings.env == "dev" else cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(_CacheControlMiddleware)
    app.add_middleware(_SmartGZipMiddleware, minimum_size=500)

    app.include_router(auth.router, prefix="/api")
    app.include_router(bootstrap.router, prefix="/api")
    app.include_router(player.router, prefix="/api")
    app.include_router(travel.router, prefix="/api")
    app.include_router(economy.router, prefix="/api")
    app.include_router(activities.router, prefix="/api")
    app.include_router(world.router, prefix="/api")
    app.include_router(life.router, prefix="/api")
    app.include_router(social.router, prefix="/api")
    app.include_router(clans.router, prefix="/api")
    app.include_router(story.router, prefix="/api")
    app.include_router(content.router, prefix="/api")
    app.include_router(club.router, prefix="/api")
    app.include_router(fun.router, prefix="/api")
    app.include_router(mega.router, prefix="/api")
    app.include_router(expansion.router, prefix="/api")
    app.include_router(events.router, prefix="/api")
    app.include_router(admin.router, prefix="/api")

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "env": settings.env}

    if FRONTEND_DIST_DIR.is_dir():
        dist_resolved = FRONTEND_DIST_DIR.resolve()
        assets_dir = FRONTEND_DIST_DIR / "assets"
        art_dir = FRONTEND_DIST_DIR / "art"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")
        if art_dir.is_dir():
            app.mount("/art", StaticFiles(directory=art_dir), name="art")

        @app.get("/{full_path:path}", include_in_schema=False)
        async def serve_spa(full_path: str) -> FileResponse:
            if full_path == "api" or full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="Not Found")
            if full_path:
                candidate = (FRONTEND_DIST_DIR / full_path).resolve()
                if candidate.is_relative_to(dist_resolved) and candidate.is_file():
                    return FileResponse(candidate)
            return FileResponse(FRONTEND_DIST_DIR / "index.html")

    return app


app = create_app()
