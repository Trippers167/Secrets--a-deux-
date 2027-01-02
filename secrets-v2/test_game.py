import unittest
from unittest.mock import patch
from aiohttp.test_utils import TestServer, TestClient
from server import make_app

class GameTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.server=TestServer(make_app(premium_preview=True)); self.client=TestClient(self.server); await self.client.start_server()
        self.origin=str(self.server.make_url('/')).rstrip('/'); self.connections=[]
    async def asyncTearDown(self):
        for s in self.connections: await s.close()
        await self.client.close()
    async def socket(self):
        s=await self.client.ws_connect('/ws',headers={'Origin':self.origin}); self.connections.append(s);return s
    async def until(self,s,kind,phase=None):
        for _ in range(20):
            m=await s.receive_json(timeout=3)
            if m['type']==kind and (phase is None or m.get('phase')==phase): return m
        self.fail(f'No {kind}/{phase}')
    async def create(self,mode='couple'):
        a=await self.socket();await a.send_json({'type':'create','name':'Alex','mode':mode,'adult':True});sess=await self.until(a,'session');await self.until(a,'state','lobby');return a,sess
    async def join(self,room,name='Sam'):
        b=await self.socket();await b.send_json({'type':'join','room':room,'name':name,'adult':True});sess=await self.until(b,'session');await self.until(b,'state','lobby');return b,sess
    async def test_social_formats_and_reactions(self):
        a,sa=await self.create('friends');b,sb=await self.join(sa['room'],'Sam');c,sc=await self.join(sa['room'],'Charlie')
        clients=[a,b,c]
        await b.send_json({'type':'format','format':'circle'});await self.until(b,'error')
        await a.send_json({'type':'format','format':'invalid'});await self.until(a,'error')
        await a.send_json({'type':'format','format':'circle'})
        for w in clients:
            for _ in range(20):
                st=await self.until(w,'state','lobby')
                if st['format']=='circle':break
            self.assertEqual(st['format'],'circle');self.assertEqual(st['planned_total'],3)
        await a.send_json({'type':'start'});states=[await self.until(w,'state','answer') for w in clients]
        self.assertEqual(states[0]['total'],3)
        first=states[0];seen={first['question_id']}
        await c.send_json({'type':'react','value':'heart','revision':first['revision']});await self.until(c,'error')
        await a.send_json({'type':'answer','value':0});[await self.until(w,'state','guess') for w in clients]
        await b.send_json({'type':'guess','value':0});states=[await self.until(w,'state','reveal') for w in clients]
        rev=states[0]['revision']
        await c.send_json({'type':'react','value':'free text','revision':rev});await self.until(c,'error')
        await c.send_json({'type':'react','value':'heart','revision':'stale'});await self.until(c,'error')
        await c.send_json({'type':'react','value':'heart','revision':rev});states=[await self.until(w,'state','reveal') for w in clients]
        self.assertEqual(states[0]['reactions']['heart'],1);self.assertIsNone(states[0]['my_reaction']);self.assertEqual(states[2]['my_reaction'],'heart')
        await c.send_json({'type':'react','value':'clap','revision':rev});states=[await self.until(w,'state','reveal') for w in clients]
        self.assertEqual(states[0]['reactions']['heart'],0);self.assertEqual(states[0]['reactions']['clap'],1)
        await c.send_json({'type':'react','value':'clap','revision':rev});states=[await self.until(w,'state','reveal') for w in clients]
        self.assertEqual(sum(states[0]['reactions'].values()),0)
        await a.send_json({'type':'next'});states=[await self.until(w,'state','answer') for w in clients]
        self.assertNotIn('reactions',states[0]);self.assertNotIn(states[0]['question_id'],seen);seen.add(states[0]['question_id'])
        self.assertEqual(states[0]['answerer'],sb['player'])
        await b.send_json({'type':'skip'});states=[await self.until(w,'state','reveal') for w in clients]
        self.assertNotIn('reactions',states[0])
        await c.send_json({'type':'react','value':'heart','revision':states[0]['revision']});await self.until(c,'error')
        await a.send_json({'type':'next'});states=[await self.until(w,'state','answer') for w in clients]
        self.assertEqual(states[0]['answerer'],sc['player']);self.assertNotIn(states[0]['question_id'],seen)
        await c.send_json({'type':'skip'});[await self.until(w,'state','reveal') for w in clients]
        await a.send_json({'type':'next'});states=[await self.until(w,'state','finished') for w in clients]
        self.assertEqual(states[0]['summary']['correct'],1);self.assertEqual(states[0]['summary']['skipped'],2);self.assertNotIn('reactions',states[0])
        for w in clients:await w.send_json({'type':'rematch_ready','game':states[0]['game'],'ready':True})
        states=[await self.until(w,'state','answer') for w in clients]
        self.assertEqual(states[0]['format'],'circle');self.assertEqual(states[0]['total'],3)

    async def test_express_challenge_created_with_four_rounds(self):
        a=await self.socket()
        await a.send_json({'type':'create','name':'Alex','adult':True,'mode':'couple','format':'express','daily':True})
        sa=await self.until(a,'session');await self.until(a,'state','lobby')
        b,sb=await self.join(sa['room']);await a.send_json({'type':'start'})
        states=[await self.until(w,'state','answer') for w in (a,b)]
        self.assertEqual(states[0]['format'],'express');self.assertEqual(states[0]['total'],4);self.assertTrue(states[0]['daily'])

    async def test_manual_code_join_and_invalid_code(self):
        a, sa = await self.create()
        # A separate host has a different human-readable code.
        other, so = await self.create()
        from server import ROOMS
        rooms = self.server.app[ROOMS]
        code = rooms[sa["room"]]["join_code"]
        self.assertRegex(code, r"^[23456789ABCDEFGHJKLMNPQRSTUVWXYZ]{10}$")
        self.assertNotEqual(code, rooms[so["room"]]["join_code"])
        b = await self.socket()
        await b.send_json({"type":"join","code":"INVALID","name":"Sam","adult":True})
        self.assertIn("introuvable", (await self.until(b,"error"))["message"])
        await b.send_json({"type":"join","code":code[:5].lower()+"-"+code[5:].lower(),"name":"Sam","adult":True})
        sb = await self.until(b,"session")
        self.assertEqual(sb["room"],sa["room"])
        bs = await self.until(b,"state","lobby")
        self.assertEqual(bs["join_code"],code)
        self.assertEqual(len(bs["players"]),2)
        await a.send_json({"type":"start"})
        await self.until(a,"state","answer")
        await self.until(b,"state","answer")

    async def test_anatomical_network_topology(self):
        import json
        from pathlib import Path
        network=json.loads((Path(__file__).resolve().parent/'static'/'circulation.json').read_text())
        nodes,edges=network['nodes'],network['edges']
        self.assertEqual(len(edges),165)
        self.assertEqual(len({e['id'] for e in edges}),len(edges))
        by_id={e['id']:e for e in edges}
        for edge in edges:
            self.assertIn(edge['from'],nodes);self.assertIn(edge['to'],nodes)
            self.assertNotEqual(edge['from'],edge['to'])
            if edge['kind']=='artery': self.assertEqual(edge['oxygen'],'poor' if edge['circuit']=='pulmonary' else 'rich')
            if edge['kind']=='vein': self.assertEqual(edge['oxygen'],'rich' if edge['circuit']=='pulmonary' else 'poor')
        def reaches(start,backwards=False):
            visited={start};queue=[start]
            while queue:
                u=queue.pop()
                for edge in edges:
                    f,t=(edge['to'],edge['from']) if backwards else (edge['from'],edge['to'])
                    if f==u and t not in visited: visited.add(t);queue.append(t)
            return visited
        self.assertEqual(reaches('ra'),set(nodes))
        self.assertEqual(reaches('ra',True),set(nodes))
        for key,start,end in [
            ('tricuspid','ra','rv'),('pulmonary_valve','rv','pt_base'),
            ('pulmonary_trunk','pt_base','pt'),('mitral','la','lv'),
            ('aortic_valve','lv','a_root'),('superior_vena_cava','svc','ra'),
            ('ivc4','ivc_top','ra'),('coronary_sinus','cs','ra'),
            ('r_brachiocephalic_trunk','a_arch1','r_bct'),
            ('l_common_carotid','a_arch2','l_carotid'),
            ('l_subclavian','a_arch3','l_subclav_a'),
            ('hepatic_portal_vein','portal','liver_sin')]:
            self.assertEqual((by_id[key]['from'],by_id[key]['to']),(start,end))
        pulmonary_veins=[e for e in edges if e['kind']=='vein' and e['circuit']=='pulmonary']
        self.assertEqual(len(pulmonary_veins),4)
        self.assertTrue(all(e['to']=='la' for e in pulmonary_veins))
        self.assertLess(nodes['ra']['x'],nodes['la']['x'])
        self.assertLess(nodes['r_kidney_a']['x'],nodes['l_kidney_a']['x'])

    async def test_couple_round_reconnect_and_completion(self):
        a,sa=await self.create(); room=sa['room']; b,sb=await self.join(room)
        c=await self.socket();await c.send_json({'type':'join','room':room,'name':'Extra','adult':True});self.assertIn('complète',(await self.until(c,'error'))['message'])
        await b.send_json({'type':'start'});await self.until(b,'error')
        await a.send_json({'type':'start'});aa=await self.until(a,'state','answer');bb=await self.until(b,'state','answer');self.assertEqual(aa['answerer'],sa['player']);self.assertEqual(aa['question'],bb['question'])
        await b.send_json({'type':'answer','value':0});await self.until(b,'error')
        await a.send_json({'type':'answer','value':1});ga=await self.until(a,'state','guess');gb=await self.until(b,'state','guess');self.assertNotIn('secret',gb);self.assertNotIn('result',gb)
        await b.close();off=await self.until(a,'state','guess');self.assertFalse(next(p for p in off['players'] if p['id']==sb['player'])['online'])
        imp=await self.socket();await imp.send_json({'type':'resume','room':room,'player':sb['player'],'token':'incorrect'});await self.until(imp,'error')
        b=await self.socket();await b.send_json({'type':'resume',**{k:sb[k] for k in ('room','player','token')}});await self.until(b,'session');await self.until(b,'state','guess')
        await b.send_json({'type':'guess','value':1});ra=await self.until(a,'state','reveal');rb=await self.until(b,'state','reveal');self.assertTrue(ra['result']['correct']);self.assertEqual(ra['result'],rb['result']);self.assertEqual(rb['players'][1]['score'],10)
        await b.send_json({'type':'guess','value':1});await self.until(b,'error')
        for n in range(1,aa['total']):
            await a.send_json({'type':'next'});sa_2=await self.until(a,'state','answer');await self.until(b,'state','answer');answerer=a if sa_2['answerer']==sa['player'] else b
            await answerer.send_json({'type':'skip'});r=await self.until(a,'state','reveal');await self.until(b,'state','reveal');self.assertTrue(r['result']['skipped']);self.assertNotIn('answer',r['result'])
        await a.send_json({'type':'next'});await self.until(a,'state','finished');final=await self.until(b,'state','finished');self.assertEqual(final['players'][1]['score'],10)
    async def test_private_duo_closed_after_departure_and_hides_secret(self):
        a,sa=await self.create(); b,sb=await self.join(sa['room'])
        await a.send_json({'type':'start'});first=await self.until(a,'state','answer');await self.until(b,'state','answer')
        await a.send_json({'type':'answer','value':'Never reveal me'});await self.until(a,'state','guess');await self.until(b,'state','guess')
        await a.send_json({'type':'leave'});await self.until(a,'left');lobby=await self.until(b,'state','lobby')
        self.assertTrue(lobby['interrupted']);self.assertEqual(lobby['host'],sb['player']);self.assertEqual(lobby['room'],sa['room']);self.assertEqual(lobby['join_code'],first['join_code'])
        self.assertNotIn('Never reveal me',str(lobby));self.assertNotIn('result',lobby);self.assertEqual(len(lobby['players']),1)
        rejected=await self.socket();await rejected.send_json({'type':'resume','room':sa['room'],'player':sa['player'],'token':sa['token']});await self.until(rejected,'error')
        self.assertTrue(lobby['duo_sealed']);self.assertEqual(lobby['capacity'],2)
        c=await self.socket()
        for invitation in ({'room':sa['room']},{'code':first['join_code']}):
            await c.send_json({'type':'join',**invitation,'name':'New guest','adult':True})
            self.assertIn('salon privé est fermé',(await self.until(c,'error'))['message'])
        await b.send_json({'type':'start'});self.assertIn('partenaire',(await self.until(b,'error'))['message'])
        # A fresh private invitation can still be created, and a temporary
        # disconnection never releases the reserved place.
        fresh,sf=await self.create();g,sg=await self.join(sf['room'],'New guest')
        await fresh.send_json({'type':'start'});await self.until(fresh,'state','answer');await self.until(g,'state','answer')
        await g.close();await self.until(fresh,'state','answer')
        await c.send_json({'type':'join','room':sf['room'],'name':'Intruder','adult':True})
        await self.until(c,'error')
        g=await self.socket();await g.send_json({'type':'resume','room':sg['room'],'player':sg['player'],'token':sg['token']});await self.until(g,'session');await self.until(g,'state','answer')

    async def test_private_duo_rejects_third_before_start_by_code_and_link(self):
        a,sa=await self.create();from server import ROOMS
        code=self.server.app[ROOMS][sa['room']]['join_code']
        await a.send_json({'type':'start'});self.assertIn('partenaire',(await self.until(a,'error'))['message'])
        b,sb=await self.join(sa['room'])
        room=await self.until(a,'state','lobby');self.assertEqual(room['capacity'],2);self.assertTrue(room['duo_sealed'])
        c=await self.socket()
        for invitation in ({'room':sa['room']},{'code':code}):
            await c.send_json({'type':'join',**invitation,'name':'Third','adult':True})
            self.assertIn('complète',(await self.until(c,'error'))['message'])
        await b.close();off=await self.until(a,'state','lobby');self.assertEqual(len(off['players']),2)
        await c.send_json({'type':'join','code':code,'name':'Third','adult':True});self.assertIn('complète',(await self.until(c,'error'))['message'])
        await a.send_json({'type':'start'});await self.until(a,'error')
        b=await self.socket();await b.send_json({'type':'resume','room':sb['room'],'player':sb['player'],'token':sb['token']});await self.until(b,'session');await self.until(b,'state','lobby')
        await a.send_json({'type':'start'});await self.until(a,'state','answer');await self.until(b,'state','answer')

    async def test_five_players_departure_preserves_scores_roles_and_privacy(self):
        a,sa=await self.create('friends');b,sb=await self.join(sa['room'],'B');c,sc=await self.join(sa['room'],'C');d,sd=await self.join(sa['room'],'D');e,se=await self.join(sa['room'],'E')
        clients=[a,b,c,d,e]
        await a.send_json({'type':'start'});states=[await self.until(w,'state','answer') for w in clients];first=states[0]
        await a.send_json({'type':'answer','value':0});[await self.until(w,'state','guess') for w in clients]
        await b.send_json({'type':'guess','value':0});[await self.until(w,'state','reveal') for w in clients]
        await a.send_json({'type':'next'});second=[await self.until(w,'state','answer') for w in clients][0]
        self.assertEqual(second['answerer'],sb['player']);self.assertEqual(second['guesser'],sc['player'])
        # Five players -> four: spectator leaves mid-round. No change of roles,
        # round, game or score, although the rotation roster becomes shorter.
        await e.send_json({'type':'leave'});await self.until(e,'left');clients.remove(e)
        states=[await self.until(w,'state','answer') for w in clients];st=states[0]
        self.assertEqual(len(st['players']),4);self.assertEqual(st['departure'],'continued');self.assertEqual(st['question_id'],second['question_id']);self.assertEqual(st['answerer'],second['answerer']);self.assertEqual(st['guesser'],second['guesser']);self.assertEqual(st['game'],first['game']);self.assertEqual(st['players'][1]['score'],10)
        # Host leaves while not involved: transfer host, retain current turn.
        await a.send_json({'type':'leave'});await self.until(a,'left');clients.remove(a)
        states=[await self.until(w,'state','answer') for w in clients];st=states[0]
        self.assertEqual(st['host'],sb['player']);self.assertEqual(st['question_id'],second['question_id']);self.assertEqual(st['players'][0]['score'],10)
        # Current guesser leaves after the private answer was sent. Automatically
        # discard exactly that round and continue with the two other players.
        await b.send_json({'type':'answer','value':'PRIVATE EXIT SECRET'});[await self.until(w,'state','guess') for w in clients]
        await c.send_json({'type':'leave'});await self.until(c,'left');clients.remove(c)
        states=[await self.until(w,'state','answer') for w in clients];st=states[0]
        self.assertEqual(st['game'],first['game']);self.assertEqual(st['round'],3);self.assertEqual(st['departure'],'skipped');self.assertEqual(len(st['players']),2);self.assertEqual(st['players'][0]['score'],10)
        self.assertNotIn('PRIVATE EXIT SECRET',str(states));self.assertNotIn(st['question_id'],{first['question_id'],second['question_id']})
        self.assertEqual({st['answerer'],st['guesser']},{sb['player'],sd['player']})
        # A delayed mobile action from the discarded round cannot touch the new one.
        stale_client=b if st['answerer']==sb['player'] else d
        await stale_client.send_json({'type':'answer','value':0,'revision':second['revision']});await self.until(stale_client,'error');fresh=await self.until(stale_client,'state','answer');self.assertEqual(fresh['question_id'],st['question_id'])
        answerer=b if st['answerer']==sb['player'] else d;guesser=d if answerer is b else b
        await answerer.send_json({'type':'answer','value':1});[await self.until(w,'state','guess') for w in clients]
        await guesser.send_json({'type':'guess','value':1});states=[await self.until(w,'state','reveal') for w in clients];self.assertTrue(states[0]['result']['correct']);self.assertEqual(sum(p['score'] for p in states[0]['players']),20)

    async def test_group_disconnect_grace_and_automatic_departure(self):
        a,sa=await self.create('friends')
        b,sb=await self.join(sa['room'],'B');c,sc=await self.join(sa['room'],'C')
        d,sd=await self.join(sa['room'],'D');e,se=await self.join(sa['room'],'E')
        clients=[a,b,c,d,e]
        async def roster(ws,phase,count=None,offline=None):
            for _ in range(20):
                st=await self.until(ws,'state',phase)
                if (count is None or len(st['players'])==count) and (offline is None or any(p['id']==offline and not p['online'] for p in st['players'])):return st
            self.fail('Expected roster not received')
        await a.send_json({'type':'start'});first=[await self.until(w,'state','answer') for w in clients][0]
        await a.send_json({'type':'answer','value':0});[await self.until(w,'state','guess') for w in clients]
        await b.send_json({'type':'guess','value':0});[await self.until(w,'state','reveal') for w in clients]
        await a.send_json({'type':'next'});second=[await self.until(w,'state','answer') for w in clients][0]
        # The scored player briefly loses connectivity; resume restores the
        # exact same identity, question, role and score before expiration.
        await b.close();off=await roster(a,'answer',5,sb['player']);self.assertEqual(off['question_id'],second['question_id'])
        b=await self.socket();await b.send_json({'type':'resume',**{k:sb[k] for k in ('room','player','token')}})
        resumed=await self.until(b,'session');st=await self.until(b,'state','answer')
        self.assertEqual(resumed['player'],sb['player']);self.assertEqual(st['question_id'],second['question_id'])
        self.assertEqual(next(p for p in st['players'] if p['id']==sb['player'])['score'],10)
        # Shorten the grace period only inside this test. The real sweeper
        # must remove seats without any further player or API action.
        with patch('server.RECONNECT_GRACE',.1):
            await e.close();await roster(a,'answer',5,se['player'])
            st=await roster(a,'answer',4);self.assertEqual(st['question_id'],second['question_id'])
            self.assertEqual(st['game'],first['game'])
            await a.close();await roster(b,'answer',4,sa['player'])
            st=await roster(b,'answer',3);self.assertEqual(st['host'],sb['player'])
            self.assertEqual(st['question_id'],second['question_id'])
            self.assertEqual(next(p for p in st['players'] if p['id']==sb['player'])['score'],10)
            await b.send_json({'type':'answer','value':'PRIVATE DISCONNECT SECRET'})
            await self.until(b,'state','guess');await self.until(c,'state','guess');await self.until(d,'state','guess')
            await c.close();await roster(b,'guess',3,sc['player'])
            st=await roster(b,'answer',2)
            self.assertEqual(st['round'],3);self.assertNotIn('PRIVATE DISCONNECT SECRET',str(st))
            self.assertEqual(st['departure'],'skipped');self.assertEqual(st['game'],first['game'])
            self.assertEqual(sum(p['score'] for p in st['players']),10)
            rejected=await self.socket();await rejected.send_json({'type':'resume',**{k:sc[k] for k in ('room','player','token')}})
            self.assertIn('Session expirée',(await self.until(rejected,'error'))['message'])
            answerer=b if st['answerer']==sb['player'] else d;guesser=d if answerer is b else b
            await answerer.send_json({'type':'answer','value':1});await self.until(b,'state','guess');await self.until(d,'state','guess')
            await guesser.send_json({'type':'guess','value':1});st=await self.until(b,'state','reveal')
            self.assertTrue(st['result']['correct']);self.assertEqual(sum(p['score'] for p in st['players']),20)

    async def test_duel_keeps_seat_past_group_grace(self):
        from server import ROOMS, expire_disconnected
        a,sa=await self.create();b,sb=await self.join(sa['room'])
        await a.send_json({'type':'start'});first=await self.until(a,'state','answer');await self.until(b,'state','answer')
        await a.send_json({'type':'answer','value':1});await self.until(a,'state','guess');await self.until(b,'state','guess')
        await b.close();await self.until(a,'state','guess')
        room=self.server.app[ROOMS][sa['room']]
        await expire_disconnected(self.server.app,now=room['players'][sb['player']]['offline_since']+60)
        self.assertIn(sb['player'],room['players']);self.assertEqual(room['phase'],'guess')
        b=await self.socket();await b.send_json({'type':'resume',**{k:sb[k] for k in ('room','player','token')}})
        await self.until(b,'session');st=await self.until(b,'state','guess')
        self.assertEqual(st['question_id'],first['question_id'])
        await b.send_json({'type':'guess','value':1});st=await self.until(b,'state','reveal')
        self.assertTrue(st['result']['correct'])
    async def test_group_rotation_and_room_isolation(self):
        a,sa=await self.create('friends');b,sb=await self.join(sa['room'],'B');c,sc=await self.join(sa['room'],'C');other,so=await self.create('friends')
        await a.send_json({'type':'start'});await self.until(a,'state','answer');await self.until(b,'state','answer');await self.until(c,'state','answer')
        await a.send_json({'type':'answer','value':0});await self.until(a,'state','guess');await self.until(b,'state','guess');await self.until(c,'state','guess');await c.send_json({'type':'guess','value':0});await self.until(c,'error')
        await b.send_json({'type':'guess','value':0});await self.until(a,'state','reveal');await self.until(b,'state','reveal');await self.until(c,'state','reveal')
        await a.send_json({'type':'next'});n=await self.until(a,'state','answer');self.assertEqual(n['answerer'],sb['player']);self.assertEqual(n['guesser'],sc['player']);self.assertNotEqual(sa['room'],so['room'])
        await other.send_json({'type':'start'});self.assertIn('Attends',(await self.until(other,'error'))['message'])
    async def test_no_repeat_translated_custom_round(self):
        from question_bank import pool
        previously_seen=[c['id'] for c in pool('couple')[:8]]
        a=await self.socket()
        await a.send_json({'type':'create','name':'Alex','adult':True,'mode':'couple','lang':'fr','history':previously_seen})
        sa=await self.until(a,'session');await self.until(a,'state','lobby')
        b=await self.socket();await b.send_json({'type':'join','room':sa['room'],'adult':True,'name':'Sam','lang':'es','history':previously_seen})
        await self.until(b,'session');await self.until(b,'state','lobby');await a.send_json({'type':'start'})
        x=await self.until(a,'state','answer');y=await self.until(b,'state','answer')
        self.assertEqual(x['question_id'],y['question_id']);self.assertNotIn(x['question_id'],previously_seen)
        await a.send_json({'type':'change'});new=await self.until(a,'state','answer');await self.until(b,'state','answer')
        self.assertNotEqual(x['question_id'],new['question_id'])
        await a.send_json({'type':'answer','value':'Un souvenir unique'});await self.until(a,'state','guess');clear=await self.until(b,'state','guess')
        self.assertNotIn('result',clear);self.assertNotIn('Un souvenir unique',str(clear))
        await b.send_json({'type':'guess','value':'un souvenir unique'});reveal=await self.until(a,'state','reveal');self.assertTrue(reveal['result']['correct'])
    async def test_summary_rematch_consent_and_question_history(self):
        a,sa=await self.create(); b,sb=await self.join(sa['room'])
        await a.send_json({'type':'start'})
        q=await self.until(a,'state','answer'); await self.until(b,'state','answer'); used=[]
        for index in range(q['total']):
            used.append(q['question_id'])
            asker=a if q['answerer']==sa['player'] else b
            guesser=b if asker is a else a
            if index < 3:
                await asker.send_json({'type':'answer','value':0})
                await self.until(a,'state','guess'); await self.until(b,'state','guess')
                await guesser.send_json({'type':'guess','value':0 if index<2 else 1})
            else:
                await asker.send_json({'type':'skip'})
            await self.until(a,'state','reveal');await self.until(b,'state','reveal')
            await a.send_json({'type':'next'})
            phase='finished' if index==q['total']-1 else 'answer'
            q=await self.until(a,'state',phase);await self.until(b,'state',phase)
        self.assertEqual(q['summary'],{'correct':2,'guesses':3,'skipped':5,'percent':67})
        self.assertNotIn('answer',q['summary'])
        self.assertEqual(sum(p['score'] for p in q['players']),20)
        await a.send_json({'type':'rematch_ready','game':q['game'],'ready':True})
        finished=await self.until(a,'state','finished');await self.until(b,'state','finished')
        self.assertTrue(finished['players'][0]['ready']);self.assertFalse(finished['players'][1]['ready'])
        await b.send_json({'type':'rematch_ready','game':q['game'],'ready':True})
        new=await self.until(a,'state','answer');await self.until(b,'state','answer')
        self.assertEqual(new['game'],2);self.assertEqual(new['room'],sa['room'])
        self.assertNotIn(new['question_id'],used);self.assertEqual(new['answerer'],sb['player'])
        self.assertEqual(sum(p['score'] for p in new['players']),0)
        self.assertTrue(all(not p['ready'] for p in new['players']))
        await b.send_json({'type':'rematch_ready','game':1,'ready':True});await self.until(b,'error')
    async def test_twelve_players_capacity_and_round(self):
        host,hs=await self.create('friends')
        clients=[host];sessions=[hs]
        for i in range(11):
            ws,ss=await self.join(hs['room'],f'P{i}')
            clients.append(ws);sessions.append(ss)
        overflow=await self.socket()
        await overflow.send_json({'type':'join','room':hs['room'],'name':'Extra','adult':True})
        self.assertIn('complète',(await self.until(overflow,'error'))['message'])
        await host.send_json({'type':'start'})
        states=[await self.until(ws,'state','answer') for ws in clients]
        self.assertTrue(all(len(st['players'])==12 for st in states))
        self.assertEqual(len(set(st['question_id'] for st in states)),1)
        await host.send_json({'type':'answer','value':2})
        for ws in clients: await self.until(ws,'state','guess')
        await clients[1].send_json({'type':'guess','value':2})
        results=[await self.until(ws,'state','reveal') for ws in clients]
        self.assertTrue(all(st['result']['correct'] for st in results))
        self.assertTrue(all(st['players'][1]['score']==10 for st in results))
    async def test_departing_pack_owner_falls_back_to_free_without_losing_score(self):
        from question_bank import pool
        from server import WALLET
        a,sa=await self.create('friends'); b,sb=await self.join(sa['room'],'B');c,sc=await self.join(sa['room'],'C')
        clients=[a,b,c]
        await self.until(a,'state','lobby');await self.until(a,'state','lobby');await self.until(b,'state','lobby')
        store=self.server.app[WALLET];tok,owner=store.create();store.credit_test(owner,'70','departure-credit-1');store.redeem(owner,'all','departure-pack-1',70)
        await c.send_json({'type':'wallet_attach','wallet_token':tok});states=[await self.until(w,'state','lobby') for w in clients];self.assertTrue(states[0]['premium_unlocked'])
        for w in clients:
            await w.send_json({'type':'premium_ready','game':0,'variant':'mixed','ready':True});phase='answer' if w is c else 'lobby';states=[await self.until(ws,'state',phase) for ws in clients]
        first=states[0];self.assertTrue(first['premium'])
        await a.send_json({'type':'answer','value':0});[await self.until(w,'state','guess') for w in clients]
        await b.send_json({'type':'guess','value':0});[await self.until(w,'state','reveal') for w in clients]
        await a.send_json({'type':'next'});second=[await self.until(w,'state','answer') for w in clients][0]
        await b.send_json({'type':'answer','value':'test secret'});[await self.until(w,'state','guess') for w in clients]
        await c.send_json({'type':'leave'});await self.until(c,'left');clients.remove(c);states=[await self.until(w,'state','answer') for w in clients];st=states[0]
        self.assertEqual(st['departure'],'free');self.assertFalse(st['premium']);self.assertFalse(st['premium_unlocked']);self.assertEqual(st['game'],first['game']);self.assertEqual(st['round'],3);self.assertEqual(st['players'][1]['score'],10);self.assertNotIn('test secret',str(st));self.assertIn(st['question_id'],{card['id'] for card in pool('friends')})

    async def test_premium_unanimous_consent_and_group_variant(self):
        from question_bank import pool
        a,sa=await self.create('friends'); b,sb=await self.join(sa['room'])
        # Drain the host's join broadcast before testing new state.
        await self.until(a,'state','lobby')
        await a.send_json({'type':'premium_ready','game':0,'variant':'mixed','ready':True,'balance':999})
        await self.until(a,'error')
        from server import WALLET
        store=self.server.app[WALLET]; token,owner=store.create()
        store.credit_test(owner,"70","test-credit-key-1")
        store.redeem(owner,"all","test-all-packs-key-1",70)
        await a.send_json({'type':'wallet_attach','wallet_token':token})
        unlocked=await self.until(a,'state','lobby');await self.until(b,'state','lobby')
        self.assertTrue(unlocked['premium_unlocked'])
        self.assertNotIn('wallet_id',str(unlocked))
        self.assertNotIn(token,str(unlocked))
        await b.send_json({'type':'premium_variant','variant':'women'})
        await self.until(b,'error')
        await a.send_json({'type':'premium_ready','game':0,'variant':'mixed','ready':True})
        one=await self.until(a,'state','lobby'); await self.until(b,'state','lobby')
        self.assertTrue(one['players'][0]['premium_ready'])
        self.assertNotIn('question',one)
        await a.send_json({'type':'premium_variant','variant':'women'})
        chosen=await self.until(a,'state','lobby');await self.until(b,'state','lobby')
        self.assertEqual(chosen['premium_variant'],'women')
        self.assertFalse(any(p['premium_ready'] for p in chosen['players']))
        await b.send_json({'type':'premium_ready','game':0,'variant':'mixed','ready':True})
        await self.until(b,'error')
        for w in (a,b):
            await w.send_json({'type':'premium_ready','game':0,'variant':'women','ready':True})
            phase='lobby' if w is a else 'answer'
            x=await self.until(a,'state',phase);y=await self.until(b,'state',phase)
        ids={c['id'] for c in pool('friends',premium=True,variant='women')}
        self.assertTrue(x['premium']);self.assertTrue(y['premium'])
        self.assertEqual(x['question_id'],y['question_id'])
        self.assertIn(x['question_id'],ids)
        await a.send_json({'type':'change'})
        x=await self.until(a,'state','answer');await self.until(b,'state','answer')
        self.assertIn(x['question_id'],ids)
        for round_no in range(8):
            asker=a if x['answerer']==sa['player'] else b
            await asker.send_json({'type':'skip'})
            await self.until(a,'state','reveal');await self.until(b,'state','reveal')
            await a.send_json({'type':'next'})
            phase='finished' if round_no==7 else 'answer'
            x=await self.until(a,'state',phase);await self.until(b,'state',phase)
        self.assertTrue(x['premium'])
        await a.send_json({'type':'rematch_ready','game':1,'ready':True})
        await self.until(a,'state','finished');await self.until(b,'state','finished')
        await b.send_json({'type':'rematch_ready','game':1,'ready':True})
        x=await self.until(a,'state','answer');await self.until(b,'state','answer')
        self.assertFalse(x['premium'])
        self.assertIn(x['question_id'],{c['id'] for c in pool('friends')})

    async def test_wallet_api_origin_auth_and_idempotency(self):
        headers={'Origin':self.origin}
        denied=await self.client.post('/api/wallet/create',json={},headers={'Origin':'https://wrong.example'})
        self.assertEqual(denied.status,403)
        response=await self.client.post('/api/wallet/create',json={},headers=headers)
        self.assertEqual(response.status,201)
        wallet=await response.json()
        token=wallet['wallet_token']
        headers['Authorization']='Bearer '+token
        self.assertEqual((await self.client.get('/api/wallet/status')).status,401)
        body={'bundle':'50','amount':999999,'request_id':'top-up-test-000001'}
        for _ in range(2):
            response=await self.client.post('/api/wallet/test-credit',json=body,headers=headers)
            self.assertEqual(response.status,200)
            status=await response.json()
            self.assertEqual(status['balance'],50)
        purchase={'product':'couple','expected_price':20,'request_id':'redeem-test-000001'}
        for _ in range(2):
            response=await self.client.post('/api/wallet/redeem',json=purchase,headers=headers)
            self.assertEqual(response.status,200)
            self.assertEqual((await response.json())['balance'],30)
        self.assertNotIn('wallet_token',await (await self.client.get('/api/wallet/status',headers=headers)).json())

    async def test_recovery_api_rotates_and_preserves_coins(self):
        headers={'Origin':self.origin}
        wallet=await (await self.client.post('/api/wallet/create',json={},headers=headers)).json()
        token=wallet['wallet_token'];headers['Authorization']='Bearer '+token
        credit=await self.client.post('/api/wallet/test-credit',json={'bundle':'20','request_id':'test-credit-recovery-1'},headers=headers)
        self.assertEqual(credit.status,200)
        code=await (await self.client.post('/api/wallet/recovery-code',json={'confirm':True},headers=headers)).json()
        restored=await self.client.post('/api/wallet/recover',json={'recovery_code':code['recovery_code']},headers={'Origin':self.origin})
        self.assertEqual(restored.status,200)
        result=await restored.json()
        self.assertEqual(result['balance'],20)
        self.assertNotEqual(result['wallet_token'],token)
        self.assertEqual((await self.client.get('/api/wallet/status',headers=headers)).status,401)
        # A real payment cannot be requested through the default demo deployment.
        headers['Authorization']='Bearer '+result['wallet_token']
        nope=await self.client.post('/api/wallet/checkout-test',json={'bundle':'20','request_id':'test-checkout-disabled'},headers=headers)
        self.assertEqual(nope.status,403)

    async def test_premium_cannot_be_enabled_when_locked(self):
        async with TestClient(TestServer(make_app(premium_preview=False))) as locked:
            origin=str(locked.server.make_url('/')).rstrip('/')
            async with locked.ws_connect('/ws',headers={'Origin':origin}) as sock:
                await sock.send_json({'type':'create','name':'Alex','mode':'couple','adult':True,'premium':True})
                await self.until(sock,'session')
                lobby=await self.until(sock,'state','lobby')
                self.assertFalse(lobby['premium_preview'])
                self.assertFalse(lobby['premium'])
                await sock.send_json({'type':'premium_ready','game':0,'variant':'mixed','ready':True})
                result=await self.until(sock,'error')
                self.assertIn('paiement non activé',result['message'])
    async def test_zero_guesses_has_no_percentage(self):
        from server import report_result
        self.assertEqual(report_result({'guesses':0,'correct':0,'skipped':8})['percent'],None)
    async def test_age_origin_and_http(self):
        r=await self.client.get('/'); self.assertEqual(r.status,200); self.assertIn('Secrets',await r.text());self.assertEqual(r.headers['Cache-Control'],'no-store')
        r=await self.client.get('/health'); self.assertTrue((await r.json())['ok'])
        s=await self.socket();await s.send_json({'type':'create','name':'Alex','mode':'couple','adult':False});self.assertIn('18 ans',(await self.until(s,'error'))['message'])
        with self.assertRaises(Exception): await self.client.ws_connect('/ws',headers={'Origin':'https://unknown.example'})

if __name__=='__main__': unittest.main()
