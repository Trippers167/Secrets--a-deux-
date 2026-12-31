"""Optional UI test: python -m pip install playwright; playwright install chromium."""
import os, socket, subprocess, sys, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parent
with socket.socket() as s: s.bind(('127.0.0.1',0)); port=s.getsockname()[1]
url=f'http://127.0.0.1:{port}'
server=subprocess.Popen([sys.executable,str(ROOT/'server.py')],env={**os.environ,'PORT':str(port),'PREMIUM_PREVIEW':'1'},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
try:
    for _ in range(50):
        try:
            with urllib.request.urlopen(url+'/health',timeout=1): pass
            break
        except OSError: time.sleep(.1)
    with sync_playwright() as p:
        executable=os.environ.get('CHROMIUM_PATH')
        browser=p.chromium.launch(headless=True,**({'executable_path':executable} if executable else {}))
        c1=browser.new_context(viewport={'width':390,'height':844},is_mobile=True,has_touch=True);c2=browser.new_context(viewport={'width':360,'height':800},is_mobile=True,has_touch=True)
        a=c1.new_page(); b=c2.new_page(); errors=[]
        for page in (a,b): page.on('pageerror',lambda e:errors.append(str(e)))
        a.goto(url); expect(a.locator('#connection')).to_contain_text('Connecté au serveur');expect(a.locator('#brandLogo')).to_be_visible();expect(a.locator('#circulation')).to_be_visible();assert a.locator('#circulation').evaluate("el=>getComputedStyle(el).pointerEvents")=='none';assert float(a.locator('#circulation').evaluate("el=>getComputedStyle(el).opacity"))<=.36;assert a.locator('#circulation').evaluate("el=>getComputedStyle(el).maskImage")!='none';assert a.locator('.blood-pulse').first.evaluate("el=>getComputedStyle(el).animationName")=='secrets-blood-flow';assert a.locator('#brandLogo').evaluate("el=>getComputedStyle(el).animationName")=='anatomical-heartbeat';assert a.request.get(url+'/heart.webp').ok;assert a.request.get(url+'/heart-icon.png').ok;expect(a.locator('#brandHeart')).to_be_visible();assert a.locator('#brandHeart').evaluate('el=>el.complete && el.naturalWidth>0');expect(a.locator('#home [data-lang]')).to_have_count(0);expect(a.locator('#game [data-lang]')).to_have_count(0);a.locator('#name').fill('Alex');a.locator('#adult').check();a.locator('#enterBtn').click();expect(a.locator('#invite')).to_be_visible();invite=a.locator('#invite').input_value()
        b.goto(invite);expect(b.locator('#enterBtn')).to_have_text('Rejoindre la partie');b.locator('#name').fill('Sam');b.locator('#adult').check();b.locator('#enterBtn').click();expect(b.locator('#players')).to_contain_text('Alex');expect(a.locator('#players')).to_contain_text('Sam')
        a.locator('#start').click();expect(a.locator('#instruction')).to_contain_text('Réponds en secret');a.locator('#options button').nth(1).click();a.locator('#submit').click();expect(b.locator('#instruction')).to_contain_text('Devine sa réponse');expect(b.locator('.game-circulation-heart')).to_be_visible()
        # The anatomy atlas does not interrupt multiplayer.
        b.locator('#heartGameButton').click();expect(b.locator('#heartAtlas')).to_be_visible();b.locator('#heartAtlasClose').click();expect(b.locator('#instruction')).to_contain_text('Devine sa réponse')
        # Real client reconnect after reload in independent browser context.
        b.reload();expect(b.locator('#instruction')).to_contain_text('Devine sa réponse');b.locator('#options button').nth(1).click();b.locator('#submit').click();expect(a.locator('#result')).to_contain_text('+10 points');expect(b.locator('#result')).to_contain_text('+10 points');expect(a.locator('#players')).to_contain_text('10 pts');a.locator('#next').click();expect(b.locator('#instruction')).to_contain_text('Réponds en secret')
        # Play the remaining turns by using the skip option, then verify card/rematch.
        for i in range(2,9):
            asker=b if i%2==0 else a
            expect(asker.locator('#skip')).to_be_visible();asker.locator('#skip').click()
            expect(a.locator('#next')).to_be_visible();a.locator('#next').click()
        expect(a.locator('#finished')).to_be_visible();expect(b.locator('#finished')).to_be_visible()
        expect(a.locator('#complicityScore')).to_have_text('100 %')
        expect(a.locator('#correctCount')).to_contain_text('1 / 1')
        expect(b.locator('#skipCount')).to_contain_text('7')
        expect(a.locator('#ranking')).to_contain_text('Sam')
        # Download card: browser-native PNG, no player names or invitation token as text.
        a.wait_for_timeout(500)
        with a.expect_download() as d:
            a.locator('#downloadResult').click()
        assert d.value.suggested_filename.endswith('.png')
        assert Path(d.value.path()).read_bytes().startswith(b'\x89PNG')
        a.locator('#rematch').click();expect(a.locator('#rematchStatus')).to_contain_text('1 / 2')
        b.locator('#rematch').click();expect(a.locator('#roundNo')).to_contain_text('1 / 8')
        expect(b.locator('#instruction')).to_contain_text('Réponds en secret')
        expect(a.locator('#players')).not_to_contain_text('10 pts')
        # Fresh contexts: open the same home address independently, without sharing a URL.
        c3=browser.new_context(viewport={'width':390,'height':844},is_mobile=True,has_touch=True)
        c4=browser.new_context(viewport={'width':360,'height':800},is_mobile=True,has_touch=True)
        host=c3.new_page(); guest=c4.new_page()
        for page in (host,guest):
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto(url); expect(page.locator('#connection')).to_contain_text('Connecté au serveur')
            page.locator('#adult').check()
        host.locator('#name').fill('Camille');host.locator('#modes label').nth(1).click();host.locator('#enterBtn').click()
        expect(host.locator('#roomCodeOut')).to_be_visible()
        code=host.locator('#roomCodeOut').input_value()
        guest.locator('#name').fill('Morgan');guest.locator('#joinCode').fill('INVALID')
        guest.locator('#joinBtn').click();expect(guest.locator('#error')).to_contain_text('10 lettres')
        guest.locator('#joinCode').fill(code.lower());guest.locator('#joinBtn').click()
        expect(guest.locator('#players')).to_contain_text('Camille')
        expect(host.locator('#players')).to_contain_text('Morgan')
        expect(host.locator('#premiumReady')).to_be_visible()
        host.locator('#premiumVariant').select_option('women')
        expect(guest.locator('#premiumVariant')).to_have_value('women')
        expect(guest.locator('#premiumVariant')).to_be_disabled()
        host.locator('#premiumReady').click()
        expect(guest.locator('#premiumStatus')).to_contain_text('1 / 2')
        expect(guest.locator('#lobby')).to_be_visible()
        guest.locator('#premiumReady').click()
        expect(host.locator('#roomInfo')).to_contain_text('Premium')
        expect(guest.locator('#instruction')).to_contain_text('choisit sa réponse')
        expect(guest.locator('#premiumPanel')).not_to_be_visible()
        # Settings inside the game: audio unlock, separate controls and saved preferences.
        host.bring_to_front()
        host.locator('#settingsGame').click()
        expect(host.locator('#settingsDialog')).to_be_visible()
        expect(host.locator('#musicStatus')).to_have_attribute('data-audio-state','running')
        host.locator('#musicEnabled').uncheck()
        expect(host.locator('#musicVolume')).to_be_disabled()
        host.locator('#effectVolume').fill('35')
        expect(host.locator('#effectVolumeValue')).to_have_text('35 %')
        host.locator('#muteAll').check()
        expect(host.locator('#soundPreview')).to_be_disabled()
        host.locator('#reduceMotion').check()
        expect(host.locator('html')).to_have_class('reduce-motion');expect(host.locator('.vessel-flow')).not_to_be_visible()
        host.locator('#closeSettings').click()
        host.reload()
        expect(host.locator('#settingsGame')).to_be_visible()
        host.locator('#settingsGame').click()
        expect(host.locator('#muteAll')).to_be_checked()
        expect(host.locator('#musicEnabled')).not_to_be_checked()
        expect(host.locator('#effectVolume')).to_have_value('35')
        host.locator('#resetSettings').click()
        expect(host.locator('#muteAll')).not_to_be_checked()
        expect(host.locator('#musicEnabled')).to_be_checked()
        expect(host.locator('#effectVolume')).to_have_value('65')
        host.locator('#settingsDialog [data-lang=en]').click()
        expect(host.locator('#settingsTitle')).to_have_text('Settings')
        host.locator('#settingsDialog [data-lang=fr]').click()
        host.locator('#soundPreview').click()
        host.locator('#anatomyOpen').click()
        expect(host.locator('#anatomyDialog')).to_be_visible()
        expect(host.locator('#anatomyCount')).to_contain_text('165')
        expect(host.locator('#anatomyMap .anatomy-path')).to_have_count(165)
        host.locator('#circuitFilter').select_option('pulmonary')
        expect(host.locator('#anatomyDetail')).to_contain_text('quatre veines pulmonaires')
        host.locator('#vesselSelect').select_option('r_pulmonary_artery')
        expect(host.locator('#anatomyDetail')).to_contain_text('Artère pulmonaire droite')
        expect(host.locator('#anatomyMap .anatomy-selected')).to_be_visible()
        host.locator('#circuitFilter').select_option('coronary')
        expect(host.locator('#anatomyDetail')).to_contain_text('sinus coronaire')
        host.locator('#heartFromAnatomy').click()
        expect(host.locator('#heartAtlas')).to_be_visible()
        expect(host.locator('#heartDiagram [data-part]')).to_have_count(25)
        host.locator('#heartPartSelect').select_option('mitral')
        expect(host.locator('#heartPartName')).to_have_text('Valve mitrale')
        expect(host.locator('#heartPartDescription')).to_contain_text('deux feuillets')
        host.locator('#heartFocus').click()
        expect(host.locator('#heartZoomValue')).to_have_text('225 %')
        host.locator('#heartZoomReset').click()
        expect(host.locator('#heartZoomValue')).to_have_text('100 %')
        host.locator('#heartAtlas [data-heart-view=outer]').click()
        expect(host.locator('#heartDiagram [data-part]')).to_have_count(12)
        host.locator('#heartAtlas [data-heart-view=inner]').click()
        host.locator('#heartPartSelect').select_option('mitral')
        host.locator('#heartShowCircuit').click()
        expect(host.locator('#anatomyDialog')).to_be_visible()
        expect(host.locator('#circuitFilter')).to_have_value('heart')
        expect(host.locator('#anatomyDetail')).to_contain_text('Valve mitrale')
        host.locator('#anatomyClose').click()
        expect(host.locator('#settingsDialog')).to_be_visible()
        host.locator('#closeSettings').click()
        assert host.request.get(url+'/heart-cutaway.svg').ok
        assert not errors,errors
        assert a.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
        assert b.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
        print('OK: two separate mobile-sized browser contexts, invitation, private answer, guess, reconnect, score and rotation')
        browser.close()
finally:
    server.terminate();server.wait(timeout=10)
