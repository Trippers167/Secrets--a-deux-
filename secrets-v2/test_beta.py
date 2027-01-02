import os, unittest
from unittest.mock import patch
from aiohttp.test_utils import TestServer, TestClient
from server import make_app, WALLET, ROOMS, SOCKETS

class PublicBetaTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        with patch.dict(os.environ, {'APP_ENV':'beta','PREMIUM_PREVIEW':'0'}):
            self.app=make_app()
        self.client=TestClient(TestServer(self.app))
        await self.client.start_server()
        self.origin=str(self.client.make_url('/')).rstrip('/')
    async def asyncTearDown(self):
        await self.client.close()
    async def until(self,s,kind,phase=None):
        for _ in range(30):
            m=await s.receive_json(timeout=3)
            if m['type']==kind and (phase is None or m.get('phase')==phase):return m
        self.fail('message missing')
    async def test_public_isolation(self):
        self.assertNotIn(WALLET,self.app)
        health=await (await self.client.get('/health')).json()
        self.assertEqual(health['release_mode'],'beta')
        self.assertFalse(health['premium_preview'] or health['payments_live'] or health['stripe_test'])
        page=await self.client.get('/')
        body=await page.text()
        for forbidden in ('walletDialog','walletOpenHome','premiumPanel','/wallet.js','fonts.googleapis.com'):
            self.assertNotIn(forbidden,body)
        self.assertIn('data-release-mode="beta"',body)
        self.assertNotIn('fonts.googleapis.com',page.headers['Content-Security-Policy'])
        self.assertEqual((await self.client.get('/beta-fonts.css')).status,200)
        self.assertEqual((await self.client.get('/confidentialite')).status,200)
        for path in ('/wallet.js','/wallet-live.js','/admin','/api/wallet/status','/api/admin/status'):
            self.assertEqual((await self.client.get(path)).status,404,path)
        for path in ('/api/wallet/create','/api/stripe/test-webhook','/api/stripe/webhook'):
            self.assertEqual((await self.client.post(path,json={})).status,404,path)
        with patch.dict(os.environ, {'APP_ENV':'beta','STRIPE_TEST_SECRET_KEY':'dummy'}):
            with self.assertRaises(ValueError):make_app(premium_preview=False)
    async def test_two_players_play_free(self):
        a=await self.client.ws_connect('/ws',headers={'Origin':self.origin})
        b=await self.client.ws_connect('/ws',headers={'Origin':self.origin})
        await a.send_json({'type':'create','name':'Beta A','mode':'couple','adult':True})
        sa=await self.until(a,'session')
        await self.until(a,'state','lobby')
        await b.send_json({'type':'join','room':sa['room'],'name':'Beta B','adult':True})
        await self.until(b,'session')
        await self.until(b,'state','lobby')
        await self.until(a,'state','lobby')
        await a.send_json({'type':'premium_ready','game':0,'ready':True})
        await self.until(a,'error')
        await a.send_json({'type':'start'})
        state=await self.until(a,'state','answer')
        self.assertFalse(state['premium'] or state['premium_preview'])
        await self.until(b,'state','answer')
        await a.send_json({'type':'answer','value':1})
        await self.until(a,'state','guess')
        guess=await self.until(b,'state','guess')
        self.assertNotIn('secret',guess)
        await b.send_json({'type':'guess','value':1})
        ra=await self.until(a,'state','reveal');rb=await self.until(b,'state','reveal')
        self.assertTrue(ra['result']['correct'] and rb['result']['correct'])
        await a.send_json({'type':'leave'});await self.until(a,'left')
        await b.send_json({'type':'leave'});await self.until(b,'left')
        await a.close();await b.close()
        self.assertFalse(self.app[ROOMS])
