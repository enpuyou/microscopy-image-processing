"""Brightness suggestions on step 3 (option A, "Suggested look"): the label on the image, S (or a click) to see it and go back, Use and
Undo, Use for more captures (POST /api/suggest), and Settings > Brightness suggestions. On the sample scans."""
import json
import os
import time

from test_page import page  # noqa: F401  the page in Chrome (and with --safari in Safari's engine)

from cellpipe import learn, methods


def by_hand(app, files, b=12, k=6, on=True):
    """With suggestions turned on (on=False: as they are, off by default), the person brightens green alike on these
    captures, each looked at first, as on step 3."""
    if on:
        app.post("/api/learn", on=True)
    std = app.get("/api/state")["settings"]["display"]
    for f in files:
        app.get("/api/learn", folder="A3_P1", file=f)
        app.post("/api/adjust", folder="A3_P1", file=f, ranges={"FITC": learn.to_range(std["FITC"], b, k), "TRITC": std["TRITC"]})
    return std


def finished(app):
    for _ in range(600):
        j = app.get("/api/suggest")
        if not j["running"]:
            return j
        time.sleep(0.1)
    raise AssertionError("using the suggestions didn't finish")


def adjusted(app):
    return app.get("/api/folder/A3_P1")["run_info"]["adjusted"]


def test_more_captures_get_their_own_suggestion_and_hand_set_ones_are_left(app):
    files = [r["file"] for r in app.get("/api/folder/A3_P1")["summary"]]
    by_hand(app, files[:6])
    before = adjusted(app)

    def guessed(f):
        d = learn.load(os.path.join(app.dir, learn.FILE))
        return any((e["images"].get(f"A3_P1/{f}") or {}).get("guess") for e in d["experiments"].values())
    assert not guessed(files[7])                            # never shown: no guess yet
    s = app.get("/api/suggest", folder="A3_P1")
    assert guessed(files[7])                                # made (and kept) when counted, before anything is used
    assert s["folder"]["n"] == s["unchecked"]["n"] == s["all"]["n"] == 2 and s["all"]["checked"] == 0
    assert s["folder"]["folders"] == ["A3_P1"] and s["folder"]["brightness"] == [12, 12] and s["each"] > 0
    app.post("/api/check", folder="A3_P1", step="images")
    s = app.get("/api/suggest", folder="A3_P1")
    assert s["unchecked"]["n"] == 0 and s["all"]["n"] == 2 and (s["all"]["checked"], s["all"]["checked_folders"]) == (2, 1)
    app.post("/api/check", folder="A3_P1", step="images", on=False)

    # never at the same time as processing, either way round
    app.post("/api/process", folders=["A3_P1"])
    status, reply = app.call("/api/suggest", {"scope": "unchecked"})
    assert status == 409 and "processing" in reply["error"].lower()
    app.wait()
    assert adjusted(app) == before                      # processing again keeps what was set
    j = app.post("/api/suggest", scope="unchecked")
    assert j["running"] and j["total"] == 2
    status, reply = app.call("/api/process", {"folders": ["A3_P1"]})
    assert status == 409 and "suggestions" in reply["error"].lower()
    status, _ = app.call("/api/suggest", {"scope": "all"})
    assert status == 409
    j = finished(app)
    assert (j["done"], j["used"], j["folders"], j["problem"]) == (2, 2, ["A3_P1"], "")

    a = adjusted(app)
    for f in files[:6]:                                     # set by hand: left as they were
        assert a[f] == before[f] and "source" not in a[f]
    for f in files[6:]:                                     # each its own suggestion, recorded as suggested
        assert a[f]["source"] == "suggested" and a[f]["suggested"]["FITC"]["brightness"] == 12 and a[f]["window"] == learn.WINDOW
        assert a[f]["FITC"] == learn.to_range(app.get("/api/state")["settings"]["display"]["FITC"], 12, 6)
        assert app.get("/api/learn", folder="A3_P1", file=f)["suggestion"] is None
    assert app.get("/api/learn")["channels"]["FITC"]["choices"] == 6          # accepted: not learned from
    assert app.get("/api/suggest", folder="A3_P1")["all"]["n"] == 0           # nothing left to suggest
    assert app.post("/api/suggest", scope="all")["total"] == 0 and finished(app)["used"] == 0

    # undone on step 4 (the folder was saved before): back as saved, and suggested again
    d = app.get("/api/folder/A3_P1")
    assert {x["file"] for x in d["differences"] if x["undo"]} >= set(files[6:])
    app.post("/api/undo", folder="A3_P1", file=files[6])
    assert files[6] not in adjusted(app)
    assert app.get("/api/learn", folder="A3_P1", file=files[6])["suggestion"]["FITC"]["brightness"] == 12
    # and on step 3: back to the ranges before, suggested again; only a suggestion taken can be undone so
    status, _ = app.call("/api/adjust", {"folder": "A3_P1", "file": files[0], "ranges": None, "unsuggest": True})
    assert status == 400 and adjusted(app)[files[0]] == before[files[0]]
    app.post("/api/adjust", folder="A3_P1", file=files[7], ranges=None, unsuggest=True)
    assert files[7] not in adjusted(app) and app.get("/api/learn", folder="A3_P1", file=files[7])["suggestion"]
    assert app.get("/api/learn")["channels"]["FITC"]["choices"] == 6          # an undo isn't a choice either

    # saved, the methods text counts the suggested ones
    app.post("/api/suggest", scope="folder", folder="A3_P1")
    assert finished(app)["used"] == 2
    app.post("/api/save", folders=["A3_P1"])
    with open(os.path.join(app.out, "A3_P1", "run_info.json")) as fh:
        kept = json.load(fh)["adjusted"]
    assert [f for f in files if kept.get(f, {}).get("source") == "suggested"] == files[6:]
    m = methods.write(app.out, ["A3_P1"])
    assert "8 images whose ranges were adjusted individually (2 of them were set by accepting a range suggested" in m["text"]


def test_bad_requests_for_more_suggestions_are_refused(app):
    assert app.call("/api/suggest", {"scope": "some"})[0] == 400
    for path, body in (("/api/suggest", {"scope": "all"}), ("/api/learn", {"forget": True})):   # a page on another site
        assert app.call(path, body, **{"Content-Type": "text/plain"})[0] == 400
    assert app.call("/api/suggest", {"scope": "folder", "folder": "nope"})[0] == 400
    app.post("/api/learn", on=False)                       # off: nothing is suggested, so nothing to use
    s = app.get("/api/suggest", folder="A3_P1")
    assert s["all"]["n"] == 0


def test_suggested_look_on_the_image(app, page):  # noqa: F811
    """Six captures set alike by hand: the seventh shows a quiet "Suggested look" label over the image (none on the hand-set
    ones), a note the first time only; S shows the suggested image as a slider being moved draws it, with the values in
    blue; a tap of S keeps it, S again goes back; held, it goes back when let go (auto-repeat changes nothing); a click
    on the label does the same, a long press on it shows it while pressed, Esc goes back; Enter
    uses it; Undo; Use for more captures with its counts; the strip marks the captures that took one. Nothing moves
    meanwhile. Light and dark. Settings: no path line, the words for the label, On/Off aligned with the heading as the
    Engine choice is."""
    files = [r["file"] for r in app.get("/api/folder/A3_P1")["summary"]]
    std = by_hand(app, files[:6])
    q = lambda f: f.replace(" ", "%20")
    r = page(f"""
        localStorage.removeItem('sugnote');document.documentElement.dataset.mode='light';   // not the Mac's own (Safari's engine follows it)
        const wait=ms=>new Promise(r=>setTimeout(r,ms)),key=(t,k)=>document.body.dispatchEvent(new KeyboardEvent(t,{{key:k,bubbles:true}}));
        const label=()=>$('#sugbox [data-sugl]'),box=()=>$('#sugbox')?.innerText||'',outs=()=>$$('.adj output').map(o=>o.textContent+(o.classList.contains('sv')?' blue':''));
        const sizes=()=>[$('.vimg').offsetHeight,$('.facts.side').offsetHeight,$('.vhead').offsetHeight];
        const src=async f=>(await api('/api/folder/A3_P1')).run_info.adjusted[f]?.source;
        await go('images-A3_P1/{q(files[0])}','#sugbox');await wait(1500);
        const handSet={{label:!!label(),box:box()}};
        await go('images-A3_P1/{q(files[6])}','#sugbox [data-sugl]');
        const shown={{text:label().textContent,aria:label().getAttribute('aria-label'),note:$('.sugnote')?.innerText,pressed:label().getAttribute('aria-pressed'),sizes:sizes(),
                     place:[label().getBoundingClientRect().left-$('#view').getBoundingClientRect().left,label().getBoundingClientRect().top-$('#view').getBoundingClientRect().top]}};
        await click('[data-sugnote]');const gone=!$('.sugnote');
        await go('images-A3_P1/{q(files[7])}','#sugbox [data-sugl]');const again=!!$('.sugnote');
        await go('images-A3_P1/{q(files[6])}','#sugbox [data-sugl]');
        // S: the suggested image, as a slider being moved draws it, and its values in blue; let go, it stays
        key('keydown','s');await until('the suggested image',()=>$('#view canvas.live'));
        const held={{pressed:label().getAttribute('aria-pressed'),outs:outs(),bar:$('.sugbar')?.innerText,range:$('.adj [data-range="FITC"]').textContent,sizes:sizes(),
                    blue:getComputedStyle($('.adj output.sv')).color}};
        document.body.dispatchEvent(new KeyboardEvent('keydown',{{key:'s',repeat:true,bubbles:true}}));const repeat=label().getAttribute('aria-pressed');
        await wait(300);key('keyup','s');await wait(100);const letGo=label().getAttribute('aria-pressed');     // held: back when let go
        key('keydown','s');key('keyup','s');await wait(100);const stays=label().getAttribute('aria-pressed');  // a tap: it stays
        key('keydown','s');key('keyup','s');await wait(100);       // S again: back
        const back={{pressed:label().getAttribute('aria-pressed'),outs:outs(),bar:!!$('.sugbar'),live:!!$('#view canvas.live'),sizes:sizes(),range:$('.adj [data-range="FITC"]').textContent}};
        // a click on the label shows it, Esc goes back; a click again too
        label().dispatchEvent(new PointerEvent('pointerdown',{{bubbles:true,button:0,pointerId:1}}));window.dispatchEvent(new PointerEvent('pointerup',{{bubbles:true,pointerId:1}}));label().click();await wait(400);
        const kept={{pressed:label().getAttribute('aria-pressed'),bar:$('.sugbar')?.innerText,big:!!$('#bigview')}};
        key('keydown','Escape');await wait(50);const esc={{pressed:label().getAttribute('aria-pressed'),outs:outs()}};
        label().click();await wait(50);const clickOn=label().getAttribute('aria-pressed');label().click();await wait(50);const clickOff=label().getAttribute('aria-pressed');
        label().dispatchEvent(new PointerEvent('pointerdown',{{bubbles:true,button:0,pointerId:1}}));await wait(50);const pressing=label().getAttribute('aria-pressed');
        await wait(300);window.dispatchEvent(new PointerEvent('pointerup',{{bubbles:true,pointerId:1}}));label().click();await wait(50);const pressHeld=[pressing,label().getAttribute('aria-pressed')];
        document.documentElement.dataset.mode='dark';await wait(50);key('keydown','s');await wait(50);
        const dark={{blue:getComputedStyle($('.adj output.sv')).color,label:getComputedStyle(label()).color}};
        document.documentElement.dataset.mode='light';await wait(300);key('keydown','s');await wait(50);
        // S shows it, Enter uses it
        key('keydown','s');key('keyup','s');await wait(50);const tapped=label()?.getAttribute('aria-pressed');
        const was=(await folder()).adjusted;key('keydown','Enter');
        await until('used',async()=>await src('{files[6]}')==='suggested');await until('drawn again',()=>box().includes('Undo'));
        const used={{box:box(),adjusted:(await folder()).adjusted-was,dots:$$('.cd.sg').map(d=>d.getAttribute('aria-label')),outs:outs(),sizes:sizes()}};
        await click('[data-sugundo]');await until('undone',async()=>!await src('{files[6]}'));await until('the label again',()=>label());
        const undone={{outs:outs(),dots:$$('.cd.sg').length}};
        label().click();await until('shown',()=>$('.sugbar'));await click('[data-sugapply]');await until('used again',()=>box().includes('Use for more'));
        await click('[data-sugmore]');await until('the counts',()=>$('[data-morego]:not([disabled])'));
        const dialog={{text:$('#sugmore').innerText,pick:$('#sugmore input:checked').value}};
        await click('[data-morego]');await until('done',()=>$('#sugmore').innerText.includes('Used the suggestion'));const done=$('#sugmore').innerText;
        await click('[data-moreclose]');await until('the dots',()=>$$('.cd.sg').length===2);
        const after={{dots:$$('.cd.sg').length,sources:[await src('{files[6]}'),await src('{files[7]}')]}};
        await go('settings','#learnbox .lrow svg');
        const align=()=>{{const at=(sel)=>{{const sec=$(sel).closest('section'),h=sec.querySelector('h2').getBoundingClientRect().left,b=$(sel).getBoundingClientRect().left;return b-h}};return [at('[data-learnon="1"]'),at('[data-engine]')]}};
        const settings={{box:$('#learnbox').innerText,on:$('[data-learnon="1"]').getAttribute('aria-pressed'),light:align()}};
        document.documentElement.dataset.mode='dark';await wait(50);settings.dark=align();settings.line=getComputedStyle($('.gapc polyline')).stroke;document.documentElement.dataset.mode='light';
        await click('[data-forgetask="1"]');settings.ask=$('#learnbox').innerText;await click('[data-forgetask="0"]');settings.kept=!!$('[data-forgetask="1"]');
        return {{handSet,shown,gone,again,held,repeat,letGo,pressHeld,stays,back,kept,esc,clickOn,clickOff,dark,tapped,used,undone,dialog,done,after,settings,trouble:trouble()}}""")
    assert r["trouble"] == []
    assert r["handSet"] == {"label": False, "box": ""}                     # set by hand: nothing suggested
    s = r["shown"]
    assert s["text"] == "Suggested look" and s["pressed"] == "false" and s["place"] == [10, 10]
    assert s["aria"].startswith("Suggested look: green brightness +12, contrast +6, from your last 6 choices. Press S, or click, to see it.")
    assert s["note"].startswith("The app has learned how you set brightness here.") and "Settings → Brightness suggestions" in s["note"]
    assert r["gone"] and not r["again"]                                     # the note once only
    h = r["held"]
    assert h["pressed"] == "true" and h["outs"] == ["+12 blue", "+6 blue", "0", "0"]
    assert h["bar"].startswith("Green brightness +12, contrast +6") and "S or Esc to go back" in h["bar"] and h["bar"].strip().endswith("Use")
    assert (r["repeat"], r["letGo"], r["stays"]) == ("true", "false", "true") and (r["clickOn"], r["clickOff"]) == ("true", "false")
    assert r["pressHeld"] == ["true", "false"]                              # a long press: shown while pressed
    assert h["range"] == " to ".join(map(str, learn.to_range(std["FITC"], 12, 6))) and r["back"]["range"] == " to ".join(map(str, std["FITC"]))
    b = r["back"]
    assert b["pressed"] == "false" and b["outs"] == ["0", "0", "0", "0"] and not b["bar"] and not b["live"]
    assert s["sizes"] == h["sizes"] == b["sizes"]                          # nothing moves
    assert r["kept"]["pressed"] == "true" and "S or Esc to go back" in r["kept"]["bar"] and not r["kept"]["big"]
    assert r["esc"] == {"pressed": "false", "outs": ["0", "0", "0", "0"]}
    assert r["dark"]["blue"] != h["blue"] and r["dark"]["label"] == "rgb(139, 164, 255)"
    assert r["tapped"] == "true"
    u = r["used"]
    assert u["adjusted"] == 1 and u["outs"] == ["+12", "+6", "0", "0"] and u["sizes"][0] == s["sizes"][0]
    assert "Suggested" in u["box"] and "Undo" in u["box"] and "Use for more captures…" in u["box"]
    assert u["dots"] == [f"{files[6]}, looked at, suggested setting"]
    assert r["undone"] == {"outs": ["0", "0", "0", "0"], "dots": 0}
    d = r["dialog"]
    assert d["pick"] == "unchecked" and "The rest of A3_P1\n1 capture" in d["text"] and "Every capture not checked yet\n1 capture" in d["text"]
    assert "In 1 folder: A3_P1" in d["text"] and "captures you set yourself are left as they are" in d["text"]
    assert "Counts are redone for this capture, about" in d["text"] and "(brightness +12)" in d["text"]
    assert "Use for 1 capture" in d["text"]
    assert "Used the suggestion for 1 capture in A3_P1." in r["done"]
    assert r["after"] == {"dots": 2, "sources": ["suggested", "suggested"]}
    st = r["settings"]
    assert "Kept on this Mac" not in st["box"] and "learned_brightness" not in st["box"]
    assert "Suggested look appears in the corner of the image" in st["box"] and "press S" in st["box"] and "hold" not in st["box"]
    assert "Off: no suggestions; it still learns from how you set images, on this Mac only." in st["box"]
    assert "Green" in st["box"] and "within 5 steps of yours for the last 3 images; leaving the standard would have been 12 steps off. Suggesting on step 3." in st["box"]
    assert "at most half as far from yours as the standard is" in st["box"] and st["on"] == "true"
    for mode in ("light", "dark"):                                          # On sits where Python does under its heading
        on, engine = st[mode]
        assert abs(on) <= 1 and abs(on - engine) <= 1, st
    assert "Forget everything learned on this Mac" in st["ask"] and st["kept"]
    assert app.get("/api/learn")["channels"]["FITC"]["choices"] == 6        # accepted: not learned from


def test_the_gap_chart_shows_the_threshold_and_far_guesses_honestly(app, page):  # noqa: F811
    """With a threshold of 14 steps the dashed line sits in the lower half of the chart, not pinned to the top; gaps up to
    4 times the threshold are drawn where they are, and one further off is hollow at the top edge, never on the line.
    The sentence beside it wraps in a narrow column."""
    r = page("""
        const svg=html=>{const d=document.createElement('div');d.innerHTML=html;return d.firstChild};
        const s=svg(gapChart({gaps:[3,20,40,90,10],medians:[3,11,20,30,20],on:false},14));
        const ys=[...s.querySelectorAll('circle')].map(c=>+c.getAttribute('cy')),thr=+s.querySelector('.thr').getAttribute('y1');
        const small=svg(gapChart({gaps:[1,2,3],medians:[1,1.5,2],on:true},5));
        await go('settings','#learnbox');
        return {ys,thr,over:[...s.querySelectorAll('circle')].map(c=>c.classList.contains('over')),
                smallThr:+small.querySelector('.thr').getAttribute('y1'),
                maxw:getComputedStyle(document.createElement('p')).maxWidth, css:[...document.styleSheets].some(sh=>{try{return [...sh.cssRules].some(r=>r.cssText.includes('.learn .lrow p')&&r.cssText.includes('max-width'))}catch(e){return false}})}
    """)
    assert 20 <= r["thr"] < 36                                 # lower half of a 40 px chart, below the top edge
    assert r["ys"][0] > r["thr"] > r["ys"][1] > r["ys"][2]     # 3 under the line, 20 and 40 above it, in order
    assert r["over"] == [False, False, False, True, False] and r["ys"][3] == 4.0
    assert 20 <= r["smallThr"] < 36 and r["css"]         # at most halfway up


def test_off_shows_nothing_but_learns_and_on_shows_it_at_once(app, page):  # noqa: F811
    """Suggestions off (the default): set by hand, the app learns quietly, no label on the image, Settings shows the line
    and says it is off. Turned on in Settings: the label is there on the next capture."""
    files = [r["file"] for r in app.get("/api/folder/A3_P1")["summary"]]
    by_hand(app, files[:6], on=False)
    assert app.get("/api/learn")["on"] is False
    q = lambda f: f.replace(" ", "%20")
    r = page(f"""
        const wait=ms=>new Promise(r=>setTimeout(r,ms));
        await go('images-A3_P1/{q(files[6])}','#sugbox');await wait(1500);
        const off={{label:!!$('#sugbox [data-sugl]'),keys:document.body.innerText.includes('suggested look')}};
        await go('settings','#learnbox .lrow svg');
        const settings={{box:$('#learnbox').innerText,off:$('[data-learnon="0"]').getAttribute('aria-pressed')}};
        await click('[data-learnon="1"]');await until('turned on',()=>$('[data-learnon="1"]').getAttribute('aria-pressed')==='true');
        await go('images-A3_P1/{q(files[6])}','#sugbox [data-sugl]');
        return {{off,settings,on:!!$('#sugbox [data-sugl]'),trouble:trouble()}}""")
    assert r["trouble"] == []
    assert r["off"]["label"] is False
    assert r["settings"]["off"] == "true" and "Turn suggestions on above to see them on step 3." in r["settings"]["box"]
    assert r["on"]
    assert app.get("/api/learn")["channels"]["FITC"]["choices"] == 6
