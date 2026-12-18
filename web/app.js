{
const $=s=>document.querySelector(s),main=$('#main');
// Folder paths split on / and on Windows' \ too
const parts=p=>String(p||'').split(/[\\/]/),fileApp=()=>S?.platform==='Darwin'?'Finder':S?.platform==='Windows'?'Explorer':'folder',bin=()=>S?.platform==='Windows'?'the Recycle Bin':'the Trash';
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const plural=(n,w,ws)=>`${n} ${n===1?w:ws||w+'s'}`;
let quiet;const say=(t,ms=2600)=>{clearTimeout(quiet);$('#say').textContent=t;if(ms)quiet=setTimeout(()=>{$('#say').textContent=''},ms)};
const enc=p=>p.split('/').map(encodeURIComponent).join('/');
// The address of a page of a folder (and one of its files); names can have any character
const to=(step,name,file)=>`${step}-${encodeURIComponent(name)}${file?'/'+encodeURIComponent(file):''}`;
let exp_='';   // the experiment this page shows: sent along, so an old window can't change another one
// The last messages of trouble, for "Report a problem"
const PROBLEMS=[],problem=t=>{PROBLEMS.push(String(t));PROBLEMS.splice(0,PROBLEMS.length-5)};
addEventListener('error',e=>problem(e.message&&`${e.message} (${(e.filename||'').split('/').pop()}:${e.lineno})`||'A picture or file could not be loaded'));
addEventListener('unhandledrejection',e=>e.reason?.name!=='AbortError'&&problem(e.reason?.message||e.reason));
const api=async(u,body,signal)=>{const r=await fetch(u,body===undefined?{signal,headers:mine(u)}:{signal,method:'POST',headers:{'Content-Type':'application/json',...mine(u)},body:JSON.stringify(body)});const j=await r.json().catch(()=>({error:'No answer from the app. Is it still running?'}));if(j?.moved&&!r.ok)moved();if(!r.ok)problem(`${u.split('?')[0]}: ${j.error||r.statusText}`);if(!r.ok)throw Object.assign(new Error(j.error||r.statusText),{status:r.status,data:j});return j};
const mine=u=>exp_&&!/^\/api\/(state|config|update|here|far|recent|dirs|pick|quit)/.test(u)?{'X-Experiment':exp_}:{};
let movedAt=0;const moved=()=>{if(Date.now()-movedAt<3000)return;movedAt=Date.now();setTimeout(async()=>{await refresh();location.hash='folders';say(`${base(S.config.input||S.config.output)} was opened in another window, so this page shows it now`,8000)})};
// Help. A word that needs explaining carries the explanation itself (dotted line: point at it, Tab to it or
// tap it). A control that has a key names it in its tip. All keys together: the keyboard button, or ?
const term=(word,text,cls='')=>`<span class="dfn${cls?' '+cls:''}" tabindex="0" role="button" data-tip="${esc(text)}" aria-description="${esc(text)}">${word}</span>`;
const kbd=k=>k.split(' ').map(x=>`<kbd>${esc(x)}</kbd>`).join(' ');
const day=t=>t?new Date(t).toLocaleString([],{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'}):'';

const ICON={done:'<circle cx="8" cy="8" r="7" fill="currentColor"/><path d="M4.8 8.2l2.2 2.2 4.2-4.6" fill="none" stroke="var(--bg)" stroke-width="1.6"/>',live:'<circle cx="8" cy="8" r="6.2" fill="none" stroke="var(--live)" stroke-width="1.6"/><path d="M8 4.4a3.6 3.6 0 0 1 0 7.2z" fill="var(--live)"/>',fix:'<circle cx="8" cy="8" r="7" fill="var(--bad)"/><path d="M8 4.2v4.6M8 10.6v1.4" stroke="var(--bg)" stroke-width="1.7"/>',odd:'<path d="M8 1.2 14.8 8 8 14.8 1.2 8z" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/><path d="M8 4.9v3.6M8 10v1.3" stroke="currentColor" stroke-width="1.5"/>',ahead:'<circle cx="8" cy="8" r="6.2" fill="none" stroke="var(--edge)" stroke-width="1.6"/>'};
const SPIN='<i class="spin" aria-hidden="true"></i>';
const icon=k=>`<svg width="15" height="15" viewBox="0 0 16 16" aria-hidden="true">${ICON[k]}</svg>`;
const arrow=(id,href,back,t)=>href?`<a class="icon" id="${id}" href="#${esc(href)}" aria-label="${esc(t)}" data-tip="${esc(t)}" data-key="${back?'←':'→'}"><svg width="16" height="16" viewBox="0 0 16 16"><path d="${back?'M10 3L5 8l5 5':'M6 3l5 5-5 5'}" fill="none" stroke="currentColor" stroke-width="1.6"/></svg></a>`:'<span class="icon"></span>';

// The steps. Each folder is one mark in each step: done (ink), to look at (blue), problem (orange), not yet (grey)
const STEPS=[
  {id:'folders',n:1,short:'Folders',name:'Choose folders'},
  {id:'positions',n:2,short:'Positions',name:'Check positions'},
  {id:'images',n:3,short:'Images',name:'Check images and counts'},
  {id:'files',n:4,short:'Save',name:'Save the results'},
  {id:'plots',n:5,short:'Plots',name:'Plots'}];
let P={kind:'compare',measures:'area',unit:'sample',split:false,style:'dots',dstyle:'lines',value:'mean',pvalues:true,bands:8,units:'um',group:'channel',psplit:false,ssplit:false,by:'condition',folder:'',fixed:true,gfixed:false,sunits:'px'},plotRes=null,plotKey='',
  oldRes=null;  // the plot before this one: shown faded while the new one is drawn, so the page keeps its height and place
try{Object.assign(P,JSON.parse(localStorage.getItem('plot2')||'{}'))}catch(e){}
// Axes, legend, size and text belong to one kind of plot (what is measured, how it is drawn) of one experiment
const AX0={ymode:'zero',ymin:'',ymax:'',w:'',h:'',cols:'',font:'',legend:'',ls_live:'',ls_dead:'',mk_live:'',mk_dead:'',lw:'',ms:'',spread:'',err:''};
// How the line plots draw their lines ('' is the plot's standard look)
const LOOK={profile:['ls_live','ls_dead','mk_live','mk_dead','lw','ms','spread','err'],days:['lw','err']};let AX={};
try{AX=JSON.parse(localStorage.getItem('plotaxes')||'{}')}catch(e){}
const axKey=kind=>S.experiment+' '+({days:['measures','dstyle'],compare:['measures','split','style'],profile:['units'],scatter:['by','sunits']}[kind]).map(k=>String(P[k])).concat(kind).join(' ');
const axes=kind=>({...AX0,...AX[axKey(kind)]});
function setAxes(kind,v){const k=axKey(kind),a={...AX[k],...v};delete AX[k];for(const x of Object.keys(a))if(a[x]===AX0[x])delete a[x];if(Object.keys(a).length)AX[k]=a;
  const ks=Object.keys(AX);if(ks.length>400)delete AX[ks[0]];try{localStorage.setItem('plotaxes',JSON.stringify(AX))}catch(e){}}
// Plots are kept once drawn (per options and per set of finished folders), and the other tabs are fetched in the background.
const plotCache={};
const hasDays=()=>new Set(F.filter(f=>f.plots&&f.day).map(f=>f.day)).size>1;   // the plot over days needs two
function plotOpts(kind){
  if(spots()&&kind==='profile'||kind==='days'&&!hasDays())kind=P.kind='compare';if(green()&&P.style==='paired')P.style='bars';
  const o={kind};({days:['measures','dstyle','value','pvalues'],compare:['measures','unit','split','style'],profile:['bands','unit','units'],scatter:['by','fixed','folder']})[kind].forEach(k=>o[k]=P[k]);if(kind==='scatter')o.units=P.sunits;if(kind==='scatter'&&green())o.fixed=P.gfixed;if(o.by!=='capture')delete o.folder;
  if(kind==='profile'&&(P.group==='condition'||P.group==='all'&&!green()))o.group=P.group;   // live in one plot and dead in another unless chosen
  if(kind==='profile'&&P.psplit)o.split=P.psplit;if(kind==='scatter'&&P.by==='condition'&&P.ssplit)o.split=P.ssplit;   // a line or panel per condition unless chosen
  if(kind==='scatter'&&P.by==='capture'&&!o.folder)o.folder=P.folder=(F.find(f=>f.plots)||{}).name;
  const a=axes(kind);if(kind!=='scatter'&&a.ymode!=='zero'){if(a.ymode!=='fixed')o.ymode=a.ymode;else if(+a.ymin||+a.ymax){o.ymode='fixed';o.ymin=+a.ymin||0;if(+a.ymax)o.ymax=+a.ymax}}
  ['w','h','font','cols'].forEach(k=>{if(a[k]!==''&&a[k]!=null&&+a[k]>0)o[k]=+a[k]});(LOOK[kind]||[]).forEach(k=>{if(a[k])o[k]=a[k]});
  if(a.legend&&(kind!=='compare'||P.style==='paired'))o.legend=a.legend;
  return o}
// Which plots have a legend, and where it can go ('' is the plot's standard place).
const legendPlaces=()=>P.kind==='profile'?[['','Inside'],['top','Top'],['side','Side'],['off','Off']]:P.kind==='days'?[['top','Top'],['side','Side'],['off','Off']]:P.kind==='scatter'||P.style==='paired'?[['top','Top'],['side','Side']]:null;
const legendNow=()=>axes(P.kind).legend||plotRes?.legend||(P.kind==='profile'?'':'top');
const plotKeyOf=o=>JSON.stringify(o)+JSON.stringify(S.figure||{})+JSON.stringify(S.settings.names||{})+F.map(f=>f.saved+f.version).join();
function fetchPlot(o){const key=plotKeyOf(o);
  return plotCache[key]||=api('/api/plot?p='+encodeURIComponent(JSON.stringify(o))).then(r=>(r.opts=o,r),e=>{delete plotCache[key];return {error:e.message}})}
async function plot(){
  const o=plotOpts(P.kind),key=plotKeyOf(o);if(key===plotKey)return;plotKey=key;
  const p=fetchPlot(o);let r=null;p.then(x=>r=x);await null;if(!r){if(plotRes&&!plotRes.error)oldRes={...plotRes,out:S.config.output};plotRes=null;draw()}
  r=await p;if(key!==plotKey)return;plotRes=r;if(route()[0]==='plots')draw();
  ['compare','days','profile','scatter'].filter(k=>k!==P.kind&&!(k==='profile'&&spots())&&!(k==='days'&&!hasDays())).forEach(k=>fetchPlot(plotOpts(k)))}
let S=null,O=null,R=null,F=[],D={},job={},sel=new Set(),layer='outlines',zoom=false,lastDone='';
const row=n=>F.find(f=>f.name===n);
const state=(step,f)=>{
  if(!f)return 'ahead';
  const running=job.current===f.name||(job.queue||[]).includes(f.name),err=job.errors?.[f.name];
  if(step==='folders')return f.layout_warnings.length||err||f.status==='outdated'&&!running?'fix':needRange()?'live':'done';
  if(step==='positions')return f.checks.positions?'done':f.layout_warnings.length?'fix':'live';
  if(step==='plots')return f.plots?'done':'ahead';
  if(step==='files')return running?'ahead':err?'fix':f.status==='new'?'ahead':f.status==='outdated'?'ahead':f.saved==='saved'?'done':'live';
  if(f.status==='new'||f.status==='outdated')return 'ahead';
  if(f.checks[step])return 'done';
  return f.qc?'fix':'live';
};
// What changed in a folder since it was saved. Only the counts go into the plots
const CHANGED={brightness:'brightness',stacks:'z-stack sums',colonies:'colonies in z-stacks'};
const changedText=f=>{const c=f.changed||[],x=c.filter(k=>CHANGED[k]).map(k=>CHANGED[k]),a=[...(c.includes('counts')?['counts']:[]),...x];
  return a.length?`Changed: ${a.join(', ')}${c.includes('counts')?'':'. Counts the same'}`:'Same as saved'};
const savedText=f=>f.status!=='done'?(f.saved==='saved'||f.saved==='outdated'?'<span class="st soft">Saved with earlier settings</span>':'<span class="st soft">–</span>'):
  {saved:`<span class="st">${icon('done')}Saved</span>${f.saved_at?`<small>${esc(day(f.saved_at))}</small>`:''}`,unsaved:`<span class="st live">${icon('live')}Changes not saved</span><small>${changedText(f)}</small>`,none:`<span class="st live">${icon('live')}Not saved yet</span>`,outdated:`<span class="st live">${icon('live')}Not saved yet</span>`}[f.saved];
const statusText=f=>{
  if(job.current===f.name)return `<span class="st live">${SPIN}Processing ${job.steps?`${job.step} of ${job.steps}`:''}</span>`;
  if((job.queue||[]).includes(f.name))return `<span class="st soft">${icon('ahead')}Waiting</span>`;
  if(job.errors?.[f.name])return `<span class="st warn" data-tip="${esc(job.errors[f.name])}">${icon('fix')}Failed</span>`;
  return {done:`<span class="st">${icon('done')}Done</span><small>${esc(day(f.finished))}</small>`,outdated:`<span class="st warn">${icon('fix')}${whyOld([f]).split(' changed since')[0]} changed</span><small>Process again to update</small>`,new:`<span class="st soft">${icon('ahead')}Not processed</span>`}[f.status];
};

// Flagged images are for looking at and may be fine; the rest has to be done again or corrected.
const badWord=id=>id==='images'?'flagged':id==='folders'&&F.every(f=>!f.layout_warnings.length&&!job.errors?.[f.name])?'to process again':'to fix';
const old=()=>F.filter(f=>f.status==='outdated'),againBtn=a=>RO()?'':`<button class="btn" data-again="${esc(JSON.stringify(a.map(f=>f.name)))}">Process ${a.length===1?esc(a[0].name):plural(a.length,'folder')} again</button>`;
const WHY={files:'the scan files',counting:'what counts',brightness:'the brightness',smallest:'the smallest colony',engine:'the engine',layout:'the layout',turned:'how the scans are turned or used',scans:'the choice of scans',method:'the app'};
// What changed since these folders were processed, and how they were counted if that is different now
const whyOld=a=>{const w=uniq(a.flatMap(f=>f.why||[])).map(k=>WHY[k]||k),t=w.length?cap(w.join(', ').replace(/, ([^,]*)$/,' and $1')):'The settings, files or method',c=uniq(a.filter(f=>f.why?.includes('counting')).map(f=>f.counted)).filter(Boolean);
  return `${t} changed since ${a.length===1?esc(a[0].name)+' was':`${a.length} folders were`} processed.${c.length===1?` Counted then: ${esc(c[0][0].toLowerCase()===c[0][0]||c[0].startsWith('Fiji')?c[0]:c[0][0].toLowerCase()+c[0].slice(1))}.`:''}`};
const oldNote=f=>f.status!=='outdated'||job.current===f.name||(job.queue||[]).includes(f.name)?'':`<div class="pnote"><p><b>These are the earlier results.</b> ${whyOld([f])}</p>${againBtn([f])}</div>`;
function track(){
  const h=location.hash.slice(1).split('-')[0]||'folders';
  show($('#track'),`<div class="wrap"><div class="rail"><i id="pos"></i>${STEPS.map(s=>{
    const k=F.map(f=>state(s.id,f)),todo=k.filter(x=>x==='live').length,bad=k.filter(x=>x==='fix').length;
    return `<a class="stop" data-s="${s.id}" href="#${s.id}" ${s.id===h?'aria-current="page"':''}><i>${['done','fix','live','ahead'].map(x=>{const c=k.filter(y=>y===x).length;return c?`<u class="${x}" style="flex:${c}"></u>`:''}).join('')||'<u class="ahead"></u>'}</i><span class="no">${s.n}${bad?`<em class="warn" title="${bad} ${badWord(s.id)}">${bad}<s> ${badWord(s.id)}</s></em>`:todo?`${s.id==='folders'?'<em title="Choose the brightness range"><s>range to choose</s><b aria-hidden="true">!</b></em>':`<em title="${todo} to look at">${todo}<s> to look at</s></em>`}`:''}</span><span class="nm"><s>${s.name}</s><s class="short">${s.short}</s></span></a>`}).join('')}</div></div>`);
  requestAnimationFrame(point);
}
function point(){const on=$('.stop[aria-current]'),p=$('#pos');if(!p)return;if(!on){p.style.opacity=0;return}const r=on.getBoundingClientRect(),q=p.parentNode.getBoundingClientRect();if(p.style.opacity!=='1')p.style.transition='none';p.style.width=r.width+'px';p.style.transform=`translateX(${r.left-q.left}px)`;p.offsetWidth;p.style.transition='';p.style.opacity=1}

// ---------- images
// small copies, from the app's cache; saved: of the saved version
const thumbUrl=(f,file,v,saved)=>`/api/thumb?folder=${encodeURIComponent(f)}&file=${encodeURIComponent(file)}${saved?'&saved=1':''}&v=${encodeURIComponent(v||'')}`;
const thumb=(f,file,kind)=>{const r=row(f);return r&&r.status==='done'&&!D[f]?.left_out?.includes(file)&&!D[f]?.turning?thumbUrl(f,file+(kind==='td'?'_brightfield':kind==='outlines'?'_outlines':'_composite'),r.version):`/api/preview?folder=${encodeURIComponent(f)}&file=${encodeURIComponent(file)}&kind=${kind}&r=${D[f]?.captures?.find(c=>c.file===file)?.rot??0}&v=${S.settings.display.FITC}-${S.settings.display.TRITC}`};
// Scans without a red channel: stained area and colonies, no live and dead, one brightness range for all images
const green=()=>S?.red===false,fixedCut=()=>S.settings.threshold==='fixed',   // what counts: from a level the user set, or Fiji's method
  cutAt=([lo,hi],p)=>Math.max(0,Math.round((lo+p/100*(hi-lo))*10)/10);
const LAYERS={outlines:['Outlines','_outlines'],counted:['Counted',''],comp:['Composite','_composite'],C1:['Green (all stained)','_green'],C2:['Red (dead)','_red'],TD:['Brightfield','_brightfield'],orig:['As scanned','_composite'],zcomp:['Sum + brightfield','_composite_brightfield'],zsum:['Sum','_composite'],zC1:['Green','_green'],zC2:['Red','_red'],slover:['Slices + brightfield',''],slice:['Slices','']};
const layerSrc=(name,file,f)=>layer==='counted'?`/api/counted?folder=${encodeURIComponent(name)}&file=${encodeURIComponent(file)}&v=${encodeURIComponent(f.version||'')}`:`/rev/${enc(name)}/images/${enc(file+LAYERS[layer][1])}.png?v=${encodeURIComponent(f.version||'')}`;
// Image viewer. Two-finger scroll (or pinch) over the image zooms at the cursor, drag moves,
// a click opens a large view. The zoom is kept per page, so the next capture shows the same spot.
let Z={s:1,x:0,y:0},big=false,V;   // scale, and offset as a fraction of the image width
function viewer(name,f,cur,keys,note,off=[],depth='',over=''){
  if(!keys.includes(layer))layer=keys[0];
  const src=onSlices()?sliceSrc(name,cur):layerSrc(name,cur.file,f);
  return {bar:`<nav class="seg vbar" aria-label="Layer">${keys.map((k,i)=>`<button data-layer="${k}" aria-pressed="${k===layer}" data-tip="Key" data-key="${i+1}">${LAYERS[k][0]}</button>`).join('')}${off.map(k=>`<button class="noscan" aria-disabled="true" data-tip="Slices are read from the scans. ${RO()?getScans():cur.away?'This one is offloaded: download the scans on step 1.':'This z-stack has changed or is gone.'}">${LAYERS[k][0]}</button>`).join('')}</nav>`,
    img:`<div class="view" id="view"><img src="${src}" alt="${esc(cur.file)}, ${LAYERS[layer][0]}" draggable="false" decoding="sync" data-rot="${layer==='orig'?cur.rotation_ccw_deg||0:0}">${colSvg(name,cur)}${over}</div>`,
    note:`<div class="vnotes">${depth||''}${note?`<p class="small soft vnote">${note.trim()}</p>`:''}<span class="small soft zinfo">${zoomed()}</span><button class="icon" data-large aria-label="Large view" data-tip="Large view" data-key="Space"><svg width="16" height="16" viewBox="0 0 16 16"><path d="M9.5 2.5h4v4M13.5 2.5 9 7M6.5 13.5h-4v-4M2.5 13.5 7 9" fill="none" stroke="currentColor" stroke-width="1.4"/></svg></button></div>`,
    big:big?`<div class="big-view" id="bigwrap"><div class="big-top"><b>${esc(cur.file)}</b><span class="soft"> ${LAYERS[layer][0]}${Z.s>1.01?`, ${Z.s.toFixed(1)}×`:''}</span>${depth}<span class="small soft keyl">${keysOn?keyList(true):''}</span><button class="text" data-large>Close</button><kbd class="kh">Esc</kbd></div><div class="view" id="bigview"><img src="${src}" alt="" draggable="false" decoding="sync" data-rot="${layer==='orig'?cur.rotation_ccw_deg||0:0}">${colSvg(name,cur)}</div></div>`:''};
}
const zoomed=()=>Z.s>1.01?`${Z.s.toFixed(1)}× <button class="text" data-zreset data-tip="Whole image" data-key="0">Reset</button>`:'';
const ZOOMS='#view,#bigview,.exone .view',zoomOn=()=>$('#bigview')||$('#view')||$('.exone .view');   // step 1 shows two, which move together
function applyZoom(){document.querySelectorAll(ZOOMS).forEach(v=>{const w=v.clientWidth;v.style.setProperty('--z',Z.s);v.querySelectorAll('img,canvas,svg.cols').forEach(im=>{im.style.transform=`translate(${Z.x*w}px,${Z.y*w}px) scale(${Z.s})`+(+im.dataset.rot?` translate(50%,50%) rotate(${im.dataset.rot}deg) translate(-50%,-50%)`:'')});v.classList.toggle('zoomed',Z.s>1.01)});const i=$('.zinfo');if(i)i.innerHTML=zoomed()||i.dataset.hint||''}
function clampZ(){Z.s=Math.min(16,Math.max(1,Z.s));Z.x=Math.min(0,Math.max(1-Z.s,Z.x));Z.y=Math.min(0,Math.max(1-Z.s,Z.y))}
function zoomAt(v,f,cx,cy){const r=v.getBoundingClientRect(),w=r.width,px=(cx-r.left)/w,py=(cy-r.top)/w,s2=Math.min(16,Math.max(1,Z.s*f)),k=s2/Z.s;Z.x=px-(px-Z.x)*k;Z.y=py-(py-Z.y)*k;Z.s=s2;clampZ();applyZoom()}

// ---------- slices of a z-stack
// Read from the scan one at a time, when they are looked at. While the slider moves, only the newest
// place is asked for, and the old slice stays until the new one is there.
const SLICE={};   // name/file -> {z: slice shown, ranges: brightness other than the standard}
const onSlices=()=>layer==='slover'||layer==='slice';
const sliceAt=(name,z)=>SLICE[`${name}/${z.file}`]||=({z:(z.slices-1)>>1,ranges:null});
// Brightfield of a z-stack is set in greys of its standard picture, so one choice fits the sum and every slice
const withTD=(z,r)=>z.channels.includes('TD')?{...r,TD:r.TD||[0,255]}:r;
const sliceStd=z=>withTD(z,Object.fromEntries(Object.keys(z.standard).map(c=>[c,S.settings.display[c]]))),sliceRanges=(name,z)=>sliceAt(name,z).ranges||sliceStd(z);
const sliceSrc=(name,z,i=sliceAt(name,z).z)=>`/api/slice?folder=${encodeURIComponent(name)}&file=${encodeURIComponent(z.file)}&z=${i}&over=${layer==='slover'?1:0}${Object.entries(sliceRanges(name,z)).filter(([c])=>c!=='TD'||layer==='slover').map(([c,r])=>`&${c}=${r}`).join('')}&v=${z.source[1]}-${z.rotation_ccw_deg}`;
const depthUm=(z,i)=>Math.round(i*z.step_um*(z.depth_factor||1)),sliceText=(z,i)=>`${i+1} of ${z.slices}${z.step_um?`, ${depthUm(z,i)} µm`:''}`;
function depthBar(name,z){const i=sliceAt(name,z).z;return `<div class="dep"><span class="soft">${term('Depth',`Which slice is shown, and how far it is from the first one.${z.depth_factor>1?`\nLight bends where it enters the gel, so the focus moves about ${z.depth_factor.toFixed(2)} times as far as the stage (${Math.round((z.slices-1)*z.step_um)} µm in all). The depth is corrected for that.`:''}`)}</span><input type="range" data-slice min="0" max="${z.slices-1}" step="1" value="${i}" aria-label="Slice"><span class="num" style="min-width:${sliceText(z,z.slices-1).length}ch">${sliceText(z,i)}</span></div>`}
let sliceBusy=false,sliceNext=false,sliceDir=1;const sliceKept=[];
const shownStack=()=>{const [v,arg]=route(),[name,file]=arg.split('/');return v==='images'&&onSlices()&&$('#view')?[name,zs(name,file)]:[]};
function goSlice(i){const [name,z]=shownStack();if(!z)return;const at=sliceAt(name,z),n=Math.max(0,Math.min(z.slices-1,i));if(n===at.z)return;sliceDir=n>at.z?1:-1;at.z=n;
  document.querySelectorAll('[data-slice]').forEach(x=>{x.value=n;x.nextElementSibling.textContent=sliceText(z,n)});showSlice()}
async function showSlice(){if(sliceBusy){sliceNext=true;return}const [name,z]=shownStack();if(!z)return;sliceBusy=true;
  const src=sliceSrc(name,z),i=sliceAt(name,z).z,im=new Image();im.src=src;
  try{await im.decode();if(sliceSrc(name,z)===src||sliceNext)if(shownStack()[1]===z){document.querySelectorAll('#view img,#bigview img').forEach(x=>x.src=src);drawCols(name,z,i)}}catch(e){if(shownStack()[1]===z)say("This slice can't be read. Are the scans still connected?",5000)}
  sliceBusy=false;if(sliceNext){sliceNext=false;showSlice()}else{const at=sliceAt(name,z).z;for(const k of [1,2,-1]){const j=at+k*sliceDir;if(j>=0&&j<z.slices){const p=new Image();p.src=sliceSrc(name,z,j);sliceKept.push(p)}}sliceKept.splice(0,sliceKept.length-12)}}
main.addEventListener('input',e=>{if('slice' in e.target.dataset)goSlice(+e.target.value)});
main.addEventListener('pointerup',e=>{if('slice' in e.target.dataset||'coledge' in e.target.dataset)setTimeout(()=>e.target.blur())});   // so the keys work again

// ---------- colonies in a z-stack (cellpipe/colonies.py)
// Found by the server for a whole stack; here only their outlines in the slice shown, and one colony in detail.
const COL={};let colsOn=true;
const colHas=z=>onSlices()&&z.colonies&&!z.colonies.error&&z.colonies_file;
const colUrl=(name,z,end)=>`/rev/${enc(name)}/colonies/${enc(z.file)}${end}?v=${encodeURIComponent(z.colonies.made)}`;
function colOf(name,z){if(!colHas(z))return null;const u=colUrl(name,z,'.json');
  if(!(u in COL)){const ks=Object.keys(COL);if(ks.length>5)delete COL[ks[0]];COL[u]=null;fetch(u).then(r=>r.ok?r.json():Promise.reject()).then(d=>{COL[u]=d;draw()}).catch(()=>{delete COL[u];say('The outlines of the colonies could not be read',5000)})}
  return COL[u]}
const colSel=(name,z)=>{const c=colOf(name,z);return c?.colonies[(sliceAt(name,z).sel||0)-1]};
function colSvg(name,z,i=onSlices()?sliceAt(name,z).z:0){const c=colHas(z)&&colOf(name,z);if(!c||!colsOn)return '';const s=sliceAt(name,z).sel;
  return `<svg class="cols" viewBox="0 0 ${c.size.join(' ')}" aria-hidden="true">${(c.outlines[i]||[]).map(([k,p])=>`<path data-col="${k}" class="${k===s?'on ':''}${c.colonies[k-1].complete?'':'cut'}" d="M${p.map(q=>q.join(' ')).join('L')}Z"/>`).join('')}</svg>`}
function drawCols(name,z,i){document.querySelectorAll('#view,#bigview').forEach(v=>{v.querySelector('svg.cols')?.remove();v.querySelector('img').insertAdjacentHTML('afterend',colSvg(name,z,i))});applyZoom()}
// Choose a colony; go: show the slice through its middle, and bring it into view when zoomed in
function pickCol(k,go){const [name,z]=shownStack(),c=z&&colOf(name,z);if(!c)return;const at=sliceAt(name,z),n=c.colonies.length;at.sel=(k-1+n)%n+1;const r=c.colonies[at.sel-1];
  if(go){colsOn=true;at.z=r.slice-1;if(Z.s>1.01){Z.x=.5-(r.x_px+.5)/c.size[0]*Z.s;Z.y=.5-(r.y_px+.5)/c.size[0]*Z.s;clampZ()}}draw()}
async function findCols(names,file,edge){try{job=await api('/api/process',{folders:names,colonies:{file,edge}});watch();draw()}catch(e){say(e.message,6000)}}
const pct=x=>Math.round(x*100)+'%';
function colPanel(name,f,z){if(f.status!=='done')return '';
  const c=z.colonies,ok=c&&!c.error&&z.colonies_file,busy=job.running&&(job.current===name||(job.queue||[]).includes(name)),edge=c?.edge??S.colony_edge;
  const rest=F.filter(x=>x.status==='done'&&x.edges?.some(e=>e!==edge)),all=`<button class="text" data-colall="${edge}">${ok?'Find in':'In'} all ${plural(F.filter(x=>x.edges?.length).length,'folder')}${ok?' like this':''}</button>`;
  const about='Found by brightness, in all slices together. A colony ends where the green falls to a share of the brightest part nearby. Stained parts that overlap in neighboring slices are one colony.\nUnder 18 µm across is left out. Colonies that touch are found as one.';
  const wait=`<span class="live">${job.current===name?`Finding colonies, slice ${job.step||0} of ${job.steps||z.slices}`:'Waiting for its turn'}</span>`;
  if(!ok)return `<div class="colp"><h3>${term('Colonies',about)}</h3>${c?.error?`<p class="small warn">${esc(c.error)}</p>`:''}<p class="colgo">${busy?wait:`<button class="btn quiet little" data-colfind>Find colonies</button>${rest.length>1&&!job.running?all:''}`}</p></div>`;
  const r=colSel(name,z),n=c.n,red=z.channels.includes('TRITC'),d=colOf(name,z);
  const row=(a,b)=>`<dt>${a}</dt><dd>${b}</dd>`,why={stack:'by the first or last slice',image:'by the side of the image',both:'by the stack and the side of the image'};
  const at=r&&[(r.colony-1)%d.columns,Math.floor((r.colony-1)/d.columns),Math.ceil(n/d.columns)];
  return `<div class="colp"><h3>${term('Colonies',about)} <span class="soft">${n} found, ${c.complete} complete</span></h3>
    <dl>${row('Across',c.across_um==null?'–':`${Math.round(c.across_um)} µm ${term('typically','The middle value of the complete colonies. A colony that reaches the first or last slice or the side of the image is cut off, so its size is not known.')}`)}${row('Long',`${c.long} of ${n}, ${term('maybe gel','At least twice as long as wide. Often stain in a fold or along the edge of the gel, not a colony.\nThey are counted. Look at them, and leave them out with the column length_to_width in the table if they are not colonies.')}`)}${row(term('Edge at','Of the brightest green nearby. Lower makes colonies larger and finds more dim ones.\nUse the same for all folders you compare.'),`<div class="sl"><input type="range" data-coledge min="15" max="70" step="1" value="${Math.round(edge*100)}" ${job.running?'disabled':''} aria-label="Edge of a colony, percent of the brightest green nearby"><output>${pct(edge)}</output></div>`)}</dl>
    <p class="colgo small">${busy?wait:`<label><input type="checkbox" data-colshow ${colsOn?'checked':''}> Outlines</label>${rest.length&&!job.running?all:''}`}</p>
    <div class="col1"><div class="pic">${r?`<i style="background-image:url('${colUrl(name,z,'.jpg')}');background-size:${d.columns*100}% ${at[2]*100}%;background-position:${at[0]/(d.columns-1)*100}% ${at[2]>1?at[1]/(at[2]-1)*100:0}%"></i><b>From above</b><b>From the side</b>`:`<span>${n?'Click a colony in the image':'No colonies found'}</span>`}</div>
      <div class="step"><button class="act" data-colgo="-1" ${n?'':'disabled'} aria-label="Larger colony">‹</button><span>${r?`Colony ${r.colony} of ${n}, by size`:'None chosen'}</span><button class="act" data-colgo="1" ${n?'':'disabled'} aria-label="Smaller colony">›</button></div>
      <dl>${row('Across',r?`${Math.round(r.across_um)} µm`:'–')}${row('Shape',r?r.length_to_width>=2?`Long, ${r.length_to_width.toFixed(1)} times its width`:'Round':'–')}${row('Depth',r?`${Math.round(r.depth_from_um)} to ${Math.round(r.depth_to_um)} µm`:'–')}${red?row('Dead',r?`${Math.round(r.dead_pct)}% of its volume${r.dead_inside_pct==null?'':r.dead_inside_pct>=75?', in the middle':', spread out'}`:'–'):''}${row('Whole',!r?'–':r.complete?'Yes':`No, ${term('cut off','Cut off '+why[r.cut_off]+'. Its real size is not known.')}`)}</dl></div></div>`}
main.addEventListener('input',e=>{if('coledge' in e.target.dataset)e.target.nextElementSibling.textContent=e.target.value+'%'});
main.addEventListener('change',e=>{const [name,z]=shownStack();if(!z)return;if('coledge' in e.target.dataset)findCols([name],z.file,e.target.value/100);else if('colshow' in e.target.dataset){colsOn=e.target.checked;draw();e.target.blur()}});

// ---------- brightness and contrast, per capture
// While a slider moves, the image is redrawn here from the turned 12-bit channels; when it is let
// go, the server redoes that capture (threshold, colonies, areas, outlines) in the working copy.
const RAW={},CH={green:'FITC',red:'TRITC'};
let adj=null,adjTimer=null;   // {name,file,FITC:[lo,hi],TRITC:[lo,hi]} while a capture is shown
// What a slider was moved to, until it is in the results: the page may be drawn again, or show another image, before that
let held=null,toSend=null;
const sameImage=(a,b)=>a&&b&&a.name===b.name&&a.file===b.file&&!a.slice===!b.slice;
const withHeld=a=>sameImage(held,a)?{...a,...held}:a;
function sendAdj(){clearTimeout(adjTimer);adjTimer=null;const a=toSend;toSend=null;if(a)commitAdj(false,a)}
function dropAdj(){clearTimeout(adjTimer);adjTimer=toSend=held=null}
const std=ch=>adj?.std?.[ch]||S.settings.display[ch];   // standard range: the z-stack's own, or the experiment's
function rangesOf(cur){const d=S.settings.display;return {FITC:[cur.green_display_lo??d.FITC[0],cur.green_display_hi??d.FITC[1]],TRITC:[cur.red_display_lo??d.TRITC[0],cur.red_display_hi??d.TRITC[1]]}}
function rawData(name,file){const k=`${name}/${file}/${row(name)?.version||''}`;
  if(!RAW[k]){const ks=Object.keys(RAW);if(ks.length>5)delete RAW[ks[0]];
    RAW[k]=fetch(`/api/raw?folder=${encodeURIComponent(name)}&file=${encodeURIComponent(file)}`).then(async r=>{if(!r.ok)throw new Error('Could not read the raw image');const [h,w]=r.headers.get('X-Shape').split(',').map(Number);return {h,w,d:new (/^SUM_/.test(file)&&zs(name,file)?Float32Array:Uint16Array)(await r.arrayBuffer())}})}
  return RAW[k]}
// Brightness and contrast rows for the channel table: label | green | red, then Reset and Use for all.
// They work like Fiji's B&C window and set the same display range underneath (shown in raw values):
// brightness moves the range down (brighter) or up, contrast narrows (more) or widens it; 0 and 0 is
// the experiment's standard range.
function toBC(ch,r){const [l0,h0]=std(ch),c0=(l0+h0)/2,w0=h0-l0,c=(r[0]+r[1])/2,w=r[1]-r[0];return [Math.round((c0-c)/w0*250),Math.round(100*Math.log(w0/w)/Math.log(2))]}
function fromBC(ch,b,k){const [l0,h0]=std(ch),c0=(l0+h0)/2,w0=h0-l0,c=c0-b/250*w0,w=w0/2**(k/100);const lo=Math.round(c-w/2),hi=Math.round(c+w/2);return [lo,Math.max(hi,lo+10)]}
const sgn=v=>v>0?'+'+v:String(v);
// Results only: the scans aren't here, so nothing that changes results (process, adjust, check, save)
const RO=()=>!!S?.results_only,getScans=()=>S.offloaded?.unknown?'Download them on step 1.':'Connect them and reload.',roNote=what=>`<p class="small soft">Results only: ${what} needs the scans. ${getScans()}</p>`;
// Offloaded: OneDrive or iCloud shows the scans, but their contents are only in the cloud
const gb=b=>b>=1e9?`${(b/1e9).toFixed(1)} GB`:`${Math.max(1,Math.round(b/1e6))} MB`,away=()=>S.offloaded?`${plural(S.offloaded.n,'scan')} (${gb(S.offloaded.bytes)})`:'';
async function download(){const o=begin(base(S.config.input));draw();say('');let bad='';
  try{await api('/api/download',{},o.stop.signal)}catch(e){if(Op!==o)return;bad=e.message}
  if(await refresh(o)&&bad)say(bad,9000)}
function adjRows(cur){if(RO())return `<tr><td colspan="3">${roNote('adjusting brightness and contrast')}</td></tr>`;const z=adj?.std,chs=z?Object.keys(z):green()?['FITC']:['FITC','TRITC'],r=adj,changed=chs.some(c=>r[c][0]!==std(c)[0]||r[c][1]!==std(c)[1]);
  const bc=Object.fromEntries(chs.map(c=>[c,toBC(c,r[c])]));
  const sv=ch=>!z&&SP&&sugNow()?.[ch]?' class="sv"':'';      // a suggestion being looked at: its values in blue
  const cell=(ch,k,lab)=>{const off=ch==='TD'&&noTD,v=bc[ch][k==='b'?0:1];return `<td colspan="2"><div class="sl"><input type="range" min="-100" max="100" step="1" value="${Math.max(-100,Math.min(100,v))}" data-bc="${ch}" data-k="${k}" aria-label="${lab}" ${off?'disabled':''}${sv(ch)}><output${sv(ch)}>${sgn(v)}</output></div></td>`};
  const raw=!fixedCut()&&S.settings.threshold_on==='raw',noTD=z&&layer!=='zcomp'&&layer!=='slover',tipB='Higher makes the image brighter'+(z||raw?`. It only changes how the image looks${adj.slice?', and is not saved':''}.`:', and more of it counts as stained.'),tipC='Higher makes dark darker and bright brighter'+(z||raw?`. It only changes how the image looks${adj.slice?', and is not saved':''}.`:', which also changes what counts as stained.');
  // one channel per group, each slider across both columns so it is long enough for small moves
  // the color the slider keys change has a tinted band behind its name and sliders (style.css)
  const on=keyOn(chs),kc=ch=>` data-kch="${ch}"${ch===on?' class="kon"':''}`;
  const group=(ch,name)=>`<tr class="grp${ch===on?' kon':''}" data-kch="${ch}"><td colspan="3">${name}${ch==='TD'&&noTD?' <span class="soft">not in this layer</span>':''}</td></tr>
  <tr${kc(ch)}><th scope="row">${term('Brightness',tipB)}</th>${cell(ch,'b',name+' brightness')}</tr>
  <tr${kc(ch)}><th scope="row">${term('Contrast',tipC)}</th>${cell(ch,'c',name+' contrast')}</tr>
  <tr><th scope="row" class="small">${ch==='TD'?term('Shows','Greys of the standard picture: 0 is its black, 255 its white.'):'Shows'}</th><td colspan="2" class="small soft" data-range="${ch}"${sv(ch)}>${r[ch][0]} to ${r[ch][1]}</td></tr>`;
  return `<tbody class="adj">${chs.map(c=>group(c,{FITC:'Green',TRITC:'Red',TD:'Brightfield'}[c])).join('')}
  <tr class="acts"><th scope="row" class="small soft">0 is standard</th><td colspan="2" class="small"><div>${changed?`<span><button class="text" data-adjreset data-tip="Back to the standard for this image only">Reset</button></span>`:''}${!z&&changed?`<span><button class="text" data-adjall data-tip="Use these settings for every capture in ${esc(adj?.name)}">Use for all captures</button></span>`:''}</div></td></tr></tbody>`}
// ---------- brightness suggestions (cellpipe/learn.py). Asking for one when a capture is shown also makes the app's guess
// for it, before anything is changed there. A suggestion is applied only with a click, like a slider moved by hand.
const SUG={};let LEARN=null,learnAsked=0,forgetAsk=false;
const sugKey=(name,file)=>`${name}/${file}/${row(name)?.version||''}`;
// asked also when suggestions are off: the app learns quietly, and the answer then has no suggestion
function askSug(name,file){const f=row(name);if(RO()||!f||f.status!=='done')return;const k=sugKey(name,file);if(SUG[k])return;
  SUG[k]={loading:true};const ks=Object.keys(SUG);if(ks.length>80)delete SUG[ks[0]];
  api(`/api/learn?folder=${encodeURIComponent(name)}&file=${encodeURIComponent(file)}`).then(r=>{SUG[k]=r;LEARN={...(LEARN||{}),on:r.on};
    if(adj&&!adj.std&&adj.name===name&&adj.file===file)paintSug()}).catch(()=>{delete SUG[k]})}
// Option A, "Suggested look": a quiet label in the corner of the image when the app has a suggestion for this capture.
// S, or a click on the label, switches it on: the image is drawn with the suggested setting, as while a slider is moved
// (previewAdj), and the sliders show its values in blue; S or a click again, or Esc, goes back. Use, or Enter meanwhile,
// takes it as a slider let go would. Nothing moves when it comes or goes: it lies over the image.
const sugNow=()=>!adj||adj.std||adj.slice||LEARN?.on===false?null:SUG[sugKey(adj.name,adj.file)]?.suggestion||null;
const clampS=v=>Math.max(-100,Math.min(100,v)),SUGK={b:'brightness',c:'contrast'};
// [channel, b|c, value] for each slider that isn't at the suggestion yet
function sugMarks(s){if(!s)return [];const now=SP?SP.was:adj;return Object.keys(s).filter(c=>now[c]).flatMap(c=>['b','c'].map(k=>[c,k,clampS(s[c][SUGK[k]])]).filter(([,k,v])=>v!==clampS(toBC(c,now[c])[k==='b'?0:1])))}
const sugFrom=()=>{const s=sugNow(),chs=Object.keys(s||{}),n=Math.max(0,...chs.map(c=>s[c].from)),b=Math.max(0,...chs.map(c=>s[c].before));return `from your last ${plural(n,'choice')}${b?` and ${b} in similar experiments`:''}`};
const sugWords=()=>{const s=sugNow();return Object.keys(s||{}).map(c=>`${CHN[c]} brightness ${sgn(s[c].brightness)}, contrast ${sgn(s[c].contrast)}`).join('; ')};
let SP=null;            // the suggestion being looked at: {name, file, was: the ranges before}
const PREV={};          // name/file -> the ranges before a suggestion was taken there, for Undo
const tookSug=(name,file)=>D[name]?.run_info?.adjusted?.[file]?.source==='suggested';
const SUGNOTE='sugnote',noted=()=>{try{return !!localStorage.getItem(SUGNOTE)}catch(e){return true}},
  noteDone=()=>{try{localStorage.setItem(SUGNOTE,'1')}catch(e){}};
const flatLayer=()=>layer==='TD'||layer==='counted'&&!fixedCut();     // layers a slider being moved doesn't redraw
// what lies over the image (#sugbox): the label, the bar while the suggestion is shown, or after it was used, Undo
function sugBox(){if(!adj||adj.std||adj.slice||RO())return '';const s=sugNow();
  if(s&&(SP||sugMarks(s).length)){const say=`Suggested look: ${sugWords()}, ${sugFrom()}.`;
    return `<button type="button" class="sugl${SP?' on':''}" data-sugl aria-pressed="${!!SP}" aria-label="${esc(SP?'Suggested look, shown. Enter uses it; S, Escape or a click goes back.':say+' Press S, or click, to see it.')}">Suggested look</button>${SP?
      `<div class="sugbar"><span><i class="sgd" aria-hidden="true"></i>${esc(cap(sugWords()))}${flatLayer()?' <span class="sgs">(not drawn in this layer)</span>':''}</span><span class="sgs">S or Esc to go back</span><button type="button" class="sgu" data-sugapply>Use</button></div>`
      :noted()?'':`<div class="sugnote" role="note"><b>The app has learned how you set brightness here.</b> Press <kbd>S</kbd>, or click <i>Suggested look</i>, to see its suggestion for this capture, and again to go back. Nothing changes until you click Use. Turn it off in Settings → Brightness suggestions.<span><button type="button" class="sgu" data-sugnote>Got it</button></span></div>`}<span class="vh" aria-live="polite">${esc(SP?'Showing the suggestion: '+sugWords():say)}</span>`}
  if(tookSug(adj.name,adj.file))return `<div class="sugl done"><span>Suggested</span><span aria-hidden="true">·</span><button type="button" data-sugundo>Undo</button><span aria-hidden="true">·</span><button type="button" data-sugmore>Use for more captures…</button></div>`;
  return ''}
// after a suggestion arrives, a slider moves or the suggestion is shown or hidden
function paintSug(){const b=$('#sugbox');if(b)show(b,sugBox());tipAgain()}
// the sliders, their values and ranges as adj is now; blue while a suggestion is shown
function setSliders(){const s=SP&&sugNow();['FITC','TRITC'].forEach(ch=>{if(!adj?.[ch])return;const bc=toBC(ch,adj[ch]),on=!!s?.[ch];
  ['b','c'].forEach((k,i)=>{const t=$(`.adj [data-bc="${ch}"][data-k="${k}"]`);if(!t)return;t.value=clampS(bc[i]);t.classList.toggle('sv',on);const o=t.closest('.sl').querySelector('output');o.textContent=sgn(bc[i]);o.classList.toggle('sv',on)});
  const sh=$(`.adj [data-range="${ch}"]`);if(sh){sh.textContent=adj[ch].join(' to ');sh.classList.toggle('sv',on)}})}
function sugShow(){const s=sugNow();if(!s||SP||!sugMarks(s).length)return false;
  SP={name:adj.name,file:adj.file,was:{FITC:adj.FITC,TRITC:adj.TRITC}};
  Object.keys(s).forEach(c=>{if(adj[c])adj[c]=[...s[c].range]});noteDone();setSliders();previewAdj();paintSug();return true}
function sugHide(){if(!SP)return;const w=SP;SP=null;
  if(adj&&adj.name===w.name&&adj.file===w.file){adj.FITC=w.was.FITC;adj.TRITC=w.was.TRITC;setSliders();
    if(held&&sameImage(held,adj))previewAdj();else document.querySelectorAll('#view canvas.live,#bigview canvas.live').forEach(c=>c.remove())}
  paintSug()}
// the page drawn again while the suggestion is shown: it stays shown, on the same capture
function sugAgain(){if(!SP)return;const s=sugNow();if(!adj||adj.name!==SP.name||adj.file!==SP.file||!s){SP=null;return}
  SP.was={FITC:adj.FITC,TRITC:adj.TRITC};Object.keys(s).forEach(c=>{if(adj[c])adj[c]=[...s[c].range]})}
async function applySug(){if(!adj||adj.std||adj.slice)return;const a=adj,was=SP&&SP.name===a.name&&SP.file===a.file?SP.was:{FITC:a.FITC,TRITC:a.TRITC};SP=null;dropAdj();
  try{const d=await api('/api/adjust',{folder:a.name,file:a.file,suggested:true});PREV[`${a.name}/${a.file}`]=was;gotAdj(a.name,d);
    say('Suggestion used, counts redone',3000);draw()}catch(e){say(e.message,6000);draw()}}
// Undo, on step 3: back to the ranges before, as if the suggestion had never been taken (so it is suggested again)
async function undoSug(){if(!adj||adj.std||adj.slice)return;const a=adj,k=`${a.name}/${a.file}`,r=PREV[k];dropAdj();
  try{const d=await api('/api/adjust',{folder:a.name,file:a.file,ranges:r?green()?{FITC:r.FITC}:{FITC:r.FITC,TRITC:r.TRITC}:null,unsuggest:true});delete PREV[k];gotAdj(a.name,d);
    say('Suggestion undone',3000);draw()}catch(e){say(e.message,6000);draw()}}
function gotAdj(name,d){D[name]=d;const f=row(name);if(f)Object.assign(f,{version:d.version,saved:d.saved,changed:d.changed,adjusted:d.adjusted,qc:d.qc,green:d.green,red:d.red,stained:d.stained,checks:d.checks,checked_at:d.checked_at,seen:d.seen,recheck:d.recheck})}
// S switches the suggested look on and off, Enter uses it, Esc goes back. Before the other keys of the page.
const sKey=e=>(e.key==='s'||e.key==='S')&&!e.metaKey&&!e.ctrlKey&&!e.altKey;
addEventListener('keydown',e=>{if(route()[0]!=='images'||$('dialog[open]')||e.target.matches?.('input:not([type=range]),select,textarea'))return;
  if(sKey(e)){if(e.repeat){if(SP)e.preventDefault();return}if(SP){e.preventDefault();sHold=null;sugHide();return}if(sugShow()){e.preventDefault();sHold={at:performance.now()}}}
  else if(SP&&e.key==='Enter'&&!e.metaKey&&!e.ctrlKey){e.preventDefault();e.stopImmediatePropagation();applySug()}
  else if(SP&&e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();sugHide()}},true);
// The label: a click (or Enter or Space on it) switches the suggested look on and off. Nothing over the image starts a
// drag or opens the large view.
// A short tap of S, or a click, switches it; held longer than HOLD ms (S, or a press on the label), it is shown while
// held and goes back when let go.
const HOLD=250;let sHold=null,sNoClick=false;   // sHold: when S or a press showed it; sNoClick: that press showed it already
main.addEventListener('pointerdown',e=>{if(!e.target.closest('#sugbox'))return;e.stopImmediatePropagation();
  if(e.target.closest('[data-sugl]')&&!e.button&&!SP&&sugShow()){sHold={at:performance.now(),ptr:true};sNoClick=true}});
addEventListener('pointerup',()=>{const h=sHold;if(!h?.ptr)return;sHold=null;setTimeout(()=>{sNoClick=false});if(performance.now()-h.at>HOLD&&SP)sugHide()});
addEventListener('keyup',e=>{const h=sHold;if(!h||h.ptr||e.code!=='KeyS'&&e.key.toLowerCase()!=='s')return;sHold=null;if(performance.now()-h.at>HOLD&&SP)sugHide()});
main.addEventListener('click',e=>{const l=e.target.closest('[data-sugl]');if(!l)return;if(sNoClick){sNoClick=false;return}SP?sugHide():sugShow()});
// "Use for more captures": each capture its own suggestion, as one job; the counts come from the app
let MORE=null;
const secs=t=>t<50?`${Math.max(5,Math.round(t/5)*5)} seconds`:t<90?'a minute':`${Math.round(t/60)} minutes`;
async function openMore(){const name=adj?.name;if(!name)return;let g=$('#sugmore');
  if(!g){g=document.createElement('dialog');g.id='sugmore';g.setAttribute('aria-labelledby','sugmoreh');document.body.append(g);
    g.addEventListener('click',moreClick);g.addEventListener('change',e=>{if(e.target.name==='sugscope'){MORE.pick=e.target.value;drawMore()}});
    g.addEventListener('close',()=>{if(MORE?.job?.running)say('Using the suggestions goes on. The page is drawn again when it is done.',5000);else MORE=null})}
  MORE={name,pick:'unchecked',sc:null};drawMore();g.showModal();
  try{MORE.sc=await api('/api/suggest?folder='+encodeURIComponent(name));if(!MORE.sc.unchecked.n)MORE.pick=MORE.sc.folder.n?'folder':'all';drawMore()}catch(e){if(MORE){MORE.err=e.message;drawMore()}}}
function drawMore(){const g=$('#sugmore');if(!g||!MORE)return;const M=MORE,s=M.sc,j=M.job,two=!green();
  const head=`<h2 id="sugmoreh">Use the suggested settings for more captures</h2>`;
  if(j){const pct=j.total?Math.round(100*j.done/j.total):0;
    g.innerHTML=head+(j.running?`<p class="small soft">Each capture gets its own suggestion, and its counts are redone.</p><div class="prog"><div class="line"><i style="width:${pct}%"></i></div><p class="small">${j.total?`${j.done} of ${plural(j.total,'capture')}`:'Making the guesses'}${j.current?` · ${esc(j.current)}`:''}</p></div><div class="actions sgfoot"><button class="btn quiet" data-moreclose>Close</button><span class="small soft">It goes on if you close this.</span></div>`
      :`<p>${j.used?`Used the suggestion for ${plural(j.used,'capture')}${j.folders.length?` in ${j.folders.map(esc).join(', ')}`:''}.`:'No capture had a suggestion left.'}${j.problem?` <span class="warn">${esc(j.problem)}</span>`:''}</p><p class="small soft">Each is marked with a blue dot under it on step 3, where Undo puts it back; folders saved before list them on step 4.</p><div class="actions sgfoot"><button class="btn" data-moreclose>Close</button></div>`);
    return}
  const opt=(k,t,c,d)=>`<label class="sgopt"><input type="radio" name="sugscope" value="${k}" ${M.pick===k?'checked':''} ${c?.n?'':'disabled'}><span>${t}</span><span class="n">${c?plural(c.n,'capture'):'…'}</span>${d?`<span class="d">${d}</span>`:''}</label>`;
  const fl=c=>c.folders.length>6?`${c.folders.slice(0,5).map(esc).join(', ')} and ${c.folders.length-5} more`:c.folders.map(esc).join(', ');
  const c=s?.[M.pick],b=c?.brightness,by=b?b[0]===b[1]?sgn(b[0]):`${sgn(b[0])} to ${sgn(b[1])}`:'';
  g.innerHTML=head+`<p class="small soft">Each capture gets its own suggestion; captures you set yourself are left as they are.</p>
    ${M.err?`<p class="warn">${esc(M.err)}</p>`:''}<div class="sgopts">${opt('folder',`The rest of ${esc(M.name)}`,s?.folder)}${opt('unchecked','Every capture not checked yet',s?.unchecked,s?.unchecked.n?`In ${plural(s.unchecked.folders.length,'folder')}: ${fl(s.unchecked)}`:'')}${opt('all','The whole experiment',s?.all,s?.all.checked?`Includes ${s.all.checked} in ${plural(s.all.checked_folders,'checked folder')}; ${s.all.checked_folders===1?'that folder':'those folders'} will need checking again`:'')}</div>
    <div class="sgsum small">${!s?'Counting the captures with a suggestion…':!c?.n?'No captures with a suggestion here.':`${two?'Green and red are':'Green is'} set per capture, as suggested (brightness ${by}).<br>Counts are redone for ${c.n===1?'this capture':`these ${c.n} captures`}, about ${secs(c.n*s.each)}.<br>Each is marked <span class="live">suggested</span>; undo any of them on step 3 or 4 before saving.`}</div>
    <div class="actions sgfoot"><button class="btn quiet" data-moreclose>Cancel</button><button class="btn" data-morego ${c?.n&&!s?.job?.running&&!job.running?'':'disabled'}>Use for ${c?plural(c.n,'capture'):'…'}</button></div>`}
async function moreClick(e){const b=e.target.closest('button');if(!b)return;const g=$('#sugmore');
  if('moreclose' in b.dataset)g.close();
  else if('morego' in b.dataset){try{MORE.job=await api('/api/suggest',{scope:MORE.pick,folder:MORE.name});drawMore();watchMore()}catch(err){MORE.err=err.message;drawMore()}}}
function watchMore(){const t=setInterval(async()=>{let j;try{j=await api('/api/suggest')}catch(e){return}if(MORE)MORE.job=j;
  if(!j.running){clearInterval(t);F=await api('/api/folders');j.folders.forEach(n=>delete D[n]);const open=route()[1].split('/')[0];if(open&&!D[open])await load(open);
    Object.keys(SUG).forEach(k=>delete SUG[k]);if(!$('#sugmore')?.open)say(`Used the suggestion for ${plural(j.used,'capture')}`,4000);draw()}
  drawMore()},500)}
function askLearn(){if(learnAsked&&performance.now()-learnAsked<2000)return;learnAsked=performance.now();
  api('/api/learn').then(r=>{LEARN=r;const b=$('#learnbox');if(b)b.outerHTML=learnBox()}).catch(()=>{})}
// The scale always shows the threshold in the lower half and every gap up to 4 times it; a gap beyond that is drawn
// hollow at the top edge, so the chart never claims a far guess was within the threshold.
function gapChart(c,thr){const g=c.gaps.slice(-40),m=c.medians.slice(-40),W=200,H=40,top=Math.min(4*thr,Math.max(2*thr,...g)),n=Math.max(g.length,10),
    x=i=>(4+(W-8)*i/(n-1)).toFixed(1),y=v=>(H-4-(H-8)*Math.min(v,top)/top).toFixed(1);
  return `<svg class="gapc${c.on?' on':''}" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="How far my guesses were from your settings, image by image"><line class="thr" x1="0" x2="${W}" y1="${y(thr)}" y2="${y(thr)}"/>${g.map((v,i)=>`<circle cx="${x(i)}" cy="${y(v)}" r="2"${v>top?' class="over"':''}/>`).join('')}${m.length>1?`<polyline points="${m.map((v,i)=>`${x(i)},${y(v)}`).join(' ')}"/>`:''}</svg>`}
// One sentence per color, in the words of the rule (cellpipe/learn.py): warm guesses only, the middle of the last few,
// within the threshold and clearly closer than leaving the standard.
function learnLine(c,L){const t=c.threshold||L.threshold,step=plural(t,'step'),off=L.on===false?' Turn suggestions on above to see them on step 3.':' Suggesting on step 3.';
  if(c.on)return `My guesses were within ${step} of yours ${c.close?`for the last ${plural(c.close,'image')}`:'lately'}${c.before&&c.choices<L.window?', counting similar experiments':''}; leaving the standard would have been ${Math.round(c.nothing)} steps off.${off}`;
  if(!c.choices)return 'Still learning: no adjustments yet.';
  if(c.gaps.length<L.least)return `Still learning: ${plural(c.choices,'adjustment')} so far. My guesses count from the ${ord(L.warm+1)} on.`;
  if(c.nothing!=null&&c.nothing<=L.floor)return 'You mostly keep the standard here, so there is nothing to suggest.';
  if(c.now<=t)return `My guesses were ${Math.round(c.now)} steps from yours lately, but leaving the standard was nearly as close (${Math.round(c.nothing)} steps), so there is nothing worth suggesting yet.`;
  return `Still learning: my guesses were ${Math.round(c.now)} steps from yours lately. Suggestions start when they are within ${step}.`}
const ord=n=>n+(n%10===1&&n%100!==11?'st':n%10===2&&n%100!==12?'nd':n%10===3&&n%100!==13?'rd':'th');
function learnBox(){const L=LEARN,chs=Object.entries(L?.channels||{});
  return `<section class="part learn" id="learnbox"><h2>Brightness suggestions</h2>
  <div class="seg" style="margin:0 0 8px"><button data-learnon="1" aria-pressed="${L?.on!==false}">On</button><button data-learnon="0" aria-pressed="${L?.on===false}">Off</button></div>
  <p class="small soft">The app watches how you set brightness and contrast on step 3, and images you look at and leave as they are, for each experiment. When on, and once its guesses are close to yours, <i>Suggested look</i> appears in the corner of the image: press <kbd>S</kbd>, or click it, to see the image with the suggested setting (again to go back), and click Use to take it. Nothing changes until you click Use. Off: no suggestions; it still learns from how you set images, on this Mac only.</p>
  <div class="lrows">${!L?'<p class="small soft">…</p>':chs.length?chs.map(([c,x])=>`<div class="lrow"><span class="small">${{FITC:'Green',TRITC:'Red'}[c]}</span>${gapChart(x,x.threshold||L.threshold)}<p class="small">${learnLine(x,L)}</p></div>`).join(''):`<p class="small">Still learning: no adjustments in ${esc(L.experiment||'this experiment')} yet.</p>`}</div>
  ${chs.length?`<p class="small soft">Dots: how many slider steps my guess for each image was from yours, once I had ${L.warm} of your settings to go by. Line: the middle of the last ${L.window}. Dashed: how close counts as right: as close as your own settings are on images that look alike, at least ${L.floor||L.threshold} and at most ${L.cap} steps (${L.floor||L.threshold} is about the smallest change you see). Suggestions start when the line is under it and my guesses are at most half as far from yours as the standard is; they stop when the line rises above 1½ times it, or ${L.quick} guesses in a row are that far.</p>`:''}
  <div class="actions">${forgetAsk?`<span class="small">Forget everything learned on this Mac, for every experiment? It starts again from your next adjustment.</span><button class="btn quiet" data-forget>Forget</button><button class="text" data-forgetask="0">Keep it</button>`:'<button class="text" data-forgetask="1">Forget what was learned…</button>'}</div></section>`}
async function previewAdj(){if(!adj)return;if(adj.slice){const [name,z]=shownStack();if(z){sliceAt(name,z).ranges=Object.fromEntries(Object.keys(adj.std).map(c=>[c,adj[c]]));showSlice()}return}if(adj.std)return previewStack();const r=await rawData(adj.name,adj.file).catch(e=>{say(e.message,5000)});if(!r||!adj)return;
  const views=[...document.querySelectorAll('#view,#bigview')];if(!views.length)return;
  const n=r.w*r.h,G=r.d.subarray(0,n),two=r.d.length>n,R=two?r.d.subarray(n,2*n):G,[gl,gh]=adj.FITC,[rl,rh]=adj.TRITC,gs=255/(gh-gl),rs=255/(rh-rl);
  const mode=layer==='C1'?1:layer==='C2'?2:layer==='TD'||layer==='counted'&&!fixedCut()?-1:layer==='counted'?3:0;if(mode<0)return;   // a cutoff picked for each image comes from the server
  const cf=S.settings.count_from,gc=cutAt(adj.FITC,cf.FITC),rc=cutAt(adj.TRITC,cf.TRITC);
  const cv=document.createElement('canvas');cv.width=r.w;cv.height=r.h;const ctx=cv.getContext('2d'),im=ctx.createImageData(r.w,r.h),o=im.data;
  if(mode===3)for(let i=0,j=0;i<n;i++,j+=4){const x=two&&R[i]>rc,on=x||G[i]>gc,k=on?0:Math.max(0,Math.min(1,Math.max((G[i]-gl)*gs,two?(R[i]-rl)*rs:0)/80));o[j]=on?255:88*k;o[j+1]=x?0:on?255:108*k;o[j+2]=on?255:142*k;o[j+3]=255}
  else for(let i=0,j=0;i<n;i++,j+=4){const g=mode===2?0:Math.max(0,Math.min(255,(G[i]-gl)*gs)),rr=mode===1||!two?0:Math.max(0,Math.min(255,(R[i]-rl)*rs));o[j]=rr;o[j+1]=g;o[j+2]=0;o[j+3]=255}
  ctx.putImageData(im,0,0);showLive(views,cv)}
function showLive(views,cv){const r={w:cv.width,h:cv.height};
  views.forEach(v=>{let c=v.querySelector('canvas.live');if(!c){c=document.createElement('canvas');c.className='live';v.appendChild(c)}c.width=r.w;c.height=r.h;c.getContext('2d').drawImage(cv,0,0);const img=v.querySelector('img');c.dataset.rot=img?.dataset.rot||0});
  applyZoom()}
// A z-stack sum: channels as recorded, brightfield (in standard greys) added in the composite.
async function previewStack(){const a=adj,r=await rawData(a.name,a.file).catch(e=>{say(e.message,5000)});if(!r||adj!==a)return;
  const views=[...document.querySelectorAll('#view,#bigview')];if(!views.length)return;
  const n=r.w*r.h,ch=c=>{const i=a.channels.indexOf(c);return i<0?null:r.d.subarray(i*n,(i+1)*n)},G=layer==='zC2'?null:ch('FITC'),R=layer==='zC1'?null:ch('TRITC'),T=layer==='zcomp'?ch('TD'):null;
  const v8=(A,c,i)=>A?Math.max(0,Math.min(255,(A[i]-a[c][0])*255/(a[c][1]-a[c][0]))):0;
  const cv=document.createElement('canvas');cv.width=r.w;cv.height=r.h;const ctx=cv.getContext('2d'),im=ctx.createImageData(r.w,r.h),o=im.data;
  for(let i=0,j=0;i<n;i++,j+=4){const t=T?Math.max(0,Math.min(255,Math.round((T[i]-a.TD[0])*255/(a.TD[1]-a.TD[0])))):0;o[j]=v8(R,'TRITC',i)+t;o[j+1]=v8(G,'FITC',i)+t;o[j+2]=t;o[j+3]=255}
  ctx.putImageData(im,0,0);showLive(views,cv)}
async function setStack(ranges,a=adj){try{const d=await api('/api/zstack',{folder:a.name,file:a.file,ranges});D[a.name]=d;if(held===a)held=null;const f=row(a.name);if(f)Object.assign(f,{version:d.version,saved:d.saved,changed:d.changed});draw()}catch(e){if(held===a)held=null;say(e.message,6000);draw()}}
async function commitAdj(all,a=adj){if(!a)return;const over=()=>{if(held===a)held=null};if(a.slice){over();return draw()}if(a.std)return setStack(Object.fromEntries(Object.keys(a.std).map(c=>[c,a[c]])),a);const body={folder:a.name,file:a.file,ranges:green()?{FITC:a.FITC}:{FITC:a.FITC,TRITC:a.TRITC},all:!!all};
  try{const d=await api('/api/adjust',body);D[a.name]=d;over();const f=row(a.name);if(f)Object.assign(f,{version:d.version,saved:d.saved,changed:d.changed,adjusted:d.adjusted,qc:d.qc,green:d.green,red:d.red,stained:d.stained,checks:d.checks,checked_at:d.checked_at,seen:d.seen,recheck:d.recheck});
    if(all)say(`Used for all ${plural(d.summary.length,'capture')}`,4000);draw()}catch(e){over();say(e.message,6000);draw()}}
async function resetAdj(all){if(!adj)return;dropAdj();if(adj.slice){SLICE[`${adj.name}/${adj.file}`].ranges=null;return draw()}if(adj.std)return setStack(null);const a=adj;try{const d=await api('/api/adjust',{folder:a.name,file:a.file,ranges:null,all:!!all});D[a.name]=d;const f=row(a.name);if(f)Object.assign(f,{version:d.version,saved:d.saved,changed:d.changed,adjusted:d.adjusted,qc:d.qc,green:d.green,red:d.red,stained:d.stained,checks:d.checks,checked_at:d.checked_at,seen:d.seen,recheck:d.recheck});draw()}catch(e){say(e.message,6000)}}
main.addEventListener('input',e=>{const t=e.target;if(!t.dataset.bc||!adj)return;if(SP){const v=t.value;sugHide();t.value=v}const ch=t.dataset.bc,q=k=>+document.querySelector(`[data-bc="${ch}"][data-k="${k}"]`).value;
  adj[ch]=fromBC(ch,q('b'),q('c'));t.closest('.sl').querySelector('output').textContent=sgn(+t.value);const sh=document.querySelector(`[data-range="${ch}"]`);if(sh)sh.textContent=adj[ch].join(' to ');
  paintSug();if(toSend&&!sameImage(toSend,adj))sendAdj();clearTimeout(adjTimer);adjTimer=null;held={...adj};requestAnimationFrame(previewAdj)});
main.addEventListener('change',e=>{if(!e.target.dataset.bc)return;clearTimeout(adjTimer);toSend=held||{...adj};adjTimer=setTimeout(sendAdj,250)});
// ---------- the sliders from the keyboard (docs/ideas/step3-keys/keys.md): pick a color, then Shift + arrows.
// G R B choose the color (also a click on one of its sliders, or a one-color layer); Shift ↑ ↓ brightness, Shift ← →
// contrast, by 5, with Option by 1. Each press moves the slider as a drag would (the same input, previewAdj at once);
// 600 ms after the last one the change is sent as a slider let go: one recompute, one undo step, one learned choice.
// Shift 0 Reset, L leave out of the plots, Shift [ ] 5 slices. Use for all captures has no key.
let keyCh='FITC',keyPend=false,keyTimer=0;
const KEYL={FITC:'G',TRITC:'R',TD:'B'},KEYOF={g:'FITC',r:'TRITC',b:'TD'};
const keyChans=()=>['FITC','TRITC','TD'].filter(c=>$(`.adj [data-bc="${c}"][data-k="b"]`));
const keyOn=chs=>chs.includes(keyCh)?keyCh:chs[0];
const roAdj=()=>say(`Results only: adjusting brightness and contrast needs the scans. ${getScans()}`,5000);
const adjChanged=()=>!!adj&&keyChans().some(c=>adj[c]&&(adj[c][0]!==std(c)[0]||adj[c][1]!==std(c)[1]));
// the bar and the words beside each color, without drawing the page again (a slider may be held)
function markKeyCh(){const on=keyOn(keyChans());document.querySelectorAll('.adj [data-kch]').forEach(r=>r.classList.toggle('kon',r.dataset.kch===on));
}
function keyPick(ch){if(RO())return roAdj();const cs=keyChans();if(!cs.length)return;
  if(!cs.includes(ch))return say(ch==='TD'?'No brightfield sliders here':ch==='TRITC'?'No red sliders here':'No green sliders here',2500);
  keyCh=ch;markKeyCh()}
// what was moved with the keys goes to the results, as a slider let go
function flushKeys(){clearTimeout(keyTimer);if(!keyPend)return;keyPend=false;clearTimeout(adjTimer);toSend=held||(adj&&{...adj});sendAdj()}
function keyAdj(k,dir,fine){if(RO())return roAdj();if(!adj||!$('.adj [data-bc]'))return;if(SP)sugHide();
  const ch=keyOn(keyChans()),t=$(`.adj [data-bc="${ch}"][data-k="${k}"]`),what=`${cap(CHN[ch])} ${k==='b'?'brightness':'contrast'}`;if(!t)return;
  if(t.disabled)return;
  if(keyPend&&!sameImage(held,adj))flushKeys();
  const v=Math.max(-100,Math.min(100,+t.value+dir*(fine?1:5)));if(v===+t.value)return;
  t.value=v;t.dispatchEvent(new Event('input',{bubbles:true}));
  keyPend=true;clearTimeout(keyTimer);keyTimer=setTimeout(flushKeys,600)}
function keyReset(){if(RO())return roAdj();if(!adj||!$('.adj [data-bc]'))return;if(SP)sugHide();
  if(!adjChanged())return say('This capture is at the standard already',2500);
  clearTimeout(keyTimer);keyPend=false;resetAdj(false);say('Back to the standard for this capture',2500)}
function keyLeave(){const b=$('.facts [data-fg="leave"],.facts [data-fg="back"]');
  if(!b)return say(adj?.std?'A z-stack is not in the plots':'This capture is not used in the means, so it is not in the plots',3500);
  const back=b.dataset.fg==='back';b.click();if(back)say('Back in the plots',2500)}
main.addEventListener('pointerdown',e=>{const c=e.target.dataset?.bc;if(c&&c!==keyCh&&!e.target.disabled){keyCh=c;markKeyCh()}});
main.addEventListener('input',e=>{const c=e.target.dataset?.bc;if(c&&c!==keyCh){keyCh=c;markKeyCh()}});
main.addEventListener('change',e=>{if(e.target.dataset.bc){clearTimeout(keyTimer);keyPend=false}});   // let go with the pointer: that sends it
addEventListener('hashchange',flushKeys);   // another capture: what the keys moved here is sent first
addEventListener('keydown',e=>{if(route()[0]!=='images'||$('dialog[open]')||e.metaKey||e.ctrlKey||e.target.matches?.('input:not([type=range],[type=checkbox],[type=radio]),select,textarea'))return;
  const k=e.key,c=e.code,sh=e.shiftKey;
  if(sh&&/^Arrow(Up|Down|Left|Right)$/.test(k)){e.preventDefault();keyAdj(/Up|Down/.test(k)?'b':'c',/Up|Right/.test(k)?1:-1,e.altKey);return}
  if(e.altKey)return;
  if(sh&&c==='Digit0'){e.preventDefault();if(!e.repeat)keyReset();return}
  if(sh&&(c==='BracketLeft'||c==='BracketRight')){const [n,z]=shownStack();if(z){e.preventDefault();goSlice(sliceAt(n,z).z+(c==='BracketRight'?5:-5))}return}
  if(sh||e.repeat)return;
  const l=/^[a-z]$/i.test(k)?k.toLowerCase():/^Key[A-Z]$/.test(c)&&k.length===1&&!/[\x20-\x7e]/.test(k)?c.slice(3).toLowerCase():'';
  if(l in KEYOF){e.preventDefault();keyPick(KEYOF[l])}
  else if(l==='l'){e.preventDefault();keyLeave()}},true);

// ---------- shared pieces
// The results number cuts from 0 and write “deg from a pure side”; the pages count from 1 and say what it means
const human=w=>w.replace(/\bcut (\d+)/g,(_,n)=>'cut '+(+n+1)).replace(/(\d+) deg from a pure side; rotation uncertain/g,'sits $1° away from the nearest side of its cut, so how it is turned is uncertain');
const cutsText=d=>{const n={};d.captures.filter(c=>c.use).forEach(c=>n[c.cut]=(n[c.cut]||0)+1);const v=Object.values(n);return v.every(x=>x===4)?`${plural(v.length,'cut')} of 4 scans`:`${plural(v.length,'cut')}, of ${v.join(v.length===2?' and ':', ')} scans`};
function folderNav(step,name){
  const i=F.findIndex(f=>f.name===name),p=F[i-1],n=F[i+1];
  return `<div class="bar"><span>Step ${STEPS.find(s=>s.id===step).n}, ${plural(F.length,'folder')}</span><span class="end">${arrow('prev',p&&to(step,p.name),1,'Previous folder')}${arrow('next',n&&to(step,n.name),0,'Next folder')}</span></div>
  ${F.length>24?condPick(step,name):''}<nav class="seg folders ${F.length>24?'one':''}" aria-label="Scan folders">${(F.length>24?F.filter(f=>f.group===row(name).group):F).map(f=>`<a href="#${to(step,f.name)}" ${f.name===name?'aria-current="page"':''}>${job.current===f.name?SPIN:icon(state(step,f))}${esc(f.name)}</a>`).join('')}</nav>`;
}
// Many folders: one condition at a time, so the buttons stay on one line and the image on the screen
function condPick(step,name){const g=uniq(F.map(f=>f.group));
  return `<label class="condp small soft">Condition <select id="cond" data-step="${step}">${g.map(x=>{const fs=F.filter(f=>f.group===x),todo=fs.filter(f=>['live','fix'].includes(state(step,f))).length;return `<option value="${esc(x)}" ${x===row(name).group?'selected':''}>${esc(x)} (${plural(fs.length,'folder')}${todo?`, ${todo} to look at`:''})</option>`}).join('')}</select></label>`
}
function markBar(step,f,what){
  const on=f.checks[step],next=nextTodo(step,f.name,on);
  if(RO())return `<div class="mark"><span class="small soft">${on?`Checked${f.checked_at?.[step]?' '+esc(day(f.checked_at[step])):''}.`:'Not checked.'} Results only, so marks can't be changed.</span></div>`;
  return `<div class="mark"><button class="btn ${on?'quiet':''}" data-check="${step}" data-f="${esc(f.name)}" data-on="${on?0:1}" ${on?'':'data-tip="Records that you looked. It changes no results, and clears if processing again or a new brightness changes the counts."'}>${on?'Checked. Undo':`I checked the ${what}`}</button><span class="small soft kh">${on?kbd('U'):kbd('Enter')+(next?' and next folder':'')}</span>${step==='images'?`<span class="small soft lookd">${f.recheck&&!on?`${plural(f.recheck,'image')} changed since it was checked. `:''}<span id="looked">${looked(f)}</span></span>`:''}${next}</div>`;
}
function nextTodo(step,name,on){const i=F.findIndex(f=>f.name===name),n=[...F.slice(i+1),...F.slice(0,i)].find(f=>['live','fix'].includes(state(step,f)));return n?`<span class="small nextf"><a class="text" href="#${to(step,n.name)}">Next to look at: ${esc(n.name)}</a>${on?` <span class="kh">${kbd('Enter')}</span>`:''}</span>`:on?`<span class="small nextf"><a class="text" href="#${nextStep(step)[0]}">Next: ${nextStep(step)[1]}</a> <span class="kh">${kbd('Enter')}</span></span>`:''}
// When every folder of a step is checked: where the work goes on
// Step 4, one folder: what saving it would change, image by image, and what is in it
const NUMS={green_count:['Green colonies',0],red_count:['Red colonies',0],stained_density_pct:['Stained area',2,'%'],live_density_pct:['Live area',2,'%'],dead_density_pct:['Dead area',2,'%'],dead_fraction_pct:['Dead share',1,'%'],green_threshold:['Green threshold',0],red_threshold:['Red threshold',0]};
const numText=(k,v)=>v==null?'–':(+v).toFixed(NUMS[k][1])+(NUMS[k][2]||'');
const spanText=r=>r?`${r[0]}–${r[1]}`:'–';
let undoing=null;const LASTSAVE={};      // what the last save of a folder wrote, said on its page
const wroteText=w=>`${plural(w.written,'image')} written, ${w.kept} kept as ${w.kept===1?'it was':'they were'}`;      // the image being put back as it was saved
function folderSave(name,f,d){
  const ri=d.run_info,diffs=d.differences||[],caps=(d.summary||[]).length,stk=(d.zstacks||[]).filter(z=>!z.error).length,
    total=caps+stk,finder=`Show in ${fileApp()}`,
    what=`${plural(caps,'image')}${stk?` and ${plural(stk,'z-stack sum')}`:''}`,
    saveBtn=RO()||f.status==='outdated'||f.saved==='saved'?'':`<button class="btn" data-store="${esc(name)}">Save ${esc(name)}</button>`,
    show=f.saved==='none'?'':`<button class="btn quiet" data-reveal="${esc(name)}"${f.saved==='saved'?'':' data-tip="The saved version"'}>${finder}</button>`;
  let head,lede,body='';
  if(f.status==='outdated'){
    head=`Process again before saving.${f.saved==='none'||!f.saved_at?'':` The plots still show the version saved ${esc(day(f.saved_at))}.`}`;lede='';
  }else if(f.saved==='saved'){
    head=`Saved ${esc(day(f.saved_at))}. The plots use it.`;
    const w=LASTSAVE[name];
    lede=`${w?`Just saved: ${wroteText(w)}. `:''}To change it, adjust on step 2 or 3, then save again.`;
  }else if(f.saved==='unsaved'){
    const counts=diffs.some(x=>x.numbers.length||x.change!=='changed'||x.use),same=Math.max(0,total-diffs.filter(x=>x.change!=='removed').length);
    head=diffs.length?`${plural(diffs.length,'image')} changed since you saved on ${esc(day(f.saved_at))}.`:`Nothing changed since you saved on ${esc(day(f.saved_at))}.`;
    const nw=diffs.filter(x=>x.change!=='removed').length,gone=diffs.length-nw;
    lede=`Plots show the saved version until you save again. ${nw?`Saving updates only ${nw===1?'this image':`these ${nw} images`}${gone?` and removes ${plural(gone,'image')} left out`:''}; the other ${same} stay as saved.`:gone?`Saving removes ${plural(gone,'image')} left out; the others stay as saved.`:'Saving changes no image.'} ${counts?'<b class="live">The counts change, so the plots will too.</b>':'The counts stay the same.'}`;
  }else{
    head='Not saved yet. Plots will show it once you save.';
    lede=`Saving puts ${what}, their counts and tables in <code data-tip="${esc(S.config.output)}/${esc(name)}">${esc(name)}</code> in the results folder.`;
  }
  const checks=f.status==='done'&&f.saved!=='saved'?`<p class="small fchecks">${[['positions','Positions'],['images','Images and counts']].map(([k,t])=>`<span class="st">${icon(f.checks[k]?'done':'live')}${t} ${f.checks[k]?`checked${f.checked_at?.[k]?` ${esc(day(f.checked_at[k]))}`:''}`:'<span class="live">not checked yet</span>'}</span>`).join('')}</p>`:'';
  if(f.saved==='unsaved'&&diffs.length)body=`<section class="part"><h2>Changed since you saved</h2><ul class="fchgs">${diffs.map(x=>changeRow(name,f,x)).join('')}</ul></section>`;
  return `<h1 class="say"><span>${esc(name)}</span>${head}</h1>${oldNote(f)}${lede?`<p class="lede">${lede}</p>`:''}
    <div class="actions">${saveBtn}${show}</div>${checks}${body}${folderDetails(name,f,d,ri)}`;
}
function changeRow(name,f,x){
  const saved=thumbUrl(name,x.file+'_composite',f.saved_at,1),
    now=thumbUrl(name,x.file+'_composite',f.version),
    pic=(src,t,none)=>`<figure>${src?`<img src="${src}" alt="" loading="lazy" decoding="async">`:`<i>${none}</i>`}<figcaption>${t}</figcaption></figure>`,
    lines=[],label=x.stack?'z-stack sum':x.display&&tookSug(name,x.file)?'<span class="live">suggested</span>':'';
  if(x.change==='removed')lines.push(`Left out on step 2. Saving removes it from the results${x.stack?'':' and counts'}.`);
  if(x.change==='added')lines.push('New since you saved.');
  if(x.turned)lines.push(`Turned ${x.turned[0]}° → ${x.turned[1]}° on step 2.`);
  if(x.use){const u=v=>v.use?'used':v.retake_of?`replaced by ${esc(v.retake_of)}`:'not used';lines.push(`${cap(u(x.use[0]))} → ${u(x.use[1])}.`)}
  if(x.display){const ch=Object.keys({...x.display[0],...x.display[1]}).filter(c=>spanText(x.display[0]?.[c])!==spanText(x.display[1]?.[c]));
    lines.push(`Brightness and contrast: ${ch.map(c=>`${cap(CHN[c]||c)} <span class="num">${spanText(x.display[0]?.[c])} → ${spanText(x.display[1]?.[c])}</span>`).join(', ')}.${x.stack?' Only how the picture looks.':''}`)}
  if(x.colonies)lines.push(`Colonies found again: <span class="num">${x.colonies[0]??'none'} → ${x.colonies[1]??'none'}</span>.`);
  if(x.change==='changed'&&!x.stack&&!x.numbers.length&&!x.use)lines.push('Counts the same.');
  const nums=x.numbers.length?`<dl class="fnums">${x.numbers.filter(([k])=>NUMS[k]).map(([k,a,b])=>`<dt>${NUMS[k][0]}</dt><dd class="num">${numText(k,a)} → <b>${numText(k,b)}</b></dd>`).join('')}</dl>`:'';
  const busy=undoing===name+'/'+x.file,ro=RO(),
    act=x.undo&&!ro?`<button class="btn quiet sm" data-undo="${esc(x.file)}" data-tip="Put back the saved brightness and contrast, and the counts made with them" ${undoing?'disabled':''}>${busy?SPIN:''}Undo</button>`:
      x.turned||x.use||x.change!=='changed'&&!x.stack?`<a class="text" href="#${to('positions',name)}">Undo on step 2</a>`:'';
  return `<li class="fchg"><div class="pics">${pic(x.change==='added'?'':saved,'Saved','Not saved')}${pic(x.change==='removed'?'':now,'Now','Left out')}</div>
    <div class="what"><h3>${x.change==='removed'?esc(x.file):`<a href="#${to('images',name,x.file)}">${esc(x.file)}</a>`}${label?` <span class="soft">${label}</span>`:''}</h3>${lines.map(l=>`<p class="small">${l}</p>`).join('')}${nums}</div>
    <div class="do">${act}</div></li>`;
}
// What a results folder holds, each part explained where it is
const FILEDIRS=old=>{const one=green(),area=one?'stained area':'live and dead areas';return {
  '':['This folder',{'summary.csv':`one row per image: its colony counts and ${area}`,'area_profile.csv':`the ${area} in 16 bands, ${spots()?'from left to right':'from the tube-center side to the outer side'}`,'run_info.json':'how it was made: settings and scan files','warnings.txt':'the notes from processing'}],
  'images':['images/',`The pictures of each image: <i>_composite</i> ${one?'green':'green and red together'}, <i>_green</i>${one?'':', <i>_red</i>'}, <i>_brightfield</i>, and <i>_outlines</i> with the counted colonies outlined. <i>SUM_…</i> are z-stack sums, <i>_composite_brightfield</i> over brightfield.${old?' Saved by an earlier version, so named the old way: <i>Captured 1.png</i> green and red, <i>_C1</i> green, <i>_C2</i> red, <i>_TD</i> brightfield, and a sum’s <i>_composite</i> is over brightfield. The next save renames them.':''}`],
  'particles':['particles/',`One table per image and colour (<i>_green</i>${one?'':', <i>_red</i>'}${old?'; named <i>_C1</i>, <i>_C2</i> by an earlier version':''}): every counted colony with its size and place, in Fiji's columns.`],
  'raw_oriented':['raw_oriented/','The scans turned like the pictures, as 16-bit TIFFs to reopen in Fiji (z-stack sums 32-bit).'],
  'colonies':['colonies/','The colonies found in the z-stack sums.']}};
function folderDetails(name,f,d,ri){
  // the saved folder's files, each shown in Finder; a folder never saved has only the hidden working copy: plain names
  const where=d.files_saved?name:'',tip=`Show in ${fileApp()}`,
    old=d.files_old_names,
    g=d.files.reduce((a,p)=>{const i=p.lastIndexOf('/'),k=i<0?'':p.slice(0,i);(a[k]||=[]).push(p);return a},{}),FD=FILEDIRS(old),notes=ri.warnings,st=ri.settings,
    order=Object.keys(g).sort((x,y)=>((Object.keys(FD).indexOf(x)+1||99)-(Object.keys(FD).indexOf(y)+1||99))||x.localeCompare(y)),
    link=(k,p)=>{const n=k?p.slice(k.length+1):p;return !where?esc(n):`<button class="text" data-reveal="${esc(where)}/${esc(p)}" data-exact data-tip="${tip}">${esc(n)}</button>`},
    dir=(k,t)=>!where?t:`<button class="text" data-reveal="${esc(where)}${k?'/'+esc(k):''}" data-tip="${tip}">${t}</button>`;
  const made=`<dl><dt>Processed</dt><dd>${esc(day(ri.finished))}${ri.edited?`, images adjusted ${esc(day(ri.edited))}`:''}</dd>
    ${f.counted?`<dt>Counted</dt><dd>${esc(f.counted)}</dd>`:''}<dt>Smallest colony</dt><dd>${st.min_size>1?`${st.min_size} px`:'any size'}</dd>
    ${st.engine==='imagej'?'<dt>Counted with</dt><dd>Fiji</dd>':''}
    <dt>Brightness</dt><dd>${f.adjusted?`${plural(f.adjusted,'image')} with ${f.adjusted===1?'its':'their'} own, the others standard`:'standard for all images'}</dd></dl>`;
  return `<section class="part fmade"><div class="two"><div><h2>How it was made</h2>${made}</div>${notes.length?`<div><h2>Notes from processing</h2><ul class="small">${notes.map(w=>`<li>${esc(human(w))}</li>`).join('')}</ul></div>`:''}</div></section>
  <section class="part"><h2>Files${where&&f.saved==='unsaved'&&f.saved_at?` <span class="soft" style="font-weight:400">as saved ${esc(day(f.saved_at))}</span>`:''}</h2><div class="fgroups">${order.map(k=>{const [t,x]=FD[k]||[k+'/',''],a=g[k];
    if(k==='')return `<div class="fg"><div class="fgn">${dir('',t)}</div><dl class="fgl">${[...a].sort((p,q)=>((Object.keys(x).indexOf(p)+1||99)-(Object.keys(x).indexOf(q)+1||99))||p.localeCompare(q)).map(p=>`<dt>${link('',p)}</dt><dd class="soft">${x[p]||''}</dd>`).join('')}</dl></div>`;
    return `<div class="fg"><div class="fgn">${dir(k,esc(t))} <span class="soft num">${a.length}</span></div><div><p class="small soft">${x}</p><details class="small" data-k="fg-${esc(k)}" ${openP('fg-'+k)?'open':''}><summary>${plural(a.length,'file')}</summary><div class="tree">${a.map(p=>`<div>${link(k,p)}</div>`).join('')}</div></details></div></div>`}).join('')}</div></section>`;
}
async function undo(name,file){if(undoing)return;undoing=name+'/'+file;draw();
  try{const d=await api('/api/undo',{folder:name,file});D[name]=d;const f=row(name);if(f)Object.assign(f,{version:d.version,saved:d.saved,changed:d.changed,adjusted:d.adjusted,qc:d.qc,green:d.green,red:d.red,stained:d.stained,checks:d.checks,checked_at:d.checked_at,seen:d.seen,recheck:d.recheck});say(`${file} is back as it was saved`,4000)}
  catch(e){say(e.message,6000)}finally{undoing=null;draw()}}
main.addEventListener('click',e=>{const b=e.target.closest('[data-undo]');if(b)undo(route()[1].split('/')[0],b.dataset.undo)});
const nextStep=step=>F.some(f=>f.status!=='done')?['folders',`process ${F.every(f=>f.status==='new')?'the folders':'the folders left'}`]:step==='positions'?['images','check images and counts']:['files','save the results'];
const looked=f=>{const v=new Set(f.seen||[]),a=f.to_see||[];return f.status==='done'&&a.length?`${a.filter(x=>v.has(x)).length} of ${plural(a.length,'image')} looked at`:''}
const need=(step,f)=>f.status==='new'?`<h1 class="say">${esc(f.name)} isn't processed yet <span>Process it on the first page, then come back.</span></h1><div class="actions"><button class="btn" data-process="${esc(f.name)}">Process ${esc(f.name)}</button><a class="text" href="#folders">Back to folders</a></div>`:'';

// ---------- views
const views={
  folders(){return F.length||RO()?nextBox()+rangeBox()+plate()+(O?oddBox()+know():''):startBox()},
  positions(name){
    const f=row(name);if(!f)return views.folders();const d=D[name];
    if(!d)return folderNav('positions',name)+loadingMsg(name);
    if(RO())return folderNav('positions',name)+`<h1 class="say"><span>${esc(name)}</span>Positions need the scans.</h1>${roNote('the positions diagram')}<p><a href="#${to('images',name)}">Look at the images and counts</a></p>`;
    if(spots())return `${folderNav('positions',name)}<h1 class="say"><span>Are these the right places?</span>${esc(name)}: ${plural(f.used,'place')}${f.retakes?`, ${plural(f.retakes,'retake')} not used`:''}.</h1>
    <p class="lede">These scans are separate places on the sample, so they aren't turned. <a href="#folders">Not right?</a></p>
    ${calm().length>1&&!RO()?`<div class="pnote"><p><b>${plural(calm().length,'folder')} ${calm().length===F.length?'all ':''}have the usual number of places and nothing odd about them.</b> You can look at each one, or mark them together.</p><button class="btn" data-checkall>Mark these ${calm().length} as right</button></div>`:''}
    ${findingList(name)}
    <div class="part" style="margin-top:28px">${d.overviews?.length?sampleMap(name,f,d):`<section class="cut"><div><h2>${term('Where they are','Where the stage was for each scan. Drawn as the raw images face: stage x and y are mirrored in them.')}</h2>${stage(d.captures,1)}</div><div class="pairs">${d.captures.map(c=>pair(name,c,1)).join('')}</div></section>`}${stackPairs(name,f,d,1)}${leftPairs(name,d,1)}</div>
    ${markBar('positions',f,'positions')}${againNote(f)}`;
    const cuts=[...new Set(d.captures.map(c=>c.cut))].sort();
    return `${folderNav('positions',name)}<h1 class="say"><span>Is the tube center on the left of every scan?</span>${esc(name)}: ${cutsText(d)}${f.retakes?`, ${plural(f.retakes,'retake')} not used`:''}.</h1>
    <p class="lede">Look at the brightfield: the center side should be on the left, the outer layer on the right.${canHand()?' If one isn\'t, turn it.':''}</p>
    ${f.layout_warnings.length?`<div class="part" style="margin-top:24px"><h3 class="warn">Layout problems</h3><ul class="warn">${f.layout_warnings.map(w=>`<li>${esc(human(w))}</li>`).join('')}</ul></div>`:''}
    ${findingList(name)}
    <div class="part" style="margin-top:28px">${cuts.map((k,i)=>{const cs=d.captures.filter(c=>c.cut===k);const own=cs.every(c=>c.alone);return `<section class="cut"><div><h2>${own?'On no cut':i?`Cut ${k+1}`:term(`Cut ${k+1}`,'Where the stage was for each scan. This decides how far each one is turned, in steps of 90°.\nDrawn as the raw images face: stage x and y are mirrored in them.')}</h2>${own?'<p class="small soft">Too far from the other scans to tell which side it shows. Not used unless you say so: turn it so the tube center is on the left, or choose “Use it”.</p>':stage(cs)}</div><div class="pairs">${cs.map(c=>pair(name,c)).join('')}</div></section>`}).join('')}${stackPairs(name,f,d)}${leftPairs(name,d)}</div>
    ${markBar('positions',f,'positions')}${againNote(f)}`;
  },
  images(arg){
    const [name,file]=arg.split('/'),f=row(name);if(!f)return views.folders();const d=D[name];
    if(f.status==='new')return folderNav('images',name)+need('images',f);
    if(!d?.summary)return folderNav('images',name)+loadingMsg(name);
    const s=d.summary,Q=S.settings.qc,u=s.filter(r=>r.use),flagged=s.filter(r=>r.qc_flags),med=median(s.map(x=>x.focus)),z=zs(name,file),cur=s.find(r=>r.file===file)||s[0];
    const vals=k=>u.map(r=>r[k]).filter(v=>v!=null),mean=k=>{const v=vals(k);return v.length?v.reduce((a,x)=>a+x,0)/v.length:0},sd=k=>{const m=mean(k),v=vals(k);return Math.sqrt(v.reduce((a,x)=>a+(x-m)**2,0)/Math.max(1,v.length-1))};
    // a flag is shown once, at the number it is about
    const fl=flagsOf(cur),why=(k,c)=>{const x=fl.filter(y=>y.k===k&&(!c||!y.c||y.c===c));return x.map(y=>y.why).join('\n')},
      val=(t,k,c)=>why(k,c)?term(t,why(k,c)):t;
    const pct=(v,d=2)=>v==null?'–':(+v).toFixed(d)+'%',has=cur.dead_fraction_pct!==undefined,one=cur.red_count==null,cols=one?['green']:['green','red'];
    const area=one?`<div><h3>Stained area</h3><dl><dt>Stained</dt><dd><b>${pct(cur.stained_density_pct)}</b> of the image</dd></dl></div>`:`<div><h3>${term('Live and dead area','Red counts as dead, also where it is green too. Green without red is live.\nDead share is the dead part of the stained area. A colony can be partly dead, so it goes by area, not by number of colonies.')}</h3>${has?`<dl><dt>Live</dt><dd><b>${pct(cur.live_density_pct)}</b> of the image</dd><dt>Dead</dt><dd><b>${pct(cur.dead_density_pct)}</b> of the image</dd><dt>Dead share</dt><dd><b>${pct(cur.dead_fraction_pct,1)}</b> of stained area</dd></dl>`:'<p class="small warn">Process this folder again to get live and dead area.</p>'}</div>`;
    // Green and red side by side: one row per measure, so the two channels compare across a line.
    // The last tbody holds the black/white point sliders for this capture (same three columns).
    const rows=[[term('Colonies',`Separate stained spots${S.settings.min_size>1?` of ${S.settings.min_size} px or more`:''}, found as Fiji's Analyze Particles does. A speck counts as much as a large colony.${one?'':' Green includes the dead ones.'}`),c=>`<b>${cur[c+'_count']}</b>`,'none'],...(oneSize()||cur.green_n_10px_plus==null?[]:[[term('10+ px','The colonies of 10 px or more, so without the specks. The smallest size that is counted is set on step 1.'),c=>cur[c+'_n_10px_plus']??'–']]),[term('Threshold',fixedCut()?`Pixels brighter than this count as stained, in the scan's own numbers (0 to 4095). The share of full is set on step 1. Brightness and contrast move the number, not the share.`:`Pixels at or above this count as stained, in the scan's own numbers (0 to 4095), and as a share of full. Picked for each image by Fiji's “Default” method, on the ${S.settings.threshold_on==='raw'?'raw image':'image as shown, so brightness and contrast move it'}.`),c=>{const t=cur[c+'_threshold'],[lo,hi]=rangesOf(cur)[CH[c]];return t==null?'none, no signal':!fixedCut()&&S.settings.threshold_on==='raw'?`${t} of 4095`:`${Math.round(t)}, ${Math.round(100*(t-lo)/(hi-lo))}% of full`}],['Total area',c=>`${cur[c+'_area_px']} px`],...(oneSize()?[]:[[term('Sizes','Colonies of 1, 2–4, 5–9, and 10 px or more, light to dark. Many tiny ones can mean noise.'),c=>mix(cur,c)]]),[term('Saturated',`Pixels at the camera's maximum, so their real brightness is lost. ${fixedCut()?'They count as stained either way.':`Flagged above ${Q.saturated_pct}%.`}`),c=>`${cur[c+'_saturated_pct'].toFixed(2)}% of pixels`,'sat'],fixedCut()&&cur.green_background_top!=null?[term('Background','How bright the darker half of the image gets. Flagged above the threshold, because part of it then counts as stained.'),c=>`up to ${cur[c+'_background_top']} of 4095`,'bg']:[term('Background','The median brightness of the image. Most of an image is empty, so this is near 0.'),c=>`${Math.round(cur[c+'_background'])} of 4095`],['Colony list',c=>`<button class="text" data-reveal="${esc(d.rel)}/particles/${esc(cur.file)}_${c}.csv">Show CSV</button>`]];
    if(!z){adj=withHeld({name,file:cur.file,...rangesOf(cur)});sugAgain();if(f.status==='done')askSug(name,cur.file)}else SP=null
    const chans=z?'':`<table class="ch">${CHCOLS}<thead><tr><td></td><th scope="col">Green${one?'':' (all stained)'}</th>${one?'':'<th scope="col">Red (dead)</th>'}</tr></thead><tbody>${rows.map(([t,v,w])=>`<tr><th scope="row">${t}</th>${cols.map(c=>`<td class="${w&&why(w,c)?'warn':''}">${w?val(v(c),w,c):v(c)}</td>`).join('')}</tr>`).join('')}</tbody>${f.status==='done'?adjRows(cur):''}</table>`;
    return `${folderNav('images',name)}<h1 class="say" style="max-width:none"><span>Are the images good, and what was counted?</span>${esc(name)}: ${one?`${mean('stained_density_pct').toFixed(2)}% of the image is stained`:has?`${mean('dead_fraction_pct').toFixed(1)}% of the stained area is dead`:`${mean('green_count').toFixed(0)} green and ${mean('red_count').toFixed(0)} red colonies per capture`}${flagged.length?`, <em class="warn" style="font-style:normal">${plural(flagged.length,'capture')} flagged</em>`:''}.</h1>
    <p class="small soft" style="margin-top:8px;max-width:none">Mean of ${plural(u.length,'capture')} used${one?`. Stained area SD ${sd('stained_density_pct').toFixed(2)}. ${mean('green_count').toFixed(0)} colonies per capture.`:`${has?`: live ${mean('live_density_pct').toFixed(2)}% and dead ${mean('dead_density_pct').toFixed(2)}% of the image. Dead share SD ${sd('dead_fraction_pct').toFixed(1)}`:''}. Green colonies ${mean('green_count').toFixed(0)}, red ${mean('red_count').toFixed(0)} per capture.`}</p>
    ${oldNote(f)}
    ${z?stackView(name,f,d,z):`${(V=viewer(name,f,cur,(one?['outlines','counted','comp','TD',...(spots()?[]:['orig'])]:['outlines','counted','comp','C1','C2','TD','orig']).filter(k=>k!=='TD'||cur.focus!=null),layer==='counted'?`${one?'White counts as stained':'White counts as live, magenta as dead'}. Grey-blue can be seen but doesn't count.`:layer==='outlines'?`White outlines: counted as stained.${one?'':' Magenta: counted as dead.'}`:'',[],'',f.status==='done'?`<div id="sugbox">${sugBox()}</div>`:''),'')}<section class="part look"><div class="viewer">${V.bar}
      <div class="vhead"><h2>${esc(name)} · ${esc(cur.file)}</h2><p class="small soft">${cur.use?spots()?'Not turned.':`Cut ${cur.cut+1}, turned ${cur.rotation_ccw_deg}° ${/turned/.test(cur.set_by_hand||'')?'by hand':'counterclockwise'}.`:cur.retake_of?`Replaced by ${esc(cur.retake_of)}, so not used in the means.`:'Not used in the means: it is on no cut.'}</p>${strip(name,cur.file)}${(watchSeen(name,cur.file),'')}${stackNotes(name,f,d)}</div>
      <div class="vimg">${V.img}${V.note}</div>
      <div class="facts side">
      ${area}${chans}
      ${cur.focus==null?'':`<div><h3>Brightfield</h3><dl><dt>${term('Sharpness',`How sharp the brightfield is, compared with the other captures of the folder. Flagged below ${Math.round(Q.focus_ratio*100)}%.`)}</dt><dd class="${why('blur')?'warn':''}">${val(cur.focus!=null?Math.round(100*cur.focus/med)+'% of the folder median':'–','blur')}</dd></dl></div>`}${cur.use?leaveOut(name,cur.file):''}</div></div>${V.big}</section>`}
    <section class="part"><div class="scroll"><table><thead><tr><th>Capture</th>${spots()?'':'<th class="r">Cut</th>'}${one?'<th class="r">Stained area</th><th class="r">Colonies</th><th class="r">Threshold</th>'+(oneSize()?'':'<th>Sizes</th>'):'<th class="r">Dead share</th><th class="r">Live area</th><th class="r">Dead area</th><th class="r">Green colonies</th><th class="r">Red colonies</th><th class="r">Green threshold</th><th class="r">Red threshold</th><th>Green sizes</th><th>Red sizes</th>'}<th class="r">Saturated</th><th class="r">Sharpness</th><th>Flags</th></tr></thead><tbody>
    ${s.map(r=>`<tr class="go ${r.use?'':'off'}" data-open="${esc(to('images',name,r.file))}" ${!z&&r.file===cur.file?'aria-current="true"':''}><td><b>${esc(r.file)}</b>${r.use?'':`<small>${r.retake_of?`Replaced by ${esc(r.retake_of)}, not used`:'Not used, on no cut'}</small>`}${r.use&&(S.figure?.leave_out||{})[name+'/'+r.file]!=null?'<small>Left out of the plots</small>':''}</td>${spots()?'':`<td class="r num">${r.cut+1}</td>`}${one?`<td class="r num">${pct(r.stained_density_pct)}</td><td class="r num">${r.green_count}</td><td class="r num">${r.green_threshold??'–'}</td>${oneSize()?'':`<td>${mix(r,'green',1)}</td>`}`:`<td class="r num">${pct(r.dead_fraction_pct,1)}</td><td class="r num">${pct(r.live_density_pct)}</td><td class="r num">${pct(r.dead_density_pct)}</td><td class="r num">${r.green_count}</td><td class="r num">${r.red_count}</td><td class="r num">${r.green_threshold??'–'}</td><td class="r num">${r.red_threshold??'–'}</td><td>${mix(r,'green',1)}</td><td>${mix(r,'red',1)}</td>`}<td class="r num ${!fixedCut()&&Math.max(r.green_saturated_pct,r.red_saturated_pct||0)>Q.saturated_pct?'warn':''}" ${one?'':`data-tip="Green ${r.green_saturated_pct.toFixed(2)}%, red ${(r.red_saturated_pct||0).toFixed(2)}%"`}>${Math.max(r.green_saturated_pct,r.red_saturated_pct||0).toFixed(2)}%</td><td class="r num ${r.focus!=null&&r.focus<Q.focus_ratio*med?'warn':''}">${r.focus!=null?Math.round(100*r.focus/med)+'%':'–'}</td><td class="small ${r.qc_flags?'warn':'soft'}" ${r.qc_flags?`data-tip="${esc(flagsOf(r).map(x=>x.why).join('\n'))}"`:''}>${esc(uniq(flagsOf(r).map(x=>x.t)).join(', ')||'–')}</td></tr>`).join('')}
    </tbody></table></div>${oneSize()?'':`<div class="key"><span>Sizes, light to dark:</span>${['1 px','2–4 px','5–9 px','10 px or more'].map((t,i)=>`<span><i style="background:${SIZE.green[i]}"></i>${one?'':`<i style="background:${SIZE.red[i]};margin-left:-4px"></i>`}${t}</span>`).join('')}</div>`}</section>
    ${markBar('images',f,'images and counts')}`;
  },
  files(name){
    if(name&&row(name)){const f=row(name),d=D[name];if(f.status==='new')return folderNav('files',name)+need('files',f);if(!d?.files)return folderNav('files',name)+loadingMsg(name);
      return folderNav('files',name)+folderSave(name,f,d);
    }
    const c=S.config,saved=F.filter(f=>f.saved==='saved'&&f.status==='done'),ready=F.filter(f=>f.status==='done'&&f.saved!=='saved'),unchecked=ready.filter(f=>!f.checks.images).length,newer=ready.filter(f=>f.saved==='unsaved'),only=newer.filter(f=>!f.changed.includes('counts'));
    return `<div class="bar"><span>Step 4</span></div><h1 class="say"><span>Save the results</span>${newer.length?`${newer.length} of ${plural(F.length,'folder')} changed since you saved them.`:!saved.length&&old().some(f=>f.saved!=='none')?`${plural(old().filter(f=>f.saved!=='none').length,'folder')} saved with earlier settings.`:`${saved.length} of ${plural(F.length,'folder')} saved. Plots show only these.`}</h1>
    <p class="lede">Saving puts each folder's images, counts and tables in the results folder <code data-tip="${esc(c.output)}">${esc(base(c.output))}</code>.${newer.length||(!saved.length&&old().some(f=>f.saved!=='none'))?' Plots show only saved folders.':''}${only.length?` ${only.length===1&&ready.length===1?'This folder has':`${only.length} of these ${only.length===1?'has':'have'}`} the same counts as before. ${only.length===1?'Its':'Their'} plots won't change.`:''}</p>
    <div class="actions">${ready.length&&!RO()?`<button class="btn" data-store="*">Save ${plural(ready.length,'folder')}</button>`:''}${!ready.length&&saved.length&&!RO()?'<a class="btn" href="#plots">Next: plots</a>':''}<button class="btn quiet" data-reveal="">Show in ${S.platform==='Darwin'?'Finder':'folder'}</button>${saved.length?'<button class="text" data-reveal="experiment_summary.csv">Show experiment_summary.csv</button>':''}</div>
    ${old().length?`<div class="pnote"><p><b>Process ${plural(old().length,'folder')} again before saving.</b> ${whyOld(old())}</p>${againBtn(old())}</div>`:''}
    ${unchecked?`<p class="small warn" style="margin-top:10px">${plural(unchecked,'folder')} not checked on step 3 yet. You can still save ${unchecked===1?'it':'them'}.</p>`:''}
    <div class="scroll part" style="margin-top:20px"><table><thead><tr><th>Folder</th><th>Processing</th><th>Positions</th><th>Images and counts</th><th>Brightness changed</th><th>Saved</th></tr></thead><tbody>${F.map(f=>`<tr class="go" data-open="${esc(to('files',f.name))}"><td><b>${esc(f.name)}</b></td><td>${statusText(f)}</td>${['positions','images'].map(s=>`<td><span class="st">${icon(state(s,f))}${{done:'Checked',live:'Not checked',fix:'Look again',ahead:'–'}[state(s,f)]}</span>${state(s,f)==='done'&&f.checked_at?.[s]?`<small>${esc(day(f.checked_at[s]))}</small>`:''}${s==='images'&&looked(f)?`<small>${looked(f)}</small>`:''}</td>`).join('')}<td class="num small">${f.adjusted?plural(f.adjusted,'image'):'–'}</td><td>${savedText(f)}</td></tr>`).join('')}</tbody></table></div>${F.some(f=>f.plots)?methodsBox():''}`;
  },
  plots(){
    const done=F.filter(f=>f.plots);
    if(!S.config.output)return `<h1 class="say">Plots <span>Choose folders first.</span></h1>`;
    if(!done.length&&old().length)return `<div class="bar"><span>Step 5</span></div><h1 class="say"><span>Nothing to plot yet</span>The settings have changed, so ${plural(old().length,'folder')} ${old().length===1?'needs':'need'} processing again.</h1><p class="lede">Then save on step 4, and the plots come back.</p><div class="actions">${againBtn(old())}</div>`;
    if(!done.length)return `<div class="bar"><span>Step 5</span></div><h1 class="say"><span>Nothing to plot yet</span>${F.some(f=>f.saved==='unsaved')?`${plural(F.filter(f=>f.saved==='unsaved').length,'folder')} processed again and not saved yet.`:'Save at least one folder on step 4.'}</h1><p class="lede">Plots use saved folders only.${F.some(f=>f.saved==='unsaved')?' The earlier saves were made with other settings.':''}</p><div class="actions"><a class="btn" href="#files">Save results</a></div>`;
    if(savedOf!==S.config.output){savedOf=S.config.output;SAVED=null;loadSaved()}
    const wait=!plotRes,r=plotRes||(oldRes?.out===S.config.output?oldRes:null),ask=PLOTKINDS();
    return `<div class="bar"><span>Step 5</span></div><h1 class="say"><span>${ask.find(([k])=>k===P.kind)[2]}</span>${plotHas(r)}</h1>
    <p class="lede" style="max-width:none">${plotLead()}</p>
    <div class="ptop"><nav class="tabs" aria-label="Plot">${ask.map(([k,t,w])=>`<a href="#plots" data-p="kind" data-v='"${k}"' data-tip="${w}" ${P.kind===k?'aria-current="page"':''}>${t}</a>`).join('')}</nav><button class="text" id="popts" data-popts aria-pressed="${!!openP('noopts')}" data-tip="${openP('noopts')?'Show the options beside the plot':'More room for the plot'}" data-key="O">${openP('noopts')?'Show':'Hide'} options</button></div>
    <div class="pwork${openP('noopts')?' full':''}">${plotPanel(done,r,wait)}
    <section class="pout${wait?' drawing':''}" aria-label="Plot" aria-busy="${wait}"><div class="phead small">${(r?.cautions||[]).map(c=>{const by={};c.images.forEach(([n,f])=>(by[n]||=[]).push(f));return `<details class="which left warn"><summary>${esc(c.text)}</summary><div><p>${esc(c.why)}</p>${Object.entries(by).map(([n,a])=>`<p>${esc(n)}: ${a.map(f=>`<a class="act" href="#${to('images',n,f)}">${esc(f)}</a>`).join(', ')}</p>`).join('')}</div></details>`}).join('')}${leftOut()?`<button class="text soft" data-pt="all" data-tip="Left out of all plots: ${esc(leftOut())}">${leftOut().split(', ').reduce((n,x)=>n+parseInt(x),0)} left out</button>`:''}
      <span class="psize"><span class="drawn"><button class="text" data-print>Print size</button><span class="soft num"><span id="pinch"></span><span id="pscale"></span></span><span class="pzoom soft" id="pzoom"></span></span><span class="soft now" aria-hidden="${!wait}">Drawing…</span></span></div>
    ${r?.error?`<p class="warn">${esc(r.error)}</p>`:!r?'':`<div class="figs" ${wait?'inert':''}><figure class="figure">${r.svg}</figure>${numbersBox(r)}</div>`}</section></div>`;
  },
  settings(){
    const s=S.settings,d=S.defaults;
    if(!S.config.output)return `<h1 class="say">Settings <span>Choose a results folder first. Settings are saved with each experiment's results.</span></h1><p><a href="#folders">Choose folders</a></p>${updateBox()}`;
    return `<h1 class="say"><span>Settings for this experiment</span>Saved in the results folder, so everyone who opens it uses the same.</h1>
    <div class="two part" style="margin-top:32px"><section><h2>Particle analysis</h2>
      <label class="f">Engine<div class="seg" style="margin:0"><button data-engine="python" aria-pressed="${s.engine==='python'}">Python</button><button data-engine="imagej" aria-pressed="${s.engine==='imagej'}" ${S.java?'':'disabled'}>Fiji${S.java?'':' (optional, not installed)'}</button></div></label>
      <p class="small soft" style="margin-top:8px">Both find the same particles. Python is faster and needs nothing else installed.</p>
</section>
      <section><h2>Brightness and counting</h2><p class="small">${needRange()?'Not chosen yet.':`${cap(rangeText())}, for every image. ${countText()}.`}${canRange()?` <button class="act" data-rangeopen>${needRange()?'Choose':'Change'} on step 1</button>`:''}</p>
      <p class="small soft" style="margin-top:8px">${canRange()?'Step 1 shows what a change does to the images and the counts.':job.running?'Can be changed when processing has finished.':'The scans are needed to change this.'}</p></section></div>
    <div class="actions part"><button class="btn" id="save">Save settings</button>${resetAsk?`<span>Back to the defaults?${F.some(f=>f.status==='done')?` ${plural(F.filter(f=>f.status==='done').length,'folder')} may need processing again.`:''}</span><button class="btn quiet" id="reset">Yes, use the defaults</button><button class="text" data-resetask="0">Keep mine</button>`:'<button class="text" data-resetask="1">Back to defaults…</button>'}<span class="small soft">Folders processed with other settings will show “Process again” on step 1.</span></div>${(askLearn(),learnBox())}${updateBox()}`;
  }
};
// ---------- step 1. What the scans are and what looks unusual comes from cellpipe/survey.py.
// On top: what to do next, and beside it what is settled. Then the one choice that is needed, the
// folders laid out as the experiment was planned (conditions down, days across), and what looks unusual.
const both=v=>v.includes('FITC')&&v.includes('TRITC'),canProcess=()=>!O||O.channels.some(([v])=>v.includes('FITC')),needRange=()=>onStep1()&&!S.settings.range_set&&canProcess();
const spots=()=>S?.layout==='spots',oneSize=()=>S.settings.min_size>=10;   // with specks left out, every colony is in the largest size class
const onStep1=green;let resetAsk=false;   // brightness and smallest colony are chosen on step 1
let editing=null,picking=false,Rbusy=false,Ropen=false;
const CHN={FITC:'green',TRITC:'red',TD:'brightfield'},cap=s=>s.charAt(0).toUpperCase()+s.slice(1),uniq=a=>[...new Set(a)],num=(a,b)=>String(a).localeCompare(String(b),undefined,{numeric:true});
const parts_=p=>(p||'').split(/[\\/]/).filter(Boolean),base=p=>parts_(p).pop()||'',shortPath=p=>p.length<=40?p:'…/'+parts_(p).slice(-2).join('/');
const range2=a=>{const v=a.map(x=>x[0]).sort(num);return v.length<2?v[0]??'–':`${v[0]} to ${v.at(-1)}`};
const posLink=(n,t)=>`<a class="act" href="#${to('positions',n)}">${esc(t||n)}</a>`;

// Folders of separate places whose positions aren't checked yet and that have nothing to look at there
const PLACE=['folder','count','copy','order','name','days','set','unreadable','stack-place'],calm=()=>spots()?F.filter(f=>state('positions',f)==='live'&&!f.retakes&&!findingsOf(f.name).some(x=>!x.fine&&PLACE.includes(x.rule))):[];
const findingsOf=n=>O?.findings[n]||[];
const allFindings=()=>O?F.flatMap(({name:n})=>findingsOf(n).map(x=>({...x,folder:n}))):[];
// One row per kind of finding, whatever the folder, so the same remark isn't repeated
const TITLE={stacks:'Z-stacks missing',count:'Unusual number of places',name:'Unusual image name',order:'Image taken out of order',copy:'The same scan twice',days:'Scanned on several days',
  objective:'Different objective',um:'Different pixel size',zoom:'Different scanner zoom',average:'Different line averaging',channels:'Different channels',width:'Different image size',slices:'Unusual number of slices',folder:'Image in the wrong folder','stack-place':'Z-stack away from the images',unreadable:'Files that can’t be read',other:'Files the app can’t use',set:'A folder may be missing',alike:'Condition written differently',settings:'Taken with other settings'};
// The list keeps what it had when the page was opened: what is settled stays in its place with an Undo, so
// the next button isn't suddenly under the pointer.
let OddAll=[];
function oddItems(){const now=allFindings(),key=x=>x.folder+'|'+x.id,by=new Map(now.map(x=>[key(x),x])),out=x=>!!x.file&&(S.settings.ignore?.[x.folder]||[]).includes(x.file),had=new Set(OddAll.map(key));
  OddAll=OddAll.map(x=>({...x,...by.get(key(x)),out:out(x),gone:!by.has(key(x))})).filter(x=>!x.gone||x.out).concat(now.filter(x=>!had.has(key(x))).map(x=>({...x,before:x.fine})));return OddAll}
const RANK=['unreadable','other','folder','copy','settings','count','set','alike'];
function kinds(fine,of=oddItems().filter(x=>!!x.before===!!fine)){const by={};
  of.forEach(x=>(by[x.rule]||=[]).push(x));
  return Object.entries(by).map(([k,l])=>{const x=l[0],[r,c]=/^(gain|laser)-/.test(k)?k.split('-'):[k],n=uniq(l.map(y=>y.folder)).length,i=RANK.indexOf(r);
    return {k,l,settled:l.every(y=>y.out||!!y.fine!==!!fine),title:`${c?`${cap(c)} ${r==='gain'?'detector gain':'laser power'} out of range`:TITLE[r]||'Unusual'}${n>1?` in ${n} folders`:''}`,rank:i<0?x.file||r==='order'?10:11:i}}).sort((a,b)=>a.rank-b.rank||b.l.length-a.l.length)}
const openKinds=()=>kinds(false,oddItems().filter(x=>!x.fine&&!x.out));   // as it is now, wherever the list shows it
const MANY=8;   // of one kind are shown; the rest open with a click
function kindText({l}){const x=l[0],ro=RO()||!S.config.output,rest=(a,f)=>a.length<=MANY+2?a.map(f).join(''):a.slice(0,MANY).map(f).join(''),more=(a,f,cls)=>a.length<=MANY+2?'':`<details class="small more" data-k="more-${esc(x.rule)}" ${openP('more-'+x.rule)?'open':''}><summary>${a.length-MANY} more</summary><div class="${cls}">${a.slice(MANY).map(f).join('')}</div></details>`;
  const out=y=>!y.file||ro||y.fine||l.length<2?'':y.out?` <span class="soft">Left out.</span> <button class="act" data-ignore="0" data-f="${esc(y.folder)}" data-id="${esc(y.file)}">Undo</button>`:` <button class="act" data-ignore="1" data-f="${esc(y.folder)}" data-id="${esc(y.file)}">Leave it out</button>`;
  if(l.length===1)return `<p>${esc(x.text)}</p><div class="wherel">${posLink(x.folder)}</div>`;
  if(l.every(y=>y.text===x.text&&!y.file)){const f=y=>posLink(y.folder);return `<p>${esc(x.text)}</p><div class="wherel">${rest(l,f)}</div>${more(l,f,'wherel')}`}
  const f=y=>`${posLink(y.folder)}<span>${esc(y.text)}${out(y)}</span>`;return `<div class="where">${rest(l,f)}</div>${more(l,f,'where')}`}
const items=l=>esc(JSON.stringify(l.filter(x=>!x.out).map(x=>({folder:x.folder,item:x.id}))));
function oddRow(k,fine){const x=k.l[0],ro=RO()||!S.config.output,one=k.l.length===1&&x.file,allOut=k.l.every(y=>y.out),done=k.settled;
  const acts=ro?'':done?`<span class="small soft">${allOut?'Left out':fine?'Unusual again':'Marked as fine'}</span>${allOut?one?`<button class="btn quiet little" data-ignore="0" data-f="${esc(x.folder)}" data-id="${esc(x.file)}">Undo</button>`:'':`<button class="btn quiet little" data-fine="${fine?1:0}" data-items="${items(k.l)}">Undo</button>`}`
    :fine?`<button class="btn quiet little" data-fine="0" data-items="${items(k.l)}">Show as unusual again</button>`:`${one?`<button class="btn quiet little" data-ignore="1" data-f="${esc(x.folder)}" data-id="${esc(x.file)}">Leave this scan out</button>`:''}<button class="btn quiet little" data-fine="1" data-items="${items(k.l)}" aria-label="It's fine: ${esc(k.title)}">It's fine</button>`;
  return `<div class="oddr${done?' done':''}" id="odd-${esc(k.k)}"><h3>${esc(k.title)}</h3><div>${kindText(k)}</div><div class="acts">${acts}</div></div>`}
function oddBox(){const open=kinds(),n=open.filter(k=>!k.settled).length,fine=kinds(true),here=new Set(OddAll.filter(x=>x.out).map(x=>x.folder+'|'+x.file)),left=Object.entries(S.settings.ignore||{}).flatMap(([n,a])=>O.names[n]?a.map(f=>[n,f]):[]).filter(x=>!here.has(x.join('|')));
  return `${open.length?`<section class="sec" id="odd"><h2 style="margin-bottom:12px">${n?plural(n,'unusual thing'):'Nothing unusual left'}</h2><div class="odd">${open.map(k=>oddRow(k)).join('')}</div></section>`:''}
  ${left.length?`<details class="small fined" data-k="leftout" ${left.length<4||openP('leftout')?'open':''}><summary>${plural(left.length,'scan')} left out</summary><div class="where">${left.map(([n,f])=>`${posLink(n)}<span>${esc(f)} ${RO()?'':`<button class="act" data-ignore="0" data-f="${esc(n)}" data-id="${esc(f)}">Use it again</button>`}</span>`).join('')}</div></details>`:''}
  ${fine.length?`<details class="small fined" id="fined" data-k="fined" ${openP('fined')?'open':''}><summary>${fine.length} marked as fine</summary><div class="odd">${fine.map(k=>oddRow(k,1)).join('')}</div></details>`:''}`}
// The findings of one folder, on step 2
function findingList(name){const a=findingsOf(name).filter(x=>!x.fine),ro=RO()||!S.config.output;
  return a.length?`<div class="part" style="margin-top:24px"><h3>Worth a look</h3><ul class="finds">${a.map(x=>`<li><span>${esc(x.text)}</span>${ro?'':`<span class="acts">${x.file?`<button class="btn quiet little" data-ignore="1" data-f="${esc(name)}" data-id="${esc(x.file)}">Leave this scan out</button>`:''}<button class="btn quiet little" data-fine="1" data-items="${items([{...x,folder:name}])}">It's fine</button></span>`}</li>`).join('')}</ul></div>`:''}

// 1. next (left) and settled (right). The path fields are always there, hidden until they are changed,
// because the folder pickers fill them in.
const dirOf=p=>p.replace(/[\\/]+$/,'').replace(/[\\/][^\\/]*$/,''),canBeside=()=>S.config.input&&!S.input_missing&&dirOf(S.config.input)!==dirOf(S.config.output)&&!F.some(f=>f.status!=='new');
const pathRow=(id,t,k,val,force)=>editing===id||force?`<div><dt><label for="${id}">${t}</label></dt><dd class="edit"><input id="${id}" value="${esc(val)}" placeholder="${id==='in'?'/Volumes/…/Experiment 1':'A separate folder for the results'}" spellcheck="false"><button class="btn quiet little" data-pick="${id}">Choose…</button>${id==='out'&&!force&&canBeside()?`<button class="act" data-beside style="flex-basis:100%;text-align:left">Put them next to the scans: ${esc(base(S.config.input))}_processed</button>`:''}</dd>${force?'':'<button class="act" data-edit="">Cancel</button>'}</div>`
  :`<div><dt>${t}</dt><dd class="p" title="${esc(val)}">${esc(shortPath(val||'–'))}<input id="${id}" type="hidden" value="${esc(val)}"></dd>${job.running?'':`<button class="act" data-edit="${id}" aria-label="Change the ${t.toLowerCase()} folder">Change</button>`}</div>`;
function pathWarnBox(){const w=pathWarn;if(w?.places)return `<div class="pwarn" role="alert"><p><b>${esc(base(w.input))} has scans in ${w.places.length} places.</b> Which ones do you want to open?</p><div class="places"><button class="pasto" data-place="all"><b>All of them together</b><span class="soft">${plural(w.total,'scan folder')}</span></button>${w.places.map((p,i)=>`<button class="pasto" data-place="${i}"><b>${esc(p.name||base(w.input)+' itself')}</b><span class="soft">${plural(p.folders,'scan folder')}</span></button>`).join('')}</div>${w.without?.length?`<p class="small soft">Only z-stacks or overviews, so nothing to count: ${esc(w.without.length>6?w.without.slice(0,6).join(', ')+` and ${w.without.length-6} more`:w.without.join(', '))}.</p>`:''}<div class="actions"><button class="text" data-pw="keep">Cancel</button></div></div>`;return w?`<div class="pwarn" role="alert"><p><span class="warn">This results folder holds ${esc(base(w.owner))}'s results.</span></p>
  <p class="small soft">Using it for ${esc(base(w.input))} mixes the two experiments in the plots and the summary, and folders with the same names (like A3_P1) would be replaced when you save them.</p>
  <div class="acts"><button class="btn" data-pw="new" data-tip="${esc(w.free)}">Use a new folder for ${esc(base(w.input))}</button><button class="btn quiet" data-pw="anyway">Use it anyway</button><button class="act" data-pw="cancel">Cancel</button></div></div>`:''}
let Recent={total:0,list:[]};   // other experiments used on this computer, from /api/recent
// The three latest on one line, whatever their number and names; the others are in the list behind "All"
const pastData=r=>esc(JSON.stringify({input:r.input,output:r.output})),pastName=r=>base(r.input||r.output);
function recents(){const a=Recent.list.filter(r=>r.state!=='away'&&r.state!=='gone').slice(0,3),twin=r=>[...a,S.config].filter(x=>pastName(x)===pastName(r)).length>1;
  return a.map(r=>`<button class="btn quiet little" data-recent="${pastData(r)}" ${job.running?'disabled':''} data-tip="${esc(`${r.input||'Results only'}\nResults: ${r.output||'none yet'}${r.saved?`\n${plural(r.saved,'folder')} saved`:''}`)}"><span>${esc(pastName(r))}</span>${twin(r)?`<small>${esc(base((r.output||r.input).split(/[\\/]/).slice(0,-1).join('/'))+'/'+base(r.output||r.input))}</small>`:''}</button>`).join('')+(Recent.total?`<button class="act" data-allrecent>All ${Recent.total+(S.config.input||S.config.output?1:0)}</button>`:'')}
// The history: every experiment used on this computer, the latest first. One line each: what it is, what is there, when
let Past=null,pastQ='';
async function openPast(){const g=$('#past');pastQ='';Past=null;drawPast();g.tabIndex=-1;g.showModal();g.focus();try{Past=(await api('/api/recent?all=1')).list}catch(e){g.close();return say(e.message)}drawPast()}
// when it was opened: the day and the time, so several on one day can be told apart
const when=t=>{if(!t)return 'Before';const d=new Date(t),n=Math.round((new Date().setHours(0,0,0,0)-new Date(t).setHours(0,0,0,0))/864e5),
  h=d.toLocaleTimeString([],{hour:'numeric',minute:'2-digit'});
  return n<1?`Today ${h}`:n===1?`Yesterday ${h}`:n<7?`${d.toLocaleDateString([],{weekday:'long'})} ${h}`:d.getFullYear()===new Date().getFullYear()?`${d.toLocaleDateString([],{month:'short',day:'numeric'})} ${h}`:d.toLocaleDateString([],{year:'numeric',month:'short',day:'numeric'})};
// a long path keeps its drive and its last two folders; the whole one is in the tip
const pastPath=p=>{if(p.length<=46)return p;const a=parts_(p),v=a[0]==='Volumes'&&a.length>4?`/Volumes/${a[1]}/`:'';return `${v||'…/'}${v?'…/':''}${a.slice(-2).join('/')}`};
// what is in each folder, as [text, mark]: mark is y (there), n (not here now) or x (a problem)
function pastState(r){const cap=s=>s.charAt(0).toUpperCase()+s.slice(1),miss=s=>[cap(s),/^drive /.test(s)?'n':'x'];
  const sc=!r.input?['None','n']:r.scans?miss(r.scans):[r.offloaded?'Offloaded':'Exists','y'];
  const re=!r.output?['None yet','n']:r.state==='gone'?['Folder gone','x']:r.results?(r.results==='nothing saved'?[r.chosen?'Settings only':'None saved','n']:miss(r.results))
    :[r.saved?`${r.saved}${r.total?` of ${r.total}`:''} saved`:r.chosen?'Settings only':'None saved',r.saved?'y':'n'];
  return {sc,re}}
function drawPast(){if(TIP.parentNode===$('#past'))hideTip();const g=$('#past'),w=pastQ.toLowerCase(),a=(Past||[]).filter(r=>!w||`${pastName(r)} ${r.input} ${r.output}`.toLowerCase().includes(w)),
    n=Past?Past.length:Recent.total+(S?.config?.input||S?.config?.output?1:0),fin=S?.platform==='Darwin'?'Finder':S?.platform==='Windows'?'Explorer':'the file browser',
    line=(k,[t,m],path,ok,more)=>`<div class="pl"><span class="pk">${k}</span><span class="ps ${m}"><i class="pm ${m}" aria-hidden="true"></i>${esc(t)}${more?` <small>${esc(more)}</small>`:''}</span>${!path?'<span></span>':ok
      ?`<button class="pp" data-show="${esc(path)}" data-tip="${esc(path)}\nClick to show it in ${fin}." aria-label="Show the ${k.toLowerCase()} folder in ${fin}: ${esc(path)}">${esc(pastPath(path))}</button>`
      :`<span class="pp" tabindex="0" data-tip="${esc(path)}">${esc(pastPath(path))}</span>`}</div>`;
  show(g,`<div class="pasth"><h2>Past scans</h2><button class="act" data-pastclose>Close</button></div>${n>8?`<input id="pastq" type="search" placeholder="Find by name or folder" value="${esc(pastQ)}" aria-label="Find in past scans" autocomplete="off" spellcheck="false">`:''}
  <div class="pastl">${!Past?`<p class="pastw small soft">${SPIN} Looking for the folders</p>`:!a.length?`<p class="pastw small soft">${w?'Nothing with that name.':'Nothing here yet.'}</p>`:a.map(r=>{
    const can=!r.open&&!r.removed&&r.state!=='away',{sc,re}=pastState(r),
      drives=[...new Set([r.scans,r.results].map(t=>/^drive (.+) not connected$/.exec(t||'')?.[1]).filter(Boolean))],
      why=r.state==='away'?(drives.length?`Connect ${drives.join(' and ')} to open it.`:'The scans and the results are not where they were.'):'';
    return `<div class="pastr${r.open?' now':r.removed?' gone':!can?' off':''}">
      <div class="pb"><div class="ph"><b class="pn"${why&&!r.open?` data-tip="${esc(why)}"`:''}>${esc(pastName(r))}</b>
      </div>
      ${line('Scans',sc,r.input,r.input&&!r.scans)}${line('Results',re,r.output,r.output&&!r.results&&r.state!=='gone',r.unsaved?`${r.unsaved} not saved yet`:'')}</div><span class="pd">${esc(when(r.opened))}</span><span class="po">${r.open?'Open now':can?`<button class="btn quiet" data-recent="${pastData(r)}" ${job.running?'disabled title="Wait until processing has finished to open another one."':''}>Open</button>`:''}</span>
      <span class="px">${r.open?'':`<button class="act" data-forget="${r.removed?0:1}" data-e="${pastData(r)}" aria-label="${r.removed?'Put back':'Take off the list'}: ${esc(pastName(r))}">${r.removed?'Undo':'Remove'}</button>`}</span></div>`}).join('')}</div>
  <p class="small soft pastf">${job.running?'Wait until processing has finished to open another one. ':''}Removing takes it off this list only. No files are deleted.</p>`)}
$('#past').addEventListener('click',async e=>{const g=$('#past'),b=e.target.closest('button');if(e.target===g||b&&'pastclose' in b.dataset)return g.close();if(!b||b.disabled)return;
  if(b.dataset.recent){const r=JSON.parse(b.dataset.recent);g.close();$('#in').value=r.input;$('#out').value=r.output;setPaths(true)}
  else if(b.dataset.show){try{await api('/api/reveal',{past:b.dataset.show})}catch(err){say(err.message)}}
  else if(b.dataset.forget){const r=JSON.parse(b.dataset.e),on=b.dataset.forget==='1';try{Recent=await api('/api/recent',{...r,removed:on});Past.find(x=>x.input===r.input&&x.output===r.output).removed=on;drawPast();draw()}catch(err){say(err.message)}}});
$('#past').addEventListener('input',e=>{if(e.target.id==='pastq'){pastQ=e.target.value;drawPast()}});
function ownAxes(){const o=Object.fromEntries(Object.keys(AX0).filter(k=>k in P).map(k=>[k,P[k]]));if(!Object.keys(o).length)return;setAxes(P.kind,o);Object.keys(o).forEach(k=>delete P[k]);try{localStorage.setItem('plot2',JSON.stringify(P))}catch(e){}}
// Nothing to show yet, or the folders are gone: only the two folders to choose
function startBox(){const c=S.config,rec=recents(),w=pathWarn,
  head=S.output_missing?`The results folder isn't there. <span>${esc(c.output)} was moved, renamed or is on a drive that isn't connected.</span>`:S.input_missing?`Scans not found. <span>${esc(c.input)} isn't there. Connect the drive, or choose the scan folder again.</span>`:S.scans_problem?`${esc(base(c.input))} can't be read. <span>${esc(S.scans_problem)}</span>`:S.offloaded?`${esc(base(c.input))} is offloaded. <span>${away()} are in the cloud and not on this computer. The app has to read them before it can count anything.</span>`:c.input?'No scans found. <span>This folder has no single-image .nd2 scans, in it or in its subfolders.</span>':'Which scans do you want to count?',
  lead=!c.input&&!w&&!opening?'<p class="lede">For Nikon confocal scans (.nd2) with a green channel, and red for dead cells if there is one. The app finds the stained colonies, counts them and measures their area, then compares your conditions in plots. The scans are only read, never changed.</p>':'',
  f=(id,t,hint,val,ph)=>`<div><label for="${id}">${t}</label><span class="small soft">${hint}</span><div class="in"><input id="${id}" value="${esc(val)}" placeholder="${ph}" spellcheck="false"><button class="btn ${id==='out'||S.output_missing||S.offloaded?'quiet':''}" data-pick="${id}">Choose…</button></div></div>`;
  return `<div class="bar"><span>Step 1</span></div><h1 class="say">${opening?`Opening ${esc(opening)} ${SPIN}`:head}</h1>${lead}${S.offloaded&&!S.output_missing&&!w&&!opening?`<div class="actions"><button class="btn" data-download>Download them</button></div>`:''}${S.output_missing&&!w&&!opening?`<div class="actions"><button class="btn" data-pick="out">Choose it again…</button><button class="btn quiet" data-fresh>Start a new one there</button></div><p class="small soft">Nothing is written until you choose. If the folder is on a drive, connect it and this page continues by itself.</p>`:''}<div class="start">
  ${f('in','Scans','The folder of the whole experiment, with one subfolder of scans per position (for example A3_P1), or one such subfolder.',w?w.input:c.input,'/Volumes/…/Experiment 1')}
  ${f('out','Results','A separate folder, next to the scans unless you choose another. It gets one subfolder per scan folder.',w?w.output:c.output,'Filled in when you choose the scans, for example /Volumes/…/Experiment 1_processed')}
  ${pathWarnBox()}${rec?`<div><span class="small soft">Or go on with</span><div class="recent2" style="margin-top:8px">${rec}</div></div>`:''}</div>`}
function nextBox(){
  const c=S.config,done=F.filter(f=>f.status==='done'),todo=F.filter(f=>f.status!=='done'),all=todo.length===F.length,n=F.length,open=O?openKinds().length:0,ims=F.reduce((a,f)=>a+f.n,0),rt=F.reduce((a,f)=>a+f.retakes,0),
    fail=F.filter(f=>job.errors?.[f.name]).length,lay=F.filter(f=>f.layout_warnings.length).length,out=old().length,w=pathWarn,ro=RO();
  const ready=!ro&&!opening&&!job.running&&c.output&&!todo.length&&!needRange()&&!fail&&!job.problem;
  const say=opening?`Opening ${SPIN}`:ro?`Results only: ${plural(n,'folder')}.`:job.running?`Processing ${job.total>1?`folder ${Math.min(job.total,job.total-(job.queue?.length||0))} of ${job.total}`:esc(job.current||'')} ${SPIN}`:!c.output?'Next: choose a folder for the results.':!canProcess()?'These scans can be looked at but not processed.':needRange()?'Next: choose the brightness range.'
    :!todo.length?n===1?'The folder is processed.':fail?`${n-fail} of ${n} folders are processed.`:`All ${n} folders are processed.`:out===todo.length?`Next: process ${out===1?esc(old()[0].name):`${out===n?'all ':''}${out} folders`} again.`:all?n===1?`Next: process ${esc(F[0].name)}.`:`Next: process all ${n} folders.`:`${done.length} of ${n} folders are processed.`;
  const what=ro?`${!c.input?'No scan folder is chosen':S.offloaded?`The scans are offloaded: ${away()} in the cloud, not on this computer`:S.scans_problem?'The scans can\'t be read':`The scans at ${esc(c.input)} aren't there`}, so you can look at the results, images and plots, but not process, adjust, check or save.`
    :`${plural(n,'folder')}, ${plural(ims,'image')}${rt?` (${plural(rt,'retake')})`:''}${green()?'. There is no red, so stained area and colonies are measured, not live and dead':' in green and red'}.${canProcess()?'':' They have no green channel, and that is the one that is counted.'}${out?' '+whyOld(old()):''}`;
  const jobs=`<div class="going"><div class="actions"><a class="btn quiet" href="#positions">Check positions meanwhile</a>${job.queue?.length?'<button class="act" data-cancel>Stop after this folder</button>':''}</div><div class="prog"><div class="line" role="progressbar" aria-label="${esc(job.current||'')}" aria-valuemin="0" aria-valuemax="${job.steps||1}" aria-valuenow="${job.step||0}"><i style="width:${job.steps?100*job.step/job.steps:0}%"></i></div><p class="small soft" style="margin:0">${job.current?`${esc(job.current)}: ${esc(job.message||'')}`:'Starting'}</p></div></div>`;
  const go=ro||!c.output||!canProcess()||needRange()&&!done.length?'':job.running?jobs
    :picking?`<div class="actions"><button class="btn" id="go" data-run="sel" ${sel.size?'':'disabled'}>Process ${sel.size?plural(sel.size,'folder'):'the ticked folders'}</button><button class="act" data-picking="0">Cancel</button><label class="small soft"><input type="checkbox" id="all" ${sel.size===n?'checked':''}> All folders</label></div>`
    :`<div class="actions">${todo.length&&!needRange()?`<button class="btn" id="go" data-run="new">Process ${all?n===1?esc(F[0].name):`all ${n} folders`:todo.length===1?esc(todo[0].name):`the ${todo.length} folders left`}${out===todo.length?' again':''}</button>`:''}${done.length?`<a class="btn ${todo.length?'quiet':''}" href="#positions">${todo.length?'Check positions':'Next: check positions'}</a>`:''}${needRange()||n===1&&!done.length?'':`<button class="act" data-picking="1">${all&&!out?'Process only some':todo.length?'Process some again':'Process again'}</button>`}</div>`;
  const stacks=F.filter(f=>f.stacks_missing?.length).length,cloud=S.offloaded&&!job.running&&!opening?`<div class="actions"><button class="btn quiet" data-download>Download the scans</button><span class="small soft">${ro?'Needed only to process or check again.':`${away()} are offloaded. Processing a folder downloads its own.`}</span></div>`:ro&&S.scans_problem?`<p class="small soft">${esc(S.scans_problem)}</p>`:'';
  return `<div class="bar"><span>Step 1</span></div><section class="top"><div><h1 class="say"><span>${esc(opening||base(ro?c.output:c.input))}</span>${ready?`<em class="ok">${say}</em>`:say}</h1><p class="sum">${what}</p>
    ${open?`<a class="act flag" href="#odd">${icon('odd')}${plural(open,'thing looks','things look')} unusual</a>`:fail||lay||ro||!O?'':allFindings().length?`<p class="flag soft">${icon('done')}<span>Nothing new looks unusual. <a class="act" href="#odd">${plural(kinds(false,oddItems()).length,'thing')} marked as fine${OddAll.some(x=>x.out)?' or left out':''}</a></span></p>`:`<p class="flag soft">${icon('done')}Nothing looks unusual.</p>`}
    ${job.problem&&!job.running?`<p class="flag warn">${icon('fix')}Processing stopped. ${esc(job.problem)}</p>`:''}${fail||lay?`<p class="flag warn">${icon('fix')}${[fail&&`${plural(fail,'folder')} failed`,lay&&`${plural(lay,'folder has','folders have')} a layout problem`].filter(Boolean).join(', ')}. Marked below.</p>`:''}${go}
    ${cloud}${!ro&&!job.running&&stacks?`<div class="actions"><button class="btn quiet" data-stacks="*">Add up z-stacks in ${plural(stacks,'folder')}</button><span class="small soft">Processed before z-stacks were included. Counts and checks stay as they are.</span></div>`:''}</div>
  <div><dl class="set">${Recent.total?`<div><dt>Past scans</dt><dd class="recent2" style="grid-column:2/-1">${recents()}</dd></div>`:''}${pathRow('in','Scans','input',w?w.input:c.input||'',!c.input)}${pathRow('out','Results','output',w?w.output:c.output||'',!c.output)}
    ${O&&!ro?`<div><dt><label for="layout">Layout</label></dt><dd style="grid-column:2/-1"><select id="layout" ${job.running||!c.output?'disabled':''}>${[['tube','4 around each tube cut, turned'],['spots','Separate spots, not turned']].map(([v,t])=>`<option value="${v===O.detected?'auto':v}" ${(O.chosen==='auto'?O.detected:O.chosen)===v?'selected':''}>${t}${v===O.detected?' (detected)':''}</option>`).join('')}</select></dd></div>`:''}
    ${needRange()?'':`<div><dt>Brightness</dt><dd>${cap(rangeText())}</dd>${!canRange()||Ropen?'':'<button class="act" data-rangeopen aria-label="Change the brightness, what counts and the smallest colony">Change</button>'}</div><div><dt>Counting</dt><dd style="grid-column:2/-1">${countText()}</dd></div>`}</dl>
    </div></section>${pathWarnBox()}`}

// 2. the brightness window, the same for every experiment: the numbers, what they do to four images, and
// what that means for all of them. Scans without red: one range, suggested from the images, which has to be
// chosen once; everything above black counts. Scans with red: the lab's ranges for green and red are the
// standard, and the threshold is picked on each image as shown. Nothing is used until it is chosen.
// Only the answer to the newest question is used: an older one can arrive later. R0 is what the window
// opened with, to show what a change does and to go back to.
let Rone=null,Rnow=null,Rlook=0;   // the example shown alone, the numbers its picture has already
let Rseq=0,R0=null,Rahead=null,Rfar='';   // Rfar: how far the first reading is, shown where the images will be
const rWait=()=>R?.error&&!R0?"Couldn't read the images":SPIN+(R||R0?'Loading the image':Rfar||'Loading the image');
async function rangeFar(n){if(n!==Rseq||!Rbusy||R)return;
  try{const r=await api('/api/range/progress');if(n===Rseq&&Rbusy&&!R&&r.total){Rfar=`${r.doing} image ${Math.min(r.done+1,r.total)} of ${r.total}`;document.querySelectorAll('.choose .wait>span,.choose .far').forEach(x=>x.innerHTML=SPIN+Rfar)}}catch(e){}
  setTimeout(rangeFar,700,n)}
const canRange=()=>!!O&&!!S.config.output&&!RO()&&canProcess()&&!job.running;
const smallText=()=>S.settings.min_size>1?`colonies of ${S.settings.min_size} px or more`:'every colony';
const rangeText=()=>{const d=S.settings.display;return `${green()?d.FITC.join(' to '):`green ${d.FITC.join(' to ')}, red ${d.TRITC.join(' to ')}`}, ${smallText()}`};
const countText=()=>{const s=S.settings,g=s.count_from.FITC,x=s.count_from.TRITC;return !fixedCut()?"Fiji's method, for each image":green()||g===x?`From ${g}% of full${green()?' green':', green and red'}`:`From ${g}% of full green, ${x}% of full red`};
const RIN={rcf:'cf',rcf2:'rcf',rlo:'lo',rhi:'hi',rlo2:'rlo',rhi2:'rhi',rmin:'min'},isRin=t=>t.id in RIN;   // the fields, and what the app calls them
let Rtyped=null,Rseen=null,Rlooking=false;   // what is in the fields, if it was changed; what the pictures show of it; whether they are loading
const form=()=>({...asked(R),...Rtyped}),filled=v=>Object.entries(v).every(([k,x])=>x!==''&&(/cf$|how/.test(k)||Number.isInteger(+x)&&+x>=0))&&+v.lo<+v.hi&&!(+v.rlo>=+v.rhi)&&[v.cf,v.rcf??0].every(x=>x>=0&&x<100);
const asked=(r,of='')=>({lo:r[of?'suggested':'range'][0],hi:r[of?'suggested':'range'][1],cf:r[of+'level'],...(r.red?{rlo:r[of+'red'][0],rhi:r[of+'red'][1],rcf:r[of+'redlevel']}:{}),min:r[of+'smallest'],how:r[of+'how']});
const sameAs=(a,b)=>Object.keys(a).every(k=>String(a[k])===String(b[k])||/cf$/.test(k)&&a.how==='image'&&b.how==='image');
async function loadRange(v){const n=++Rseq;Rbusy=true;Rfar='';if(!R)setTimeout(rangeFar,700,n);if(route()[0]==='folders'&&$('.choose'))draw();
  try{const r=await api('/api/range'+(v?'?'+new URLSearchParams(v):''));if(n!==Rseq)return;R=r;R0||=r;Rnow=null;Rlook++}
  catch(e){if(n!==Rseq)return;Rnow=null;Rlook++;if(R&&!R.error)say(e.message,6000);else R={error:e.message}}
  Rbusy=false;if(route()[0]==='folders')draw()}
// Reading all images takes a few seconds the first time. While step 1 is open and nothing is being processed
// that is done ahead, with the four examples, so the window opens complete. Only once something is processed:
// before that the reading would be in the way of the processing.
function readAhead(){clearTimeout(Rahead);if(!R&&!Rbusy&&canRange()&&F.some(f=>f.status==='done'))Rahead=setTimeout(async()=>{if(R||Rbusy||!canRange()||document.hidden||route()[0]!=='folders')return;
  await loadRange();if(R&&!R.error&&!Ropen)R.examples.forEach(x=>[0,1].forEach(c=>{new Image().src=exImg(x,c)}))},1200)}
async function openRange(){if(R?.error)R=null;Ropen=true;
  if(route()[0]!=='folders'){const there=new Promise(ok=>addEventListener('hashchange',ok,{once:true}));location.hash='folders';await there}
  draw();$('#rlo')?.focus()}
const closeRange=()=>{Rone=Rnow=Rtyped=null;clearTimeout(Rtimer);Z={s:1,x:0,y:0};Rlook++;Rseq++;Rbusy=false;Ropen=false;R=R0};
const exImg=(x,c,r=R,big)=>'/api/range/image?'+new URLSearchParams({folder:x.folder,file:x.file,...asked(r),counted:c,...(big?{big:1}:{}),v:3,for:exp_+S.settings.threshold_on});
const exNum=x=>green()?x.stained.toFixed(2)+'%':x.dead==null?'–':x.dead.toFixed(1)+'%';   // the number that counts: how much is stained, or how much of that is dead
function rangeBox(){const s=S.settings,one=green(),must=needRange();
  if(!canRange()||!must&&!Ropen)return '';
  if(!R&&!Rbusy)setTimeout(()=>{if(!R&&!Rbusy)loadRange()});
  const r=R&&!R.error?R:R0&&!R0.error?R0:null,pr=r&&(Rnow||r),v=r||{range:s.display.FITC,red:one?null:s.display.TRITC,smallest:s.min_size,level:s.count_from.FITC,redlevel:s.count_from.TRITC,how:fixedCut()?'fixed':'image',n:O.counts.images,examples:['Dimmest','Most background','Typical','Brightest'].map(what=>({what}))};
  const t={...asked(v),...Rtyped},set=t.how==='fixed',raw=!set&&s.threshold_on==='raw',same=!r||sameAs(t,asked(r,'suggested_')),by={};r?.hazy.forEach(x=>(by[x.folder]||=[]).push(x.file));
  const inp=(id,x,more='')=>`<input id="${id}" type="number" min="0" value="${x}" ${more}>`,ex=[0,2,3,1].filter(i=>v.examples[i]);
  // one color: black to full as a bar, with the place from where it counts, and the three numbers
  const color=(k,name,what,c,lo,hi,p,spread)=>{const at=Math.max(0,Math.min(99,+p||0)),[a,m,b]=spread||[0,0,0];return `<fieldset class="rcol"><legend>${name} <span class="soft">(${what})</span></legend>
    <div class="ramp" style="--c:${c}"><span class="b"></span>${set?`<span class="not" style="width:${at}%"></span><span class="mk" style="left:${at}%"></span><span class="tx" style="left:${Math.max(16,Math.min(84,at))}%">counts from here</span>`
      :spread&&!raw?`<span class="by" style="left:${a}%;width:${Math.max(1,b-a)}%"></span><span class="tx" style="left:${Math.max(22,Math.min(78,(a+b)/2))}%">Fiji counts from here</span>`:''}<input type="range" id="rcfs${k}" min="0" max="99" value="${set?at:m}" tabindex="-1" aria-label="${name} counts from, % of full"></div>
    <div class="three"><label>Black${inp('rlo'+k,lo)}</label><label>${term('Counts from','In % of the way from black to full. Pixels brighter than that count. 0 counts everything above black.\nDrag on the bar, or type.')}${inp('rcf'+k,set?p:'',`max="99" placeholder="auto" aria-label="${name} counts from, % of full"`)}</label><label>Full${inp('rhi'+k,hi)}</label></div>
    <p class="eq">${set?`${at}% of full is ${Math.round(cutAt([+lo,+hi],at))} of 4095 in the scan.`:raw?'Picked on the raw image, so brightness only changes the look.':spread?`From ${a} to ${b}% of full, by image.`:'&nbsp;'}</p></fieldset>`};
  const was=(k,u,d)=>{const o=R0?.[k];return o!=null&&r[k]!=null&&o.toFixed(d)!==r[k].toFixed(d)?` <span class="soft">was ${o.toFixed(d)}${u}</span>`:''},med=(k,d)=>r?(r[k]==null?'–':r[k].toFixed(d)+'%')+was(k,'%',d):'';
  const fact=(t,x,cls='')=>`<div><dt>${t}</dt><dd class="${cls}">${r?x:'–'}</dd></div>`,none_=r?.emptied?plural(r.emptied,'image'):'no image',many=r&&r.emptied>r.n/10?'live':'';
  return `<section class="choose ${Rbusy?'busy':''}" aria-labelledby="range-h" aria-busy="${Rbusy}"><div><h2 id="range-h">Brightness and counting</h2><p class="small soft" style="margin:0">The same for all ${v.n} images, so they can be compared.</p>
    <form id="rform"><div class="rhow"><span class="l" id="rhow-l">What counts</span><div class="seg" role="group" aria-labelledby="rhow-l">${[['image',"Fiji's method"],['fixed','A set level']].map(([x,n])=>`<button type="button" data-how="${x}" aria-pressed="${x===t.how}">${n}</button>`).join('')}</div><p class="eq">${set?'The same share of full in every image.':`Fiji picks the level for each image (${term('how','Its “Default” method looks for the level that best separates bright from dark in the image as shown. The lab’s old Fiji script does the same.')}).`}</p></div>
    ${color('','Green',one?'stained':'all stained','#0f0',t.lo,t.hi,t.cf,r?.spread)}${one?'':color('2','Red','dead','#f00',t.rlo,t.rhi,t.rcf,r?.redspread)}
    <div class="row"><label for="rmin">Smallest colony, px</label>${inp('rmin',t.min,'aria-describedby="rmin-t"')}<span id="rmin-t">Leaves out smaller specks.</span></div></form>
    <dl class="notes">${one?fact('Median stained area',med('stained',2)):fact('Median dead share',med('dead',1))+fact('Median stained area',med('stained',2))}
    ${fact('Nothing counted',none_,many)}${fact(term('Background counted','Images whose empty part is brighter than the level from where green counts, so part of it counts as stained.'),r?.hazy.length?`<details class="which"><summary>${plural(r.hazy.length,'image')}</summary><div>${Object.entries(by).map(([n,c])=>`${esc(n)} (${c.map(x=>posLink(n,x)).join(', ')})`).join(', ')}.</div></details>`:'no image')}</dl></div>
    <div class="exwrap"><p class="small soft key"><span><i style="background:#fff;box-shadow:0 0 0 1px var(--edge)"></i>${one?'counts':'live'}</span>${one?'':'<span><i style="background:#f0f"></i>dead</span>'}<span><i style="background:rgb(88 108 142)"></i>can be seen, but doesn't count</span></p>
    <div class="exs ${Rone==null?'':'alone'}">${ex.map(i=>{const x=v.examples[i],im=c=>`<span class="pic"><span class="wait"><span>${rWait()}</span></span>${r?`<img src="${esc(exImg(x,c,pr))}" alt="" decoding="sync">`:'<img alt="">'}</span>`;return `<button class="ex" data-ex="${i}" ${r?'':'disabled'} aria-label="${esc(x.what)}: ${esc(x.folder)}, ${esc(x.file)}. Show large"><span class="heads"><span>Image</span><span>Counted${one?' as stained':''}</span></span><span class="imgs">${im(0)}${im(1)}</span><span class="cap"><b>${esc(x.what)}</b><span class="num">${r?`${exNum(x)} ${one?'stained':'dead'}`:'&nbsp;'}</span></span><small class="two-ends"><span>${r?`${esc(x.folder)}, ${esc(x.file)}`:'&nbsp;'}</span>${r?wasOf(x):''}</small></button>`}).join('')}${Rone==null?'':oneExample(v,pr)}</div></div>
    <div class="cfoot"><button class="btn" type="button" data-rangeuse ${r&&!Rbusy&&filled(t)?'':'disabled'}>Use for all images</button><button type="button" class="act" data-rangesug ${same?'disabled':''}>Back to ${one?'suggested':'standard'}</button>
    <span class="small soft cmsg">${R?.error?`<span class="warn">${esc(R.error)}</span> <button class="act" data-rangeretry>Try again</button>`:!r?`<span class="st live far">${SPIN}${Rfar||`Reading ${plural(v.n,'image')}`}</span>`:r&&!filled(t)?'<span class="warn">Use whole numbers, with black lower than full.</span>':Rbusy?`<span class="st live">${SPIN}Updating</span>`:!must&&F.some(x=>x.status==='done')?'After a change, the folders need processing again.':''}</span>
    ${must?'':'<button type="button" class="act" data-rangecancel>Close without changing</button>'}</div></section>`}
const wasOf=x=>{const o=R0?.examples?.find(y=>y.folder===x.folder&&y.file===x.file);return o&&exNum(o)!==exNum(x)?`<span class="num">was ${exNum(o)}</span>`:''};
main.addEventListener('error',e=>{if(e.target.matches?.('.ex img[src],.exone img[src]'))e.target.previousElementSibling.textContent="Couldn't load the image"},true);
// One example in place of the four, so a change of the numbers can be seen in it. The four stay where they
// are, unseen, so the box keeps its size. Both images zoom and move together, as on step 3.
function oneExample(v,r){const i=Math.min(Rone,v.examples.length-1),x=v.examples[i];
  const im=(c,t)=>`<div><span class="soft">${t}</span><div class="pic view"><span class="wait"><span>${rWait()}</span></span>${r?`<img src="${esc(exImg(x,c,r,1))}" alt="${t}, ${esc(x.what)}" draggable="false" decoding="sync">`:'<img alt="">'}</div></div>`;
  return `<div class="exone"><div class="two-ends"><nav class="seg" aria-label="Example">${[0,2,3,1].filter(k=>v.examples[k]).map(k=>`<button type="button" data-ex="${k}" aria-pressed="${k===i}">${esc(v.examples[k].what)}</button>`).join('')}</nav><button type="button" class="act" data-exall>All four</button></div>
    <div class="imgs">${im(0,'Image')}${im(1,'Counted'+(green()?' as stained':''))}</div>
    <div class="cap"><span>${r?`${esc(x.folder)}, ${esc(x.file)}`:'&nbsp;'}</span><b class="num">${r?`${exNum(x)} ${green()?'stained':'dead'}`:'&nbsp;'}</b></div><small class="two-ends"><span class="zinfo" data-hint="Scroll to zoom, drag to move">${zoomed()||'Scroll to zoom, drag to move'}</span>${r?wasOf(x):''}</small></div>`}
addEventListener('keydown',e=>{if(e.key==='Escape'&&Rone!=null&&route()[0]==='folders'&&$('.exone')&&!tipOn){e.preventDefault();e.stopImmediatePropagation();allFour()}},true);
function allFour(){const i=Rone;Rone=null;Z={s:1,x:0,y:0};draw();$(`[data-ex="${i}"]`)?.focus({preventScroll:true})}
// The pictures on screen follow the numbers at once; the counts of all images follow a moment later
async function lookNow(v){const n=++Rlook,r=R;if(!r||r.error||!filled(v))return;
  const t={...r,range:[+v.lo,+v.hi],red:r.red&&[+v.rlo,+v.rhi],smallest:+v.min,how:v.how,level:+v.cf,redlevel:+v.rcf},x=Rone==null?r.examples:[r.examples[Rone]];
  const ok=await Promise.all(x.flatMap(y=>[0,1].map(c=>new Promise(f=>{const i=new Image();i.onload=()=>f(true);i.onerror=()=>f(false);i.src=exImg(y,c,t,Rone!=null)}))));
  if(n===Rlook&&Ropen_()&&ok.every(Boolean)){Rnow=t;draw()}}
// While a level is dragged the pictures follow as fast as they load: the next one is asked for when the last is there
async function follow(){if(Rlooking)return;Rlooking=true;try{while(Rtyped&&Rtyped!==Rseen){Rseen=Rtyped;await lookNow(Rseen)}}finally{Rlooking=false}}
function change(o){if(!R||R.error)return;Rtyped={...form(),...o};draw();follow();clearTimeout(Rtimer);Rtimer=setTimeout(()=>{if(Rtyped&&filled(Rtyped)&&Ropen_())loadRange(Rtyped)},600)}
const Ropen_=()=>route()[0]==='folders'&&!!$('.choose');

// 3. the folders as the experiment: conditions down, days across, replicates as lines
const runOf=a=>{const p=a[0].replace(/\d+$/,''),n=a.map(x=>x.startsWith(p)?+(x.slice(p.length)||NaN):NaN);return a.length>2&&n.every((v,i)=>!isNaN(v)&&(!i||v===n[i-1]+1))?`${a[0]} to ${a.at(-1)}`:a.length>6?`${a.slice(0,5).join(', ')} … ${a.at(-1)}`:a.join(', ')};
const ROLE={ignore:'nothing',both:'condition and sample',replicate:'sample'};
// What the plots make of the folders: positions on one sample are averaged, so the samples are what counts
function countOf(a){const u=k=>new Set(a.map(k)).size,c=u(f=>f.condition),d=u(f=>f.day),s=u(f=>[f.condition,f.day,f.sample].join('|'));
  return [c>1&&plural(c,'condition'),d>1&&plural(d,'day'),plural(s,'sample'),a.length>s&&plural(a.length,'position')].filter(Boolean).join(', ')}
// For names that can't tell: the same four things typed in, folder by folder
const LF=[['condition','Condition'],['sample','Sample'],['day','Day'],['position','Position']];let LB=null;
function openLabels(){const hide=new Set(FG().hide||[]);LB=F.map(f=>({name:f.name,on:!hide.has(f.name),was:O.named[f.name],...Object.fromEntries(LF.map(([k])=>[k,f[k]||'']))}));drawLabels();$('#labels').showModal()}
const typed=r=>LF.some(([k])=>r[k].trim()!==r.was[k]);
function drawLabels(){const use=LB.filter(r=>r.on);
  show($('#labels'),`<div class="pasth"><h2 id="labels-t">What each folder is</h2></div><p class="small soft" style="margin:0">Filled in from the names. Correct what is wrong: it decides how the plots group the folders. Nothing is processed again.</p>
  <div class="pastl"><table><thead><tr><th scope="col">Folder</th>${LF.map(([,t])=>`<th scope="col">${t}</th>`).join('')}<th scope="col">In plots</th><td></td></tr></thead><tbody>${LB.map((r,i)=>`<tr class="${r.on?'':'off'}"><th scope="row">${esc(r.name)}</th>${LF.map(([k,t])=>`<td><input data-l="${k}" data-i="${i}" value="${esc(r[k])}" class="${r[k].trim()!==r.was[k]?'own':''}" aria-label="${t} of ${esc(r.name)}" spellcheck="false" autocomplete="off"></td>`).join('')}<td><input type="checkbox" data-l="on" data-i="${i}" ${r.on?'checked':''} aria-label="${esc(r.name)} in the plots"></td><td><button class="act" data-lback="${i}" ${typed(r)?'':'disabled'} aria-label="Back to what the name of ${esc(r.name)} says">Undo</button></td></tr>`).join('')}</tbody></table></div>
  <div class="lfoot"><button class="btn" data-luse>Use these</button><button class="act" data-lclose>Close without changing</button><span class="small soft" aria-live="polite">${use.length?countOf(use.map(r=>Object.fromEntries(LF.map(([k])=>[k,r[k].trim()])))):'No folder'} in the plots. Positions on the same sample are averaged and count as one.</span></div>`)}
$('#labels').addEventListener('input',e=>{const d=e.target.dataset;if(!d.l)return;LB[+d.i][d.l]=d.l==='on'?e.target.checked:e.target.value;drawLabels()});
// Down a column with Enter, and a column copied from a spreadsheet fills the cells below
$('#labels').addEventListener('keydown',e=>{const d=e.target.dataset;if(e.key!=='Enter'||!d.l||d.l==='on')return;e.preventDefault();const n=$(`#labels input[data-l="${d.l}"][data-i="${+d.i+(e.shiftKey?-1:1)}"]`);(n||$('#labels [data-luse]')).focus();n?.select()});
$('#labels').addEventListener('paste',e=>{const d=e.target.dataset,t=e.clipboardData.getData('text').replace(/\r/g,'').replace(/\n$/,'');if(!d.l||d.l==='on'||!/[\n\t]/.test(t))return;e.preventDefault();
  const c=LF.findIndex(([k])=>k===d.l);t.split('\n').forEach((row,y)=>row.split('\t').forEach((v,x)=>{const r=LB[+d.i+y],k=LF[c+x]?.[0];if(r&&k)r[k]=v.trim()}));drawLabels();$('#labels').querySelectorAll('input[data-l]:not([type=checkbox])').forEach(n=>n.value=LB[+n.dataset.i][n.dataset.l])});
$('#labels').addEventListener('click',async e=>{const g=$('#labels'),b=e.target.closest('button');if(!b)return;const d=b.dataset;
  if('lclose' in d)g.close();
  else if(d.lback){const r=LB[+d.lback];LF.forEach(([k])=>{r[k]=r.was[k];$(`#labels input[data-l="${k}"][data-i="${d.lback}"]`).value=r[k]});drawLabels()}
  else if('luse' in d){b.disabled=true;try{const hide=LB.filter(r=>!r.on).map(r=>r.name);
    await setup({labels:Object.fromEntries(LB.filter(typed).map(r=>[r.name,Object.fromEntries(LF.map(([k])=>[k,r[k]]))]))});
    if(hide.join('|')!==LB.map(r=>r.name).filter(n=>(FG().hide||[]).includes(n)).join('|'))await saveFG({...structuredClone(FG()),hide});
    g.close()}catch(err){say(err.message,6000)}finally{b.disabled=false}}});
function namesRead(){if(!O)return '';
  const off=RO()||!S.config.output||job.running,all=k=>uniq(F.map(f=>f[k]).filter(Boolean)).sort(num);
  const own=F.filter(f=>S.settings.labels?.[f.name]).length,more=`<span class="soft">${countOf(F)}${own?`, ${own===1?'one folder':`${own} folders`} set by hand`:''}</span>${off?'':'<button class="act" data-labels aria-label="Change condition, sample, day and position of single folders">Change</button>'}`;
  if(!O.parts.length)return `<div class="reads"><span class="soft">Read from the names:</span>${['condition','sample','position'].filter(k=>all(k).length).map(k=>`<span>${esc(runOf(all(k)))} <span class="soft">= ${ROLE[k]||k}</span></span>`).join('')}${more}</div>`;
  const twice=uniq(O.parts.map(p=>p.role)).find(r=>!['ignore','both'].includes(r)&&O.parts.filter(p=>p.role===r).length>1),size={};F.forEach(f=>(size[f.group]||=new Set).add(f.sample||f.name));
  const single=F.length>2&&Object.keys(size).length>1&&Object.values(size).every(x=>x.size===1);
  return `<div class="reads"><span class="soft">Read from the names:</span>${O.parts.map(p=>`<label>${esc(runOf(p.values))} <span class="soft">=</span> <select data-part="${esc(p.key)}" ${off?'disabled':''} aria-label="What ${esc(runOf(p.values))} means">${[...(/^([*#]|date$)/.test(p.key)?[]:['both']),'condition','day','replicate','position','ignore'].sort((a,b)=>(b==='condition')-(a==='condition')).map(r=>`<option value="${r}" ${r===p.role?'selected':''}>${ROLE[r]||r}</option>`).join('')}</select></label>`).join('')}${twice?`<span class="soft">(read together as one ${twice})</span>`:''}${single?`<span class="live">Every group has only one sample, so the plots have no error bars or p-values.</span>`:''}${more}</div>`}
// In a table with many days the place already says the condition and the day: only the rest of the name is shown
const restOf=f=>{const role=Object.fromEntries((O?.parts||[]).map(p=>[p.key,p.role]));let n=0,w=0;
  const t=f.name.split(/[_\-\s]+/).filter(Boolean).filter(x=>{const m=x.match(/^([A-Za-z]*)(\d+)$/),k=!m?++w===1?'*':'*'+w:m[1]||(x.length===6||x.length===8?'date':++n===1?'#':'#'+n);return ['replicate','position','both'].includes(role[k])});return t.join('_')||f.name};
let short_=()=>'';
const retake=t=>{const m=t.match(/: (.+) -> using (.+)$/);return m?`Same spot: ${m[1]}. The newest, ${m[2]}, is used.`:t};
const none=()=>!job.running&&F.every(f=>f.status==='new'&&!job.errors?.[f.name]);   // nothing processed yet: say it once, not on every line
const heads=()=>`<span>Images</span>${none()?'':F.some(f=>f.status!=='new')?green()?'<span>Stained</span><span>Colonies</span>':'<span>Green</span><span>Red</span>':'<span></span><span></span>'}`;
function line(f,odd){const busy=job.current===f.name,wait=(job.queue||[]).includes(f.name),err=!busy&&!wait&&job.errors?.[f.name],o=odd[f.name],n=(v,d)=>v==null?'–':v.toFixed(d),fresh=none();
  const v=f.status==='done'&&!busy&&!wait&&!err?green()?`<span>${f.stained==null?'–':f.stained.toFixed(2)+'%'}</span><span>${n(f.green,1)}</span>`:`<span>${n(f.green,1)}</span><span>${n(f.red,1)}</span>`
    :`<span class="wide">${busy?`<span class="st live">${SPIN}Processing${job.steps?` ${job.step}/${job.steps}`:''}</span>`:wait?'<span class="soft">Waiting</span>':err?`<span class="st warn">${icon('fix')}Failed</span>`:f.status==='outdated'?`<span class="st warn">${icon('fix')}${term('Process again',whyOld([f]))}</span>`:'<span class="soft">Not processed</span>'}</span>`;
  return `<div class="ln${fresh?' fresh':''}"><span class="nm">${picking?`<label><input type="checkbox" id="t-${esc(f.name)}" data-sel="${esc(f.name)}" ${sel.has(f.name)?'checked':''}><span title="${esc(f.name)}">${esc(short_(f)||f.name)}</span></label>`:`<a href="#${to('positions',f.name)}" aria-label="${esc(f.name)}" data-tip="${esc(f.name)}${f.finished?`\nProcessed ${esc(day(f.finished))}`:''}">${esc(short_(f)||f.name)}</a>`}${o?`<a href="#odd" data-tip="${esc(uniq(o).join('. '))}" aria-label="${esc(f.name)}: ${esc(uniq(o).join('. '))}">${icon('odd')}</a>`:''}${f.retakes?`<small class="rt">${term(plural(f.retakes,'retake'),f.retake_notes.map(retake).join('\n'))}</small>`:''}</span><span>${f.used}</span>${fresh?'':v}</div>
  ${err?`<p class="lnote warn"><span>${esc(err)}</span></p>`:''}${f.layout_warnings.slice(0,1).map(w=>`<p class="lnote warn">${icon('fix')}<span>${esc(human(w))}${f.layout_warnings.length>1?`, and ${f.layout_warnings.length-1} more`:''}</span></p>`).join('')}`}
function gainStrip(g){return Object.entries(O?.gain_by||{}).map(([c,groups])=>{const a=groups.find(([k])=>k===g)?.[1];if(!a?.length)return '';const all=uniq(groups.flatMap(([,x])=>x.map(y=>y[0]))),lo=Math.min(...all),hi=Math.max(...all);
  return `<div class="gainbar" aria-hidden="true">${a.map(([v,n])=>`<i style="flex:${n};--k:${Math.round(14+72*(v-lo)/(hi-lo||1))}%"></i>`).join('')}</div><div class="gaint">${green()?'Gain':`${cap(c)} gain`} ${a.map(([v,n],i)=>`${v}${a.length>1?` (${n}${i?'':n===1?' image':' images'})`:''}`).join(', ')}</div>`}).join('')}
function plate(){
  if(!F.length)return '';
  const fresh=none()?' fresh':'',odd={};openKinds().forEach(k=>k.l.forEach(x=>{if(x.folder)(odd[x.folder]||=[]).push(k.title)}));
  const named=uniq(F.map(f=>f.condition)).filter(Boolean).sort(num),days=uniq(F.map(f=>f.day)).length,many=days>4,longest=Math.max(...named.map(c=>c.length),0);
  short_=f=>days>3&&F.filter(x=>x.group===f.group&&restOf(x)===restOf(f)).length===1?restOf(f):'';
  const cell=fs=>fs.map(f=>line(f,odd)).join('')+gainStrip(fs[0].group),at=(c,d)=>F.filter(f=>f.condition===c&&f.day===d);let body,head='',cols=1;
  if(F.some(f=>f.day)){const ds=uniq(F.map(f=>f.day)).sort(num),shared=d=>named.length>1&&at('',d).length&&!named.some(c=>at(c,d).length);   // a start that all conditions share stands before their names
    const first=ds.filter(shared),rest=ds.filter(d=>!shared(d)),th=d=>`<th scope="col"><div class="ln h${fresh}"><span>${d===''?'No day':'Day '+esc(d)}</span>${heads()}</div></th>`;cols=ds.length;
    const rows=[...(rest.some(d=>at('',d).length)||!named.length?['']:[]),...named];
    head=`<thead><tr>${first.map(th).join('')}<td class="who"></td>${rest.map(th).join('')}</tr></thead>`;
    body=rows.map((c,i)=>`<tr>${i?'':first.map(d=>`<td rowspan="${rows.length}">${cell(at('',d))}<p class="nocond">No condition in the name, so it stands for ${named.length===2?'both':'all'}.</p></td>`).join('')}<th scope="row">${esc(c)||'<span class="soft">None</span>'}</th>${rest.map(d=>`<td>${at(c,d).length?cell(at(c,d)):''}</td>`).join('')}</tr>`).join('')}
  else body=uniq(F.map(f=>f.condition)).sort(num).map(c=>{const fs=F.filter(f=>f.condition===c);return `<tr><th scope="row" class="who">${esc(c)||'<span class="soft">None</span>'}</th><td><div class="flow">${(O?.parts.length?['']:uniq(fs.map(f=>f.sample)).sort(num)).map(s=>{const g=O?.parts.length?fs:fs.filter(f=>f.sample===s);return `<div><div class="ln h${fresh}"><span>${s?'Sample '+esc(s):'Folders'}</span>${heads()}</div>${cell(g)}</div>`}).join('')}</div></td></tr>`}).join('');
  return `<section class="sec" id="folders-h"><div class="sech"><h2>Folders${none()?' <span class="soft" style="font-size:15px;font-weight:400">none processed yet</span>':F.some(f=>f.status==='done')?` <span class="soft" style="font-size:15px;font-weight:400;margin-left:6px">${green()?'average per image':'average colonies per image'}</span>`:''}</h2>${namesRead()}</div>
    <div class="scroll" tabindex="0" role="region" aria-label="Folders by condition and day"><table class="plate ${picking?'ticking':''} ${F.some(f=>f.day)?'':'byname'} ${many?'many':''}" style="--cols:${cols};--who:${longest>30?170:longest>9?132:76}px">${head}<tbody>${body}</tbody></table></div></section>`}
// 5. what the files say
function know(){if(!O)return '';const c=O.counts,dt=t=>new Date(t).toLocaleDateString([],{month:'short',day:'numeric',year:'numeric'}),two=o=>cap(Object.entries(o).map(([k,a])=>`${k} ${range2(a)}`).join(', '));
  const each=(a,f)=>a.length===1?f(a[0][0]):a.map(([v,n])=>`${f(v)} (${n})`).join(', ');
  const it=[['Images',`${c.images}${c.stacks?`, and ${plural(c.stacks,'z-stack')} of ${range2(O.slices)} slices`:''}${c.large?spots()?`. ${plural(c.large,'overview')}`:`. ${plural(c.large,'stitched image')} not used`:''}`],['Channels',cap(each(O.channels,v=>v.map(x=>CHN[x]||x).join(', ')))+(O.channels.every(([v])=>v.includes('FITC'))?'':'. Scans without green can be looked at but not processed')],
    ['Microscope',`${each(O.objective,v=>v)}, ${each(O.um,v=>v+' µm per pixel')}`],Object.keys(O.laser).length&&['Laser power',two(O.laser)],Object.keys(O.gain).length&&['Detector gain',two(O.gain)],O.first&&['Taken',dt(O.first)===dt(O.last)?dt(O.first):`${dt(O.first)} to ${dt(O.last)}, on ${plural(O.days,'day')}`]].filter(Boolean);
  return `<section class="sec"><h2>About the scans</h2><dl class="know">${it.map(([a,b])=>`<div><dt>${a}</dt><dd>${esc(b)}</dd></div>`).join('')}</dl></section>`}
async function setup(body){const r=await api('/api/setup',body);O=r.overview;S.settings=r.settings;S.layout=r.layout;if(body.ignore||body.range)R=R0=Rone=Rnow=Rtyped=null;if(!body.fine){const [v,a]=route(),n=v!=='folders'&&a.split('/')[0],d=n&&D[n]&&await api('/api/folder/'+encodeURIComponent(n));F=await api('/api/folders');D=d?{[n]:d}:{}}draw()}
// ---------- z-stack sums (step 3, after the captures)
const zs=(name,file)=>(D[name]?.zstacks||[]).find(z=>z.file===file&&!z.error);
function stackNotes(name,f,d){const bad=(d.zstacks||[]).filter(z=>z.error),miss=f.stacks_missing||[],busy=job.current===name||(job.queue||[]).includes(name);
  return `${bad.map(z=>`<p class="small warn">${esc(z.file.slice(4))} ${esc(z.error)}</p>`).join('')}${miss.length&&!RO()?`<p class="small">${busy?'<span class="live">Z-stacks are being added up</span>':`<button class="text" data-stacks="${esc(name)}">Add up ${miss.length>1?miss.length+' z-stacks':esc(miss[0])}</button>`}</p>`:''}`}
const CHCOLS='<colgroup><col style="width:96px"><col><col></colgroup>';
function stackView(name,f,d,z){
  const td=z.channels.includes('TD'),live=!!z.depth_factor&&!RO(),sl=[...(td?['slover']:[]),'slice'],keys=[...(td?['zcomp']:[]),'zsum',...(z.channels.includes('FITC')?['zC1']:[]),...(z.channels.includes('TRITC')?['zC2']:[]),...(spots()?[]:['orig']),...(live?sl:[])];
  if(!keys.includes(layer))layer=keys[0];const on=onSlices();
  adj=withHeld(on?{name,file:z.file,slice:true,std:sliceStd(z),channels:z.channels,...sliceRanges(name,z)}:{name,file:z.file,std:withTD(z,z.standard),channels:z.channels,...withTD(z,z.display)});
  const cols=Object.keys(z.standard).map(c=>c==='FITC'?'green':'red').join(' and ');
  const depth=z.step_um?` over ${Math.round((z.slices-1)*z.step_um)} µm`:'';
  V=viewer(name,f,z,keys,'',live?[]:sl,on?depthBar(name,z):'');
  return `    <section class="part look"><div class="viewer">${V.bar}
      <div class="vhead"><h2>${esc(name)} · ${esc(z.file)}</h2><p class="small soft">${spots()?z.like?`Same spot as ${esc(z.like)}.`:'Not turned.':`${z.like?`Same spot as ${esc(z.like)}, turned`:z.cut!=null?`On cut ${z.cut+1}, turned`:z.note&&!z.by_hand?`<span class="warn">${esc(cap(z.note))}.</span> Turned`:'Turned'} ${z.rotation_ccw_deg}° ${z.by_hand?'by hand':'counterclockwise'}.`}</p>${strip(name,z.file)}${(watchSeen(name,z.file),'')}${stackNotes(name,f,d)}</div>
      <div class="vimg">${V.img}${V.note}</div>
      <div class="facts side"><div><h3>${on?term('Single slices',`One slice of the z-stack at a time, as recorded, turned like the sum.\nShown with the standard brightness of the single images. Read from the scan when you look at it; nothing is saved.`):term('Z-stack sum',`All slices added up, as Fiji's “Z Project, Sum Slices” does. Cells at different depths overlap, so nothing is counted.\nThe standard brightness is ${green()?'the range chosen on step 1':"the range from the lab's A2_P1 image"}, scaled to the number of slices.`)} <span class="soft" style="font-weight:400;margin-left:6px">not counted</span></h3><dl><dt>Slices</dt><dd>${z.slices}${on&&z.step_um?` over ${depthUm(z,z.slices-1)} µm of gel`:depth}</dd><dt>Channels</dt><dd>${cols}${td?', brightfield':''}</dd><dt>Files</dt><dd><button class="text" data-reveal="${esc(d.rel)}/images/${esc(z.file)}_composite.png">Show images</button></dd></dl></div>${on?colPanel(name,f,z):''}
      <table class="ch">${CHCOLS}${f.status==='done'?adjRows({...z,display:on?sliceRanges(name,z):withTD(z,z.display)}):''}</table></div></div>${V.big}</section>`}
// What a flag is about (k: the row it belongs to), in a word or two (t) and in full (why)
const FLAG=[[/nothing stained/,'none','Nothing stained'],[/^background/,'bg','Bright background'],[/saturated/,'sat','Saturated'],[/no (green|red) signal/,'none','No signal'],[/no (green|red) particles/,'none','No colonies'],[/less sharp/,'blur','Not sharp']];
const flagsOf=r=>(r.qc_flags||'').split('; ').filter(Boolean).map(x=>{const f=FLAG.find(([re])=>re.test(x))||[,'none',cap(x)];return {k:f[1],t:f[2],c:(x.match(/\b(green|red)\b/)||[])[1],why:cap(x)+'.'}});
const median=a=>{const b=a.filter(x=>x!=null).sort((x,y)=>x-y);return b.length?b[b.length>>1]:1};
const SIZE={green:['#cfe8d6','#8cc79e','#3f9b5c','#1d6e37'],red:['#fad6ce','#f4a493','#ee6f5a','#b23d2a']};
function mix(r,c,small){const a=[r[c+'_n_1px'],r[c+'_n_2_4px'],r[c+'_n_5_9px'],r[c+'_n_10px_plus']],t=a.reduce((x,y)=>x+y,0)||1;return `<span class="mix" ${small?'':'style="width:100%"'} data-tip="${c==='green'?'Green':'Red'} colonies by size. 1 px: ${a[0]}, 2–4 px: ${a[1]}, 5–9 px: ${a[2]}, 10 px or more: ${a[3]}">${a.map((x,i)=>x?`<i style="width:${100*x/t}%;background:${SIZE[c][i]}"></i>`:'').join('')}</span>`}
// The overview of the sample (a stitched image) with a box where each scan was taken, and the images beside it.
// Pointing at a box or its image marks both.
let mapLayer='color',mapFile={};
const mapSrc=(name,file,k)=>`/api/map?folder=${encodeURIComponent(name)}&file=${encodeURIComponent(file)}&kind=${k}&v=${green()?1:2}`;
const mapOf=(name,d)=>d.overviews.find(o=>o.file===mapFile[name])||d.overviews[0];
const mapKinds=o=>{const td=o.channels.includes('TD'),c=[...(o.channels.includes('FITC')?['green']:[]),...(!green()&&o.channels.includes('TRITC')?['red']:[])];return [...(c.length?[['color',`${td?'Overview + ':''}${c.join(' and ')}`]]:[]),...(td?[['plain','Overview']]:[])]};
function sampleMap(name,f,d){
  const o=mapOf(name,d),kinds=mapKinds(o),now=kinds.some(([k])=>k===mapLayer)?mapLayer:kinds[0]?.[0],used=Object.fromEntries(d.captures.map(c=>[c.file,c])),done=f.status==='done';
  const at=p=>p.stack?d.zstacks.find(z=>z.source?.[0]===p.file+'.nd2'&&!z.error)?.file:done?p.file:null;
  const ps=o.places.filter(p=>p.stack||used[p.file]),short=p=>p.stack?'Z-stack'+(p.file.match(/ \d+$/)||[''])[0]:p.file.replace(/\D/g,'')||(/captur/i.test(p.file)?'0':p.file.slice(0,12));
  const box=p=>{const t=at(p),r=`<rect class="${p.stack?'zs':used[p.file].use?used[p.file].flags?'bad':'':'off'}" data-spot="${esc(p.file)}" x="${p.x-p.w/2}" y="${p.y-p.h/2}" width="${p.w}" height="${p.h}"><title>${esc(p.file)}</title></rect>`;return t?`<a href="#${to('images',name,t)}" tabindex="-1" aria-hidden="true">${r}</a>`:r};
  const names=a=>a.map(p=>esc(p.file)).join(', ').replace(/, ([^,]*)$/,' and $1'),part=ps.filter(p=>p.out===1),off=ps.filter(p=>p.out===2),lie=a=>a.length>1?'lie':'lies';
  const pct=green()&&done?Object.fromEntries((d.summary||[]).map(r=>[r.file,r.stained_density_pct])):{};
  return `<section class="omap"><div class="left"><div class="top"><nav class="seg" aria-label="Layer">${kinds.length>1?kinds.map(([k,t])=>`<button data-map="${k}" aria-pressed="${k===now}">${t}</button>`).join(''):''}</nav>${d.overviews.length>1?`<nav class="seg end" aria-label="Overview">${d.overviews.map(x=>`<button data-mapfile="${esc(x.file)}" aria-pressed="${x===o}">${esc(x.file)}</button>`).join('')}</nav>`:''}</div>
    <div class="pic" style="aspect-ratio:${o.w}/${o.h}"><span class="wait small">Reading the overview…</span>${kinds.map(([k])=>`<img class="${k}${k===now?' now':''}" src="${mapSrc(name,o.file,k)}" alt="${k===now?`Overview of ${esc(name)}`:''}">`).join('')}
      <svg viewBox="0 0 ${o.w} ${o.h}" aria-hidden="true">${[...ps].filter(p=>p.out<2).sort((a,b)=>b.stack-a.stack).map(box).join('')}</svg>${ps.filter(p=>p.out<2).map(p=>`<b style="left:${(100*Math.max(p.x-p.w/2,0)/o.w).toFixed(2)}%;top:${(100*Math.max(p.y-p.h/2,0)/o.h).toFixed(2)}%" class="${p.y-p.h/2<.04*o.h?'in':''}">${esc(short(p))}</b>`).join('')}</div>
    <div class="under small"><span>${part.length?`<span class="warn">${names(part)} ${lie(part)} partly outside the overview.</span> `:''}${off.length?`<span class="warn">${names(off)} ${lie(off)} outside the overview.</span> `:''}${part.length+off.length?'<span class="soft">The sample may have moved in between.</span>':''}</span><span class="soft num">${o.w.toFixed(1)} × ${o.h.toFixed(1)} mm</span></div></div>
    <div><h2>${term('Where they are',`The boxes come from the stage position and size saved in each scan, and are right to about 0.1 mm. Dashed: a z-stack.\nThe colors are strengthened to be seen. Nothing is counted on the overview, and its brightness can't be compared between folders.`)}${Object.keys(pct).length?' <span class="soft">stained area</span>':''}</h2><div class="spots">${d.captures.map(c=>{const t=at({file:c.file}),i=`<span class="imgs">${c.td===false?'':`<img src="${thumb(name,c.file,'td')}" alt="" loading="lazy">`}<img class="over" src="${thumb(name,c.file,'comp')}" alt="${esc(c.file)}" loading="lazy"></span><span class="cap"><span>${esc(c.file)}</span><span class="soft num">${!c.use?'not used':pct[c.file]==null?'':pct[c.file].toFixed(2)+'%'}</span></span>${c.flags?`<span class="small warn">${esc(cap(human(c.flags)))}</span>`:''}`;return `<div data-spot="${esc(c.file)}">${t?`<a class="${c.use?'':'off'}" href="#${to('images',name,t)}">${i}</a>`:`<div class="${c.use?'':'off'}">${i}</div>`}${handRow(name,c,1)}</div>`}).join('')}</div></div></section>`}
const spotOn=f=>document.querySelectorAll('.omap [data-spot]').forEach(x=>x.classList.toggle('on',f!=null&&x.dataset.spot===f));
for(const [on,off] of [['pointerover','pointerout'],['focusin','focusout']]){main.addEventListener(on,e=>{const s=e.target.closest?.('.omap [data-spot]');if(s)spotOn(s.dataset.spot)});main.addEventListener(off,e=>{if(e.target.closest?.('.omap [data-spot]'))spotOn(null)})}
main.addEventListener('click',e=>{const b=e.target.closest('[data-map],[data-mapfile]');if(!b)return;if(b.dataset.map)mapLayer=b.dataset.map;else mapFile[route()[1].split('/')[0]]=b.dataset.mapfile;draw()});
main.addEventListener('error',e=>{const p=e.target.closest?.('.omap .pic');if(p)p.querySelector('.wait').textContent="The overview can't be read."},true);
// What a person can change about one scan, under its image: how it is turned and whether it is used. Kept
// with the experiment, so processing again uses it.
const canHand=()=>!RO()&&!!S.config.output&&!job.running;
const turnBtn=(n,f,rot)=>`<button class="act" data-hand="turn" data-f="${esc(n)}" data-id="${esc(f)}" data-to="${(rot+90)%360}" aria-label="Turn ${esc(f)} by 90°" data-tip="Turns it by 90° counterclockwise each time.">Turn</button>`;
const undoBtn=(n,f)=>`<button class="act" data-hand="undo" data-f="${esc(n)}" data-id="${esc(f)}" aria-label="Undo what was set by hand for ${esc(f)}">Undo</button>`;
function handRow(name,c,flat){if(RO()||!S.config.output)return '';
  const at=`data-f="${esc(name)}" data-id="${esc(c.file)}"`;
  return `<p class="hand">${canHand()?`${flat||!c.use&&c.retake_of?'':turnBtn(name,c.file,c.rot)}${c.use?`<button class="act" data-ignore="1" ${at} aria-label="Don't use ${esc(c.file)}" data-tip="Left out of everything, as if it weren't in the folder. You can take it back below.">Don't use</button>`:`<button class="act" data-hand="use" ${at}>${c.retake_of?'Use it as well':'Use it'}</button>`}${c.by_hand?undoBtn(name,c.file):''}`:''}</p>`}
const imgsOf=(name,file,flat,td=1,gone=0)=>gone&&thumb(name,file,'td').startsWith('/api/preview')?`<div class="imgs">${'<span class="notd small soft">Offloaded</span>'.repeat(2)}</div>`:`<div class="imgs">${td?`<img src="${thumb(name,file,'td')}" alt="${esc(file)} brightfield" loading="lazy">`:'<span class="notd small soft">No brightfield</span>'}<img src="${thumb(name,file,'comp')}" alt="${esc(file)} composite" loading="lazy">${flat?'':'<div class="side"><span>center</span><span>outer</span></div>'}</div>`;
function pair(name,c,flat){const hand=/turned/.test(c.by_hand)?' by hand':'';
  return `<figure class="pair ${c.use?'':'off'}">${imgsOf(name,c.file,flat,c.td!==false,c.away)}
  <figcaption><b>${esc(c.file)}</b><span class="soft">${c.use?flat?'':`turned ${c.rot}°${hand}`:'not used'}</span></figcaption>${!c.use&&c.retake_of?`<p class="small soft" style="margin:2px 0 0">Replaced by ${esc(c.retake_of)}, taken later at the same spot.</p>`:''}${c.flags&&!/^retake of [^;]*$/.test(c.flags)?`<p class="small warn" style="margin:2px 0 0">${esc(cap(human(c.flags)))}</p>`:''}${handRow(name,c,flat)}</figure>`;
}
// The scans that were left out, so leaving one out can be seen and taken back
// Z-stacks on step 2: turned like the capture at their spot, and turned here by hand like a capture.
function stackPairs(name,f,d,flat){const zs=(d.zstacks||[]).filter(z=>!z.error);if(!zs.length||f.status!=='done')return '';
  const one=z=>{const td=z.channels.includes('TD'),hand=z.by_hand?' by hand':'',im=e=>`<img src="${thumbUrl(name,z.file+e,f.version)}" alt="${esc(z.file)}${e==='_composite'?'':' over brightfield'}" loading="lazy">`;
    return `<figure class="pair"><div class="imgs">${td?im('_composite_brightfield'):'<span class="notd small soft">No brightfield</span>'}${im('_composite')}${flat?'':'<div class="side"><span>center</span><span>outer</span></div>'}</div>
    <figcaption><b>${esc(z.file.slice(4))}</b><span class="soft">${flat?'':`turned ${z.rotation_ccw_deg}°${hand}`}</span></figcaption>
    <p class="small soft" style="margin:2px 0 0">${z.like?`Same spot as ${esc(z.like)}`:z.cut!=null?`On cut ${z.cut+1}`:esc(cap(z.note||'z-stack'))}</p>
    ${!flat&&canHand()?`<p class="hand">${turnBtn(name,z.file,z.rotation_ccw_deg)}${z.by_hand?undoBtn(name,z.file):''}</p>`:''}</figure>`};
  return `<section class="cut"><div><h2>${term('Z-stacks',flat?'All slices added up, at the same places as the scans.':`All slices added up. Turned like the scan taken at the same spot${canHand()?'; turn one here if it is wrong':''}.`)}</h2></div><div class="pairs">${zs.map(one).join('')}</div></section>`}
function leftPairs(name,d,flat){return d.left_out?.length?`<section class="cut"><div><h2>Left out</h2><p class="small soft">Not used anywhere, and not counted.</p></div><div class="pairs">${d.left_out.map(n=>`<figure class="pair off">${imgsOf(name,n,1)}
  <figcaption><b>${esc(n)}</b><span class="soft">left out</span></figcaption><p class="hand">${canHand()?`<button class="act" data-ignore="0" data-f="${esc(name)}" data-id="${esc(n)}">Use it again</button>`:''}</p></figure>`).join('')}</div></section>`:''}
const againNote=f=>f.status!=='outdated'||RO()||job.current===f.name||(job.queue||[]).includes(f.name)?'':`<div class="pnote"><p><b>${esc(f.name)} needs processing again.</b> ${whyOld([f])}</p>${againBtn([f])}</div>`;
// Turned on the screen at once; what it changes otherwise follows when the app has kept it. One after the
// other, so quick clicks can't overtake each other.
let handing=Promise.resolve(),hands=0;
function hand(name,file,o){const n=++hands,d=D[name],c=d?.captures?.find(x=>x.file===file);
  if(c&&o.turn!=null){Object.assign(c,{rot:o.turn,by_hand:c.by_hand||'turned'});d.turning=1;draw()}
  return handing=handing.then(async()=>{
    const stack=d?.zstacks?.find(z=>z.file===file),edge=stack?.colonies&&!stack.colonies.error&&stack.colonies.edge;
    try{const r=await api('/api/scan',{folder:name,file,...o});if(n!==hands)return;
      S.settings=r.settings;D[name]=r.folder;const f=row(name);Object.keys(f).forEach(k=>{if(k in r.folder)f[k]=r.folder[k]});draw();
      if(edge)findCols([name],file,edge)}
    catch(e){say(e.message,6000);D[name]=await api('/api/folder/'+encodeURIComponent(name));draw()}})}
function stage(cs,flat){
  const R=Math.max(...cs.map(c=>Math.hypot(c.dx,c.dy)),1),k=70/R;
  return `<svg class="stage" viewBox="-100 -100 200 200" width="200" height="200" role="img" aria-label="Stage positions of ${cs.length} scans around the middle of the cut">${flat?'':'<circle class="ring" r="6"/><circle class="ring" r="70" style="stroke-dasharray:1 4"/>'}${cs.map(c=>{const x=-c.dx*k,y=c.dy*k,n=c.file.replace(/\D/g,'')||(/captur/i.test(c.file)?'0':esc(c.file.slice(0,12)));return `${flat?'':`<line class="ray" x1="0" y1="0" x2="${x}" y2="${y}"/>`}<circle class="dot ${c.use?c.flags?'bad':'':'off'}" cx="${x}" cy="${y}" r="5"><title>${esc(c.file)}${flat?'':`: ${c.angle}° from the middle, turned ${c.rot}°`}</title></circle><text class="lab" x="${flat?x:x*(c.use?1.22:1.42)}" y="${flat?y-10:y*(c.use?1.22:1.42)+4}" text-anchor="middle" ${c.use?'':'style="fill:var(--soft);font-weight:400"'}>${n}</text>`}).join('')}</svg>`;
}

// ---------- drawing
// Pages are drawn as text and compared with what is shown: only what differs is changed. So nothing
// flashes while processing or when going through captures, and an image stays until the next has loaded.
const keyOf=n=>n.nodeType===1?`${n.nodeName}#${n.id}.${n.classList[0]||''}`:n.nodeType;
function same(x,y){
  if(x.nodeType!==1){if(x.data!==y.data)x.data=y.data;return}
  if(x.id==='pos')return;       // moved by point()
  const was=x.getAttribute('value');
  for(const a of [...x.attributes])if(!y.hasAttribute(a.name))x.removeAttribute(a.name);
  for(const a of y.attributes)if(x.getAttribute(a.name)!==a.value)x.setAttribute(a.name,a.value);
  patch(x,y);
  if(x.nodeName==='INPUT'){if(/^(checkbox|radio)$/.test(x.type))x.checked=y.hasAttribute('checked');else if(x.type==='range'||was!==y.getAttribute('value'))x.value=y.getAttribute('value')??''}   // what is being typed stays
  else if(x.nodeName==='SELECT')x.value=y.value}
function patch(a,b){let x=a.firstChild;const rest=[...b.childNodes];
  rest.forEach((y,i)=>{
    if(x&&keyOf(x)!==keyOf(y)){let z=x.nextSibling;while(z&&keyOf(z)!==keyOf(y))z=z.nextSibling;
      if(z&&!rest.slice(i+1).some(n=>keyOf(n)===keyOf(x)))while(x!==z){const n=x.nextSibling;drop(x);x=n}
      else{a.insertBefore(y,x);return}}
    if(!x){a.append(y);return}
    const n=x.nextSibling;same(x,y);x=n});
  while(x){const n=x.nextSibling;drop(x);x=n}}
// The slider's preview stays over the image until the image made from it has loaded
function drop(x){const im=x.className==='live'&&x.parentNode.querySelector('img');if(im&&!im.complete){im.onload=im.onerror=()=>{im.onload=im.onerror=null;x.remove()}}else x.remove()}
function show(el,html){const b=el.cloneNode(false);b.innerHTML=html;patch(el,b)}
// Nothing may move under the eye when a text above gets longer or shorter: the control just used, or
// else the image or the first block on screen, is put back where it was.
let shown='',used=null;
const top_=n=>n.getBoundingClientRect().top;
function holds(){const line=$('#track.away')?4:$('#track').getBoundingClientRect().bottom,on=n=>{const b=n?.getBoundingClientRect();return b&&b.height&&b.bottom>line&&b.top<innerHeight};
  const u=used&&performance.now()-used.at<1500&&main.contains(used.n)&&on(used.n)?used.n:null,rest=[...main.querySelectorAll('#view,.cut,.figure,.choose,h1,h2,table,section')].filter(on);
  return [u,rest.find(n=>n.id==='view'),...rest].filter(Boolean).map(n=>[n,top_(n)])}
function hold(a){const x=a.find(([n])=>n.isConnected);if(!x)return;const d=top_(x[0])-x[1];if(Math.abs(d)>.5)scrollBy(0,d)}
document.addEventListener('click',e=>{const n=e.target.closest?.('button,a,input,select,label,summary,tr');if(n)used={n,at:performance.now()}},true);
document.addEventListener('keydown',()=>{used=null},true);
// After a click with the mouse the keys work for the page again (arrows, Enter), not for the clicked button
main.addEventListener('click',e=>{const n=e.target.closest('button,a,summary');if(e.detail&&n)setTimeout(()=>{if(document.activeElement===n)n.blur()})});
const updating_=()=>updating;
function route(){const h=(location.hash.slice(1)||'folders').replace(/^(quality|counts)(?=-|$)/,'images'),i=h.indexOf('-');return i<0?[h,'']:[h.slice(0,i),decoded(h.slice(i+1))]}
const decoded=x=>{try{return decodeURIComponent(x)}catch(e){return x}};
async function draw(fade){
  if(!S||stopped)return;if(Op?.shown)return openingPage();let [v,arg]=route();if(!views[v]||S.output_missing&&v!=='settings')v='folders';
  if(['positions','images'].includes(v)&&!arg&&F.length){const f=F.find(f=>['live','fix'].includes(state(v,f)))||F[0];history.replaceState(null,'','#'+to(v,f.name));arg=f.name}
  if(v==='plots'&&S.config.output&&F.some(f=>f.plots))setTimeout(plot);
  const name=arg.split('/')[0];if(name&&row(name)&&!D[name]&&!LOADERR[name])load(name);
  if(name&&row(name)){const i=F.findIndex(f=>f.name===name);[F[i-1],F[i+1]].forEach(f=>{if(f&&!D[f.name])load(f.name,true)})}
  const a=document.activeElement?.id;
  // another folder that isn't read yet: the page stays as it is until it can be shown
  if(v===shown&&name&&row(name)&&!D[name]&&!LOADERR[name]&&$('.folders')){$('.folders').querySelectorAll('a').forEach(x=>x.hash==='#'+to(v,name)?x.setAttribute('aria-current','page'):x.removeAttribute('aria-current'));return}
  const html=views[v](arg);if(v==='plots')keepPlace();if(v===shown){const h=holds();show(main,html);hold(h)}else main.innerHTML=html;shown=v;drawKeys();if(a&&document.activeElement?.id!==a&&$('#'+CSS.escape(a)))$('#'+CSS.escape(a)).focus({preventScroll:true});
  document.querySelectorAll('#nav a').forEach(x=>x.hash==='#'+(v==='settings'?'settings':v==='folders'?'folders':'-')?x.setAttribute('aria-current','page'):x.removeAttribute('aria-current'));
  $('#exp').textContent=S.config.input&&v!=='folders'?parts(S.config.input).filter(Boolean).slice(-1)[0]+(S.config.output?'  →  '+parts(S.config.output).filter(Boolean).slice(-2).join('/'):''):'';
  track();tipAgain();if(v==='plots')hookFigure();if(v==='folders')readAhead();
  const one=$('.folders.one'),on=one?.querySelector('[aria-current]');if(on&&one.scrollWidth>one.clientWidth)one.scrollLeft=on.offsetLeft-one.offsetLeft-(one.clientWidth-on.offsetWidth)/2;
  if(v!=='images')big=false;if(v!=='folders'&&Rone!=null){Rone=null;Z={s:1,x:0,y:0}}applyZoom();document.body.classList.toggle('noscroll',big);
  if(fade)scrollTo(0,0);
  if(v==='images'&&(SP||held&&!held.slice&&sameImage(held,adj)))previewAdj();
  if(v==='images'&&D[name]?.summary&&!onSlices())nearby(name,arg.split('/')[1]).forEach(r=>{new Image().src=layerSrc(name,r.file,row(name))})
}
const loading={};
const LOADERR={};
const loadingMsg=name=>LOADERR[name]?`<p class="warn">Couldn't load ${esc(name)}: ${esc(LOADERR[name])}</p><div class="actions"><button class="btn quiet" data-reload="${esc(name)}">Try again</button></div>`:'<p class="soft">Loading…</p>';
async function load(name,quietly){if(loading[name])return;loading[name]=1;try{D[name]=await api('/api/folder/'+encodeURIComponent(name));delete LOADERR[name];if(quietly&&route()[0]==='positions'&&spots()&&D[name].overviews?.length){const o=mapOf(name,D[name]);mapKinds(o).forEach(([k])=>{new Image().src=mapSrc(name,o.file,k)})}if(!quietly||route()[1].split('/')[0]===name)draw()}catch(e){LOADERR[name]=e.message;if(!quietly||route()[1].split('/')[0]===name)draw()}finally{delete loading[name]}}
let opening='';   // the experiment that is being read
// Opening an experiment, from choosing it until it can be shown. For the first moment the page stays as it is;
// after that it says what is being read, how far that is, and lets the person choose another folder instead.
let Op=null;      // {name, at: since when, moved: when it last got further, stop: ends its requests, text, shown}
function begin(name){const o=Op={name,at:Date.now(),moved:Date.now(),stop:new AbortController(),text:'',shown:false};if(name)opening=name;if(S)main.inert=true;follow_(o);return o}
function ended(){Op=null;opening='';main.inert=false}
const far_=w=>{const n=`${Math.min(w.done+1,w.total)} of ${w.total}`;return w.doing==='read'&&w.total?`Reading scan ${n}`:w.doing==='check'?w.total?`Checking folder ${n}`:'Checking the folders':w.doing==='download'&&w.total?`Downloading scan ${n}`:w.doing==='look'?'Looking for scans':w.doing==='compare'?'Comparing the scans':'Reading the folders'};
async function follow_(o){let last='';
  while(Op===o){await new Promise(r=>setTimeout(r,700));if(Op!==o)return;
    let w=null;try{w=await api('/api/far')}catch(e){}
    if(Op!==o)return;if(!w)continue;
    const now=JSON.stringify([w.doing,w.done]);if(now!==last){last=now;o.moved=Date.now()}
    const s=Math.round((Date.now()-o.at)/1000),still=Math.round((Date.now()-o.moved)/1000);
    o.name=o.name||w.name;o.text=`${far_(w)}${s>9?`, ${s} seconds so far`:''}.`;o.still=still>19?`Nothing new for ${still} seconds. The folder may be on a drive that doesn't answer. You can wait, or choose another folder.`:'';
    if(!o.shown){o.shown=true;shown='';main.inert=false;main.innerHTML='';scrollTo(0,0)}
    openingPage()}}
function openingPage(){show(main,`<div class="bar"><span>${route()[0]==='folders'?'Step 1':'&nbsp;'}</span></div><h1 class="say">Opening ${esc(Op.name||'the app')} ${SPIN}</h1><p class="sum" id="far">${esc(Op.text)}</p>${Op.name?`<div class="actions"><button class="btn quiet" data-leave ${Op.leaving?'disabled':''}>Choose another folder</button></div>`:''}${Op.still?`<p class="small soft">${esc(Op.still)}</p>`:''}`)}
// Close the experiment that is open, or still being opened, and show the start page. Nothing of it changes; it stays in Past scans.
async function leave(){const o=Op;if(o){o.leaving=true;openingPage()}
  try{await api('/api/config',{input:'',output:''})}catch(e){if(o&&Op===o){o.leaving=false;openingPage()}return say(e.message,6000)}
  o?.stop.abort();ended();S=null;shown='';sel.clear();pathWarn=null;history.replaceState(null,'','#folders');await refresh()}
let reads=0,readNo=0,failed=false;   // how often everything is being read now, the last one that began (only that one counts), and if it failed
// Read everything again. True once it is shown
async function refresh(o=S?null:begin('')){files=null;failed=false;const n=++readNo,sig=o?.stop.signal;reads++;
  try{for(let i=0;;i++)try{const s=await api('/api/state?fresh=1',undefined,sig);if(n!==readNo)return;exp_=s.experiment;
      const f=s.config.input||s.config.output?await api('/api/folders',undefined,sig):[],ov=f.length?(await api('/api/overview',undefined,sig)).overview:null,rec=await api('/api/recent',undefined,sig);
      if(n!==readNo)return;
      S=s;job=s.job;F=f;O=ov;Recent=rec;OddAll=[];ownAxes();editing=null;picking=false;ended();R=R0=Rone=Rnow=Rtyped=null;Rseq++;Rbusy=false;Ropen=false;D={};sel=new Set([...sel].filter(n=>row(n)));draw();return true}
    catch(e){if(n!==readNo||sig?.aborted)return;
      if(!e.data?.changed||i>3)throw e;await new Promise(r=>setTimeout(r,700))}}     // something was removed while it was read
  catch(e){const name=Op?.name||base(S?.config.input||S?.config.output||'');ended();failed=true;shown='';
    main.innerHTML=e.status?`<div class="bar"><span>&nbsp;</span></div><h1 class="say">${esc(name||'The folder')} couldn't be opened. <span>${esc(e.message)}</span></h1><div class="actions"><button class="btn" data-retry>Try again</button><button class="btn quiet" data-leave>Choose another folder</button></div>`
      :`<h1 class="say">The app isn't answering <span>${esc(e.message)} Start it again (${S?.platform==='Windows'?'from the Start menu, or with Start.bat':'from Applications, or with Start.command'}), then reload this page.</span></h1>`}
  finally{reads--}
}
// while processing: poll; reload folder rows whenever a folder finishes
// Every few seconds: is the app running, are the scans and the results still there, and is it still this experiment?
let lost=0,files=null,filesNew=null,stopped=false;     // stopped: by Quit, so nothing is asked any more     // the scans as the page shows them; a change that was seen once
async function look(){if(stopped||document.hidden||Op||reads||updating_())return;let h;
  try{h=await api('/api/here')}catch(e){if(++lost===2)$('#down').hidden=false;return}
  const back=lost>1;lost=0;$('#down').hidden=true;if(Op||reads)return;if(!S)return back||!failed?refresh():undefined;
  if(h.experiment!==exp_)return moved();
  if(back||h.gone!==S.output_missing||!!S.config.input&&h.scans===S.input_missing){if(editing||$('dialog[open]'))return;await refresh();if(job.running)watch();else if(!back)say(S.output_missing?'The results folder is gone':S.input_missing?"The scans aren't connected any more":'The folders are back',6000);return}
  // Scans added, removed or replaced meanwhile: read again once nothing changes any more (copying takes a while)
  if(h.files&&files&&h.files!==files){if(h.files!==filesNew)filesNew=h.files;
    else if(!editing&&!picking&&!Ropen_()&&!$('dialog[open]')){files=h.files;filesNew=null;const n=old().length,a=F.length;await refresh();const now=old().length-n,b=F.length-a;say(now>0?`The scans changed: ${now===1?'one folder needs':`${now} folders need`} processing again`:b>0?`${plural(b,'new scan folder')} found`:'The scans changed, so the folders were read again',8000);return}}
  else if(h.files){files=h.files;filesNew=null}
  if(h.running&&!job.running){job=(await api('/api/state')).job;watch();draw()}}
setInterval(look,4000);document.addEventListener('visibilitychange',()=>{if(!document.hidden)look()});
const renew=()=>{const open=route()[1].split('/')[0];for(const n of Object.keys(D))if(n!==open)delete D[n];if(D[open])load(open,true)};
let poll;function watch(){clearInterval(poll);poll=setInterval(async()=>{if(stopped)return clearInterval(poll);try{const s=await api('/api/state');job=s.job;const key=JSON.stringify([job.done,job.errors,job.current]);if(key!==lastDone){lastDone=key;F=await api('/api/folders');renew()}
  if(!job.running){clearInterval(poll);F=await api('/api/folders');renew();const bad=Object.keys(job.errors||{}).length;say(job.problem?'Processing stopped':bad?`Processing finished, ${plural(bad,'folder')} failed`:'Processing finished',4000)}draw()}catch(e){if(lost<2)look()}},1000)}

// ---------- folder browser (used when there is no system folder picker)
async function browse(target,path){
  const dlg=$('#browse');let d;try{d=await api('/api/dirs?path='+encodeURIComponent(path||$('#'+target).value||''))}catch(e){return say(e.message)}
  dlg.innerHTML=`<h2 style="margin-bottom:4px">Choose a folder</h2><p class="small soft" style="overflow-wrap:anywhere">${esc(d.path)}${d.nd2?` <b>(${plural(d.nd2,'scan')} here)</b>`:''}</p>
  <div class="seg" style="margin:6px 0 0 -11px">${d.roots.map(r=>`<button data-go="${esc(r)}">${esc(parts(r).filter(Boolean).pop()||r)}</button>`).join('')}</div>
  <div class="list"><button data-go="${esc(d.parent)}">↑ Up one folder</button>${d.dirs.map(x=>`<button data-go="${esc(d.path+'/'+x)}">${esc(x)}</button>`).join('')}</div>
  <div class="actions" style="margin:0"><button class="btn" data-use="${esc(d.path)}">Use this folder</button><button class="text" data-close>Cancel</button></div>`;
  dlg.onclick=e=>{const b=e.target.closest('button');if(!b)return;if(b.dataset.go)browse(target,b.dataset.go);else if(b.dataset.use){$('#'+target).value=b.dataset.use;dlg.close();setPaths()}else if('close' in b.dataset)dlg.close()};
  if(!dlg.open)dlg.showModal();
}
// A new scan folder with the results folder left as it was gets its own results folder: the one it
// used last time, or a new one next to the scans. The app asks before using results from another scan folder.
let pathWarn=null;   // a results folder from another experiment, waiting for the person to choose
async function setPaths(force,beside,together){pathWarn=null;
  const input=$('#in').value.trim().replace(/\/+$/,'');let output=$('#out').value.trim();const was=S.config;
  if(input&&input!==was.input&&(!output||output===was.output))output=null;   // the app finds the one it had, or a free one
  const o=begin(base(input||output));draw();
  try{const c=await api('/api/config',{input,output,force:!!force,beside:!!beside,together:!!together},o.stop.signal);sel.clear();if(!await refresh(o))return;if(c.inside_of)say(`The scans are further down, so ${base(c.inside_of)}/${c.input.slice(c.inside_of.length+1)} was opened`,8000);else if(c.how)say(c.how==='last'?'Using the results folder these scans had last time':c.how==='beside'?`Results will go next to the scans, in ${base(c.output)}`:`Nothing can be saved next to these scans, so results will go to ${c.output}`,c.how==='new'?9000:6000)}
  catch(e){if(Op!==o)return;ended();if(e.status===409&&e.data?.places){pathWarn={input,output:"",places:e.data.places,total:e.data.total,without:e.data.without};draw();return}
    if(e.status===409&&e.data?.owner){pathWarn={input,output:output||'',owner:e.data.owner,free:e.data.free};draw();return}
    draw();say(e.message,7000)}
}

// ---------- events
const warm=()=>{if(S?.platform==='Darwin')api('/api/pick',{warm:true}).catch(()=>{})};
main.addEventListener('pointerover',e=>{if(e.target.closest('[data-edit],[data-pick]')&&!warm.at)warm.at=setTimeout(()=>{warm.at=0},3000),warm()});
main.addEventListener('click',async e=>{
  const t=e.target.closest('button,[data-open],[data-p],#view');if(!t)return;const d=t.dataset;
  try{
    if(d.open){location.hash=d.open;return}
    if(d.pick){if(S.platform==='Darwin'){say('Choose the folder in the window that opened',0);const r=await api('/api/pick',{prompt:d.pick==='in'?'Choose the experiment folder with the scans':'Choose a folder for the results',start:$('#'+d.pick).value.split('/').slice(0,-1).join('/')});say('');if(r.path){$('#'+d.pick).value=r.path;setPaths()}}else browse(d.pick)}
    else if('leave' in d)leave();
    else if('download' in d)download();
    else if('retry' in d){S=null;main.innerHTML='<h1 class="say">Opening the app</h1>';refresh()}
    else if('fresh' in d){const o=begin(base(S.config.input||S.config.output));draw();try{await api('/api/config',{input:S.config.input,output:S.config.output,fresh:true,force:true},o.stop.signal)}catch(e){if(Op!==o)return;ended();draw();throw e}await refresh(o)}
    else if('allrecent' in d)openPast();
    else if('labels' in d)openLabels();
    else if(d.recent){const r=JSON.parse(d.recent);$('#in').value=r.input;$("#out").value=r.output;setPaths(true)}
    else if(d.run){const names=d.run==='new'?F.filter(f=>f.status!=='done').map(f=>f.name):[...sel];job=await api('/api/process',{folders:names});sel.clear();picking=false;watch();draw()}
    else if(d.process!==undefined){job=await api('/api/process',{folders:[d.process]});watch();location.hash='folders'}
    else if(d.again){job=await api('/api/process',{folders:JSON.parse(d.again)});watch();location.hash='folders';draw()}
    else if('cancel' in d){job=await api('/api/cancel',{});say('Stops after the current folder');draw()}
    else if('checkall' in d){const a=calm().map(f=>f.name);for(const n of a){const r=await api('/api/check',{folder:n,step:'positions',on:true});F[F.findIndex(f=>f.name===n)]=r}
      const left=F.find(f=>['live','fix'].includes(state('positions',f)));say(`Marked ${a.length} folders`);if(left)location.hash=to('positions',left.name);draw()}
    else if(d.check){const r=await api('/api/check',{folder:d.f,step:d.check,on:d.on==='1'});F[F.findIndex(f=>f.name===d.f)]=r;const on=d.on==='1';draw();say(on?'Marked as checked':'Mark removed')}
    else if(d.layer){layer=d.layer;keyCh={C1:'FITC',zC1:'FITC',C2:'TRITC',zC2:'TRITC'}[layer]||keyCh;draw()}   // a one-color layer: the slider keys change that color
    else if('zreset' in d){Z={s:1,x:0,y:0};applyZoom()}
    else if('large' in d){big=!big;draw()}
    else if(d.reload){delete LOADERR[d.reload];delete D[d.reload];load(d.reload)}
    else if('edit' in d){editing=d.edit||null;const id=d.edit||t.closest('dd,div').querySelector('input')?.id;draw();(editing?$('#'+id):$(`[data-edit="${id}"]`))?.focus()}
    else if('picking' in d){picking=d.picking==='1';sel.clear();draw();$(picking?'[data-sel]':'[data-picking]')?.focus({preventScroll:true})}
    else if(d.ex){if(Rone==null)used=null;if(Rone!==+d.ex)Z={s:1,x:0,y:0};Rone=+d.ex;draw();if(!e.detail)$(`.exone [data-ex="${d.ex}"]`)?.focus({preventScroll:true})}
    else if('exall' in d)allFour();
    else if('rangeopen' in d)await openRange();
    else if('rangecancel' in d){closeRange();draw();$('[data-rangeopen]')?.focus()}
    else if('rangeretry' in d){R=null;await loadRange()}
    else if(d.how)change({how:d.how});
    else if('rangesug' in d){clearTimeout(Rtimer);Rtyped=null;await loadRange(asked(R,'suggested_'))}
    else if('rangeuse' in d){clearTimeout(Rtimer);const v=form();if(!filled(v))return say('Use whole numbers, with black lower than full and the level from 0 to 99%',6000);Rseq++;Rbusy=Ropen=false;try{await setup({range:[+v.lo,+v.hi],...(v.rlo===undefined?{}:{red:[+v.rlo,+v.rhi],redlevel:+v.rcf}),min_size:+v.min,how:v.how,level:+v.cf})}catch(e){Ropen=true;throw e}scrollTo(0,0);$('#go')?.focus()}
    else if(d.fine){const id=t.closest('.oddr')?.id;await setup({fine:JSON.parse(d.items).map(x=>({...x,on:d.fine==='1'}))});if(id&&!e.detail)$('#'+CSS.escape(id))?.querySelector('.acts button:last-child')?.focus({preventScroll:true})}
    else if(d.ignore)await setup({ignore:{folder:d.f,item:d.id,on:d.ignore==='1'}});
    else if(d.hand)await hand(d.f,d.id,d.hand==='turn'?{turn:+d.to}:d.hand==='use'?{use:true}:{undo:true});
    else if(d.stacks){const names=d.stacks==='*'?F.filter(f=>f.stacks_missing?.length).map(f=>f.name):[d.stacks];job=await api('/api/process',{folders:names,stacks_only:true});watch();draw()}
    else if('colfind' in d){const [n,z]=shownStack();if(z)findCols([n],z.file,z.colonies?.edge)}
    else if(d.colall)findCols(F.filter(f=>f.status==='done'&&f.edges?.some(e=>e!==+d.colall)).map(f=>f.name),undefined,+d.colall);
    else if(d.colgo){const [n,z]=shownStack();if(z)pickCol((sliceAt(n,z).sel||(d.colgo>0?0:1))+ +d.colgo,true)}
    else if('adjreset' in d){resetAdj(false)}
    else if('sugapply' in d)await applySug();
    else if('sugundo' in d)await undoSug();
    else if('sugmore' in d)await openMore();
    else if('sugnote' in d){noteDone();paintSug()}
    else if(d.learnon){LEARN=await api('/api/learn',{on:d.learnon==='1'});Object.keys(SUG).forEach(k=>delete SUG[k]);$('#learnbox').outerHTML=learnBox()}
    else if(d.forgetask){forgetAsk=d.forgetask==='1';$('#learnbox').outerHTML=learnBox();$(forgetAsk?'[data-forget]':'[data-forgetask]')?.focus()}
    else if('forget' in d){LEARN=await api('/api/learn',{forget:true});forgetAsk=false;Object.keys(SUG).forEach(k=>delete SUG[k]);$('#learnbox').outerHTML=learnBox();say('Forgotten. Learning starts again from your next adjustment.',4000)}
    else if('adjall' in d){const a=adj;dropAdj();commitAdj(true,a)}
    else if(d.linesReset!==undefined){e.preventDefault();setAxes(P.kind,Object.fromEntries(LOOK[P.kind].map(k=>[k,''])));plot()}
    else if(d.p){if(d.p in AX0)setAxes(P.kind,{[d.p]:JSON.parse(d.v)});else P[d.p]=JSON.parse(d.v);try{localStorage.setItem('plot2',JSON.stringify(P))}catch(e){};plot();if(t.tagName==='A')e.preventDefault()}
    else if(d.reveal!==undefined){await api('/api/reveal',{path:d.reveal,...('exact' in d?{exact:true}:{})})}
    else if(d.store){const names=d.store==='*'?F.filter(f=>f.status==='done'&&f.saved!=='saved').map(f=>f.name):[d.store];say('Saving…',0);const r=await api('/api/save',{folders:names});F=r.folders;names.forEach(n=>delete D[n]);Object.entries(r.wrote||{}).forEach(([n,w])=>LASTSAVE[n]={...w,at:Date.now()});plotKey='';const bad=uniq(Object.values(r.failed||{}));say(bad.length?bad.join(' '):r.saved.length===1&&r.wrote?.[r.saved[0]]?`Saved ${r.saved[0]}: ${wroteText(r.wrote[r.saved[0]])}`:r.saved.length?`Saved ${plural(r.saved.length,'folder')}.${r.skipped.length?` ${r.skipped.length===1?'1 isn\'t':`${r.skipped.length} aren't`} processed yet.`:''}`:'Everything is already saved.',5000);draw()}
    else if(d.resetask){resetAsk=d.resetask==='1';draw()}
    else if(d.engine){if(!t.disabled){document.querySelectorAll('[data-engine]').forEach(b=>b.setAttribute('aria-pressed',b===t))}}
    else if(t.id==='save'||t.id==='reset'){const s=t.id==='reset'?S.defaults:{engine:$('[data-engine][aria-pressed=true]').dataset.engine};S.settings=await api('/api/settings',s);F=await api('/api/folders');D={};R=R0=Rone=Rnow=Rtyped=null;resetAsk=false;draw();say('Settings saved')}
  }catch(err){say(err.message,7000)}
});
let Rtimer=null;main.addEventListener('input',e=>{const t=e.target,k=RIN[t.id]||{rcfs:'cf',rcfs2:'rcf'}[t.id];if(k&&!t.validity.badInput)change({[k]:t.value,...(/cf$/.test(k)?{how:'fixed'}:{})})});
main.addEventListener('submit',e=>e.preventDefault());
main.addEventListener('change',e=>{const t=e.target;if(isRin(t))return;if(t.id==='cond'){const fs=F.filter(f=>f.group===t.value);t.blur();location.hash=to(t.dataset.step,(fs.find(f=>['live','fix'].includes(state(t.dataset.step,f)))||fs[0]).name);return}if(t.id==='layout'||t.dataset.part){setup(t.id==='layout'?{layout:t.value}:{names:Object.fromEntries([...document.querySelectorAll('[data-part]')].map(x=>[x.dataset.part,x.value]))}).catch(err=>{say(err.message,6000);draw()});return}if(t.id==='pfolder'){P.folder=t.value;try{localStorage.setItem('plot2',JSON.stringify(P))}catch(e){};plot();return}if(t.id==='in'||t.id==='out')setPaths();else if(t.dataset.sel){t.checked?sel.add(t.dataset.sel):sel.delete(t.dataset.sel);draw()}else if(t.id==='all'){sel=t.checked?new Set(F.map(f=>f.name)):new Set();draw()}});
// Keys: left/right folders, Enter checked + next folder, U undo, up/down captures, 1-5 layers, Z zoom
// Step 3: every image of the folder, in the order ↑ and ↓ go: a circle per capture, a square per
// z-stack. Filled = looked at, ringed = open now, dashed = retake not used. An image counts as looked
// at after a moment on screen, so passing by it doesn't count; kept with the folder's checks.
let seenTimer=null,lastCapture={};
const seenIn=name=>new Set(row(name)?.seen||[]),toSee=name=>D[name]?.summary?[...D[name].summary.filter(r=>r.use),...stacksOf(name)]:[];
const unseen=name=>{const v=seenIn(name);return toSee(name).filter(r=>!v.has(r.file))};
function strip(name,file){const v=seenIn(name),s=D[name].summary,z=stacksOf(name),onZ=z.some(r=>r.file===file);
  const sg=r=>tookSug(name,r.file);
  const dot=(r,off)=>`<button class="cd${zs(name,r.file)?' sq':''}${off?' off':''}${v.has(r.file)?' seen':''}${r.qc_flags?' bad':''}${r.file===file?' now':''}${sg(r)?' sg':''}" ${key(r)} data-open="${esc(to('images',name,r.file))}" aria-label="${esc(r.file)}${off?', retake, not used':v.has(r.file)?', looked at':', not looked at yet'}${sg(r)?', suggested setting':''}${r.qc_flags?', '+esc(flagsOf(r).map(x=>x.t).join(', ')):''}" data-tip="${esc(r.file)}${off?' (retake, not used)':v.has(r.file)?'':' (not looked at yet)'}${sg(r)?'\nSuggested setting used':''}${r.qc_flags?'\n'+esc(flagsOf(r).map(x=>x.t).join(', ')):''}"></button>`;
  const all=inOrder(name),at=all.findIndex(r=>r.file===file),key=r=>r===all[at+1]?'data-key="↓"':r===all[at-1]?'data-key="↑"':'';
  const lab=(t,on,r)=>on||!r?`<b>${t}</b>`:`<a class="act" href="#${to('images',name,r.file)}">${t}</a>`;
  if(!onZ)lastCapture[name]=file;
  const back=s.find(r=>r.file===lastCapture[name])||s[0];
  return `<div class="strip">${lab('Captures',!onZ,back)}<div class="cdots">${s.map(r=>dot(r,!r.use)).join('')}</div>${z.length?`${lab(z.length>1?'Z-stacks':'Z-stack',onZ,z[0])}<div class="cdots">${z.map(r=>dot(r)).join('')}</div>`:''}</div>`}
function watchSeen(name,file){clearTimeout(seenTimer);const f=row(name);if(RO()||!f||(f.seen||[]).includes(file))return;
  seenTimer=setTimeout(async()=>{const [v,arg]=route();if(v!=='images'||arg.split('/')[0]!==name)return;const cur=arg.split('/')[1]||D[name]?.summary?.[0]?.file;if(cur!==file)return;
    f.seen=[...(f.seen||[]),file];const el=$('.strip');if(el&&D[name]?.summary)el.outerHTML=strip(name,file);if($('#looked'))$('#looked').textContent=looked(f);
    try{const r=await api('/api/seen',{folder:name,file}),g=row(name);if(g)g.seen=[...new Set([...r.seen,...(g.seen||[])])]}catch(e){}},300)}
async function checkAndNext(){
  const [v,arg]=route(),name=arg.split('/')[0],f=row(name);if(!['positions','images'].includes(v)||!f)return;
  if(v!=='positions'&&f.status==='new')return say('Process this folder first');
  if(RO())return say("Results only: marks can't be changed",4000);
  const left=v==='images'?unseen(name).length:0;
  let noted=false;const was=f.checks[v];      // Enter on a checked one goes on
  try{if(!f.checks[v]){F[F.findIndex(x=>x.name===name)]=await api('/api/check',{folder:name,step:v,on:true});noted=left>0;say(left?`${name}: checked. ${left} ${left===1?'image':'images'} not looked at yet`:`${name}: checked`,left?5000:undefined)}
    const i=F.findIndex(x=>x.name===name),n=[...F.slice(i+1),...F.slice(0,i)].find(x=>['live','fix'].includes(state(v,x)));
    if(n)location.hash=to(v,n.name);else if(was)location.hash=nextStep(v)[0];else{draw();if(!noted)say(`Every folder is checked in this step`,4000)}}catch(err){say(err.message,6000)}
}
async function uncheck(){const [v,arg]=route(),name=arg.split('/')[0];if(!['positions','images'].includes(v)||!row(name)?.checks[v])return;try{F[F.findIndex(x=>x.name===name)]=await api('/api/check',{folder:name,step:v,on:false});draw();say(`${name}: check removed`)}catch(err){say(err.message,6000)}}
const inOrder=name=>[...(D[name]?.summary||[]),...stacksOf(name)],stacksOf=name=>(D[name]?.zstacks||[]).filter(z=>!z.error);   // as ↑ and ↓ go through them
const nearby=(name,file)=>{const s=inOrder(name),i=Math.max(0,s.findIndex(r=>r.file===file));return [s[i+1],s[i-1]].filter(r=>r&&LAYERS[layer]&&!!zs(name,r.file)===!!zs(name,file))};
function capture(d){const [v,arg]=route();if(v!=='images')return false;const [name,file]=arg.split('/'),s=inOrder(name);if(!D[name]?.summary)return false;const i=Math.max(0,s.findIndex(r=>r.file===file)),n=s[i+d];if(n)location.hash=to(v,name,n.file);return true}
addEventListener('keydown',e=>{
  // Sliders never take the keyboard: after one was used, the arrow keys still go to the next capture (↑ ↓) or folder
  // (← →), and the other keys work as anywhere else on the page.
  if(e.target.matches?.('input[type=range]')){e.target.blur();if(e.key.startsWith('Arrow')||e.key==='Home'||e.key==='End'||e.key==='PageUp'||e.key==='PageDown')e.preventDefault()}
  if(e.target.closest?.('input:not([type=range]),select,textarea,button,a,dialog')&&e.key!=='ArrowLeft'&&e.key!=='ArrowRight'||e.target.matches?.('input:not([type=range]),select,textarea')||e.metaKey||e.ctrlKey||e.altKey||e.shiftKey||e.repeat&&e.key==='Enter')return;
  const k=e.key,go=id=>{if($(id)){e.preventDefault();$(id).click()}};
  if(k==='ArrowLeft')go('#prev');else if(k==='ArrowRight')go('#next');
  else if(k==='Enter'){e.preventDefault();checkAndNext()}
  else if(k==='u'||k==='U'||k==='Backspace'){e.preventDefault();uncheck()}
  else if((k==='ArrowUp'||k==='ArrowDown')&&capture(k==='ArrowUp'?-1:1))e.preventDefault();
  else if(k.toLowerCase()==='c'&&shownStack()[1]&&colHas(shownStack()[1])){colsOn=!colsOn;draw()}
  else if((k==='['||k===']')&&shownStack()[1]){e.preventDefault();const [n,z]=shownStack();goSlice(sliceAt(n,z).z+(k===']'?1:-1))}
  else if(/^[1-7]$/.test(k)&&$('[data-layer]')){const b=document.querySelectorAll('[data-layer]')[k-1];if(b)b.click()}
  else if(k==='Escape'&&big){big=false;draw()}
  else if(k===' '&&$('#view')){e.preventDefault();big=!big;draw()}
  else if((k==='+'||k==='=')&&zoomOn()){const v=zoomOn(),r=v.getBoundingClientRect();zoomAt(v,1.5,r.left+r.width/2,r.top+r.height/2)}
  else if((k==='-'||k==='_')&&zoomOn()){const v=zoomOn(),r=v.getBoundingClientRect();zoomAt(v,1/1.5,r.left+r.width/2,r.top+r.height/2)}
  else if(k==='0'&&zoomOn()){Z={s:1,x:0,y:0};applyZoom()}
});
let lastView=route()[0],dragged=false,drag=null;
main.addEventListener('wheel',e=>{const v=e.target.closest(ZOOMS);if(!v)return;e.preventDefault();zoomAt(v,Math.exp(-e.deltaY*(e.ctrlKey?0.012:0.003)),e.clientX,e.clientY)},{passive:false});
main.addEventListener('pointerdown',e=>{const v=e.target.closest(ZOOMS);if(!v||e.button)return;drag=[e.clientX,e.clientY,Z.x,Z.y,v];dragged=false});
addEventListener('pointermove',e=>{if(!drag)return;const dx=e.clientX-drag[0],dy=e.clientY-drag[1];if(Math.abs(dx)+Math.abs(dy)>4)dragged=true;if(dragged){const w=drag[4].clientWidth;Z.x=drag[2]+dx/w;Z.y=drag[3]+dy/w;clampZ();applyZoom();drag[4].classList.add('drag')}});
addEventListener('pointerup',e=>{if(drag){const v=drag[4];v.classList.remove('drag');if(!dragged){const c=e.target.closest?.('[data-col]');if(c)pickCol(+c.dataset.col);else if(v.id){big=v.id==='view';draw()}}}drag=null;dragged=false});
main.addEventListener('click',e=>{if(e.target.id==='bigwrap'){big=false;draw()}});
addEventListener('hashchange',()=>{const v=route()[0],same=v===lastView;lastView=v;if(!same&&v==='folders')OddAll=[];draw(!same)});   // coming back to step 1: what was decided is now in its own list
// To the unusual things: first what is open, else what was marked as fine
main.addEventListener('click',e=>{const a=e.target.closest('a[href="#odd"]');if(!a)return;e.preventDefault();
  const fine=$('#fined'),to=$('#odd .oddr:not(.done)')?$('#odd'):fine?.querySelector('.oddr.done')||fine||$('#odd');if(!to)return;
  if(fine?.contains(to))fine.open=true;to.scrollIntoView({block:'start',behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'auto':'smooth'})});
// Tips: after a short rest of the pointer, so passing over the page shows nothing; at once with Tab or a tap.
// Under a word, starting where the word starts, so it never reaches over the image beside it; over a heading
// or a layer button, because what they are about is below them.
let tipOn=null,tipTimer=0;const TIP=document.getElementById('tip');   // kept here: in a dialog it is put inside it, and a redraw of the dialog takes it out
const hideTip=()=>{clearTimeout(tipTimer);tipOn=null;TIP.hidden=true;if(TIP.parentNode!==document.body)document.body.append(TIP)};
function showTip(a){clearTimeout(tipTimer);tipOn=a;const t=TIP,k=a.dataset.key;const box=a.closest('dialog[open]')||document.body;if(t.parentNode!==box)box.append(t);t.innerHTML=esc(a.dataset.tip)+(k?` ${kbd(k)}`:'');t.hidden=false;
  const r=a.getBoundingClientRect(),w=t.offsetWidth,h=t.offsetHeight,up=a.closest('.vbar,h2,h3')&&r.top>h+8||r.bottom+h+12>innerHeight;
  t.style.left=Math.max(8,Math.min(root.clientWidth-w-8,a.matches('.dfn')?r.left-11:r.left+r.width/2-w/2))+'px';t.style.top=(up?r.top-h-8:r.bottom+8)+'px'}
document.addEventListener('close',hideTip,true);   // a dialog closes: the tip goes back to the page
const tipAgain=()=>{if(tipOn)tipOn.isConnected&&tipOn.dataset.tip?showTip(tipOn):hideTip()};   // after a redraw
const tabbed=a=>a===document.activeElement&&a.matches(':focus-visible');
addEventListener('pointerover',e=>{if(e.pointerType!=='mouse'||e.buttons)return;const a=e.target.closest?.('[data-tip]');if(a===tipOn&&a)return;
  clearTimeout(tipTimer);if(!a){if(tipOn&&!tabbed(tipOn))hideTip()}else if(tipOn)showTip(a);else tipTimer=setTimeout(()=>{if(a.isConnected)showTip(a)},250)});
addEventListener('focusin',e=>{if(e.target.matches?.('[data-tip]:focus-visible'))showTip(e.target)});addEventListener('focusout',e=>{if(e.target===tipOn)hideTip()});
document.addEventListener('mousedown',e=>{if(e.target.closest('.dfn'))e.preventDefault()});   // a click on a word leaves the keys with the page
document.addEventListener('click',e=>{const a=e.target.closest?.('.dfn');if(a){e.preventDefault();showTip(a)}else hideTip()});
addEventListener('scroll',()=>{if(tipOn)tabbed(tipOn)?showTip(tipOn):hideTip()},{passive:true,capture:true});
// All keys: one line at the bottom of the window (in the large view, in its top row). It stays while you work, until ? or Esc
let keysOn=false;
function keyList(large){const [v]=route(),on=v==='images'||v==='positions',n=document.querySelectorAll('[data-layer]').length||6,it=(k,t)=>`<span>${k} ${t}</span>`,
    img=[it(kbd('↑ ↓'),'image'),it(`${kbd('1')} to ${kbd(String(n))}`,'layer'),...(shownStack()[1]?[it(kbd('[ ]'),'slice'),...(colHas(shownStack()[1])?[it(kbd('C'),'outlines')]:[])]:[]),...(v==='images'&&sugNow()?[it(kbd('S'),'suggested look (tap or hold)')]:[]),...(large&&v==='images'&&!RO()&&keyChans().length?[it(kbd('⇧↑ ⇧↓'),'brightness'),it(kbd('⇧← ⇧→'),'contrast')]:[]),large?'':it(kbd('Space'),'large view'),it('<b>Scroll</b>','zoom'),it('<b>Drag</b>','move'),it(kbd('0'),'whole image')];
  if(v==='plots')return it(kbd('O'),'hide or show the options')+it(kbd('Esc'),'close');
  if(v==='images'&&!large)return keyCols(n);
  return large?img.join(''):`${on?'':'<span>On steps 2 and 3:</span>'}${it(kbd('← →'),'folder')}${v==='positions'?'':img.join('')}${it(kbd('Enter'),'checked, next folder')}${it(kbd('U'),'undo')}`}
// step 3: in three columns, what moves, what changes the sliders and what changes the look
function keyCols(n){const row=(k,t)=>`<tr><td>${k}</td><td>${t}</td></tr>`,col=(h,rs)=>`<div><h4>${h}</h4><table>${rs.join('')}</table></div>`,z=shownStack()[1],ch=keyChans();
  return `<div class="kcols">${col('Move',[row(kbd('↑ ↓'),'capture'),row(kbd('← →'),'folder'),row(kbd('Enter'),'folder checked, next folder'),row(kbd('U'),'remove the check')])}
    ${RO()||!ch.length?'':col('Sliders',[...(ch.length>1?[row(kbd(ch.map(c=>KEYL[c]).join(' ')),'which color the keys change')]:[]),row(kbd('⇧↑ ⇧↓'),'brightness ±5'),row(kbd('⇧← ⇧→'),'contrast ±5'),row(`${kbd('⌥⇧')} + arrow`,'±1'),row(kbd('⇧0'),'reset this capture')])}
    ${col('Look',[row(`${kbd('1')}–${kbd(String(n))}`,'layer'),...(z?[row(kbd('[ ]'),`slice (${kbd('⇧')}: 5 slices)`),...(colHas(z)?[row(kbd('C'),'colony outlines')]:[])]:[]),...(sugNow()?[row(kbd('S'),`suggested look: tap to switch, or hold to peek; ${kbd('Enter')} use, ${kbd('Esc')} back`)]:[]),row(kbd('Space'),'large view'),row(`<b>Scroll</b>, ${kbd('+ − 0')}`,'zoom'),row('<b>Drag</b>','move'),...($('.facts [data-fg="leave"],.facts [data-fg="back"]')?[row(kbd('L'),'leave out of the plots, or put back')]:[]),row(kbd('?'),'this list')])}</div>`}
function drawKeys(){const l=$('#keyline');l.hidden=!keysOn||big;document.body.classList.toggle('keyson',!l.hidden);$('#keysbtn').setAttribute('aria-expanded',keysOn);
  if(keysOn)show(l,`<div class="wrap small soft keyl">${keyList()}<span class="end"><button class="text" data-keysoff>Hide</button> ${kbd('?')}</span></div>`);
  document.body.style.setProperty('--keysh',l.hidden?'':l.offsetHeight+'px')}
const toggleKeys=()=>{keysOn=!keysOn;big?draw():drawKeys()};
for(const id of ['#keysbtn','#keyline'])$(id).addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;toggleKeys();if(e.detail)b.blur()});
document.addEventListener('keydown',e=>{if(e.metaKey||e.ctrlKey||e.altKey||e.target.matches?.('input:not([type=range],[type=checkbox]),select,textarea')||$('dialog[open]'))return;
  if(e.key==='?'){e.preventDefault();toggleKeys()}
  else if(e.key==='Escape'){if(tipOn)hideTip();else if(keysOn&&!big)toggleKeys()}
  else if((e.key==='Enter'||e.key===' ')&&e.target.matches?.('.dfn')){e.preventDefault();e.stopPropagation();tipOn===e.target?hideTip():showTip(e.target)}});
addEventListener('resize',()=>requestAnimationFrame(point));
const root=document.documentElement;try{const m=localStorage.getItem('mode');if(m)root.dataset.mode=m}catch(e){}
$('#mode').onclick=()=>{const cs=getComputedStyle(root).colorScheme,dark=cs==='dark'||cs!=='light'&&matchMedia('(prefers-color-scheme:dark)').matches;root.dataset.mode=dark?'light':'dark';try{localStorage.setItem('mode',root.dataset.mode)}catch(e){}};
$('#foot').innerHTML='Runs on this computer only. <span id="ver"></span>';
refresh().then(()=>{if(job.running)watch();appLine()});
// ---------- saving plots: a name, the formats, and whether each panel gets its own file too.
// The list of saved plots comes from plots/ in the results folder, so it shows what's really there.
let SAVED=null,savedOf=null,savingNow=false;const SV={open:false,name:'',auto:'',del:'',...(()=>{try{return JSON.parse(localStorage.getItem('saveopts')||'{}')}catch(e){return {}}})()};
SV.fmts=SV.fmts||{png:true,svg:false,pdf:false};SV.panels=!!SV.panels;
const keepSV=()=>{try{localStorage.setItem('saveopts',JSON.stringify({fmts:SV.fmts,panels:SV.panels}))}catch(e){}};
async function loadSaved(){try{SAVED=await api('/api/plots/saved')}catch(e){SAVED=[]}if(route()[0]==='plots')draw()}
// The suggested name spells out the plot's settings, so two saves of the same plot with different
// choices never get the same name: e.g. "Conditions - area - dot per sample - bars for condition - dots".
function defaultName(){const o=plotOpts(P.kind),t=(FG().titles||{})[plotRes?.stem],num=v=>String(+(+v).toFixed(2));
  const y=o.ymode==='fit'?'y fit':o.ymode==='log'?'y log':o.ymode==='fixed'?`y ${num(o.ymin)} to ${o.ymax?num(o.ymax):'auto'}`:'',
    size=o.w||o.h?`${o.w?num(o.w):'auto'} x ${num(o.h||4.8)} in`:'',font=o.font?`${num(o.font)} pt`:'',leg=o.legend?o.legend==='off'?'no legend':`legend ${o.legend==='top'?'on top':'on the side'}`:'',
    look=[...['live','dead'].map(c=>[o['ls_'+c]&&LSN[o['ls_'+c]],o['mk_'+c]&&(o['mk_'+c]==='none'?'no markers':MKN[o['mk_'+c]])].filter(Boolean)).map((x,i)=>x.length?(green()?'':['live ','dead '][i])+x.join(' '):''),
      o.lw&&`${o.lw} lines`,o.ms&&`${o.ms} markers`,o.spread==='bars'?'error bars':o.spread==='none'?'no spread':'',o.err==='sem'?'SEM':''],split=o.split==='sample'?'sample':o.split?'position':'';
  const parts={days:['Over the days',o.measures==='cells'?'colonies':'area',o.dstyle,o.value==='median'?'median per sample':'',o.pvalues?'':'no p-values'],compare:['Conditions',o.measures==='cells'?'colonies':'area',`dot per ${o.unit==='folder'?'folder':'sample'}`,
      `bars for ${o.split==='sample'?'sample':o.split?'position':'condition'}`,{dots:'dots',bars:'bars',paired:'live and dead'}[o.style]],
    profile:['Center to outer',`${o.bands} bands`,split?`lines for ${split}`:`average over ${o.unit==='folder'?'folder':'sample'}`,o.units==='px'?'px':'µm',{condition:`one plot per ${split||'condition'}`,all:'all in one plot'}[o.group]],
    scatter:['Position and size',o.by==='capture'?o.folder:`by ${split||'condition'}`,o.units==='um'?'µm':'px',o.fixed?'area 0 to 800 px':green()?'all colonies':'area fit']}[o.kind];
  return [t,...parts,...(LOOK[o.kind]?look:[]),y,leg,size,font].filter(Boolean).join(' - ')}
const LSN={'-':'solid','--':'dashed',':':'dotted'},MKN={o:'dots','^':'triangles',s:'squares'};
const fileUrl=f=>'/out/'+f.split('/').map(encodeURIComponent).join('/');
const suggest=()=>(plotRes?.saved_as&&!plotRes.saved_as.old?plotRes.saved_as.name:'')||defaultName(),taken=n=>(SAVED||[]).some(e=>e.name.toLowerCase()===n.trim().toLowerCase()),
  nameNote=()=>taken(SV.name)?'<span class="warn">A saved plot already has this name. Saving replaces it.</span>':'Goes to <code>plots/</code> in the results folder, with a CSV of the numbers.';
// At the foot of the options panel, always in the same place. The form opens upward, over the options
// Plots with more than one panel can save each on its own
const onePanelEach=()=>!(P.kind==='compare'&&P.style==='paired')&&!(P.kind==='profile'&&P.group==='all'&&!green());
function saveBox(r){const a=r?.saved_as,ok=r&&!r.error;
  const status=!ok?'':!a?'Not saved yet':a.state==='saved'?`Saved as ${esc(a.name)}, ${esc(day(a.saved))}`:`<span class="warn">Changed since it was saved as ${esc(a.name)}, ${esc(day(a.saved))}</span>`;
  if(!SV.open||!ok)return `<div class="psave"><button class="btn" data-sv="open" ${ok?'':'disabled'}>${a?'Save again…':'Save…'}</button><span class="small soft" ${a?`data-tip="${esc(a.name)}"`:''}>${status}</span></div>`;
  if(plotRes&&SV.name===SV.auto)SV.name=SV.auto=suggest();   // a name that wasn't typed follows the plot
  const panels=onePanelEach();
  return `<div class="psave form"><label for="pname" class="small soft">Name</label><textarea id="pname" rows="3" spellcheck="false" aria-describedby="pname-note">${esc(SV.name)}</textarea>
    <div class="svck">${['png','svg','pdf'].map(f=>`<label><input type="checkbox" data-svf="${f}" ${SV.fmts[f]?'checked':''}>${f.toUpperCase()}</label>`).join('')}</div>
    <div class="svck"><label><input type="checkbox" data-svp ${SV.panels&&panels?'checked':''} ${panels?'':'disabled'}>Each panel as its own file too</label></div>
    <p class="small soft" id="pname-note">${nameNote()}</p>
    <div class="acts"><button class="btn" data-sv="go">${taken(SV.name)?'Replace':'Save'}</button><button class="text" data-sv="cancel">Cancel</button></div></div>`}
function savedList(){if(!SAVED)return '<p class="small soft">Looking for saved plots…</p>';
  return !SAVED.length?'<p class="small soft">None yet. Saved plots go to <code>plots/</code> in the results folder.</p>':
    SAVED.map(e=>`<div class="srow">${e.preview?`<img src="${fileUrl('plots/'+e.preview)}" alt="" loading="lazy">`:'<span class="noimg">PDF</span>'}
      <div><b>${esc(e.name)}</b><div class="small soft">${esc((e.formats||[]).map(f=>f.toUpperCase()).join(', '))}${e.panels?', each panel too':''}, ${esc(day(e.saved))}${e.old?', saved before names':''}</div>
      <div class="sacts">${SV.del===e.name?`<button class="text warn" data-svd="${esc(e.name)}" data-yes="1">Move to ${S.platform==='Windows'?'Recycle Bin':'Trash'}</button><button class="text" data-svd="">Keep</button>`:`${e.options?`<button class="text" data-svo="${esc(e.name)}">Open</button>`:''}<button class="text" data-svr="${esc(e.name)}">Show in ${fileApp()}</button><button class="text" data-svd="${esc(e.name)}">Delete</button>`}</div></div></div>`).join('')}
main.addEventListener('click',async e=>{const b=e.target.closest('[data-sv],[data-svo],[data-svr],[data-svd]');if(!b)return;const d=b.dataset;
  try{
  if(d.sv==='open'){SV.open=true;SV.name=SV.auto=suggest();draw();$('#pname')?.focus()}
  else if(d.sv==='cancel'){SV.open=false;draw();$('[data-sv="open"]')?.focus()}
  else if(d.sv==='go'){if(savingNow)return;if(!plotRes||plotRes.error)return say('Wait until the plot is drawn',3000);const name=$('#pname').value.trim();if(!name)return say('Give the plot a name first',4000);
    const formats=Object.keys(SV.fmts).filter(f=>SV.fmts[f]);if(!formats.length)return say('Choose at least one format',4000);
    savingNow=true;say('Saving…',0);const r=await api('/api/plot/save',{opts:plotRes.opts,name,formats,panels:SV.panels&&onePanelEach()});
    SV.open=false;say(`Saved ${plural(r.files.length,'file')} in plots/`,5000);delete plotCache[plotKeyOf(plotRes.opts)];plotKey='';await loadSaved();plot()}
  else if(d.svo!==undefined){const x=SAVED.find(s=>s.name===d.svo);if(!x)return;const o=x.options;
    const own=Object.keys(AX0);for(const k in o)if(!own.includes(k)&&k!=='units'&&(k!=='split'||o.kind==='compare'))P[k]=o[k];if(o.kind==='profile')P.psplit=o.split||false;if(o.kind==='scatter')P.ssplit=o.split||false;if(o.kind==='scatter'&&o.units)P.sunits=o.units;if(o.kind!=='scatter'&&o.units)P.units=o.units;if(o.kind==='profile')P.group=o.group||'channel';setAxes(o.kind,{...AX0,...Object.fromEntries(own.filter(k=>k in o).map(k=>[k,o[k]]))});
    try{localStorage.setItem('plot2',JSON.stringify(P))}catch(err){};plot().then(()=>{if($('.figure')?.getBoundingClientRect().top<0)$('.figure').scrollIntoView()});say(`Opened ${x.name}`,3000)}
  else if(d.svr!==undefined){const x=SAVED.find(s=>s.name===d.svr);if(x)await api('/api/reveal',{path:'plots/'+x.files[0]})}
  else if(d.svd!==undefined){if(d.yes){await api('/api/plots/delete',{name:d.svd});SV.del='';say(`Moved ${d.svd} to ${bin()}`,4000);delete plotCache[plotKeyOf(plotRes.opts)];plotKey='';await loadSaved();plot()}else{SV.del=d.svd;draw()}}
  }catch(err){say(err.message,6000)}finally{if(d.sv==='go')savingNow=false}});
main.addEventListener('input',e=>{if(e.target.id!=='pname')return;SV.name=e.target.value;const n=$('#pname-note'),g=$('[data-sv="go"]');if(n)n.innerHTML=nameNote();if(g)g.textContent=taken(SV.name)?'Replace':'Save'});
main.addEventListener('keydown',e=>{if(e.target.id==='pname'&&e.key==='Enter'){e.preventDefault();$('[data-sv="go"]')?.click()}else if(e.key==='Escape'&&e.target.closest('.psave.form')){e.preventDefault();$('[data-sv="cancel"]')?.click()}});
main.addEventListener('change',e=>{const t=e.target;if(t.dataset.svf){SV.fmts[t.dataset.svf]=t.checked;keepSV()}else if(t.dataset.svp!==undefined){SV.panels=t.checked;keepSV()}});

// ---------- figure settings: condition names and order, folders and captures left out, labels and
// titles. Kept in the results folder (cellpipe_figure.json), so every plot and every save uses them.
const FG=()=>S.figure||(S.figure={});
async function saveFG(f){try{S.figure=await api('/api/figure',f);draw();plot()}catch(e){say(e.message,6000)}}
const condsOf=done=>{const o=FG().order||[],k=Object.fromEntries(done.map(f=>[f.group,f.day?[f.condition,f.day]:[f.group,'']])),cmp=(x,y)=>x.localeCompare(y,undefined,{numeric:true});
  return Object.keys(k).sort((a,b)=>((o.indexOf(a)+1||99)-(o.indexOf(b)+1||99))||cmp(k[a][0],k[b][0])||cmp(k[a][1],k[b][1]))};
const openP=k=>{try{return (JSON.parse(localStorage.getItem('plotopen')||'{}'))[k]}catch(e){return false}};
// The plots this experiment has: kind, its tab, and the question it answers
const PLOTKINDS=()=>[['compare','Conditions compared','How do the conditions compare?'],['days','Over the days','How does it change over the days?'],['profile','Center to outer',green()?'Where is the stained area, from the tube center to the outer layer?':'Where are live and dead areas, from the tube center to the outer layer?'],['scatter','Position and size','Where is each colony, and how big is it?']].filter(([k])=>k==='days'?hasDays():k==='profile'?!spots():true);
// Above the plot: how many folders it is made of, what it shows and how to use it
function plotHas(r){const n=F.length,hide=FG().hide||[],hideC=FG().hide_conditions||[],miss=new Set(r?.missing||F.filter(f=>!f.plots).map(f=>f.name)),
    out=F.filter(f=>!miss.has(f.name)&&(hide.includes(f.name)||hideC.includes(f.group))),k=n-miss.size-out.length,stale=F.filter(f=>f.saved==='unsaved'&&f.changed.includes('counts')&&!miss.has(f.name)&&!out.includes(f)).map(f=>f.name);
  const why=[miss.size&&`Not saved yet: ${[...miss].join(', ')}. Save them on step 4.`,out.length&&`Left out under All plots: ${out.map(f=>f.name).join(', ')}.`].filter(Boolean).join('\n');
  return `${why?`${term(`${k} of ${plural(n,'folder')}`,why)} ${k===1?'is':'are'}`:n===1?'The folder is':`All ${n} folders are`} in the plots${stale.length?`, ${term(`${stale.length} as saved earlier`,`Changed since they were saved: ${stale.join(', ')}. The plots show what was saved. Save them again on step 4.`)}`:''}.`}
function plotLead(){const what=green()?P.measures==='cells'?'How many colonies an image has':'How much of the image is stained':P.measures==='cells'?'How many green (all stained) and red (dead) colonies an image has':'How much of the image is live and dead',
    use=' Point at a dot or bar for its numbers, click a dot to open its folder.';
  return {compare:`${what}.${use}`,days:`${what}.${use}`,
    profile:`The image in bands, from the center side on the left to the outer side. Point at a dot for its numbers.`,
    scatter:`Every colony by its place across the image and its area.`}[P.kind]}
// What is left out of every plot, in a few words
const leftOut=()=>{const f=FG(),n=[[f.hide_conditions?.length,'condition'],[f.hide?.length,'folder'],[Object.keys(f.leave_out||{}).length,'capture']].filter(([n])=>n);return n.map(([n,w])=>plural(n,w)).join(', ')};
// The options stand beside the plot, in three parts: what belongs to the plot shown, what all plots
// share, and the saved ones. Rows that don't apply are switched off instead of removed, so nothing moves.
function plotPanel(done,r,wait){const tab=openP('tab')||'this',f=FG(),nAll=[leftOut(),Object.keys(f.names||{}).length,(f.order||[]).length,Object.keys(f.colors||{}).length,Object.keys(f.labels||{}).length].filter(Boolean).length;
  return `<aside class="pset" aria-label="Plot options"><div class="seg pscope">${[['this','This plot'],['all',`All plots<i class="chg" style="visibility:${nAll?'visible':'hidden'}"></i>`],['saved','Saved'+(SAVED?.length?` <span class="num">${SAVED.length}</span>`:'')]].map(([k,t])=>`<button data-pt="${k}" aria-pressed="${k===tab}" ${k==='all'&&nAll?'data-tip="Something here was changed"':''}>${t}</button>`).join('')}</div>
  <div class="pbody" id="pset-${tab}">${tab==='all'?allOptions(done,r):tab==='saved'?savedList():thisOptions(done,r,wait)}</div>${saveBox(r)}</aside>`}
const prow=(label,c,cls='')=>`<div class="prow ${cls}"><span>${label}</span><div>${c}</div></div>`;
function thisOptions(done,r,wait){
  const seg=(k,opts,label,now=P[k],off)=>prow(label,`<div class="seg" role="group" aria-label="${label.replace(/<[^>]*>/g,'')}">${opts.map(([v,t,a])=>`<button data-p="${k}" data-v="${esc(JSON.stringify(v))}" aria-pressed="${!off&&JSON.stringify(now)===JSON.stringify(v)}" ${off?'disabled':''} ${a?`aria-label="${a}" data-tip="${a}"`:''}>${t}</button>`).join('')}</div>`);
  const byDay=done.some(f=>f.day)&&!done.some(f=>f.position);   // one folder per replicate: sample and scan folder are the same
  const why=P.unit==='sample'?"Sample is the number in the folder name: A3_P1 is condition A, sample 3, position P1. A sample's positions (A3_P1, A3_P2, A3_P3) are averaged into one dot, because they come from the same tube and aren't independent.":'Scan folder: every folder (A3_P1, A3_P2, …) is its own dot. Positions of the same sample count as separate, so the error bars can look smaller than they really are.',
    unit=(t,off)=>seg('unit',[['sample','Sample'],['folder','Scan folder']],term(t,off?'With lines for a position or a sample, each line is a mean of scan folders.':why),P.unit,off),measure=()=>seg('measures',[['area','Area'],['cells','Colonies']],'Measure');
  const ctlDays=()=>[measure(),seg('dstyle',[['lines','Lines'],['bars','Bars']],'Style'),seg('value',[['mean','Mean'],['median','Median']],term('Each sample','The mean or the median of its images.')),new Set(done.map(f=>f.day&&f.condition).filter(Boolean)).size===2?seg('pvalues',[[true,'Show'],[false,'Hide']],'p-values'):''];
  // The choice of 'Bars for', as it is on Conditions compared
  const splitSeg=(k,label,tip,off)=>seg(k,[[false,'Condition'],...(done.some(f=>f.position)?[[true,'Position']]:[]),['sample','Sample']],term(label,tip),P[k],off),
    splitWord=()=>P.psplit==='sample'?'sample':P.psplit?'position':'condition',
    groupWord=()=>`<span class="alt">${['Condition','Position','Sample'].map(w=>`<span ${w.toLowerCase()===splitWord()?'':'aria-hidden="true" hidden'}>${w}</span>`).join('')}</span>`;   // as wide as the widest, so nothing moves
  // Lines: their look, folded away under one row
  const lineOptions=()=>{const A=axes(P.kind),both=P.kind==='profile'&&P.group!=='channel'&&!green(),lk=(k,opts,label,std)=>seg(k,opts,label,A[k]||std);
    const ls=c=>lk('ls_'+c,[['-','Solid'],['--','Dashed'],[':','Dotted']],green()?'Line':cap(c)+' line',c==='dead'&&both?'--':'-'),
      mk=c=>lk('mk_'+c,[['o','●','Dots'],['^','▲','Triangles'],['s','■','Squares'],['none','None','No markers']],green()?'Markers':cap(c)+' markers',c==='dead'&&both?'^':'o');
    const rows=P.kind==='profile'?[...(green()?['live']:['live','dead']).flatMap(c=>[ls(c),mk(c)]),lk('lw',[['thin','Thin'],['normal','Normal'],['thick','Thick']],'Width','normal'),lk('ms',[['small','Small'],['normal','Normal'],['large','Large']],'Marker size','normal'),
      lk('spread',[['band','Band'],['bars','Error bars'],['none','None']],term('Spread','Around each mean: a shaded band, error bars, or nothing.'),'band'),lk('err',[['sd','SD'],['sem','SEM']],term('Spread is','SD between the samples (or folders, positions) of a line, or SEM: SD divided by the square root of n.'),'sd')]
      :[lk('lw',[['thin','Thin'],['normal','Normal'],['thick','Thick']],'Width','normal'),lk('err',[['sd','SD'],['sem','SEM']],term('Error bars','SD between samples, or SEM: SD divided by the square root of n.'),'sd')];
    const changed=(LOOK[P.kind]||[]).some(k=>A[k]);
    return `<details class="plines" data-k="plines" ${openP('plines')?'open':''}><summary>${term('Lines',P.kind==='profile'?'How the lines look. Standard: live solid with dots; where live and dead share a plot, dead dashed with triangles.':'How the lines and error bars look. The line style and marker of each condition stay as they are, so the conditions can be told apart.')}<i class="chg" style="visibility:${changed?'visible':'hidden'}"></i>${changed?'<button class="text soft" data-lines-reset>Standard</button>':''}</summary>${rows.join('')}</details>`};
  const ctl={
    compare:()=>[measure(),byDay?'':unit('Each dot is a'),seg('split',[[false,'Condition'],...(done.some(f=>f.position)?[[true,'Position']]:[]),['sample','Sample']],'Bars for'),seg('style',[['dots','Dots'],['bars','Bars'],...(green()?[]:[['paired','Live + dead']])],'Style')],
    profile:()=>[splitSeg('psplit','Lines for','One line per condition, per position of a condition (its samples averaged), or per sample (its positions averaged). The lines of one condition share its colors and differ by line and marker.'),
      seg('group',green()?[['channel','All in one'],['condition',groupWord()]]:[['channel','Live/dead'],['condition',groupWord()],['all','All']],term('Plots by',green()?`All lines in one plot, or one plot per ${splitWord()}. Each condition keeps its color.`:`Live in one plot and dead in another, one plot per ${splitWord()} with its live and dead lines, or everything in one plot. Each condition keeps its live and dead colors; where live and dead share a plot, dead is dashed with triangles.`),green()&&P.group==='all'?'channel':P.group),seg('bands',[[4,'4'],[8,'8'],[16,'16']],term('Bands','How many bands the image is divided into, from the center side to the outer side.')),unit('Average over',!!P.psplit),seg('units',[['um','µm'],['px','Pixels']],'Units'),lineOptions()],
    days:()=>[...ctlDays(),lineOptions()],
    scatter:()=>[seg('by',[['condition','All folders'],['capture','One folder']],'Panels'),splitSeg('ssplit','Panel for','With all folders: one panel per condition, per position of a condition (all its samples), or per sample (all its positions). Off with one folder, whose panels are its captures.',P.by!=='condition'),prow('Folder',`<select id="pfolder" aria-label="Folder" ${P.by==='capture'?'':'disabled'}>${done.map(f=>`<option ${f.name===P.folder?'selected':''}>${esc(f.name)}</option>`).join('')}</select>`),seg('sunits',[['px','Pixels'],['um','µm']],'Units'),green()?seg('gfixed',[[false,'All, log scale'],[true,'0 to 800 px']],'Area axis'):seg('fixed',[[true,'0 to 800 px'],[false,'Fit to the data']],'Area axis')]}[P.kind]();
  const A=axes(P.kind),num=(k,l,ph,st)=>`<input type="number" data-pp="${k}" value="${esc(A[k])}" placeholder="${ph}" step="${st}" ${/^y/.test(k)?'':'min="0"'} aria-label="${l}">`,places=legendPlaces(),
    strip=o=>JSON.stringify(Object.entries(o).filter(([k])=>!(k in AX0))),other=wait&&r?.opts&&strip(r.opts)!==strip(plotOpts(P.kind));   // the title belongs to the plot that is still shown
  return `${ctl.join('')}
    <h3>${term('Axes and size',`For this kind of plot only. ${P.kind==='scatter'?'':'A range is the same for every panel, so figures can share a scale. '}Empty fields use the lab style: 4.6 × 4.8 in panels, 14 pt text.`)}</h3>
    ${P.kind!=='scatter'?seg('ymode',[['zero','From 0'],['fit','Fit'],['log','Log'],['fixed','Fixed']],'Y axis',A.ymode)+prow('Range',`<span class="pnum">${num('ymin','Y axis from','0','any')}<span>to</span>${num('ymax','Y axis to','auto','any')}</span>`,A.ymode==='fixed'?'':'idle'):''}
    ${seg('legend',places||[['top','Top'],['side','Side']],'Legend',legendNow(),!places)}
    ${prow('Panel size',`<span class="pnum">${num('w','Panel width in inches','auto','0.1')}<span>×</span>${num('h','Panel height in inches','4.8','0.1')}<span>in</span></span>`)}
    ${P.kind==='compare'&&P.style==='paired'?'':prow('Per row',`<span class="pnum">${num('cols','Plots per row','auto','1')}<span>plots</span></span>`)}
    ${prow('Text size',`<span class="pnum">${num('font','Text size in points','14','1')}<span>pt</span></span>`)}
    ${prow('Title',`<input data-fg="title" data-s="${esc(r?.stem||'')}" value="${esc((f=>f[r?.stem]||'')(FG().titles||{}))}" placeholder="None" aria-label="Title of this plot" ${r?.stem&&!other?'':'inert'}>`)}`}
function allOptions(done,r){
  const f=FG(),names=f.names||{},hide=new Set(f.hide||[]),hideC=new Set(f.hide_conditions||[]),lo=f.leave_out||{},conds=condsOf(done),labs=r?.labels||[],L=f.labels||{};
  const rows=[...labs].sort((a,b)=>(a.where[0]==='Y'?0:1)-(b.where[0]==='Y'?0:1)||a.where.localeCompare(b.where,undefined,{numeric:true}));
  // one live and one dead color per condition, the same in every plot; with days, one per condition on every day
  const lineConds=[...new Set(done.map(x=>x.day&&x.condition).filter(Boolean))].sort();
  const C=f.colors||{},eff=r?.colors||{},swatch=(c,ch,t)=>`<input type="color" data-fg="color" data-c="${esc(c)}" data-ch="${ch}" value="${esc((C[c]||{})[ch]||eff[c]?.[ch]||'#888888')}" aria-label="${t} color for ${esc(names[c]||c)}" data-tip="${t}">`;
  return `<h3>${term('Conditions and folders',`Untick a condition or click a folder to leave it out. Type a name to show instead. This only changes the plots; the results stay as they are, and saved plots list what was left out. To leave out one capture, open it on step 3 and choose Leave this capture out of the plots.${hasDays()?' To rename a line in the plot over the days, use Labels below.':''}`)}</h3>
    ${conds.map((c,i)=>`<div class="pcond${hideC.has(c)?' off':''}"><input type="checkbox" id="pc-${i}" data-fg="cond" data-c="${esc(c)}" ${hideC.has(c)?'':'checked'} aria-label="Include condition ${esc(c)}"><label for="pc-${i}" title="${esc(c)}">${esc(c)}</label>
      <input class="nm" data-fg="name" data-c="${esc(c)}" value="${esc(names[c]||'')}" placeholder="Same name" aria-label="Name for condition ${esc(c)}">
      <span class="ord"><button class="text" data-fg="move" data-c="${esc(c)}" data-d="-1" style="visibility:${i?'visible':'hidden'}" aria-label="Move ${esc(c)} earlier">↑</button><button class="text" data-fg="move" data-c="${esc(c)}" data-d="1" style="visibility:${i<conds.length-1?'visible':'hidden'}" aria-label="Move ${esc(c)} later">↓</button></span>
      <span class="chips">${done.filter(x=>x.group===c).map(x=>`<button class="chip" data-fg="folder" data-f="${esc(x.name)}" aria-pressed="${!hide.has(x.name)}">${esc(x.name)}</button>`).join('')}</span></div>`).join('')}
    ${Object.keys(lo).length?`<div class="small plo"><span class="soft">Captures left out on step 3</span>${Object.entries(lo).map(([k,v])=>`<div><span>${esc(k.replace('/',' '))}${v?` (${esc(v)})`:''}</span><button class="text" data-fg="back" data-k="${esc(k)}">Put back</button></div>`).join('')}</div>`:''}
    <h3>${term('Colors',"Used in every plot of this experiment. Plots you've already saved keep their colors until you save them again.")}</h3>
    ${(lineConds.length?lineConds:conds.filter(c=>!hideC.has(c))).map(c=>prow(`<b>${esc(names[c]||c)}</b>`,`<span class="pcol">${green()?'':'<span>Live</span>'}${swatch(c,'live',green()?'Stained':'Live')}${green()?'':`<span>Dead</span>${swatch(c,'dead','Dead')}`}<button class="text" data-fg="color-reset" data-c="${esc(c)}" style="visibility:${C[c]?'visible':'hidden'}" aria-label="Standard colors for ${esc(names[c]||c)}">Standard</button></span>`)).join('')}
    ${rows.length?`<h3>${term('Labels','A changed label is used in every plot that has it. Empty keeps the standard text. The title is for one plot only, under This plot.')}</h3>
    ${rows.map(u=>prow(esc(u.where.replace(/, (panel|line)/,'$&').replace('Y axis, panel','Y, panel').replace('Legend, line','Legend')),`<input data-fg="label" data-t="${esc(u.text)}" value="${esc(L[u.text]||'')}" placeholder="${esc(u.text)}" aria-label="${esc(u.where)}, standard text ${esc(u.text)}: your text" ${L[u.text]?`data-tip="Standard: ${esc(u.text)}"`:''}>`)).join('')}`:''}`}
// The numbers of the plot: beside it when there is room, else below. What is the same in every row is said once on top
const COLS={sd:'SD',sem:'SEM',p_between_conditions:'p',mean_pct_of_band:'mean, % of band'};
function numbersBox(r){const t=r.table;if(!t?.length)return '';const first=['measure','area'].find(k=>k in t[0]),groups=first?uniq(t.map(x=>x[first])):[''],
    keys=Object.keys(t[0]).filter(k=>k!==first&&!(k==='cells'&&uniq(t.map(x=>x[k])).length===1)&&!(k==='p_between_conditions'&&t.every(x=>x[k]==null))).sort((a,b)=>(a==='values')-(b==='values'));
  return `<section class="nums" aria-label="The numbers in this plot"><h3>The numbers in this plot</h3><div class="numt">${groups.map(g=>`<table class="small"><thead>${first?`<tr><th colspan="${keys.length}">${esc(cap(String(g)))}</th></tr>`:''}<tr>${keys.map(k=>`<th>${esc(COLS[k]||k.replace(/_/g,' '))}</th>`).join('')}</tr></thead><tbody>${t.filter(x=>!first||x[first]===g).map(x=>`<tr>${keys.map(k=>`<td class="num${k==='values'?' wide':''}">${esc(x[k]??'–')}</td>`).join('')}</tr>`).join('')}</tbody></table>`).join('')}</div></section>`}
// The plot has a real size on paper. When it is shown smaller (or larger, without the options), the line above says by how much
function plotScale(){const g=$('.pout .figure svg'),o=$('#pscale');if(!o)return;const w=parseFloat(g?.getAttribute('width')),h=parseFloat(g?.getAttribute('height'));
  // without the options the plot may grow until it fills the height of the window
  if(g){const f=g.closest('.figure'),full=!!g.closest('.full');g.style.width=full?Math.round(w*96/72*Math.max(1,(innerHeight-f.getBoundingClientRect().top-scrollY-44)/(h*96/72)))+'px':''}
  const off=z=>Math.abs(z-1)>.015,z=g?g.clientWidth/(w*96/72):1;     // clientWidth: the size shown, without a zoom
  $('#pinch').textContent=w?`${(w/72).toFixed(1)} × ${(h/72).toFixed(1)} in${off(z)?', ':''}`:'';o.innerHTML=w&&off(z)?`<span>shown at </span>${Math.round(z*100)}%`:'';$('[data-print]').style.visibility=w&&off(z)?'visible':'hidden'}
addEventListener('resize',()=>requestAnimationFrame(plotScale));
// A smaller plot makes the page shorter. When the page is scrolled it keeps enough height to stay where it is
function keepPlace(){const w=$('.pwork');main.style.setProperty('--keep',w&&scrollY?Math.round(innerHeight-w.getBoundingClientRect().top-$('#foot').offsetHeight-40)+'px':'0px')}
function printSize(on){const b=$('#figbig');if(!on){if(!b)return;b.remove();document.querySelectorAll('body>.wrap,#track').forEach(x=>x.inert=false);document.body.classList.remove('noscroll');$('[data-print]')?.focus({preventScroll:true});return}
  if(b||!plotRes?.svg)return;const d=document.createElement('div');d.id='figbig';d.innerHTML=`<div class="fbtop"><span class="soft small">At print size</span><button class="btn quiet little" data-printclose>Close <kbd>Esc</kbd></button></div><div class="fbscroll" tabindex="0"><figure class="figure">${plotRes.svg}</figure></div>`;
  document.body.append(d);document.body.classList.add('noscroll');document.querySelectorAll('body>.wrap,#track').forEach(x=>x.inert=true);hookFigure($('#figbig .figure'));
  d.onclick=e=>{if(e.target.closest('[data-printclose]')||e.target.className==='fbscroll')printSize(false)};d.querySelector('button').focus()}
addEventListener('keydown',e=>{if(e.key==='Escape'&&$('#figbig')){e.preventDefault();e.stopImmediatePropagation();printSize(false)}},true);
addEventListener('hashchange',()=>printSize(false));
const keep=o=>{try{localStorage.setItem('plotopen',JSON.stringify({...JSON.parse(localStorage.getItem('plotopen')||'{}'),...o}))}catch(err){}};
const hideOpts=()=>{keep({noopts:!openP('noopts')});draw()};
main.addEventListener('click',e=>{if(e.target.closest('[data-popts]'))hideOpts()});
addEventListener('keydown',e=>{if((e.key==='o'||e.key==='O')&&!e.metaKey&&!e.ctrlKey&&!e.altKey&&route()[0]==='plots'&&$('#popts')&&!$('#figbig')&&!$('dialog[open]')&&!e.target.matches?.('input:not([type=checkbox]),select,textarea'))hideOpts()});
main.addEventListener('click',e=>{const b=e.target.closest('[data-pt],[data-print]');if(!b)return;if('print' in b.dataset)return printSize(true);
  keep({tab:b.dataset.pt,noopts:false});draw()});
function leaveOut(name,file){const k=`${name}/${file}`,lo=FG().leave_out||{};
  if(k in lo)return `<div><h3>Plots</h3><p class="small warn">Left out of the plots${lo[k]?`: ${esc(lo[k])}`:''}.</p><p class="small"><button class="text" data-fg="back" data-k="${esc(k)}">Put it back</button></p></div>`;
  return `<div class="loask"><h3>Plots</h3><p class="small"><button class="text" data-fg="leave" data-k="${esc(k)}">Leave this capture out of the plots</button></p></div>`}
main.addEventListener('click',e=>{const t=e.target.closest('[data-fg]');if(!t||t.tagName==='INPUT')return;const d=t.dataset,f=structuredClone(FG());
  if(d.fg==='folder'){const h=new Set(f.hide||[]);h.has(d.f)?h.delete(d.f):h.add(d.f);f.hide=[...h];saveFG(f)}
  else if(d.fg==='move'){const done=F.filter(x=>x.plots),o=condsOf(done),i=o.indexOf(d.c),j=i+(+d.d);if(j<0||j>=o.length)return;[o[i],o[j]]=[o[j],o[i]];f.order=o;saveFG(f)}
  else if(d.fg==='color-reset'){delete (f.colors||{})[d.c];saveFG(f)}
  else if(d.fg==='back'){delete (f.leave_out||{})[d.k];saveFG(f)}
  else if(d.fg==='leave'){const box=t.closest('p');box.innerHTML=`<input data-fg="reason" data-k="${esc(d.k)}" placeholder="Why (optional), e.g. out of focus" aria-label="Why leave it out" style="width:100%;margin-bottom:8px"><button class="btn" data-fg="leave-ok" data-k="${esc(d.k)}">Leave out</button> <button class="text" data-fg="cancel">Cancel</button>`;box.querySelector('input').focus()}
  else if(d.fg==='leave-ok'){const r=t.closest('p').querySelector('input');(f.leave_out||(f.leave_out={}))[d.k]=r.value.trim();saveFG(f).then(()=>say('Left out of the plots'))}
  else if(d.fg==='cancel')draw()});
main.addEventListener('click',e=>{if(e.target.closest('[data-beside]')){editing=null;setPaths(false,true)}});
main.addEventListener('click',e=>{const b=e.target.closest('[data-place]');if(!b||!pathWarn?.places)return;const all=b.dataset.place==='all',p=all?pathWarn.input:pathWarn.places[+b.dataset.place].path;pathWarn=null;if(!$('#in')){editing='in';draw()}$('#in').value=p;if($('#out'))$('#out').value='';setPaths(false,false,all)});
main.addEventListener('click',e=>{const b=e.target.closest('[data-pw]');if(!b||!pathWarn)return;const w=pathWarn;
  if(b.dataset.pw==='new'){pathWarn=null;draw();$('#in').value=w.input;$('#out').value=w.free;setPaths()}
  else if(b.dataset.pw==='anyway'){pathWarn=null;draw();$('#in').value=w.input;$('#out').value=w.output;setPaths(true)}
  else{pathWarn=null;draw();say('Kept your folders as they were',4000)}});
main.addEventListener('keydown',e=>{const t=e.target;if(t.dataset?.fg==='reason'&&e.key==='Enter'){e.preventDefault();t.parentElement.querySelector('[data-fg="leave-ok"]').click()}else if(t.dataset?.fg==='reason'&&e.key==='Escape')draw()});
main.addEventListener('change',e=>{const t=e.target,d=t.dataset;
  if(d.pp){const a=axes(P.kind),y=/^ym(in|ax)$/.test(d.pp);setAxes(P.kind,{[d.pp]:t.value,...(y?{ymode:t.value?'fixed':a.ymode==='fixed'&&!a[d.pp==='ymin'?'ymax':'ymin']?'zero':a.ymode}:{})});draw();plot();return}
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
function hookFigure(fig=$('.pout .figure')){const r=plotRes;plotScale();if(fig&&fig===$('.pout .figure')){if(r!==pzFor){PZ={s:1,x:0,y:0};pzFor=r}pzApply()}if(fig)fig.onpointermove=fig.onpointerleave=fig.onclick=null;if(!fig||!r?.marks?.length)return;
  const ms=r.marks.map(m=>({...m,el:fig.querySelector('#'+CSS.escape(m.id))})).filter(m=>m.el),t=TIP;let cur=null;
  const find=(x,y)=>{let best=null,bd=12;for(const m of ms)if(m.kind==='dot'){const b=m.el.getBoundingClientRect(),dd=Math.hypot(x-b.left-b.width/2,y-b.top-b.height/2);if(dd<bd){bd=dd;best=m}}
    if(best)return best;for(const m of ms)if(m.kind==='bar'){const b=m.el.getBoundingClientRect();if(x>=b.left-3&&x<=b.right+3&&y>=b.top-5&&y<=b.bottom+5)return m}return null};
  fig.onpointermove=e=>{if(pzDrag?.moved)return;const m=find(e.clientX,e.clientY);if(m!==cur){cur=m;ms.forEach(x=>x.el.classList.toggle('hot',x===m));fig.style.cursor=m?.open?'pointer':''}
    if(!m){t.hidden=true;return}t.textContent=m.tip+(m.open?`\nClick to open ${m.open} on step 3`:'');t.hidden=false;
    const b=m.el.getBoundingClientRect(),w=t.offsetWidth,h=t.offsetHeight;t.style.left=Math.max(8,Math.min(innerWidth-w-8,b.left+b.width/2-w/2))+'px';t.style.top=(b.top-h-10<8?b.bottom+10:b.top-h-10)+'px'};
  fig.onpointerleave=()=>{cur=null;t.hidden=true;fig.style.cursor='';ms.forEach(x=>x.el.classList.remove('hot'))};
  fig.onclick=()=>{if(pzDragged)return;if(cur?.open){t.hidden=true;location.hash=to('images',cur.open)}}}

// Zoom into the plot on step 5: pinch, or ⌘ (Ctrl) and scroll, at the pointer; drag moves it when zoomed in; a double
// click or Reset shows it whole. Plain scrolling still scrolls the page. Tooltips and clicks on dots work as before:
// they find the dots where they are drawn, and a drag is never taken for a click.
let PZ={s:1,x:0,y:0},pzFor=null,pzDrag=null,pzDragged=false,pzPinch=1;
const pzSvg=()=>$('.pout .figure svg');
function pzApply(){const g=pzSvg(),f=g?.closest('.figure');if(!g)return;const w=g.clientWidth,h=g.clientHeight;
  PZ.s=Math.min(8,Math.max(1,PZ.s));PZ.x=Math.min(0,Math.max(1-PZ.s,PZ.x));PZ.y=Math.min(0,Math.max((1-PZ.s)*h/w,PZ.y));
  const on=PZ.s>1.01;g.style.transformOrigin='0 0';g.style.transform=on?`translate(${PZ.x*w}px,${PZ.y*w}px) scale(${PZ.s})`:'';
  f.classList.toggle('pzoomed',on);const o=$('#pzoom');if(o)o.innerHTML=on?`${PZ.s.toFixed(1)}× <button class="text" data-pzreset data-tip="The whole plot">Reset</button>`:''}
function pzAt(f,cx,cy){const g=pzSvg();if(!g)return;const w=g.clientWidth,b=g.getBoundingClientRect(),left=b.left-PZ.x*w,top=b.top-PZ.y*w,
  px=(cx-left)/w,py=(cy-top)/w,s2=Math.min(8,Math.max(1,PZ.s*f)),k=s2/PZ.s;PZ.x=px-(px-PZ.x)*k;PZ.y=py-(py-PZ.y)*k;PZ.s=s2;TIP.hidden=true;pzApply()}
main.addEventListener('wheel',e=>{if(!(e.ctrlKey||e.metaKey)||!e.target.closest('.pout .figure'))return;e.preventDefault();
  pzAt(Math.exp(-e.deltaY*(e.ctrlKey&&!e.metaKey?0.012:0.003)),e.clientX,e.clientY)},{passive:false});      // a trackpad pinch comes as Ctrl and scroll
main.addEventListener('gesturestart',e=>{if(e.target.closest?.('.pout .figure')){e.preventDefault();pzPinch=1}});     // Safari's pinch
main.addEventListener('gesturechange',e=>{if(!e.target.closest?.('.pout .figure'))return;e.preventDefault();pzAt(e.scale/pzPinch,e.clientX,e.clientY);pzPinch=e.scale});
main.addEventListener('pointerdown',e=>{const f=e.target.closest('.pout .figure');pzDragged=false;if(!f||PZ.s<=1.01||e.button)return;
  pzDrag={x:e.clientX,y:e.clientY,px:PZ.x,py:PZ.y,moved:false,id:e.pointerId}});
addEventListener('pointermove',e=>{const d=pzDrag;if(!d||e.pointerId!==d.id)return;const g=pzSvg();if(!g)return;
  if(!d.moved&&Math.hypot(e.clientX-d.x,e.clientY-d.y)<4)return;d.moved=true;TIP.hidden=true;g.closest('.figure').classList.add('pzdrag');
  const w=g.clientWidth;PZ.x=d.px+(e.clientX-d.x)/w;PZ.y=d.py+(e.clientY-d.y)/w;pzApply()});
addEventListener('pointerup',e=>{if(!pzDrag)return;pzDragged=pzDrag.moved;pzDrag=null;$('.pout .figure')?.classList.remove('pzdrag')});
main.addEventListener('dblclick',e=>{if(e.target.closest('.pout .figure')&&PZ.s>1.01){PZ={s:1,x:0,y:0};pzApply()}});
main.addEventListener('click',e=>{if(e.target.closest('[data-pzreset]')){PZ={s:1,x:0,y:0};pzApply()}});
addEventListener('resize',()=>requestAnimationFrame(pzApply));


// What was done lately, for a report: pages opened, buttons and sliders by their own names. Never what was typed
const TRAIL=[],T0=Date.now(),trail=t=>{const l=TRAIL[TRAIL.length-1];if(l&&l.t===t)return void(l.at=Date.now());TRAIL.push({t,at:Date.now()});TRAIL.splice(0,TRAIL.length-12)};
const called=b=>(b.getAttribute('aria-label')||b.textContent||b.dataset.tip||b.id||'').replace(/\s+/g,' ').trim().slice(0,60);
const where=()=>{const [v,arg='']=route(),s=STEPS.find(x=>x.id===v);return `Opened ${s?'step '+s.n:v}${arg?', '+arg.replace('/',', '):''}`};
trail(where());addEventListener('hashchange',()=>trail(where()));
document.addEventListener('click',e=>{const b=e.target.closest?.('button,summary,a.btn,[role=button]');if(b&&!b.closest('#report')&&b.id!=='bugbtn'&&called(b))trail(`Clicked “${called(b)}”`)},true);
document.addEventListener('change',e=>{const t=e.target;if(t.closest?.('#report')||!t.matches?.('select,input[type=range],input[type=checkbox]'))return;
  const n=called(t)||(t.labels?.[0]?called(t.labels[0]):'')||t.id;trail(`Set “${n}” to ${t.type==='checkbox'?(t.checked?'on':'off'):t.matches('select')?t.selectedOptions[0]?.textContent.trim().slice(0,40):t.value}`)},true);
const steps=()=>TRAIL.map(x=>{const s=Math.round((Date.now()-x.at)/1000);return `${x.t}, ${s<90?s+' s':Math.round(s/60)+' min'} ago`});

// ---------- Report a problem: the person writes what happened, sees what goes with it, and opens GitHub's own
// page for a new issue with that filled in. The app sends nothing itself. The sentence stays until it is used.
const REP={say:'',facts:'',name:false,url:''};
function openNow(){const [v,arg='']=route(),[name,file]=arg.split('/');return row(name)?[name,file||v==='images'&&D[name]?.summary?.[0]?.file].filter(Boolean):[]}
const repBody=()=>`**What happened**\n\n${REP.say.trim()}\n\n**About the app**\n\n${REP.facts.trim()}`;
async function openReport(){const g=$('#report'),[v]=route(),st=STEPS.find(s=>s.id===v),n=navigator.userAgent.match(/(Edg|Firefox|Chrome|Version)\/[\d.]+/);
  const [fo='',fi='']=openNow();REP.open=[fo,fi].filter(Boolean).join(', ');REP.name=false;
  const page={step:st?`Step ${st.n}, ${st.name}`:cap(v),layer:v==='images'?LAYERS[layer]?.[0]:'',window:`${innerWidth} x ${innerHeight}`,browser:n?n[0].replace('Version','Safari').replace('Edg/','Edge/').replace('/',' '):''};
  try{const r=await api('/api/report',{page,problems:PROBLEMS,steps:steps(),folder:fo,file:fi});REP.facts=r.text;REP.url=r.url}catch(e){return say(e.message,6000)}
  g.innerHTML=`<h2 id="report-t">Report a problem</h2>
  <label for="repsay">What went wrong? One sentence is enough.</label><textarea id="repsay" rows="2" placeholder="For example: the image didn't change when I moved the slider">${esc(REP.say)}</textarea>
  <details><summary>See what goes with it</summary><p class="small soft">Your last steps, the settings, recent errors and how the open folder was read. No counts or other results. You can change the text.</p><textarea id="repfacts" class="facts" rows="11" spellcheck="false" aria-label="What goes with the report">${esc(REP.facts)}</textarea>
  ${REP.open?`<label class="chk small"><input type="checkbox" id="repname"> Say which one is open: ${esc(REP.open)}</label>`:''}</details>
  <p class="small soft">This opens GitHub with everything filled in, and you send it there. You need a GitHub account, and <b>everyone can read it</b>. Paths and the names of folders and scans are left out.</p>
  <div class="actions"><button class="btn" id="repgo" ${REP.say.trim()?'':'disabled'}>Open on GitHub</button><button class="act" id="repcopy" ${REP.say.trim()?'':'disabled'}>Copy the report</button><button class="text" id="repno">Cancel</button></div>`;
  if(!g.open)g.showModal();$('#repsay').focus()}
$('#bugbtn').addEventListener('click',e=>{hideTip();openReport()});
$('#report').addEventListener('input',e=>{const t=e.target;
  if(t.id==='repsay'){REP.say=t.value;$('#repgo').disabled=$('#repcopy').disabled=!t.value.trim()}
  else if(t.id==='repfacts')REP.facts=t.value;
  else if(t.id==='repname'){const l=`- Open: ${REP.open}`,f=$('#repfacts');REP.facts=t.checked?`${l}\n${REP.facts}`:REP.facts.split('\n').filter(x=>x!==l).join('\n');f.value=REP.facts}});
$('#report').addEventListener('click',async e=>{const g=$('#report'),b=e.target.closest('button');if(!b)return;
  if(b.id==='repno')return g.close();
  if(b.id==='repcopy'){try{await navigator.clipboard.writeText(repBody());say('Copied. Paste it into a message or an email',5000)}catch(x){say('The browser didn\'t allow copying. Select the text instead',5000)}return g.close()}
  if(b.id==='repgo'){const t=REP.say.trim().split('\n')[0],title=t.length>80?t.slice(0,79)+'…':t;let body=repBody();
    while(encodeURIComponent(body).length>6500)body=body.slice(0,-200);     // longer addresses are refused
    window.open(`${REP.url}?title=${encodeURIComponent(title)}&body=${encodeURIComponent(body)}`,'_blank','noopener');REP.say='';g.close()}});

// ---------- updates: the app looks for a newer release on GitHub, and installs it when asked.
let U=null,updating=false,lookedUp=null;     // lookedUp: when the person last looked for an update, and what came out
function updateBox(){return `<section class="part" id="updbox"><h2>Version and updates</h2><p class="small">You have version ${esc(U?.version||'')}. The app looks for a newer one when you open it.</p>
  <div class="actions"><button class="btn quiet" id="updcheck2" ${lookedUp==='…'?'disabled':''}>Check for updates</button>${U?.newer?`<button class="btn" id="updshow">See version ${esc(U.latest)}</button>`:''}<span class="small soft" role="status">${lookedUp==='…'?'Checking…':lookedUp?esc(lookedUp):''}</span></div></section>`}
const drawUpdateBox=()=>{const b=$('#updbox');if(b)b.outerHTML=updateBox()};
async function checkUpdate(now){
  try{U=await api('/api/update'+(now?'?now=1':''))}catch(e){if(now){lookedUp=null;say(e.message,5000);drawUpdateBox()}return}
  if(now)lookedUp=U.newer?`Version ${U.latest} is available.`:U.error?"Couldn't reach GitHub. Check the internet connection.":`You have the newest version. Checked at ${new Date().toLocaleTimeString([],{hour:'numeric',minute:'2-digit'})}.`;
  drawUpdateBox();
  $('#upd').hidden=!U.newer;
  $('#ver').innerHTML=`Version ${esc(U.version)}. <button class="text" id="updcheck">Check for updates</button>`;
  let seen='';try{seen=localStorage.getItem('updseen')}catch(e){}
  const l=U.last,key=l?`${l.from}>${l.to}:${l.state}`:'';
  if(l&&key!==seen&&l.state!=='trying'){try{localStorage.setItem('updseen',key)}catch(e){}
    say(l.state==='done'?`Updated to version ${l.to}`:`Version ${l.to} didn't start, so the app went back to version ${U.version}`,8000)}
  if(now)U.newer?showUpdate():$('#updbox')?say(''):say(U.error?"Couldn't reach GitHub. Check the internet connection.":'You have the newest version',5000)}
// what's new in every version since this one, newest first; past four, the newest three and the rest behind a click
const noteList=n=>n.length?`<ul class="small">${n.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>`:'';
function updateNotes(){const V=U.versions?.length?U.versions:[{version:U.latest,notes:U.notes||[]}],many=V.length>4;
  if(V.length===1)return noteList(V[0].notes);
  return `<div class="updnotes">${V.map((v,i)=>`<div${many&&i>=3?' class="updold" hidden':''}><h3>Version ${esc(v.version)}</h3>${noteList(v.notes)}</div>`).join('')}
    ${many?`<button class="text" id="updmore">and ${V.length-3} earlier versions</button>`:''}</div>`}
function showUpdate(msg){const d=$('#update'),n=U.versions?.length||1;
  d.innerHTML=`<h2 id="update-t" style="margin-bottom:4px">Version ${esc(U.latest)} is available</h2><p class="small soft">You have version ${esc(U.version)}.${n>1?` What's new in the ${n} versions since:`:''}</p>
  ${updateNotes()}
  <p class="small soft">Your scans, results and chosen folders stay as they are. The app restarts and this page reloads by itself.</p>
  <p class="small" id="updmsg" role="status">${msg?`<span class="warn">${esc(msg)}</span>`:U.blocked?esc(U.blocked):''}</p>
  <div class="actions"><button class="btn" id="updgo" ${U.blocked?'disabled':'autofocus'}>Update</button><button class="text" id="updno">Not now</button></div>`;
  if(!d.open)d.showModal()}
async function runUpdate(){if(updating)return;updating=true;const from=U.version,m=$('#updmsg');
  $('#updgo').disabled=true;$('#updno').hidden=true;m.innerHTML=`${SPIN} Downloading`;
  try{await api('/api/update',{})}catch(e){updating=false;return showUpdate(e.message)}
  const t=Date.now(),to=U.latest;let down=false;
  const tell=()=>{const s=Math.round((Date.now()-t)/1000);m.innerHTML=`${SPIN} Installing version ${esc(to)} and starting it, ${s} second${s===1?'':'s'} so far. ${s<60?'Usually 10 to 60 seconds.':s<180?"Still working. The app's terminal window shows what it is doing.":"This takes longer than usual. Look at the app's terminal window; if it has closed, start the app again."}`};tell();const tick=setInterval(tell,1000);
  const wait=async()=>{let u=null;try{u=await api('/api/update')}catch(e){down=true}
    if(u&&u.last?.state!=='trying'&&(u.version!==from||down)){clearInterval(tick);return location.reload()}
    setTimeout(wait,1000)};setTimeout(wait,1500)}
$('#update').addEventListener('cancel',e=>{if(updating)e.preventDefault()});
document.addEventListener('click',e=>{const t=e.target.closest('#upd,#updcheck,#updcheck2,#updshow,#updgo,#updno,#updmore');if(!t)return;
  if(t.id==='updmore'){document.querySelectorAll('#update .updold').forEach(x=>x.hidden=false);t.remove()}else if(t.id==='upd'||t.id==='updshow')showUpdate();else if(t.id==='updcheck2'){lookedUp='…';drawUpdateBox();checkUpdate(true)}else if(t.id==='updcheck'){say('Checking…',0);checkUpdate(true)}else if(t.id==='updgo')runUpdate();else $('#update').close()});
checkUpdate();
// ---------- Quit, and the app in Applications (Mac) or the Start menu (Windows). Started from there, the app has no window
// to close, so the top bar stops it. The footer points to it until the app is started from there.
const appPlace=()=>S?.platform==='Windows'?'the Start menu':'Applications';
function appLine(){const a=S?.launcher;if(!a||a.from_app||$('#appline'))return;
  $('#foot').insertAdjacentHTML('beforeend',`<span id="appline"> Open it from ${appPlace()} next time. <button class="text" id="appshow">Show in ${fileApp()}</button></span>`)}
async function quitApp(force){let r;
  try{r=await fetch('/api/quit',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(force?{force:true}:{})})}catch(e){return showStopped()}
  if(r.status===409){const d=$('#quitask');d.innerHTML=`<h2 id="quitask-t">Processing is still running</h2><p class="small">Quit anyway? The folder being processed stops and has to be processed again. Folders already done are kept.</p>
    <div class="actions"><button class="btn" id="quitgo">Quit anyway</button><button class="text" id="quitno">Keep running</button></div>`;if(!d.open)d.showModal();return}
  if(!r.ok)return say((await r.json().catch(()=>({}))).error||"The app couldn't be stopped.",5000);
  showStopped()}
function showStopped(){stopped=true;$('#down').hidden=true;$('#track').hidden=true;document.querySelectorAll('dialog[open]').forEach(d=>d.close());
  main.innerHTML=`<h1 class="say">The app has stopped <span>You can close this tab. To start it again, ${S?.launcher?`open Microscopy Image Processing from ${appPlace()}.`:S?.platform==='Windows'?'double-click Start.bat.':'double-click Start.command in the app\'s folder.'}</span></h1>`}
document.addEventListener('click',async e=>{const t=e.target.closest('#quit,#quitgo,#quitno,#appshow');if(!t)return;
  if(t.id==='quit')quitApp();else if(t.id==='quitgo')quitApp(true);else if(t.id==='quitno')$('#quitask').close();
  else try{await api('/api/reveal',{launcher:true})}catch(err){say(err.message)}});
}
