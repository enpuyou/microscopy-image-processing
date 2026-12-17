// Runs in the page, see test_page.py. Never clicks what opens a Finder window or a folder picker.
const $$=s=>[...document.querySelectorAll(s)],$=s=>document.querySelector(s),found=[];
const until=async(what,test,ms=15000)=>{const end=performance.now()+ms;
  for(;;){const x=await test();if(x)return x;if(performance.now()>end)throw new Error(`waited in vain for: ${what}. The page says: ${$('#main').innerText.slice(0,300)}`);await new Promise(r=>setTimeout(r,50))}};
const api=async(u,body)=>(await fetch(u,body&&{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})).json();
const folder=async()=>(await api('/api/folders'))[0];
const click=async s=>(await until(s,()=>$$(s).find(x=>!x.disabled&&x.offsetParent))).click();
// open a page, wait for what belongs on it and for its pictures, and look at what it says
async function go(hash,sign){location.hash=hash;await new Promise(r=>setTimeout(r,50));await until(`${sign} on #${hash}`,()=>$(sign));
  await until(`the pictures of #${hash}`,()=>!$('#main .spin')&&$$('#main img[src]').every(i=>i.complete));
  const bad=/.{0,30}(undefined|NaN|\[object |Invalid Date).{0,30}/.exec($('#main').innerText);if(bad)found.push(`#${hash} says: ${bad[0]}`);
  $$('#main img[src]').forEach(i=>i.naturalWidth||found.push(`#${hash} lacks a picture: ${i.src}`));
  if(document.documentElement.scrollWidth>innerWidth)found.push(`#${hash} is wider than the window`)}
const trouble=()=>[...found,...TROUBLE];

await until('the first page',()=>$('#main h1'));
