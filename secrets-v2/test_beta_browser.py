"""Public beta mobile UI smoke test on actual Chromium."""
import os, socket, subprocess, sys, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parent
with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
url=f'http://127.0.0.1:{port}'
env={**os.environ,'PORT':str(port),'APP_ENV':'beta','PREMIUM_PREVIEW':'0'}
server=subprocess.Popen([sys.executable,str(ROOT/'server.py')],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
try:
    for _ in range(70):
        try:
            with urllib.request.urlopen(url+'/health',timeout=1):break
        except OSError:time.sleep(.1)
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True,**({"executable_path":os.environ["CHROMIUM_PATH"]} if os.getenv("CHROMIUM_PATH") else {}))
        errors=[]
        a=browser.new_context(viewport={'width':390,'height':844},is_mobile=True,has_touch=True).new_page()
        b=browser.new_context(viewport={'width':393,'height':851},is_mobile=True,has_touch=True).new_page()
        for page in (a,b):
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto(url+'?src=tiktok' if page is a and os.getenv("BETA_GROWTH_METRICS")=="1" else url)
            expect(page.locator('#connection')).to_contain_text('Connecté',timeout=10000)
            assert page.locator('#walletOpenHome').count()==0
            assert page.locator('#premiumPanel').count()==0
            expect(page.get_by_text('Confidentialité et règles du jeu',exact=True)).to_be_visible()
        a.locator('#name').fill('Bêta A');a.locator('#adult').check();a.locator('#enterBtn').tap()
        expect(a.locator('#lobbyTitle')).to_have_text('Juste vous deux')
        code=a.locator('#roomCodeOut').input_value();assert len(code)==11
        if os.getenv('BETA_GROWTH_METRICS')=='1':
            assert '?src=invite#room=' in a.locator('#invite').input_value()
        b.locator('#name').fill('Bêta B');b.locator('#adult').check();b.locator('#joinCode').fill(code);b.locator('#joinBtn').tap()
        expect(a.locator('#duoPrivateStatus')).to_contain_text('2 / 2')
        a.locator('#start').tap()
        expect(a.locator('#question')).to_be_visible()
        expect(b.locator('#question')).to_be_visible()
        assert a.locator('#question').inner_text()==b.locator('#question').inner_text()
        a.locator('#options button').first.tap();a.locator('#submit').tap()
        expect(b.locator('#submit')).to_be_visible()
        b.locator('#options button').first.tap();b.locator('#submit').tap()
        expect(a.locator('#result')).not_to_be_empty()
        assert not errors,errors
        browser.close()
finally:
    server.terminate();server.wait(timeout=10)
