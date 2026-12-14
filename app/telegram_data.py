import os
import re

from telethon import TelegramClient
from telethon.sessions import StringSession
from telethon.tl.types import Channel

SESSION = os.getenv("TG_SESSION", "./data/public_metadata")


def normalize_link(value: str):
    value = value.strip()
    if value.startswith("@"):
        value = "https://t.me/" + value[1:]
    if not value.startswith(("https://t.me/", "http://t.me/")):
        raise ValueError("Нужна публичная ссылка вида https://t.me/channel или @username")
    match = re.match(r"https?://t\\.me/([A-Za-z0-9_]{5,})/?$", value)
    if not match:
        raise ValueError("Поддерживаются только публичные каналы с username; приватные invite-ссылки не обрабатываются.")
    username = match.group(1)
    return username, "https://t.me/" + username


def _client_session():
    if os.getenv("VERCEL"):
        session_string = os.getenv("TG_SESSION_STRING", "").strip()
        if not session_string:
            raise RuntimeError(
                "На Vercel не задан TG_SESSION_STRING. Нужна заранее авторизованная "
                "Telethon StringSession; TG_API_ID и TG_API_HASH сами по себе не авторизуют Telegram-клиент."
            )
        return StringSession(session_string)
    return SESSION


async def fetch_public_channel(username: str):
    api_id = os.getenv("TG_API_ID")
    api_hash = os.getenv("TG_API_HASH")
    if not api_id or not api_hash:
        raise RuntimeError("Не заданы TG_API_ID и TG_API_HASH в переменных окружения")

    async with TelegramClient(_client_session(), int(api_id), api_hash) as client:
        if not await client.is_user_authorized():
            raise RuntimeError(
                "Telethon-сессия не авторизована. На VPS сначала выполните одноразовую "
                "авторизацию; на Vercel задайте TG_SESSION_STRING от уже авторизованной сессии."
            )

        entity = await client.get_entity(username)
        if not isinstance(entity, Channel):
            raise ValueError("Это не публичный канал/супергруппа.")

        about = ""
        subscribers = getattr(entity, "participants_count", None)
        try:
            from telethon.tl.functions.channels import GetFullChannelRequest
            result = await client(GetFullChannelRequest(entity))
            about = getattr(result.full_chat, "about", "") or ""
            subscribers = getattr(result.full_chat, "participants_count", subscribers)
        except Exception:
            pass

        email = re.search(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\\.[A-Z]{2,}", about, re.I)
        return {
            "username": username,
            "title": getattr(entity, "title", username),
            "url": "https://t.me/" + username,
            "subscribers": subscribers,
            "description": about,
            "public_contact": email.group(0) if email else "",
            "category": "",
            "source": "telegram_public",
        }
