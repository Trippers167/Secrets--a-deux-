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
        browser=p.chromium.launch(headless=True,args=['--autoplay-policy=user-gesture-required'],**({'executable_path':executable} if executable else {}))
        # Real touch activation and actual samples at the final Web Audio output.
        # A running context alone would not detect a silent or disconnected bus.
        audio_context=browser.new_context(viewport={'width':390,'height':844},is_mobile=True,has_touch=True)
        audio_context.add_init_script("""(() => {
          const connect=AudioNode.prototype.connect;
          AudioNode.prototype.connect=function(dest,...args){
            if(dest instanceof AudioDestinationNode && this instanceof DynamicsCompressorNode){
              const analyser=this.context.createAnalyser();analyser.fftSize=1024;
              connect.call(this,analyser);window.__audioAnalyser=analyser;
            }
            return connect.call(this,dest,...args);
          };
          window.__audioPeak=()=>{const a=window.__audioAnalyser;if(!a)return 0;
            const b=new Float32Array(a.fftSize);a.getFloatTimeDomainData(b);
            return Math.max(...b.map(Math.abs));};
        })()""")
        def wait_peak(page,threshold):
            deadline=time.monotonic()+4
            while time.monotonic()<deadline:
                if page.evaluate('window.__audioPeak()')>threshold:return
                page.wait_for_timeout(45)
            raise AssertionError('No audible signal at output')
        mobile=audio_context.new_page();mobile.goto(url)
        assert mobile.evaluate('window.__audioPeak()')==0
        mobile.locator('#settingsHome').tap()
        expect(mobile.locator('#musicStatus')).to_have_attribute('data-audio-state','running')
        expect(mobile.locator('#musicStatus')).to_contain_text('Son activé')
        wait_peak(mobile,0.002)
        mobile.locator('#musicEnabled').tap()
        mobile.wait_for_timeout(800)
        assert mobile.evaluate('window.__audioPeak()')<0.001
        mobile.locator('#soundPreview').tap()
        wait_peak(mobile,0.005)
        mobile.wait_for_timeout(800)
        mobile.locator('#closeSettings').tap()
        mobile.locator('#name').fill('Audio test')
        mobile.locator('#adult').check()
        mobile.locator('#enterBtn').tap()
        expect(mobile.locator('#invite')).to_be_visible()
        wait_peak(mobile,0.005)
        mobile.locator('#settingsGame').tap()
        mobile.locator('#muteAll').tap()
        mobile.wait_for_timeout(1000)
        assert mobile.evaluate('window.__audioPeak()')<0.001
        expect(mobile.locator('#soundPreview')).to_be_disabled()
        mobile.locator('#resetSettings').tap()
        wait_peak(mobile,0.002)
        audio_context.close()
        c1=browser.new_context(viewport={'width':390,'height':844},is_mobile=True,has_touch=True);c2=browser.new_context(viewport={'width':360,'height':800},is_mobile=True,has_touch=True)
        a=c1.new_page(); b=c2.new_page(); errors=[]
        for page in (a,b): page.on('pageerror',lambda e:errors.append(str(e)))
        a.goto(url); expect(a.locator('#connection')).to_contain_text('Connecté au serveur');expect(a.locator('#brandLogo')).to_be_visible();expect(a.locator('#circulation')).to_be_visible();assert a.locator('#circulation').evaluate("el=>getComputedStyle(el).pointerEvents")=='none';assert float(a.locator('#circulation').evaluate("el=>getComputedStyle(el).opacity"))<=.36;assert a.locator('#circulation').evaluate("el=>getComputedStyle(el).maskImage")!='none';assert a.locator('.blood-pulse').first.evaluate("el=>getComputedStyle(el).animationName")=='secrets-blood-flow';assert a.locator('#brandLogo').evaluate("el=>getComputedStyle(el).animationName")=='anatomical-heartbeat';assert a.request.get(url+'/heart.webp').ok;assert a.request.get(url+'/heart-icon.png').ok;expect(a.locator('#brandHeart')).to_be_visible();assert a.locator('#brandHeart').evaluate('el=>el.complete && el.naturalWidth>0');expect(a.locator('#home [data-lang]')).to_have_count(0);expect(a.locator('#game [data-lang]')).to_have_count(0);a.locator('#name').fill('Alex');a.locator('#adult').check();a.locator('#enterBtn').click();expect(a.locator('#invite')).to_be_visible();invite=a.locator('#invite').input_value()
        expect(a.locator('#lobbyTitle')).to_have_text('Juste vous deux')
        expect(a.locator('#roundNo')).to_have_text('Votre duo')
        expect(a.locator('#duoPrivateStatus')).to_contain_text('1 / 2')
        expect(a.locator('#inviteShare')).to_contain_text('Inviter mon partenaire')
        expect(a.locator('#formatCircleOption')).to_contain_text('Duo éclair')
        expect(a.locator('#start')).to_be_disabled()
        b.goto(invite);expect(b.locator('#enterBtn')).to_have_text('Rejoindre la partie');b.locator('#name').fill('Sam');b.locator('#adult').check();b.locator('#enterBtn').click();expect(b.locator('#players')).to_contain_text('Alex');expect(a.locator('#players')).to_contain_text('Sam')
        for page in (a,b):
            expect(page.locator('#duoPrivateStatus')).to_contain_text('2 / 2')
            expect(page.locator('#invite')).not_to_be_visible()
            expect(page.locator('#inviteShare')).not_to_be_visible()
        a.locator('#start').click();expect(a.locator('#instruction')).to_contain_text('Réponds en secret');a.locator('#options button').nth(1).click();a.locator('#submit').click();expect(b.locator('#instruction')).to_contain_text('Devine sa réponse');expect(b.locator('.game-circulation-heart')).to_be_visible()
        # The anatomy atlas does not interrupt multiplayer.
        b.locator('#heartGameButton').click();expect(b.locator('#heartAtlas')).to_be_visible();b.locator('#heartAtlasClose').click();expect(b.locator('#instruction')).to_contain_text('Devine sa réponse')
        # Real client reconnect after reload in independent browser context.
        b.reload();expect(b.locator('#instruction')).to_contain_text('Devine sa réponse')
        # Simulated mobile loss of internet, then recovery without reloading.
        question_before=b.locator('#question').inner_text()
        c2.set_offline(True)
        expect(b.locator('#gameConnection')).to_contain_text('reconnexion automatique')
        expect(a.locator('#roomInfo')).to_contain_text('Ton partenaire est hors ligne',timeout=50000)
        c2.set_offline(False)
        expect(b.locator('#gameConnection')).to_contain_text('Connecté au serveur')
        expect(b.locator('#instruction')).to_contain_text('Devine sa réponse')
        expect(b.locator('#question')).to_have_text(question_before)
        expect(a.locator('#roomInfo')).not_to_contain_text('Ton partenaire est hors ligne')
        b.locator('#options button').nth(1).click();b.locator('#submit').click();expect(a.locator('#result')).to_contain_text('+10 points');expect(b.locator('#result')).to_contain_text('+10 points');expect(a.locator('#players')).to_contain_text('10 pts')
        expect(a.locator('#reactions')).to_be_visible()
        b.locator('[data-reaction="heart"]').click()
        expect(a.locator('[data-reaction="heart"] span')).to_have_text('1')
        expect(b.locator('[data-reaction="heart"]')).to_have_attribute('aria-pressed','true')
        b.locator('[data-reaction="clap"]').click()
        expect(a.locator('[data-reaction="heart"] span')).to_have_text('0')
        expect(a.locator('[data-reaction="clap"] span')).to_have_text('1')
        a.locator('#next').click();expect(a.locator('#reactions')).not_to_be_visible();expect(b.locator('#instruction')).to_contain_text('Réponds en secret')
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
        raw=Path(d.value.path()).read_bytes()
        assert raw.startswith(b'\x89PNG')
        import struct
        assert struct.unpack('>II',raw[16:24])==(1080,1920)
        shared=a.evaluate('sharedText()')
        assert '#challenge=couple&format=classic' in shared and 'Alex' not in shared and 'Sam' not in shared and '#room=' not in shared
        a.locator('#rematch').click();expect(a.locator('#rematchStatus')).to_contain_text('1 / 2')
        b.locator('#rematch').click();expect(a.locator('#roundNo')).to_contain_text('1 / 8')
        expect(b.locator('#instruction')).to_contain_text('Réponds en secret')
        expect(a.locator('#players')).not_to_contain_text('10 pts')
        # An explicit departure closes the private pair; the previous invitation
        # cannot admit someone else, but a fresh duo remains available.
        a.locator('#leave').click()
        expect(b.locator('#lobbyTitle')).to_have_text('Juste vous deux')
        expect(b.locator('#lobbyHint')).to_contain_text('Ce salon privé est fermé')
        expect(b.locator('#invite')).not_to_be_visible()
        expect(b.locator('#newPrivateDuo')).to_be_visible()
        outsider=browser.new_context(viewport={'width':360,'height':800},is_mobile=True,has_touch=True).new_page()
        outsider.goto(invite);expect(outsider.locator('#connection')).to_contain_text('Connecté')
        outsider.locator('#name').fill('Test tiers');outsider.locator('#adult').check();outsider.locator('#enterBtn').click()
        expect(outsider.locator('#error')).to_contain_text('salon privé est fermé')
        outsider.context.close()
        b.locator('#newPrivateDuo').click();expect(b.locator('#home')).to_be_visible()
        challenge=browser.new_context(viewport={'width':360,'height':800},is_mobile=True,has_touch=True).new_page()
        challenge.goto(url+'/#challenge=friends&format=express')
        expect(challenge.locator('#challengeNotice')).to_be_visible()
        expect(challenge.locator('input[name=mode][value=friends]')).to_be_checked()
        challenge.locator('#name').fill('Challenge');challenge.locator('#adult').check()
        challenge.locator('#enterBtn').click()
        expect(challenge.locator('#matchFormat')).to_have_value('express')
        challenge.locator('#matchFormat').select_option('circle')
        expect(challenge.locator('#formatDetail')).to_contain_text('2')
        challenge.locator('#leave').click()
        challenge.context.close()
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
        expect(host.locator('#premiumReady')).to_be_disabled()
        host.locator('#walletOpenGame').click()
        expect(host.locator('#walletDialog')).to_be_visible()
        host.locator('#walletCreate').click()
        expect(host.locator('#walletBalance')).to_have_text('0 coins')
        host.locator('#walletTopups button').filter(has_text='70 coins').click()
        host.locator('#walletConfirm').click()
        expect(host.locator('#walletBalance')).to_have_text('70 coins')
        host.locator('#walletProducts button').filter(has_text='Tous les packs').click()
        host.locator('#walletConfirm').click()
        expect(host.locator('#walletBalance')).to_have_text('0 coins')
        expect(host.locator('#walletProducts button').filter(has_text='Tous les packs')).to_contain_text('Débloqué')
        expect(host.locator('#walletHistory li')).to_have_count(2)
        host.locator('#walletGenerateRecovery').click()
        expect(host.locator('#walletRecoveryCode')).to_have_text(__import__('re').compile(r'^[A-Za-z0-9_-]{43}$'))
        # Do not log or share the test recovery key.
        host.locator('#walletClose').click()
        expect(host.locator('#premiumReady')).to_be_enabled()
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
        # Voluntary exit during a live match returns the other player to an
        # inviteable lobby instead of trapping them behind an offline player.
        host.locator('#leave').click();expect(host.locator('#home')).to_be_visible()
        expect(guest.locator('#lobby')).to_be_visible();expect(guest.locator('#lobbyHint')).to_contain_text('Un joueur a quitté')
        expect(guest.locator('#start')).to_be_visible();expect(guest.locator('#start')).to_be_disabled()
        assert guest.locator('#roomCodeOut').input_value()==code
        host.locator('#name').fill('Camille');host.locator('#adult').check();host.locator('#joinCode').fill(code);host.locator('#joinBtn').click()
        expect(guest.locator('#start')).to_be_enabled();guest.locator('#start').click()
        expect(guest.locator('#round')).to_be_visible();expect(host.locator('#round')).to_be_visible()
        # Five independent mobile sessions. Preserve turn and score when
        # spectators leave, give the host role to a survivor, and skip a turn
        # whose guesser left without disclosing the secret.
        group=[browser.new_context(viewport={'width':360,'height':800},is_mobile=True,has_touch=True).new_page() for _ in range(5)]
        for i,page in enumerate(group):
            page.on('pageerror',lambda e:errors.append(str(e)));page.goto(url);expect(page.locator('#connection')).to_contain_text('Connecté au serveur')
            page.locator('#name').fill('Testeur '+str(i+1));page.locator('#adult').check()
            if i==0:
                page.locator('#modes label').nth(1).click();page.locator('#enterBtn').click();expect(page.locator('#roomCodeOut')).to_be_visible();group_code=page.locator('#roomCodeOut').input_value()
            else:
                page.locator('#joinCode').fill(group_code);page.locator('#joinBtn').click();expect(page.locator('#lobby')).to_be_visible()
        g0,g1,g2,g3,g4=group
        expect(g0.locator('#players')).to_contain_text('Testeur 5');g0.locator('#start').click()
        expect(g0.locator('#instruction')).to_contain_text('Réponds en secret');g0.locator('#options button').nth(0).click();g0.locator('#submit').click()
        expect(g1.locator('#instruction')).to_contain_text('Devine sa réponse');g1.locator('#options button').nth(0).click();g1.locator('#submit').click()
        expect(g0.locator('#result')).to_contain_text('+10 points');g0.locator('#next').click()
        expect(g1.locator('#instruction')).to_contain_text('Réponds en secret');question=g1.locator('#question').inner_text()
        g4.locator('#leave').click();expect(g1.locator('#roomInfo')).to_contain_text('La partie continue');expect(g1.locator('#question')).to_have_text(question)
        expect(g1.locator('#players')).not_to_contain_text('Testeur 5');expect(g1.locator('#players')).to_contain_text('10 pts')
        g0.locator('#leave').click();expect(g1.locator('#players')).not_to_contain_text('Testeur 1');expect(g1.locator('#question')).to_have_text(question)
        g1.locator('#customText').fill('Not shown after exit');g1.locator('#submit').click();expect(g2.locator('#instruction')).to_contain_text('Devine sa réponse')
        g2.locator('#leave').click();expect(g1.locator('#roundNo')).to_contain_text('3 / 8');expect(g3.locator('#roundNo')).to_contain_text('3 / 8');expect(g1.locator('#roomInfo')).to_contain_text('sans révéler')
        expect(g1.locator('#players')).to_contain_text('10 pts');expect(g3.locator('#result')).not_to_contain_text('Not shown after exit')
        expect(g3.locator('#instruction')).to_contain_text('Réponds en secret');g3.locator('#options button').nth(0).click();g3.locator('#submit').click()
        expect(g1.locator('#instruction')).to_contain_text('Devine sa réponse');g1.locator('#options button').nth(0).click();g1.locator('#submit').click()
        expect(g1.locator('#result')).to_contain_text('+10 points');expect(g1.locator('#players')).to_contain_text('20 pts');expect(g1.locator('#next')).to_be_visible()
        assert not errors,errors
        assert a.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
        assert b.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
        print('OK: two separate mobile-sized browser contexts, invitation, private answer, guess, reconnect, score and rotation')
        browser.close()
finally:
    server.terminate();server.wait(timeout=10)
