import unittest
from aiohttp.test_utils import TestServer, TestClient
from server import make_app

class GameTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.server=TestServer(make_app()); self.client=TestClient(self.server); await self.client.start_server()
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
    async def test_age_origin_and_http(self):
        r=await self.client.get('/'); self.assertEqual(r.status,200); self.assertIn('Secrets',await r.text());self.assertEqual(r.headers['Cache-Control'],'no-store')
        r=await self.client.get('/health'); self.assertTrue((await r.json())['ok'])
        s=await self.socket();await s.send_json({'type':'create','name':'Alex','mode':'couple','adult':False});self.assertIn('18 ans',(await self.until(s,'error'))['message'])
        with self.assertRaises(Exception): await self.client.ws_connect('/ws',headers={'Origin':'https://unknown.example'})

if __name__=='__main__': unittest.main()
