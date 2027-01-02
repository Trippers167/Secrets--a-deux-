/* Original synthesized music and game cues, no external recordings. */
'use strict';
(() => {
 const KEY='sad-v2-settings-v1',defaults={music:true,effects:true,mute:false,vibration:false,motion:false,musicVolume:28,effectVolume:65},$=id=>document.getElementById(id);
 let saved={};try{saved=JSON.parse(localStorage.getItem(KEY)||'{}')||{}}catch(_){}
 const prefs={...defaults};
 for(const k of Object.keys(defaults)){if(typeof defaults[k]==='boolean'&&typeof saved[k]==='boolean')prefs[k]=saved[k];if(typeof defaults[k]==='number'&&Number.isFinite(saved[k]))prefs[k]=Math.max(0,Math.min(100,saved[k]))}
 let ctx,musicBus,effectBus,loop=null,nextBar=0,bar=0,previous=null,previewPending=false,language=document.documentElement.lang||"fr";
 const nodes=new Set(),beat=60/84;
 const score=[
 [38,[53,57,60,64],[[.5,69,.8],[2,65,.9],[3.25,64,.55]]],
 [43,[53,57,62,65],[[0,67,.85],[1.5,62,.5],[2.5,65,1.15]]],
 [46,[53,57,60,65],[[.75,72,.85],[2.25,69,.65],[3.25,65,.55]]],
 [41,[55,60,64,67],[[0,64,1.2],[2,67,.8],[3.25,69,.5]]],
 [40,[53,57,62,64],[[.5,65,.65],[1.75,71,.7],[3,69,.65]]],
 [45,[55,61,64,69],[[0,67,.7],[1.25,64,.7],[2.75,61,.8]]],
 [46,[53,57,60,64],[[.5,69,.7],[1.5,72,.5],[2.5,70,.95]]],
 [45,[55,58,64,69],[[0,65,.95],[1.75,64,.7],[3,62,.85]]]];
 function tone(bus,midi,when,length,level,wave='sine',attack=.025,release=.18,cutoff=1900){
  if(!ctx||ctx.state!=='running')return;
  const o=ctx.createOscillator(),g=ctx.createGain(),f=ctx.createBiquadFilter(),end=when+length+release;
  o.type=wave;o.frequency.value=440*2**((midi-69)/12);f.type='lowpass';f.frequency.value=cutoff;
  g.gain.setValueAtTime(.0001,when);g.gain.exponentialRampToValueAtTime(level,when+attack);
  g.gain.exponentialRampToValueAtTime(level*.36,Math.max(when+attack+.005,when+length));g.gain.exponentialRampToValueAtTime(.0001,end);
  o.connect(f);f.connect(g);g.connect(bus);if(bus===musicBus)nodes.add(o);
  o.onended=()=>{nodes.delete(o);o.disconnect();f.disconnect();g.disconnect()};o.start(when);o.stop(end+.01);
 }
 function scheduleBar(i,time){const [bass,chord,mel]=score[i%score.length];for(const n of chord)tone(musicBus,n,time,beat*3.65,.026,'sine',.2,.4,1000);for(const n of [0,2.5])tone(musicBus,bass,time+n*beat,beat*.8,.073,'sine',.04,.16,600);for(const [n,step] of [[0,0],[1,2],[2,1],[3,3]])tone(musicBus,chord[step]+12,time+n*beat+.06,beat*.23,.025,'triangle',.013,.24,1700);for(const [n,p,len] of mel)tone(musicBus,p,time+n*beat,len*beat,.052,'sine',.035,.24,1700)}
 function stopMusic(){if(loop!==null){clearInterval(loop);loop=null}for(const n of nodes)try{n.stop()}catch(_){}nodes.clear()}
 function tick(){if(!ctx||ctx.state!=='running')return;if(nextBar<ctx.currentTime-.05)nextBar=ctx.currentTime+.08;if(nextBar<ctx.currentTime+.2){scheduleBar(bar++,nextBar);nextBar+=beat*4}}
 // A touch pointerdown is NOT a trusted activation on mobile Chromium.
 // Never let a pending resume from an earlier event block the next tap.
 const statusText={
  fr:{waiting:"Touche l’écran pour activer le son.",running:"Son activé. Tu peux régler le volume ici.",muted:"Tous les sons sont coupés.",unavailable:"Le navigateur ne prend pas en charge le son."},
  en:{waiting:"Tap the screen to enable audio.",running:"Audio is active. Adjust the volume here.",muted:"All sounds are muted.",unavailable:"This browser does not support audio."},
  es:{waiting:"Toca la pantalla para activar el sonido.",running:"Sonido activado. Ajusta el volumen aquí.",muted:"Todos los sonidos están silenciados.",unavailable:"Este navegador no admite sonido."}
 };
 function audioStatus(){
  const status=$('musicStatus'),Audio=window.AudioContext||window.webkitAudioContext;
  const state=!Audio?'unavailable':prefs.mute||(!prefs.music&&!prefs.effects)?'muted':ctx?.state==='running'?'running':'waiting';
  status.dataset.audioState=ctx?.state||'waiting';
  status.textContent=(statusText[language]||statusText.fr)[state];
 }
 function setLanguage(lang){language=lang;audioStatus()}
 function updateAudio(){
  audioStatus();if(!ctx)return;
  const now=ctx.currentTime,muted=prefs.mute||document.hidden;
  musicBus.gain.setTargetAtTime(!muted&&prefs.music?prefs.musicVolume/100*1.6:0,now,.04);
  effectBus.gain.setTargetAtTime(!muted&&prefs.effects?prefs.effectVolume/100:0,now,.025);
  if(!muted&&prefs.music&&prefs.musicVolume>0&&ctx.state==='running'){
   if(loop===null){nextBar=now+.06;tick();loop=setInterval(tick,120)}
  }else stopMusic();
  if(ctx.state==='running'&&previewPending){previewPending=false;cue('correct')}
 }
 function unlock(){
  if(prefs.mute||(!prefs.music&&!prefs.effects)||document.hidden){audioStatus();return}
  try{
   const Audio=window.AudioContext||window.webkitAudioContext;if(!Audio){audioStatus();return}
   // Discard attempts without a user gesture instead of queueing a resume forever.
   if(ctx?.state!=='running'&&navigator.userActivation&&!navigator.userActivation.isActive){audioStatus();return}
   if(!ctx||ctx.state==='closed'){
    ctx=new Audio();musicBus=ctx.createGain();effectBus=ctx.createGain();
    const comp=ctx.createDynamicsCompressor();comp.threshold.value=-16;comp.knee.value=16;comp.ratio.value=5;
    musicBus.gain.value=effectBus.gain.value=0;musicBus.connect(comp);effectBus.connect(comp);comp.connect(ctx.destination);
    ctx.addEventListener('statechange',updateAudio);
   }
   // Call resume synchronously during the actual trusted event, including touchend/click.
   if(ctx.state!=='running')ctx.resume().then(updateAudio,updateAudio);
   updateAudio();
  }catch(_){audioStatus()}
 }
 const cues={join:[[0,71,.13],[.11,76,.25]],start:[[0,62,.14],[.12,65,.14],[.24,69,.28]],turn:[[0,72,.12],[.11,69,.16]],correct:[[0,69,.12],[.12,74,.15],[.25,77,.24]],wrong:[[0,67,.15],[.16,64,.24]],skip:[[0,64,.1]],finish:[[0,62,.16],[.12,65,.16],[.25,69,.16],[.4,74,.35]]};
 function cue(kind){if(prefs.mute||document.hidden)return;if(prefs.effects&&prefs.effectVolume>0&&ctx?.state==='running'){const start=ctx.currentTime+.015;for(const [delay,n,len] of cues[kind]||[])tone(effectBus,n,start+delay,len,.14,'triangle',.009,.13,2600)}if(prefs.vibration&&['correct','finish','join'].includes(kind)&&navigator.vibrate)try{navigator.vibrate(kind==='finish'?[35,55,35]:30)}catch(_){}}
 function onState(s){if(!s)return;const p=previous,online=s.players.filter(x=>x.online).length;previous={room:s.room,game:s.game,round:s.round,phase:s.phase,online};if(!p||p.room!==s.room){if(s.phase==='lobby')cue('join');return}if(s.phase==='lobby'&&online>p.online){cue('join');return}if(p.game===s.game&&p.round===s.round&&p.phase===s.phase)return;if(s.phase==='finished')cue('finish');else if(s.phase==='reveal')cue(s.result?.skipped?'skip':s.result?.correct?'correct':'wrong');else if(s.phase==='answer')cue(s.round===1?'start':'turn');else if(s.phase==='guess')cue('turn')}
 const controls={music:'musicEnabled',effects:'effectsEnabled',mute:'muteAll',vibration:'vibrationEnabled',motion:'reduceMotion'},sliders={musicVolume:'musicVolume',effectVolume:'effectVolume'};
 function sync(){for(const [k,id] of Object.entries(controls))$(id).checked=prefs[k];for(const [k,id] of Object.entries(sliders)){$(id).value=prefs[k];$(id+'Value').textContent=prefs[k]+' %'}document.documentElement.classList.toggle('reduce-motion',prefs.motion);$('musicVolume').disabled=prefs.mute||!prefs.music;$('effectVolume').disabled=prefs.mute||!prefs.effects;$('soundPreview').disabled=prefs.mute||!prefs.effects||prefs.effectVolume===0}
 function changed(){if(prefs.mute||!prefs.effects||!prefs.effectVolume)previewPending=false;try{localStorage.setItem(KEY,JSON.stringify(prefs))}catch(_){}sync();updateAudio();unlock()}
 function init(){for(const [k,id] of Object.entries(controls))$(id).addEventListener('change',e=>{prefs[k]=e.target.checked;changed()});for(const [k,id] of Object.entries(sliders))$(id).addEventListener('input',e=>{prefs[k]=+e.target.value;changed()});$('soundPreview').onclick=()=>{previewPending=true;unlock()};$('resetSettings').onclick=()=>{Object.assign(prefs,defaults);changed()};const panel=$('settingsDialog');for(const id of ['settingsHome','settingsGame'])$(id).onclick=()=>{if(!panel.open)panel.showModal()};$('closeSettings').onclick=()=>panel.close();document.addEventListener('visibilitychange',()=>{if(document.hidden)previewPending=false;updateAudio()});document.addEventListener('pointerup',unlock,{passive:true});document.addEventListener('touchend',unlock,{passive:true});document.addEventListener('click',unlock);document.addEventListener('keydown',unlock);sync();audioStatus()}
 window.GameAudio={init,onState,setLanguage};
})();