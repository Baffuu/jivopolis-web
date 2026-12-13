"""aiogram 3 bot package (private/inline + group clan engine)."""

from aiogram import Router

from .group_handlers import clan_filter_middleware, group_router
from .handlers import router as private_router

router = Router()
router.message.outer_middleware()(clan_filter_middleware)
router.include_router(private_router)
router.include_router(group_router)

__all__ = ["router"]
