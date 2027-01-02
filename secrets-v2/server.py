"""Secrets à Deux v2 alpha: same-origin WebSocket game, in-memory rooms."""
import asyncio, json, os, secrets, time, unicodedata, sqlite3, html
from urllib.parse import urlparse
from datetime import datetime, timezone
from pathlib import Path
from aiohttp import web, WSMsgType

BASE = Path(__file__).resolve().parent
TTL = 2 * 60 * 60
FORMATS = ("classic", "express", "circle")
REACTIONS = ("heart", "laugh", "wow", "clap")
RECONNECT_GRACE = 30.0  # seconds after the server detects a lost connection
MAX_ROOMS = 500
MAX_SOCKETS = 2000
ROOMS = web.AppKey("rooms", dict)
SOCKETS = web.AppKey("sockets", set)
PREMIUM_PREVIEW = web.AppKey("premium_preview", bool)
PUBLIC_BETA = web.AppKey("public_beta", bool)
from growth_metrics import GrowthMetrics, room_event, source
GROWTH = web.AppKey("growth", GrowthMetrics)
from wallet import WalletStore, WalletError
try:
    import psycopg
    from psycopg_pool import PoolTimeout
    DB_ERRORS=(sqlite3.Error,psycopg.Error,PoolTimeout)
except ImportError:
    DB_ERRORS=(sqlite3.Error,)
WALLET = web.AppKey("wallet", WalletStore)
WALLET_HITS = web.AppKey("wallet_hits", dict)
from stripe_checkout import StripeSandbox
from production_api import ProductionGateway
from owner_admin import OwnerAdmin
LIVE_GATEWAY=web.AppKey('live_gateway',ProductionGateway)
STRIPE_TEST = web.AppKey('stripe_test',StripeSandbox)
from question_bank import MODES, PREMIUM_BANKS, pool, build_deck, clean_history, valid_lang, replacement, localize

def token(n=24): return secrets.token_urlsafe(n)
ROOM_CODE_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
def new_join_code(rooms):
    existing = {r["join_code"] for r in rooms.values()}
    while True:
        code = "".join(secrets.choice(ROOM_CODE_ALPHABET) for _ in range(10))
        if code not in existing: return code

def find_by_join_code(rooms, value):
    if not isinstance(value, str) or len(value) > 32: return None
    code = "".join(c for c in value.upper() if not c.isspace() and c != "-")
    if len(code) != 10 or any(c not in ROOM_CODE_ALPHABET for c in code): return None
    return next((r for r in rooms.values() if r["join_code"] == code), None)
def cleaned(s, limit): return ' '.join(s.strip().split())[:limit] if isinstance(s, str) else ''
def answer_value(value, options):
    if isinstance(value,int) and not isinstance(value,bool) and 0<=value<len(options): return value
    if isinstance(value,str):
        value=cleaned(value,120)
        if value: return value
    return None

def option_label(value, content):
    return content["options"][value] if isinstance(value,int) else value

def normalized(text):
    plain=unicodedata.normalize("NFKD",text)
    return "".join(c.casefold() for c in plain if c.isalnum())

def matches(a,b,card):
    if isinstance(a,int) and isinstance(b,int): return a==b
    def candidates(v):
        return {normalized(loc["options"][v]) for loc in card["languages"].values()} if isinstance(v,int) else {normalized(v)}
    return bool((candidates(a)&candidates(b))-{""})

def trim_rooms(rooms):
    now = time.monotonic()
    for key, room in list(rooms.items()):
        if now - room['active'] > TTL:
            if room['phase'] in ('answer','guess','reveal'): room_event(room, 'match_interrupted')
            for p in room['players'].values():
                if p['ws'] and not p['ws'].closed: asyncio.create_task(p['ws'].close(code=1001))
            del rooms[key]

def pair(room):
    # Freeze the assigned roles until the round finishes. Removing a spectator
    # must not change who owns a secret or who is allowed to guess it.
    return room['round_pair']

def set_pair(room, previous=None):
    order=list(room['players'])
    if previous and previous[1] in order:
        n=order.index(previous[1])
    elif previous and previous[0] in order:
        n=(order.index(previous[0])+1)%len(order)
    else:
        n=(room['round']+max(0,room['game']-1))%len(order)
    room['round_pair']=(order[n],order[(n+1)%len(order)])

def player_capacity(room):
    return 2 if room['mode']=='couple' else 12

def ready_to_play(room):
    n=len(room['players'])
    return (n==2 if room['mode']=='couple' else 2<=n<=player_capacity(room)) and all(online(p) for p in room['players'].values())

def match_length(room):
    fmt = room.get('format', 'classic')
    n = len(room['players'])
    if fmt == 'circle': return max(2, n)
    if fmt == 'express': return max(4, n)
    return 8

def advance_round(room):
    room['reactions'] = {}
    previous=pair(room)
    room['round']+=1;room['secret']=room['result']=None
    room['phase']='finished' if room['round']>=len(room['questions']) else 'answer'
    if room['phase']=='finished': room_event(room,'match_completed')
    if room['phase']=='answer':
        set_pair(room,previous)
        mark_seen(room,room['questions'][room['round']]['id'])

def back_to_lobby(room):
    if room['phase'] in ('answer','guess','reveal'): room_event(room,'match_interrupted')
    room.update(reactions={},phase='lobby',interrupted=True,premium=False,daily=False,round=0,questions=[],secret=None,result=None,guesses=0,correct=0,skipped=0)
    room.pop('round_pair',None);room.pop('departure',None)
    room['ready'].clear();room['premium_ready'].clear();room['seen_in_room'].clear()
    for p in room['players'].values():p['score']=p['guesses']=p['correct']=0


def mark_seen(room, qid):
    room["seen_in_room"].add(qid)
    for p in room["players"].values():
        p["history"] = clean_history(p["history"]+[qid])

def start_match(room, daily=False, premium=False):
    rematch=room["phase"]=="finished"
    room.pop("interrupted",None)
    room.pop("departure",None)
    room["game"] += 1
    room["round"] = 0
    room["daily"] = daily and not premium
    room["premium"] = premium
    room["reactions"] = {}
    size = match_length(room)
    room["questions"] = build_deck(room["mode"], [p["history"] for p in room["players"].values()], size=size, premium=premium, variant=room["premium_variant"])
    if room["daily"]:
        cards = pool(room["mode"])
        selected = cards[datetime.now(timezone.utc).date().toordinal() % len(cards)]
        room["questions"] = [selected] + [c for c in room["questions"] if c["id"] != selected["id"]][:size-1]
    room["seen_in_room"] = set()
    room["ready"] = set()
    room["premium_ready"] = set()
    room["guesses"] = room["correct"] = room["skipped"] = 0
    for p in room["players"].values():
        p["score"] = p["guesses"] = p["correct"] = 0
    room["secret"] = room["result"] = None
    room["phase"] = "answer"
    set_pair(room)
    mark_seen(room, room["questions"][0]["id"])
    room_event(room,"match_started")
    room_event(room,"player_seats_started",len(room["players"]))
    if rematch: room_event(room,"rematch_started")

def continue_free_if_pack_lost(room):
    if not room['premium'] or room['premium_unlocked'] or room['phase'] not in ('answer','guess','reveal'):
        return
    # The pack belongs to its purchaser, not to the salon. Continue the
    # remaining rounds for free when no eligible remaining player owns it.
    # Never reveal a secret from a premium round that cannot be completed.
    index=room['round']+(room['phase']=='reveal')
    histories=[p['history'] for p in room['players'].values()]
    needed=len(room['questions'])-index
    all_free=build_deck(room['mode'],histories,size=len(pool(room['mode'])))
    new_cards=[c for c in all_free if c['id'] not in room['seen_in_room']][:needed]
    if len(new_cards)<needed:
        room.update(phase='finished',secret=None,result=None,premium=False,departure='free')
        return
    room['questions']=room['questions'][:index]+new_cards
    room['premium']=False;room['departure']='free'
    if room['phase']!='reveal':
        room['secret']=room['result']=None;room['phase']='answer'
        mark_seen(room,room['questions'][room['round']]['id'])

def report_result(room):
    guesses, correct = room["guesses"], room["correct"]
    # This is game accuracy, not a psychological assessment.
    return {"correct": correct, "guesses": guesses, "skipped": room["skipped"],
            "percent": round(100 * correct / guesses) if guesses else None}

async def wallet_owner(wallet,token):
    if not wallet:return None
    try:return await asyncio.to_thread(wallet.authorize,token)
    except DB_ERRORS:return None

async def refresh_premium(room, wallet):
    product="couple" if room['mode']=="couple" else room['premium_variant']
    variant=room['premium_variant']
    live=isinstance(wallet,ProductionGateway)
    snapshot=[(pid,p.get('wallet_id'),p.get('wallet_auth'),online(p)) for pid,p in room["players"].items()]
    owners=[]
    if live:
        for pid,owner,auth,is_online in snapshot:
            if is_online and owner and auth and await wallet_owner(wallet,auth)==owner:
                owners.append(owner)
    else:owners=[owner for _,owner,_,_ in snapshot if owner]
    try:
        unlocked=bool(wallet and room['premium_preview'] and owners and await asyncio.to_thread(
            lambda: any(wallet.owns(owner,product) for owner in owners)))
    except DB_ERRORS:unlocked=False
    if variant!=room['premium_variant'] or snapshot!=[(pid,p.get('wallet_id'),p.get('wallet_auth'),online(p)) for pid,p in room["players"].items()]:return
    if room.get('premium_unlocked') and not unlocked:
        room['premium_ready'].clear()
    room['premium_unlocked']=unlocked

def online(player):
    return bool(player["ws"] and not player["ws"].closed)


def action_revision(room):
    qid=room['questions'][room['round']]['id'] if room['phase'] in ('answer','guess','reveal') else ''
    return f"{room['game']}:{room['round']}:{room['phase']}:{qid}"

def view(room, me):
    data = {'type':'state','room':room['code'],'join_code':room['join_code'],'mode':room['mode'],'host':room['host'], 'you':me,
        'phase':room['phase'],'capacity':player_capacity(room),'duo_sealed':bool(room.get('duo_sealed')),'format':room.get('format','classic'),'planned_total':match_length(room),'game':room['game'],'interrupted':bool(room.get('interrupted')),'departure':room.get('departure'),'revision':action_revision(room),'daily':room.get('daily',False),'premium':room['premium'],'premium_preview':room['premium_preview'],'premium_variant':room['premium_variant'],'premium_unlocked':room.get('premium_unlocked',False),'round':min(room['round']+1,len(room['questions'])),'total':len(room['questions']),
        'players':[{'id':i,'name':p['name'],'score':p['score'],'guesses':p['guesses'],'correct':p['correct'],'ready':i in room['ready'],'premium_ready':i in room['premium_ready'],'online':online(p)} for i,p in room['players'].items()]}
    if room['phase'] in ('answer','guess','reveal'):
        a,g = pair(room); card = room['questions'][room['round']]; content=localize(card,room['players'][me]['lang'])
        data.update(answerer=a,guesser=g,question=content['question'],options=content['options'],question_id=card['id'],heat=card['heat'])
        if room['phase']=='reveal':
            result = room['result']
            if result.get('skipped'): data['result']={'skipped':True}
            else:
                data['result']={'correct':result['correct'],'answer':option_label(result['answer'],content),'guess':option_label(result['guess'],content)}
                reactions=room.get('reactions',{})
                data['reactions']={key:sum(value==key for value in reactions.values()) for key in REACTIONS}
                data['my_reaction']=reactions.get(me)
    if room['phase']=='finished': data['summary']=report_result(room)
    return data

async def send(ws, data):
    if ws and not ws.closed:
        try: await ws.send_json(data)
        except (ConnectionResetError, RuntimeError): pass

async def broadcast(room):
    for i,p in list(room['players'].items()):
        if room['players'].get(i) is p:
            await send(p['ws'], view(room,i))

async def remove_players(rooms,room,departing,wallet):
    # Mutate the roster and private round state without yielding. Expiring
    # several disconnected seats together must never skip the same turn twice.
    departing=departing.intersection(room['players'])
    if not departing:return
    phase=room['phase']
    involved=phase in ('answer','guess') and bool(departing.intersection(pair(room)))
    for pid in departing:
        del room['players'][pid]
        room['ready'].discard(pid);room['premium_ready'].discard(pid);room.get('reactions',{}).pop(pid,None)
    if not room['players']:
        if phase in ('answer','guess','reveal'): room_event(room,'match_interrupted')
        rooms.pop(room['code'],None);return
    if room['host'] in departing:
        room['host']=next((i for i,p in room['players'].items() if online(p)),next(iter(room['players'])))
    if phase!='lobby' and len(room['players'])<2:
        back_to_lobby(room)
    elif phase!='lobby':
        room['departure']='skipped' if involved else 'continued'
        if involved:
            room['skipped']+=1
            advance_round(room)
        if phase=='finished':
            room['ready'].clear();room['premium_ready'].clear()
    else:
        room['ready'].clear();room['premium_ready'].clear()
    room['active']=time.monotonic()
    await refresh_premium(room,wallet)
    continue_free_if_pack_lost(room)
    await broadcast(room)

async def expire_disconnected(app,now=None):
    now=time.monotonic() if now is None else now
    rooms=app[ROOMS];wallet=app.get(WALLET)
    for room in list(rooms.values()):
        if rooms.get(room['code']) is not room:continue
        # Preserve a duel / a last survivor's seats for reconnection. A
        # group with two or more connected players can safely continue.
        if sum(online(p) for p in room['players'].values())<2:continue
        expired={pid for pid,p in room['players'].items() if p.get('ws') is None and
                 p.get('offline_since') is not None and now-p['offline_since']>=RECONNECT_GRACE}
        if expired:await remove_players(rooms,room,expired,wallet)

async def ws_route(request):
    allowed = (os.getenv('PUBLIC_ORIGIN') or os.getenv('RENDER_EXTERNAL_URL') or f'{request.scheme}://{request.host}').rstrip('/')
    if request.headers.get('Origin') != allowed: raise web.HTTPForbidden(text='Origine non autorisée')
    app = request.app; rooms = app[ROOMS]; wallet = app.get(WALLET); live=isinstance(wallet,ProductionGateway)
    if len(app[SOCKETS]) >= (400 if app[PUBLIC_BETA] else MAX_SOCKETS): raise web.HTTPServiceUnavailable()
    ws = web.WebSocketResponse(heartbeat=25, max_msg_size=32768); await ws.prepare(request)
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
                initial_wallet=await wallet_owner(wallet,obj.get('wallet_token')) if kind in ('create','join','resume') else None
                trim_rooms(rooms)
                if kind not in ('create','join','resume'): await err('Crée ou rejoins une partie.'); continue
                if kind == 'create':
                    name = cleaned(obj.get('name'),24); mode = obj.get('mode')
                    if not isinstance(mode,str) or mode not in MODES or not name or obj.get('adult') is not True: await err('Choisis un nom, un mode et confirme avoir 18 ans.'); continue
                    if len(rooms)>=(100 if app[PUBLIC_BETA] else MAX_ROOMS): await err('Serveur occupé. Réessaie plus tard.'); continue
                    fmt = obj.get('format', 'classic')
                    if not isinstance(fmt,str) or fmt not in FORMATS: await err('Format de partie inconnu.'); continue
                    rid = token(16); pid = token(12)
                    room = {'code':rid,'join_code':new_join_code(rooms),'mode':mode,'duo_sealed':False,'format':fmt,'reactions':{},'host':pid,'players':{},'phase':'lobby','game':0,'ready':set(),'premium_ready':set(),'premium':False,'premium_variant':'mixed','premium_preview':app[PREMIUM_PREVIEW],'premium_unlocked':False,'guesses':0,'correct':0,'skipped':0,'round':0,'questions':[],'seen_in_room':set(),'daily':obj.get('daily') is True, 'secret':None,'result':None,'active':now}
                    if GROWTH in app:
                        room["_growth_metrics"]=app[GROWTH];room["_growth_source"]=source(obj.get("campaign","direct"))
                        room_event(room,"room_created")
                    rooms[rid]=room; player=pid
                    room['players'][pid]={'name':name,'token':token(),'score':0,'guesses':0,'correct':0,'ws':ws,'lang':valid_lang(obj.get('lang')),'history':clean_history(obj.get('history')),'wallet_id':initial_wallet}
                else:
                    rid = obj.get('room')
                    candidate = find_by_join_code(rooms, obj.get('code')) if kind == 'join' and 'code' in obj else (rooms.get(rid) if isinstance(rid,str) else None)
                    if candidate is None: await err('Partie introuvable ou expirée.'); continue
                    if kind == 'join':
                        name=cleaned(obj.get('name'),24)
                        if not name or obj.get('adult') is not True: await err('Indique ton nom et confirme avoir 18 ans.'); continue
                        if candidate['phase']!='lobby': await err('La partie a déjà commencé.'); continue
                        if len(candidate['players']) >= player_capacity(candidate): await err('La partie est complète.'); continue
                        if candidate['mode']=='couple' and candidate.get('duo_sealed'):
                            await err('Ce salon privé est fermé. Crée une nouvelle partie à deux.'); continue
                        if any(p['name'].casefold()==name.casefold() for p in candidate['players'].values()): await err('Ce prénom est déjà utilisé.'); continue
                        player=token(12); room=candidate; room['players'][player]={'name':name,'token':token(),'score':0,'guesses':0,'correct':0,'ws':ws,'lang':valid_lang(obj.get('lang')),'history':clean_history(obj.get('history')),'wallet_id':initial_wallet}
                    else:
                        pid=obj.get('player'); cred=obj.get('token'); p=candidate['players'].get(pid) if isinstance(pid,str) else None
                        if not p or not isinstance(cred,str) or not secrets.compare_digest(p['token'],cred): await err('Session expirée. Rejoins une nouvelle partie.'); continue
                        player=pid; room=candidate; previous=p['ws']; p['ws']=ws; p.pop('offline_since',None); p['lang']=valid_lang(obj.get('lang',p['lang']))
                        if live: p['wallet_id']=initial_wallet
                        elif wallet and not p.get('wallet_id'): p['wallet_id']=initial_wallet
                        if previous and previous is not ws and not previous.closed: await previous.close(code=1000)
                if GROWTH in app and kind=='join':
                    app[GROWTH].record('player_joined',obj.get('campaign','direct'))
                if room['mode']=='couple' and len(room['players'])==2:room['duo_sealed']=True
                if live:room['players'][player]['wallet_auth']=obj.get('wallet_token') if initial_wallet else None
                await refresh_premium(room,wallet)
                room['active']=now
                await send(ws,{'type':'session','room':room['code'],'player':player,'token':room['players'][player]['token']})
                await broadcast(room); continue
            if room['players'].get(player,{}).get('ws') is not ws: break
            room['active']=now; phase=room['phase']
            if kind in ('change','answer','guess','skip','next') and 'revision' in obj and obj['revision']!=action_revision(room):
                await err('La manche a changé. Choisis à nouveau.');await send(ws,view(room,player));continue
            if kind=='language':
                room['players'][player]['lang']=valid_lang(obj.get('lang')); await send(ws,view(room,player)); continue
            elif kind=='leave':
                await remove_players(rooms,room,{player},wallet)
                room=None; player=None; await send(ws,{'type':'left'}); continue
            elif kind=='format' and phase=='lobby' and player==room['host']:
                fmt=obj.get('format')
                if not isinstance(fmt,str) or fmt not in FORMATS: await err('Format de partie inconnu.'); continue
                if room['format']!=fmt:
                    room['format']=fmt;room['premium_ready'].clear()
            elif kind=='react' and phase=='reveal' and not room['result'].get('skipped'):
                value=obj.get('value')
                if obj.get('revision')!=action_revision(room) or not isinstance(value,str) or value not in REACTIONS:
                    await err('Réaction indisponible.'); continue
                # One optional, reversible reaction per player. No free text, names,
                # scores, storage or external publication; reconnect preserves it.
                reactions=room['reactions']
                if reactions.get(player)==value: reactions.pop(player,None)
                else: reactions[player]=value
            elif kind=='start' and phase=='lobby' and player==room['host']:
                if not ready_to_play(room): await err('Attends ton partenaire.' if room['mode']=='couple' else 'Attends que tous les joueurs soient connectés.'); continue
                start_match(room, daily=room.get("daily",False))
            elif kind in ('wallet_attach','wallet_refresh','wallet_detach') and (phase in ('lobby','finished') or live):
                if not wallet:
                    await err('Portefeuille indisponible.'); continue
                if kind=='wallet_detach':
                    if not live:continue
                    room['players'][player]['wallet_id']=None
                    room['players'][player]['wallet_auth']=None
                if kind=='wallet_attach':
                    owner=await wallet_owner(wallet,obj.get('wallet_token'))
                    if (room['phase'] not in ('lobby','finished') and not live) or room['players'].get(player,{}).get('ws') is not ws:
                        await err('Le salon a changé.'); continue
                    current=room['players'][player].get('wallet_id')
                    if not owner or (current and current!=owner):
                        await err('Portefeuille non reconnu pour cette session.'); continue
                    room['players'][player]['wallet_id']=owner
                    if live:room['players'][player]['wallet_auth']=obj.get('wallet_token')
                await refresh_premium(room,wallet)
            elif kind=='premium_variant' and phase in ('lobby','finished') and player==room['host'] and room['premium_preview'] and room['mode']=='friends':
                variant=obj.get('variant')
                if not isinstance(variant,str) or variant not in PREMIUM_BANKS:
                    await err('Pack Premium inconnu.'); continue
                if room['premium_variant']!=variant:
                    room['premium_variant']=variant; room['premium_ready'].clear(); await refresh_premium(room,wallet)
            elif kind=='premium_ready' and phase in ('lobby','finished') and obj.get('game')==room['game']:
                # Billing is deliberately absent in this beta. Only the dedicated
                # test service can grant a preview, and every player must opt in.
                if not room['premium_preview']:
                    await err('Premium non disponible : paiement non activé.'); continue
                await refresh_premium(room,wallet)
                if room['phase']!=phase or obj.get('game')!=room['game'] or room['players'].get(player,{}).get('ws') is not ws:
                    await err('Le salon a changé.'); continue
                if not room['premium_unlocked']:
                    await err('Débloque ce pack avant de jouer.'); continue
                if obj.get('variant')!=room['premium_variant'] or type(obj.get('ready')) is not bool:
                    await err('Le pack a changé. Confirme à nouveau.'); continue
                if obj['ready']:
                    room['premium_ready'].add(player); room['ready'].discard(player)
                else:
                    room['premium_ready'].discard(player)
                if ready_to_play(room) and room['premium_ready']==set(room['players']):
                    start_match(room,premium=True)
            elif kind=='rematch_ready' and phase=='finished' and obj.get('game')==room['game']:
                if obj.get('ready') is False: room['ready'].discard(player)
                else: room['ready'].add(player); room['premium_ready'].discard(player)
                if ready_to_play(room) and room['ready']==set(room['players']):
                    start_match(room, daily=False)
            elif kind=='change' and phase=='answer' and player==pair(room)[0]:
                histories=[p['history'] for p in room['players'].values()]
                new_card=replacement(room['mode'],room['questions'],room['round'],histories,room['seen_in_room'],premium=room['premium'],variant=room['premium_variant'])
                if not new_card or new_card['id'] in room['seen_in_room']:
                    await err('Tu as vu toutes les autres questions disponibles.'); continue
                room['questions'][room['round']]=new_card; mark_seen(room,new_card['id'])
            elif kind=='answer' and phase=='answer' and player==pair(room)[0]:
                options=room['questions'][room['round']]['languages']['fr']['options']; answer=answer_value(obj.get('value'),options)
                if answer is None: await err('Choisis une réponse.'); continue
                room['secret']=answer; room['phase']='guess'
            elif kind=='guess' and phase=='guess' and player==pair(room)[1]:
                card=room['questions'][room['round']]; options=card['languages']['fr']['options']; guessed=answer_value(obj.get('value'),options)
                if guessed is None: await err('Choisis une réponse.'); continue
                correct=matches(guessed,room['secret'],card); answer=room['secret']; room['players'][player]['score']+=10 if correct else 0
                room['guesses']+=1;room['correct']+=int(correct)
                room['players'][player]['guesses']+=1;room['players'][player]['correct']+=int(correct)
                room['result']={'correct':correct,'answer':answer,'guess':guessed}; room['secret']=None; room['phase']='reveal'
            elif kind=='skip' and phase in ('answer','guess') and player==pair(room)[0 if phase=='answer' else 1]:
                room['skipped']+=1;room['result']={'skipped':True}; room['secret']=None; room['phase']='reveal'
            elif kind=='next' and phase=='reveal' and player==room['host']:
                if live and room.get('premium'):
                    game,round_index=room['game'],room['round']
                    await refresh_premium(room,wallet)
                    if room['phase']!='reveal' or room['game']!=game or room['round']!=round_index or room['players'].get(player,{}).get('ws') is not ws or player!=room['host']:
                        await err('Le salon a changé.');continue
                    if not room.get('premium_unlocked'):
                        room['phase']='finished';room['secret']=room['result']=None
                        await broadcast(room);continue
                room.pop('departure',None)
                advance_round(room)
            else: await err('Action non disponible pour ce joueur.'); continue
            await broadcast(room)
    finally:
        app[SOCKETS].discard(ws)
        if room and player and room['players'].get(player,{}).get('ws') is ws:
            room['players'][player].update(ws=None,offline_since=time.monotonic()); room['ready'].discard(player); room['premium_ready'].discard(player); await broadcast(room)
    return ws

@web.middleware
async def security(request, handler):
    response=await handler(request)
    if not isinstance(response,web.WebSocketResponse):
        auth_origin=""
        if LIVE_GATEWAY in request.app:
            prefix="STAGING_" if request.app[LIVE_GATEWAY].mode=="staging" else "LIVE_"
            a=urlparse(os.environ[prefix+"AUTH_BASE_URL"]);auth_origin=a.scheme+"://"+a.netloc
        connect="connect-src 'self'" if request.app[PUBLIC_BETA] else "connect-src 'self' ws: wss:"+((" "+auth_origin) if auth_origin else "")
        if request.app[PUBLIC_BETA]:
            origin=urlparse(os.getenv('PUBLIC_ORIGIN') or os.getenv('RENDER_EXTERNAL_URL') or f'{request.scheme}://{request.host}')
            connect+=' '+('wss' if origin.scheme=='https' else 'ws')+'://'+origin.netloc
        frame=("; frame-src "+auth_origin) if auth_origin else ""
        response.headers.update({'Cache-Control':'no-store','Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY','Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; "+connect+frame+"; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'"})
        if request.app[PUBLIC_BETA]:
            response.headers['Content-Security-Policy']=response.headers['Content-Security-Policy'].replace(' https://fonts.googleapis.com','').replace(' https://fonts.gstatic.com',' data:')
            if request.match_info.get('name') in ('beta-fonts.css','heart.webp','heart-icon.png','logo.svg','circulation.json','heart-cutaway.svg','beta-social.jpg') and response.status==200:
                response.headers['Cache-Control']='public, max-age=86400'
    return response

async def index(request):
    if request.app[PUBLIC_BETA]:
        page=(BASE/'static'/'index.html').read_text()
        page=page.replace('<html lang="fr">','<html lang="fr" data-release-mode="beta">')
        if GROWTH in request.app:
            if request.method=='GET': request.app[GROWTH].record('page_request',request.query.get('src','direct'))
            page=page.replace('data-release-mode="beta"','data-release-mode="beta" data-growth="on"')
        seo=''.join([
            '<meta name="description" content="Secrets à Deux : jeu gratuit de complicité pour adultes, en couple ou entre amis. Jouez à distance sans compte, en français, anglais ou espagnol.">',
            '<link rel="canonical" href="https://secrets-a-deux-beta.onrender.com/">',
            '<meta property="og:type" content="website">',
            '<meta property="og:title" content="Secrets à Deux — Le défi de la complicité">',
            '<meta property="og:description" content="Devinez vos réponses secrètes. En couple ou entre amis, même à distance. Bêta gratuite · 18+ · sans compte.">',
            '<meta property="og:url" content="https://secrets-a-deux-beta.onrender.com/">',
            '<meta property="og:locale" content="fr_CA">',
            '<meta property="og:image" content="https://secrets-a-deux-beta.onrender.com/beta-social.jpg">',
            '<meta property="og:image:alt" content="Secrets à Deux, cœur rouge sur fond bordeaux">',
            '<meta name="twitter:card" content="summary_large_image">'])
        page=page.replace('</head>',seo+'</head>')
        start=page.index('<link href="https://fonts.googleapis.com/')
        end=page.index('>',start)+1
        page=page[:start]+'<link rel="stylesheet" href="/beta-fonts.css">'+page[end:]
        start=page.index('<aside class="premium-card premium-home"')
        end=page.index('</aside>',start)+len('</aside>')
        page=page[:start]+page[end:]
        start=page.index('<aside id="premiumPanel"')
        end=page.index('</aside>',start)+len('</aside>')
        page=page[:start]+page[end:]
        start=page.index('<dialog id="walletDialog"')
        end=page.index('<dialog id="settingsDialog"')
        page=page[:start]+page[end:]
        page=page.replace('<script src="/wallet.js" defer></script>','')
        page=page.replace('<div class="field"><label for="name" data-t="name">Ton prénom</label>', '<div class="field"><label for="name" data-t="name">Ton pseudo</label>')
        page=page.replace('autocomplete="nickname"','autocomplete="off"')
        page=page.replace('<p class="feedback" id="homeNote"', '<p class="form-note"><a class="beta-policy" href="/confidentialite" target="_blank" rel="noopener noreferrer" data-t="betaPrivacy">Confidentialité et règles du jeu</a></p><p class="feedback" id="homeNote"')
        page=page.replace('<textarea id="customText" maxlength="120" placeholder="…"></textarea>','<textarea id="customText" maxlength="120" placeholder="…"></textarea><p class="form-note" data-t="betaAnswer">Ne communique pas de renseignements privés ou identifiants.</p>')
        return web.Response(text=page,content_type='text/html')
    if LIVE_GATEWAY not in request.app:return web.FileResponse(BASE/'static'/'index.html')
    page=(BASE/'static'/'index.html').read_text()
    wallet=(BASE/'wallet_live.html').read_text()
    staging=request.app[LIVE_GATEWAY].mode=="staging"
    prefix="STAGING_" if staging else "LIVE_"
    for marker,key in (("__TERMS__","TERMS_URL"),("__PRIVACY__","PRIVACY_URL"),("__SUPPORT__","SUPPORT_EMAIL")):
        wallet=wallet.replace(marker,html.escape(os.environ[prefix+key],quote=True))
    if staging:
        wallet=wallet.replace('<p id="walletMessage"', '<p class="wallet-warning" data-live="stageNotice">MODE TEST – aucun argent réel. N’utilise pas une vraie carte.</p><p id="walletMessage"')
    start=page.index('<dialog id="walletDialog"');end=page.index('<dialog id="settingsDialog"')
    page=page[:start]+wallet+page[end:]
    meta='<meta name="sad-auth-url" content="'+html.escape(os.environ[prefix+"AUTH_BASE_URL"],quote=True)+'">'
    page=page.replace('<html lang="fr">','<html lang="fr" data-wallet-mode="production" data-release-mode="'+("staging" if staging else "production")+'">').replace('</head>',meta+'</head>').replace('src="/wallet.js"','src="/wallet-live.js"')
    return web.Response(text=page,content_type='text/html')
async def beta_privacy(request):
    return web.FileResponse(BASE/"static"/("beta-privacy-growth.html" if GROWTH in request.app else "beta-privacy.html"))

async def staging_notice(request):
    if request.app.get(LIVE_GATEWAY) is None or request.app[LIVE_GATEWAY].mode!="staging":raise web.HTTPNotFound()
    privacy=request.path=="/stage-privacy"
    title="Confidentialité — environnement de test" if privacy else "Conditions — environnement de test"
    body=("Ton courriel et tes actions de test servent uniquement à vérifier la connexion et le portefeuille de validation. Le test est isolé du jeu réel. N’utilise pas de véritables renseignements de carte ou de données sensibles dans le jeu." if privacy else "Réservé aux essais autorisés. Les coins et les paiements sont fictifs, sans valeur et ne peuvent être utilisés dans la version réelle. N’utilise jamais de vraie carte bancaire.")
    return web.Response(text='<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>'+title+'</title><main><h1>'+title+'</h1><p>'+body+'</p><p><a href="/">Retour au jeu de test</a></p></main></html>',content_type="text/html")
async def asset(request):
    name=request.match_info['name']
    if request.app[PUBLIC_BETA]:
        if name in ('beta-fonts.css','beta-social.jpg'):return web.FileResponse(BASE/'static'/name)
        if name in ('wallet.js','wallet-live.js','admin.js'):raise web.HTTPNotFound()
    if name=='wallet-live.js' and LIVE_GATEWAY in request.app:return web.FileResponse(BASE/'static'/'wallet-live.js')
    if name=='wallet.js' and LIVE_GATEWAY in request.app:raise web.HTTPNotFound()
    if name not in ('app.js','style.css','sound.js','logo.svg','heart.webp','heart-icon.png','circulation.json','circulation.js','heart-atlas.js','heart-cutaway.svg','wallet.js'): raise web.HTTPNotFound()
    return web.FileResponse(BASE/'static'/name)
async def health(request):
    gate=request.app.get(LIVE_GATEWAY)
    if request.app[PUBLIC_BETA]:
        return web.json_response({'ok':True,'version':'2.16-beta-publique','premium_preview':False,'wallet_demo':False,'wallet_storage':'none','stripe_test':False,'payments_live':False,'release_mode':'beta'})
    return web.json_response({'ok':True,'version':'2.16-duo-prive','premium_preview':request.app[PREMIUM_PREVIEW],'wallet_demo':WALLET in request.app and gate is None,'wallet_storage':'postgres' if request.app.get(WALLET) and request.app[WALLET].postgres else 'temporary','stripe_test':STRIPE_TEST in request.app or bool(gate and gate.mode=="staging" and gate.checkout),'payments_live':bool(gate and gate.mode=="production" and gate.new_sales),'release_mode':gate.mode if gate else "demo"})

def wallet_status_response(app,data):
    return {**data,"stripe_test":STRIPE_TEST in app,"wallet_storage":"postgres" if app[WALLET].postgres else "temporary"}

def wallet_response(code,status):
    return web.json_response({"error":code},status=status)

def wallet_rate(app,key,limit):
    # Fixed window uses monotonic time. Caps test traffic, not payments.
    hits=app[WALLET_HITS]; current=int(time.monotonic()//60)
    if hits.get("_window")!=current:
        hits.clear();hits["_window"]=current
    hits[key]=hits.get(key,0)+1
    if hits[key]>limit: raise WalletError("rate_limit",429)

async def wallet_api(request):
    app=request.app; store=app.get(WALLET)
    if not store: return wallet_response("wallet_disabled",403)
    action=request.match_info["action"]
    try:
        if request.method=="POST":
            allowed=(os.getenv('PUBLIC_ORIGIN') or os.getenv('RENDER_EXTERNAL_URL') or f'{request.scheme}://{request.host}').rstrip('/')
            if request.headers.get("Origin")!=allowed: return wallet_response("origin_denied",403)
            if request.content_type!="application/json": return wallet_response("invalid_body",400)
            try: body=await request.json()
            except (ValueError,UnicodeError): return wallet_response("invalid_body",400)
            if not isinstance(body,dict): return wallet_response("invalid_body",400)
            if action=="create":
                wallet_rate(app,"create",120)
                token,owner=await asyncio.to_thread(store.create)
                status=await asyncio.to_thread(store.status,owner)
                return web.json_response({"wallet_token":token,**wallet_status_response(app,status)},status=201)
            if action=="recover":
                wallet_rate(app,"recover",60)
                token,owner=await asyncio.to_thread(store.recover,body.get("recovery_code"))
                status=await asyncio.to_thread(store.status,owner,token)
                return web.json_response({"wallet_token":token,**wallet_status_response(app,status)})
        authorization=request.headers.get("Authorization","")
        token=authorization[7:] if authorization.startswith("Bearer ") else None
        owner=await asyncio.to_thread(store.authorize,token)
        if not owner: return wallet_response("wallet_unauthorized",401)
        wallet_rate(app,owner,120)
        if request.method=="GET" and action=="status":
            return web.json_response(wallet_status_response(app,await asyncio.to_thread(store.status,owner,token)))
        if request.method=="POST":
            if action=="test-credit":
                return web.json_response(wallet_status_response(app,await asyncio.to_thread(store.credit_test,owner,body.get("bundle"),body.get("request_id"),token)))
            if action=="redeem":
                return web.json_response(wallet_status_response(app,await asyncio.to_thread(store.redeem,owner,body.get("product"),body.get("request_id"),body.get("expected_price"),token)))
            if action=="checkout-test":
                sandbox=app.get(STRIPE_TEST)
                if not sandbox:return wallet_response("stripe_test_disabled",403)
                try:return web.json_response(await asyncio.to_thread(sandbox.start,store,owner,body.get("bundle"),body.get("request_id"),token))
                except WalletError:raise
                except Exception:return wallet_response("checkout_unavailable",503)
            if action=="recovery-code":
                if body.get("confirm") is not True:return wallet_response("confirmation_required",400)
                return web.json_response({"recovery_code":await asyncio.to_thread(store.issue_recovery,owner,token)})
        return wallet_response("unknown_action",404)
    except WalletError as exc:
        return wallet_response(exc.code,exc.status)
    except DB_ERRORS:
        return wallet_response("wallet_unavailable",503)

async def stripe_test_webhook(request):
    sandbox=request.app.get(STRIPE_TEST)
    if not sandbox:return wallet_response("stripe_test_disabled",403)
    # Signature verification needs the exact unparsed payload.
    try: payload=await request.clone(client_max_size=262144).read()
    except web.HTTPRequestEntityTooLarge:return wallet_response("payload_too_large",413)
    try:
        result=await asyncio.to_thread(sandbox.webhook,request.app[WALLET],payload,request.headers.get("Stripe-Signature",""))
        return web.json_response(result)
    except WalletError as exc:return wallet_response(exc.code,exc.status)
    except DB_ERRORS:return wallet_response("wallet_unavailable",503)
    except (ValueError,KeyError,TypeError):return wallet_response("invalid_webhook",400)
    except Exception:
        # Stripe's signature failure class is provider-specific. Do not echo any payload.
        return wallet_response("webhook_unavailable",503)

async def wallet_cleanup(app):
    try: yield
    finally: await asyncio.to_thread(app[WALLET].close)
async def cleanup_rooms(app):
    async def sweep():
        while True:
            await asyncio.sleep(1)
            trim_rooms(app[ROOMS])
            await expire_disconnected(app)
    task=asyncio.create_task(sweep())
    try: yield
    finally:
        task.cancel()
        await asyncio.gather(task,return_exceptions=True)

async def cleanup_growth(app):
    async def report():
        while True:
            await asyncio.sleep(60)
            app[GROWTH].flush()
    task=asyncio.create_task(report())
    try: yield
    finally:
        task.cancel()
        await asyncio.gather(task,return_exceptions=True)
        app[GROWTH].flush()

async def shutdown(app):
    for ws in list(app[SOCKETS]): await ws.close(code=1001)

def make_app(premium_preview=None, wallet_path=None):
    app=web.Application(middlewares=[security],client_max_size=4096)
    if premium_preview is None:
        # The existing dedicated Render testing service may offer free previews.
        # Any other deployment defaults to locked, never to fake payment success.
        flag=os.getenv('PREMIUM_PREVIEW')
        premium_preview=flag=='1' if flag is not None else os.getenv('RENDER_EXTERNAL_URL','').rstrip('/')=='https://secrets-a-deux-v2-test.onrender.com'
    production=os.getenv("APP_ENV") in ("production","staging")
    beta=os.getenv("APP_ENV")=="beta"
    app[PUBLIC_BETA]=beta
    if beta and os.getenv("BETA_GROWTH_METRICS")=="1":
        app[GROWTH]=GrowthMetrics();app.cleanup_ctx.append(cleanup_growth)
    if beta:
        if premium_preview or wallet_path is not None or any(v for k,v in os.environ.items() if k.startswith(("WALLET_","STRIPE_","LIVE_","STAGING_"))):
            raise ValueError("Public beta must not have wallet, Stripe, or release credentials")
        premium_preview=False
    if not production and any(v for k,v in os.environ.items() if k.startswith(("LIVE_","STAGING_","STRIPE_LIVE_","STRIPE_STAGING_"))):
        raise ValueError("Isolated release settings cannot be used in demo mode")
    if production:
        if premium_preview or wallet_path is not None:raise ValueError("Demo configuration forbidden on release service")
        if not (BASE/'static'/'wallet-live.js').is_file():raise ValueError("Build the production wallet UI first")
        gateway=ProductionGateway.from_environment(os.environ)
        app[LIVE_GATEWAY]=gateway;app[WALLET]=gateway
        app.cleanup_ctx.append(wallet_cleanup)
        app[PREMIUM_PREVIEW]=True
        gateway.mount(app)
        prefix="STAGING_" if gateway.mode=="staging" else "LIVE_"
        # Owner console is rehearsed only in staging until a dedicated MFA
        # administrative identity and operational reconciliation are approved.
        owner_admin_id=os.getenv("STAGING_ADMIN_USER_ID") if gateway.mode=="staging" else None
        if owner_admin_id:
            if not (BASE/"static"/"admin.js").is_file():raise ValueError("Build the admin UI first")
            OwnerAdmin(gateway,owner_admin_id,os.environ[prefix+"AUTH_BASE_URL"],os.getenv("STAGING_ADMIN_MFA_ROOT",""),os.getenv("STAGING_ADMIN_MFA_SETUP_CODE","")).mount(app)
        if gateway.mode=="staging":
            app.router.add_get("/stage-terms",staging_notice)
            app.router.add_get("/stage-privacy",staging_notice)
    else:app[PREMIUM_PREVIEW]=bool(premium_preview)
    if premium_preview and not production:
        # These are test coins only. The free Render filesystem can be erased.
        path=wallet_path or os.getenv("WALLET_DB_PATH") or ("/tmp/secrets-a-deux-demo-wallet.sqlite3" if os.getenv("RENDER_EXTERNAL_URL") else ":memory:")
        app[WALLET]=WalletStore(path,database_url=os.getenv("WALLET_DATABASE_URL") if wallet_path is None else None)
        app[WALLET_HITS]={}
        app.cleanup_ctx.append(wallet_cleanup)
        if os.getenv("STRIPE_SANDBOX_ENABLED")=="1":
            if not app[WALLET].postgres:raise ValueError("Stripe sandbox requires durable Postgres")
            origin=os.getenv("PUBLIC_ORIGIN") or os.getenv("RENDER_EXTERNAL_URL") or ""
            app[STRIPE_TEST]=StripeSandbox(os.environ["STRIPE_TEST_SECRET_KEY"],os.environ["STRIPE_TEST_WEBHOOK_SECRET"],origin)
    app[ROOMS]={}; app[SOCKETS]=set(); app.on_shutdown.append(shutdown); app.cleanup_ctx.append(cleanup_rooms)
    app.router.add_get('/',index); app.router.add_get('/ws',ws_route); app.router.add_get('/health',health)
    if beta:app.router.add_get('/confidentialite',beta_privacy)
    if not production and not beta:
        app.router.add_get('/api/wallet/{action}',wallet_api); app.router.add_post('/api/wallet/{action}',wallet_api); app.router.add_post('/api/stripe/test-webhook',stripe_test_webhook)
    app.router.add_get('/{name}',asset)
    return app

if __name__=='__main__': web.run_app(make_app(),host=os.getenv('HOST','127.0.0.1'),port=int(os.getenv('PORT','8080')),access_log=None)
