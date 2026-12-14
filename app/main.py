import csv,io,json,os
from contextlib import asynccontextmanager
from fastapi import FastAPI,Form,HTTPException
from fastapi.responses import HTMLResponse,StreamingResponse
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv
from app.store import init_db,upsert_channel,all_channels,count
from app.telegram_data import normalize_link,fetch_public_channel
load_dotenv()

@asynccontextmanager
async def lifespan(app):
    init_db()
    yield

app=FastAPI(title='TG Channel Research',version='1.1.0',lifespan=lifespan)
app.mount('/static',StaticFiles(directory='app/static'),name='static')

@app.get('/',response_class=HTMLResponse)
async def home():
    with open('app/static/index.html',encoding='utf-8') as f:
        return f.read()

@app.get('/api/channels')
async def channels(q:str='',min_subs:int=0,max_subs:int|None=None):
    rows=all_channels(q,min_subs,max_subs)
    return {'total':len(rows),'channels':[dict(x) for x in rows]}

@app.post('/api/add')
async def add(url:str=Form(...),category:str=Form('')):
    try:
        username,_=normalize_link(url)
        item=await fetch_public_channel(username)
    except RuntimeError as e:
        raise HTTPException(503,str(e))
    except Exception as e:
        raise HTTPException(400,str(e))
    item['category']=category.strip()
    return {'ok':True,'channel':dict(upsert_channel(item))}

@app.post('/api/import')
async def import_links(text:str=Form(...),category:str=Form('')):
    added=[]
    errors=[]
    for link in [x.strip() for x in text.splitlines() if x.strip()][:100]:
        try:
            username,_=normalize_link(link)
            item=await fetch_public_channel(username)
            item['category']=category.strip()
            added.append(dict(upsert_channel(item)))
        except RuntimeError as e:
            raise HTTPException(503,str(e))
        except Exception as e:
            errors.append({'link':link,'error':str(e)})
    return {'added':len(added),'errors':errors,'channels':added}

@app.get('/api/export/{kind}')
async def export(kind:str,q:str='',min_subs:int=0):
    rows=[dict(x) for x in all_channels(q,min_subs)]
    fields=['title','url','subscribers','category','public_contact','description','source']
    if kind=='json':
        data=json.dumps(rows,ensure_ascii=False,indent=2).encode()
    elif kind=='csv':
        s=io.StringIO()
        w=csv.DictWriter(s,fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k:r.get(k) for k in fields})
        data=s.getvalue().encode('utf-8-sig')
    elif kind=='xlsx':
        from openpyxl import Workbook
        b=io.BytesIO()
        wb=Workbook()
        ws=wb.active
        ws.title='Channels'
        ws.append(fields)
        for r in rows:
            ws.append([r.get(k) for k in fields])
        wb.save(b)
        b.seek(0)
        data=b.getvalue()
    else:
        raise HTTPException(404,'Unknown export format')
    types={'json':'application/json','csv':'text/csv','xlsx':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}
    return StreamingResponse(io.BytesIO(data),media_type=types[kind],headers={'Content-Disposition':f'attachment; filename=channels.{kind}'})

@app.get('/api/health')
async def health():
    is_vercel=bool(os.getenv('VERCEL'))
    api_configured=bool(os.getenv('TG_API_ID') and os.getenv('TG_API_HASH'))
    # Telethon needs a persistent, already-authorized session; Vercel functions
    # are ephemeral and cannot perform its interactive first-time login.
    ingestion_ready=api_configured and not is_vercel
    return {
        'ok':True,
        'service':'tg-channel-research',
        'channels':count(),
        'runtime':'vercel' if is_vercel else 'persistent',
        'telegram_api_configured':api_configured,
        'ingestion_ready':ingestion_ready,
        'ingestion_note':(
            'Deploy the Telethon worker with a persistent authorized session on a VPS/worker.'
            if is_vercel else
            'Set TG_API_ID and TG_API_HASH and authorize the Telethon session on this persistent host.'
            if not api_configured else
            'Telegram API credentials are present; session authorization still needs verification.'
        )
    }

if __name__=='__main__':
    import uvicorn
    uvicorn.run('app.main:app',host='0.0.0.0',port=int(os.getenv('PORT','8080')))
