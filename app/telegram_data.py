import os,re
from pathlib import Path
from telethon import TelegramClient
from telethon.tl.types import Channel

def normalize_link(value:str):
    value=value.strip()
    if value.startswith('@'):
        value='https://t.me/'+value[1:]
    if not value.startswith(('https://t.me/','http://t.me/')):
        raise ValueError('Нужна публичная ссылка вида https://t.me/channel или @username')
    m=re.match(r'https?://t\\.me/([A-Za-z0-9_]{5,})/?$',value)
    if not m:
        raise ValueError('Поддерживаются только публичные каналы с username; приватные invite-ссылки не обрабатываются.')
    username=m.group(1)
    return username,'https://t.me/'+username

async def fetch_public_channel(username):
    api_id=os.getenv('TG_API_ID')
    api_hash=os.getenv('TG_API_HASH')
    if not api_id or not api_hash:
        raise RuntimeError('Telegram API не настроен: добавьте TG_API_ID и TG_API_HASH в переменные окружения хостинга.')

    # A Vercel Function has an ephemeral filesystem and no interactive terminal.
    # Telethon's first login requires an authorized session; do not pretend that
    # setting only api_id/api_hash is sufficient.
    if os.getenv('VERCEL'):
        raise RuntimeError(
            'Сбор Telegram через Telethon пока не может выполняться внутри Vercel Function. '
            'Нужен отдельный постоянно работающий worker/VPS с заранее авторизованной Telethon-сессией.'
        )

    session=os.getenv('TG_SESSION','./data/public_metadata')
    Path(session).parent.mkdir(parents=True,exist_ok=True)
    async with TelegramClient(session,int(api_id),api_hash) as client:
        entity=await client.get_entity(username)
        if not isinstance(entity,Channel):
            raise ValueError('Это не публичный канал/супергруппа.')
        full=await client.get_entity(entity)
        about=''
        try:
            from telethon.tl.functions.channels import GetFullChannelRequest
            result=await client(GetFullChannelRequest(entity))
            about=getattr(result.full_chat,'about','') or ''
        except Exception:
            pass
        email=re.search(r'[A-Z0-9._%+-]+@[A-Z0-9.-]+\\.[A-Z]{2,}',about,re.I)
        return {
            'username':username,
            'title':getattr(full,'title',username),
            'url':'https://t.me/'+username,
            'subscribers':getattr(full,'participants_count',None),
            'description':about,
            'public_contact':email.group(0) if email else '',
            'category':'',
            'source':'telegram_public'
        }
