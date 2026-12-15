{
const $=s=>document.querySelector(s),main=$('#main');
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const plural=(n,w,ws)=>`${n} ${n===1?w:ws||w+'s'}`;
let quiet;const say=(t,ms=2600)=>{clearTimeout(quiet);$('#say').textContent=t;if(ms)quiet=setTimeout(()=>{$('#say').textContent=''},ms)};
const enc=p=>p.split('/').map(encodeURIComponent).join('/');
const api=async(u,body)=>{const r=await fetch(u,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const j=await r.json().catch(()=>({error:'No answer from the app. Is it still running?'}));if(!r.ok)throw Object.assign(new Error(j.error||r.statusText),{status:r.status,data:j});return j};
const day=t=>t?new Date(t).toLocaleString([],{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'}):'';

const ICON={done:'<circle cx="8" cy="8" r="7" fill="currentColor"/><path d="M4.8 8.2l2.2 2.2 4.2-4.6" fill="none" stroke="var(--bg)" stroke-width="1.6"/>',live:'<circle cx="8" cy="8" r="6.2" fill="none" stroke="var(--live)" stroke-width="1.6"/><path d="M8 4.4a3.6 3.6 0 0 1 0 7.2z" fill="var(--live)"/>',fix:'<circle cx="8" cy="8" r="7" fill="var(--bad)"/><path d="M8 4.2v4.6M8 10.6v1.4" stroke="var(--bg)" stroke-width="1.7"/>',ahead:'<circle cx="8" cy="8" r="6.2" fill="none" stroke="var(--edge)" stroke-width="1.6"/>'};
const icon=k=>`<svg width="15" height="15" viewBox="0 0 16 16" aria-hidden="true">${ICON[k]}</svg>`;
const arrow=(id,href,back,t)=>href?`<a class="icon" id="${id}" href="#${esc(href)}" aria-label="${esc(t)}" data-tip="${esc(t)} (${back?'left':'right'} arrow key)"><svg width="16" height="16" viewBox="0 0 16 16"><path d="${back?'M10 3L5 8l5 5':'M6 3l5 5-5 5'}" fill="none" stroke="currentColor" stroke-width="1.6"/></svg></a>`:'<span class="icon"></span>';

// The steps. Each folder is one mark in each step: done (ink), to look at (blue), problem (orange), not yet (grey)
const STEPS=[
  {id:'folders',n:1,name:'Choose folders'},
  {id:'positions',n:2,name:'Check positions'},
  {id:'images',n:3,name:'Check images and counts'},
  {id:'files',n:4,name:'Output files'},
  {id:'plots',n:5,name:'Plots'}];
let P={kind:'compare',measures:'area',unit:'sample',split:false,style:'dots',bands:8,units:'um',by:'condition',folder:'',fixed:true,sunits:'px',ymode:'zero',ymin:'',ymax:'',w:'',h:'',font:'',legend:''},plotRes=null,plotKey='',
  oldRes=null;  // the plot before this one: shown faded while the new one is drawn, so the page keeps its height and place
try{Object.assign(P,JSON.parse(localStorage.getItem('plot2')||'{}'))}catch(e){}
// Plots are kept once drawn (per options and per set of finished folders), and the other tabs are fetched in the background.
const plotCache={};
function plotOpts(kind){
  const o={kind};({compare:['measures','unit','split','style'],profile:['bands','unit','units'],scatter:['by','fixed','folder']})[kind].forEach(k=>o[k]=P[k]);if(kind==='scatter')o.units=P.sunits;if(o.by!=='capture')delete o.folder;
  if(kind==='scatter'&&P.by==='capture'&&!o.folder)o.folder=P.folder=(F.find(f=>f.saved==='saved')||{}).name;
  if(kind!=='scatter'&&P.ymode&&P.ymode!=='zero'){o.ymode=P.ymode;if(P.ymode==='fixed'){o.ymin=+P.ymin||0;o.ymax=+P.ymax||0}}
  ['w','h','font'].forEach(k=>{if(P[k]!==''&&P[k]!=null&&+P[k]>0)o[k]=+P[k]});
  if(P.legend==='side'&&(kind!=='compare'||P.style==='paired')||P.legend==='top'&&kind==='profile')o.legend=P.legend;
  return o}
// Which plots have a legend, and where it can go ('' is the plot's standard place).
const legendPlaces=()=>P.kind==='profile'?[['','Inside'],['top','On top'],['side','On the side']]:P.kind==='scatter'||P.style==='paired'?[[P.legend==='top'?'top':'','On top'],['side','On the side']]:null;
const plotKeyOf=o=>JSON.stringify(o)+JSON.stringify(S.figure||{})+F.map(f=>f.saved+f.version).join();
function fetchPlot(o){const key=plotKeyOf(o);
  return plotCache[key]||=api('/api/plot?p='+encodeURIComponent(JSON.stringify(o))).then(r=>(r.opts=o,r),e=>{delete plotCache[key];return {error:e.message}})}
async function plot(){
  const o=plotOpts(P.kind),key=plotKeyOf(o);if(key===plotKey)return;plotKey=key;
  const p=fetchPlot(o);let r=null;p.then(x=>r=x);await null;if(!r){if(plotRes&&!plotRes.error)oldRes={...plotRes,out:S.config.output};plotRes=null;draw()}
  r=await p;if(key!==plotKey)return;plotRes=r;if(route()[0]==='plots')draw();
  ['compare','profile','scatter'].filter(k=>k!==P.kind).forEach(k=>fetchPlot(plotOpts(k)))}
let S=null,F=[],D={},job={},sel=new Set(),layer='outlines',zoom=false,lastDone='';
const row=n=>F.find(f=>f.name===n);
const state=(step,f)=>{
  if(!f)return 'ahead';
  const running=job.current===f.name||(job.queue||[]).includes(f.name),err=job.errors?.[f.name];
  if(step==='folders')return f.layout_warnings.length?'fix':'done';
  if(step==='positions')return f.checks.positions?'done':f.layout_warnings.length?'fix':'live';
  if(step==='plots')return f.saved==='saved'?'done':'ahead';
  if(step==='files')return running?'ahead':err?'fix':f.status==='new'?'ahead':f.status==='outdated'?'fix':f.saved==='saved'?'done':'live';
  if(f.status==='new')return 'ahead';
  if(f.checks[step])return 'done';
  return f.qc?'fix':'live';
};
const savedText=f=>f.status!=='done'?(f.saved==='saved'||f.saved==='outdated'?'<span class="st soft">Saved earlier, process again</span>':'<span class="st soft">–</span>'):
  {saved:`<span class="st">${icon('done')}Saved</span>${f.saved_at?`<small>${esc(day(f.saved_at))}</small>`:''}`,unsaved:`<span class="st live">${icon('live')}Changes not saved</span>`,none:`<span class="st live">${icon('live')}Not saved yet</span>`,outdated:`<span class="st live">${icon('live')}Not saved yet</span>`}[f.saved];
const statusText=f=>{
  if(job.current===f.name)return `<span class="st live">${icon('live')}Processing ${job.steps?`${job.step} of ${job.steps}`:''}</span>`;
  if((job.queue||[]).includes(f.name))return `<span class="st soft">${icon('ahead')}Waiting</span>`;
  if(job.errors?.[f.name])return `<span class="st warn" data-tip="${esc(job.errors[f.name])}">${icon('fix')}Failed</span>`;
  return {done:`<span class="st">${icon('done')}Done</span><small>${esc(day(f.finished))}</small>`,outdated:`<span class="st warn">${icon('fix')}Settings, files or method changed</span><small>Process again to update</small>`,new:`<span class="st soft">${icon('ahead')}Not processed</span>`}[f.status];
};

function track(){
  const h=location.hash.slice(1).split('-')[0]||'folders';
  $('#track').innerHTML=`<div class="wrap"><div class="rail"><i id="pos"></i>${STEPS.map(s=>{
    const k=F.map(f=>state(s.id,f)),todo=k.filter(x=>x==='live').length,bad=k.filter(x=>x==='fix').length;
    return `<a class="stop" data-s="${s.id}" href="#${s.id}" ${s.id===h?'aria-current="page"':''}><i>${['done','fix','live','ahead'].map(x=>{const c=k.filter(y=>y===x).length;return c?`<u class="${x}" style="flex:${c}"></u>`:''}).join('')||'<u class="ahead"></u>'}</i><span class="no">${s.n}${bad?`<em class="warn">${bad} to fix</em>`:todo?`<em>${todo} to look at</em>`:''}</span><span class="nm">${s.name}</span></a>`}).join('')}</div></div>`;
  requestAnimationFrame(point);
}
function point(){const on=$('.stop[aria-current]'),p=$('#pos');if(!p)return;if(!on){p.style.opacity=0;return}const r=on.getBoundingClientRect(),q=p.parentNode.getBoundingClientRect();if(p.style.opacity!=='1')p.style.transition='none';p.style.width=r.width+'px';p.style.transform=`translateX(${r.left-q.left}px)`;p.offsetWidth;p.style.transition='';p.style.opacity=1}

// ---------- images
const thumb=(f,file,kind)=>{const r=row(f);return r&&r.status==='done'?`/rev/${enc(f)}/images/thumbs/${enc(file+(kind==='td'?'_TD':kind==='outlines'?'_outlines':''))}.jpg?v=${encodeURIComponent(r.version||'')}`:`/api/preview?folder=${encodeURIComponent(f)}&file=${encodeURIComponent(file)}&kind=${kind}`};
const LAYERS={outlines:['Outlines','_outlines'],comp:['Composite',''],C1:['Green (all stained)','_C1'],C2:['Red (dead)','_C2'],TD:['Brightfield','_TD'],orig:['As scanned','']};
// Image viewer. Two-finger scroll (or pinch) over the image zooms at the cursor, drag moves,
// a click opens a large view. The zoom is kept per page, so the next capture shows the same spot.
let Z={s:1,x:0,y:0},big=false,V;   // scale, and offset as a fraction of the image width
function viewer(name,f,cur,keys,note){
  if(!keys.includes(layer))layer=keys[0];
  const src=`/rev/${enc(name)}/images/${enc(cur.file+LAYERS[layer][1])}.png?v=${encodeURIComponent(f.version||'')}`;
  return {bar:`<nav class="seg vbar" aria-label="Layer">${keys.map((k,i)=>`<button data-layer="${k}" aria-pressed="${k===layer}" data-tip="Key ${i+1}">${LAYERS[k][0]}</button>`).join('')}<span class="small soft zinfo">${Z.s>1.01?`${Z.s.toFixed(1)}× <button class="text" data-zreset>Reset</button>`:''}</span></nav>`,
    img:`<div class="view" id="view"><img src="${src}" alt="${esc(cur.file)}, ${LAYERS[layer][0]}" draggable="false" data-rot="${layer==='orig'?cur.rotation_ccw_deg||0:0}"></div>`,
    note:`${note?`<p class="small soft vnote">${note.trim()}</p>`:''}<p class="small soft vnote"><kbd>↑</kbd> <kbd>↓</kbd> captures, <kbd>1</kbd>–<kbd>${keys.length}</kbd> layers. Scroll to zoom, drag to move, <kbd>0</kbd> resets. Click or <kbd>Space</kbd> for a large view.</p>`,
    big:big?`<div class="big-view" id="bigwrap"><div class="big-top"><b>${esc(cur.file)}</b><span class="soft"> ${LAYERS[layer][0]}${Z.s>1.01?`, ${Z.s.toFixed(1)}×`:''}</span><span class="soft small" style="margin-left:auto">Scroll to zoom, drag to move, <kbd>↑</kbd> <kbd>↓</kbd> captures, <kbd>1</kbd>–<kbd>6</kbd> layers, click or <kbd>Esc</kbd> to close</span></div><div class="view" id="bigview"><img src="${src}" alt="" draggable="false" data-rot="${layer==='orig'?cur.rotation_ccw_deg||0:0}"></div></div>`:''};
}
function applyZoom(){document.querySelectorAll('#view,#bigview').forEach(v=>{const w=v.clientWidth;v.querySelectorAll('img,canvas').forEach(im=>{im.style.transform=`translate(${Z.x*w}px,${Z.y*w}px) scale(${Z.s})`+(+im.dataset.rot?` translate(50%,50%) rotate(${im.dataset.rot}deg) translate(-50%,-50%)`:'')});v.classList.toggle('zoomed',Z.s>1.01)});const i=$('.zinfo');if(i)i.innerHTML=Z.s>1.01?`${Z.s.toFixed(1)}× <button class="text" data-zreset>Reset</button>`:''}
function clampZ(){Z.s=Math.min(16,Math.max(1,Z.s));Z.x=Math.min(0,Math.max(1-Z.s,Z.x));Z.y=Math.min(0,Math.max(1-Z.s,Z.y))}
function zoomAt(v,f,cx,cy){const r=v.getBoundingClientRect(),w=r.width,px=(cx-r.left)/w,py=(cy-r.top)/w,s2=Math.min(16,Math.max(1,Z.s*f)),k=s2/Z.s;Z.x=px-(px-Z.x)*k;Z.y=py-(py-Z.y)*k;Z.s=s2;clampZ();applyZoom()}

// ---------- brightness and contrast, per capture
// While a slider moves, the image is redrawn here from the turned 12-bit channels; when it is let
// go, the server redoes that capture (threshold, colonies, areas, outlines) in the working copy.
const RAW={},CH={green:'FITC',red:'TRITC'};
let adj=null,adjTimer=null;   // {name,file,FITC:[lo,hi],TRITC:[lo,hi]} while a capture is shown
function rangesOf(cur){const d=S.settings.display;return {FITC:[cur.green_display_lo??d.FITC[0],cur.green_display_hi??d.FITC[1]],TRITC:[cur.red_display_lo??d.TRITC[0],cur.red_display_hi??d.TRITC[1]]}}
function rawData(name,file){const k=`${name}/${file}/${row(name)?.version||''}`;
  if(!RAW[k]){const ks=Object.keys(RAW);if(ks.length>5)delete RAW[ks[0]];
    RAW[k]=fetch(`/api/raw?folder=${encodeURIComponent(name)}&file=${encodeURIComponent(file)}`).then(async r=>{if(!r.ok)throw new Error('Could not read the raw image');const [h,w]=r.headers.get('X-Shape').split(',').map(Number);return {h,w,d:new Uint16Array(await r.arrayBuffer())}})}
  return RAW[k]}
// Brightness and contrast rows for the channel table: label | green | red, then Reset and Use for all.
// They work like Fiji's B&C window and set the same display range underneath (shown in raw values):
// brightness moves the range down (brighter) or up, contrast narrows (more) or widens it; 0 and 0 is
// the experiment's standard range.
function toBC(ch,r){const [l0,h0]=S.settings.display[ch],c0=(l0+h0)/2,w0=h0-l0,c=(r[0]+r[1])/2,w=r[1]-r[0];return [Math.round((c0-c)/w0*250),Math.round(100*Math.log(w0/w)/Math.log(2))]}
function fromBC(ch,b,k){const [l0,h0]=S.settings.display[ch],c0=(l0+h0)/2,w0=h0-l0,c=c0-b/250*w0,w=w0/2**(k/100);const lo=Math.round(c-w/2),hi=Math.round(c+w/2);return [lo,Math.max(hi,lo+10)]}
const sgn=v=>v>0?'+'+v:String(v);
// Results only: the scans aren't here, so nothing that changes results (process, adjust, check, save)
const RO=()=>!!S?.results_only,roNote=what=>`<p class="small soft">Results only: ${what} needs the scans. Connect them and reload.</p>`;
function adjRows(cur){if(RO())return `<tr><td colspan="3">${roNote('adjusting brightness and contrast')}</td></tr>`;const r=rangesOf(cur),d=S.settings.display,changed=['FITC','TRITC'].some(c=>r[c][0]!==d[c][0]||r[c][1]!==d[c][1]);
  const bc={FITC:toBC('FITC',r.FITC),TRITC:toBC('TRITC',r.TRITC)};
  const cell=(ch,k,lab)=>{const v=bc[ch][k==='b'?0:1];return `<td colspan="2"><div class="sl"><input type="range" min="-100" max="100" step="1" value="${Math.max(-100,Math.min(100,v))}" data-bc="${ch}" data-k="${k}" aria-label="${lab}"><output>${sgn(v)}</output></div></td>`};
  const tipB='Higher makes the image brighter. Because the threshold is picked on the image as shown, it also changes what counts as stained.',tipC='Higher makes bright and dark further apart.';
  // one channel per group, each slider across both columns so it is long enough for small moves
  const group=(ch,name)=>`<tr class="grp"><td colspan="3">${name}</td></tr>
  <tr><th scope="row" data-tip="${tipB}">Brightness</th>${cell(ch,'b',name+' brightness')}</tr>
  <tr><th scope="row" data-tip="${tipC}">Contrast</th>${cell(ch,'c',name+' contrast')}</tr>
  <tr><th scope="row" class="small">Shows</th><td colspan="2" class="small soft" data-range="${ch}">${r[ch][0]} to ${r[ch][1]}</td></tr>`;
  return `<tbody class="adj">${group('FITC','Green')}${group('TRITC','Red')}
  <tr class="acts"><th scope="row" class="small soft">0 is standard</th><td colspan="2" class="small"><div>${changed?`<button class="text" data-adjreset>Reset to standard</button>`:''}<button class="text" data-adjall data-tip="Use these settings for every capture in ${esc(adj?.name)}">Use for all captures</button>${(row(adj?.name)?.adjusted||0)>(changed?1:0)?`<button class="text" data-adjresetall>Reset all ${row(adj.name).adjusted}</button>`:''}</div></td></tr></tbody>`}
async function previewAdj(){if(!adj)return;const r=await rawData(adj.name,adj.file).catch(e=>{say(e.message,5000)});if(!r||!adj)return;
  const views=[...document.querySelectorAll('#view,#bigview')];if(!views.length)return;
  const n=r.w*r.h,G=r.d.subarray(0,n),R=r.d.subarray(n,2*n),[gl,gh]=adj.FITC,[rl,rh]=adj.TRITC,gs=255/(gh-gl),rs=255/(rh-rl);
  const mode=layer==='C1'?1:layer==='C2'?2:layer==='TD'?-1:0;if(mode<0)return;
  const cv=document.createElement('canvas');cv.width=r.w;cv.height=r.h;const ctx=cv.getContext('2d'),im=ctx.createImageData(r.w,r.h),o=im.data;
  for(let i=0,j=0;i<n;i++,j+=4){const g=mode===2?0:Math.max(0,Math.min(255,(G[i]-gl)*gs)),rr=mode===1?0:Math.max(0,Math.min(255,(R[i]-rl)*rs));o[j]=rr;o[j+1]=g;o[j+2]=0;o[j+3]=255}
  ctx.putImageData(im,0,0);
  views.forEach(v=>{let c=v.querySelector('canvas.live');if(!c){c=document.createElement('canvas');c.className='live';v.appendChild(c)}c.width=r.w;c.height=r.h;c.getContext('2d').drawImage(cv,0,0);const img=v.querySelector('img');c.dataset.rot=img?.dataset.rot||0});
  applyZoom()}
async function commitAdj(all){if(!adj)return;const a=adj,body={folder:a.name,file:a.file,ranges:{FITC:a.FITC,TRITC:a.TRITC},all:!!all};
  try{const d=await api('/api/adjust',body);D[a.name]=d;const f=row(a.name);if(f)Object.assign(f,{version:d.version,saved:d.saved,adjusted:d.adjusted,qc:d.qc,green:d.green,red:d.red});
    if(all)say(`Used for all ${plural(d.summary.length,'capture')}`,4000);draw()}catch(e){say(e.message,6000)}}
async function resetAdj(all){if(!adj)return;const a=adj;try{const d=await api('/api/adjust',{folder:a.name,file:a.file,ranges:null,all:!!all});D[a.name]=d;const f=row(a.name);if(f)Object.assign(f,{version:d.version,saved:d.saved,adjusted:d.adjusted,qc:d.qc});draw()}catch(e){say(e.message,6000)}}
main.addEventListener('input',e=>{const t=e.target;if(!t.dataset.bc||!adj)return;const ch=t.dataset.bc,q=k=>+document.querySelector(`[data-bc="${ch}"][data-k="${k}"]`).value;
  adj[ch]=fromBC(ch,q('b'),q('c'));t.parentNode.querySelector('output').textContent=sgn(+t.value);const sh=document.querySelector(`[data-range="${ch}"]`);if(sh)sh.textContent=adj[ch].join(' to ');
  clearTimeout(adjTimer);adjTimer=null;requestAnimationFrame(previewAdj)});
main.addEventListener('change',e=>{if(!e.target.dataset.bc)return;clearTimeout(adjTimer);adjTimer=setTimeout(()=>commitAdj(false),250)});

// ---------- shared pieces
function folderNav(step,name){
  const i=F.findIndex(f=>f.name===name),p=F[i-1],n=F[i+1];
  return `<div class="bar"><span>Step ${STEPS.find(s=>s.id===step).n}, ${plural(F.length,'folder')}</span><span class="end">${arrow('prev',p&&`${step}-${p.name}`,1,'Previous folder')}${arrow('next',n&&`${step}-${n.name}`,0,'Next folder')}</span></div>
  <nav class="seg folders" aria-label="Scan folders">${F.map(f=>`<a href="#${step}-${esc(f.name)}" ${f.name===name?'aria-current="page"':''}>${icon(state(step,f))}${esc(f.name)}</a>`).join('')}</nav>`;
}
function markBar(step,f,what){
  const on=f.checks[step];
  if(RO())return `<div class="mark"><span class="small soft">${on?`Checked${f.checked_at?.[step]?' '+esc(day(f.checked_at[step])):''}.`:'Not checked.'} Results only, so marks can't be changed.</span></div>`;
  return `<div class="mark"><button class="btn ${on?'quiet':''}" data-check="${step}" data-f="${esc(f.name)}" data-on="${on?0:1}">${on?'Checked. Undo':`I checked the ${what}`}</button><span class="small soft">${on?'<kbd>Enter</kbd> next folder, <kbd>U</kbd> undo. Cleared if this folder is processed again.':'<kbd>Enter</kbd> marks it and opens the next folder. It records that someone looked and never changes a result.'}</span>${nextTodo(step,f.name)}</div>`;
}
function nextTodo(step,name){const i=F.findIndex(f=>f.name===name),n=[...F.slice(i+1),...F.slice(0,i)].find(f=>['live','fix'].includes(state(step,f)));return n?`<a class="text" style="margin-left:auto" href="#${step}-${esc(n.name)}">Next to look at: ${esc(n.name)}</a>`:''}
const need=(step,f)=>f.status==='new'?`<h1 class="say">${esc(f.name)} isn't processed yet <span>Process it on the first page, then come back.</span></h1><div class="actions"><button class="btn" data-process="${esc(f.name)}">Process ${esc(f.name)}</button><a class="text" href="#folders">Back to folders</a></div>`:'';

// ---------- views
const views={
  folders(){
    const c=S.config,n=F.reduce((a,f)=>a+f.n,0),rt=F.reduce((a,f)=>a+f.retakes,0),bad=F.filter(f=>f.layout_warnings.length),fresh=F.filter(f=>f.status!=='done'),q=job.queue||[];
    const rname=(c.output||'').split('/').pop();
    const head=S.output_missing?`<h1 class="say">Results folder not found <span>${esc(c.output)} isn't there any more. It may have been moved or renamed: choose it again below.</span></h1>`
      :RO()?`<h1 class="say"><span>${esc(rname)}</span>Results only: ${plural(F.length,'folder')}. <span>${c.input?`The scans at ${esc(c.input)} aren't connected`:'No scan folder is chosen'}, so you can look at the results, images and plots, but not process, adjust, check or save.</span></h1>`
      :S.input_missing?`<h1 class="say">Scans not found <span>${esc(c.input)} isn't there. Connect the drive, or choose the scan folder again.</span></h1>`
      :!c.input?`<h1 class="say">Which experiment? <span>Choose the folder that holds the scan folders (for example JZ2_017), or one scan folder (for example A3_P1).</span></h1>`
      :!F.length?`<h1 class="say">No scans found <span>This folder has no Captured*.nd2 files, in it or in its subfolders.</span></h1>`
      :`<h1 class="say"><span>${esc(c.input.split('/').pop())}</span>${plural(F.length,'scan folder')}, ${plural(n,'capture')}${rt?`, ${plural(rt,'retake')}`:''}. ${bad.length?`<em class="warn" style="font-style:normal">${plural(bad.length,'folder')} with a layout problem.</em>`:'Every layout looks right.'}</h1>`;
    return `<div class="bar"><span>Step 1</span></div>${head}
    <div class="paths">
      <div class="path"><span>Scans from</span><input id="in" value="${esc(pathWarn?pathWarn.input:c.input)}" placeholder="/Volumes/…/JZ2_017" spellcheck="false"><button class="btn quiet" data-pick="in">Choose…</button></div>
      <div class="path"><span>Results to</span><input id="out" value="${esc(pathWarn?pathWarn.output:c.output)}" placeholder="A separate folder for the results" spellcheck="false"><button class="btn quiet" data-pick="out">Choose…</button></div>
      ${pathWarn?`<div class="pwarn" role="alert"><p><span class="warn">This results folder holds ${esc(pathWarn.owner.split('/').pop())}'s results.</span></p>
        <p class="small soft">Using it for ${esc(pathWarn.input.split('/').pop())} mixes the two experiments in the plots and the summary, and folders with the same names (like A3_P1) would be replaced when you save them.</p>
        <div class="acts"><button class="btn" data-pw="new">Use a new folder for ${esc(pathWarn.input.split('/').pop())}</button><button class="btn quiet" data-pw="anyway">Use it anyway</button><button class="text" data-pw="cancel">Cancel</button></div></div>`:''}
      ${c.recent.length>1?`<div class="recent small"><span class="soft">Recent:</span>${c.recent.filter(r=>r.input!==c.input).map(r=>`<button class="text" data-recent="${esc(JSON.stringify(r))}">${esc(r.input.split('/').pop())}</button>`).join('')}</div>`:''}
      <p class="small soft" style="margin:0 0 0 120px">The scans are only read. Every result goes to the results folder, one subfolder per scan folder.</p>
    </div>
    ${F.length?`<div class="part">${job.running?progress():''}
      <div class="actions">${RO()?'':`${fresh.length?`<button class="btn" data-run="new">Process ${fresh.length===F.length?'all':'the'} ${plural(fresh.length,'folder')} not done</button>`:''}<button class="btn quiet" data-run="sel" ${sel.size?'':'disabled'}>Process ${sel.size?plural(sel.size,'selected folder'):'selected'}</button>${job.running?'<button class="text" data-cancel>Stop after this folder</button>':''}`}<span class="small soft">${!c.output?'<span class="warn">Choose a results folder first.</span>':`Engine: ${S.settings.engine==='imagej'?'Fiji':'Python'}, smallest particle ${S.settings.min_size||'any size'}${S.settings.min_size?' px':''}. <a href="#settings">Change</a>`}</span></div>
      <div class="scroll"><table><thead><tr><th><input type="checkbox" id="all" aria-label="Select all" ${sel.size===F.length?'checked':''}></th><th>Folder</th><th>Condition</th><th class="r">Captures</th><th class="r">Cuts</th><th>Layout</th><th>Processing</th><th class="r">Green per capture</th><th class="r">Red per capture</th></tr></thead>
      <tbody>${F.map(f=>`<tr><td><input type="checkbox" data-sel="${esc(f.name)}" ${sel.has(f.name)?'checked':''} aria-label="Select ${esc(f.name)}"></td><td><a href="#positions-${esc(f.name)}"><b>${esc(f.name)}</b></a></td><td>${esc(f.condition)}${f.sample?`<small>sample ${esc(f.sample)}${f.position?`, ${esc(f.position)}`:''}</small>`:''}</td>
        <td class="r num">${f.used}${f.retakes?`<small data-tip="${esc(f.retake_notes.join('. '))}. The older capture is kept but not used.">+${plural(f.retakes,'retake')}</small>`:''}</td><td class="r num">${f.cuts}</td>
        <td>${f.layout_warnings.length?`<span class="st warn">${icon('fix')}${plural(f.layout_warnings.length,'problem')}</span><small>${esc(f.layout_warnings[0])}</small>`:`<span class="st">${icon('done')}${f.cuts} × 4 around the tube</span>`}</td>
        <td>${statusText(f)}</td><td class="r num">${f.green??'<span class="soft">–</span>'}</td><td class="r num">${f.red??'<span class="soft">–</span>'}</td></tr>`).join('')}</tbody></table></div>
      ${c.output&&F.some(f=>f.status==='done')?`<p class="small soft" style="margin-top:14px">Counts are the mean over the captures used (retakes replace the older capture). Next: <a href="#positions">check positions</a>.</p>`:''}</div>`:''}`;
  },
  positions(name){
    const f=row(name);if(!f)return views.folders();const d=D[name];
    if(!d)return folderNav('positions',name)+loadingMsg(name);
    if(RO())return folderNav('positions',name)+`<h1 class="say"><span>${esc(name)}</span>Positions need the scans.</h1>${roNote('the positions diagram')}<p><a href="#images-${esc(name)}">Look at the images and counts</a></p>`;
    const cuts=[...new Set(d.captures.map(c=>c.cut))].sort();
    return `${folderNav('positions',name)}<h1 class="say"><span>Is the tube center on the left of every scan?</span>${esc(name)}: ${plural(cuts.length,'cut')} of 4 scans${f.retakes?`, ${plural(f.retakes,'retake')} not used`:''}.</h1>
    <p class="lede">Each scan is turned by a multiple of 90° so the tube center is on the left and the outer layer on the right. The turn comes from where the microscope stage was for each scan, compared with the middle of its cut. Look at the brightfield: the center side should be on the left in all of them.</p>
    ${f.layout_warnings.length?`<div class="part" style="margin-top:24px"><h3 class="warn">Layout problems</h3><ul class="warn">${f.layout_warnings.map(w=>`<li>${esc(w)}</li>`).join('')}</ul></div>`:''}
    <div class="part" style="margin-top:28px">${cuts.map((k,i)=>{const cs=d.captures.filter(c=>c.cut===k);return `<section class="cut"><div><h2>Cut ${k+1}</h2>${i?'':'<p class="small soft">Where each scan sits around the middle of the cut, as the raw images face (stage x and y are mirrored in the images).</p>'}${stage(cs)}</div><div class="pairs">${cs.map(c=>pair(name,c)).join('')}</div></section>`}).join('')}</div>
    ${markBar('positions',f,'positions')}`;
  },
  images(arg){
    const [name,file]=arg.split('/'),f=row(name);if(!f)return views.folders();const d=D[name];
    if(f.status==='new')return folderNav('images',name)+need('images',f);
    if(!d?.summary)return folderNav('images',name)+loadingMsg(name);
    const s=d.summary,q=S.settings.qc,u=s.filter(r=>r.use),flagged=s.filter(r=>r.qc_flags),med=median(s.map(x=>x.focus)),cur=s.find(r=>r.file===file)||s[0];
    const mean=k=>u.reduce((a,r)=>a+r[k],0)/u.length,sd=k=>{const m=mean(k);return Math.sqrt(u.reduce((a,r)=>a+(r[k]-m)**2,0)/Math.max(1,u.length-1))};
    const sat=c=>cur[c+'_saturated_pct']>q.saturated_pct,blur=cur.focus!=null&&cur.focus<q.focus_ratio*med;
    const pct=(v,d=2)=>v==null?'–':(+v).toFixed(d)+'%',has=cur.dead_fraction_pct!==undefined;
    const area=`<div><h3>Live and dead area</h3>${has?`<dl><dt>Live</dt><dd><b>${pct(cur.live_density_pct)}</b> of the image</dd><dt>Dead</dt><dd><b>${pct(cur.dead_density_pct)}</b> of the image</dd><dt>Dead share</dt><dd><b>${pct(cur.dead_fraction_pct,1)}</b> of stained area</dd></dl>`:'<p class="small warn">Process this folder again to get live and dead area.</p>'}</div>`;
    // Green and red side by side: one row per measure, so the two channels compare across a line.
    // The last tbody holds the black/white point sliders for this capture (same three columns).
    const rows=[['Colonies',c=>`<b>${cur[c+'_count']}</b>`],['Threshold',c=>`${cur[c+'_threshold']} of 4095`],['Total area',c=>`${cur[c+'_area_px']} px`],['Sizes',c=>mix(cur,c)],['Saturated',c=>`${cur[c+'_saturated_pct'].toFixed(2)}% of pixels`,sat],['Background',c=>`${Math.round(cur[c+'_background'])} of 4095`],['Colony list',c=>`<button class="text" data-reveal="${esc(d.rel)}/particles/${esc(cur.file)}_${c==='green'?'C1':'C2'}.csv">Show CSV</button>`]];
    adj={name,file:cur.file,...rangesOf(cur)};
    const chans=`<table class="ch"><thead><tr><td></td><th scope="col">Green (all stained)</th><th scope="col">Red (dead)</th></tr></thead><tbody>${rows.map(([t,v,w])=>`<tr><th scope="row">${t}</th>${['green','red'].map(c=>`<td class="${w?.(c)?'warn':''}">${v(c)}</td>`).join('')}</tr>`).join('')}</tbody>${f.status==='done'?adjRows(cur):''}</table>`;
    return `${folderNav('images',name)}<h1 class="say"><span>Are the images good, and what was counted?</span>${esc(name)}: ${has?`${mean('dead_fraction_pct').toFixed(1)}% of the stained area is dead`:`${mean('green_count').toFixed(0)} green and ${mean('red_count').toFixed(0)} red colonies per capture`}${flagged.length?`, <em class="warn" style="font-style:normal">${plural(flagged.length,'capture')} flagged</em>`:''}.</h1>
    <p class="small soft" style="margin-top:8px">Mean of ${plural(u.length,'capture')} used${has?`: live ${mean('live_density_pct').toFixed(2)}% and dead ${mean('dead_density_pct').toFixed(2)}% of the image. Dead share SD ${sd('dead_fraction_pct').toFixed(1)}`:''}. Green colonies ${mean('green_count').toFixed(0)}, red ${mean('red_count').toFixed(0)} per capture.</p>
    ${(V=viewer(name,f,cur,['outlines','comp','C1','C2','TD','orig'],layer==='outlines'?'White outlines: what passed the green threshold. Magenta: what passed the red threshold, counted as dead. ':''),'')}
    <section class="part look"><div class="viewer">${V.bar}
      <div class="vhead"><h2>${esc(name)} · ${esc(cur.file)}</h2><p class="small soft">${cur.use?`Cut ${cur.cut+1}, turned ${cur.rotation_ccw_deg}° counterclockwise.`:`Replaced by ${esc(cur.retake_of||'a retake')}, so not used in the means.`}</p>${capDots(name,s,cur.file)}${(watchSeen(name,cur.file),'')}${cur.qc_flags?`<p class="small warn">${esc(cur.qc_flags)}</p>`:''}</div>
      <div class="vimg">${V.img}${V.note}</div>
      <div class="facts side">
      ${area}${chans}
      <div><h3>Brightfield</h3><dl><dt>Sharpness</dt><dd class="${blur?'warn':''}">${cur.focus!=null?Math.round(100*cur.focus/med)+'% of the folder median':'–'}</dd></dl></div>${cur.use?leaveOut(name,cur.file):''}</div></div>${V.big}</section>
    <section class="part"><div class="scroll"><table><thead><tr><th>Capture</th><th class="r">Cut</th><th class="r">Dead share</th><th class="r">Live area</th><th class="r">Dead area</th><th class="r">Green colonies</th><th class="r">Red colonies</th><th class="r">Green threshold</th><th class="r">Red threshold</th><th>Green sizes</th><th>Red sizes</th><th class="r">Saturated</th><th class="r">Sharpness</th><th>Flags</th></tr></thead><tbody>
    ${s.map(r=>`<tr class="go ${r.use?'':'off'}" data-open="images-${esc(name)}/${esc(r.file)}" ${r.file===cur.file?'aria-current="true"':''}><td><b>${esc(r.file)}</b>${r.use?'':`<small>Replaced by ${esc(r.retake_of||'a retake')}, not used</small>`}${r.use&&(S.figure?.leave_out||{})[name+'/'+r.file]!=null?'<small>Left out of the plots</small>':''}</td><td class="r num">${r.cut+1}</td><td class="r num">${pct(r.dead_fraction_pct,1)}</td><td class="r num">${pct(r.live_density_pct)}</td><td class="r num">${pct(r.dead_density_pct)}</td><td class="r num">${r.green_count}</td><td class="r num">${r.red_count}</td><td class="r num">${r.green_threshold}</td><td class="r num">${r.red_threshold}</td><td>${mix(r,'green',1)}</td><td>${mix(r,'red',1)}</td><td class="r num ${Math.max(r.green_saturated_pct,r.red_saturated_pct)>q.saturated_pct?'warn':''}" data-tip="Green ${r.green_saturated_pct.toFixed(2)}%, red ${r.red_saturated_pct.toFixed(2)}%">${Math.max(r.green_saturated_pct,r.red_saturated_pct).toFixed(2)}%</td><td class="r num ${r.focus<q.focus_ratio*med?'warn':''}">${r.focus!=null?Math.round(100*r.focus/med)+'%':'–'}</td><td class="small ${r.qc_flags?'warn':'soft'}">${esc(r.qc_flags||'–')}</td></tr>`).join('')}
    </tbody></table></div><div class="key"><span>Sizes, light to dark:</span>${['1 px','2–4 px','5–9 px','10 px or more'].map((t,i)=>`<span><i style="background:${SIZE.green[i]}"></i><i style="background:${SIZE.red[i]};margin-left:-4px"></i>${t}</span>`).join('')}</div>
    <details class="part" style="margin-top:24px"><summary class="small" style="cursor:pointer;padding:6px 0">What these numbers mean</summary><dl class="small" style="max-width:820px;margin-top:8px">
<dt>Threshold</dt><dd>The brightness cutoff for each channel, picked automatically for each image by Fiji's “Default” method${S.settings.threshold_on==='raw'?' on the raw 12-bit image':` on the image as displayed, after brightness and contrast (green ${S.settings.display.FITC.join('–')}, red ${S.settings.display.TRITC.join('–')}), like the old Fiji macro`}. Shown in raw camera values (0 to 4095). Pixels at or above it count as stained; the outlines show what passed.</dd>
<dt>Live, dead</dt><dd>Each pixel gets one label. Above the red threshold: dead, whether or not it is also green (the green dye is a counterstain, so it is on dead bacteria too). Above the green threshold with no red: live. Both are given as % of the whole image.</dd>
<dt>Dead share</dt><dd>Dead area / (live + dead area): the part of the stained area that is dead. A colony can be partly live and partly dead, so this uses area, not colony counts. The heading shows the mean over the folder's used captures.</dd>
<dt>Colonies</dt><dd>Separate stained spots in each channel, found the same way as Fiji's Analyze Particles${S.settings.min_size?`, ignoring spots smaller than ${S.settings.min_size} px`:''}. Green colonies include dead ones. Counts weigh a speck and a large colony equally, so they can disagree with the areas.</dd>
<dt>Total area</dt><dd>All pixels above that channel's threshold, in pixels (1 px is about ${(+cur.um_per_px).toFixed(2)} µm across).</dd>
<dt>Sizes</dt><dd>How many colonies are 1, 2–4, 5–9 or 10+ px, light to dark. Many tiny spots can mean noise.</dd>
<dt>Saturated</dt><dd>Pixels at the camera's maximum, whose real brightness is lost. Flagged above ${q.saturated_pct}% (the table shows the higher of the two channels).</dd>
<dt>Background</dt><dd>The median raw value of the channel, 0 to 4095. Most of each image is empty, so this is near 0.</dd>
<dt>Sharpness</dt><dd>How sharp the brightfield is compared with the other captures in the folder. Flagged below ${Math.round(q.focus_ratio*100)}%.</dd>
<dt>Replaced by</dt><dd>An older capture at the same spot as a later retake. Only the newest is used in the means and plots.</dd></dl></details></section>
    ${markBar('images',f,'images and counts')}`;
  },
  files(name){
    if(name&&row(name)){const f=row(name),d=D[name];if(f.status==='new')return folderNav('files',name)+need('files',f);if(!d?.files)return folderNav('files',name)+loadingMsg(name);
      const ri=d.run_info,g=d.files.reduce((a,p)=>{const k=p.includes('/')?p.split('/')[0]:'';(a[k]||=[]).push(p);return a},{});
      const saved=f.saved==='saved',where=saved?name:d.rel;
      return `${folderNav('files',name)}<h1 class="say"><span>${esc(name)}</span>${saved?`Saved: ${plural(d.files.length,'file')}, ready for plotting.`:f.saved==='unsaved'?'Changes not saved yet.':'Not saved yet.'}</h1>
      ${saved?'':`<p class="lede">Saving copies these ${plural(d.files.length,'file')} into <code>${esc(S.config.output)}/${esc(name)}</code>${f.saved==='unsaved'?', replacing the earlier save':''}. Until then they are a working copy that the plots don't use.${f.adjusted?` ${plural(f.adjusted,'capture')} with adjusted brightness and contrast.`:''}</p>`}
      <div class="actions">${saved||RO()?'':`<button class="btn" data-store="${esc(name)}">Save ${esc(name)}</button>`}<button class="btn quiet" data-reveal="${esc(where)}">Show in ${S.platform==='Darwin'?'Finder':'folder'}</button><button class="text" data-reveal="${esc(where)}/summary.csv">Show summary.csv</button></div>
      <div class="two part" style="margin-top:28px"><div class="facts"><div><h3>When</h3><dl><dt>Processed</dt><dd>${esc(day(ri.finished))}${ri.edited?`, adjusted ${esc(day(ri.edited))}`:''}</dd><dt>Positions checked</dt><dd>${f.checks.positions?(f.checked_at?.positions?esc(day(f.checked_at.positions)):'yes, time not recorded'):'not yet'}</dd><dt>Images checked</dt><dd>${f.checks.images?(f.checked_at?.images?esc(day(f.checked_at.images)):'yes, time not recorded'):'not yet'}</dd><dt>Saved</dt><dd>${saved?(ri.saved?esc(day(ri.saved)):'yes'):'not yet'}</dd></dl></div><div><h3>Settings</h3><dl><dt>Engine</dt><dd>${ri.settings.engine==='imagej'?'Fiji':'Python'}</dd><dt>Smallest particle</dt><dd>${ri.settings.min_size||'any'}${ri.settings.min_size?' px':''}</dd><dt>Green display</dt><dd>${ri.settings.display.FITC.join(' to ')}</dd><dt>Red display</dt><dd>${ri.settings.display.TRITC.join(' to ')}</dd></dl></div><div><h3>Versions</h3><dl>${Object.entries(ri.versions).map(([k,v])=>`<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join('')}</dl></div></div>
      <div class="facts"><div><h3>What's in it</h3><dl><dt>summary.csv</dt><dd>one row per capture: layout, live and dead area, colony counts, quality</dd><dt>area_profile.csv</dt><dd>live and dead pixels in 16 bands from the tube-center side to the outer side</dd><dt>particles/</dt><dd>one CSV per capture and channel, Fiji's columns</dd><dt>images/</dt><dd>composite, channels, brightfield, outlines</dd><dt>raw_oriented/</dt><dd>16-bit TIFFs, turned, to reopen in Fiji</dd><dt>run_info.json</dt><dd>settings, versions and input files</dd></dl></div>${ri.warnings.length?`<div><h3>Notes from processing</h3><ul class="small">${ri.warnings.map(w=>`<li>${esc(w)}</li>`).join('')}</ul></div>`:''}</div></div>
      <section class="part"><h2>Files</h2>${Object.entries(g).map(([k,a])=>`<details ${k===''?'open':''}><summary class="small" style="cursor:pointer;padding:6px 0">${k?esc(k)+'/':'This folder'} (${a.length})</summary><div class="tree">${a.map(p=>/\.(png|jpg)$/.test(p)?`<div><a href="/rev/${enc(name)}/${enc(p)}" target="_blank">${esc(k?p.slice(k.length+1):p)}</a></div>`:`<div><button class="text" style="color:inherit" data-reveal="${esc(where)}/${esc(p)}">${esc(k?p.slice(k.length+1):p)}</button></div>`).join('')}</div></details>`).join('')}</section>`;
    }
    const c=S.config,saved=F.filter(f=>f.saved==='saved'&&f.status==='done'),ready=F.filter(f=>f.status==='done'&&f.saved!=='saved'),unchecked=ready.filter(f=>!f.checks.images).length;
    return `<div class="bar"><span>Step 4</span></div><h1 class="say"><span>Save the results</span>${saved.length} of ${plural(F.length,'folder')} saved.</h1>
    <p class="lede">Processing and your adjustments stay in a working copy until you save. Saving copies a folder into <code>${esc(c.output)}</code>, one subfolder per scan folder, and updates <code>experiment_summary.csv</code>. Plots use saved folders only.</p>
    <div class="actions">${ready.length&&!RO()?`<button class="btn" data-store="*">Save ${plural(ready.length,'folder')}</button>`:''}<button class="btn quiet" data-reveal="">Show in ${S.platform==='Darwin'?'Finder':'folder'}</button>${saved.length?'<button class="text" data-reveal="experiment_summary.csv">Show experiment_summary.csv</button>':''}</div>
    ${unchecked?`<p class="small warn" style="margin-top:10px">${plural(unchecked,'folder')} of these ${unchecked===1?'is':'are'} not checked on step 3 yet.</p>`:''}
    <div class="scroll part" style="margin-top:20px"><table><thead><tr><th>Folder</th><th>Processing</th><th>Positions</th><th>Images and counts</th><th>Adjusted</th><th>Saved</th></tr></thead><tbody>${F.map(f=>`<tr class="go" data-open="files-${esc(f.name)}"><td><b>${esc(f.name)}</b></td><td>${statusText(f)}</td>${['positions','images'].map(s=>`<td><span class="st">${icon(state(s,f))}${{done:'Checked',live:'Not checked',fix:'Look again',ahead:'–'}[state(s,f)]}</span>${state(s,f)==='done'&&f.checked_at?.[s]?`<small>${esc(day(f.checked_at[s]))}</small>`:''}</td>`).join('')}<td class="num small">${f.adjusted?plural(f.adjusted,'capture'):'–'}</td><td>${savedText(f)}</td></tr>`).join('')}</tbody></table></div>${saved.length?methodsBox():''}`;
  },
  plots(){
    const done=F.filter(f=>f.saved==='saved');
    if(!S.config.output)return `<h1 class="say">Plots <span>Choose folders first.</span></h1>`;
    if(!done.length)return `<h1 class="say">Nothing to plot yet <span>Save at least one folder on step 4.</span></h1><p><a href="#files">Save results</a></p>`;
    const seg=(k,opts,label)=>`<label class="f">${label}<div class="seg" style="margin:0">${opts.map(([v,t])=>`<button data-p="${k}" data-v="${esc(JSON.stringify(v))}" aria-pressed="${JSON.stringify(P[k])===JSON.stringify(v)}">${t}</button>`).join('')}</div></label>`;
    const ctl={compare:[seg('measures',[['area','Area'],['cells','Colonies']],'Measure'),seg('unit',[['sample','Sample'],['folder','Scan folder']],'Each dot is a'),seg('split',[[false,'Condition'],[true,'Position'],['sample','Sample']],'Bars for'),seg('style',[['dots','Dots'],['bars','Bars'],['paired','Live + dead']],'Style')],
      profile:[seg('bands',[[4,'4'],[8,'8'],[16,'16']],'Bands across the image'),seg('unit',[['sample','Sample'],['folder','Scan folder']],'Average over'),seg('units',[['um','µm'],['px','Pixels']],'Units')],
      scatter:[seg('by',[['condition','One panel per condition'],['capture','One folder, panel per capture']],'Panels'),P.by==='capture'?`<label class="f">Folder<select id="pfolder">${done.map(f=>`<option ${f.name===P.folder?'selected':''}>${esc(f.name)}</option>`).join('')}</select></label>`:'',seg('sunits',[['px','Pixels'],['um','µm']],'Units'),seg('fixed',[[true,'Fixed, area 0 to 800 px'],[false,'Fit to the data']],'Axes')]}[P.kind];
    const wait=!plotRes,r=plotRes||(oldRes?.out===S.config.output?oldRes:null);
    return `<div class="bar"><span>Step 5, ${done.length} of ${plural(F.length,'folder')} saved</span></div><h1 class="say"><span>Plots</span>${{compare:'How do the conditions compare?',profile:'Where are live and dead areas, from the tube center to the outer layer?',scatter:'Where is each colony, and how big is it?'}[P.kind]}</h1>
    <nav class="tabs" aria-label="Plot">${[['compare','Conditions compared'],['profile','Center to outer'],['scatter','Position and size']].map(([k,t])=>`<a href="#plots" data-p="kind" data-v='"${k}"' ${P.kind===k?'aria-current="page"':''}>${t}</a>`).join('')}</nav>
    <div class="pctl">${ctl.join('')}</div>
    ${figPanels(done,r,seg)}
    ${P.kind!=='scatter'?`<p class="small soft" style="margin-top:12px;max-width:80ch">${P.unit==='sample'?`<b style="color:var(--ink)">Sample</b> is the number in the folder name: A3_P1 is condition A, sample 3, position P1. A sample's positions (A3_P1, A3_P2, A3_P3) are averaged into one dot, because they come from the same tube and aren't independent.`:`<b style="color:var(--ink)">Scan folder</b>: every folder (A3_P1, A3_P2, …) is its own dot. Positions of the same sample count as separate, so the error bars can look smaller than they really are.`}</p>`:''}
    <div ${wait?'class="drawing" inert aria-busy="true"':''}>${r?.error?`<p class="warn part" style="margin-top:28px">${esc(r.error)}</p>`:!r?'<p class="soft part" style="margin-top:28px">Drawing…</p>':`
    ${r.missing.length?`<p class="small soft" style="margin-top:22px">Uses the ${plural(r.folders.length,'folder')} saved so far. Not in it yet: ${esc(r.missing.join(', '))}.</p>`:''}
    <p class="small soft" style="margin-top:${r.missing.length?6:22}px">${wait?'Drawing…':'Point at a dot or bar to see its numbers. Click a dot to open that folder on step 3.'}</p>
    <figure class="figure">${r.svg}</figure>
    ${saveBox(r)}
    <details class="part" data-k="numbers" ${openP('numbers')?'open':''} style="margin-top:20px"><summary class="small" style="cursor:pointer;padding:6px 0">The numbers in this plot</summary><div class="scroll"><table class="small"><thead><tr>${Object.keys(r.table[0]||{}).map(k=>`<th>${esc(k.replace(/_/g,' '))}</th>`).join('')}</tr></thead><tbody>${r.table.map(t=>`<tr>${Object.values(t).map(v=>`<td class="num">${esc(v??'–')}</td>`).join('')}</tr>`).join('')}</tbody></table></div></details>${savedList()}`}</div>`;
  },
  settings(){
    const s=S.settings,d=S.defaults;
    if(!S.config.output)return `<h1 class="say">Settings <span>Choose a results folder first. Settings are saved with each experiment's results.</span></h1><p><a href="#folders">Choose folders</a></p>`;
    return `<h1 class="say"><span>Settings for this experiment</span>Saved in the results folder, so everyone who opens it uses the same.</h1>
    <div class="two part" style="margin-top:32px"><section><h2>Particle analysis</h2>
      <label class="f">Engine<div class="seg" style="margin:0"><button data-engine="python" aria-pressed="${s.engine==='python'}">Python</button><button data-engine="imagej" aria-pressed="${s.engine==='imagej'}" ${S.java?'':'disabled'}>Fiji${S.java?'':' (optional, not installed)'}</button></div></label>
      <p class="small soft" style="margin-top:8px">Use Python. It gives the same particles, area and shape values as Fiji's Analyze Particles, needs nothing else installed and is faster. Fiji is an optional check (see the README).</p>
      <label class="f" style="margin-top:20px;max-width:220px">Smallest particle, in pixels<input id="min" type="number" min="0" step="1" value="${s.min_size}"></label>
      <p class="small soft" style="margin-top:8px">1 counts every particle, like the old Fiji script. Raise it to leave out single-pixel specks.</p></section>
      <section><h2>Brightness and contrast of the saved images</h2><p class="small soft">Raw values (0 to 4095) shown as black and full colour. Only the images change; counts use the raw data.</p>
      ${[['FITC','Green (FITC)'],['TRITC','Red (TRITC)']].map(([k,t])=>`<div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:14px"><label class="f">${t}, black at<input id="${k}lo" type="number" min="0" value="${s.display[k][0]}"></label><label class="f">full at<input id="${k}hi" type="number" min="1" value="${s.display[k][1]}"></label></div>`).join('')}
      <p class="small soft" style="margin-top:8px">Default: green ${d.display.FITC.join(' to ')}, red ${d.display.TRITC.join(' to ')}.</p></section></div>
    <div class="actions part"><button class="btn" id="save">Save settings</button><button class="text" id="reset">Back to defaults</button><span class="small soft">Folders processed with other settings will show “Settings changed” until processed again.</span></div>`;
  }
};
const median=a=>{const b=a.filter(x=>x!=null).sort((x,y)=>x-y);return b.length?b[b.length>>1]:1};
const SIZE={green:['#cfe8d6','#8cc79e','#3f9b5c','#1d6e37'],red:['#fad6ce','#f4a493','#ee6f5a','#b23d2a']};
function mix(r,c,small){const a=[r[c+'_n_1px'],r[c+'_n_2_4px'],r[c+'_n_5_9px'],r[c+'_n_10px_plus']],t=a.reduce((x,y)=>x+y,0)||1;return `<span class="mix" ${small?'':'style="width:100%"'} data-tip="${c==='green'?'Green':'Red'} cells by size. 1 px: ${a[0]}, 2–4 px: ${a[1]}, 5–9 px: ${a[2]}, 10 px or more: ${a[3]}">${a.map((x,i)=>x?`<i style="width:${100*x/t}%;background:${SIZE[c][i]}"></i>`:'').join('')}</span>`}
function pair(name,c){
  return `<figure class="pair ${c.use?'':'off'}"><div class="imgs"><img src="${thumb(name,c.file,'td')}" alt="${esc(c.file)} brightfield" loading="lazy"><img src="${thumb(name,c.file,'comp')}" alt="${esc(c.file)} composite" loading="lazy"><div class="side"><span>center</span><span>outer</span></div></div>
  <figcaption><b>${esc(c.file)}</b><span class="soft">${c.use?`turned ${c.rot}°`:'not used'}</span></figcaption>${!c.use?`<p class="small soft" style="margin:2px 0 0">Replaced by ${esc(c.retake_of||'a retake')}, taken later at the same spot.</p>`:''}${c.flags?`<p class="small warn" style="margin:2px 0 0">${esc(c.flags)}</p>`:''}</figure>`;
}
function stage(cs){
  const R=Math.max(...cs.map(c=>Math.hypot(c.dx,c.dy)),1),k=70/R;
  return `<svg class="stage" viewBox="-100 -100 200 200" width="200" height="200" role="img" aria-label="Stage positions of ${cs.length} scans around the middle of the cut"><circle class="ring" r="6"/><circle class="ring" r="70" style="stroke-dasharray:1 4"/>${cs.map(c=>{const x=-c.dx*k,y=c.dy*k,n=c.file.replace(/\D/g,'')||'0';return `<line class="ray" x1="0" y1="0" x2="${x}" y2="${y}"/><circle class="dot ${c.use?c.flags?'bad':'':'off'}" cx="${x}" cy="${y}" r="5"><title>${esc(c.file)}: ${c.angle}° from the middle, turned ${c.rot}°</title></circle><text class="lab" x="${x*(c.use?1.22:1.42)}" y="${y*(c.use?1.22:1.42)+4}" text-anchor="middle" ${c.use?'':'style="fill:var(--soft);font-weight:400"'}>${n}</text>`}).join('')}</svg>`;
}
function progress(){const t=(job.queue||[]).length+(job.current?1:0),pct=job.steps?100*job.step/job.steps:0;return `<div class="prog"><div class="small"><span class="live">Processing ${esc(job.current||'')}</span><span class="soft">: ${esc(job.message)}${t>1?`. ${plural(t-1,'folder')} after this one.`:''}</span></div><div class="line"><i style="width:${pct}%"></i></div></div>`}

// ---------- drawing
function route(){const h=(location.hash.slice(1)||'folders').replace(/^(quality|counts)(?=-|$)/,'images'),i=h.indexOf('-');return i<0?[h,'']:[h.slice(0,i),decodeURIComponent(h.slice(i+1))]}
async function draw(fade){
  if(!S)return;let [v,arg]=route();if(!views[v])v='folders';
  if(['positions','images'].includes(v)&&!arg&&F.length){const f=F.find(f=>['live','fix'].includes(state(v,f)))||F[0];history.replaceState(null,'',`#${v}-${encodeURIComponent(f.name)}`);arg=f.name}
  if(v==='plots'&&S.config.output&&F.some(f=>f.saved==='saved'))setTimeout(plot);
  const name=arg.split('/')[0];if(name&&row(name)&&!D[name]&&!LOADERR[name])load(name);
  if(name&&row(name)){const i=F.findIndex(f=>f.name===name);[F[i-1],F[i+1]].forEach(f=>{if(f&&!D[f.name])load(f.name,true)})}
  const a=document.activeElement?.id;main.innerHTML=views[v](arg);if(a&&$('#'+CSS.escape(a)))$('#'+CSS.escape(a)).focus({preventScroll:true});
  document.querySelectorAll('#nav a').forEach(x=>x.hash==='#'+(v==='settings'?'settings':v==='folders'?'folders':'-')?x.setAttribute('aria-current','page'):x.removeAttribute('aria-current'));
  $('#exp').textContent=S.config.input?S.config.input.split('/').slice(-1)[0]+(S.config.output?'  →  '+S.config.output.split('/').slice(-2).join('/'):''):'';
  $('#tip').hidden=true;track();if(v==='plots')hookFigure();
  if(keepY!=null&&(!name||D[name])){scrollTo(0,keepY);keepY=null}
  if(v!=='images')big=false;applyZoom();document.body.classList.toggle('noscroll',big);
  if(fade){scrollTo(0,0);main.classList.remove('in');main.offsetWidth;main.classList.add('in')}
}
const loading={};
const LOADERR={};
const loadingMsg=name=>LOADERR[name]?`<p class="warn">Couldn't load ${esc(name)}: ${esc(LOADERR[name])}</p><div class="actions"><button class="btn quiet" data-reload="${esc(name)}">Try again</button></div>`:'<p class="soft">Loading…</p>';
async function load(name,quietly){if(loading[name])return;loading[name]=1;try{D[name]=await api('/api/folder/'+encodeURIComponent(name));delete LOADERR[name];if(!quietly||route()[1].split('/')[0]===name)draw()}catch(e){LOADERR[name]=e.message;if(!quietly||route()[1].split('/')[0]===name)draw()}finally{delete loading[name]}}
async function refresh(){
  try{S=await api('/api/state');job=S.job;F=S.config.input||S.config.output?await api('/api/folders'):[];D={};sel=new Set([...sel].filter(n=>row(n)));draw()}
  catch(e){main.innerHTML=`<h1 class="say">The app isn't answering <span>${esc(e.message)} Start it again with Start.command, then reload this page.</span></h1>`}
}
// while processing: poll; reload folder rows whenever a folder finishes
let poll;function watch(){clearInterval(poll);poll=setInterval(async()=>{try{const s=await api('/api/state');job=s.job;const key=JSON.stringify([job.done,job.errors,job.current]);if(key!==lastDone){lastDone=key;F=await api('/api/folders');D={}}
  if(!job.running){clearInterval(poll);F=await api('/api/folders');D={};say('Processing finished',4000)}draw()}catch(e){}},1000)}

// ---------- folder browser (used when there is no system folder picker)
async function browse(target,path){
  const dlg=$('#browse');let d;try{d=await api('/api/dirs?path='+encodeURIComponent(path||$('#'+target).value||''))}catch(e){return say(e.message)}
  dlg.innerHTML=`<h2 style="margin-bottom:4px">Choose a folder</h2><p class="small soft" style="overflow-wrap:anywhere">${esc(d.path)}${d.nd2?` <b>(${plural(d.nd2,'scan')} here)</b>`:''}</p>
  <div class="seg" style="margin:6px 0 0 -11px">${d.roots.map(r=>`<button data-go="${esc(r)}">${esc(r.split('/').pop()||r)}</button>`).join('')}</div>
  <div class="list"><button data-go="${esc(d.parent)}">↑ Up one folder</button>${d.dirs.map(x=>`<button data-go="${esc(d.path+'/'+x)}">${esc(x)}</button>`).join('')}</div>
  <div class="actions" style="margin:0"><button class="btn" data-use="${esc(d.path)}">Use this folder</button><button class="text" data-close>Cancel</button></div>`;
  dlg.onclick=e=>{const b=e.target.closest('button');if(!b)return;if(b.dataset.go)browse(target,b.dataset.go);else if(b.dataset.use){$('#'+target).value=b.dataset.use;dlg.close();setPaths()}else if('close' in b.dataset)dlg.close()};
  if(!dlg.open)dlg.showModal();
}
// A new scan folder with the results folder left as it was gets its own results folder: the one it
// used last time, or a new one in Documents. The app asks before using results from another scan folder.
let pathWarn=null;   // a results folder from another experiment, waiting for the person to choose
async function setPaths(force){pathWarn=null;
  const input=$('#in').value.trim().replace(/\/+$/,'');let output=$('#out').value.trim();const was=S.config;
  if(input&&input!==was.input&&(!output||output===was.output)){const last=(was.recent||[]).find(r=>r.input===input&&r.output);
    output=last?last.output:S.results_home+'/'+input.split('/').pop();$('#out').value=output;
    say(last?'Using the results folder this scan folder had last time.':'Results for this scan folder will go to a new folder in Documents. Change it if you like.',6000)}
  try{await api('/api/config',{input,output,force:!!force});sel.clear();main.innerHTML='<p class="say">Reading the scan folders…</p>';await refresh()}
  catch(e){if(e.status===409&&e.data?.owner){pathWarn={input,output,owner:e.data.owner};draw();return}
    say(e.message,7000)}
}

// ---------- events
main.addEventListener('click',async e=>{
  const t=e.target.closest('button,[data-open],[data-p],#view');if(!t)return;const d=t.dataset;
  try{
    if(d.open){location.hash=d.open;return}
    if(d.pick){if(S.platform==='Darwin'){say('Choose the folder in the window that opened',0);const r=await api('/api/pick',{prompt:d.pick==='in'?'Choose the experiment folder with the scans':'Choose a folder for the results'});say('');if(r.path){$('#'+d.pick).value=r.path;setPaths()}}else browse(d.pick)}
    else if(d.recent){const r=JSON.parse(d.recent);$('#in').value=r.input;$('#out').value=r.output;setPaths()}
    else if(d.run){const names=d.run==='new'?F.filter(f=>f.status!=='done').map(f=>f.name):[...sel];job=await api('/api/process',{folders:names});sel.clear();watch();draw()}
    else if(d.process!==undefined){job=await api('/api/process',{folders:[d.process]});watch();location.hash='folders'}
    else if('cancel' in d){job=await api('/api/cancel',{});say('Stops after the current folder');draw()}
    else if(d.check){const r=await api('/api/check',{folder:d.f,step:d.check,on:d.on==='1'});F[F.findIndex(f=>f.name===d.f)]=r;draw();say(d.on==='1'?'Saved':'Removed')}
    else if(d.layer){layer=d.layer;draw()}
    else if('zreset' in d){Z={s:1,x:0,y:0};applyZoom()}
    else if(d.reload){delete LOADERR[d.reload];delete D[d.reload];load(d.reload)}
    else if('adjreset' in d){resetAdj(false)}
    else if('adjall' in d){commitAdj(true)}
    else if('adjresetall' in d){resetAdj(true)}
    else if(d.p){P[d.p]=JSON.parse(d.v);try{localStorage.setItem('plot2',JSON.stringify(P))}catch(e){};plot();if(t.tagName==='A')e.preventDefault()}
    else if(d.reveal!==undefined){await api('/api/reveal',{path:d.reveal})}
    else if(d.store){const names=d.store==='*'?F.filter(f=>f.status==='done'&&f.saved!=='saved').map(f=>f.name):[d.store];say('Saving…',0);const r=await api('/api/save',{folders:names});F=r.folders;names.forEach(n=>delete D[n]);plotKey='';say(r.saved.length?`Saved ${plural(r.saved.length,'folder')}${r.skipped.length?`; ${r.skipped.length} not ready`:''}`:'Nothing to save',5000);draw()}
    else if(d.engine){if(!t.disabled){document.querySelectorAll('[data-engine]').forEach(b=>b.setAttribute('aria-pressed',b===t))}}
    else if(t.id==='save'||t.id==='reset'){const def=S.defaults,v=id=>+$('#'+id).value;const s=t.id==='reset'?def:{engine:$('[data-engine][aria-pressed=true]').dataset.engine,min_size:v('min'),display:{FITC:[v('FITClo'),v('FITChi')],TRITC:[v('TRITClo'),v('TRITChi')]}};S.settings=await api('/api/settings',s);F=await api('/api/folders');D={};draw();say('Settings saved')}
  }catch(err){say(err.message,7000)}
});
main.addEventListener('change',e=>{const t=e.target;if(t.id==='pfolder'){P.folder=t.value;try{localStorage.setItem('plot2',JSON.stringify(P))}catch(e){};plot();return}if(t.id==='in'||t.id==='out')setPaths();else if(t.dataset.sel){t.checked?sel.add(t.dataset.sel):sel.delete(t.dataset.sel);draw()}else if(t.id==='all'){sel=t.checked?new Set(F.map(f=>f.name)):new Set();draw()}});
// Keys: left/right folders, Enter checked + next folder, U undo, up/down captures, 1-5 layers, Z zoom
// Step 3: one dot per capture (filled = looked at, ringed = open now, dashed = retake not used).
// A capture counts as looked at after a second on screen; kept with the folder's checks.
let seenTimer=null;
const unseen=name=>{const f=row(name),d=D[name];if(!f||!d?.summary)return [];const v=new Set(f.seen||[]);return d.summary.filter(r=>r.use&&!v.has(r.file))};
function capDots(name,s,file){const v=new Set(row(name)?.seen||[]),u=s.filter(r=>r.use),k=u.filter(r=>v.has(r.file)).length;
  const dots=s.map(r=>`<button class="cd${r.use?'':' off'}${v.has(r.file)?' seen':''}${r.file===file?' now':''}" data-open="images-${esc(name)}/${esc(r.file)}" aria-label="${esc(r.file)}${r.use?(v.has(r.file)?', looked at':', not looked at yet'):', retake, not used'}" data-tip="${esc(r.file)}${r.use?'':' (retake, not used)'}"></button>`).join('');
  return `<div class="cdots">${dots}<span class="small soft">${k===u.length?`All ${u.length} looked at`:`${k} of ${u.length} looked at, ${u.length-k} to go`}</span></div>`}
function watchSeen(name,file){clearTimeout(seenTimer);if(RO())return;if((row(name)?.seen||[]).includes(file))return;
  seenTimer=setTimeout(async()=>{const [v,arg]=route();if(v!=='images'||arg.split('/')[0]!==name)return;const cur=(arg.split('/')[1]||D[name]?.summary?.[0]?.file);if(cur!==file)return;
    try{const r=await api('/api/seen',{folder:name,file});const f=row(name);if(f)f.seen=r.seen;
      const el=document.querySelector('.cdots');if(el&&D[name]?.summary)el.outerHTML=capDots(name,D[name].summary,file)}catch(e){}},1000)}
async function checkAndNext(){
  const [v,arg]=route(),name=arg.split('/')[0],f=row(name);if(!['positions','images'].includes(v)||!f)return;
  if(v!=='positions'&&f.status==='new')return say('Process this folder first');
  if(RO())return say("Results only: marks can't be changed",4000);
  const left=v==='images'?unseen(name).length:0;
  let noted=false;
  try{if(!f.checks[v]){F[F.findIndex(x=>x.name===name)]=await api('/api/check',{folder:name,step:v,on:true});noted=left>0;say(left?`${name}: checked. ${left} ${left===1?'capture':'captures'} not looked at yet`:`${name}: checked`,left?5000:undefined)}
    const i=F.findIndex(x=>x.name===name),n=[...F.slice(i+1),...F.slice(0,i)].find(x=>['live','fix'].includes(state(v,x)));
    if(n)location.hash=`${v}-${n.name}`;else{draw();if(!noted)say(`Every folder is checked in this step`,4000)}}catch(err){say(err.message,6000)}
}
async function uncheck(){const [v,arg]=route(),name=arg.split('/')[0];if(!['positions','images'].includes(v)||!row(name)?.checks[v])return;try{F[F.findIndex(x=>x.name===name)]=await api('/api/check',{folder:name,step:v,on:false});draw();say(`${name}: check removed`)}catch(err){say(err.message,6000)}}
function capture(d){const [v,arg]=route();if(v!=='images')return false;const [name,file]=arg.split('/'),s=D[name]?.summary;if(!s)return false;const i=Math.max(0,s.findIndex(r=>r.file===file)),n=s[i+d];if(n)location.hash=`${v}-${name}/${n.file}`;return true}
addEventListener('keydown',e=>{
  if(e.target.closest?.('input,select,textarea,button,a,dialog')&&e.key!=='ArrowLeft'&&e.key!=='ArrowRight'||e.target.matches?.('input,select,textarea')||e.metaKey||e.ctrlKey||e.altKey||e.shiftKey||e.repeat&&e.key==='Enter')return;
  const k=e.key,go=id=>{if($(id)){e.preventDefault();$(id).click()}};
  if(k==='ArrowLeft')go('#prev');else if(k==='ArrowRight')go('#next');
  else if(k==='Enter'){e.preventDefault();checkAndNext()}
  else if(k==='u'||k==='U'||k==='Backspace'){e.preventDefault();uncheck()}
  else if((k==='ArrowUp'||k==='ArrowDown')&&capture(k==='ArrowUp'?-1:1))e.preventDefault();
  else if(/^[1-6]$/.test(k)&&$('[data-layer]')){const b=document.querySelectorAll('[data-layer]')[k-1];if(b)b.click()}
  else if(k==='Escape'&&big){big=false;draw()}
  else if(k===' '&&$('#view')){e.preventDefault();big=!big;draw()}
  else if((k==='+'||k==='=')&&$('#view')){const v=$('#bigview')||$('#view'),r=v.getBoundingClientRect();zoomAt(v,1.5,r.left+r.width/2,r.top+r.height/2)}
  else if((k==='-'||k==='_')&&$('#view')){const v=$('#bigview')||$('#view'),r=v.getBoundingClientRect();zoomAt(v,1/1.5,r.left+r.width/2,r.top+r.height/2)}
  else if(k==='0'&&$('#view')){Z={s:1,x:0,y:0};applyZoom()}
});
let lastView=route()[0],keepY=null,dragged=false,drag=null;
main.addEventListener('wheel',e=>{const v=e.target.closest('#view,#bigview');if(!v)return;e.preventDefault();zoomAt(v,Math.exp(-e.deltaY*(e.ctrlKey?0.012:0.003)),e.clientX,e.clientY)},{passive:false});
main.addEventListener('pointerdown',e=>{const v=e.target.closest('#view,#bigview');if(!v||e.button)return;drag=[e.clientX,e.clientY,Z.x,Z.y,v];dragged=false});
addEventListener('pointermove',e=>{if(!drag)return;const dx=e.clientX-drag[0],dy=e.clientY-drag[1];if(Math.abs(dx)+Math.abs(dy)>4)dragged=true;if(dragged){const w=drag[4].clientWidth;Z.x=drag[2]+dx/w;Z.y=drag[3]+dy/w;clampZ();applyZoom();drag[4].classList.add('drag')}});
addEventListener('pointerup',()=>{if(drag){const v=drag[4];v.classList.remove('drag');if(!dragged){big=v.id==='view';draw()}}drag=null;dragged=false});
main.addEventListener('click',e=>{if(e.target.id==='bigwrap'){big=false;draw()}});
addEventListener('hashchange',()=>{const v=route()[0],same=v===lastView;keepY=same?scrollY:null;lastView=v;draw(!same)});
const tip=e=>{const a=e.target.closest?.('[data-tip]'),t=$('#tip');if(!a){t.hidden=true;return}t.textContent=a.dataset.tip;t.hidden=false;const r=a.getBoundingClientRect(),w=t.offsetWidth,h=t.offsetHeight;t.style.left=Math.max(8,Math.min(innerWidth-w-8,r.left+r.width/2-w/2))+'px';t.style.top=(r.bottom+h+12>innerHeight?r.top-h-8:r.bottom+8)+'px'};
addEventListener('pointerover',e=>{if(e.pointerType==='mouse')tip(e)});addEventListener('scroll',()=>{$('#tip').hidden=true},{passive:true});
addEventListener('resize',()=>requestAnimationFrame(point));
const root=document.documentElement;try{const m=localStorage.getItem('mode');if(m)root.dataset.mode=m}catch(e){}
$('#mode').onclick=()=>{const cs=getComputedStyle(root).colorScheme,dark=cs==='dark'||cs!=='light'&&matchMedia('(prefers-color-scheme:dark)').matches;root.dataset.mode=dark?'light':'dark';try{localStorage.setItem('mode',root.dataset.mode)}catch(e){}};
$('#foot').innerHTML='Runs on this computer only. <kbd>←</kbd> <kbd>→</kbd> move between folders. <span id="ver"></span>';
refresh().then(()=>{if(job.running)watch()});
// ---------- saving plots: a name, the formats, and whether each panel gets its own file too.
// The list of saved plots comes from plots/ in the results folder, so it shows what's really there.
let SAVED=null,savingNow=false;const SV={open:false,name:'',del:'',...(()=>{try{return JSON.parse(localStorage.getItem('saveopts')||'{}')}catch(e){return {}}})()};
SV.fmts=SV.fmts||{png:true,svg:false,pdf:false};SV.panels=!!SV.panels;
const keepSV=()=>{try{localStorage.setItem('saveopts',JSON.stringify({fmts:SV.fmts,panels:SV.panels}))}catch(e){}};
async function loadSaved(){try{SAVED=await api('/api/plots/saved')}catch(e){SAVED=[]}if(route()[0]==='plots')draw()}
// The suggested name spells out the plot's settings, so two saves of the same plot with different
// choices never get the same name: e.g. "Conditions - area - dot per sample - bars for condition - dots".
function defaultName(){const o=plotOpts(P.kind),t=(FG().titles||{})[plotRes?.stem],num=v=>String(+(+v).toFixed(2));
  const y=o.ymode==='fit'?'y fit':o.ymode==='log'?'y log':o.ymode==='fixed'?`y ${num(o.ymin)} to ${num(o.ymax)}`:'',
    size=o.w||o.h?`${o.w?num(o.w):'auto'} x ${num(o.h||4.8)} in`:'',font=o.font?`${num(o.font)} pt`:'',leg=o.legend?`legend ${o.legend==='top'?'on top':'on the side'}`:'';
  const parts={compare:['Conditions',o.measures==='cells'?'colonies':'area',`dot per ${o.unit==='folder'?'folder':'sample'}`,
      `bars for ${o.split==='sample'?'sample':o.split?'position':'condition'}`,{dots:'dots',bars:'bars',paired:'live and dead'}[o.style]],
    profile:['Center to outer',`${o.bands} bands`,`average over ${o.unit==='folder'?'folder':'sample'}`,o.units==='px'?'px':'µm'],
    scatter:['Position and size',o.by==='capture'?o.folder:'by condition',o.units==='um'?'µm':'px',o.fixed?'area 0 to 800 px':'area fit']}[o.kind];
  return [t,...parts,y,leg,size,font].filter(Boolean).join(' - ')}
const fileUrl=f=>'/out/'+f.split('/').map(encodeURIComponent).join('/');
function saveBox(r){const a=r.saved_as,taken=n=>(SAVED||[]).some(e=>e.name===n.trim());
  const status=!a?'<span class="soft">Not saved yet.</span>':a.state==='saved'?`Saved as <b>${esc(a.name)}</b>, ${esc(day(a.saved))}.`:`<span class="warn">Changed since it was saved as <b>${esc(a.name)}</b> (${esc(day(a.saved))}).</span>`;
  if(!SV.open)return `<div class="actions"><button class="btn" data-sv="open">${a?'Save again…':'Save…'}</button><span class="small">${status}</span></div>`;
  const panels=!(P.kind==='compare'&&P.style==='paired');
  return `<div class="svform part"><p class="small" style="margin:0 0 12px">${status}</p>
    <div class="svgrid"><label for="pname" class="soft">Name</label><input id="pname" value="${esc(SV.name)}" spellcheck="false" aria-describedby="pname-note">
    <span class="soft">Formats</span><div class="svck">${['png','svg','pdf'].map(f=>`<label><input type="checkbox" data-svf="${f}" ${SV.fmts[f]?'checked':''}>${f.toUpperCase()}</label>`).join('')}
      ${panels?`<label><input type="checkbox" data-svp ${SV.panels?'checked':''}>Each panel on its own too</label>`:''}</div></div>
    <p class="small soft" id="pname-note" style="margin:10px 0 12px">${taken(SV.name)?'<span class="warn">A saved plot already has this name. Saving replaces it.</span>':'Saves to <code>plots/</code> in the results folder, with a CSV of the numbers.'}</p>
    <div class="acts"><button class="btn" data-sv="go">${taken(SV.name)?'Replace':'Save'}</button><button class="text" data-sv="cancel">Cancel</button></div></div>`}
function savedList(){if(SAVED===null){loadSaved();return ''}
  return `<section class="part saved"><h3>Saved plots</h3>${!SAVED.length?'<p class="small soft">None yet. Saved plots go to <code>plots/</code> in the results folder.</p>':
    SAVED.map(e=>`<div class="srow">${e.preview?`<img src="${fileUrl('plots/'+e.preview)}" alt="" loading="lazy">`:'<span class="noimg">PDF</span>'}
      <div><b>${esc(e.name)}</b><div class="small soft">${esc((e.formats||[]).map(f=>f.toUpperCase()).join(', '))}${e.panels?', each panel too':''}, ${esc(day(e.saved))}${e.old?', saved before names':''}</div></div>
      <div class="sacts">${e.options?`<button class="text" data-svo="${esc(e.name)}">Open</button>`:''}<button class="text" data-svr="${esc(e.name)}">Show in Finder</button>${SV.del===e.name?`<button class="text warn" data-svd="${esc(e.name)}" data-yes="1">Move to Trash</button><button class="text" data-svd="" >Keep</button>`:`<button class="text" data-svd="${esc(e.name)}">Delete</button>`}</div></div>`).join('')}</section>`}
main.addEventListener('click',async e=>{const b=e.target.closest('[data-sv],[data-svo],[data-svr],[data-svd]');if(!b)return;const d=b.dataset;
  try{
  if(d.sv==='open'){SV.open=true;SV.name=(plotRes?.saved_as&&!plotRes.saved_as.old?plotRes.saved_as.name:'')||defaultName();draw();$('#pname')?.focus()}
  else if(d.sv==='cancel'){SV.open=false;draw()}
  else if(d.sv==='go'){if(savingNow)return;const name=$('#pname').value.trim();if(!name)return say('Give the plot a name first',4000);
    const formats=Object.keys(SV.fmts).filter(f=>SV.fmts[f]);if(!formats.length)return say('Choose at least one format',4000);
    savingNow=true;say('Saving…',0);const r=await api('/api/plot/save',{opts:plotRes.opts,name,formats,panels:SV.panels&&!(P.kind==='compare'&&P.style==='paired')});
    SV.open=false;say(`Saved ${plural(r.files.length,'file')} in plots/`,5000);delete plotCache[plotKeyOf(plotRes.opts)];plotKey='';await loadSaved();plot()}
  else if(d.svo!==undefined){const x=SAVED.find(s=>s.name===d.svo);if(!x)return;const o=x.options;
    Object.assign(P,{ymode:'zero',ymin:'',ymax:'',w:'',h:'',font:'',legend:''},o);if(o.kind==='scatter'&&o.units)P.sunits=o.units;if(o.kind!=='scatter'&&o.units)P.units=o.units;
    try{localStorage.setItem('plot2',JSON.stringify(P))}catch(err){};plot().then(()=>$('.figure')?.scrollIntoView({block:'nearest'}));say(`Opened ${x.name}`,3000)}
  else if(d.svr!==undefined){const x=SAVED.find(s=>s.name===d.svr);if(x)await api('/api/reveal',{path:'plots/'+x.files[0]})}
  else if(d.svd!==undefined){if(d.yes){await api('/api/plots/delete',{name:d.svd});SV.del='';say(`Moved ${d.svd} to the Trash`,4000);delete plotCache[plotKeyOf(plotRes.opts)];plotKey='';await loadSaved();plot()}else{SV.del=d.svd;draw()}}
  }catch(err){say(err.message,6000)}finally{if(d.sv==='go')savingNow=false}});
main.addEventListener('input',e=>{if(e.target.id!=='pname')return;SV.name=e.target.value;const taken=(SAVED||[]).some(x=>x.name===SV.name.trim()),n=$('#pname-note'),g=$('[data-sv="go"]');
  if(n)n.innerHTML=taken?'<span class="warn">A saved plot already has this name. Saving replaces it.</span>':'Saves to <code>plots/</code> in the results folder, with a CSV of the numbers.';if(g)g.textContent=taken?'Replace':'Save'});
main.addEventListener('keydown',e=>{if(e.target.id==='pname'&&e.key==='Enter'){e.preventDefault();$('[data-sv="go"]')?.click()}});
main.addEventListener('change',e=>{const t=e.target;if(t.dataset.svf){SV.fmts[t.dataset.svf]=t.checked;keepSV()}else if(t.dataset.svp!==undefined){SV.panels=t.checked;keepSV()}});

// ---------- figure settings: condition names and order, folders and captures left out, labels and
// titles. Kept in the results folder (cellpipe_figure.json), so every plot and every save uses them.
const FG=()=>S.figure||(S.figure={});
async function saveFG(f){try{S.figure=await api('/api/figure',f);draw();plot()}catch(e){say(e.message,6000)}}
const condsOf=done=>{const o=FG().order||[];return [...new Set(done.map(f=>f.condition))].sort((a,b)=>((o.indexOf(a)+1||99)-(o.indexOf(b)+1||99))||a.localeCompare(b))};
const openP=k=>{try{return (JSON.parse(localStorage.getItem('plotopen')||'{}'))[k]}catch(e){return false}};
function figPanels(done,r,seg){
  const f=FG(),names=f.names||{},hide=new Set(f.hide||[]),hideC=new Set(f.hide_conditions||[]),lo=f.leave_out||{},conds=condsOf(done);
  const what=`<details class="fgp" data-k="what" ${openP('what')?'open':''}><summary>What's in the plots <span class="soft">${hide.size||hideC.size||Object.keys(lo).length?`${[hideC.size?plural(hideC.size,'condition'):'',hide.size?plural(hide.size,'folder'):'',Object.keys(lo).length?plural(Object.keys(lo).length,'capture'):''].filter(Boolean).join(', ')} left out`:'everything saved'}</span></summary>
    <table class="fgt"><thead><tr><th>In</th><th>Condition</th><th>Name in the plots</th><th>Order</th><th>Folders (click to leave one out)</th></tr></thead><tbody>
    ${conds.map((c,i)=>`<tr class="${hideC.has(c)?'off':''}"><td><input type="checkbox" data-fg="cond" data-c="${esc(c)}" ${hideC.has(c)?'':'checked'} aria-label="Include condition ${esc(c)}"></td><td><b>${esc(c)}</b></td>
      <td><input class="nm" data-fg="name" data-c="${esc(c)}" value="${esc(names[c]||'')}" placeholder="${esc(c)}" aria-label="Name for condition ${esc(c)}"></td>
      <td class="ord"><button class="text" data-fg="move" data-c="${esc(c)}" data-d="-1" style="visibility:${i?'visible':'hidden'}" aria-label="Move ${esc(c)} earlier">←</button><button class="text" data-fg="move" data-c="${esc(c)}" data-d="1" style="visibility:${i<conds.length-1?'visible':'hidden'}" aria-label="Move ${esc(c)} later">→</button></td>
      <td><span class="chips">${done.filter(x=>x.condition===c).map(x=>`<button class="chip" data-fg="folder" data-f="${esc(x.name)}" aria-pressed="${!hide.has(x.name)}">${esc(x.name)}</button>`).join('')}</span></td></tr>`).join('')}
    </tbody></table>
    <p class="small soft" style="margin:10px 0 0">${Object.keys(lo).length?`Captures left out (from step 3): ${Object.entries(lo).map(([k,v])=>`<span class="lo">${esc(k.replace('/',' '))}${v?` (${esc(v)})`:''} <button class="text" data-fg="back" data-k="${esc(k)}">Put back</button></span>`).join('')}`:'To leave out one capture, open it on step 3 and choose <i>Leave this capture out of the plots</i>.'} Leaving something out only changes the plots; the results stay as they are. Saved plots list what was left out.</p></details>`;
  const labs=r&&!r.error?r.labels||[]:[],L=f.labels||{},T=f.titles||{};
  const rows=[...labs].sort((a,b)=>(a.where[0]==='Y'?0:1)-(b.where[0]==='Y'?0:1)||a.where.localeCompare(b.where,undefined,{numeric:true})),
    lrow=(where,std,input)=>`<tr><td>${where}</td><td class="soft">${std}</td><td>${input}</td></tr>`;
  const lab=`<details class="fgp" data-k="labels" ${plotRes?'':'inert'} ${openP('labels')?'open':''}><summary>Labels and title</summary>
    <table class="fgt fglt"><thead><tr><th>Where</th><th>Standard text</th><th>Your text</th></tr></thead><tbody>
    ${lrow('Title','none',`<input data-fg="title" data-s="${esc(r?.stem||'')}" value="${esc(T[r?.stem]||'')}" placeholder="Type a title" aria-label="Title of this plot">`)}
    ${rows.map(u=>lrow(esc(u.where),esc(u.text),`<input data-fg="label" data-t="${esc(u.text)}" value="${esc(L[u.text]||'')}" placeholder="Keep the standard text" aria-label="${esc(u.where)}: your text">`)).join('')}
    </tbody></table>
    <p class="small soft" style="margin:10px 0 0">A changed label is used in every plot that has it. The title is for this plot only.</p></details>`;
  // one live and one dead color per condition, the same in every plot
  const C=f.colors||{},eff=r&&!r.error?r.colors||{}:{},swatch=(c,ch,t)=>`<input type="color" data-fg="color" data-c="${esc(c)}" data-ch="${ch}" value="${esc((C[c]||{})[ch]||eff[c]?.[ch]||'#888888')}" aria-label="${t} color for ${esc(names[c]||c)}">`;
  const colp=`<details class="fgp" data-k="colors" ${plotRes?'':'inert'} ${openP('colors')?'open':''}><summary>Colors</summary>
    <table class="fgt"><thead><tr><th>Condition</th><th>Live, green</th><th>Dead, red</th><th></th></tr></thead><tbody>
    ${conds.filter(c=>!hideC.has(c)).map(c=>`<tr><td><b>${esc(names[c]||c)}</b></td><td>${swatch(c,'live','Live')}</td><td>${swatch(c,'dead','Dead')}</td><td>${C[c]?`<button class="text" data-fg="color-reset" data-c="${esc(c)}">Standard colors</button>`:''}</td></tr>`).join('')}
    </tbody></table>
    <p class="small soft" style="margin:10px 0 0">Used in every plot of this experiment. Plots you've already saved keep their colors until you save them again.</p></details>`;
  const num=(k,l,ph,st)=>`<label class="f">${l}<input type="number" data-pp="${k}" value="${esc(P[k])}" placeholder="${ph}" step="${st}" min="0" style="width:96px"></label>`;
  const ax=`<details class="fgp" data-k="axes" ${openP('axes')?'open':''}><summary>Axes, legend, size and text</summary><div class="pctl" style="margin-top:12px">
    ${P.kind!=='scatter'?seg('ymode',[['zero','Start at 0'],['fit','Fit to the data'],['fixed','Fixed range'],['log','Log']],'Y axis'):''}
    ${P.kind!=='scatter'&&P.ymode==='fixed'?`<label class="f">From<input type="number" data-pp="ymin" value="${esc(P.ymin)}" step="any" style="width:96px"></label><label class="f">To<input type="number" data-pp="ymax" value="${esc(P.ymax)}" step="any" style="width:96px"></label>`:''}
    ${legendPlaces()?seg('legend',legendPlaces(),'Legend'):''}
    ${num('w','Panel width (in)','auto','0.1')}${num('h','Panel height (in)','4.8','0.1')}${num('font','Text size (pt)','14','1')}</div>
    <p class="small soft" style="margin:10px 0 0">${P.kind==='scatter'?'This plot sets its own axes (above). ':'A fixed range is the same for every panel, so figures can share a scale. '}Empty fields use the lab style: 4.6 × 4.8 in panels, 14 pt text.</p></details>`;
  // all three sit behind one button; what's been changed shows next to it, so nothing is hidden silently
  const nLo=hide.size+hideC.size+Object.keys(lo).length,changed=[nLo?`${nLo} left out`:'',Object.keys(names).length||(f.order||[]).length?'conditions renamed or reordered':'',
    Object.keys(L).length?plural(Object.keys(L).length,'label')+' changed':'',T[r?.stem]?'title':'',Object.keys(C).length?'colors':'',P.kind!=='scatter'&&P.ymode!=='zero'?{fit:'y axis fit to the data',fixed:'fixed y axis',log:'log y axis'}[P.ymode]:'',
    r?.opts?.legend?`legend ${r.opts.legend==='top'?'on top':'on the side'}`:'',P.w||P.h||P.font?'custom size':''].filter(Boolean),on=openP('all');
  return `<div class="fgbar"><button class="text" data-fgall aria-expanded="${on}">${on?'Hide plot options':'Plot options'}</button>${changed.length?`<span class="small soft">${esc(changed.join(', '))}</span>`:''}</div>${on?`<div class="fgps">${what}${lab}${colp}${ax}</div>`:''}`}
function leaveOut(name,file){const k=`${name}/${file}`,lo=FG().leave_out||{};
  if(k in lo)return `<div><h3>Plots</h3><p class="small warn">Left out of the plots${lo[k]?`: ${esc(lo[k])}`:''}.</p><p class="small"><button class="text" data-fg="back" data-k="${esc(k)}">Put it back</button></p></div>`;
  return `<div class="loask"><h3>Plots</h3><p class="small"><button class="text" data-fg="leave" data-k="${esc(k)}">Leave this capture out of the plots</button></p></div>`}
main.addEventListener('click',e=>{if(!e.target.closest('[data-fgall]'))return;try{const o=JSON.parse(localStorage.getItem('plotopen')||'{}');o.all=!o.all;localStorage.setItem('plotopen',JSON.stringify(o))}catch(err){};draw()});
main.addEventListener('click',e=>{const t=e.target.closest('[data-fg]');if(!t||t.tagName==='INPUT')return;const d=t.dataset,f=structuredClone(FG());
  if(d.fg==='folder'){const h=new Set(f.hide||[]);h.has(d.f)?h.delete(d.f):h.add(d.f);f.hide=[...h];saveFG(f)}
  else if(d.fg==='move'){const done=F.filter(x=>x.saved==='saved'),o=condsOf(done),i=o.indexOf(d.c),j=i+(+d.d);if(j<0||j>=o.length)return;[o[i],o[j]]=[o[j],o[i]];f.order=o;saveFG(f)}
  else if(d.fg==='color-reset'){delete (f.colors||{})[d.c];saveFG(f)}
  else if(d.fg==='back'){delete (f.leave_out||{})[d.k];saveFG(f)}
  else if(d.fg==='leave'){const box=t.closest('p');box.innerHTML=`<input data-fg="reason" data-k="${esc(d.k)}" placeholder="Why (optional), e.g. out of focus" aria-label="Why leave it out" style="width:100%;margin-bottom:8px"><button class="btn" data-fg="leave-ok" data-k="${esc(d.k)}">Leave out</button> <button class="text" data-fg="cancel">Cancel</button>`;box.querySelector('input').focus()}
  else if(d.fg==='leave-ok'){const r=t.closest('p').querySelector('input');(f.leave_out||(f.leave_out={}))[d.k]=r.value.trim();saveFG(f).then(()=>say('Left out of the plots'))}
  else if(d.fg==='cancel')draw()});
main.addEventListener('click',e=>{const b=e.target.closest('[data-pw]');if(!b||!pathWarn)return;const w=pathWarn;
  if(b.dataset.pw==='new'){pathWarn=null;draw();$('#in').value=w.input;$('#out').value=S.results_home+'/'+w.input.split('/').pop();setPaths()}
  else if(b.dataset.pw==='anyway'){pathWarn=null;draw();$('#in').value=w.input;$('#out').value=w.output;setPaths(true)}
  else{pathWarn=null;draw();say('Kept your folders as they were',4000)}});
main.addEventListener('keydown',e=>{const t=e.target;if(t.dataset?.fg==='reason'&&e.key==='Enter'){e.preventDefault();t.parentElement.querySelector('[data-fg="leave-ok"]').click()}else if(t.dataset?.fg==='reason'&&e.key==='Escape')draw()});
main.addEventListener('change',e=>{const t=e.target,d=t.dataset;
  if(d.pp){P[d.pp]=t.value;try{localStorage.setItem('plot2',JSON.stringify(P))}catch(err){};plot();return}
  if(!d.fg||d.fg==='reason')return;const f=structuredClone(FG()),put=(k,key,v)=>{f[k]=f[k]||{};v.trim()?f[k][key]=v.trim():delete f[k][key]};
  if(d.fg==='cond'){const h=new Set(f.hide_conditions||[]);t.checked?h.delete(d.c):h.add(d.c);f.hide_conditions=[...h]}
  else if(d.fg==='name')put('names',d.c,t.value);else if(d.fg==='label')put('labels',d.t,t.value);else if(d.fg==='title')put('titles',d.s,t.value);else if(d.fg==='color'){f.colors=f.colors||{};f.colors[d.c]={...f.colors[d.c],[d.ch]:t.value}}else return;
  saveFG(f)});
main.addEventListener('toggle',e=>{const k=e.target.dataset?.k;if(!k||!e.target.matches('details[data-k]'))return;try{const o=JSON.parse(localStorage.getItem('plotopen')||'{}');o[k]=e.target.open;localStorage.setItem('plotopen',JSON.stringify(o))}catch(err){}},true);
// Hover and click on the plot: each dot, bar and line point carries an id in the SVG, and the
// server says what it is. The nearest dot within 12 px wins, then a bar under the pointer.
// Step 4: a methods paragraph written from the saved results. Cleared when what's saved changes.
let MT=null;
const mtKey=()=>S.config.output+F.map(f=>f.name+f.saved+(f.saved_at||'')).join();
function methodsBox(){const m=MT&&MT.key===mtKey()?MT:null;
  return `<section class="part methods"><h2>Methods text</h2><p class="small soft">A paragraph for a paper, written from the settings and versions recorded with the saved folders. Fill in the parts in [brackets], which the results don't record.</p>
  ${!m?'<div class="actions"><button class="btn quiet" data-mt="write">Write methods text</button></div>':`${m.notes.map(n=>`<p class="small warn">${esc(n)}</p>`).join('')}
  <div class="mtext">${m.text.split('\n\n').map(p=>`<p>${esc(p).replace(/\[[^\]]+\]/g,'<mark>$&</mark>')}</p>`).join('')}</div><div class="actions"><button class="btn quiet" data-mt="copy">Copy text</button></div>`}</section>`}
main.addEventListener('click',async e=>{const b=e.target.closest('[data-mt]');if(!b)return;
  try{if(b.dataset.mt==='copy'){await navigator.clipboard.writeText(MT.text);return say('Methods text copied')}
    const key=mtKey();MT={...await api('/api/methods'),key};draw()}catch(err){say(err.message,5000)}});
function hookFigure(){const fig=$('.figure'),r=plotRes;if(!fig||!r?.marks?.length)return;
  const ms=r.marks.map(m=>({...m,el:fig.querySelector('#'+CSS.escape(m.id))})).filter(m=>m.el),t=$('#tip');let cur=null;
  const find=(x,y)=>{let best=null,bd=12;for(const m of ms)if(m.kind==='dot'){const b=m.el.getBoundingClientRect(),dd=Math.hypot(x-b.left-b.width/2,y-b.top-b.height/2);if(dd<bd){bd=dd;best=m}}
    if(best)return best;for(const m of ms)if(m.kind==='bar'){const b=m.el.getBoundingClientRect();if(x>=b.left-3&&x<=b.right+3&&y>=b.top-5&&y<=b.bottom+5)return m}return null};
  fig.onpointermove=e=>{const m=find(e.clientX,e.clientY);if(m!==cur){cur=m;ms.forEach(x=>x.el.classList.toggle('hot',x===m));fig.style.cursor=m?.open?'pointer':''}
    if(!m){t.hidden=true;return}t.textContent=m.tip+(m.open?`\nClick to open ${m.open} on step 3`:'');t.hidden=false;
    const b=m.el.getBoundingClientRect(),w=t.offsetWidth,h=t.offsetHeight;t.style.left=Math.max(8,Math.min(innerWidth-w-8,b.left+b.width/2-w/2))+'px';t.style.top=(b.top-h-10<8?b.bottom+10:b.top-h-10)+'px'};
  fig.onpointerleave=()=>{cur=null;t.hidden=true;fig.style.cursor='';ms.forEach(x=>x.el.classList.remove('hot'))};
  fig.onclick=()=>{if(cur?.open){t.hidden=true;location.hash='images-'+encodeURIComponent(cur.open)}}}


// ---------- updates: the app looks for a newer release on GitHub, and installs it when asked.
let U=null,updating=false;
async function checkUpdate(now){
  try{U=await api('/api/update'+(now?'?now=1':''))}catch(e){return}
  $('#upd').hidden=!U.newer;
  $('#ver').innerHTML=`Version ${esc(U.version)}.${U.clone?'':` <button class="text" id="updcheck">Check for updates</button>`}`;
  let seen='';try{seen=localStorage.getItem('updseen')}catch(e){}
  const l=U.last,key=l?`${l.from}>${l.to}:${l.state}`:'';
  if(l&&key!==seen&&l.state!=='trying'){try{localStorage.setItem('updseen',key)}catch(e){}
    say(l.state==='done'?`Updated to version ${l.to}`:`Version ${l.to} didn't start, so the app went back to version ${U.version}`,8000)}
  if(now)U.newer?showUpdate():say(U.error?"Couldn't reach GitHub. Check the internet connection.":'You have the newest version',5000)}
function showUpdate(msg){const d=$('#update');
  d.innerHTML=`<h2 id="update-t" style="margin-bottom:4px">Version ${esc(U.latest)} is available</h2><p class="small soft">You have version ${esc(U.version)}.</p>
  ${U.notes.length?`<ul class="small">${U.notes.map(n=>`<li>${esc(n)}</li>`).join('')}</ul>`:''}
  <p class="small soft">Your scans, results and chosen folders stay as they are. The app restarts and this page reloads by itself.</p>
  <p class="small" id="updmsg" role="status">${msg?`<span class="warn">${esc(msg)}</span>`:U.blocked?esc(U.blocked):''}</p>
  <div class="actions"><button class="btn" id="updgo" ${U.blocked?'disabled':''}>Update</button><button class="text" id="updno">Not now</button></div>`;
  if(!d.open)d.showModal()}
async function runUpdate(){if(updating)return;updating=true;const from=U.version,m=$('#updmsg');
  $('#updgo').disabled=true;$('#updno').hidden=true;m.textContent='Downloading…';
  try{await api('/api/update',{})}catch(e){updating=false;return showUpdate(e.message)}
  m.textContent='Restarting. This can take a minute if libraries changed…';
  const t=Date.now();let down=false;
  const wait=async()=>{let u=null;try{u=await api('/api/update')}catch(e){down=true}
    if(u&&u.last?.state!=='trying'&&(u.version!==from||down))return location.reload();
    if(Date.now()-t>180000)m.textContent="This is taking longer than usual. Look at the app's terminal window; if it has closed, start the app again.";
    setTimeout(wait,1000)};setTimeout(wait,1500)}
$('#update').addEventListener('cancel',e=>{if(updating)e.preventDefault()});
document.addEventListener('click',e=>{const t=e.target.closest('#upd,#updcheck,#updgo,#updno');if(!t)return;
  if(t.id==='upd')showUpdate();else if(t.id==='updcheck'){say('Checking…',0);checkUpdate(true)}else if(t.id==='updgo')runUpdate();else $('#update').close()});
checkUpdate();
}
