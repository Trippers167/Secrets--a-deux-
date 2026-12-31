"""Secrets à Deux v2 alpha: same-origin WebSocket game, in-memory rooms."""
import asyncio, json, os, secrets, time
from pathlib import Path
from aiohttp import web, WSMsgType

BASE = Path(__file__).resolve().parent
TTL = 2 * 60 * 60
MAX_ROOMS = 500
MAX_SOCKETS = 2000
ROOMS = web.AppKey("rooms", dict)
SOCKETS = web.AppKey("sockets", set)
QUESTIONS = {
 'couple': [
  ('Quel serait mon rendez-vous idéal ?', ['Un souper', 'Une promenade', 'Un film', 'Un voyage']),
  ('Quel petit geste me touche le plus ?', ['Un message', 'Un câlin', 'Un compliment', 'Une surprise']),
  ('Quelle destination me fait rêver ?', ['La plage', 'La montagne', 'Une grande ville', 'La campagne']),
  ('Que ferais-je avec une journée libre ?', ['Dormir', 'Sortir', 'Cuisiner', 'Découvrir un endroit']),
  ('Quel souvenir j’aimerais revivre ?', ['Notre rencontre', 'Un fou rire', 'Un voyage', 'Un moment tranquille']),
  ('Quel cadeau me ferait le plus sourire ?', ['Une expérience', 'Une lettre', 'Un repas', 'Une surprise']),
  ('Quelle qualité j’apprécie le plus ?', ['Humour', 'Patience', 'Honnêteté', 'Créativité']),
  ('Quel est mon dimanche idéal ?', ['Brunch', 'Nature', 'Jeux', 'Repos']),
 ],
 'friends': [
  ('Quel serait mon talent caché ?', ['Cuisine', 'Musique', 'Sport', 'Dessin']),
  ('Quelle sortie choisirais-je ?', ['Cinéma', 'Karaoké', 'Arcade', 'Restaurant']),
  ('Que ferais-je en gagnant un voyage ?', ['Partir seul·e', 'Inviter mes amis', 'Voyager en famille', 'Échanger le voyage']),
  ('Quel super-pouvoir choisirais-je ?', ['Voler', 'Téléportation', 'Invisibilité', 'Parler aux animaux']),
  ('Que commande-je le plus souvent ?', ['Pizza', 'Sushi', 'Burger', 'Tacos']),
  ('Quel genre de film je préfère ?', ['Comédie', 'Action', 'Mystère', 'Aventure']),
  ('Quelle activité je préfère un samedi ?', ['Sport', 'Jeux', 'Sortie', 'Repos']),
  ('Quel défi choisirais-je ?', ['Blind test', 'Quiz', 'Dessin', 'Mime']),
 ]
}

def token(n=24): return secrets.token_urlsafe(n)
def cleaned(s, limit): return ' '.join(s.strip().split())[:limit] if isinstance(s, str) else ''
def trim_rooms(rooms):
    now = time.monotonic()
    for key, room in list(rooms.items()):
        if now - room['active'] > TTL:
            for p in room['players'].values():
                if p['ws'] and not p['ws'].closed: asyncio.create_task(p['ws'].close(code=1001))
            del rooms[key]

def pair(room):
    order = list(room['players']); n = room['round']
    return order[n % len(order)], order[(n + 1) % len(order)]

def view(room, me):
    data = {'type':'state','room':room['code'],'mode':room['mode'],'host':room['host'], 'you':me,
        'phase':room['phase'],'round':min(room['round']+1,len(room['questions'])),'total':len(room['questions']),
        'players':[{'id':i,'name':p['name'],'score':p['score'],'online': bool(p['ws'] and not p['ws'].closed)} for i,p in room['players'].items()]}
    if room['phase'] in ('answer','guess','reveal'):
        a,g = pair(room); q, options = room['questions'][room['round']]
        data.update(answerer=a,guesser=g,question=q,options=options)
        if room['phase']=='reveal': data['result']=room['result']
    return data

async def send(ws, data):
    if ws and not ws.closed:
        try: await ws.send_json(data)
        except (ConnectionResetError, RuntimeError): pass

async def broadcast(room):
    for i,p in list(room['players'].items()): await send(p['ws'], view(room,i))

async def ws_route(request):
    allowed = (os.getenv('PUBLIC_ORIGIN') or os.getenv('RENDER_EXTERNAL_URL') or f'{request.scheme}://{request.host}').rstrip('/')
    if request.headers.get('Origin') != allowed: raise web.HTTPForbidden(text='Origine non autorisée')
    app = request.app; rooms = app[ROOMS]
    if len(app[SOCKETS]) >= MAX_SOCKETS: raise web.HTTPServiceUnavailable()
    ws = web.WebSocketResponse(heartbeat=25, max_msg_size=4096); await ws.prepare(request)
    app[SOCKETS].add(ws); room = player = None; count = 0; window = time.monotonic()
    async def err(message): await send(ws, {'type':'error','message':message})
    try:
        async for message in ws:
            if message.type != WSMsgType.TEXT: continue
            now = time.monotonic()
            if now-window > 10: window, count = now, 0
            count += 1
            if count > 50: await ws.close(code=1008, message=b'Rate limit'); break
            try: obj = json.loads(message.data)
            except ValueError: await err('Message invalide.'); continue
            if not isinstance(obj, dict): await err('Message invalide.'); continue
            kind = obj.get('type')
            if room is None:
                trim_rooms(rooms)
                if kind not in ('create','join','resume'): await err('Crée ou rejoins une partie.'); continue
                if kind == 'create':
                    name = cleaned(obj.get('name'),24); mode = obj.get('mode')
                    if not isinstance(mode,str) or mode not in QUESTIONS or not name or obj.get('adult') is not True: await err('Choisis un nom, un mode et confirme avoir 18 ans.'); continue
                    if len(rooms)>=MAX_ROOMS: await err('Serveur occupé. Réessaie plus tard.'); continue
                    rid = token(16); pid = token(12)
                    room = {'code':rid,'mode':mode,'host':pid,'players':{},'phase':'lobby','round':0,'questions':secrets.SystemRandom().sample(QUESTIONS[mode], len(QUESTIONS[mode])), 'secret':None,'result':None,'active':now}
                    rooms[rid]=room; player=pid
                    room['players'][pid]={'name':name,'token':token(),'score':0,'ws':ws}
                else:
                    rid = obj.get('room')
                    candidate = rooms.get(rid) if isinstance(rid,str) else None
                    if candidate is None: await err('Partie introuvable ou expirée.'); continue
                    if kind == 'join':
                        name=cleaned(obj.get('name'),24)
                        if not name or obj.get('adult') is not True: await err('Indique ton nom et confirme avoir 18 ans.'); continue
                        if candidate['phase']!='lobby': await err('La partie a déjà commencé.'); continue
                        if len(candidate['players']) >= (2 if candidate['mode']=='couple' else 12): await err('La partie est complète.'); continue
                        if any(p['name'].casefold()==name.casefold() for p in candidate['players'].values()): await err('Ce prénom est déjà utilisé.'); continue
                        player=token(12); room=candidate; room['players'][player]={'name':name,'token':token(),'score':0,'ws':ws}
                    else:
                        pid=obj.get('player'); cred=obj.get('token'); p=candidate['players'].get(pid) if isinstance(pid,str) else None
                        if not p or not isinstance(cred,str) or not secrets.compare_digest(p['token'],cred): await err('Session expirée. Rejoins une nouvelle partie.'); continue
                        player=pid; room=candidate; previous=p['ws']; p['ws']=ws
                        if previous and previous is not ws and not previous.closed: await previous.close(code=1000)
                room['active']=now
                await send(ws,{'type':'session','room':room['code'],'player':player,'token':room['players'][player]['token']})
                await broadcast(room); continue
            if room['players'][player]['ws'] is not ws: break
            room['active']=now; phase=room['phase']
            if kind=='leave' and phase=='lobby':
                del room['players'][player]
                if not room['players']: rooms.pop(room['code'],None)
                else:
                    if room['host']==player: room['host']=next(iter(room['players']))
                    await broadcast(room)
                room=None; player=None; await send(ws,{'type':'left'}); continue
            elif kind=='start' and phase=='lobby' and player==room['host']:
                if len(room['players'])<2 or any(not p['ws'] or p['ws'].closed for p in room['players'].values()): await err('Attends que tous les joueurs soient connectés.'); continue
                room['phase']='answer'
            elif kind=='answer' and phase=='answer' and player==pair(room)[0]:
                answer=obj.get('value'); options=room['questions'][room['round']][1]
                if not isinstance(answer,int) or isinstance(answer,bool) or answer not in range(len(options)): await err('Choisis une réponse.'); continue
                room['secret']=answer; room['phase']='guess'
            elif kind=='guess' and phase=='guess' and player==pair(room)[1]:
                guessed=obj.get('value'); options=room['questions'][room['round']][1]
                if not isinstance(guessed,int) or isinstance(guessed,bool) or guessed not in range(len(options)): await err('Choisis une réponse.'); continue
                correct=guessed==room['secret']; answer=room['secret']; room['players'][player]['score']+=10 if correct else 0
                room['result']={'correct':correct,'answer':options[answer],'guess':options[guessed]}; room['secret']=None; room['phase']='reveal'
            elif kind=='skip' and phase in ('answer','guess') and player==pair(room)[0 if phase=='answer' else 1]:
                room['result']={'skipped':True}; room['secret']=None; room['phase']='reveal'
            elif kind=='next' and phase=='reveal' and player==room['host']:
                room['round']+=1; room['secret']=None; room['result']=None
                room['phase']='finished' if room['round']>=len(room['questions']) else 'answer'
            else: await err('Action non disponible pour ce joueur.'); continue
            await broadcast(room)
    finally:
        app[SOCKETS].discard(ws)
        if room and player and room['players'].get(player,{}).get('ws') is ws:
            room['players'][player]['ws']=None; await broadcast(room)
    return ws

@web.middleware
async def security(request, handler):
    response=await handler(request)
    if not isinstance(response,web.WebSocketResponse):
        response.headers.update({'Cache-Control':'no-store','Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY','Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self' ws: wss:; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'"})
    return response

async def index(request): return web.FileResponse(BASE/'static'/'index.html')
async def asset(request):
    name=request.match_info['name']
    if name not in ('app.js','style.css'): raise web.HTTPNotFound()
    return web.FileResponse(BASE/'static'/name)
async def health(request): return web.json_response({'ok':True,'version':'2.0-alpha'})
async def cleanup_rooms(app):
    async def sweep():
        while True:
            await asyncio.sleep(60)
            trim_rooms(app[ROOMS])
    task=asyncio.create_task(sweep())
    try: yield
    finally:
        task.cancel()
        await asyncio.gather(task,return_exceptions=True)

async def shutdown(app):
    for ws in list(app[SOCKETS]): await ws.close(code=1001)

def make_app():
    app=web.Application(middlewares=[security],client_max_size=4096)
    app[ROOMS]={}; app[SOCKETS]=set(); app.on_shutdown.append(shutdown); app.cleanup_ctx.append(cleanup_rooms)
    app.router.add_get('/',index); app.router.add_get('/ws',ws_route); app.router.add_get('/health',health); app.router.add_get('/{name}',asset)
    return app

if __name__=='__main__': web.run_app(make_app(),host=os.getenv('HOST','127.0.0.1'),port=int(os.getenv('PORT','8080')),access_log=None)
