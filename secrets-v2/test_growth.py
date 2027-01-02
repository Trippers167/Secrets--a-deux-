import os
import json
import unittest
from unittest.mock import patch
from aiohttp.test_utils import TestServer, TestClient
from growth_metrics import GrowthMetrics, source
from growth_report import summarize
from server import make_app, GROWTH, ROOMS


class MetricsTests(unittest.TestCase):
    def test_privacy_and_report_dedup(self):
        logs=[]; m=GrowthMetrics(logs.append)
        for untrusted in ('my@email.example', {}, ['secret'], None):
            self.assertEqual(source(untrusted),'other')
            m.record('page_request',untrusted)
        m.record('evil event','tiktok');m.record('room_created','tiktok',9999)
        m.record('room_created','tiktok'); m.flush(); m.flush()
        self.assertEqual(len(logs),1)
        self.assertNotIn('@email',logs[0]);self.assertNotIn('secret',logs[0]);self.assertNotIn('evil',logs[0])
        counts=summarize(logs*2)
        self.assertEqual(sum(counts.values()),5)


class GrowthBetaTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        with patch.dict(os.environ,{'APP_ENV':'beta','PREMIUM_PREVIEW':'0','BETA_GROWTH_METRICS':'1'}):
            self.app=make_app()
        self.logs=[];self.app[GROWTH].emit=self.logs.append
        self.client=TestClient(TestServer(self.app));await self.client.start_server()
        self.origin=str(self.client.make_url('/')).rstrip('/')
    async def asyncTearDown(self): await self.client.close()
    async def until(self,ws,kind,phase=None):
        for _ in range(30):
            m=await ws.receive_json(timeout=3)
            if m['type']==kind and (phase is None or m.get('phase')==phase): return m
        self.fail('message missing')
    async def test_flag_disabled_on_ordinary_beta(self):
        with patch.dict(os.environ,{'APP_ENV':'beta','PREMIUM_PREVIEW':'0','BETA_GROWTH_METRICS':'0'}):
            off=make_app();self.assertNotIn(GROWTH,off)
    async def test_no_public_endpoint(self):
        p=await self.client.get('/?src=tiktok');body=await p.text();self.assertIn('data-growth="on"',body)
        self.assertIn('property="og:image"',body);self.assertIn('rel="canonical"',body)
        self.assertEqual((await self.client.get('/beta-social.jpg')).status,200)
        policy=await self.client.get('/confidentialite');self.assertIn('Mesure anonyme',await policy.text())
        self.assertEqual((await self.client.get('/metrics')).status,404)
    async def test_real_game_funnel(self):
        await self.client.get('/?src=tiktok')
        a=await self.client.ws_connect('/ws',headers={'Origin':self.origin})
        b=await self.client.ws_connect('/ws',headers={'Origin':self.origin})
        await a.send_json({'type':'create','name':'PrivateNickname','mode':'couple','adult':False,'campaign':'tiktok'})
        await self.until(a,'error')
        await a.send_json({'type':'create','name':'PrivateNickname','mode':'couple','adult':True,'format':'circle','campaign':'tiktok'})
        sa=await self.until(a,'session');await self.until(a,'state','lobby')
        await b.send_json({'type':'join','room':sa['room'],'name':'SecretGuest','adult':True,'campaign':'invite'})
        await self.until(b,'session');await self.until(b,'state','lobby');await self.until(a,'state','lobby')
        await a.send_json({'type':'start'});x=await self.until(a,'state','answer');await self.until(b,'state','answer')
        for _ in range(2):
            pair=(self.app[ROOMS][sa['room']]['round_pair']); owner=a if pair[0]==sa['player'] else b
            guesser=b if owner is a else a
            await owner.send_json({'type':'answer','value':'PrivateAnswer'})
            await self.until(a,'state','guess');await self.until(b,'state','guess')
            await guesser.send_json({'type':'guess','value':1})
            await self.until(a,'state','reveal');await self.until(b,'state','reveal')
            await a.send_json({'type':'next'})
            phase='answer' if _==0 else 'finished'
            await self.until(a,'state',phase);await self.until(b,'state',phase)
        self.app[GROWTH].flush();raw='\n'.join(self.logs)
        for value in ('PrivateNickname','PrivateAnswer','SecretGuest',sa['room'],sa['token']): self.assertNotIn(value,raw)
        counts={ (channel,event):n for (_,channel,event),n in summarize(self.logs).items()}
        self.assertEqual(counts,{('tiktok','page_request'):1,('tiktok','room_created'):1,('invite','player_joined'):1,('tiktok','match_started'):1,('tiktok','player_seats_started'):2,('tiktok','match_completed'):1})
        await a.close();await b.close()
