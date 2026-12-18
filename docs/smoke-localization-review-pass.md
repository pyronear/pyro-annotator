# Passe de revue des boîtes fumée (Localize)

Guide pour refaire une passe de correction des bounding boxes sur
`https://annotator.pyronear.org/localize`, tel que fait en novembre 2026
(≈160 objets feu de forêt). Écrit pour être suivi par Claude dans le navigateur
intégré, mais les règles valent aussi pour une passe à la main.

## Règle absolue

**Ne jamais soumettre une alerte.** La passe ne fait que corriger et confirmer
les boîtes ; c'est Mateo qui vérifie puis clique sur *Submit*.
Dans le cockpit, `Entrée` ouvre la fenêtre « Accept the model's boxes » et un
second `Entrée` accepte : cette séquence ne soumet jamais. Ne pas cliquer sur le
bouton vert *Submit* ni sur *Skip alert*.

Toutes les écritures passent par l'interface (clavier / souris). L'API n'est
utilisée qu'en lecture.

## Règles d'annotation (décidées avec Mateo)

| Situation | Décision |
|---|---|
| Boîte du modèle correcte | L'accepter telle quelle. |
| Boîte mal placée ou trop large | La remplacer : boîte *Engine* si elle est meilleure, sinon boîte tracée à la main. |
| Forme de la boîte | Serrée sur le panache visible. |
| Traînée qui dérive | Ne boxer que le panache dense rattaché au foyer, pas la traînée diffuse détachée. |
| Frame où on ne voit pas clairement la fumée | « Non visible » (`Suppr`), **même si le modèle a détecté quelque chose**. Mieux vaut peu de boîtes que de la fausse fumée. |
| Fumée très légère au début ou à la fin | Effacer la frame si elle n'est pas nette. |
| Boîte figée du moteur **en fin de séquence** (confiance 0, mêmes coordonnées qu'à la frame d'avant ou d'après, jusqu'à la dernière frame) | Le modèle ne voit plus la fumée, le moteur a gardé sa dernière boîte. Elle n'encadre en général plus rien : « Non visible » (`Suppr`), sauf si la fumée est nette dans la planche. Une boîte figée **au milieu** de la séquence encadre souvent encore la fumée : la traiter comme une boîte normale. Voir « Boîtes figées » plus bas. |
| Flag « missed smoke » | Chercher la 2e fumée et créer un objet (`Missed smoke? Yes` → `Add object`). Les `others_bboxes` de la détection indiquent où regarder. |
| Deux objets = même fumée, instants différents | Les laisser séparés (un objet importé ne peut être ni supprimé ni fusionné). |
| Deux objets = même fumée sur les mêmes frames | Garder un objet complet, effacer toutes les frames de l'autre, et le signaler. |
| Fumée de type « autre » / industrielle | Rien à faire : seul le feu de forêt est localisé. |
| Doute sur la nature (poussière, vapeur, nuage) | Ne pas trancher seul : laisser intact et demander. |

## Déroulé

1. **Connexion.** Mateo se connecte lui-même dans le panneau navigateur (ne pas
   taper le mot de passe).
2. **Lister le travail** avec le script « file » ci-dessous : il renvoie les
   objets feu de forêt dont toutes les frames n'ont pas encore de décision.
   Relancer ce script à la fin : de nouvelles séquences peuvent arriver pendant
   la passe.
3. **Regarder chaque objet en planche** (script `sheet`) avant de toucher quoi
   que ce soit. Regarder tout le recadrage, pas seulement l'intérieur de la
   boîte : la fumée est parfois juste à côté.
4. **Corriger dans l'éditeur**, frame par frame (raccourcis plus bas).
5. **Accepter le reste** depuis le cockpit : `Entrée`, `Entrée`.
6. **Vérifier** avec le script `chk` (toutes les frames ont une décision) puis
   avec le script « file » (plus rien en attente).
7. **Rendre compte** : par alerte, combien de boîtes gardées / effacées /
   redessinées, et la liste des cas où la décision n'a pas été prise seul.

## URLs

- Cockpit d'un objet : `/localize/<seqPrincipale>/object/<seqObjet>?order_by=temporal_model_score&order_direction=desc`
- Éditeur sur une frame : même URL avec `/<detectionId>` après `<seqObjet>`.
- `<seqPrincipale>` est le plus petit `sequence_id` des objets de l'alerte.
- API (lecture) : `https://annotationapi.pyronear.org/api/v1`, jeton dans
  `localStorage['auth-store'].state.token`.

## Raccourcis

| Où | Touche | Effet |
|---|---|---|
| Cockpit | `Entrée` puis `Entrée` | Accepte les boîtes du modèle restantes (ne soumet pas). |
| Éditeur | `←` / `→` | Frame précédente / suivante. |
| Éditeur | `Suppr` | Frame « non visible ». |
| Éditeur | `r` | Remet le zoom à zéro (à faire après chaque changement de frame avant de tracer). |
| Éditeur | glisser sur l'image | Trace une boîte manuelle qui remplace celle de la frame. |
| Éditeur | clic sur « Engine » (colonne de droite) | Prend la boîte du détecteur caméra. |

## Scripts (console de la page, lecture seule)

Les stocker dans `sessionStorage` : un rechargement de page efface `window.*`,
il faut donc ré-évaluer après chaque navigation
(`window.__chk = eval('(' + sessionStorage.getItem('__chkSrc') + ')')`).

### File : objets restant à traiter

```js
const tok = JSON.parse(localStorage['auth-store']).state.token;
const B = 'https://annotationapi.pyronear.org/api/v1';
const g = async u => (await fetch(B + u, {headers: {Authorization: 'Bearer ' + tok}})).json();
let items = [];
for (let p = 1; p < 20; p++) {
  const q = await g('/sequences/localization-queue?page=' + p + '&size=100&order_by=temporal_model_score&order_direction=desc');
  items = items.concat(q.items || []);
  if (p >= (q.pages || 1)) break;
}
const bad = [];
const work = async l => {
  const d = await g('/detections/?sequence_id=' + l.sequence_id + '&page=1&size=1');
  const a = await g('/annotations/detections/?sequence_id=' + l.sequence_id + '&page=1&size=1');
  if ((a.total || 0) < (d.total || 0)) bad.push([l.sequence_id, l.smoke_types.join('+'), l.processing_stage, a.total, d.total]);
};
const lanes = items.flatMap(a => a.lanes);
for (let i = 0; i < lanes.length; i += 8) await Promise.all(lanes.slice(i, i + 8).map(work));
JSON.stringify({alerts: items.length, lanes: lanes.length, bad});
```

Un objet `other` au stade `annotated` avec 0 annotation est normal (pas de
localisation due). Le champ `annotated_detections` de la file n'est pas fiable
pour ce contrôle ; compter les annotations comme ci-dessus.

### `chk` : décisions enregistrées par objet

```js
sessionStorage.setItem('__chkSrc', `async (ids) => {
  const tok = JSON.parse(localStorage.getItem('auth-store')).state.token;
  const H = {Authorization: 'Bearer ' + tok};
  const base = 'https://annotationapi.pyronear.org/api/v1';
  const out = [];
  for (const s of ids) {
    const r = await fetch(base + '/annotations/detections/?sequence_id=' + s + '&page=1&size=100', {headers: H}).then(r => r.json());
    const a = await fetch(base + '/annotations/sequences/?sequence_id=' + s + '&page=1&size=10', {headers: H}).then(r => r.json());
    const org = {};
    r.items.forEach(x => {
      const i = (x.annotation?.annotation || []).filter(i => i.false_positive_type == null);
      const k = i.length ? (i[0].origin || 'human') : 'cleared';
      org[k] = (org[k] || 0) + 1;
    });
    out.push(s + ':' + r.items.length + JSON.stringify(org)
      + (a.items[0].processing_stage == 'seq_annotation_done' ? '' : ' STAGE=' + a.items[0].processing_stage));
  }
  return out.join(' ');
}`);
```

Sortie : `1272:20{"auto":14,"cleared":1,"engine":4,"human":1}` = 20 frames
décidées, par origine. Un `STAGE=` affiché signale un objet qui n'est plus au
stade attendu (par exemple soumis).

### `sheet` : planche de vignettes recadrées avec les boîtes

```js
sessionStorage.setItem('__sheetSrc', `async (seqId, opts={}) => {
  const tok = JSON.parse(localStorage.getItem('auth-store')).state.token;
  const H = {Authorization: 'Bearer '+tok};
  const base = 'https://annotationapi.pyronear.org/api/v1';
  const j = u => fetch(base+u,{headers:H}).then(r=>r.json());
  const dets = (await j('/detections/?sequence_id='+seqId+'&order_by=recorded_at&order_direction=asc&page=1&size=100')).items;
  const anns = (await j('/annotations/detections/?sequence_id='+seqId+'&page=1&size=100')).items;
  const seqAnn = (await j('/annotations/sequences/?sequence_id='+seqId+'&page=1&size=10')).items[0];
  const prop = {}; (seqAnn?.annotation?.sequences_bbox||[]).forEach(sb=>sb.bboxes.forEach(b=>{prop[b.detection_id]=b.xyxyn}));
  const com = {}; anns.forEach(a=>{com[a.detection_id]=a});
  const urls = await Promise.all(dets.map(d=>j('/detections/'+d.id+'/url').then(r=>r.url)));
  const boxes = dets.map(d=>{ const a = com[d.id]; const items = a ? (a.annotation?.annotation||[]).filter(i=>i.false_positive_type==null) : null;
    return {id:d.id, prop:prop[d.id]||null, auto:(d.auto_predictions?.predictions||[]).map(p=>p.xyxyn), eng:(d.algo_predictions?.predictions||[]).map(p=>p.xyxyn), com: items ? items.map(i=>i.xyxyn) : null}; });
  let all = boxes.flatMap(b=>[b.prop,...(b.com||[]),...b.auto].filter(Boolean)); if(!all.length) all = boxes.flatMap(b=>b.eng);
  let x0=Math.min(...all.map(b=>b[0])), y0=Math.min(...all.map(b=>b[1])), x1=Math.max(...all.map(b=>b[2])), y1=Math.max(...all.map(b=>b[3]));
  const m = opts.margin ?? 0.35; let w=x1-x0, h=y1-y0; const mw=Math.max(w*m,0.03), mh=Math.max(h*m,0.03);
  x0=Math.max(0,x0-mw); x1=Math.min(1,x1+mw); y0=Math.max(0,y0-mh); y1=Math.min(1,y1+mh);
  if(opts.crop) [x0,y0,x1,y1]=opts.crop; w=x1-x0; h=y1-y0;
  const cols = opts.cols||4, from=opts.from||0, to=opts.to||boxes.length;
  const TW = Math.floor((window.innerWidth-30)/cols);
  const img0 = await new Promise(res=>{const i=new Image(); i.onload=()=>res(i); i.onerror=()=>res(null); i.src=urls[0];});
  const ar = img0 ? img0.naturalHeight/img0.naturalWidth : 9/16; const TH = Math.round(TW*(h*ar)/w);
  const filt = opts.filter || (opts.lite ? 'contrast(1.5)' : 'brightness(0.8) contrast(3.2)');
  const root = document.createElement('div'); root.style.cssText='display:flex;flex-wrap:wrap;border-bottom:4px solid red';
  const rect=(b,color,dash)=>{const e=document.createElement('div'); e.style.cssText='position:absolute;box-sizing:border-box;border:1px '+(dash?'dashed ':'solid ')+color+';left:'+((b[0]-x0)/w*TW)+'px;top:'+((b[1]-y0)/h*TH)+'px;width:'+((b[2]-b[0])/w*TW)+'px;height:'+((b[3]-b[1])/h*TH)+'px'; return e;};
  const iou=(a,p)=>{const ix=Math.max(0,Math.min(a[2],p[2])-Math.max(a[0],p[0])), iy=Math.max(0,Math.min(a[3],p[3])-Math.max(a[1],p[1])); const i=ix*iy; return i/((a[2]-a[0])*(a[3]-a[1])+(p[2]-p[0])*(p[3]-p[1])-i)};
  boxes.slice(from,to).forEach((b,k)=>{
    const t=document.createElement('div'); t.style.cssText='position:relative;overflow:hidden;width:'+TW+'px;height:'+TH+'px;outline:1px solid #444';
    const im=document.createElement('img'); im.src=urls[from+k]; im.style.cssText='filter:'+filt+';position:absolute;max-width:none;width:'+(TW/w)+'px;height:'+(TH/h)+'px;left:'+(-x0/w*TW)+'px;top:'+(-y0/h*TH)+'px'; t.appendChild(im);
    if(!opts.nobox){ if(b.com) b.com.forEach(c=>t.appendChild(rect(c,'#0f0',false))); else { let win=null; if(b.auto.length){ win=b.auto[0]; if(b.prop){ let best=-1; b.auto.forEach(a=>{const v=iou(a,b.prop); if(v>best){best=v;win=a}}); } b.auto.filter(a=>a!==win).forEach(a=>t.appendChild(rect(a,'#f0f',true))); t.appendChild(rect(win,'#3cf',true)); } else if(b.eng.length){ t.appendChild(rect(b.eng[0],'#fa0',true)); } } }
    const l=document.createElement('div'); l.textContent=(from+k+1)+(b.com?(b.com.length?' C':' X'):''); l.style.cssText='position:absolute;left:1px;top:0;font:bold 11px monospace;color:#ff0;text-shadow:0 0 2px #000'; t.appendChild(l); root.appendChild(t);
  });
  await Promise.all([...root.querySelectorAll('img')].map(i=>i.complete?1:new Promise(r=>{i.onload=i.onerror=r})));
  return {root, info: seqId+' '+boxes.length+'f crop='+[x0,y0,x1,y1].map(v=>v.toFixed(3))+' | '+boxes.map((b,i)=>(i+1)+':'+b.id+(b.com?(b.com.length?'C':'X'):'')+'a'+b.auto.length+'e'+b.eng.length).join(' ')};
}`);

sessionStorage.setItem('__mSrc', `async (specs) => {
  const f = eval('('+sessionStorage.getItem('__sheetSrc')+')');
  document.getElementById('__wrap')?.remove();
  const w=document.createElement('div'); w.id='__wrap';
  w.style.cssText='position:fixed;inset:0;z-index:99999;background:#000;overflow:auto';
  document.body.appendChild(w); const out=[];
  for (const s of specs) { const [id,opts] = Array.isArray(s)?s:[s,{}]; const r = await f(id,opts||{}); w.appendChild(r.root); out.push(r.info); }
  await Promise.all([...w.querySelectorAll('img')].map(i=>i.decode().catch(e=>0)));
  w.style.transform='translateZ(0)'; return out.join(' ## ');
}`);
```

Utilisation :

```js
window.__m = eval('(' + sessionStorage.getItem('__mSrc') + ')');
await window.__m([[1272, {cols: 4, margin: 0.12, from: 0, to: 12}]]);
document.getElementById('__wrap')?.remove();   // retirer la planche
```

- Couleurs : vert plein = boîte enregistrée, cyan pointillé = boîte du modèle
  retenue, orange = boîte Engine, magenta = autres boîtes du modèle.
  Étiquette `C` = enregistrée, `X` = effacée.
- `from` est exclu, `to` inclus : `from: 0, to: 12` affiche les frames 1 à 12.
- Options : `cols`, `margin`, `crop: [x0, y0, x1, y1]`, `filter`, `lite`, `nobox`.
- 12 vignettes par planche au maximum (4 colonnes), sinon on ne voit rien.
- Filtres utiles : défaut `brightness(0.8) contrast(3.2)` ; fumée pâle sur ciel
  `brightness(0.7–0.8) contrast(3.5–4.5)` ; scène sombre ou forêt `lite: 1` ou
  `brightness(1.8) contrast(1.6)`. Une planche toute noire ou toute blanche est
  un problème de filtre, pas une scène de nuit : réessayer avec un autre.
- La sortie texte liste `frame:detectionId` suivi de `C`/`X`, du nombre de
  boîtes modèle (`a`) et Engine (`e`).

## Boîtes figées du moteur

Quand le détecteur perd la fumée, le moteur garde sa dernière boîte sur les
frames suivantes avec une confiance de 0.0 et exactement les mêmes
coordonnées. Exemple : seq 1294 (alerte 52492), les 3 dernières frames ont la
boîte `0.613, 0.381, 0.664, 0.469` et ne montrent plus rien.

Ce qu'on a mesuré en décembre 2026 sur toute la file Localize (265 alertes,
314 objets, 4828 frames) avec le visualiseur plus bas :

- 366 frames ont une boîte figée (confiance 0, mêmes coordonnées qu'une
  frame voisine). **130 sont en fin de séquence** : la boîte n'encadre plus
  rien sur les exemples regardés (seq 1294, 1239, 1814, 1367).
- **236 sont au milieu ou au début** : elles encadrent souvent une fumée bien
  visible (seq 1845 frames 4, 5, 8 et 10 ; seq 1277 frames 4 et 5). Les
  traiter comme des boîtes normales.
- Boîte répétée **avec confiance > 0** : presque toujours une vraie fumée.
  Ce n'est pas une boîte figée, ne pas y toucher.
- Les mesures de contraste (Michelson, RMS, Weber boîte/anneau, texture
  passe-haut, corrélation avec la frame d'origine) ne séparent pas les cas :
  l'horizon et les arbres faussent les scores. **Ne pas décider au
  contraste, décider à l'œil** sur la planche (`sheet`, filtres plus haut).

Depuis la PR pyronear/pyro-annotator#445, l'import retire les boîtes figées
de fin de séquence. Les séquences importées avant n'ont pas été nettoyées :
il faut les traiter à la main avec la règle du tableau.

Repérer les frames figées d'un objet (lecture seule) :

```js
const tok = JSON.parse(localStorage['auth-store']).state.token;
const g = async u => (await fetch('https://annotationapi.pyronear.org/api/v1' + u, {headers: {Authorization: 'Bearer ' + tok}})).json();
const seq = 1294;
const ds = (await g('/detections/?sequence_id=' + seq + '&order_by=recorded_at&order_direction=asc&page=1&size=100')).items;
const bx = ds.map(d => (d.algo_predictions?.predictions || []).map(p => [...p.xyxyn, p.confidence]));
const same = (a, b) => a.slice(0, 4).every((v, k) => v === b[k]);
const st = ds.map((d, i) => ({frame: i + 1, id: d.id, stale: bx[i].some(b => b[4] === 0 &&
  [bx[i - 1], bx[i + 1]].some(n => (n || []).some(q => same(b, q))))}));
for (let i = st.length - 1, t = true; i >= 0; i--) st[i].fin = t = t && st[i].stale;
st.filter(x => x.stale);   // fin: true = boîte figée en fin de séquence
```

Le numéro `frame` est celui de la planche `sheet`. Une frame listée n'est pas
effacée d'office : la regarder d'abord.

### Visualiseur de toute la file

Une page par-dessus l'annotateur avec tous les objets de la file Localize qui
ont des boîtes figées : bord rouge = figée en fin de séquence (ce que l'import
retire), orange = figée au milieu (gardée), vert = boîte normale. Clic sur une
vignette = ouvre la frame dans l'éditeur. Compter environ une minute.

```js
window.__hb = async (opts = {}) => {
  const tok = JSON.parse(localStorage.getItem('auth-store')).state.token;
  const H = {Authorization: 'Bearer ' + tok};
  const B = 'https://annotationapi.pyronear.org/api/v1';
  const j = u => fetch(B + u, {headers: H}).then(r => r.json());
  const pool = async (xs, n, f) => { let i = 0; await Promise.all(Array.from({length: n}, async () => { while (i < xs.length) { const k = i++; xs[k] = await f(xs[k]); } })); return xs; };

  let alerts = [];
  for (let p = 1; p < 30; p++) {
    const q = await j('/sequences/localization-queue?page=' + p + '&size=100&order_by=temporal_model_score&order_direction=desc');
    alerts = alerts.concat(q.items || []);
    if (p >= (q.pages || 1)) break;
  }
  const lanes = alerts.flatMap(a => {
    const primary = Math.min(...a.lanes.map(l => l.sequence_id));
    return a.lanes.map(l => ({seq: l.sequence_id, primary, types: (l.smoke_types || []).join('+'), score: a.temporal_model_score}));
  });

  const same = (a, b) => a.slice(0, 4).every((v, k) => v === b[k]);
  await pool(lanes, 10, async l => {
    const ds = (await j('/detections/?sequence_id=' + l.seq + '&order_by=recorded_at&order_direction=asc&page=1&size=100')).items || [];
    const bx = ds.map(d => (d.algo_predictions?.predictions || []).map(p => [...p.xyxyn, p.confidence]));
    l.frames = ds.map((d, i) => {
      const nb = [bx[i - 1], bx[i + 1]];
      const stale = bx[i].filter(b => b[4] === 0 && nb.some(n => (n || []).some(q => same(b, q))));
      return {id: d.id, boxes: bx[i], stale, dropped: stale.length > 0 && stale.length === bx[i].length};
    });
    // trailing = this frame and every later frame carry a held box
    for (let i = l.frames.length - 1, tail = true; i >= 0; i--) { tail = tail && l.frames[i].stale.length > 0; l.frames[i].trail = tail; }
    l.nDropped = l.frames.filter(f => f.stale.length).length;
    l.nTrail = l.frames.filter(f => f.trail).length;
    return l;
  });

  const hit = lanes.filter(l => l.nDropped);
  const todo = hit.flatMap(l => l.frames);
  await pool(todo.slice(), 12, async f => { f.url = (await j('/detections/' + f.id + '/url')).url; return f; });

  const nFrames = lanes.reduce((s, l) => s + l.frames.length, 0);
  const nDrop = lanes.reduce((s, l) => s + l.nDropped, 0);
  const nTrail = lanes.reduce((s, l) => s + l.nTrail, 0);

  document.getElementById('__hb')?.remove();
  const w = document.createElement('div'); w.id = '__hb';
  w.style.cssText = 'position:fixed;inset:0;z-index:99999;background:#111;color:#eee;overflow:auto;font:13px system-ui;padding:12px';
  document.body.appendChild(w);
  const filters = {normal: 'none', fort: 'brightness(0.8) contrast(3.2)', sombre: 'brightness(1.8) contrast(1.6)'};
  w.innerHTML = `<div style="position:sticky;top:-12px;background:#111;padding:8px 0;z-index:2;border-bottom:1px solid #333">
    <b>Boîtes figées du moteur — file Localize</b> ·
    ${alerts.length} alertes, ${lanes.length} objets, ${nFrames} frames ·
    ${nDrop} frames figées sur ${hit.length} objets, dont <span style="color:#f55">${nTrail} en fin de séquence</span> et <span style="color:#fa0">${nDrop - nTrail} au milieu</span> ·
    <button id="__hbtrail" style="color:#000">fin de séquence seulement</button>
    filtre image : ${Object.keys(filters).map(k => `<button data-f="${k}" style="margin:0 2px;color:#000">${k}</button>`).join('')}
    <button id="__hbclose" style="float:right;color:#000">Fermer</button>
    <div style="color:#999;margin-top:4px">Bord <span style="color:#f55">rouge</span> = boîte figée en fin de séquence · <span style="color:#fa0">orange</span> = boîte figée au milieu · <span style="color:#4c4">vert</span> = boîte normale.
    Boîte jaune = boîte du moteur. Clic sur une vignette = ouvre la frame dans l'éditeur.</div></div>`;
  w.querySelector('#__hbclose').onclick = () => w.remove();
  w.querySelector('#__hbtrail').onclick = () => w.querySelectorAll('[data-trail]').forEach(r => { if (r.dataset.trail === '0') r.style.display = r.style.display ? '' : 'none'; });
  w.querySelectorAll('[data-f]').forEach(b => b.onclick = () => w.querySelectorAll('img').forEach(i => i.style.filter = filters[b.dataset.f]));

  const TW = opts.tw || 170;
  for (const l of hit.sort((a, b) => b.nDropped - a.nDropped)) {
    const all = l.frames.flatMap(f => f.boxes);
    let x0 = Math.min(...all.map(b => b[0])), y0 = Math.min(...all.map(b => b[1])), x1 = Math.max(...all.map(b => b[2])), y1 = Math.max(...all.map(b => b[3]));
    const mw = Math.max((x1 - x0) * 0.5, 0.03), mh = Math.max((y1 - y0) * 0.5, 0.03);
    x0 = Math.max(0, x0 - mw); x1 = Math.min(1, x1 + mw); y0 = Math.max(0, y0 - mh); y1 = Math.min(1, y1 + mh);
    const cw = x1 - x0, ch = y1 - y0, TH = Math.round(TW * (ch * 9 / 16) / cw);
    const row = document.createElement('div'); row.style.cssText = 'margin:14px 0'; row.dataset.trail = l.nTrail ? '1' : '0';
    row.innerHTML = `<div style="margin-bottom:4px"><a style="color:#8cf" target="_blank" href="/localize/${l.primary}/object/${l.seq}">seq ${l.seq}</a>
      · ${l.types || '?'} · ${l.frames.length} frames · <span style="color:#f55">${l.nTrail} en fin</span> · <span style="color:#fa0">${l.nDropped - l.nTrail} au milieu</span>
      · score ${l.score == null ? '—' : l.score.toFixed(2)}</div>`;
    const strip = document.createElement('div'); strip.style.cssText = 'display:flex;flex-wrap:wrap;gap:4px';
    l.frames.forEach((f, i) => {
      const t = document.createElement('a'); t.href = `/localize/${l.primary}/object/${l.seq}/${f.id}`; t.target = '_blank';
      const col = f.trail ? '#f33' : f.stale.length ? '#fa0' : '#3c3';
      t.style.cssText = `position:relative;display:block;overflow:hidden;width:${TW}px;height:${TH}px;outline:3px solid ${col}`;
      t.innerHTML = `<img loading="lazy" src="${f.url}" style="position:absolute;max-width:none;filter:${filters.normal};width:${TW / cw}px;height:${TH / ch}px;left:${-x0 / cw * TW}px;top:${-y0 / ch * TH}px">`
        + f.boxes.map(b => `<div style="position:absolute;border:1px ${f.stale.some(s => same(s, b)) ? 'dashed' : 'solid'} #ff0;left:${(b[0] - x0) / cw * TW}px;top:${(b[1] - y0) / ch * TH}px;width:${(b[2] - b[0]) / cw * TW}px;height:${(b[3] - b[1]) / ch * TH}px"></div>`).join('')
        + `<div style="position:absolute;left:2px;top:0;font:bold 11px monospace;color:#ff0;text-shadow:0 0 2px #000">${i + 1} ${f.boxes.map(b => b[4].toFixed(2)).join(',')}</div>`;
      strip.appendChild(t);
    });
    row.appendChild(strip); w.appendChild(row);
  }
  window.__hbData = lanes;
  return {alerts: alerts.length, lanes: lanes.length, frames: nFrames, stale: nDrop, trailing: nTrail, lanesHit: hit.length};
};
sessionStorage.setItem('__hbSrc', window.__hb.toString());   // après un rechargement : window.__hb = eval('(' + sessionStorage.getItem('__hbSrc') + ')')
window.__hb().then(r => console.log(r));   // document.getElementById('__hb')?.remove() pour fermer
```

## Pièges rencontrés

- **Taille du panneau navigateur.** Fixer le viewport à 1600×1000. Les captures
  font alors 800×500 et les coordonnées de clic valent coordonnées page ÷ 2.
  Si le panneau change de largeur, l'émulation saute et l'échelle change : une
  boîte tracée à ce moment atterrit au mauvais endroit. Avant chaque tracé,
  faire une capture et vérifier qu'elle fait bien 800×500.
- **Position de l'image dans l'éditeur.** Après `r`, lire le rectangle :
  `document.querySelector('div.fixed.inset-0.z-50 img.object-contain.block').getBoundingClientRect()`.
  Il vaut en général `(32.5, 94.5, 1280, 720)` mais parfois `y = 85.75`.
  Page : `X = rect.x + rect.width·nx`, `Y = rect.y + rect.height·ny`.
- **Zoom automatique.** L'éditeur re-zoome à chaque changement de frame :
  appuyer sur `r` avant chaque tracé.
- **Après un rechargement complet**, une capture est exigée avant un glisser.
- **Bouton Engine.** Le retrouver par recherche (`find "Engine"`) après chaque
  rechargement ; ne pas cliquer à une coordonnée fixe. Attendre 2 s après le
  clic avant `→`, sinon la flèche est ignorée pendant l'enregistrement.
- **`Suppr` sur un objet ajouté à la main** retire la frame de l'objet et
  revient à la frame précédente (sur un objet importé, il marque « non visible »
  et reste sur la frame).
- **Fenêtre en arrière-plan** : les captures sont noires ou figées. Demander à
  Mateo de ramener la fenêtre au premier plan.
- **Toujours contrôler après coup** : relire les coordonnées des boîtes
  manuelles via l'API et relancer `chk`.

## Journal de la passe de novembre 2026

- File finale : 147 alertes, 165 objets, tous les objets feu de forêt décidés,
  rien de soumis par Claude.
- Objets créés pour une 2e fumée : 1290 → 2343, 1432 → 2344, 1215 → 2345.
- Objets entièrement effacés car doublons : 2165 (doublon de 2166, frames 18–20).
- Paires « même fumée, instants différents » laissées séparées : 1400/1401,
  1619/1620, 1525/1526, 1363/1364, 1991/1992, 2256/2257, 1816/1817.
- Points laissés à l'appréciation de Mateo : fumées possibles non boxées sur
  1527 et 1411 ; flags « missed smoke » sans 2e fumée trouvée sur 2305 et 2187 ;
  fumées pâles douteuses 1372, 1479, 1603, 1364, 1397, 2256 ; 1619/1620 annoté
  comme fumée alors que la colonne ressemble à un tourbillon de poussière ;
  1454/1455 (fumée blanche près de bâtiments, boîtes du modèle approximatives).
