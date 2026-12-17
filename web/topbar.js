// The row of steps (#track) gets out of the way on every step once the page is scrolled down. At the top of
// the page it always stays. Further down it rolls up when nobody has used it for a while, and comes back when
// it is asked for: scrolling up on purpose, the pointer at the top edge, Tab into it, another step, or getting
// back to the top of the page. Work on the page (keys, zoom, sliders,
// redraws, the app's own scroll corrections) is neither: it doesn't keep the bar and doesn't call it.
{
const REST=3000,      // ms without use of the bar before it goes
  UP=120,             // px of scrolling up, in one go, that brings it back
  PAUSE=1500,         // ms without scrolling up that end "one go"
  EDGE=8,DWELL=100;   // px from the top edge, and ms the pointer stays there
const bar=document.getElementById('track'),root=document.documentElement;
let timer=0,dwell=0,now=0,mouse=null,lying=false,tabbed=false,tabAt=-1e9;

const away=()=>bar.classList.contains('away'),box=()=>bar.getBoundingClientRect();
const atTop=()=>box().top>.5;                                            // in its own place, under the header
const used=()=>tabbed&&bar.contains(document.activeElement)||!!mouse&&!lying&&mouse.y>=box().top&&mouse.y<box().bottom;
const modal=()=>document.body.classList.contains('noscroll')||!!document.querySelector('dialog[open]');

function rest(){clearTimeout(timer);timer=setTimeout(()=>{timer=0;if(!used()&&!modal()&&!atTop())hide();else look()},REST)}
function hide(){bar.style.setProperty('--bar',bar.offsetHeight+'px');bar.classList.remove('now');bar.classList.add('away')}
function show(atOnce){up=0;
  if(away()){clearTimeout(now);bar.classList.toggle('now',!!atOnce);bar.classList.remove('away');if(atOnce)now=setTimeout(()=>bar.classList.remove('now'),50)}
  clearTimeout(timer);timer=0;look()}
// after anything that may have changed the situation, without counting as use
function look(){
  if(atTop()){clearTimeout(timer);timer=0;if(away())show()}else if(!away()&&!timer&&!used())rest()}

// Scrolling up on purpose. A scroll only counts as far as the wheel, finger or scrollbar asked for it,
// so corrections by the app and scrolling with keys add nothing. Not every browser reports a press on the
// scrollbar; it shows as a run of scroll events that nothing else explains (a correction is a single one).
let y=scrollY,up=0,upAt=0,asked=0,askedAt=0,finger=null,swipe=false,swipeAt=0,grip=false,press=false,workAt=-1e9,run=0,runAt=0;
addEventListener('wheel',e=>{if(e.defaultPrevented||e.ctrlKey||e.target.closest?.('#view,#bigview')){workAt=performance.now();return}
  const t=performance.now(),d=e.deltaY*(e.deltaMode===1?16:e.deltaMode===2?innerHeight:1);
  if(d>0){asked=up=0}else if(d<0){if(t-askedAt>300)asked=0;asked-=d;askedAt=t}},{passive:true});
addEventListener('touchstart',e=>{swipe=false;finger=e.touches.length===1&&!e.target.closest?.('#view,#bigview,input')?e.touches[0].clientY:null},{passive:true});
addEventListener('touchmove',e=>{if(finger===null)return;const n=e.touches[0].clientY;if(n!==finger){swipe=n>finger;swipeAt=performance.now();if(!swipe)up=0}finger=n},{passive:true});
for(const k of ['touchend','touchcancel'])addEventListener(k,()=>{finger=null},{passive:true});
addEventListener('pointerdown',e=>{grip=e.pointerType==='mouse'&&e.target===root&&e.clientX>=Math.min(root.clientWidth,innerWidth-16);press=!grip},true);
for(const k of ['pointerup','pointercancel','blur'])addEventListener(k,()=>{grip=press=false});
addEventListener('scroll',()=>{const t=performance.now(),d=y-scrollY;y=scrollY;
  if(swipe&&finger===null){if(t-swipeAt<150)swipeAt=t;else swipe=false}   // a flick counts until it has run out
  if(d<0&&grip)up=0;
  run=d>0&&!press&&t-workAt>1000&&t-askedAt>300?(t-runAt<120?run+1:1):0;runAt=t;
  if(d>0){const mine=grip||swipe||run>3?d:t-askedAt<300?Math.min(d,asked):0;
    if(mine){asked=Math.max(0,asked-mine);if(t-upAt>PAUSE)up=0;up+=mine;upAt=t;if(up>=UP||!away())return show()}}
  look()},{passive:true});

// The pointer: on the bar it keeps it, resting at the top edge it calls it. Passing the edge on the way out
// of the window, or with a button down (panning the image, a slider), does nothing.
addEventListener('pointermove',e=>{if(e.pointerType!=='mouse')return;if(!e.buttons)grip=press=false;
  if(mouse&&mouse.x===e.clientX&&mouse.y===e.clientY)return;   // the page moved, not the pointer
  const was=used();mouse={x:e.clientX,y:e.clientY};lying=false;
  if(away()){if(mouse.y>EDGE||e.buttons||modal()){clearTimeout(dwell);dwell=0}else if(!dwell)dwell=setTimeout(()=>{dwell=0;if(away()&&!modal())show()},DWELL)}
  else if(was&&!used()){clearTimeout(timer);timer=0;look()}});
root.addEventListener('pointerleave',()=>{clearTimeout(dwell);dwell=0;const was=mouse;mouse=null;if(was)look()});

// Keys: only Tab into the bar counts. Other keys mean work on the page, so a pointer left lying on
// the bar no longer keeps it until it moves.
addEventListener('keydown',e=>{asked=up=0;swipe=grip=false;workAt=performance.now();if(e.key==='Tab'){tabAt=performance.now();return}
  if(/^(Shift|Control|Alt|Meta)$/.test(e.key))return;lying=true;look()},true);
bar.addEventListener('focusin',()=>{tabbed=performance.now()-tabAt<500;if(tabbed)show()});
bar.addEventListener('focusout',()=>{if(tabbed){tabbed=false;look()}});

// A step opened with the pointer gives the keys back to the page: app.js ignores most keys while a link has focus
bar.addEventListener('click',e=>{if(e.detail)document.activeElement.blur()});

// Another step: show where that is. The next folder or image is the same step.
const step=()=>(location.hash.slice(1)||'folders').split('-')[0].replace(/^(quality|counts)$/,'images');
let at=step();addEventListener('hashchange',()=>{const s=step();if(s!==at){at=s;show(true)}});
addEventListener('resize',look);
look();
}
