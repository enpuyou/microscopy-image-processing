"""The text of a problem report: useful, and without paths or names, because issues are public."""
from cellpipe import report


def test_paths_and_folder_names_are_left_out():
    t = report.clean("[Errno 2] No such file: '/Users/me/My scans/JZ9_001/A3_P1/Captured 2.nd2' in A3_P1, not A3_P11", ["A3_P1", "JZ9_001"])
    assert t == "[Errno 2] No such file: '(path)' in (folder), not A3_P11"
    assert report.clean(r"C:\Users\me\x.nd2") == "(path)" and report.clean("/api/plot: 3/4 of it") == "/api/plot: 3/4 of it"


def test_errors_say_where_they_happened():
    report.errors.clear()
    try:
        {}["x"]
    except KeyError:
        report.note_error()
    assert "KeyError: 'x' [test_report.py:" in report.errors[-1]
    assert "KeyError" in report.text({}, [], [], [])
    report.errors.clear()


def test_in_the_app(app):
    r = app.post("/api/report", page={"step": "Step 3", "layer": "Outlines"}, problems=["/api/adjust: A3_P1 is gone"])
    assert r["url"].endswith("/microscopy-image-processing/issues/new")
    assert "Step 3" in r["text"] and "1 scan folder, tube cuts, green and red" in r["text"] and "(folder) is gone" in r["text"]
    assert "A3_P1" not in r["text"] and str(app.out) not in r["text"] and "scans" not in r["text"].replace("scan folder", "")


def test_the_open_folder_is_described_without_results(app):
    r = app.post("/api/report", page={"step": "Step 3"}, steps=["Opened step 3, A3_P1, Captured", "Set “Green brightness” to 20"], folder="A3_P1", file="Captured")
    t = r["text"]
    assert "Opened step 3, (folder), Captured" in t and t.index("Green brightness") < t.index("Opened step 3")     # newest first
    assert "8 images, done, saved" in t and "Open image: green 500 to 3600, counted above" in t
    assert t.count(" mm, ") == 8 and "Captured: x 0.00, y 0.00 mm, 0 min, cut" in t
    assert "A3_P1" not in t and "dead" not in t and "colonies" not in t.replace("smallest colony", "")
    import urllib.parse
    assert len(urllib.parse.quote(t)) < 5500        # GitHub refuses longer addresses
    assert "The open folder" not in app.post("/api/report", page={}, folder="no such folder")["text"]
