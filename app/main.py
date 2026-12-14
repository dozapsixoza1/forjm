import csv, io, json, re
from contextlib import asynccontextmanager
from urllib.parse import urlparse
from fastapi import FastAPI, Form, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from app.store import init_db, upsert_channel, all_channels

@asynccontextmanager
async def lifespan(app):
    init_db()
    yield

app = FastAPI(title="TG Channel Research", version="2.0.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="app/static"), name="static")

def public_username(value: str) -> str:
    value = (value or "").strip()
    if value.startswith("@"):
        username = value[1:]
    else:
        parsed = urlparse(value if "://" in value else "https://" + value)
        if parsed.netloc.lower() not in ("t.me", "www.t.me", "telegram.me", "www.telegram.me"):
            raise ValueError("Укажите публичную ссылку t.me или @username")
        username = parsed.path.strip("/").split("/")[0]
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{4,31}", username or ""):
        raise ValueError("Некорректный публичный username канала")
    return username.lower()

@app.get("/", response_class=HTMLResponse)
async def home():
    with open("app/static/index.html", encoding="utf-8") as f:
        return f.read()

@app.get("/api/channels")
async def channels(q: str = "", min_subs: int = 0, max_subs: int | None = None):
    rows = all_channels(q, min_subs, max_subs)
    return {"total": len(rows), "channels": [dict(x) for x in rows]}

@app.post("/api/add")
async def add(url: str = Form(...), title: str = Form(...), subscribers: str = Form(""),
              category: str = Form(""), public_contact: str = Form(""), description: str = Form("")):
    try:
        username = public_username(url)
        subs = int(subscribers) if subscribers.strip() else None
        if subs is not None and subs < 0:
            raise ValueError("Число подписчиков не может быть отрицательным")
        item = {
            "username": username, "title": title.strip(), "url": f"https://t.me/{username}",
            "subscribers": subs, "description": description.strip(),
            "public_contact": public_contact.strip(), "category": category.strip(), "source": "manual"
        }
        if not item["title"]:
            raise ValueError("Введите название канала")
        upsert_channel(item)
        return {"ok": True, "channel": item}
    except ValueError as e:
        raise HTTPException(400, str(e))

@app.post("/api/import")
async def import_links(text: str = Form(...), category: str = Form("")):
    added, errors = 0, []
    for link in [x.strip() for x in text.splitlines() if x.strip()][:100]:
        try:
            username = public_username(link)
            item = {
                "username": username, "title": "@" + username, "url": f"https://t.me/{username}",
                "subscribers": None, "description": "", "public_contact": "",
                "category": category.strip(), "source": "link"
            }
            upsert_channel(item)
            added += 1
        except ValueError as e:
            errors.append({"link": link, "error": str(e)})
    return {"added": added, "errors": errors}

@app.get("/api/export/{kind}")
async def export(kind: str, q: str = "", min_subs: int = 0):
    rows = [dict(x) for x in all_channels(q, min_subs)]
    fields = ["title", "url", "subscribers", "category", "public_contact", "description", "source"]
    if kind == "json":
        data = json.dumps(rows, ensure_ascii=False, indent=2).encode()
    elif kind == "csv":
        s = io.StringIO()
        w = csv.DictWriter(s, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k) for k in fields})
        data = s.getvalue().encode("utf-8-sig")
    elif kind == "xlsx":
        from openpyxl import Workbook
        b = io.BytesIO()
        wb = Workbook()
        ws = wb.active
        ws.title = "Channels"
        ws.append(fields)
        for r in rows:
            ws.append([r.get(k) for k in fields])
        wb.save(b)
        b.seek(0)
        data = b.getvalue()
    else:
        raise HTTPException(404, "Unknown export format")
    types = {"json": "application/json", "csv": "text/csv", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
    return StreamingResponse(io.BytesIO(data), media_type=types[kind], headers={"Content-Disposition": f"attachment; filename=channels.{kind}"})

@app.get("/api/health")
async def health():
    return {"ok": True, "service": "tg-channel-research-web", "mode": "web-only"}
