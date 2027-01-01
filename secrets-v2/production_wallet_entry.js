import {createAuthClient} from '@neon/auth';
const $=id=>document.getElementById(id);
const words={
fr:{stageNotice:'MODE TEST : aucun argent réel. N’utilise pas une vraie carte.',title:'Portefeuille de coins',notice:'Coins utilisables uniquement dans le jeu. Sans abonnement, transfert ou gain en argent.',email:'Courriel',send:'Recevoir un code',code:'Code reçu par courriel',sign:'Se connecter',balance:'Solde disponible',terms:'Conditions d’achat',privacy:'Confidentialité',adult:'J’ai 18 ans ou plus et j’accepte les conditions d’achat.',accept:'Accepter',pending:'Une recharge est en attente. Reprends le paiement existant ou attends sa confirmation.',resume:'Reprendre le paiement',topups:'Recharger',packs:'Débloquer des packs',confirm:'Confirmer',cancel:'Annuler',history:'Historique',logout:'Se déconnecter',support:'Contacter le support',coins:'coins',unlocked:'Débloqué',couple:'Amoureux',mixed:'Amis mixtes',men:'Entre hommes',women:'Entre femmes',all:'Tous les packs',sent:'Si le code peut être envoyé, vérifie ton courriel.',bad:'Impossible de terminer. Vérifie le code ou réessaie.',paused:'Les nouvelles recharges sont en pause.',frozen:'Compte en vérification. Contacte le support.',ok:'Opération confirmée par le serveur.',payment:'Acheter',redeem:'Débloquer',price_change:'Le prix a changé. Vérifie avant de confirmer.',pending_error:'Un paiement est déjà en attente.',payment_recovery_required:'Recharge en vérification. Ne paie pas une seconde fois; contacte le support si elle reste en attente.',daily_limit:'Limite de dépenses sur 24 heures atteinte.',wallet_limit:'Limite du portefeuille atteinte.',insufficient_coins:'Solde insuffisant.',returned:'Retour du paiement : seul Stripe peut confirmer le crédit.',empty:'Aucune transaction.',retry:'Réessayer la même opération',agree:'Confirme ton âge et les conditions.'},
en:{stageNotice:'TEST MODE: no real money. Do not use a real card.',title:'Coin wallet',notice:'In-game coins only. No subscription, transfer or cash prize.',email:'Email',send:'Send a code',code:'Email code',sign:'Sign in',balance:'Available coins',terms:'Purchase terms',privacy:'Privacy',adult:'I am 18 or older and accept the purchase terms.',accept:'Accept',pending:'A top-up is pending. Resume the existing checkout or wait for confirmation.',resume:'Resume payment',topups:'Top up',packs:'Unlock packs',confirm:'Confirm',cancel:'Cancel',history:'History',logout:'Sign out',support:'Contact support',coins:'coins',unlocked:'Unlocked',couple:'Couple',mixed:'Mixed friends',men:'Men',women:'Women',all:'All packs',sent:'If a code can be sent, check your email.',bad:'Could not finish. Check the code or try again.',paused:'New purchases are paused.',frozen:'Account under review. Contact support.',ok:'Transaction confirmed by the server.',payment:'Buy',redeem:'Unlock',price_change:'Price changed. Review before confirming.',pending_error:'A payment is already pending.',payment_recovery_required:'Top-up under review. Do not pay again; contact support if it remains pending.',daily_limit:'24-hour spending limit reached.',wallet_limit:'Wallet limit reached.',insufficient_coins:'Insufficient balance.',returned:'Returned from checkout. Only Stripe can confirm the credit.',empty:'No transactions.',retry:'Retry the same operation',agree:'Confirm your age and the terms.'},
es:{stageNotice:'MODO DE PRUEBA: sin dinero real. No uses una tarjeta real.',title:'Cartera de monedas',notice:'Monedas solo para el juego. Sin suscripción, transferencia ni premios en dinero.',email:'Correo electrónico',send:'Enviar un código',code:'Código recibido',sign:'Iniciar sesión',balance:'Saldo disponible',terms:'Condiciones de compra',privacy:'Privacidad',adult:'Tengo 18 años o más y acepto las condiciones de compra.',accept:'Aceptar',pending:'Hay una recarga pendiente. Retoma el pago o espera la confirmación.',resume:'Retomar el pago',topups:'Recargar',packs:'Desbloquear packs',confirm:'Confirmar',cancel:'Cancelar',history:'Historial',logout:'Cerrar sesión',support:'Contactar soporte',coins:'monedas',unlocked:'Desbloqueado',couple:'Pareja',mixed:'Amigos mixtos',men:'Hombres',women:'Mujeres',all:'Todos los packs',sent:'Si se puede enviar un código, revisa tu correo.',bad:'No se pudo terminar. Revisa el código o inténtalo otra vez.',paused:'Las compras están pausadas.',frozen:'Cuenta en revisión. Contacta soporte.',ok:'Operación confirmada por el servidor.',payment:'Comprar',redeem:'Desbloquear',price_change:'El precio cambió. Revísalo antes de confirmar.',pending_error:'Ya hay un pago pendiente.',payment_recovery_required:'Recarga en revisión. No pagues otra vez; contacta con soporte si sigue pendiente.',daily_limit:'Límite de gasto de 24 horas alcanzado.',wallet_limit:'Límite de cartera alcanzado.',insufficient_coins:'Saldo insuficiente.',returned:'Regreso del pago. Solo Stripe puede confirmar el crédito.',empty:'Sin transacciones.',retry:'Reintentar la misma operación',agree:'Confirma tu edad y las condiciones.'}
};
let lang='fr', data=null, token=null, identity=null, busy=false, selection=null, pending=null, callback=()=>{}, auth=null;
const t=k=>words[lang][k]||words.fr[k]||words[lang].bad;
const msg=k=>{$('walletMessage').textContent=k?t(k):''};
function getAuth(){if(!auth){const url=document.querySelector('meta[name="sad-auth-url"]')?.content;if(!url)throw Error('auth_unavailable');auth=createAuthClient(url)}return auth}
async function result(value){const r=await value;if(r?.error)throw Error('auth_error');return r?.data}
function changed(){callback()}
function clear(){token=null;identity=null;data=null;pending=null;selection=null;changed();render()}
function money(c){return new Intl.NumberFormat(lang==='fr'?'fr-CA':lang==='es'?'es-CA':'en-CA',{style:'currency',currency:'CAD'}).format(c/100)}
function newId(){return crypto.randomUUID()}
async function jwtForAccount(){
  const session=await result(getAuth().getSession());
  if(!session?.user?.id){clear();return null}
  if(identity&&identity!==session.user.id)clear();
  identity=session.user.id;
  const got=await result(getAuth().token());
  if(typeof got?.token!=='string'){clear();return null}
  const prior=token;token=got.token;
  if(prior!==token)changed();
  return token;
}
function redirectCheckout(raw){
  const url=new URL(raw);
  if(url.protocol!=='https:'||url.hostname!=='checkout.stripe.com'||url.username||url.password)throw Error('checkout_invalid');
  location.assign(url.href)
}
async function call(action,body,refresh=true){
  if(refresh)await jwtForAccount();
  if(!token)throw Object.assign(Error('wallet_unauthorized'),{status:401});
  const r=await fetch('/api/live-wallet/'+action,{method:body===undefined?'GET':'POST',headers:{Authorization:'Bearer '+token,...(body===undefined?{}:{'Content-Type':'application/json'})},body:body===undefined?undefined:JSON.stringify(body),cache:'no-store',credentials:'omit',signal:typeof AbortSignal.timeout==='function'?AbortSignal.timeout(15000):undefined});
  let j;try{j=await r.json()}catch{throw Error('uncertain')}
  if(!r.ok)throw Object.assign(Error(j.error||'bad'),{status:r.status});
  return j;
}
function button(label,disabled,fn){
 const b=document.createElement('button');b.type='button';b.className='btn btn-ghost';b.textContent=label;b.disabled=disabled;b.onclick=fn;return b;
}
function choose(action,body,label){if(busy||pending)return;selection={action,body,label};render()}
function render(){
 const signed=!!data&&!!token;$('liveLogin').hidden=signed;$('liveAccount').hidden=!signed;
 $('liveSend').disabled=busy;$('liveSignin').disabled=busy;
 if(!signed)return;
 $('walletBalance').textContent=data.balance+' '+t('coins');
 $('liveConsent').hidden=data.consented||data.frozen;
 $('liveAccept').disabled=busy;
 $('livePending').hidden=!data.pending_order;
 $('liveResume').disabled=busy||data.frozen||!!data.pending_order?.recovery_required||(!data.pending_order?.checkout_url&&!data.new_sales);
 const top=$('walletTopups'),packs=$('walletProducts'),hist=$('walletHistory');
 top.replaceChildren();packs.replaceChildren();hist.replaceChildren();
 const locked=busy||!!selection||!!pending||data.frozen;
 if(data.new_sales&&!data.pending_order){
  for(const [bundle,x] of Object.entries(data.topups))top.append(button(t('payment')+' '+x.coins+' '+t('coins')+' · '+money(x.cad_cents),locked,()=>choose('checkout',{bundle},t('payment')+' '+x.coins+' '+t('coins')+' · '+money(x.cad_cents)+' ?')));
 }else{const p=document.createElement('p');p.textContent=t(data.frozen?'frozen':data.pending_order?(data.pending_order.recovery_required?'payment_recovery_required':'pending'):'paused');top.append(p)}
 for(const k of ['couple','mixed','men','women','all']){
  const price=data.prices[k];
  packs.append(button(t(k)+' · '+(price==null?t('unlocked'):price+' '+t('coins')),locked||!data.consented||price==null,()=>choose('redeem',{product:k,expected_price:price},t('redeem')+' '+t(k)+' · '+price+' '+t('coins')+' ?')))
 }
 for(const e of data.history){
  const li=document.createElement('li');li.textContent=(e.delta>0?t('payment'):t('redeem')+' '+t(e.product))+' · '+(e.delta>0?'+':'')+e.delta+' '+t('coins')+' · '+new Date(e.created_at).toLocaleDateString(lang);hist.append(li);
 }
 if(!data.history.length){const li=document.createElement('li');li.textContent=t('empty');hist.append(li)}
 const op=pending||selection;
 $('walletConfirmBox').hidden=!op;$('walletConfirmText').textContent=op?.label||'';
 $('walletConfirm').disabled=busy;$('walletConfirm').textContent=t(pending?'retry':'confirm');$('walletCancel').hidden=!!pending;
}
async function refresh(){
 if(busy)return;
 busy=true;render();
 try{if(await jwtForAccount()){data=await call('status',undefined,false);changed();if(data.frozen)msg('frozen')}else data=null}
 catch(e){if(e.status===401)clear();msg('bad')}
 finally{busy=false;render()}
}
async function run(fn){if(busy)return;busy=true;render();try{await fn()}catch(e){if(e.status===401)clear();const key=e.message==='payment_pending'?'pending_error':e.message==='price_changed'?'price_change':e.message;msg(words[lang][key]?key:'bad')}finally{busy=false;render()}}
$('liveSend').onclick=()=>run(async()=>{
 const email=$('liveEmail').value.trim();if(!$('liveEmail').checkValidity()||!email)throw Error('bad');
 await result(getAuth().emailOtp.sendVerificationOtp({email,type:'sign-in'}));$('liveOtpBox').hidden=false;msg('sent')});
$('liveSignin').onclick=()=>run(async()=>{
 const email=$('liveEmail').value.trim(),otp=$('liveOtp').value.trim();
 if(!email||!otp)throw Error('bad');
 await result(getAuth().signIn.emailOtp({email,otp}));$('liveOtp').value='';
 if(!await jwtForAccount())throw Error('bad');data=await call('status',undefined,false);msg('ok');changed()});
$('liveAccept').onclick=()=>run(async()=>{
 if(!$('liveAgree').checked){msg('agree');return}
 data=await call('consent',{adult_confirmed:true,terms_version:data.terms_version});msg('ok');changed()});
$('liveResume').onclick=()=>run(async()=>{
 if(!data.pending_order||data.pending_order.recovery_required)return;
 if(data.pending_order.checkout_url){redirectCheckout(data.pending_order.checkout_url);return}
 const r=await call('checkout',{bundle:data.pending_order.bundle,request_id:data.pending_order.request_id});redirectCheckout(r.checkout_url)});
$('walletConfirm').onclick=()=>run(async()=>{
 if(!pending&&!selection)return;
 if(!pending){pending={...selection,body:{...selection.body,request_id:newId()}};selection=null}
 try{
  const r=await call(pending.action,pending.body);
  if(pending.action==='checkout'){pending=null;redirectCheckout(r.checkout_url);return}
  data=r;pending=null;msg('ok');changed();
 }catch(e){if(e.status>=400&&e.status<500&&e.status!==429){pending=null;data=await call('status');changed()}throw e}
});
$('walletCancel').onclick=()=>{selection=null;render()};
$('walletClose').onclick=()=>$('walletDialog').close();
$('liveLogout').onclick=()=>run(async()=>{await result(getAuth().signOut());clear();$('liveEmail').value='';$('liveOtp').value='';$('liveOtpBox').hidden=true;msg('')});
function setLanguage(l){if(words[l])lang=l;for(const x of document.querySelectorAll('[data-live]'))x.textContent=t(x.dataset.live);for(const x of document.querySelectorAll('[data-wallet="open"]'))x.textContent='🪙 '+(lang==='fr'?'Mon portefeuille':lang==='en'?'My wallet':'Mi cartera');render()}
window.GameWallet={getToken:()=>token,onChange:fn=>{callback=fn},setLanguage,open:()=>{if(!$('walletDialog').open)$('walletDialog').showModal();refresh()}};
setLanguage(lang);
refresh();
setInterval(()=>{if(identity&&!busy)refresh()},180000);
window.addEventListener('focus',()=>{if(identity&&!busy)refresh()});
if(new URLSearchParams(location.search).has('payment')){window.GameWallet.open();msg('returned')}
