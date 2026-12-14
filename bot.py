import asyncio, os
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message
from app.store import init_db, upsert_channel, all_channels
from app.telegram_data import normalize_link, fetch_public_channel
load_dotenv()
TOKEN=os.getenv('BOT_TOKEN','')
ALLOWED={int(x) for x in os.getenv('ADMIN_IDS','').split(',') if x.strip().isdigit()}
dp=Dispatcher()
def allowed(m): return bool(ALLOWED) and m.from_user.id in ALLOWED
@dp.message(CommandStart())
async def start(m:Message):
    if allowed(m): await m.answer('TG Channel Research\n\nОтправь публичную ссылку или @username канала.\nКоманды: /list — последние результаты, /help — помощь.')
@dp.message(Command('help'))
async def help_cmd(m:Message):
    if allowed(m): await m.answer('Добавляй только публичные каналы: https://t.me/username. Бот сохраняет название, число подписчиков и описание. Личные данные участников не собираются.')
@dp.message(Command('list'))
async def list_cmd(m:Message):
    if not allowed(m): return
    rows=all_channels()[:15]
    await m.answer('\n'.join(f"{r['title']} — {r['subscribers'] or 'нет данных'}\n{r['url']}" for r in rows) or 'База пока пуста.')
@dp.message(F.text)
async def add_channel(m:Message):
    if not allowed(m): return
    try:
        username,_=normalize_link(m.text); item=await fetch_public_channel(username); item['category']=''; row=upsert_channel(item)
        await m.answer(f"Добавлено: {row['title']}\nПодписчики: {row['subscribers'] or 'нет данных'}\n{row['url']}")
    except Exception as e: await m.answer(f'Не удалось обработать: {e}')
async def main():
    init_db()
    if not TOKEN: raise RuntimeError('Укажите BOT_TOKEN в .env')
    await dp.start_polling(Bot(TOKEN))
if __name__=='__main__': asyncio.run(main())
