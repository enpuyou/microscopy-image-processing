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
        await until('the turn',async()=>(await api('/api/folder/A3_P1')).zstacks[0].by_hand);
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
