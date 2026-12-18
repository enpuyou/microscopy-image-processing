"""Learning how the person sets brightness (cellpipe/learn.py): the two methods, how alike experiments are, the gap line
and when it suggests, that a guess is made before the person's choice, that nothing is applied without a click, what is
recorded with the results, Forget, and that updates keep what was learned."""
import json
import os

import numpy as np
import pytest

import start
from cellpipe import learn, methods, updates
from test_updates import NEED, copy  # noqa: F401  the made-up installed app and GitHub

STD = [500, 3600]


def feat(low, top, share):
    return dict(low=low, top=top, share=share, std=STD)


# ---------- the methods

def test_the_offset_is_the_weighted_mean_choice():
    rows = [(np.zeros(3), [2, 0], 1.0), (np.zeros(3), [4, 2], 1.0), (np.zeros(3), [10, 10], 0.0)]
    assert learn.offset(rows) == [3, 1]
    assert learn.offset([]) is None


def test_the_fit_says_what_the_offset_says_with_one_image_and_leans_on_the_measurements_with_many():
    one = [(np.array([0.1, 0.3, 0.02]), [5, 0], 1.0)]
    assert learn.ridge(one, [0.2, 0.9, 0.5]) == pytest.approx([5, 0])
    # dim images brightened more: brightness = 20 - 20 * top
    rng = np.random.default_rng(1)
    tops = rng.uniform(0.2, 1.0, 40)
    many = [(np.array([0.05, t, t / 4]), [20 - 20 * t, 0], 1.0) for t in tops]
    a = learn.offset(many)[0]
    b = learn.ridge(many, [0.05, 0.25, 0.06])[0]
    assert abs(b - 15) < 2 < abs(a - 15)            # B finds what A can't
    # few images: pulled toward the offset, not as far as the plain fit
    few = many[:3]
    X = np.array([r[0] for r in few])
    plain = np.linalg.lstsq(np.c_[np.ones(3), X], np.array([r[1][0] for r in few]), rcond=None)[0]
    x = np.array([0.05, 0.25, 0.06])
    assert abs(learn.ridge(few, x)[0] - learn.offset(few)[0]) < abs(plain[0] + x @ plain[1:] - learn.offset(few)[0])


def test_the_same_choices_give_the_same_guess():
    rows = [(np.array([0.1, t, 0.1]), [round(10 * t), 1], 1.0) for t in (0.2, 0.5, 0.9, 0.4)]
    assert learn.ridge(rows, [0.1, 0.3, 0.1]) == learn.ridge(list(rows), [0.1, 0.3, 0.1])


def test_earlier_experiments_count_by_how_alike_they_are():
    me = dict(layout="tube", red=True, gain={"green": 600}, laser={"green": 2.0}, scanned="2026-06-01")
    assert learn.alike(me, me) == 1
    two_weeks = learn.alike(me, {**me, "scanned": "2026-05-18"})
    months = learn.alike(me, {**me, "scanned": "2026-01-10"})
    assert 1 > two_weeks > 0.8 and months < 0.3
    assert learn.alike(me, {**me, "layout": "spots"}) == pytest.approx(0.2)
    assert learn.alike(me, {**me, "gain": {"green": 700}}) == 0       # another gain: old choices say nothing
    assert learn.alike(me, {**me, "laser": {"green": 3.0}}) == pytest.approx(0.5)


def test_slider_steps_are_those_of_the_page():
    for b, c in ((0, 0), (3, 0), (-17, 25), (40, -60)):
        assert learn.steps(STD, learn.to_range(STD, b, c)) == [b, c]


# ---------- the gap line

def test_only_warm_guesses_count():
    assert not learn.warm({"n": 2, "n_before": 0}) and learn.warm({"n": 3, "n_before": 0})
    assert learn.warm({"n": 0, "n_before": 7, "w": 3.5}) and not learn.warm({"n": 1, "n_before": 3, "w": 1.6})
    e = {"images": {f"f/{i}": {"seq": i, "guess": {"FITC": {"A": [0, 0], "std": STD, "n": i - 1, "n_before": 0}},
                               "chose": {"FITC": {"std": STD, "range": learn.to_range(STD, 10 * i, 0)}}} for i in range(1, 6)}}
    assert learn.gaps(e, "FITC", "A") == [40, 50] and learn.gaps(e, "FITC", "A", only_warm=False) == [10, 20, 30, 40, 50]
    assert learn.points(e, "FITC", "A") == [(40, 40), (50, 50)]


def test_it_suggests_only_with_enough_close_and_useful_guesses():
    good = [(2, 12)] * 3
    assert learn.rule(good[:2], 5) == [False, False]                   # fewer than MIN warm guesses: not yet
    assert learn.rule(good, 5) == [False, False, True]
    assert learn.rule([(2, 12), (30, 12), (2, 12)], 5)[-1]             # one far guess: the middle stays close
    assert not learn.rule([(6, 12)] * 3, 5)[-1] and learn.rule([(6, 12)] * 3, 6)[-1]     # within the threshold
    # usefulness: the guess must miss by at most half of what the standard misses by, and the standard by more than FLOOR
    assert not learn.rule([(4, 6)] * 5, 5)[-1]                         # barely better than leaving it
    assert not learn.rule([(0, 0)] * 5, 5)[-1] and not learn.rule([(1, 4)] * 5, 5)[-1]  # keeps the standard
    assert learn.rule([(4, 8)] * 5, 5)[-1] and learn.medians([0, 2, 4]) == [0, 1, 2]


def test_once_on_it_stays_on_until_clearly_worse():
    s = [(2, 12)] * 4
    on = learn.rule(s + [(7, 12)] * 4, 5)
    assert on == [False, False, True, True, True, True, True, True]    # 7 is above 5 but within 1.5 × 5: no flicker
    assert learn.rule(s + [(7, 12)] * 4, 5)[-1] and not learn.rule([(7, 12)] * 4, 5)[-1]     # ... but 7 doesn't turn it on
    off = learn.rule(s + [(9, 12)] * 4, 5)
    assert off[:4] == [False, False, True, True] and off[-1] is False  # a change of mind: off
    assert off.index(False, 3) == 6                                    # after 3 far guesses in a row, before the middle moves
    assert not learn.rule(s + [(9, 9)] * 4, 5)[-1]                     # no closer than the standard: off


def test_the_rule_is_the_same_every_time():
    rng = np.random.default_rng(3)
    pts = [(int(a), int(b)) for a, b in rng.integers(0, 20, (30, 2))]
    assert learn.rule(pts, 7) == learn.rule(list(pts), 7)


def _person(tmp_path, choices):
    """An experiment where the person set green to each brightness in choices, on images measured alike in pairs."""
    std = [500, 3600]
    d = {"on": True, "experiments": {"E": {"images": {}}}}
    for i, b in enumerate(choices):
        f = dict(low=100.0 + 50 * (i // 2), top=3000.0, share=0.1, std=std)
        d["experiments"]["E"]["images"][f"F/{i}"] = {"seq": i, "feat": {"FITC": f}, "chose": {"FITC": {"std": std, "range": learn.to_range(std, b, 0)}}}
    return d


def test_the_threshold_is_the_persons_own_scatter_between_the_floor_and_the_cap(tmp_path):
    assert learn.scatter(_person(tmp_path, [3, 3]), "E", "FITC") is None                   # too few to tell
    assert learn.threshold(_person(tmp_path, [3, 3]), "E", "FITC") == learn.FLOOR
    steady = _person(tmp_path, [3, 4, 2, 3, 5, 4, 3, 3])                                  # alike images, nearly alike settings
    assert learn.scatter(steady, "E", "FITC") <= 2 and learn.threshold(steady, "E", "FITC") == learn.FLOOR
    loose = _person(tmp_path, [0, 10, 2, 12, 5, 14, 1, 11])                               # 10 steps apart on alike images
    assert 9 <= learn.scatter(loose, "E", "FITC") <= 10 and learn.threshold(loose, "E", "FITC") == 10
    wild = _person(tmp_path, [0, 60, 0, 60, 0, 60, 0, 60])
    assert learn.threshold(wild, "E", "FITC") == learn.CAP


def test_one_identical_pair_does_not_make_the_threshold_tiny(tmp_path):
    """As in the owner's first experiment: two alike images set the same, the others 10 or more steps apart. The middle of
    all pairs is used, not of the closer half, so the threshold is the person's real scatter, not the floor."""
    d = _person(tmp_path, [17, 17, 5, 15, 25, 13, 30, 18])
    pts = [(learn._x(im["feat"]["FITC"]), learn.steps(STD, im["chose"]["FITC"]["range"])) for im in d["experiments"]["E"]["images"].values()]
    assert learn.nn_scatter(pts, closer_half=True) <= 5            # as before: one pair pulled it to the floor
    assert learn.scatter(d, "E", "FITC") >= 10 and learn.threshold(d, "E", "FITC") >= 10


def store(tmp_path, name=learn.FILE):
    """A file of what was learned, with suggestions turned on."""
    p = str(tmp_path / name)
    learn.set_on(p, True)
    return p


ABOUT = dict(layout="tube", red=False, scanned="2026-06-01")


def adjust(p, key, b, f=None, exp="E", about=ABOUT, kind="hand"):
    """The page shows an image (its guess is made), then the person sets brightness b."""
    f = f or feat(100, 2000, 0.1)
    g = learn.guess(p, exp, about, key, {"FITC": f})
    learn.record(p, exp, about, key, {"FITC": (learn.to_range(STD, b, 0), STD)}, kind)
    return g


def test_a_guess_is_made_before_the_choice_and_kept(tmp_path):
    p = store(tmp_path)
    assert adjust(p, "f/1", 3) == {}                     # nothing learned yet: no guess
    g = adjust(p, "f/2", 9)
    assert g["FITC"]["A"] == [3, 0]                      # made from image 1 only
    d = learn.load(p)
    im = d["experiments"]["E"]["images"]["f/2"]
    assert im["guess"]["FITC"]["A"] == [3, 0] and learn.gaps(d["experiments"]["E"], "FITC", "A", only_warm=False) == [6]
    learn.guess(p, "E", ABOUT, "f/2", {"FITC": feat(100, 2000, 0.1)})     # shown again after: the guess stays
    assert learn.load(p)["experiments"]["E"]["images"]["f/2"]["guess"]["FITC"]["A"] == [3, 0]


def test_a_choice_without_a_guess_shown_gets_one_from_what_was_learned_before_it(tmp_path):
    p = store(tmp_path)
    adjust(p, "f/1", 3)
    learn.record(p, "E", ABOUT, "f/2", {"FITC": (learn.to_range(STD, 8, 0), STD)}, "hand", {"FITC": feat(100, 2000, 0.1)})
    assert learn.load(p)["experiments"]["E"]["images"]["f/2"]["guess"]["FITC"]["A"] == [3, 0]


def test_suggestions_come_after_consistent_choices_and_never_for_the_standard(tmp_path):
    p = store(tmp_path)
    for i in range(1, 6):
        adjust(p, f"f/{i}", 12)
    learn.guess(p, "E", ABOUT, "f/next", {"FITC": feat(100, 2000, 0.1)})
    assert learn.suggestion(p, "E", "f/next", {"FITC": STD}) is None     # 2 warm gaps: not sure yet
    adjust(p, "f/6", 12)
    learn.guess(p, "E", ABOUT, "f/next", {"FITC": feat(100, 2000, 0.1)})
    s = learn.suggestion(p, "E", "f/next", {"FITC": STD})["FITC"]
    assert (s["brightness"], s["contrast"], s["from"], s["range"]) == (12, 0, 6, learn.to_range(STD, 12, 0))
    assert learn.suggestion(p, "E", "f/next", {"FITC": s["range"]}) is None     # it is set like that already
    st = learn.status(p, "E")["channels"]["FITC"]
    assert st["gaps"] == [0] * 3 and st["cold"] == 2 and st["nothing"] == 12
    # someone who leaves images as they are, or nearly, gets no suggestion: the standard is as good
    for b in (0, 3):
        q = store(tmp_path, f"keeps{b}.json")
        for i in range(1, 12):
            adjust(q, f"f/{i}", b)
        learn.guess(q, "E", ABOUT, "f/next", {"FITC": feat(100, 2000, 0.1)})
        assert not learn.status(q, "E")["channels"]["FITC"]["on"] and learn.suggestion(q, "E", "f/next", {"FITC": STD}) is None


def test_someone_who_sets_images_at_random_gets_no_suggestions(tmp_path):
    rng = np.random.default_rng(5)
    for width in (40, 12):
        q = store(tmp_path, f"random{width}.json")
        shown = 0
        for i in range(1, 31):
            f = feat(100, float(rng.uniform(1000, 4000)), 0.1)
            learn.guess(q, "E", ABOUT, f"f/{i}", {"FITC": f})
            shown += bool(learn.suggestion(q, "E", f"f/{i}", {"FITC": STD}))
            learn.record(q, "E", ABOUT, f"f/{i}", {"FITC": (learn.to_range(STD, *map(int, rng.integers(-width, width + 1, 2))), STD)}, "hand")
        assert shown == 0


def test_a_similar_experiment_gives_a_head_start_only_if_its_guesses_were_close(tmp_path):
    p = store(tmp_path)
    for i in range(1, 8):
        adjust(p, f"f/{i}", 12, exp="old")
    learn.guess(p, "new", ABOUT, "g/1", {"FITC": feat(100, 2000, 0.1)})
    s = learn.suggestion(p, "new", "g/1", {"FITC": STD})["FITC"]
    assert (s["brightness"], s["from"], s["before"]) == (12, 0, 7)
    # a person who keeps changing their mind gives no head start
    q = store(tmp_path, "other.json")
    for i, b in enumerate([0, 9, 0, 9, 0, 9, 0], 1):
        adjust(q, f"f/{i}", b, exp="old")
    learn.guess(q, "new", ABOUT, "g/1", {"FITC": feat(100, 2000, 0.1)})
    assert learn.suggestion(q, "new", "g/1", {"FITC": STD}) is None
    # an experiment with another gain lends nothing
    r = store(tmp_path, "gain.json")
    for i in range(1, 8):
        adjust(r, f"f/{i}", 12, exp="old", about={**ABOUT, "gain": {"green": 600}})
    assert learn.guess(r, "new", {**ABOUT, "gain": {"green": 750}}, "g/1", {"FITC": feat(100, 2000, 0.1)}) == {}


def test_off_by_default_learns_quietly_and_suggests_once_turned_on(tmp_path):
    p = str(tmp_path / learn.FILE)
    assert learn.load(p)["on"] is False and learn.ON_BY_DEFAULT is False
    for i in range(1, 8):
        adjust(p, f"f/{i}", 12)                                   # off: still learned, quietly
    assert len(learn.load(p)["experiments"]["E"]["images"]) == 7 and learn.status(p, "E")["channels"]["FITC"]["on"]
    learn.guess(p, "E", ABOUT, "f/8", {"FITC": feat(100, 2000, 0.1)})
    assert learn.suggestion(p, "E", "f/8", {"FITC": STD}) is None          # but never suggested
    learn.set_on(p, True)                                          # turned on: the suggestion is there at once
    assert learn.suggestion(p, "E", "f/8", {"FITC": STD})["FITC"]["brightness"] == 12
    learn.set_on(p, False)
    assert learn.load(p)["on"] is False and learn.suggestion(p, "E", "f/8", {"FITC": STD}) is None


def test_a_choice_made_is_kept_and_a_file_of_1_8_0_starts_off(tmp_path):
    p = str(tmp_path / learn.FILE)
    learn.save(p, {"on": True, "experiments": {}})                 # 1.8.0 always wrote on, nobody chose it
    assert learn.load(p)["on"] is False
    learn.save(p, {"on": False, "experiments": {}})                # off was always chosen
    assert learn.load(p)["on"] is False
    learn.set_on(p, True)
    assert learn.load(p)["on"] is True
    learn.forget(p)                                                # forget keeps the choice
    assert learn.load(p) == {"on": True, "chosen": True, "experiments": {}}
    assert learn.status(p, "E")["channels"] == {}


def test_a_broken_file_starts_again_and_is_replaced_whole(tmp_path):
    p = str(tmp_path / learn.FILE)
    for broken in ('{"on": tru', "[]", '{"experiments": 3}'):
        open(p, "w").write(broken)
        assert learn.load(p) == {"on": learn.ON_BY_DEFAULT, "experiments": {}}
    learn.set_on(p, True)
    assert json.load(open(p))["on"] is True and not os.path.exists(p + ".tmp")


def test_what_was_learned_is_never_part_of_an_update(copy):  # noqa: F811
    assert learn.FILE in updates.KEEP and not updates.safe(learn.FILE)
    (copy.dir / learn.FILE).write_text('{"on": true, "experiments": {"x": {}}}')
    copy.release({**NEED, learn.FILE: "{}"})
    with pytest.raises(ValueError):                      # a release that has it is refused
        updates.download()
    copy.release(NEED)
    updates.download()
    assert start.install(str(copy.dir))
    assert json.loads((copy.dir / learn.FILE).read_text())["experiments"] == {"x": {}}


# ---------- in the app, on the sample scans

def ranges(app, b):
    std = app.get("/api/state")["settings"]["display"]
    return {"FITC": learn.to_range(std["FITC"], b, 0), "TRITC": std["TRITC"]}


def test_suggestions_in_the_app_are_applied_only_with_a_click_and_recorded(app):
    files = [r["file"] for r in app.get("/api/folder/A3_P1")["summary"]]
    assert app.get("/api/learn")["on"] is False                       # off until turned on
    app.post("/api/learn", on=True)
    for f in files[:6]:                                   # the person brightens green by 12 steps, six times
        app.get("/api/learn", folder="A3_P1", file=f)
        app.post("/api/adjust", folder="A3_P1", file=f, ranges=ranges(app, 12))
    st = app.get("/api/learn")
    assert st["channels"]["FITC"]["on"] and st["channels"]["FITC"]["gaps"] == [0] * 3
    assert st["file"] == os.path.join(app.dir, learn.FILE)
    before = app.get("/api/folder/A3_P1")
    r = app.get("/api/learn", folder="A3_P1", file=files[6])
    s = r["suggestion"]
    assert r["on"] and list(s) == ["FITC"] and (s["FITC"]["brightness"], s["FITC"]["contrast"]) == (12, 0)
    after = app.get("/api/folder/A3_P1")                   # asking changes nothing
    assert (after["version"], after["adjusted"]) == (before["version"], before["adjusted"]) == (before["version"], 6)
    d = app.post("/api/adjust", folder="A3_P1", file=files[6], suggested=True)
    row = next(x for x in d["summary"] if x["file"] == files[6])
    assert [row["green_display_lo"], row["green_display_hi"]] == s["FITC"]["range"]
    a = d["run_info"]["adjusted"][files[6]]
    assert a["source"] == "suggested" and a["suggested"]["FITC"]["method"] in ("A", "B") and a["FITC"] == s["FITC"]["range"]
    assert "source" not in d["run_info"]["adjusted"][files[0]]
    assert app.call("/api/adjust", {"folder": "A3_P1", "file": files[6], "suggested": True})[0] == 400   # chosen now: none left
    # the last image is looked at, left as it is, and the folder marked checked: it counts, by how far the guess would have moved it
    app.get("/api/learn", folder="A3_P1", file=files[7])
    app.post("/api/check", folder="A3_P1", step="images")
    st = app.get("/api/learn")["channels"]["FITC"]
    assert st["gaps"] == [0] * 3 + [12] and st["choices"] == 7     # the suggestion accepted adds nothing
    # saved, it is in the results and the methods text
    app.post("/api/save", folders=["A3_P1"])
    with open(os.path.join(app.out, "A3_P1", "run_info.json")) as fh:
        assert json.load(fh)["adjusted"][files[6]]["source"] == "suggested"
    m = methods.write(app.out, ["A3_P1"])
    assert "7 images whose ranges were adjusted individually (1 of them was set by accepting a range suggested" in m["text"]
    assert any("7 of 8 images had brightness and contrast adjusted by hand, 1 of them accepted from a suggestion" in n for n in m["notes"])


def test_a_hand_choice_after_a_suggestion_counts_as_by_hand_and_its_gap_against_the_first_guess(app):
    files = [r["file"] for r in app.get("/api/folder/A3_P1")["summary"]]
    for f in files[:6]:                                   # off: learned quietly, never suggested
        app.post("/api/adjust", folder="A3_P1", file=f, ranges=ranges(app, 12))
        assert app.get("/api/learn", folder="A3_P1", file=f)["suggestion"] is None
    assert app.get("/api/learn", folder="A3_P1", file=files[6]) == {"on": False, "suggestion": None}
    app.post("/api/learn", on=True)                       # turned on: there at once
    assert app.get("/api/learn", folder="A3_P1", file=files[6])["suggestion"]
    app.post("/api/adjust", folder="A3_P1", file=files[6], suggested=True)
    d = app.post("/api/adjust", folder="A3_P1", file=files[6], ranges=ranges(app, 19))
    assert "source" not in d["run_info"]["adjusted"][files[6]]
    assert app.get("/api/learn")["channels"]["FITC"]["gaps"][-1] == 7
    app.post("/api/learn", on=False)
    assert app.get("/api/learn", folder="A3_P1", file=files[7]) == {"on": False, "suggestion": None}
    app.post("/api/learn", forget=True)
    assert app.get("/api/learn")["channels"] == {}


def test_an_accepted_suggestion_neither_counts_on_the_line_nor_is_learned_from(tmp_path):
    p = store(tmp_path)
    for i in range(1, 7):
        adjust(p, f"f/{i}", 12)
    learn.guess(p, "E", ABOUT, "f/7", {"FITC": feat(100, 2000, 0.1)})
    s = learn.suggestion(p, "E", "f/7", {"FITC": STD})["FITC"]
    learn.record(p, "E", ABOUT, "f/7", {"FITC": (s["range"], STD)}, "suggested")
    e = learn.load(p)["experiments"]["E"]
    assert learn.gaps(e, "FITC", "A") == [0] * 3 and len(learn._rows(learn.load(p), "E", "FITC", ABOUT)) == 6
    assert learn.suggestion(p, "E", "f/7", {"FITC": STD}) is None
    learn.record(p, "E", ABOUT, "f/7", {"FITC": (STD, STD)}, "left")            # left as accepted, folder checked: nothing
    assert learn.gaps(learn.load(p)["experiments"]["E"], "FITC", "A") == [0] * 3
    learn.record(p, "E", ABOUT, "f/7", {"FITC": (learn.to_range(STD, 14, 0), STD)}, "hand")   # moved after: theirs, against the first guess
    assert learn.gaps(learn.load(p)["experiments"]["E"], "FITC", "A") == [0] * 3 + [2]


# ---------- the simulation that chose the rule (docs/ideas/scripts/suggestion_rule.py), smaller

def _sim():
    import importlib.util
    f = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "ideas", "scripts", "suggestion_rule.py")
    spec = importlib.util.spec_from_file_location("suggestion_rule", f)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_the_rule_suggests_early_for_consistent_people_and_never_for_random_or_standard_ones():
    sim = _sim()
    kinds = ["offset 2", "offset 4", "image", "random", "random small", "standard", "change"]
    r = sim.table({"new": sim.new_rule(), "old": sim.old_rule}, kinds, range(30))
    new, old = (lambda k: r["new", k]), (lambda k: r["old", k])
    for k in ("offset 2", "offset 4", "image"):
        assert new(k)["never"] == 0 and new(k)["median"] <= 8 and new(k)["precision"] >= 0.7, (k, new(k))
    assert new("offset 2")["precision"] >= 0.95
    for k in ("random", "random small", "standard"):
        assert new(k)["share"] <= 0.03, (k, new(k))
    assert old("random small")["share"] > 0.3 and old("standard")["share"] > 0.1     # what the old rule got wrong
    assert new("change")["off"] <= 5


def test_the_owners_first_experiment_would_get_suggestions_sooner():
    """The owner's real choices (docs/ideas/owner_learned_example.json, 8 captures): green never came on under the old
    rule; now after 6 choices, red after 7 (8 before)."""
    sim = _sim()
    f = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "ideas", "owner_learned_example.json")
    if not os.path.exists(f):
        pytest.skip("the owner's example isn't here")
    r = {ch: v for (_, ch), v in sim.replay(f).items()}
    assert (r["FITC"]["old"], r["FITC"]["new"]) == (None, 6)
    assert (r["TRITC"]["old"], r["TRITC"]["new"]) == (8, 7)
