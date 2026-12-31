'use strict';
(() => {
 const $=id=>document.getElementById(id), TOKEN='sad-coins-demo-v1', PENDING='sad-coins-pending-v1';
 const words={
 fr:{open:'🪙 Mon portefeuille',title:'Portefeuille de coins',notice:"BÊTA : coins fictifs, sans paiement. Le solde de test peut être effacé lors d’un redémarrage de l’hébergement. Aucun argent réel.",balance:'Solde disponible',create:'Créer mon portefeuille de test',topups:'Recharger (simulation)',products:'Débloquer des packs',confirm:'Confirmer',cancel:'Annuler',history:'Historique des coins',coins:'coins',simulate:'Simuler',bought:'Débloqué',buy:'Débloquer',couple:'Amoureux',mixed:'Amis mixtes',men:'Entre hommes',women:'Entre femmes',all:'Tous les packs',empty:'Aucune transaction.',simCredit:'Recharge fictive',purchase:'Déblocage',ok:'Opération confirmée par le serveur.',error:'Opération refusée. Réessaie.',insufficient_coins:'Solde insuffisant.',already_owned:'Pack déjà débloqué.',price_changed:'Le prix a changé. Vérifie la nouvelle offre.',wallet_limit:'Limite de test atteinte.',wallet_unauthorized:'Portefeuille de test expiré. Tu peux en créer un nouveau.',wallet_disabled:'Portefeuille indisponible pour le moment.',wallet_unavailable:'Résultat non confirmé. Réessaie la même demande.',rate_limit:'Trop de demandes. Patiente une minute.',uncertain:'Connexion interrompue : réessaie la même transaction, sans double débit.',retry:'Réessayer la même transaction',noToken:'Crée un portefeuille pour utiliser des coins de test.',confirmCredit:'Confirmer la recharge fictive de',confirmBuy:'Confirmer le déblocage de',withCost:'pour',selected:'Pack sélectionné',storage:'Portefeuille de test de cet appareil.'},
 en:{open:'🪙 My wallet',title:'Coin wallet',notice:'BETA: fictional coins, no checkout. The test balance may reset when hosting restarts. No real money.',balance:'Available balance',create:'Create my test wallet',topups:'Top up (simulation)',products:'Unlock packs',confirm:'Confirm',cancel:'Cancel',history:'Coin history',coins:'coins',simulate:'Simulate',bought:'Unlocked',buy:'Unlock',couple:'Couple',mixed:'Mixed friends',men:'Men',women:'Women',all:'All packs',empty:'No transactions.',simCredit:'Test credit',purchase:'Unlock',ok:'Transaction confirmed by the server.',error:'Transaction rejected. Try again.',insufficient_coins:'Insufficient balance.',already_owned:'Pack already unlocked.',price_changed:'Price changed. Review the new offer.',wallet_limit:'Test limit reached.',wallet_unauthorized:'Test wallet expired. You can create a new one.',wallet_disabled:'Wallet is not available right now.',wallet_unavailable:'Result unconfirmed. Retry the same request.',rate_limit:'Too many requests. Wait one minute.',uncertain:'Connection interrupted: retry the same transaction without a double debit.',retry:'Retry the same transaction',noToken:'Create a wallet to use test coins.',confirmCredit:'Confirm simulated credit of',confirmBuy:'Confirm unlocking',withCost:'for',selected:'Selected pack',storage:'Test wallet on this device.'},
 es:{open:'🪙 Mi cartera',title:'Cartera de monedas',notice:'BETA: monedas ficticias, sin pago. El saldo de prueba puede perderse si se reinicia el alojamiento. Sin dinero real.',balance:'Saldo disponible',create:'Crear mi cartera de prueba',topups:'Recargar (simulación)',products:'Desbloquear packs',confirm:'Confirmar',cancel:'Cancelar',history:'Historial de monedas',coins:'monedas',simulate:'Simular',bought:'Desbloqueado',buy:'Desbloquear',couple:'Pareja',mixed:'Amigos mixtos',men:'Entre hombres',women:'Entre mujeres',all:'Todos los packs',empty:'Sin transacciones.',simCredit:'Recarga de prueba',purchase:'Desbloqueo',ok:'Operación confirmada por el servidor.',error:'Operación rechazada. Inténtalo de nuevo.',insufficient_coins:'Saldo insuficiente.',already_owned:'Pack ya desbloqueado.',price_changed:'El precio cambió. Revisa la oferta.',wallet_limit:'Límite de prueba alcanzado.',wallet_unauthorized:'Cartera de prueba caducada. Puedes crear otra.',wallet_disabled:'La cartera no está disponible.',wallet_unavailable:'Resultado sin confirmar. Repite la misma solicitud.',rate_limit:'Demasiadas solicitudes. Espera un minuto.',uncertain:'Conexión interrumpida: reintenta la misma operación sin doble débito.',retry:'Reintentar la misma operación',noToken:'Crea una cartera para usar monedas de prueba.',confirmCredit:'Confirmar recarga ficticia de',confirmBuy:'Confirmar el desbloqueo de',withCost:'por',selected:'Pack seleccionado',storage:'Cartera de prueba de este dispositivo.'}
 };
 let lang='fr', token=get(TOKEN), pending=get(PENDING), data=null, selection=null, busy=false, changed=()=>{}, suggested=null;
 if(typeof token!=='string'||!/^[A-Za-z0-9_-]{43}$/.test(token)){token=null;pending=null;}
 if(!pending||!['test-credit','redeem'].includes(pending.action)||!pending.body||typeof pending.body.request_id!=='string')pending=null;
 function get(key){try{return JSON.parse(localStorage.getItem(key)||'null')}catch{return null}}
 function put(key,value){try{if(value===null)localStorage.removeItem(key);else localStorage.setItem(key,JSON.stringify(value))}catch{}}
 function t(key){return words[lang][key]||words.fr[key]||words[lang].error}
 function notify(s){$('walletMessage').textContent=s||'';}
 function money(cents){return new Intl.NumberFormat(lang==='fr'?'fr-CA':lang==='es'?'es-CA':'en-CA',{style:'currency',currency:'CAD'}).format(cents/100)}
 function setLang(l){if(words[l])lang=l;document.querySelectorAll('[data-wallet]').forEach(el=>el.textContent=t(el.dataset.wallet));if($('walletDialog').open)render();}
 function select(action,body){if(busy||pending)return;selection={action,body};render();}
 function btn(label,disable,fn,highlight=false){const b=document.createElement('button');b.type='button';b.className='btn '+(highlight?'btn-gold':'btn-ghost');b.textContent=label;b.disabled=disable;if(fn)b.onclick=fn;return b}
 function render(){
   const blocked=busy||!!pending||!!selection;
   $('walletBalance').textContent=data?String(data.balance)+' '+t('coins'):'—';
   $('walletCreate').hidden=!!token;
   $('walletCreate').disabled=busy;
   $('walletActions').hidden=!data&&!pending;
   let top=$('walletTopups'),products=$('walletProducts'),hist=$('walletHistory');top.replaceChildren();products.replaceChildren();hist.replaceChildren();
   if(data){
     for(const [bundle,info] of Object.entries(data.topups))top.append(btn(t('simulate')+' '+info.coins+' '+t('coins')+' · '+money(info.cad_cents),blocked,()=>select('test-credit',{bundle})));
     for(const product of ['couple','mixed','men','women','all']){
       const price=data.prices[product],owned=price===undefined;
       const label=t(product)+' · '+(owned?t('bought'):price+' '+t('coins'));
       products.append(btn(label,blocked||owned,()=>select('redeem',{product,expected_price:price}),!owned&&product===suggested));
     }
     for(const entry of data.history){
       const li=document.createElement('li'),name=document.createElement('span'),amt=document.createElement('strong');
       name.textContent=(entry.delta>0?t('simCredit'):t('purchase')+' : '+t(entry.product))+' · '+new Date(entry.created_at).toLocaleDateString(lang);
       amt.textContent=(entry.delta>0?'+':'')+entry.delta;li.append(name,amt);hist.append(li);
     }
     if(!data.history.length){const li=document.createElement('li');li.textContent=t('empty');hist.append(li);}
   }
   let current=pending||selection;
   $('walletConfirmBox').hidden=!current;
   $('walletConfirm').disabled=busy;
   $('walletConfirm').textContent=t(pending?'retry':'confirm');
   $('walletCancel').hidden=!!pending;
   if(current){
      const body=current.body;
      $('walletConfirmText').textContent=current.action==='test-credit'
       ?t('confirmCredit')+' '+body.bundle+' '+t('coins')+' ?'
       :t('confirmBuy')+' '+t(body.product)+' '+t('withCost')+' '+body.expected_price+' '+t('coins')+' ?';
   }
 }
 async function call(action,body,auth=true){
   const headers={'Accept':'application/json'};
   if(auth&&token)headers.Authorization='Bearer '+token;
   if(body!==undefined)headers['Content-Type']='application/json';
   const controller=new AbortController(), timer=setTimeout(()=>controller.abort(),12000);
   try{
     const r=await fetch('/api/wallet/'+action,{method:body===undefined?'GET':'POST',headers,body:body===undefined?undefined:JSON.stringify(body),cache:'no-store',credentials:'omit',signal:controller.signal});
     let j;try{j=await r.json()}catch{throw {uncertain:true}}
     if(!r.ok)throw {code:j.error,status:r.status,uncertain:r.status>=500};
     return j;
   }finally{clearTimeout(timer)}
 }
 function expire(){
   // Only demo tokens exist in this version; a hosting rebuild may erase the DB.
   token=null;data=null;selection=null;pending=null;put(TOKEN,null);put(PENDING,null);notify(t('wallet_unauthorized'));
 }
 async function refresh(){
   if(!token){notify(t('noToken'));render();return}
   busy=true;render();
   try{data=await call('status');notify(pending?t('uncertain'):'')}
   catch(e){if(e.status===401)expire();else notify(e.code?t(e.code):t('uncertain'))}
   finally{busy=false;render();}
 }
 async function create(){
   if(token||busy)return;busy=true;render();
   try{const r=await call('create',{},false);token=r.wallet_token;put(TOKEN,token);data=r;notify(t('storage'));changed()}
   catch(e){notify(e.code?t(e.code):t('error'))}
   finally{busy=false;render()}
 }
 async function confirm(){
   if(busy||(!selection&&!pending)||!token)return;
   if(!pending){
     pending={action:selection.action,body:{...selection.body,request_id:crypto.randomUUID?crypto.randomUUID():Array.from(crypto.getRandomValues(new Uint8Array(16)),x=>x.toString(16).padStart(2,'0')).join('')}};
     put(PENDING,pending);selection=null;
   }
   busy=true;render();
   try{
     data=await call(pending.action,pending.body);
     pending=null;put(PENDING,null);notify(t('ok'));changed();
   }catch(e){
     if(e.status===401){expire()}
     else if(e.status&&e.status<500&&e.status!==429){
       pending=null;put(PENDING,null);const msg=e.code?t(e.code):t('error');
       try{data=await call('status')}catch{}
       notify(msg);
     }else notify(t('uncertain'));
   }finally{busy=false;render()}
 }
 $('walletCreate').onclick=create;$('walletConfirm').onclick=confirm;$('walletCancel').onclick=()=>{selection=null;render()};
 $('walletClose').onclick=()=>$('walletDialog').close();
 window.GameWallet={
   getToken:()=>token,onChange:fn=>{changed=fn},setLanguage:setLang,
   open:product=>{suggested=product;selection=null;if(!$('walletDialog').open)$('walletDialog').showModal();refresh()}
 };
})();
