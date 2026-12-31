'use strict';
const $=id=>document.getElementById(id), KEY='sad-v2-session';
const roomFromLink=new URLSearchParams(location.hash.slice(1)).get('room');
let session=null; try{session=JSON.parse(sessionStorage.getItem(KEY)||'null');}catch(_){}
if(roomFromLink&&session?.room!==roomFromLink)session=null;
let ws,state,selected=null,revision='',retry=500,stopped=false;
const connection=$('connection'), error=$('error');
function warn(text){error.textContent=text||'';error.hidden=!text;}
function send(obj){if(!ws||ws.readyState!==WebSocket.OPEN){warn('Attends le retour de la connexion.');return false;} ws.send(JSON.stringify(obj));return true;}
function connect(){ if(stopped)return;connection.textContent='Connexion au serveur…';
 ws=new WebSocket(`${location.protocol==='https:'?'wss:':'ws:'}//${location.host}/ws`);
 ws.onopen=()=>{retry=500;connection.textContent='🟢 Connecté au serveur';$('enterBtn').disabled=false;if(session)send({type:'resume',...session});};
 ws.onmessage=e=>{let m;try{m=JSON.parse(e.data)}catch(_){return;}
  if(m.type==='error'){warn(m.message);$('enterBtn').disabled=false;if(m.message.startsWith('Session expirée')||m.message.startsWith('Partie introuvable')){session=null;sessionStorage.removeItem(KEY);state=null;$('game').hidden=true;$('home').hidden=false;}return;}
  if(m.type==='left'){finishLeave();return;}
  if(m.type==='session'){session={room:m.room,player:m.player,token:m.token};sessionStorage.setItem(KEY,JSON.stringify(session));}
  if(m.type==='state'){warn('');state=m;render();}
 };
 ws.onclose=()=>{if(stopped)return; connection.textContent='🟠 Connexion interrompue · reconnexion automatique';$('enterBtn').disabled=true;for(const el of ['start','submit','skip','next'])$(el).disabled=true;setTimeout(connect,retry);retry=Math.min(10000,retry*2);};
}
if(roomFromLink){$('modes').hidden=true;$('enterBtn').textContent='Rejoindre la partie';}
$('enter').onsubmit=e=>{e.preventDefault();warn('');$('enterBtn').disabled=true;const obj={name:$('name').value,adult:$('adult').checked};if(roomFromLink)send({type:'join',room:roomFromLink,...obj});else send({type:'create',mode:document.querySelector('input[name=mode]:checked').value,...obj});};
function drawPlayers(){const box=$('players');box.replaceChildren();for(const p of state.players){const tile=document.createElement('div');tile.className='player';const strong=document.createElement('strong');strong.textContent=p.name+(p.id===state.you?' (toi)':'');const small=document.createElement('span');small.textContent=(p.online?'● En ligne':'○ Hors ligne')+' · '+p.score+' pts';if(p.online)small.className='online';tile.append(strong,small);box.append(tile);}}
function name(id){return state.players.find(p=>p.id===id)?.name||'Joueur';}
function render(){if(!state)return;$('home').hidden=true;$('game').hidden=false;$('roomInfo').textContent=state.mode==='couple'?'❤️ Amoureux':'🎉 Entre amis';drawPlayers();
  $('lobby').hidden=state.phase!=='lobby';$('round').hidden=!['answer','guess','reveal'].includes(state.phase);$('finished').hidden=state.phase!=='finished';
  const host=state.host===state.you;
  if(state.phase==='lobby'){$('invite').value=`${location.origin}/#room=${encodeURIComponent(state.room)}`;$('start').hidden=!host;$('start').disabled=state.players.length<2||state.players.some(p=>!p.online)||ws.readyState!==WebSocket.OPEN;$('lobbyHint').textContent=host?'Commence dès que tous les joueurs sont connectés.':'Attends que l’hôte commence.';return;}
  if(state.phase==='finished')return;
  const key=`${state.room}:${state.round}:${state.phase}`;if(key!==revision){selected=null;revision=key;}
  const active=state.phase==='answer'?state.answerer:state.guesser, myTurn=active===state.you;
  $('roundNo').textContent=`Question ${state.round} / ${state.total}`;$('question').textContent=state.question;$('result').textContent='';
  const reve=state.phase==='reveal';$('options').hidden=reve||!myTurn;$('submit').hidden=reve||!myTurn;$('skip').hidden=reve||!myTurn;$('next').hidden=!reve||!host;$('next').disabled=ws.readyState!==WebSocket.OPEN;
  $('instruction').textContent=reve?'La manche est terminée.':state.phase==='answer'?(myTurn?'🤫 Choisis ta réponse. Elle ne sera révélée qu’après la devinette.':`${name(active)} choisit sa réponse…`):(myTurn?'🎯 Devine la réponse secrète !':`${name(active)} essaie de deviner…`);
  if(reve){const r=state.result;$('result').textContent=r.skipped?'Manche passée, aucun point.':`${r.correct?'Bonne réponse ! +10 points':'Pas cette fois.'} Réponse : ${r.answer} · Devinette : ${r.guess}`;return;}
  if(myTurn){const opts=$('options');opts.replaceChildren();state.options.forEach((choice,i)=>{const b=document.createElement('button');b.type='button';b.className='choice'+(selected===i?' selected':'');b.textContent=choice;b.setAttribute('aria-pressed',String(selected===i));b.onclick=()=>{selected=i;render();};opts.append(b);});$('submit').textContent=state.phase==='answer'?'🔒 Confirmer ma réponse':'🎯 Valider ma devinette';$('submit').disabled=selected===null||ws.readyState!==WebSocket.OPEN;$('skip').disabled=ws.readyState!==WebSocket.OPEN;}
}
$('copy').onclick=async()=>{try{await navigator.clipboard.writeText($('invite').value);$('copy').textContent='✓ Lien copié !';}catch(_) {$('invite').focus();$('invite').select();warn('Copie le lien sélectionné.');}};
$('start').onclick=()=>{send({type:'start'});};$('submit').onclick=()=>{if(selected!==null&&send({type:state.phase==='answer'?'answer':'guess',value:selected}))$('submit').disabled=true;};$('skip').onclick=()=>send({type:'skip'});$('next').onclick=()=>send({type:'next'});
function finishLeave(){stopped=true;sessionStorage.removeItem(KEY);if(ws)ws.close();location.href=location.origin+'/';}
function leave(){if(state?.phase==='lobby'&&send({type:'leave'})){setTimeout(finishLeave,1200);}else finishLeave();}
$('leave').onclick=leave;$('again').onclick=leave;$('enterBtn').disabled=true;connect();
