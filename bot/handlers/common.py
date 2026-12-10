from __future__ import annotations

import contextlib
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import BaseFilter
from aiogram.types import CallbackQuery, FSInputFile, InlineKeyboardMarkup, Message, TelegramObject

from bot.config import Config


class TrackUser(BaseMiddleware):
    """Keeps users table fresh (username changes) for every private update."""

    async def __call__(self, handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
                       event: TelegramObject, data: dict[str, Any]) -> Any:
        u = getattr(event, "from_user", None)
        chat = event.message.chat if isinstance(event, CallbackQuery) and event.message else getattr(event, "chat", None)
        if u and not u.is_bot and (chat is None or chat.type == "private"):
            await data["db"].upsert_user(u.id, u.username, u.first_name)
        return await handler(event, data)


class IsAdmin(BaseFilter):
    async def __call__(self, event: Message | CallbackQuery, cfg: Config) -> bool:
        return bool(event.from_user) and event.from_user.id in cfg.admin_ids


async def show(target: Message | CallbackQuery, text: str, kb: InlineKeyboardMarkup | None = None,
               photo: str | None = None) -> Message | None:
    """Render a "screen": edit the current message when possible, otherwise
    replace it (switching between photo and text messages needs a new one).
    `photo` is a file_id/URL or "local:<path>" for a bundled image (the caller
    caches the returned file_id)."""
    media = FSInputFile(photo[6:]) if photo and photo.startswith("local:") else photo
    if isinstance(target, Message):
        if photo:
            return await target.answer_photo(media, caption=text, reply_markup=kb)
        return await target.answer(text, reply_markup=kb, disable_web_page_preview=True)

    msg = target.message
    has_photo = bool(msg and msg.photo)
    try:
        if msg and not photo and not has_photo and msg.text is not None:
            return await msg.edit_text(text, reply_markup=kb, disable_web_page_preview=True)
        if msg and photo and has_photo:  # same product card: only the caption/buttons change
            return await msg.edit_caption(caption=text, reply_markup=kb)
    except TelegramBadRequest as e:
        if "message is not modified" in str(e):
            return msg
    if msg:
        with contextlib.suppress(TelegramBadRequest):
            await msg.delete()
    if photo:
        try:
            return await target.bot.send_photo(target.from_user.id, media, caption=text, reply_markup=kb)
        except TelegramBadRequest:
            pass  # broken photo id/url: fall back to text
    return await target.bot.send_message(target.from_user.id, text, reply_markup=kb, disable_web_page_preview=True)
