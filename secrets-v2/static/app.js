'use strict';
const $=id=>document.getElementById(id), KEY='sad-v2-session', HISTORY='sad-v2-seen-v1', PROFILE='sad-v2-profile-v1', LANGUAGE='secrets-a-deux-langue';
const dict={
fr:{intro:'🎯 Devine sa réponse secrète · +10 points',couple:'❤️ Amoureux',coupleSub:'2 joueurs',friends:'🎉 Entre amis',friendsSub:'2 à 12 joueurs',name:'Ton prénom',adult:'J’ai 18 ans ou plus.',daily:'🔥 Défi du jour',dailyNote:'Une question du jour en ouverture de partie.',dailyPlay:'🔥 Jouer le défi du jour',privacy:'Version de test gratuite · réponses non conservées après expiration de la partie.',create:'📱 Connecter mon téléphone',join:'Rejoindre la partie',lobby:'Qui joue avec nous ?',copy:'🔗 Copier le lien',copied:'✓ Lien copié !',start:'Commencer la partie',custom:'✍️ Ou ta propre réponse',change:'🔄 Autre question',skip:'Passer, sans pression',next:'Question suivante',finished:'🏆 Partie terminée',thanks:'Merci d’avoir joué ! Retrouve tes scores ci-dessus.',again:'Nouvelle partie',connecting:'⏳ Connexion au serveur…',online:'🟢 Connecté au serveur',reconnecting:'🟠 Connexion interrompue · reconnexion automatique',host:'Commence dès que tous les joueurs sont connectés.',guest:'Attends que l’hôte commence.',me:' (toi)',on:'En ligne',off:'Hors ligne',question:'Question',ask:'🤫 Réponds en secret',guess:'🎯 Devine sa réponse secrète',waitAsk:' choisit sa réponse…',waitGuess:' essaie de deviner…',confirm:'🔒 Cacher et envoyer',submitGuess:'🎯 Valider ma devinette',revealed:'La manche est terminée.',passed:'Manche passée, aucun point.',correct:'Bonne réponse ! +10 points',wrong:'Pas cette fois.',answer:'Réponse',guessLabel:'Devinette',level:'Niveau',days:'jour(s)',copym:'Copie le lien sélectionné.',wait:'Attends le retour de la connexion.',error:'Action indisponible.',badges:['Première manche','Première bonne réponse','5 bonnes réponses','Première partie terminée','3 parties terminées','Série de 3 jours']},
en:{intro:'🎯 Guess their secret answer · +10 points',couple:'❤️ Couple',coupleSub:'2 players',friends:'🎉 Friends',friendsSub:'2 to 12 players',name:'Your first name',adult:'I am 18 or older.',daily:'🔥 Daily challenge',dailyNote:'Start your game with today’s question.',dailyPlay:'🔥 Play daily challenge',privacy:'Free test version · answers expire with the room.',create:'📱 Connect my phone',join:'Join the game',lobby:'Who is playing?',copy:'🔗 Copy invitation',copied:'✓ Link copied!',start:'Start game',custom:'✍️ Or write your own answer',change:'🔄 Another question',skip:'Skip, no pressure',next:'Next question',finished:'🏆 Game over',thanks:'Thanks for playing! Find your scores above.',again:'New game',connecting:'⏳ Connecting…',online:'🟢 Connected',reconnecting:'🟠 Disconnected · reconnecting automatically',host:'Start when everyone is connected.',guest:'Wait for the host to start.',me:' (you)',on:'Online',off:'Offline',question:'Question',ask:'🤫 Answer in secret',guess:'🎯 Guess their answer',waitAsk:' is choosing an answer…',waitGuess:' is guessing…',confirm:'🔒 Hide and send',submitGuess:'🎯 Submit my guess',revealed:'Round over.',passed:'Round skipped, no points.',correct:'Correct! +10 points',wrong:'Not this time.',answer:'Answer',guessLabel:'Guess',level:'Level',days:'day(s)',copym:'Copy the selected link.',wait:'Wait until connection returns.',error:'Action unavailable.',badges:['First round','First correct answer','5 correct answers','First completed game','3 completed games','3-day streak']},
es:{intro:'🎯 Adivina su respuesta secreta · +10 puntos',couple:'❤️ Pareja',coupleSub:'2 jugadores',friends:'🎉 Amigos',friendsSub:'2 a 12 jugadores',name:'Tu nombre',adult:'Tengo 18 años o más.',daily:'🔥 Reto diario',dailyNote:'Comienza la partida con la pregunta del día.',dailyPlay:'🔥 Jugar el reto diario',privacy:'Versión de prueba gratuita · las respuestas caducan con la sala.',create:'📱 Conectar mi teléfono',join:'Unirse a la partida',lobby:'¿Quién juega?',copy:'🔗 Copiar invitación',copied:'✓ ¡Enlace copiado!',start:'Comenzar partida',custom:'✍️ O escribe tu propia respuesta',change:'🔄 Otra pregunta',skip:'Pasar sin presión',next:'Siguiente pregunta',finished:'🏆 Partida terminada',thanks:'¡Gracias por jugar! Mira tus puntuaciones arriba.',again:'Nueva partida',connecting:'⏳ Conectando…',online:'🟢 Conectado',reconnecting:'🟠 Desconectado · reconexión automática',host:'Comienza cuando todos estén conectados.',guest:'Espera al anfitrión.',me:' (tú)',on:'En línea',off:'Sin conexión',question:'Pregunta',ask:'🤫 Responde en secreto',guess:'🎯 Adivina su respuesta',waitAsk:' está eligiendo una respuesta…',waitGuess:' está adivinando…',confirm:'🔒 Ocultar y enviar',submitGuess:'🎯 Validar mi respuesta',revealed:'Ronda terminada.',passed:'Ronda omitida, sin puntos.',correct:'¡Correcto! +10 puntos',wrong:'Esta vez no.',answer:'Respuesta',guessLabel:'Adivinanza',level:'Nivel',days:'día(s)',copym:'Copia el enlace seleccionado.',wait:'Espera a que vuelva la conexión.',error:'Acción no disponible.',badges:['Primera ronda','Primer acierto','5 aciertos','Primera partida terminada','3 partidas terminadas','Racha de 3 días']}
};
const resultWords={
fr:{inviteShare:'💌 Inviter quelqu’un',inviteText:'Viens jouer avec moi à Secrets à deux ! (18+)',resultTitle:'Votre résultat',complicity:'Score de complicité',scoreNote:'Score du jeu uniquement : bonnes devinettes sur celles jouées, pas une évaluation de votre relation.',ranking:'Classement',shareResult:'Partager mon résultat',downloadResult:'Télécharger la carte',shareNote:'Seul le score global est partagé, pas les réponses ni les noms.',rematch:'🔄 Revanche',cancelReady:'Annuler ma disponibilité',ready:'prêt(s)',noGuess:'Aucune devinette jouée',goodGuesses:'bonnes devinettes',skipped:'manche(s) passée(s)',shareHeadline:'Et vous, combien de réponses allez-vous deviner ?',offlineWait:'Un joueur est hors ligne. Attendez sa reconnexion.',copySuccess:'Résultat copié !',shareFail:'Tu peux télécharger la carte ou copier le résultat.'},
en:{inviteShare:'💌 Invite someone',inviteText:'Come play Secrets à deux with me! (18+)',resultTitle:'Your result',complicity:'Connection score',scoreNote:'Game score only: correct guesses out of guesses made, not a relationship assessment.',ranking:'Ranking',shareResult:'Share my result',downloadResult:'Download result card',shareNote:'Only the overall score is shared, not answers or names.',rematch:'🔄 Rematch',cancelReady:'Cancel my readiness',ready:'ready',noGuess:'No guesses played',goodGuesses:'correct guesses',skipped:'round(s) skipped',shareHeadline:'How many answers can you guess?',offlineWait:'A player is offline. Wait for them to reconnect.',copySuccess:'Result copied!',shareFail:'Download the card or copy your result.'},
es:{inviteShare:'💌 Invitar a alguien',inviteText:'¡Juega Secrets à deux conmigo! (18+)',resultTitle:'Tu resultado',complicity:'Puntuación de complicidad',scoreNote:'Solo puntuación del juego: aciertos de las respuestas jugadas, no una evaluación de la relación.',ranking:'Clasificación',shareResult:'Compartir mi resultado',downloadResult:'Descargar tarjeta',shareNote:'Solo se comparte la puntuación general, no las respuestas ni los nombres.',rematch:'🔄 Revancha',cancelReady:'Cancelar disponibilidad',ready:'listo(s)',noGuess:'No se hicieron intentos',goodGuesses:'aciertos',skipped:'ronda(s) omitida(s)',shareHeadline:'¿Cuántas respuestas puedes adivinar?',offlineWait:'Un jugador está desconectado. Espera su regreso.',copySuccess:'¡Resultado copiado!',shareFail:'Descarga la tarjeta o copia tu resultado.'}};
for(const langKey of Object.keys(resultWords))Object.assign(dict[langKey],resultWords[langKey]);
const premiumWords={
 fr:{premiumTitle:'✦ Pack Premium',premiumDesc:'27 questions supplémentaires plus audacieuses par pack.',premiumPrice:'20 coins par pack · 70 coins tous les packs',premiumHomeNote:'Coins de test uniquement. Aucun paiement réel.',premiumBeta:'BÊTA',premiumVariantLabel:'Pack entre amis',premiumMixed:'Mixte',premiumMen:'Entre hommes',premiumWomen:'Entre femmes',premiumNote:'Pack débloqué pour le salon : tous les joueurs doivent accepter.',premiumNeedsCoins:'Un joueur doit débloquer ce pack avec ses coins de test.',premiumLocked:'Paiement non activé. Pack verrouillé.',premiumConsent:'Chaque joueur choisit librement de participer. Tu peux passer une question.',premiumTry:'Jouer au pack Premium',premiumCancel:'Annuler ma participation Premium',premiumReady:'prêt(s) pour Premium',premiumWait:'Il faut au moins deux joueurs connectés.',premiumRound:'Premium · '},
 en:{premiumTitle:'✦ Premium pack',premiumDesc:'27 extra, bolder questions per pack.',premiumPrice:'20 coins per pack · 70 coins for all packs',premiumHomeNote:'Test coins only. No real payment.',premiumBeta:'BETA',premiumVariantLabel:'Friends pack',premiumMixed:'Mixed group',premiumMen:'Men',premiumWomen:'Women',premiumNote:'Room pack unlocked: every player must consent.',premiumNeedsCoins:'One player must unlock this pack with test coins.',premiumLocked:'Payments are not enabled. Pack locked.',premiumConsent:'Every player chooses freely whether to participate. You can skip any question.',premiumTry:'Play the Premium pack',premiumCancel:'Cancel my Premium participation',premiumReady:'ready for Premium',premiumWait:'At least two connected players are required.',premiumRound:'Premium · '},
 es:{premiumTitle:'✦ Pack Premium',premiumDesc:'27 preguntas adicionales más atrevidas por pack.',premiumPrice:'20 monedas por pack · 70 por todos los packs',premiumHomeNote:'Solo monedas de prueba. Sin pago real.',premiumBeta:'BETA',premiumVariantLabel:'Pack de amigos',premiumMixed:'Grupo mixto',premiumMen:'Entre hombres',premiumWomen:'Entre mujeres',premiumNote:'Pack desbloqueado para la sala: todos deben aceptar.',premiumNeedsCoins:'Un jugador debe desbloquear el pack con monedas de prueba.',premiumLocked:'Pago desactivado. Pack bloqueado.',premiumConsent:'Cada jugador elige libremente participar. Puedes omitir cualquier pregunta.',premiumTry:'Jugar al pack Premium',premiumCancel:'Cancelar mi participación Premium',premiumReady:'listos para Premium',premiumWait:'Se necesitan al menos dos jugadores conectados.',premiumRound:'Premium · '}
};
for(const l of Object.keys(premiumWords))Object.assign(dict[l],premiumWords[l]);
const liveWallet=document.documentElement.dataset.walletMode==='production';
const publicBeta=document.documentElement.dataset.releaseMode==='beta';
if(publicBeta){
 Object.assign(dict.fr,{name:'Ton pseudo',privacy:'Bêta publique gratuite · 18+ · sans compte ni achat. Les réponses expirent avec le salon.',betaPrivacy:'Confidentialité et règles du jeu',betaAnswer:'Ne communique pas de renseignements privés ou identifiants.'});
 Object.assign(dict.en,{name:'Your nickname',privacy:'Free public beta · 18+ · no account or purchase. Answers expire with the room.',betaPrivacy:'Privacy and game rules',betaAnswer:'Do not share private or identifying information.'});
 Object.assign(dict.es,{name:'Tu apodo',privacy:'Beta pública gratuita · 18+ · sin cuenta ni compra. Las respuestas caducan con la sala.',betaPrivacy:'Privacidad y reglas del juego',betaAnswer:'No compartas información privada ni identificativa.'});
}
if(liveWallet){
 Object.assign(dict.fr,{privacy:'Réponses non conservées après expiration de la partie.',premiumHomeNote:'Coins propres au jeu. Prix affichés avant paiement.',premiumBeta:'PREMIUM',premiumNeedsCoins:'Un joueur doit débloquer ce pack avec ses coins.'});
 Object.assign(dict.en,{privacy:'Answers expire with the room.',premiumHomeNote:'In-game coins. Prices shown before payment.',premiumBeta:'PREMIUM',premiumNeedsCoins:'One player must unlock this pack with coins.'});
 Object.assign(dict.es,{privacy:'Las respuestas caducan con la sala.',premiumHomeNote:'Monedas del juego. Precio visible antes del pago.',premiumBeta:'PREMIUM',premiumNeedsCoins:'Un jugador debe desbloquear el pack con monedas.'});
}
const joinWords={
 fr:{create:'Créer une partie',orJoin:'Ou rejoins un salon existant',roomCode:'Code du salon',copyCode:'Copier le code',codeCopied:'Code copié !',codeHelp:'Transmets ce code aux joueurs que tu invites.',badCode:'Entre le code du salon (10 lettres ou chiffres).'},
 en:{create:'Create a game',orJoin:'Or join an existing game',roomCode:'Room code',copyCode:'Copy code',codeCopied:'Code copied!',codeHelp:'Share this code with the players you invite.',badCode:'Enter the 10-character room code.'},
 es:{create:'Crear una partida',orJoin:'O únete a una sala existente',roomCode:'Código de sala',copyCode:'Copiar código',codeCopied:'¡Código copiado!',codeHelp:'Comparte este código con los jugadores que invites.',badCode:'Introduce el código de sala de 10 caracteres.'}};
for(const k of Object.keys(joinWords))Object.assign(dict[k],joinWords[k]);
Object.assign(dict.fr,{offlineGrace:'Un joueur est hors ligne. Reconnexion en cours. Si au moins deux joueurs restent connectés, la partie reprend automatiquement après le délai de 30 s.',interrupted:'Un joueur a quitté. Le salon est prêt pour une nouvelle partie.',departureContinued:'Un joueur a quitté. La partie continue.',departureSkipped:'Un joueur a quitté. La manche a été passée sans révéler sa réponse.',departureFree:'Le pack Premium n’est plus disponible. La partie continue gratuitement.'});
Object.assign(dict.en,{offlineGrace:'A player is offline. Reconnecting. If at least two players remain online, play resumes automatically after the 30-second grace period.',interrupted:'A player left. The room is ready for a new game.',departureContinued:'A player left. The game continues.',departureSkipped:'A player left. The round was skipped without revealing their answer.',departureFree:'The Premium pack is no longer available. The game continues for free.'});
Object.assign(dict.es,{offlineGrace:'Un jugador está sin conexión. Reconectando. Si quedan al menos dos jugadores conectados, la partida continúa automáticamente tras 30 segundos.',interrupted:'Un jugador salió. La sala está lista para una nueva partida.',departureContinued:'Un jugador salió. La partida continúa.',departureSkipped:'Un jugador salió. Se omitió la ronda sin revelar su respuesta.',departureFree:'El pack Premium ya no está disponible. La partida continúa gratis.'});
const settingsWords={
fr:{settingsOpen:'⚙ Paramètres',settingsTitle:'Paramètres',settingsNote:'Tes réglages sont enregistrés sur cet appareil.',muteAll:'Couper tous les sons',musicEnabled:"Musique d’ambiance",musicVolume:'Volume musique',effectsEnabled:'Effets sonores du jeu',effectVolume:'Volume effets',soundPreview:'Écouter un effet',musicStatus:'La musique démarre après ton premier toucher ou clic.',vibration:'Vibrations (si compatibles)',reduceMotion:'Réduire les animations',settingsLanguage:'Langue',resetSettings:'Réglages par défaut'},
en:{settingsOpen:'⚙ Settings',settingsTitle:'Settings',settingsNote:'Your settings are saved on this device.',muteAll:'Mute all audio',musicEnabled:'Background music',musicVolume:'Music volume',effectsEnabled:'Game sound effects',effectVolume:'Effects volume',soundPreview:'Preview a sound',musicStatus:'Music starts after your first tap or click.',vibration:'Vibration (if supported)',reduceMotion:'Reduce motion',settingsLanguage:'Language',resetSettings:'Restore defaults'},
es:{settingsOpen:'⚙ Ajustes',settingsTitle:'Ajustes',settingsNote:'Tus ajustes se guardan en este dispositivo.',muteAll:'Silenciar todos los sonidos',musicEnabled:'Música de ambiente',musicVolume:'Volumen de música',effectsEnabled:'Efectos sonoros',effectVolume:'Volumen de efectos',soundPreview:'Escuchar un efecto',musicStatus:'La música empieza después de tu primer toque o clic.',vibration:'Vibración (si es compatible)',reduceMotion:'Reducir animaciones',settingsLanguage:'Idioma',resetSettings:'Restaurar ajustes'}};
for(const k of Object.keys(settingsWords))Object.assign(dict[k],settingsWords[k]);
const socialWords={
fr:{matchFormat:'Format de la partie',formatClassic:'Classique · 8 manches',formatExpress:'Express · 4 manches minimum',formatCircle:'Tour de table · 1 manche par joueur',planned:'manches prévues',challengeNotice:'Défi reçu ! Crée ta propre partie et invite tes amis.',reactTitle:'Réagis à la révélation',reactNote:'Facultatif · une réaction par joueur, sans effet sur le score.',reactionHeart:'Cœur',reactionLaugh:'Rire',reactionWow:'Surprise',reactionClap:'Applaudir',downloadResult:'Télécharger la story',shareHeadline:'À toi de relever le défi !'},
en:{matchFormat:'Game format',formatClassic:'Classic · 8 rounds',formatExpress:'Quick · at least 4 rounds',formatCircle:'Round table · 1 round per player',planned:'rounds planned',challengeNotice:'Challenge received! Create your own game and invite friends.',reactTitle:'React to the reveal',reactNote:'Optional · one reaction per player, no effect on score.',reactionHeart:'Heart',reactionLaugh:'Laugh',reactionWow:'Surprise',reactionClap:'Applause',downloadResult:'Download story',shareHeadline:'Your turn to take the challenge!'},
es:{matchFormat:'Formato de juego',formatClassic:'Clásico · 8 rondas',formatExpress:'Rápido · al menos 4 rondas',formatCircle:'Ronda de mesa · 1 ronda por jugador',planned:'rondas previstas',challengeNotice:'¡Reto recibido! Crea tu partida e invita a tus amigos.',reactTitle:'Reacciona a la revelación',reactNote:'Opcional · una reacción por jugador, sin efecto en el marcador.',reactionHeart:'Corazón',reactionLaugh:'Risa',reactionWow:'Sorpresa',reactionClap:'Aplauso',downloadResult:'Descargar historia',shareHeadline:'¡Te toca aceptar el reto!'}};
for(const k of Object.keys(socialWords))Object.assign(dict[k],socialWords[k]);
const formatNames={classic:'formatClassic',express:'formatExpress',circle:'formatCircle'};
const reactionNames={heart:'reactionHeart',laugh:'reactionLaugh',wow:'reactionWow',clap:'reactionClap'};
const privateWords={
fr:{duoLobby:'Votre duo',duoTitle:'Juste vous deux',duoPrivate:'🔒 Salon privé',duoWaiting:'Invite ton partenaire pour commencer votre partie.',duoReadyHost:'Vous êtes tous les deux connectés. C’est parti !',duoReadyGuest:'Vous êtes tous les deux connectés. Attends que ton partenaire commence.',duoReconnect:'Ton partenaire est hors ligne. Sa place reste réservée.',duoClosed:'Ton partenaire a quitté. Ce salon privé est fermé aux nouveaux joueurs.',duoFull:'🔒 2 / 2 · Accès verrouillé',duoWaitingCount:'🔒 1 / 2 · En attente de ton partenaire',newPrivateDuo:'Créer un nouveau duo',duoCode:'Code privé du couple',duoCodeHelp:'Transmets ce code uniquement à ton partenaire.',duoInvite:'💌 Inviter mon partenaire',duoInviteText:'Je t’invite à une partie privée de Secrets à deux ! (18+)',duoStart:'Commencer à deux',duoCircle:'Duo éclair · 1 manche chacun',duoExpress:'Express · 4 manches',duoPremium:'Chacun doit accepter librement le pack. Vous pouvez passer une question.',duoConsent:'Vous choisissez tous les deux de jouer. Aucun joueur supplémentaire.',duoRematch:'Rejouer à deux'},
en:{duoLobby:'Your duo',duoTitle:'Just the two of you',duoPrivate:'🔒 Private room',duoWaiting:'Invite your partner to begin.',duoReadyHost:'You are both connected. Ready to play!',duoReadyGuest:'You are both connected. Wait for your partner to start.',duoReconnect:'Your partner is offline. Their seat is reserved.',duoClosed:'Your partner left. This private room is closed to new players.',duoFull:'🔒 2 / 2 · Access locked',duoWaitingCount:'🔒 1 / 2 · Waiting for your partner',newPrivateDuo:'Create a new duo',duoCode:'Private couple code',duoCodeHelp:'Share this code only with your partner.',duoInvite:'💌 Invite my partner',duoInviteText:'Join me in a private game of Secrets à deux! (18+)',duoStart:'Start as a duo',duoCircle:'Quick duo · 1 round each',duoExpress:'Quick · 4 rounds',duoPremium:'Both partners must freely accept the pack. You may skip a question.',duoConsent:'Both of you choose to play. No additional player.',duoRematch:'Play again as a duo'},
es:{duoLobby:'Su dúo',duoTitle:'Solo ustedes dos',duoPrivate:'🔒 Sala privada',duoWaiting:'Invita a tu pareja para empezar.',duoReadyHost:'Ambos están conectados. ¡A jugar!',duoReadyGuest:'Ambos están conectados. Espera a que tu pareja empiece.',duoReconnect:'Tu pareja está desconectada. Su lugar queda reservado.',duoClosed:'Tu pareja salió. Esta sala privada está cerrada a nuevos jugadores.',duoFull:'🔒 2 / 2 · Acceso bloqueado',duoWaitingCount:'🔒 1 / 2 · Esperando a tu pareja',newPrivateDuo:'Crear un nuevo dúo',duoCode:'Código privado de pareja',duoCodeHelp:'Comparte este código solo con tu pareja.',duoInvite:'💌 Invitar a mi pareja',duoInviteText:'¡Te invito a una partida privada de Secrets à deux! (18+)',duoStart:'Empezar en dúo',duoCircle:'Dúo relámpago · 1 ronda cada uno',duoExpress:'Rápido · 4 rondas',duoPremium:'Ambos deben aceptar libremente el pack. Pueden omitir preguntas.',duoConsent:'Ambos eligen jugar. Ningún jugador adicional.',duoRematch:'Volver a jugar en dúo'}};
for(const k of Object.keys(privateWords))Object.assign(dict[k],privateWords[k]);
function closedDuo(){return state?.mode==='couple'&&state.duo_sealed&&state.players.length<2}
function read(key,fallback,session=false){try{return JSON.parse((session?sessionStorage:localStorage).getItem(key)||'null')??fallback}catch(_){return fallback}}
function save(key,value,session=false){try{(session?sessionStorage:localStorage).setItem(key,JSON.stringify(value))}catch(_){}}
let lang='fr';try{let k=localStorage.getItem(LANGUAGE);if(dict[k])lang=k}catch(_){}
const t=k=>dict[lang][k]??dict.fr[k]??k;
const linkParams=new URLSearchParams(location.hash.slice(1));
const roomFromLink=linkParams.get('room');
const growthEnabled=document.documentElement.dataset.growth==='on';
const campaignSources=new Set(['direct','tiktok','youtube','facebook','instagram','press','invite','challenge','other']);
const rawCampaign=new URLSearchParams(location.search).get('src')||'direct';
const campaign=campaignSources.has(rawCampaign)?rawCampaign:'other';
const challengeMode=linkParams.get('challenge');
const challengeFormat=linkParams.get('format');
const isChallenge=!roomFromLink&&['couple','friends'].includes(challengeMode)&&Object.hasOwn(formatNames,challengeFormat);
if(isChallenge){
 document.querySelector('input[name=mode][value='+challengeMode+']').checked=true;
 document.querySelectorAll('.mode-btn').forEach(b=>b.setAttribute('aria-pressed',String(b.querySelector('input').checked)));
 $('challengeNotice').hidden=false;
}
let session=read(KEY,null,true);if(roomFromLink&&session?.room!==roomFromLink)session=null;
let history=read(HISTORY,[]); if(!Array.isArray(history))history=[];
let profile=Object.assign({xp:0,rounds:0,correct:0,completed:0,streak:0,lastDay:'',awarded:[],finished:[]},read(PROFILE,{}));
let ws,state,selected=null,revision='',retry=500,reconnectTimer=null,stopped=false,daily=false,connectionStatus='connecting';
function setConnection(key){connectionStatus=key;for(const id of ['connection','gameConnection']){$(id).textContent=t(key);$(id).classList.toggle('online',key==='online');}}
function warn(text){$('error').textContent=text||'';$('error').hidden=!text;}
function send(obj){if(!ws||ws.readyState!==WebSocket.OPEN){warn(t('wait'));return false;}if(state?.revision&&['change','answer','guess','skip','next','react'].includes(obj.type))obj={...obj,revision:state.revision};ws.send(JSON.stringify(obj));return true;}
function seen(q){if(!q)return;history=history.filter(x=>x!==q);history.push(q);history=history.slice(-700);save(HISTORY,history);}
function streak(){const day=new Date().toISOString().slice(0,10);if(profile.lastDay!==day){const prev=new Date(Date.now()-86400000).toISOString().slice(0,10);profile.streak=profile.lastDay===prev?profile.streak+1:1;profile.lastDay=day;}}
function track(){if(state.question_id)seen(state.question_id);if(state.phase==='reveal'){let key=state.room+':'+state.game+':'+state.round;if(!profile.awarded.includes(key)){profile.awarded.push(key);profile.awarded=profile.awarded.slice(-300);profile.rounds++;profile.xp+=2;if(state.result.correct&&state.guesser===state.you){profile.correct++;profile.xp+=10;}streak();save(PROFILE,profile)}}if(state.phase==='finished'&&!profile.finished.includes(state.room+':'+state.game)){profile.finished.push(state.room+':'+state.game);profile.finished=profile.finished.slice(-80);profile.completed++;profile.xp+=15;save(PROFILE,profile)}}
function renderProfile(){const earned=[profile.rounds>=1,profile.correct>=1,profile.correct>=5,profile.completed>=1,profile.completed>=3,profile.streak>=3];$('streak').textContent='🔥 '+profile.streak+' '+t('days');$('level').textContent='🏆 '+t('level')+' '+(Math.floor(profile.xp/50)+1);$('xpNote').textContent=profile.xp+' XP';$('badgeBtn').textContent='🏅 '+earned.filter(Boolean).length+'/'+earned.length;const b=$('badgeList');b.replaceChildren();for(let i=0;i<earned.length;i++){const el=document.createElement('div');el.className='player-chip';el.textContent=(earned[i]?'🏅 ':'🔒 ')+t('badges')[i];b.append(el)}}
function translations(){document.documentElement.lang=lang;window.GameCirculation?.setLanguage(lang);window.GameHeartAtlas?.setLanguage(lang);window.GameWallet?.setLanguage(lang);document.querySelectorAll('[data-t]').forEach(e=>e.textContent=t(e.dataset.t));window.GameAudio?.setLanguage(lang);document.querySelectorAll('[data-lang]').forEach(e=>e.setAttribute('aria-pressed',String(e.dataset.lang===lang)));$('enterBtn').textContent=t(roomFromLink?'join':'create');setConnection(connectionStatus);renderProfile();}
document.querySelectorAll('[data-lang]').forEach(btn=>btn.onclick=()=>{lang=btn.dataset.lang;try{localStorage.setItem(LANGUAGE,lang)}catch(_){}translations();if(state){render();send({type:'language',lang})}});
document.querySelectorAll('input[name=mode]').forEach(el=>el.onchange=()=>document.querySelectorAll('.mode-btn').forEach(b=>b.setAttribute('aria-pressed',String(b.querySelector('input').checked))));
$('badgeBtn').onclick=()=>{$('badgePanel').hidden=!$('badgePanel').hidden;$('badgeBtn').setAttribute('aria-expanded',String(!$('badgePanel').hidden))};
function disconnected(){
 if(stopped)return;
 setConnection('reconnecting');
 for(const id of ['enterBtn','dailyBtn','joinBtn','start','submit','skip','next','change','rematch','premiumReady','premiumVariant','matchFormat'])if($(id))$(id).disabled=true;
 document.querySelectorAll('[data-reaction]').forEach(b=>b.disabled=true);
}
function scheduleReconnect(){
 if(stopped||reconnectTimer!==null||navigator.onLine===false)return;
 reconnectTimer=setTimeout(()=>{reconnectTimer=null;connect()},retry);
 retry=Math.min(10000,retry*2);
}
function connect(){
 if(stopped)return;
 if(reconnectTimer!==null){clearTimeout(reconnectTimer);reconnectTimer=null}
 if(navigator.onLine===false){disconnected();return}
 if(ws&&(ws.readyState===WebSocket.OPEN||ws.readyState===WebSocket.CONNECTING))return;
 setConnection(session?'reconnecting':'connecting');
 const socket=new WebSocket((location.protocol==='https:'?'wss:':'ws:')+'//'+location.host+'/ws');ws=socket;
 socket.onopen=()=>{if(ws!==socket||stopped)return;retry=500;
  setConnection('online');$('enterBtn').disabled=false;$('dailyBtn').disabled=false;$('joinBtn').disabled=false;
  if(session)send({type:'resume',...session,lang,wallet_token:window.GameWallet?.getToken()});
 };
 socket.onmessage=e=>{if(ws!==socket||stopped)return;let m;try{m=JSON.parse(e.data)}catch(_){return}if(m.type==='error'){warn(lang==='fr'?m.message:t('error'));$('enterBtn').disabled=false;$('dailyBtn').disabled=false;$('joinBtn').disabled=false;if(m.message.startsWith('Session expirée')||m.message.startsWith('Partie introuvable')){session=null;try{sessionStorage.removeItem(KEY)}catch(_){}state=null;$('game').hidden=true;$('home').hidden=false;}else if(state)render();return;}if(m.type==='left'){finishLeave();return;}if(m.type==='session'){session={room:m.room,player:m.player,token:m.token};save(KEY,session,true);}if(m.type==='state'){warn('');state=m;window.GameAudio?.onState(m);track();render();}};
 socket.onclose=()=>{if(ws!==socket||stopped)return;disconnected();scheduleReconnect()};
}
window.addEventListener('offline',()=>{if(stopped)return;disconnected();if(ws&&!([WebSocket.CLOSED,WebSocket.CLOSING].includes(ws.readyState)))ws.close()});
window.addEventListener('online',()=>{if(stopped)return;retry=500;connect()});

if(roomFromLink){$('modes').hidden=true;$('dailyCard').hidden=true;$('manualJoin').hidden=true;}
function enter(isDaily,manual=false){warn('');const code=$('joinCode').value.toUpperCase().replace(/[\s-]/g,'');if(manual&&!/^[23456789ABCDEFGHJKLMNPQRSTUVWXYZ]{10}$/.test(code)){warn(t('badCode'));$('joinCode').focus();return;}for(const id of ['enterBtn','dailyBtn','joinBtn'])if($(id))$(id).disabled=true;const obj={name:$('name').value,adult:$('adult').checked,history,lang,wallet_token:window.GameWallet?.getToken(),...(growthEnabled?{campaign}: {})};const ok=roomFromLink?send({type:'join',room:roomFromLink,...obj}):manual?send({type:'join',code,...obj}):send({type:'create',mode:document.querySelector('input[name=mode]:checked').value,daily:isDaily,format:isChallenge?challengeFormat:'classic',...obj});if(!ok)for(const id of ['enterBtn','dailyBtn','joinBtn'])$(id).disabled=false;}
$('enter').onsubmit=e=>{e.preventDefault();enter(false,e.submitter===$('joinBtn'))};$('dailyBtn').onclick=()=>{if($('enter').reportValidity())enter(true)};$('joinCode').onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();if(!$('joinBtn').disabled&&$('enter').reportValidity())enter(false,true);}};
function drawPlayers(){const box=$('players');box.replaceChildren();for(const p of state.players){const tile=document.createElement('span');tile.className='score-chip'+(p.online?'':' offline');const strong=document.createElement('b');strong.textContent=p.name+(p.id===state.you?t('me'):'');const small=document.createElement('span');small.textContent=(p.online?'● ':'○ ')+p.score+' pts';small.title=t(p.online?'on':'off');tile.append(strong,small);box.append(tile);}}
const playerName=id=>state.players.find(p=>p.id===id)?.name||'';
function renderPremium(){
 if(publicBeta)return;
 const visible=['lobby','finished'].includes(state.phase)&&!closedDuo();
 $('premiumPanel').hidden=!visible;
 if(!visible)return;
 const preview=state.premium_preview===true, unlocked=state.premium_unlocked===true, own=state.players.find(p=>p.id===state.you), connected=ws?.readyState===WebSocket.OPEN;
 const duo=state.mode==='couple', variant=state.premium_variant||'mixed', allOnline=(duo?state.players.length===2:state.players.length>=2)&&state.players.every(p=>p.online);
 $('premiumVariants').hidden=state.mode!=='friends';
 $('premiumVariant').value=variant;
 $('premiumVariant').disabled=!connected||!preview||state.host!==state.you;
 $('premiumNote').textContent=t(preview?(unlocked?(duo?'duoPremium':'premiumNote'):'premiumNeedsCoins'):'premiumLocked');
 $('premiumConsent').textContent=t(duo?'duoConsent':'premiumConsent');
 $('walletOpenGame').hidden=!preview;
 $('premiumReady').hidden=!preview;
 $('premiumReady').disabled=!connected||!unlocked||(!allOnline&&!own?.premium_ready);
 $('premiumReady').textContent=t(own?.premium_ready?'premiumCancel':'premiumTry');
 $('premiumStatus').textContent=preview&&unlocked?(allOnline?state.players.filter(p=>p.premium_ready).length+' / '+state.players.length+' '+t('premiumReady'):t('premiumWait')):'';
}
if(!publicBeta){
$('walletOpenHome').onclick=()=>window.GameWallet?.open(document.querySelector('input[name=mode]:checked')?.value==='friends'?'mixed':'couple');
$('walletOpenGame').onclick=()=>window.GameWallet?.open(state?.mode==='couple'?'couple':state?.premium_variant||'mixed');
window.GameWallet?.onChange(()=>{if(state&&(liveWallet||['lobby','finished'].includes(state.phase))&&ws?.readyState===WebSocket.OPEN){const token=window.GameWallet.getToken();if(token)send({type:'wallet_attach',wallet_token:token});else if(liveWallet)send({type:'wallet_detach'})}});
$('premiumVariant').onchange=()=>{if(state&&['lobby','finished'].includes(state.phase))send({type:'premium_variant',variant:$('premiumVariant').value})};
$('premiumReady').onclick=()=>{if(state&&['lobby','finished'].includes(state.phase)){const own=state.players.find(p=>p.id===state.you);send({type:'premium_ready',game:state.game,variant:state.premium_variant,ready:!own?.premium_ready})}};
}
$('matchFormat').onchange=()=>{if(state?.phase==='lobby'&&state.host===state.you)send({type:'format',format:$('matchFormat').value});};
document.querySelectorAll('[data-reaction]').forEach(b=>b.onclick=()=>{if(state?.phase==='reveal'&&!state.result?.skipped)send({type:'react',value:b.dataset.reaction});});
function renderReactions(){
 const show=state.phase==='reveal'&&!state.result?.skipped&&state.reactions;
 $('reactions').hidden=!show;
 if(!show)return;
 document.querySelectorAll('[data-reaction]').forEach(b=>{
  const key=b.dataset.reaction,count=state.reactions[key]||0;
  b.querySelector('span').textContent=count;
  b.setAttribute('aria-pressed',String(state.my_reaction===key));
  b.setAttribute('aria-label',t(reactionNames[key])+' · '+count);
  b.disabled=ws.readyState!==WebSocket.OPEN;
 });
}
function renderLobby(host){
 const duo=state.mode==='couple', closed=closedDuo(), full=duo&&state.players.length===2;
 const online=state.players.every(p=>p.online), connected=ws?.readyState===WebSocket.OPEN;
 const openInvite=!duo||(host&&!state.duo_sealed&&state.players.length===1);
 $('lobbyTitle').textContent=t(duo?'duoTitle':'lobby');
 $('duoPrivateStatus').hidden=!duo;
 $('duoPrivateStatus').textContent=t(closed?'duoPrivate':full?'duoFull':'duoWaitingCount');
 $('formatPanel').hidden=closed;
 $('formatCircleOption').textContent=t(duo?'duoCircle':'formatCircle');
 $('formatExpressOption').textContent=t(duo?'duoExpress':'formatExpress');
 $('matchFormat').value=state.format||'classic';
 $('matchFormat').disabled=!host||!connected||closed;
 $('formatDetail').textContent=state.planned_total+' '+t('planned');
 for(const id of ['inviteCodePanel','inviteShare','copy','invite'])$(id).hidden=!openInvite;
 $('invite').value=openInvite?location.origin+(growthEnabled?'/?src=invite#room=':'/#room=')+encodeURIComponent(state.room):'';
 $('roomCodeOut').value=openInvite&&state.join_code?state.join_code.slice(0,5)+'-'+state.join_code.slice(5):'';
 $('inviteCodeLabel').textContent=t(duo?'duoCode':'roomCode');
 $('inviteCodeHelp').textContent=t(duo?'duoCodeHelp':'codeHelp');
 $('inviteShare').textContent=t(duo?'duoInvite':'inviteShare');
 $('start').textContent=t(duo?'duoStart':'start');
 $('start').hidden=!host||closed;
 $('start').disabled=!connected||!online||(duo?state.players.length!==2:state.players.length<2);
 $('newPrivateDuo').hidden=!closed;
 $('lobbyHint').textContent=duo?t(closed?'duoClosed':!online?'duoReconnect':full?(host?'duoReadyHost':'duoReadyGuest'):'duoWaiting'):(state.interrupted?t('interrupted')+' ':'')+t(host?'host':'guest');
}
function render(){if(!state)return;$('home').hidden=true;$('game').hidden=false;drawPlayers();$('roomInfo').textContent=(state.premium?t('premiumRound'):'')+t(state.mode==='couple'?'duoPrivate':'friends');if(state.players.some(p=>!p.online))$('roomInfo').textContent+=' · '+t(state.mode==='couple'?'duoReconnect':'offlineGrace');$('lobbyWho').textContent=$('roomInfo').textContent;if(state.departure)$('roomInfo').textContent+=' · '+t(state.departure==='free'?'departureFree':state.departure==='skipped'?'departureSkipped':'departureContinued');$('lobby').hidden=state.phase!=='lobby';$('round').hidden=!['answer','guess','reveal'].includes(state.phase);$('finished').hidden=state.phase!=='finished';const host=state.host===state.you;$('roundNo').textContent=state.phase==='lobby'?t(state.mode==='couple'?'duoLobby':'lobby'):t('question')+' '+state.round+' / '+state.total;
 renderPremium();
 renderReactions();
 if(state.phase==='lobby'){renderLobby(host);return}if(state.phase==='finished'){renderProfile();renderFinish();return;}
 const key=state.room+':'+state.game+':'+state.round+':'+state.phase+':'+state.question_id;if(key!==revision){selected=null;$('customText').value='';revision=key}
 const active=state.phase==='answer'?state.answerer:state.guesser,myTurn=active===state.you,reveal=state.phase==='reveal',online=ws.readyState===WebSocket.OPEN;
 $('question').textContent=state.question;$('heat').textContent='🔥'.repeat(Math.max(1,Math.min(3,state.heat||1)));$('result').textContent='';for(const id of ['options','custom','submit','skip'])$(id).hidden=reveal||!myTurn;$('change').hidden=reveal||!myTurn||state.phase!=='answer';$('change').disabled=!online;$('next').hidden=!reveal||!host;$('next').disabled=!online;
 $('instruction').textContent=reveal?t('revealed'):(myTurn?t(state.phase==='answer'?'ask':'guess'):playerName(active)+t(state.phase==='answer'?'waitAsk':'waitGuess'));
 if(reveal){let r=state.result;$('result').textContent=r.skipped?t('passed'):(t(r.correct?'correct':'wrong')+' · '+t('answer')+' : '+r.answer+' · '+t('guessLabel')+' : '+r.guess);return;}
 if(myTurn){const opts=$('options');opts.replaceChildren();state.options.forEach((choice,i)=>{const b=document.createElement('button');b.type='button';b.className='choice-btn';b.textContent=choice;b.setAttribute('aria-pressed',String(selected===i));b.onclick=()=>{selected=i;$('customText').value='';render()};opts.append(b)});$('submit').textContent=t(state.phase==='answer'?'confirm':'submitGuess');$('submit').disabled=(selected===null&&!$('customText').value.trim())||!online;$('skip').disabled=!online;}
}
function renderFinish(){
 const summary=state.summary||{correct:0,guesses:0,percent:null,skipped:0}, card=$('complicityScore');
 card.textContent=summary.percent===null?'—':summary.percent+' %';
 $('correctCount').textContent=summary.guesses===0?t('noGuess'):summary.correct+' / '+summary.guesses+' '+t('goodGuesses');
 $('skipCount').textContent=summary.skipped?summary.skipped+' '+t('skipped'):'';
 const rank=$('ranking');rank.replaceChildren();
 let prevScore=null,dense=0;
 for(const p of [...state.players].sort((a,b)=>b.score-a.score||a.name.localeCompare(b.name,lang))){
  if(p.score!==prevScore){dense++;prevScore=p.score}
  const li=document.createElement('li'),pos=document.createElement('b'),name=document.createElement('span'),score=document.createElement('strong');
  pos.textContent='#'+dense;name.textContent=p.name+(p.id===state.you?t('me'):'');score.textContent=p.score+' pts';
  li.append(pos,name,score);rank.append(li);
 }
 const own=state.players.find(p=>p.id===state.you),ready=state.players.filter(p=>p.ready).length;
 $('rematchStatus').textContent=state.players.some(p=>!p.online)?t('offlineWait'):ready+' / '+state.players.length+' '+t('ready');
 $('rematch').textContent=t(own?.ready?'cancelReady':state.mode==='couple'?'duoRematch':'rematch');
 $('rematch').disabled=ws.readyState!==WebSocket.OPEN||state.players.length<2||state.players.some(p=>!p.online);
 $('shareResult').disabled=summary.percent===null;$('downloadResult').disabled=summary.percent===null;
 if(summary.percent!==null)prepareResultCard(summary);
}
let cardBlob=null,cardKey='';
function prepareResultCard(s){
 const key=[state.room,state.game,lang,s.percent,s.guesses,s.correct].join('|');
 if(key===cardKey)return;cardKey=key;cardBlob=null;
 const canvas=document.createElement('canvas');canvas.width=1080;canvas.height=1920;const c=canvas.getContext('2d');if(!c)return;
 let g=c.createLinearGradient(0,0,1080,1920);g.addColorStop(0,'#471a31');g.addColorStop(1,'#160613');c.fillStyle=g;c.fillRect(0,0,1080,1920);
 c.strokeStyle='#ff5c8a';c.lineWidth=6;c.strokeRect(48,48,984,1824);
 c.textAlign='center';const emblem=$('brandHeart');if(emblem.complete&&emblem.naturalWidth)c.drawImage(emblem,400,225,280,280);else{c.fillStyle='#ff5c8a';c.font='120px Georgia, serif';c.fillText('♥',540,460);}
 c.fillStyle='#ffeef4';c.font='bold 76px Georgia, serif';c.fillText('Secrets à deux',540,595);
 c.font='bold 46px system-ui, sans-serif';c.fillText(t('complicity'),540,735);
 c.fillStyle='#f2c14e';c.font='bold 210px Georgia, serif';c.fillText(s.percent+'%',540,1050);
 c.fillStyle='#ffeef4';c.font='bold 37px system-ui, sans-serif';c.fillText(s.correct+' / '+s.guesses+' '+t('goodGuesses'),540,1160);
 c.fillStyle='#d3a9ba';c.font='28px system-ui, sans-serif';c.fillText(t('shareHeadline'),540,1415,920);
 c.fillStyle='#ffeef4';c.font='28px system-ui, sans-serif';c.fillText(location.host,540,1540,920);
 c.fillStyle='#d3a9ba';c.font='24px system-ui, sans-serif';c.fillText('18+ · '+t('resultTitle'),540,1660);
 canvas.toBlob(blob=>{if(cardKey===key)cardBlob=blob},'image/png');
}
function challengeURL(){const params=new URLSearchParams({challenge:state.mode,format:state.format||'classic'});return location.origin+(growthEnabled?'/?src=challenge#':'/#')+params.toString();}
function sharedText(){const s=state.summary;return '♥ Secrets à deux · '+t('complicity')+' '+s.percent+'% ('+s.correct+'/'+s.guesses+')\n'+t('shareHeadline')+'\n'+challengeURL()}
$('shareResult').onclick=async()=>{
 if(state?.phase!=='finished'||state.summary.percent===null)return;
 const payload={title:'Secrets à deux',text:sharedText()};
 try{
  if(cardBlob&&navigator.canShare){const file=new File([cardBlob],'secrets-a-deux-resultat.png',{type:'image/png'});if(navigator.canShare({files:[file]}))payload.files=[file]}
  if(navigator.share){await navigator.share(payload);return}
  await navigator.clipboard.writeText(sharedText());warn(t('copySuccess'));
 }catch(e){if(e?.name!=='AbortError'){try{await navigator.clipboard.writeText(sharedText());warn(t('copySuccess'))}catch(_){warn(t('shareFail'))}}}
};
$('downloadResult').onclick=()=>{if(!cardBlob){warn(t('wait'));return}const url=URL.createObjectURL(cardBlob),a=document.createElement('a');a.href=url;a.download='secrets-a-deux-resultat.png';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)};
$('rematch').onclick=()=>{if(state?.phase==='finished'){const me=state.players.find(p=>p.id===state.you);send({type:'rematch_ready',game:state.game,ready:!me?.ready})}};
$('customText').oninput=()=>{if($('customText').value.trim()){selected=null;for(const b of $('options').children)b.setAttribute('aria-pressed','false')}$('submit').disabled=selected===null&&!$('customText').value.trim()};
$('copyCode').onclick=async()=>{const el=$('roomCodeOut');if(!el.value)return;try{await navigator.clipboard.writeText(el.value);warn(t('codeCopied'))}catch(_){el.focus();el.select();}};
$('copy').onclick=async()=>{try{await navigator.clipboard.writeText($('invite').value);$('copy').textContent=t('copied')}catch(_){$('invite').focus();$('invite').select();warn(t('copym'))}};
$('inviteShare').onclick=async()=>{const url=$('invite').value;if(!url)return;try{if(navigator.share){await navigator.share({title:'Secrets à deux',text:t(state?.mode==='couple'?'duoInviteText':'inviteText'),url});return;}await navigator.clipboard.writeText(url);warn(t('copySuccess'));}catch(e){if(e?.name!=='AbortError'){$('invite').focus();$('invite').select();warn(t('copym'));}}};
$('start').onclick=()=>send({type:'start'});$('submit').onclick=()=>{let val=$('customText').value.trim()||selected;if(val!==null&&send({type:state.phase==='answer'?'answer':'guess',value:val}))$('submit').disabled=true};$('change').onclick=()=>send({type:'change'});$('skip').onclick=()=>send({type:'skip'});$('next').onclick=()=>send({type:'next'});
function finishLeave(){if(stopped)return;stopped=true;try{sessionStorage.removeItem(KEY)}catch(_){}if(ws)ws.close();location.href=location.origin+'/'}
function leave(){if(state&&send({type:'leave'})){setTimeout(finishLeave,1200)}else finishLeave()}
$('leave').onclick=leave;$('again').onclick=leave;$('newPrivateDuo').onclick=leave;$('enterBtn').disabled=true;$('dailyBtn').disabled=true;$('joinBtn').disabled=true;translations();window.GameAudio?.init();connect();