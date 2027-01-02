import {createAuthClient} from '@neon/auth';
const $=id=>document.getElementById(id);
const auth=createAuthClient(document.querySelector('meta[name="sad-auth-url"]').content);
let page=0,busy=false,target=null,bearer=null,proof=null,bootstrap=null,expiryTimer=null;
const text=(id,v)=>{$(id).textContent=v};
const notice=s=>text('notice',s);
const money=n=>new Intl.NumberFormat('fr-CA',{style:'currency',currency:'CAD'}).format(n/100);
const date=s=>s?new Date(s).toLocaleString('fr-CA'):'—';
const product={couple:'Amoureux',mixed:'Amis mixtes',men:'Entre hommes',women:'Entre femmes',all:'Tous les packs'};
const state={paid:'Payée',pending:'En attente',review:'En vérification',expired:'Expirée',failed:'Échouée'};
const reason={suspected_fraud:'Fraude suspectée',support_request:'Demande du joueur',security_review:'Vérification de sécurité','charge.refunded':'Remboursement reçu','charge.dispute.created':'Litige reçu'};
async function result(r){const v=await r;if(v?.error)throw Error('auth_error');return v?.data}
function clearData(){ $('dashboard').hidden=true;for(const id of ['cards','packs','players','orders','ledger','audits'])$(id).replaceChildren();text('environment','Authentification requise');}
function clearSecrets(){bearer=null;proof=null;bootstrap=null;clearTimeout(expiryTimer);expiryTimer=null;$('seed').value='';$('seedBox').hidden=true;$('bootstrap').value='';$('totp').value='';}
function clear(){clearData();clearSecrets();$('login').hidden=false;$('mfaPanel').hidden=true;}
async function beginMFA(){
 clearData();clearSecrets();$('mfaPanel').hidden=false;$('login').hidden=true;$('mfaSetup').hidden=true;$('mfaVerify').hidden=true;
 const data=await call('/api/admin/mfa/status');
 if(data.enrolled){$('mfaVerify').hidden=false;notice('Saisis ton code d’authentification à six chiffres.')}
 else if(data.setup_available){$('mfaSetup').hidden=false;notice('Active la double authentification avant d’accéder à la console.')}
 else notice('Activation indisponible. Vérifie la configuration de Render.');
}
async function call(path,body){
 const session=await result(auth.getSession());if(!session?.user?.id)throw Object.assign(Error('admin_denied'),{status:403});
 if(!bearer){const jwt=await result(auth.token());if(typeof jwt?.token!=='string')throw Object.assign(Error('admin_denied'),{status:403});bearer=jwt.token}
 const r=await fetch(path,{method:body?'POST':'GET',headers:{Authorization:'Bearer '+bearer,...(proof?{'X-Admin-MFA':proof}:{}),...(body?{'Content-Type':'application/json'}:{})},body:body?JSON.stringify(body):undefined,credentials:'omit',cache:'no-store',signal:AbortSignal.timeout(15000)});
 const data=await r.json();if(!r.ok)throw Object.assign(Error(data.error||'admin_unavailable'),{status:r.status});return data;
}
function cell(row,value){const td=document.createElement('td');td.textContent=value??'—';row.append(td);return td}
function list(id,items,rowFn){const root=$(id);root.replaceChildren();if(!items.length){const row=document.createElement('tr');const c=cell(row,'Aucune donnée');c.colSpan=6;root.append(row);return;}for(const i of items){const row=document.createElement('tr');rowFn(row,i);root.append(row)}}
function card(label,value){const d=document.createElement('div');d.className='card';const s=document.createElement('small');s.textContent=label;const valueEl=document.createElement('strong');valueEl.textContent=value;d.append(s,valueEl);$('cards').append(d)}
function openFreeze(id){target=id;text('freezeTarget',id);$('reason').value='';$('confirmFreeze').checked=false;$('freezeDialog').showModal()}
function render(data){
 $('login').hidden=true;$('mfaPanel').hidden=true;$('dashboard').hidden=false;
 text('environment',data.mode==='staging'?'VALIDATION · ARGENT FICTIF':'PRODUCTION');
 text('stamp','Actualisé à '+new Date().toLocaleTimeString('fr-CA'));
 const c=data.counts;$('cards').replaceChildren();
 for(const [k,v] of [['Joueurs inscrits',c.players],['Portefeuilles gelés',c.frozen],['Coins en solde',c.coins_held],['Transactions payées',c.paid],['Montant payé (hors vérification)',money(c.paid_cents)],['Paiements en attente',c.pending],['Dossiers en vérification',c.review],['Montant en vérification',money(c.review_cents)],['Nouvelles recharges',data.sales_enabled?'Actives':'En pause']])card(k,v);
 $('stripeLink').href=data.mode==='staging'?'https://dashboard.stripe.com/test/payments':'https://dashboard.stripe.com/payments';
 $('packs').replaceChildren();if(!data.pack_counts.length)text('packs','Aucun pack débloqué');for(const p of data.pack_counts){const s=document.createElement('span');s.textContent=(product[p.product]||p.product)+' : '+p.unlocked;$('packs').append(s)}
 list('players',data.players,(r,p)=>{cell(r,p.user_id);cell(r,p.balance);cell(r,p.frozen?'Gelé':'Actif').className=p.frozen?'flag':'';cell(r,date(p.created_at));const td=cell(r,'');if(!p.frozen){const b=document.createElement('button');b.type='button';b.className='secondary';b.textContent='Geler';b.onclick=()=>openFreeze(p.user_id);td.append(b)}else td.textContent='Vérification'});
 list('orders',data.orders,(r,o)=>{cell(r,o.user_id);cell(r,money(o.amount_cents));cell(r,o.coins);cell(r,(state[o.state]||o.state)+(o.risk_reason?' · '+(reason[o.risk_reason]||o.risk_reason):'')).className=o.state==='review'?'flag':'';cell(r,o.payment_intent_id);cell(r,date(o.created_at))});
 list('ledger',data.ledger,(r,l)=>{cell(r,l.user_id);cell(r,(l.kind==='purchase'?'Recharge':'Pack')+' · '+(product[l.product]||l.product));cell(r,(l.delta>0?'+':'')+l.delta);cell(r,l.balance_after);cell(r,date(l.created_at))});
 list('audits',data.audits,(r,a)=>{cell(r,a.target_user_id);cell(r,'Gel');cell(r,reason[a.reason]||a.reason);cell(r,date(a.created_at))});
 $('prev').disabled=data.page===0;$('next').disabled=!data.has_more;text('page','Page '+(data.page+1));
}
async function refresh(){render(await call('/api/admin/overview?page='+page));notice('')}
async function run(fn){if(busy)return;busy=true;try{await fn()}catch(e){
 if(e.message==='mfa_required'){try{await beginMFA()}catch{clear();notice('Reconnecte-toi pour confirmer ton identité.')}}
 else if(e.message==='mfa_code_invalid'){$('totp').value='';notice('Code incorrect, expiré ou déjà utilisé. Attends le prochain code et réessaie.')}
 else if(e.message==='mfa_setup_denied')notice('Code d’installation incorrect. Vérifie la valeur dans Render.')
 else if(e.message==='mfa_rate_limit')notice('Trop de tentatives. Attends cinq minutes avant de réessayer.')
 else if(e.message==='mfa_not_configured')notice('Double authentification non configurée. Aucun accès aux données.')
 else if(e.message==='mfa_already_enrolled'){try{await beginMFA()}catch{clear();notice('Reconnecte-toi.')}}
 else if(e.message==='admin_denied'){clear();notice('Accès réservé au propriétaire. Connecte-toi avec le compte autorisé.')}
 else if(e.message==='cannot_freeze_owner')notice('Le compte propriétaire ne peut pas être gelé depuis cette console.');
 else notice('Action non confirmée. Actualise ou réessaie.')
 }finally{busy=false}}
$('sendForm').onsubmit=e=>{e.preventDefault();run(async()=>{await result(auth.emailOtp.sendVerificationOtp({email:$('email').value.trim(),type:'sign-in'}));$('otpForm').hidden=false;notice('Si le code peut être envoyé, consulte ton courriel.')})};
$('otpForm').onsubmit=e=>{e.preventDefault();run(async()=>{await result(auth.signIn.emailOtp({email:$('email').value.trim(),otp:$('otp').value.trim()}));$('otp').value='';await beginMFA()})};
async function logout(){clear();try{await result(auth.signOut())}catch{notice('Session locale fermée. Actualise pour réessayer la déconnexion.');return;}$('otpForm').hidden=true;$('email').value='';$('otp').value='';notice('Session fermée.')}
$('logout').onclick=$('signOutLogin').onclick=$('mfaLogout').onclick=()=>run(logout);
$('mfaSetup').onsubmit=e=>{e.preventDefault();run(async()=>{bootstrap=$('bootstrap').value;$('bootstrap').value='';const d=await call('/api/admin/mfa/setup',{bootstrap});$('seed').value=d.secret;$('seedBox').hidden=false;$('mfaSetup').hidden=true;$('mfaVerify').hidden=false;notice('Ajoute la clé dans ton authentificateur puis saisis le code temporaire.')})};
$('mfaVerify').onsubmit=e=>{e.preventDefault();run(async()=>{const code=$('totp').value;$('totp').value='';const d=await call('/api/admin/mfa/verify',{code,bootstrap});proof=d.proof;bootstrap=null;$('seed').value='';$('seedBox').hidden=true;$('mfaVerify').hidden=true;expiryTimer=setTimeout(()=>run(beginMFA),d.expires_in*1000);page=0;await refresh()})};
$('refresh').onclick=()=>run(refresh);
$('prev').onclick=()=>run(async()=>{if(page>0){page--;await refresh()}});
$('next').onclick=()=>run(async()=>{page++;await refresh()});
$('cancelFreeze').onclick=()=>{$('freezeDialog').close();target=null};
$('freezeForm').onsubmit=e=>{e.preventDefault();run(async()=>{const id=target;$('freezeDialog').close();target=null;const response=await call('/api/admin/freeze',{target:id,reason:$('reason').value,confirm:$('confirmFreeze').checked});await refresh();notice(response.changed?'Portefeuille gelé et opération journalisée.':'Portefeuille déjà gelé.')})};
run(async()=>{const s=await result(auth.getSession());if(s?.user?.id)await beginMFA()});
