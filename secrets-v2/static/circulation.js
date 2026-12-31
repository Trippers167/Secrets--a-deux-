
'use strict';
/* Directed anatomical schematic. Not a patient-specific, clinical, or flow-rate model.
   Named topology informed by NHLBI and OpenStax Anatomy & Physiology 2e, ch. 19–20. */
(() => {
 const NS='http://www.w3.org/2000/svg', $=id=>document.getElementById(id);
 let model=null,language='fr',selection='',group='all',ready=false;
 const i18n={
 fr:{open:'🫀 Explorer la circulation',title:'Anatomie de Secrets à deux',subtitle:'Le réseau qui fait vivre le jeu.',all:'Tous les circuits',systemic:'Grande circulation (systémique)',pulmonary:'Petite circulation (pulmonaire)',coronary:'Circulation coronaire',heart:'Cavités et valves cardiaques',filter:'Circuit',vessel:'Choisir un vaisseau ou une valve',select:'Choisis un trajet',direction:'Sens du flux',rich:'Sang riche en oxygène',poor:'Sang pauvre en oxygène (représenté en violet bordeaux ; le sang reste rouge)',exchange:'Zone d’échange capillaire',front:'Vue de face : côté droit du corps à gauche de l’image.',note:'Schéma des principaux vaisseaux, avec projections de structures postérieures. Distances, diamètres et vitesse du flux sont illustratifs, non à l’échelle. Ce n’est pas un modèle clinique.',sources:'Références anatomiques',count:'segments dirigés',artery:'Artère : éloigne le sang du cœur',vein:'Veine : ramène le sang vers le cœur',capillary:'Microcirculation : échanges avec les tissus ou les alvéoles',valve:'Valve : empêche normalement le reflux',loading:'Chargement de la carte…',unavailable:'La carte est momentanément indisponible.',close:'Fermer',pulse:'Rythme visuel au repos : 68/min',chambers:'OD · VD · OG · VG',right:'DROITE',left:'GAUCHE',pulmonarySummary:'VD → tronc pulmonaire → artères pulmonaires → capillaires alvéolaires → quatre veines pulmonaires → OG.',systemicSummary:'VG → aorte → artères et capillaires des organes → veines → veines caves → OD.',coronarySummary:'Les coronaires naissent de la racine aortique ; la majeure partie du retour veineux rejoint l’OD par le sinus coronaire.',heartSummary:'OD → tricuspide → VD → pulmonaire ; OG → mitrale → VG → aortique.',allSummary:'Deux circuits en série et une circulation qui nourrit le muscle cardiaque. Suis un trajet : les flèches suivent le sens du sang.'},
 en:{open:'🫀 Explore circulation',title:'Secrets à deux anatomy',subtitle:'The network bringing the game to life.',all:'All circuits',systemic:'Systemic circulation',pulmonary:'Pulmonary circulation',coronary:'Coronary circulation',heart:'Heart chambers and valves',filter:'Circuit',vessel:'Choose a vessel or valve',select:'Choose a pathway',direction:'Flow direction',rich:'Oxygen-rich blood',poor:'Oxygen-poor blood (burgundy-purple coding; blood itself remains red)',exchange:'Capillary exchange',front:'Front view: the body’s right is on the image’s left.',note:'Schematic of major vessels, including projected posterior structures. Distances, diameters and flow speed are illustrative, not to scale. Not a clinical model.',sources:'Anatomical references',count:'directed segments',artery:'Artery: carries blood away from the heart',vein:'Vein: returns blood toward the heart',capillary:'Microcirculation: tissue or alveolar exchange',valve:'Valve: normally prevents backflow',loading:'Loading the map…',unavailable:'The map is temporarily unavailable.',close:'Close',pulse:'Visual resting rhythm: 68/min',chambers:'RA · RV · LA · LV',right:'RIGHT',left:'LEFT',pulmonarySummary:'RV → pulmonary trunk → pulmonary arteries → alveolar capillaries → four pulmonary veins → LA.',systemicSummary:'LV → aorta → arteries and organ capillaries → veins → venae cavae → RA.',coronarySummary:'Coronary arteries arise at the aortic root; most venous return enters the RA via the coronary sinus.',heartSummary:'RA → tricuspid → RV → pulmonary valve; LA → mitral → LV → aortic valve.',allSummary:'Two circuits in series and a circulation supplying the myocardium. Follow a pathway: arrows follow blood direction.'},
 es:{open:'🫀 Explorar la circulación',title:'Anatomía de Secrets à deux',subtitle:'La red que da vida al juego.',all:'Todos los circuitos',systemic:'Circulación sistémica',pulmonary:'Circulación pulmonar',coronary:'Circulación coronaria',heart:'Cavidades y válvulas cardíacas',filter:'Circuito',vessel:'Elige un vaso o una válvula',select:'Elige un trayecto',direction:'Dirección del flujo',rich:'Sangre rica en oxígeno',poor:'Sangre pobre en oxígeno (representada en granate violeta; la sangre sigue siendo roja)',exchange:'Intercambio capilar',front:'Vista anterior: el lado derecho del cuerpo está a la izquierda de la imagen.',note:'Esquema de vasos principales, con proyección de estructuras posteriores. Distancias, diámetros y velocidad son ilustrativos, no a escala. No es un modelo clínico.',sources:'Referencias anatómicas',count:'segmentos dirigidos',artery:'Arteria: lleva la sangre desde el corazón',vein:'Vena: devuelve sangre al corazón',capillary:'Microcirculación: intercambio tisular o alveolar',valve:'Válvula: normalmente impide el reflujo',loading:'Cargando el mapa…',unavailable:'El mapa no está disponible temporalmente.',close:'Cerrar',pulse:'Ritmo visual en reposo: 68/min',chambers:'AD · VD · AI · VI',right:'DERECHA',left:'IZQUIERDA',pulmonarySummary:'VD → tronco pulmonar → arterias pulmonares → capilares alveolares → cuatro venas pulmonares → AI.',systemicSummary:'VI → aorta → arterias y capilares de órganos → venas → venas cavas → AD.',coronarySummary:'Las coronarias nacen en la raíz aórtica; la mayor parte del retorno venoso llega a la AD por el seno coronario.',heartSummary:'AD → tricúspide → VD → pulmonar; AI → mitral → VI → aórtica.',allSummary:'Dos circuitos en serie y una circulación para el miocardio. Sigue un trayecto: las flechas indican la dirección de la sangre.'}
 };
 const w=k=>i18n[language][k]||i18n.fr[k]||k, label=o=>o.name[language]||o.name.fr;
 function svg(tag,attrs={}){const el=document.createElementNS(NS,tag);for(const [k,v] of Object.entries(attrs))el.setAttribute(k,String(v));return el}
 function pathData(edge){
  const start=model.nodes[edge.from],end=model.nodes[edge.to],pts=[[start.x,start.y],...edge.via,[end.x,end.y]];
  if(pts.length===2)return 'M '+pts[0].join(' ')+' L '+pts[1].join(' ');
  let d='M '+pts[0].join(' ');
  for(let i=0;i<pts.length-1;i++){const p0=pts[Math.max(0,i-1)],p1=pts[i],p2=pts[i+1],p3=pts[Math.min(pts.length-1,i+2)];const c1=[p1[0]+(p2[0]-p0[0])/6,p1[1]+(p2[1]-p0[1])/6],c2=[p2[0]-(p3[0]-p1[0])/6,p2[1]-(p3[1]-p1[1])/6];d+=' C '+c1.map(v=>v.toFixed(2)).join(' ')+' '+c2.map(v=>v.toFixed(2)).join(' ')+' '+p2.join(' ')}
  return d;
 }
 const edgePath=(edge,klass,attrs={})=>svg('path',{d:pathData(edge),class:klass,'data-edge':edge.id,'data-circuit':edge.circuit,'data-kind':edge.kind,'data-oxygen':edge.oxygen,'stroke-width':edge.width,'vector-effect':'non-scaling-stroke',pathLength:100,...attrs});
 function background(){
  const bg=$('circulation');bg.replaceChildren();
  const walls=svg('g',{class:'vessel-wall'}),lines=svg('g',{class:'vessel-lumen'}),flow=svg('g',{class:'vessel-flow'});
  for(const edge of model.edges){
   if(edge.kind==='valve')continue;
   walls.append(edgePath(edge,'vessel-base',{'stroke-width':edge.width+1.1}));
   lines.append(edgePath(edge,'vessel-line '+edge.oxygen));
   if(edge.width>=3.1&&edge.kind!=='capillary'){
    const p=edgePath(edge,'blood-pulse '+edge.oxygen+' '+(edge.kind==='vein'?'venous-flow':'arterial-flow'),{'stroke-width':Math.max(1.1,edge.width*.42)});
    p.style.animationDelay=(-((model.nodes[edge.from].y%180)/180)*.88).toFixed(2)+'s';flow.append(p);
   }
  }
  bg.append(walls,lines,flow);
 }
 function silhouette(map){
  const group=svg('g',{class:'anatomy-outline'});
  // An anterior schematic. The posterior vessels are projected onto this plane.
  group.append(svg('path',{d:'M268 66 Q252 50 255 29 Q256 3 300 4 Q344 3 345 29 Q348 50 332 66 L333 83 Q372 84 406 103 Q430 124 441 167 L467 257 L505 386 Q515 410 505 443 L482 451 L455 419 L420 333 L383 237 L366 310 Q365 375 381 427 Q386 472 379 536 L365 696 L374 857 L392 950 Q390 976 356 978 L326 971 L313 814 L301 563 L287 814 L274 971 L244 978 Q210 976 208 950 L226 857 L235 696 L221 536 Q214 473 219 427 Q235 375 234 310 L217 237 L180 333 L145 419 L118 451 L95 443 Q85 410 95 386 L133 257 L159 167 Q170 124 194 103 Q228 84 267 83 Z'}));
  group.append(svg('path',{d:'M250 111 C218 96 191 119 190 153 C188 191 199 226 232 233 C248 217 250 193 252 171Z',class:'anatomy-lung'}));
  group.append(svg('path',{d:'M350 111 C382 96 409 119 410 153 C412 191 401 226 368 233 C352 217 350 193 348 171Z',class:'anatomy-lung'}));
  for(const [x,y,rx,ry,c] of [[223,348,24,22,'anatomy-kidney'],[377,348,24,22,'anatomy-kidney'],[235,298,42,24,'anatomy-viscera'],[367,295,24,18,'anatomy-viscera'],[315,367,43,45,'anatomy-viscera']])group.append(svg('ellipse',{cx:x,cy:y,rx,ry,class:c}));
  map.append(group);
 }
 function drawMap(){
  if(!model)return;
  const map=$('anatomyMap');map.replaceChildren();
  const closeup=['pulmonary','coronary','heart'].includes(group);
  map.setAttribute('viewBox',closeup?'178 74 245 166':'0 0 600 1000');
  map.classList.toggle('closeup',closeup);
  const defs=svg('defs'),marker=svg('marker',{id:'anatomyArrow',markerWidth:5,markerHeight:5,refX:4.2,refY:2.5,orient:'auto',markerUnits:'strokeWidth'});marker.append(svg('path',{d:'M0 0 L5 2.5 L0 5 Z',fill:'#fcecf3'}));defs.append(marker);map.append(defs);silhouette(map);
  const low=svg('g'),main=svg('g'),highlight=svg('g'),chambers=svg('g',{class:'anatomy-chambers'});
  const selected=model.edges.find(e=>e.id===selection),chosen=selected?model.edges.filter(e=>e.circuit===selected.circuit&&e.name.fr===selected.name.fr):[];
  for(const edge of model.edges){
   const visible=group==='all'||edge.circuit===group||((group==='pulmonary'||group==='coronary')&&edge.circuit==='heart');
   const p=edgePath(edge,'anatomy-path '+edge.oxygen+(visible?'':' anatomy-muted'),{'stroke-width':Math.max(1,edge.width*.62)});
   if(!visible){low.append(p);continue}
   const title=svg('title');title.textContent=label(edge);p.append(title);p.addEventListener('click',()=>{selection=edge.id;$('vesselSelect').value=uniqueId(edge);renderDetails();drawMap()});
   main.append(p);
   if(chosen.some(x=>x.id===edge.id)){
    highlight.append(edgePath(edge,'anatomy-selected '+edge.oxygen,{'stroke-width':Math.max(2.4,edge.width*.95),'marker-end':'url(#anatomyArrow)'}));
    highlight.append(edgePath(edge,'anatomy-moving',{'stroke-width':Math.max(1.2,edge.width*.55)}));
   }
  }
  map.append(low);
  const abbrev={fr:['OD','VD','OG','VG'],en:['RA','RV','LA','LV'],es:['AD','VD','AI','VI']}[language];['ra','rv','la','lv'].forEach((id,j)=>{const q=model.nodes[id];chambers.append(svg('circle',{cx:q.x,cy:q.y,r:closeup?10:8,class:j<2?'poor':'rich'}));const txt=svg('text',{x:q.x,y:q.y+3,'text-anchor':'middle',class:'chamber-label'});txt.textContent=abbrev[j];chambers.append(txt)});map.append(main,chambers,highlight);
  const orient=svg('g',{class:'anatomy-orientation'});if(!closeup){for(const [x,key] of [[173,'right'],[427,'left']]){const tx=svg('text',{x,y:23,'text-anchor':'middle'});tx.textContent=w(key);orient.append(tx)}map.append(orient)}
 }
 function uniqueId(edge){return model.edges.find(x=>x.circuit===edge.circuit&&x.name.fr===edge.name.fr).id}
 function buildSelect(){
  const dropdown=$('vesselSelect'),prev=model.edges.find(e=>e.id===selection);dropdown.replaceChildren();const empty=document.createElement('option');empty.value='';empty.textContent=w('select');dropdown.append(empty);
  const seen=new Set();for(const key of ['heart','pulmonary','coronary','systemic']){if(group!=='all'&&group!==key)continue;const cat=document.createElement('optgroup');cat.label=w(key);const edges=model.edges.filter(e=>e.circuit===key).sort((a,b)=>label(a).localeCompare(label(b),language));for(const edge of edges){const k=edge.circuit+'|'+edge.name.fr;if(seen.has(k))continue;seen.add(k);const opt=document.createElement('option');opt.value=edge.id;opt.textContent=label(edge);cat.append(opt)}dropdown.append(cat)}
  if(prev&&(group==='all'||prev.circuit===group)){dropdown.value=uniqueId(prev);}else{selection='';dropdown.value=''}
 }
 function renderDetails(){
  if(!model)return;
  const detail=$('anatomyDetail');detail.replaceChildren();const edge=model.edges.find(e=>e.id===selection);
  if(!edge){detail.textContent=w(group+'Summary');return}
  const heading=document.createElement('strong');heading.textContent=label(edge);detail.append(heading);
  const body=document.createElement('p');body.textContent=w(edge.kind)+' · '+w(edge.oxygen);detail.append(body);
  const chosen=model.edges.filter(x=>x.circuit===edge.circuit&&x.name.fr===edge.name.fr);
  const links=document.createElement('ul');for(const x of chosen.slice(0,8)){const li=document.createElement('li');li.textContent=label(model.nodes[x.from])+' → '+label(model.nodes[x.to]);links.append(li)}detail.append(links);
 }
 function translate(){
  document.querySelectorAll('[data-anatomy]').forEach(el=>el.textContent=w(el.dataset.anatomy));
  $('anatomyClose').setAttribute('aria-label',w('close'));
  const filter=$('circuitFilter');for(const opt of filter.options)opt.textContent=w(opt.value);
  $('anatomyCount').textContent=model?model.edges.length+' '+w('count')+' · '+w('pulse'):w('loading');
  if(model){buildSelect();if($('anatomyDialog').open){renderDetails();drawMap()}}
 }
 function setLanguage(lang){if(i18n[lang])language=lang;translate()}
 function init(){
  $('anatomyOpen').onclick=()=>{$('settingsDialog').close();$('anatomyDialog').showModal();if(model){buildSelect();renderDetails();drawMap()}};
  $('anatomyClose').onclick=()=>{$('anatomyDialog').close();$('settingsDialog').showModal()};
  $('circuitFilter').onchange=e=>{group=e.target.value;selection='';if(model){buildSelect();renderDetails();drawMap()}};
  $('vesselSelect').onchange=e=>{selection=e.target.value;renderDetails();drawMap()};
  translate();
  fetch('/circulation.json').then(r=>{if(!r.ok)throw Error('circulation');return r.json()}).then(data=>{model=data;background();ready=true;$('circulation').dataset.ready='true';translate();if($('anatomyDialog').open){renderDetails();drawMap()}}).catch(()=>{$('anatomyCount').textContent=w('unavailable')});
 }
 function openPath(circuit,edgeId){group=['all','systemic','pulmonary','coronary','heart'].includes(circuit)?circuit:'all';selection=edgeId||'';$('circuitFilter').value=group;if($('settingsDialog').open)$('settingsDialog').close();if(!$('anatomyDialog').open)$('anatomyDialog').showModal();if(model){buildSelect();renderDetails();drawMap()}}
 window.GameCirculation={setLanguage,openPath};init();
})();