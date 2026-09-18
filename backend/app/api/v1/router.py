from fastapi import APIRouter

from app.api.v1 import chat, computer_use, threads, users, voice

router = APIRouter(prefix="/v1")

router.include_router(threads.router)
router.include_router(chat.router)
router.include_router(computer_use.router)
router.include_router(users.router)
router.include_router(voice.router)
