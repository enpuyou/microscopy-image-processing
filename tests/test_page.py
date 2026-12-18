"""The page itself, in a browser without a window: every step opens, and what is clicked reaches the results.
In Chrome; with --safari (before a release) also in Safari's engine."""
import json
import os
import re
import sys

import browser
import pandas as pd
import pytest
from conftest import ROOT


def text(*path):
    with open(os.path.join(ROOT, *path), encoding="utf-8") as fh:
        return fh.read()


@pytest.fixture(params=["chrome", "safari"])
def page(app, request, tmp_path):
    """page(script): what it returns, run in the page after page.js."""
    both = request.config.getoption("--safari")
    if request.param == "safari" and not both:
        pytest.skip("only with --safari")
    if not (browser.chrome() if request.param == "chrome" else sys.platform == "darwin"):
        (pytest.fail if both else pytest.skip)(f"no {request.param} on this computer")
    d = tmp_path / "browser"
    d.mkdir()
    run = browser.in_chrome if request.param == "chrome" else browser.in_safari
    return lambda script: run(f"http://127.0.0.1:{app.port}/", text("tests", "page.js") + script, str(d))


def test_the_page_asks_only_for_what_the_app_has():
    has = set(re.findall(r'"(/api/[a-z/]+)"', text("app.py")))
    asks = set(re.findall(r"/api/[a-z]+(?:/[a-z]+)*/?", text("web", "app.js") + text("web", "topbar.js")))
    assert len(asks) > 30 and asks <= has


@pytest.mark.smoke
def test_every_step_opens(page):
    assert page("""
        await go('folders','[data-edit="in"]');
        if(!$('#main').innerText.includes('The folder is processed.'))found.push('step 1 does not say that the folder is processed');
        await go('positions-A3_P1','[data-check="positions"]');
        await go('images-A3_P1','#view img');
        for(const b of ['counted','C1','C2','TD','orig','comp','outlines']){await click(`[data-layer="${b}"]`);await go('images-A3_P1','#view img')}
        await go('images-A3_P1/SUM_ND%20Acquisition','#view img');
        await go('files','[data-mt="write"]');
        await go('plots','.figure svg');
        await go('settings','#save');
        return trouble()""") == []


def test_what_is_done_on_the_page_reaches_the_results(app, page):
    """Brightness of one image, a check, Save, and another range for all images."""
    before = pd.read_csv(os.path.join(app.out, "A3_P1", "summary.csv")).set_index("file")
    r = page("""
        await go('positions-A3_P1','[data-check="positions"]');await click('[data-check="positions"]');
        await until('the check',async()=>(await folder()).checks.positions);
        await go('images-A3_P1/Captured%201','[data-bc="FITC"][data-k="b"]');
        const s=$('[data-bc="FITC"][data-k="b"]');s.value=30;
        s.dispatchEvent(new Event('input',{bubbles:true}));s.dispatchEvent(new Event('change',{bubbles:true}));
        await until('the new counts',async()=>(await folder()).saved==='unsaved');
        const shown=$('[data-range="FITC"]')?.textContent;
        await go('files','[data-store]');await click('[data-store]');
        await until('Save',async()=>(await folder()).saved==='saved');
        await go('folders','[data-rangeopen]');await click('[data-rangeopen]');
        await until('the examples',()=>$('#rlo')&&$$('.ex img[src]').length>=4);
        const lo=$('#rlo');lo.value=700;lo.dispatchEvent(new Event('input',{bubbles:true}));await click('[data-rangeuse]');
        await until('the new range',async()=>(await api('/api/state')).settings.display.FITC[0]===700);
        return {shown,trouble:trouble()}""")
    assert r["trouble"] == []
    with open(os.path.join(app.out, "A3_P1", "run_info.json")) as fh:
        kept = json.load(fh)["adjusted"]
    assert list(kept) == ["Captured 1"] and " to ".join(map(str, kept["Captured 1"]["FITC"])) == r["shown"]
    now = pd.read_csv(os.path.join(app.out, "A3_P1", "summary.csv")).set_index("file")
    assert list(now.index[now["green_area_px"] != before["green_area_px"]]) == ["Captured 1"]       # only the image whose slider moved
    assert app.folder()["status"] == "outdated"                     # another range: to be processed again


def test_a_moved_slider_is_not_lost(app, page):
    """Also when the page is drawn again, or another image is opened, before it was sent."""
    r = page("""
        const move=(c,k,v)=>{const s=$(`[data-bc="${c}"][data-k="${k}"]`);s.value=v;['input','change'].forEach(t=>s.dispatchEvent(new Event(t,{bubbles:true})))};
        const value=(c,k)=>$(`[data-bc="${c}"][data-k="${k}"]`).value;
        await go('images-A3_P1/Captured%201','[data-bc="FITC"][data-k="b"]');
        move('FITC','b',30);dispatchEvent(new HashChangeEvent('hashchange'));
        const during=value('FITC','b');
        await until('the first',async()=>(await folder()).adjusted===1);
        const after=value('FITC','b');
        move('TRITC','c',20);location.hash='images-A3_P1/Captured%202';
        await until('the next image',()=>$('#main h2').innerText.includes('Captured 2'));
        const other=value('FITC','b');move('FITC','b',-20);
        await until('both',async()=>(await folder()).adjusted===2);
        await go('images-A3_P1/Captured%201','[data-bc="FITC"][data-k="b"]');
        return {during,after,other,first:[value('FITC','b'),value('TRITC','c')],trouble:trouble()}""")
    assert r == {"during": "30", "after": "30", "other": "0", "first": ["30", "20"], "trouble": []}


def test_up_and_down_go_to_the_next_capture_even_from_a_slider(app, page):
    """A slider that was just used keeps the keyboard focus; ↑ and ↓ still go to the next or previous capture, and the
    slider keeps its value. ← and → go to the other folder, as anywhere on the page: the keyboard never moves a slider."""
    r = page("""
        const key=(el,k)=>{const e=new KeyboardEvent('keydown',{key:k,bubbles:true,cancelable:true});el.dispatchEvent(e);return e.defaultPrevented};
        const sl=()=>$('[data-bc="FITC"][data-k="b"]');
        await go('images-A3_P1/Captured%201','[data-bc="FITC"][data-k="b"]');
        sl().focus();const down=key(sl(),'ArrowDown');
        await until('the next capture',()=>$('#main h2').innerText.includes('Captured 2'));
        const next=location.hash,value=sl().value;
        sl().focus();const up=key(sl(),'ArrowUp');
        await until('back',()=>$('#main h2').innerText.includes('Captured 1'));
        sl().focus();const side=key(sl(),'ArrowRight'),home=key(sl(),'End');
        return {down,up,next,value,back:location.hash,side,home,after:sl().value,focused:document.activeElement===sl(),trouble:trouble()}""")
    assert r == {"down": True, "up": True, "next": "#images-A3_P1/Captured%202", "value": "0", "back": "#images-A3_P1/Captured%201",
                 "side": True, "home": True, "after": "0", "focused": False, "trouble": []}


def test_the_files_of_a_saved_folder_are_shown_in_finder(app, page):
    """Each file and folder of the list asks for itself in the saved folder; with changes not saved yet, too (never the
    hidden working copy). No Finder window opens: the page's requests are caught."""
    r = page("""
        const sent=[],real=window.fetch;
        window.fetch=(u,o)=>String(u).startsWith('/api/reveal')?(sent.push(JSON.parse(o.body)),Promise.resolve(new Response('{"ok":true}',{headers:{'Content-Type':'application/json'}}))):real(u,o);
        const clickAll=async()=>{await go('files-A3_P1','.fgroups [data-reveal]');$$('.fg details').forEach(x=>x.open=true);
          for(const s of ['.fgn [data-reveal]','.fgl [data-reveal]','.tree [data-reveal]'])$$(s).forEach(b=>b.click());
          await new Promise(r=>setTimeout(r,100));return sent.splice(0)};
        const saved=await clickAll();
        await go('images-A3_P1/Captured%201','[data-bc="FITC"][data-k="b"]');
        const s=$('[data-bc="FITC"][data-k="b"]');s.value=30;
        s.dispatchEvent(new Event('input',{bubbles:true}));s.dispatchEvent(new Event('change',{bubbles:true}));
        await until('the new counts',async()=>(await folder()).saved==='unsaved');
        await go('files-A3_P1','.fchgs');
        const unsaved=await clickAll();
        return {saved,unsaved,tip:$('.tree [data-reveal]').dataset.tip,trouble:trouble()}""")
    assert r["trouble"] == [] and r["tip"] in ("Show in Finder", "Show in folder")
    files = sorted(json.load(open(os.path.join(app.out, "A3_P1", "run_info.json")))["files"])
    for sent in (r["saved"], r["unsaved"]):
        exact = sorted(x["path"] for x in sent if x.get("exact"))
        assert exact == ["A3_P1/" + f for f in files]
        assert sorted(x["path"] for x in sent if not x.get("exact")) == ["A3_P1"] + [f"A3_P1/{d}" for d in ("colonies", "images", "particles", "raw_oriented") if any(f.startswith(d + "/") for f in files)]
        assert not [x for x in sent if ".cellpipe_work" in x["path"]]


def test_undo_on_step_4_puts_the_image_back_and_says_so(app, page):
    """An image adjusted after saving shows on step 4 with Undo; Undo puts it back, and the page then says that
    nothing changed (not that the folder was processed again)."""
    app.post("/api/adjust", folder="A3_P1", file="Captured 2", ranges={"FITC": [300, 2500], "TRITC": [1000, 3100]})
    r = page("""
        await go('files-A3_P1','[data-undo="Captured 2"]');
        const was=$('#main h1').innerText;
        await click('[data-undo="Captured 2"]');
        await until('the image put back',async()=>(await api('/api/folder/A3_P1')).differences.length===0);
        await until('the page drawn again',()=>!$('[data-undo]'));
        const now=$('#main h1').innerText;
        await go('files','[data-store]');
        return {was,now,row:$('#main table tbody tr').innerText,trouble:trouble()}""")
    assert r["trouble"] == [] and "1 image changed" in r["was"]
    assert "Nothing changed since you saved" in r["now"] and "Processed again" not in r["now"] + r["row"]
    assert app.get("/api/folder/A3_P1")["adjusted"] == 0


def test_a_z_stack_is_turned_on_step_2_and_shown_by_channel_on_step_3(app, page):
    """Step 2 lists the z-stacks with Turn, like the captures; step 3 has no Turn, and shows green and red alone."""
    r = page("""
        const turn='[data-hand="turn"][data-id="SUM_ND Acquisition"]';
        await go('positions-A3_P1',turn);await click(turn);
        await until('the turn',async()=>(await api('/api/folder/A3_P1'))?.zstacks?.[0]?.by_hand);
        await go('images-A3_P1/SUM_ND%20Acquisition','[data-layer="zC1"]');
        const layers=$$('[data-layer]').map(b=>b.dataset.layer),turns=$$('.look [data-hand]').length;
        await click('[data-layer="zC2"]');
        await until('the red sum',()=>$('#view img').src.includes('_red.png')&&$('#view img').naturalWidth>0);
        return {layers,turns,trouble:trouble()}""")
    assert r["trouble"] == [] and r["turns"] == 0 and {"zC1", "zC2"} <= set(r["layers"])
    with open(os.path.join(app.out, ".cellpipe_work", "A3_P1", "run_info.json")) as fh:
        e = json.load(fh)["zstacks"][0]
    assert e["by_hand"] and e["rotation_ccw_deg"] == 0      # was 270, turned by 90


def test_an_update_lists_what_is_new_in_every_version_missed(app, page):
    """Five versions behind: the newest three with their notes, then "and 2 earlier versions", which opens the rest.
    One version behind: its notes, no headings. The app's answer is made up here: nothing goes to GitHub."""
    r = page("""
        const real=window.fetch;let answer;
        window.fetch=(u,o)=>String(u).startsWith('/api/update')&&o?.method!=='POST'?Promise.resolve(new Response(JSON.stringify(answer),{headers:{'Content-Type':'application/json'}})):real(u,o);
        const vs=['1.6.2','1.6.1','1.6.0','1.5.0','1.4.1'].map(v=>({version:v,notes:[`New in ${v}`]}));
        answer={version:'1.4.0',newer:true,latest:'1.6.2',notes:vs[0].notes,versions:vs,blocked:'',clone:false,error:null,last:null};
        await go('folders','[data-edit="in"]');
        const ask=async()=>{$('#update').close();$('#update').innerHTML='';await click('#updcheck');await until('the update',()=>$('#update').open&&$('#update h2'))};
        await ask();
        const d=$('#update'),seen=()=>$$('#update h3').filter(h=>h.offsetParent).map(h=>h.innerText);
        const before={open:d.open,heads:seen(),more:$('#updmore')?.innerText,lede:d.querySelector('p').innerText};
        await click('#updmore');
        const after={heads:seen(),notes:$$('#update li').map(l=>l.innerText),more:!!$('#updmore'),
                     fits:d.scrollWidth<=d.clientWidth&&d.getBoundingClientRect().bottom<=innerHeight};
        answer={...answer,version:'1.6.1',versions:vs.slice(0,1)};await ask();
        const one={heads:seen().length,notes:$$('#update li').map(l=>l.innerText)};
        answer={...answer,versions:undefined};await ask();      // an app from before the history: its notes only
        const old=$$('#update li').map(l=>l.innerText);d.close();
        return {before,after,one,old,trouble:trouble()}""")
    assert r["trouble"] == []
    assert r["before"] == {"open": True, "heads": ["Version 1.6.2", "Version 1.6.1", "Version 1.6.0"], "more": "and 2 earlier versions",
                           "lede": "You have version 1.4.0. What's new in the 5 versions since:"}
    assert r["after"]["heads"] == [f"Version {v}" for v in ("1.6.2", "1.6.1", "1.6.0", "1.5.0", "1.4.1")]
    assert r["after"]["notes"][-1] == "New in 1.4.1" and not r["after"]["more"] and r["after"]["fits"]
    assert r["one"] == {"heads": 0, "notes": ["New in 1.6.2"]} and r["old"] == ["New in 1.6.2"]


# ---------- the sliders from the keyboard (docs/ideas/step3-keys/keys.md)
KEYS = """const wait=ms=>new Promise(r=>setTimeout(r,ms));
    const key=(k,o={})=>{const e=new KeyboardEvent('keydown',{key:k,bubbles:true,cancelable:true,...o});(o.on||document.body).dispatchEvent(e);return e.defaultPrevented};
    const kon=()=>$$('.adj tr.grp.kon').map(r=>r.dataset.kch).join();
    const out=(c,k)=>$(`[data-bc="${c}"][data-k="${k}"]`).closest('.sl').querySelector('output').textContent;
    const sent=[],real=window.fetch;window.fetch=(u,o)=>{if(String(u).startsWith('/api/adjust')||String(u).startsWith('/api/zstack'))sent.push(JSON.parse(o.body));return real(u,o)};
"""


def test_slider_keys_move_the_chosen_color_and_send_once(app, page):
    """G R choose the color (a tinted band behind it; also a click on a slider, or a one-color layer); Shift ↑ ↓ ← → move it by
    5, with Option by 1, the image at once, and one adjustment 600 ms after the last key, recorded as set by hand."""
    r = page(KEYS + """
        await go('images-A3_P1/Captured%201','[data-bc="FITC"][data-k="b"]');
        const start={kon:kon(),hints:$$('.ch .adj kbd, .facts kbd, .khint').length};
        const bar=()=>[getComputedStyle($('.adj tr.grp.kon>td'),'::before').backgroundColor,getComputedStyle($('.adj tr.grp:not(.kon)>td'),'::before').backgroundColor];
        document.documentElement.dataset.mode='light';await wait(50);const light=bar();
        document.documentElement.dataset.mode='dark';await wait(50);const dark=bar();document.documentElement.dataset.mode='light';
        key('r');const red={kon:kon(),said:$('#say').textContent};
        const taken=[key('ArrowUp',{shiftKey:true}),key('ArrowUp',{shiftKey:true,repeat:true}),key('ArrowUp',{shiftKey:true,repeat:true}),
                     key('ArrowRight',{shiftKey:true}),key('ArrowDown',{shiftKey:true,altKey:true})];
        const now={b:out('TRITC','b'),c:out('TRITC','c'),g:out('FITC','b'),said:$('#say').textContent,sent:sent.length,hash:location.hash};
        await wait(400);const early=sent.length;
        now.live=!!await until('the image drawn',()=>$('#view canvas.live'),3000).catch(()=>false);
        // Safari's engine without a window draws no frames, so a slider drag draws nothing there either
        const frames=await Promise.race([new Promise(r=>requestAnimationFrame(()=>r(true))),wait(500).then(()=>false)]);if(!frames)now.live=true;
        await until('sent',()=>sent.length);await wait(1000);const one={n:sent.length,all:sent[0].all,suggested:!!sent[0].suggested};
        await until('the new counts',async()=>(await folder()).saved==='unsaved');
        const kept={b:out('TRITC','b'),c:out('TRITC','c'),reset:!!$('[data-adjreset]'),all:!!$('[data-adjall]'),kon:kon()};
        key('g');const g=kon();await click('[data-layer="C2"]');await until('drawn',()=>$('[data-layer="C2"][aria-pressed="true"]'));const layerRed=kon();
        $('[data-bc="FITC"][data-k="c"]').dispatchEvent(new PointerEvent('pointerdown',{bubbles:true}));const clicked=kon();
        key('b');const noB={kon:kon(),said:$('#say').textContent};
        return {start,light,dark,red,taken,now,early,one,kept,g,layerRed,clicked,noB,trouble:trouble()}""")
    assert r["trouble"] == []
    assert r["start"] == {"kon": "FITC", "hints": 0}        # no key hints by the sliders: they are in the ? list only
    assert r["light"][1] == r["dark"][1] == "rgba(0, 0, 0, 0)" and r["light"][0] not in (r["dark"][0], r["light"][1])   # only the chosen color, light and dark
    assert r["red"]["kon"] == "TRITC" and "Keys" not in r["red"]["said"]       # no message: the dot shows it
    assert r["taken"] == [True] * 5
    assert "brightness" not in r["now"].pop("said")                         # no message: the slider and its number show it
    assert r["now"] == {"b": "+14", "c": "+5", "g": "0", "sent": 0, "hash": "#images-A3_P1/Captured%201", "live": True}
    assert r["early"] == 0 and r["one"] == {"n": 1, "all": False, "suggested": False}     # one adjustment, after the last key
    assert r["kept"] == {"b": "+14", "c": "+5", "reset": True, "all": True, "kon": "TRITC"}
    assert (r["g"], r["layerRed"], r["clicked"]) == ("FITC", "TRITC", "FITC")
    assert r["noB"] == {"kon": "FITC", "said": "No brightfield sliders here"}
    kept = app.get("/api/folder/A3_P1")["run_info"]["adjusted"]
    assert list(kept) == ["Captured 1"] and "source" not in kept["Captured 1"]          # set by hand
    assert app.get("/api/learn")["channels"]["TRITC"]["choices"] == 1                     # learned from, as a hand adjustment


def test_reset_and_leave_out_from_the_keyboard(app, page):
    """Shift 0 resets; A does nothing (Use for all captures has no key); L opens the reason field, where no key of the
    page works, and puts the capture back. Nothing with a dialog open or Cmd held. The other keys are as they were."""
    r = page(KEYS + """
        await go('images-A3_P1/Captured%201','[data-bc="FITC"][data-k="b"]');
        const adjusted=async()=>(await folder()).adjusted;
        key('ArrowUp',{shiftKey:true});await until('sent',()=>sent.length===1);await until('Reset',()=>$('[data-adjreset]'));
        key(')',{code:'Digit0',shiftKey:true});await until('reset',async()=>await adjusted()===0);await until('drawn',()=>!$('[data-adjreset]'));
        const reset={b:out('FITC','b'),ranges:sent[1].ranges,said:$('#say').textContent};
        key(')',{code:'Digit0',shiftKey:true});const atStd=$('#say').textContent;
        key('ArrowUp',{shiftKey:true});key('ArrowUp',{shiftKey:true});await until('sent',()=>sent.length===3);await until('Use for all',()=>$('[data-adjall]'));
        key('a');await wait(800);const noA={sent:sent.length,n:await adjusted(),hash:location.hash};
        key('l');await until('the reason field',()=>document.activeElement?.dataset.fg==='reason');const f=document.activeElement;
        key('g',{on:f});key('ArrowUp',{shiftKey:true,on:f});key('a',{on:f});
        const typing={kon:kon(),b:out('FITC','b'),ask:!!$('.kask'),sent:sent.length};
        f.value='blurry';key('Enter',{on:f});await until('left out',()=>$('.facts')?.innerText.includes('Left out of the plots: blurry'));
        key('l');await until('back',()=>$('.facts [data-fg="leave"]'));
        $('#quitask').showModal();key('ArrowUp',{shiftKey:true,on:document.body});key('r',{on:document.body});$('#quitask').close();
        key('ArrowUp',{shiftKey:true,metaKey:true});key('r',{ctrlKey:true});
        const blocked={kon:kon(),b:out('FITC','b'),sent:sent.length};await wait(800);blocked.later=sent.length;
        // the keys that were there before
        key('2');await until('Counted',()=>$('[data-layer="counted"][aria-pressed="true"]'));
        key('?');const list=$('#keyline:not([hidden]) .kcols')?.innerText;key('?');const listGone=$('#keyline').hidden;
        key(' ');await until('large',()=>$('#bigview'));key('Escape');await until('small',()=>!$('#bigview'));
        key('=');const zoomed=$('.zinfo').innerText;key('0');const whole=$('.zinfo').innerText;
        key('ArrowDown');await until('the next capture',()=>$('#main h2').innerText.includes('Captured 2'));
        return {reset,atStd,noA,typing,blocked,list,listGone,zoomed,whole,trouble:trouble()}""")
    assert r["trouble"] == []
    assert r["reset"] == {"b": "0", "ranges": None, "said": "Back to the standard for this capture"}
    assert r["atStd"] == "This capture is at the standard already"
    assert r["noA"] == {"sent": 3, "n": 1, "hash": "#images-A3_P1/Captured%201"}     # A uses nothing for all captures
    assert r["typing"] == {"kon": "FITC", "b": "+10", "ask": False, "sent": 3}
    assert r["blocked"] == {"kon": "FITC", "b": "+10", "sent": 3, "later": 3}
    for w in ("Move", "Sliders", "Look", "which color the keys change", "brightness ±5", "contrast ±5", "reset this capture",
              "leave out of the plots", "remove the check"):
        assert w in r["list"], w
    assert "use for all" not in r["list"]                     # no key for it
    assert r["listGone"] and "×" in r["zoomed"] and "×" not in r["whole"]


def test_slider_keys_on_a_z_stack(app, page):
    """B for brightfield where a z-stack has it, Shift [ ] five slices, plain [ ] one; A is for captures only."""
    r = page(KEYS + """
        await go('images-A3_P1/SUM_ND%20Acquisition','[data-bc="FITC"][data-k="b"]');
        const td=!!$('[data-bc="TD"]');key('b');const b=kon();
        key('a');const a={ask:!!$('.kask'),said:$('#say').textContent};
        key('g');key('ArrowUp',{shiftKey:true});const g=out('FITC','b');await until('sent',()=>sent.length===1);
        let slices=null;
        if($('[data-layer="slice"]')){await click('[data-layer="slice"]');await until('the depth',()=>$('[data-slice]'));
          const z=()=>+$('[data-slice]').value,z0=z();key(']',{code:'BracketRight'});const one=z()-z0;
          key('}',{code:'BracketRight',shiftKey:true});const five=z()-z0;key('{',{code:'BracketLeft',shiftKey:true});const back=z()-z0;
          slices={one,five,back}}
        return {td,b,a,g,body:sent[0],slices,trouble:trouble()}""")
    assert r["trouble"] == []
    assert r["td"] and r["b"] == "TD"
    assert r["a"]["ask"] is False and "Use for all" not in r["a"]["said"]     # A is no key
    assert r["g"] == "+5" and r["body"]["file"] == "SUM_ND Acquisition" and r["body"]["ranges"]
    assert r["slices"], "the sample z-stack has slices"
    assert (r["slices"]["one"], r["slices"]["five"], r["slices"]["back"]) == (1, 6, 1)


def test_slider_keys_without_the_scans_say_so(app, page):
    """Results only: nothing changes, and the keys say what the page says where the sliders would be."""
    app.post("/api/config", input="", output=app.out)
    r = page(KEYS + """
        await go('images-A3_P1/Captured%201','.facts');
        key('ArrowUp',{shiftKey:true});const said=$('#say').textContent;key('a');key(')',{code:'Digit0',shiftKey:true});await wait(800);
        return {said,note:$('.facts').innerText.includes('Results only: adjusting brightness and contrast needs the scans.'),ask:!!$('.kask'),sent:sent.length,trouble:trouble()}""")
    assert r["trouble"] == [] and r["note"] and not r["ask"] and r["sent"] == 0
    assert r["said"].startswith("Results only: adjusting brightness and contrast needs the scans.")


def test_the_center_to_outer_lines_are_grouped_as_chosen(app, page):
    """The choice is kept and redrawn, names the saved plot, and one plot can't be saved panel by panel."""
    r = page("""
        const panels=()=>($('.figure svg')?.innerHTML.match(/<g id="axes_\\d+"/g)||[]).length,
          drawn=async(v)=>{await click(`[data-p="group"][data-v='"${v}"']`);
            await until(v,()=>$('[data-p="group"][aria-pressed="true"]')?.dataset.v===`"${v}"`&&!$('.pout.drawing')&&panels());return panels()};
        await go('plots','.figure svg');await click(`[data-p="kind"][data-v='"profile"']`);
        await until('the plot',()=>$('[data-p="group"]')&&!$('.pout.drawing')&&panels());
        const pressed=$('[data-p="group"][aria-pressed="true"]').dataset.v,before=panels(),after=await drawn('condition'),
          kept=JSON.parse(localStorage.getItem('plot2')).group;
        await click('[data-sv="open"]');const name=(await until('the name',()=>$('#pname'))).value;
        const each=!$('[data-svp]').disabled,one=await drawn('all'),eachOne=!$('[data-svp]').disabled;
        return {pressed,before,after,one,kept,name,each,eachOne,trouble:trouble()}""")
    assert r == {"pressed": '"channel"', "before": 2, "after": 1, "one": 1, "kept": "condition", "each": True, "eachOne": False,
                 "trouble": [], "name": "Center to outer - 8 bands - average over sample - µm - one plot per condition"}


def test_lines_and_panels_for_a_sample_are_kept_saved_and_put_back(app, page):
    """'Lines for' on Center to outer and 'Panel for' on Position and size, as 'Bars for'; the look of the lines."""
    r = page("""
        const ready=k=>until(k,()=>$(`[data-p="${k}"]`)&&!$('.pout.drawing')&&$('.figure svg')),
          note=()=>$('.figure svg').textContent.replace(/\\s+/g,' ');
        await go('plots','.figure svg');await click(`[data-p="kind"][data-v='"profile"']`);await ready('psplit');
        const choices=$$('[data-p="psplit"]').map(b=>b.textContent),start=$('[data-p="psplit"][aria-pressed="true"]').dataset.v;
        await click(`[data-p="psplit"][data-v='"sample"']`);await until('per sample',()=>!$('.pout.drawing')&&note().includes('One line per sample'));
        $('details.plines').open=true;await click(`[data-p="spread"][data-v='"bars"']`);await click(`[data-p="err"][data-v='"sem"']`);
        await until('error bars',()=>!$('.pout.drawing')&&note().includes('error bars: SEM'));
        const kept=JSON.parse(localStorage.getItem('plot2')).psplit;
        await click('[data-sv="open"]');const name=(await until('the name',()=>$('#pname'))).value;
        await click('[data-sv="go"]');const opts=(await until('saved',async()=>(await api('/api/plots/saved')).find(e=>e.name===name))).options;
        await click(`[data-p="psplit"][data-v='false']`);await click(`[data-p="spread"][data-v='"band"']`);await ready('psplit');
        await click('[data-pt="saved"]');await click(`[data-svo="${name}"]`);
        await until('put back',()=>!$('.pout.drawing')&&note().includes('One line per sample')&&note().includes('error bars: SEM'));
        await click('[data-pt="this"]');await ready('psplit');const back=$('[data-p="psplit"][aria-pressed="true"]').dataset.v;
        await click('[data-lines-reset]');await until('the standard look',()=>!$('.pout.drawing')&&note().includes('band: SD'));
        const reset=!$('[data-lines-reset]')&&$('[data-p="spread"][aria-pressed="true"]').dataset.v;
        await click(`[data-p="kind"][data-v='"scatter"']`);await ready('ssplit');
        await click(`[data-p="ssplit"][data-v='"sample"']`);await until('a panel per sample',()=>!$('.pout.drawing')&&note().includes('One panel per sample'));
        return {choices,start,kept,split:opts.split,spread:opts.spread,err:opts.err,name,back,reset,scatter:JSON.parse(localStorage.getItem('plot2')).ssplit,trouble:trouble()}""")
    assert r == {"choices": ["Condition", "Position", "Sample"], "start": "false", "kept": "sample", "split": "sample",
                 "spread": "bars", "err": "sem", "back": '"sample"', "reset": '"band"', "scatter": "sample", "trouble": [],
                 "name": "Center to outer - 8 bands - lines for sample - µm - error bars - SEM"}


def test_a_plot_zooms_with_a_pinch_and_not_with_plain_scrolling(app, page):
    """Pinch (Ctrl and scroll) zooms at the pointer; plain scrolling is left to the page; a drag moves the zoomed plot and
    is no click; Reset shows the whole plot. Zoomed in, a dot still shows its numbers and opens its capture, and the
    images of step 3 keep their own zoom."""
    r = page("""
        await go('plots','.figure svg');
        const f=$('.pout .figure'),g=f.querySelector('svg'),b=g.getBoundingClientRect(),at={clientX:b.left+b.width/3,clientY:b.top+b.height/2};
        const wheel=o=>{const e=new WheelEvent('wheel',{deltaY:-20,bubbles:true,cancelable:true,...at,...o});f.dispatchEvent(e);return e.defaultPrevented};
        const plain=wheel({}),still=g.style.transform;
        const pinch=wheel({ctrlKey:true});wheel({ctrlKey:true});
        const zoomed={t:g.style.transform,label:$('#pzoom').innerText};
        const p=(t,x,y,on=window)=>on.dispatchEvent(new PointerEvent(t,{bubbles:true,pointerId:1,button:0,clientX:x,clientY:y}));
        p('pointerdown',at.clientX,at.clientY,f);p('pointermove',at.clientX+60,at.clientY+30);p('pointerup',at.clientX+60,at.clientY+30);
        const moved=g.style.transform!==zoomed.t;
        const hash=location.hash,dot=f.querySelector('[id^="cpm-"]'),db=dot.getBoundingClientRect(),dx=db.left+db.width/2,dy=db.top+db.height/2;
        p('pointerdown',dx,dy,f);p('pointermove',dx+40,dy);p('pointerup',dx+40,dy);f.click();
        const dragNoClick=location.hash===hash;
        $('[data-pzreset]').click();
        const after=g.style.transform,label=$('#pzoom').innerText;
        wheel({ctrlKey:true});const b2=dot.getBoundingClientRect();
        f.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,pointerId:2,button:0,clientX:b2.left+b2.width/2,clientY:b2.top+b2.height/2}));
        window.dispatchEvent(new PointerEvent('pointerup',{pointerId:2}));
        f.dispatchEvent(new PointerEvent('pointermove',{bubbles:true,clientX:b2.left+b2.width/2,clientY:b2.top+b2.height/2}));
        const tip=!$('#tip').hidden;f.click();await until('the capture',()=>location.hash.startsWith('#images'));
        await until('the image',()=>$('#view img'));const imageZoom=$('.zinfo')?.innerText||'';
        return {plain,still,pinch,zoomed,moved,dragNoClick,after,label,tip,imageZoom,trouble:trouble()}""")
    assert r["trouble"] == [] and r["plain"] is False and r["still"] == "" and r["pinch"] is True
    assert "scale(" in r["zoomed"]["t"] and r["zoomed"]["label"].endswith("× Reset") and r["moved"]
    assert r["dragNoClick"] and r["after"] == "" and r["label"] == ""
    assert r["tip"] and r["imageZoom"] == ""           # zoomed in: the dot's numbers show and a click opens it; step 3 is not zoomed
