# Progress log: fiji-cell-processing
<!-- plog:v1 -->

## Overview
Automates the lab's manual Fiji processing of Nikon confocal `.nd2` scans (tube cross-sections, 2 cuts × 4 scans per position). It orients each scan so the tube center is on the left, applies a fixed brightness/contrast to the saved images, and counts green (live) and red (dead) particles with a Python port of Fiji's Analyze Particles that matches Fiji exactly. A local web app (`app.py`) walks others through choosing folders, checking positions, image quality and counts, and writes one complete results folder per scan folder. Plots and overrides come next.

## Entries
<!-- Newest at the bottom. Format is read by the HTML view; see ~/.claude/rules/progress-log.md -->

### 2026-12-14 · Local web app for checking and processing scans
- **Asked:** A custom local page in the experiment tracker's style that others can run without Claude Code; output to a separate, selectable folder; no overrides yet.
- **Decision:** Python standard-library server (app.py) plus a plain HTML/JS page (web/), started by Start.command / Start.bat with uv; Python engine by default, Fiji optional.
  - Why: No extra web framework to install on other machines; the Python engine matches Fiji exactly and needs no Java.
  - Rejected: Streamlit: generic look and less control over the step-by-step check flow.
- **Problem:** Stage x/y are mirrored relative to the images, so a stage-coordinate map contradicted the turned images.
- **Fix:** The position map is drawn as the raw images face (x=-dx, y=dy).
- **Result:** Processing moved into cellpipe/pipeline.py (also used by process.py). Each folder now gets outlines, a quality check, run_info.json and per-folder summary.csv. Tested on JZ2_017 A3_P1, A3_P3, A4_P2; Python and Fiji still agree on 8790/8790 particles.

### 2026-12-14 · App: one bar per step, keyboard review flow
- **Asked:** Replace the per-folder dashes with one bar per step; keep scroll position when switching folders; add keys, Enter = checked.
- **Decision:** Enter marks the step checked and jumps to the next folder still to look at; U undoes; up/down, 1-5 and Z work on the counts page.
  - Why: Lets a reviewer go through all folders in one step without the mouse.
- **Problem:** Scroll still reset to the top because a not-yet-loaded folder briefly rendered a short Loading page.
- **Fix:** Restore the scroll position after the folder data arrives, and preload the neighbouring folders.
- **Result:** Tested on a separate copy of the app (port 8766, scratch config via CELLPIPE_CONFIG) so the user's results were untouched.

### 2026-12-14 · Plots step, quality viewer, zoom, clearer counts
- **Asked:** Separate quality from counts, working zoom, green/red size bars, explain cells and threshold, no download links, drop before/after labels, and add plotting.
- **Decision:** Plots rendered with matplotlib on the server and shown inline as SVG; replicate unit defaults to sample (positions averaged), folder as an option.
  - Why: One renderer gives the same figure on screen and in the saved PNG/SVG; positions of one sample are not independent.
  - Rejected: Drawing charts in the browser too: two renderers that could disagree with the saved files. Old #99CC99/#CC6666 colours: failed the colour-blind check.
- **Problem:** Plot page fired repeat requests while loading, and a late answer overwrote a newer plot.
- **Fix:** One request per option set; answers for an outdated option set are ignored.
- **Result:** Compare, center-to-outer profile and X-vs-area scatter work on 8 JZ2_017 folders; save writes PNG, SVG, CSV and JSON to results/plots.

### 2026-12-14 · Images and counts merged; plots cached
- **Asked:** Merge the quality and counts steps into one page; plots were slow on every tab.
- **Decision:** One step 'Check images and counts': image on the left, the capture's cell and quality numbers on the right; check marks now use the step key 'images'.
- **Problem:** Each plot was re-rendered on every visit, and the scatter SVG was 7.8 MB (one vector mark per cell).
- **Fix:** Scatter points rasterized inside the SVG (0.08 MB); server and page cache plots per options and finished folders; other tabs prefetched; matplotlib loaded at startup.
- **Result:** First plot about 0.5 s, tab switches and revisits instant (8 test folders).

### 2026-12-14 · Image viewer: trackpad zoom and large view
- **Asked:** Align the image with its details panel; replace click-to-zoom with two-finger scroll zoom at the cursor and a click for a bigger view; explain 'sample' in plots.
- **Decision:** Continuous zoom (1-16x) via wheel/pinch at the cursor with drag to move; click or Space opens a full-window view; layer bar spans both columns so image and panel tops align.
  - Rejected: Fixed zoom steps with +/- buttons: user found them clumsy.
- **Result:** Tested on a separate copy: tops aligned, zoom at cursor, large view with up/down and Esc; plots page explains sample (A3 = one tube, positions averaged) vs scan folder.

### 2026-12-14 · Live/dead by area per pixel
- **Asked:** Quantify live/dead as area, not counts: samples are colonies that can be part live, part dead (BactoView: green counterstain, red = dead).
- **Decision:** Per pixel on raw thresholds: red = dead (with or without green), green without red = live; report live/dead % of image and dead share of stained area, plus a 16-band center-to-outer area profile.
  - Why: 60-94% of red pixels are also above the green threshold; the old composite hue method labels those as live, so it undercounted dead (e.g. A3_P1 dead 0.10% composite vs 0.42% by pixel).
  - Rejected: Per-colony live/dead with a red-fraction cutoff: needs an arbitrary rule and colonies are mixed.
- **Result:** Pipeline 1.1 (summary columns, area_profile.csv); page and plots use area; old folders show as needing processing again.

### 2026-12-14 · Audit: A3_P2 dead share vs what the image shows
- **Asked:** Why A3_P2/Captured shows ~50% dead area with 70 green vs 24 red colonies when the image looks mostly green.
- **Problem:** 55% of dead pixels have raw red 570-1000: above the automatic red threshold (570) but below the red display black point (1000), so they are counted but drawn black.
- **Result:** No code bug: 6 large dim red objects on the left hold ~7,900 of 9,234 dead px; 424 of 463 live pieces are under 50 px. Proposed lowering the red display start to ~500 (display only); awaiting the user's decision.

### 2026-12-14 · Threshold on the display image by default
- **Asked:** Red threshold 570 counted dim red invisible at the usual 1000-3100 display; user's usual results look like the 1000 display.
- **Decision:** Default threshold_on = display: Default auto-threshold on the 8-bit image after the display range, as old macro 3 did on the B&C-applied PNGs; thresholds reported in raw units plus the 8-bit level.
  - Why: Auto-threshold over the raw full range lands near the background (red median 3), counting faint haze and out-of-focus objects.
  - Rejected: Keep raw thresholds and only lower the red display start: would show the haze but keep counting it.
- **Result:** A3_P2 thresholds ~1570-1760 instead of 570-740; folder dead share 26% instead of 49%. User's experiment setting switched; folders need processing again.

### 2026-12-14 · Step 3: tube direction, as-scanned layer, help text; B&C plan chosen
- **Asked:** Folder name beside captures, direction instead of degrees, panel alignment, raw layer, per-capture brightness/contrast with saving only at step 4, updated explanations.
- **Decision:** Panel says 'Cut N · tube left/top/right/bottom'; 'As scanned' layer = composite turned back in the browser (CSS rotate, no new files); help text rewritten. For B&C the user chose staging: process into a working folder, save at step 4.
  - Why: Recompute after a B&C change takes ~0.1 s per capture and one capture is ~6 MB in memory, so staging costs only disk (~54 MB per folder).
  - Rejected: Long direction sentence: user found it too long. Rewriting files in place on each adjustment: user wants nothing written before step 4.
- **Result:** Direction label, as-scanned layer (checked against raw A3_P2) and help text are live; folder-name placement and panel position await the user's pick from mockups; B&C build follows.

### 2026-12-14 · Per-capture brightness/contrast, save at step 4, new step 3 layout
- **Asked:** Adjust green/red brightness and contrast per capture (counts follow), write nothing to the results folder until step 4; folder name beside the image; better step 3 layout; degrees wording kept.
- **Decision:** Processing writes a hidden working copy (.cellpipe_work); sliders preview in the browser from the raw 12-bit channels and redo the capture on release (~0.2 s); adjustments in cellpipe_adjustments.json; Save copies to <results>/<folder> with TIFFs hard-linked; plots read saved folders only. Layout from a designer subagent: image and 380px panel side by side, green and red as two columns.
  - Why: Recompute is fast and one capture is ~6 MB, so staging costs only disk; hard links avoid duplicating the 48 MB of TIFFs per folder.
  - Rejected: Updating results in place on each adjustment: user wanted nothing written before step 4.
- **Problem:** Version stamp had 1 s resolution, so an edit right after saving still showed Saved.
- **Fix:** Added an edit counter to the working-copy version.
- **Result:** Tested on a test copy: process, drag preview, commit, use for all, reset, reset all, save, plots from saved folders.

### 2026-12-14 · Fix stuck step 3 after adjusting; brightness/contrast sliders
- **Asked:** Page stuck on Loading after an adjustment; sliders should be brightness and contrast, not black/white point.
- **Problem:** Folders processed before per-capture ranges had no range columns; adjusting one capture left NaN in the others, and NaN in the JSON reply made the browser fail to read it, leaving Loading forever.
- **Fix:** Missing ranges are filled with the experiment's; the server turns NaN into null in every reply; a failed load shows the error and Try again; repaired the four affected working copies, keeping the user's adjustments.
- **Decision:** Brightness and contrast sliders (Fiji-like) set the same display range: brightness shifts it, contrast scales its width by up to 4x either way; 0/0 = standard; the raw range is shown. The range may go below 0 so sliders don't jump.
- **Result:** Tested on an old-format test folder: no NaN, page loads, counts update, sliders hold their values.

### 2026-12-14 · Finer B&C sliders, merged instructions
- **Asked:** Sliders too sensitive for micro adjustments; remove Look-for text; merge repeated instructions; space Reset and Use for all.
- **Decision:** Full slider travel is now ±25% of the standard range width for brightness and ×/÷1.5 for contrast (was ±100% and ×/÷4); key and zoom hints live once in the page footer.
  - Why: User only needs small adjustments.
- **Result:** One brightness step moves the green range by about 8 of 4095.

### 2026-12-14 · Design pass on the app
- **Asked:** Designer subagent scan: tighten the step 3 panel and remove duplicate keyboard instructions.
- **Decision:** CSV links moved into the Green/Red table; slider values inline; Reset and Use for all on one line; each key hint lives next to its control and the footer is short; step 2 diagram note shown once; step 1 gets a step bar.
- **Result:** Slider block 234 to 115 px tall; no console errors; slider preview still works.

### 2026-12-14 · Rename to THB Confocal Process; smallest particle default 1
- **Asked:** Rename the app and set the default smallest particle to 1 px.
- **Decision:** Default min_size 1 (app and command line); app title, header, start script, README and default results folder name renamed. Internal package name cellpipe kept.
  - Why: A particle is at least 1 px, so 1 counts the same as the old 0 (every particle); renaming the package would break nothing for users but churn code.
- **Result:** The user's own setting stays 2 until they change it.

### 2026-12-14 · Plots in the lab's publication style
- **Asked:** Apply the style of the old plotting scripts and the slide guidance: box around the plot, no grid, lab colours.
- **Decision:** Settings from research_publication.mplstyle (2 pt black box, outward black ticks left/bottom only, 14/12/11 pt text, 2.5 pt lines, 4.6x4 in panels, 500 dpi); bars outlined in black; capped black error bars thinner than the box; conditions A #D02D6C, B #2AAA92 (then #3F3FA8, #8C8C8C); live #99CC99 and dead #CC6666 in the scatter; panel titles replaced by y-axis labels.
  - Why: Matches the lab's existing figures and the slide's comments (borders on bars, caps on error bars, not-too-thick error bars, ticks only on x and y axes, no faint colours).
  - Rejected: Keeping the colour-blind-checked green/red per measure: the user gave a condition colour guide.
- **Result:** Checked all four plot types rendered on six test folders.

### 2026-12-14 · Live/dead side-by-side bars, per-panel saving
- **Asked:** Live and dead bars next to each other like the lab's older plots, no n= on labels, save each panel separately, remove old-notebook wording.
- **Decision:** New style 'Live and dead side by side' (green/red outlined bars, capped SD, replicate dots, legend above the plot); new 'Bars for: Each sample' (dots = that sample's positions); n moved to the table; saving writes <plot>__<panel>.png/.svg for every panel of multi-panel plots; notes wrap to the figure width.
- **Result:** Rendered all plot types on seven test folders; per-panel files written for compare, profile and scatter.

### 2026-12-14 · Teal/rose plot palette, taller panels
- **Asked:** Use the teal + rose palette (A live #00695C, B live #80CBC4, A dead #AD1457, B dead #F48FB1); keep the plot controls on one row; make plots less flat.
- **Decision:** Live = teal, dead = rose, dark for A, light for B, in every plot (condition bars by measure, profile lines, paired bars, scatter dots); scatter key sits above each panel; control labels shortened (Area/Colonies, Condition/Position/Sample, Live + dead); panels 4.6x4.8 in.
  - Why: Pressed option is bold and the long labels wrapped the controls onto a second row.
- **Result:** Controls stay on one row at 1000 px wide; all plot types rendered and checked.

### 2026-12-14 · Ready to share: README, optional Fiji, public repo
- **Asked:** Wrap up: clear instructions for colleagues using the Python engine, final review, publish to a new GitHub repo.
- **Decision:** README rewritten for lab users (install, five steps, expected folder layout, troubleshooting); Fiji engine moved to an optional extra (uv run --extra fiji) so a normal install needs no Java; olive/rose plot palette (A live #545A1F, B live #BCC282, A dead #A83A55, B dead #ECB0BC); repo public at github.com/enpuyou/thb-confocal-process.
  - Rejected: Publishing old_scripts/ and sample_image/: colleague's paths and lab data stay local (gitignored).
- **Result:** Fresh clone installed with uv sync, processed A3_P1 from the command line, app started and drew the plots; 21 files published, no personal paths.

### 2026-12-14 · Step 3 capture dots
- **Asked:** An indicator of which captures of a folder have been looked at on step 3, so arrowing through them you know how many are left.
- **Decision:** Option A: one dot per capture under the title (filled = looked at, ringed = open now, dashed = retake not used) and 'N of M looked at, K to go'; a capture counts after 1 s on screen; dots jump on click; stored in cellpipe_checks.json per processing run; Enter warns if some are not looked at, without blocking.
  - Rejected: Thumbnail strip (takes space, thumbnails too small to judge) and a checklist (long, repeats the table).
- **Result:** Tested on a test copy: arrowing past quickly doesn't count, 1 s does, survives reload, Enter shows the reminder.

### 2026-12-14 · Wider brightness/contrast range
- **Asked:** Sliders need a slightly greater range.
- **Decision:** Full travel now ±40% of the standard range width for brightness and ×/÷2 for contrast (was ±25% and ×/÷1.5).
  - Why: Still fine enough for small moves (one brightness step moves green by about 12 of 4095) but reaches further.

### 2026-12-14 · Interactive, configurable plots
- **Asked:** Make the plots page more interactive and configurable, like Streamlit: hover and click, include/exclude, names and order, axes, size and export (options 1, 2, 3, 4, 6).
- **Decision:** Keep matplotlib drawing the plots and add controls around it. Each dot, bar and line point gets an id in the SVG, and the server sends what each one is, for hover text and click-through to step 3. Names, order, left-out folders and captures, labels and titles go in cellpipe_figure.json; axis, size and text size are plot options. PDF is added to the saved files.
  - Why: What's on screen stays exactly what gets saved, in the lab style.
  - Rejected: Redrawing in the browser with Plotly or Vega: smoother, but two versions of every plot that can drift apart.
- **Result:** Tested on a 6-folder test copy: rename, reorder, hide a folder, leave out a capture from step 3, title, fixed axis, panel height, hover tip, click to step 3, and saving with a left-out CSV and PDF all work. Colours follow the condition, so hiding or reordering doesn't repaint.

### 2026-12-14 · Results folder tied to its scan folder
- **Asked:** Make sure switching to another experiment can't mix results or overwrite them.
- **Decision:** Each results folder records its scan folder in cellpipe_source.json; older results folders are recognised from the source path in their run_info.json. Choosing another scan folder with the results folder unchanged switches to that scan folder's last results folder, or a new one in Documents. Using a results folder that belongs to another scan folder needs a confirmation.
  - Why: Folder names like A3_P1 repeat between experiments, so a shared results folder would mix plots and replace results on save.
  - Rejected: Refusing outright: a scan folder that was moved or copied to another drive has a new path but is the same experiment.
- **Result:** Tested: a different scan folder gets a 409 and a confirmation; declining restores the fields; accepting records the new owner; the reverse direction is caught too.

### 2026-12-14 · Clearer labels table and in-page folder warning
- **Asked:** The labels fields were confusing, and the warning for another experiment's results folder looked out of place.
- **Decision:** Labels are a table: where the label sits (Title, Y axis panel N, X axis), its standard text, and your text. The browser pop-up is replaced by a note under the folder fields with Use a new folder, Use it anyway, and Cancel.
  - Why: The old fields showed the standard text twice (as field name and placeholder); the pop-up didn't match the app.
- **Result:** Tested on a test copy: renaming a Y label shows in the plot; all three warning buttons do what they say.

### 2026-12-14 · Plot saving reworked; check times on step 4
- **Asked:** Saving wrote every format at once with messy names, and there was no way to see what was saved. Step 4 should show when the images were checked.
- **Decision:** Save opens a form: a name (from the plot or its title), PNG/SVG/PDF tick boxes and an each-panel option, remembered between saves. Files are '<name>.<ext>' and '<name> - <panel>.<ext>'. A note in plots/.cellpipe records each plot's options, figure settings and a data signature, so the page can say saved / changed since / not saved and list every saved plot (Open, Show in Finder, Delete to Trash). Older saves are listed by their old names. Check marks now record their time, shown on step 4 with processed and saved times.
  - Why: One-click export of everything filled the folder; the user wants control and a record of what's done.
  - Rejected: Dated subfolders per save: harder to find the latest figure.
- **Result:** Tested on a test copy: named save with PNG+PDF+panels wrote 9 files; renaming a condition showed 'Changed since it was saved'; delete moved files to the Trash; Open restored the plot; step 4 showed the images-checked time.

### 2026-12-14 · Shared results: copied scans count, results-only mode
- **Asked:** Make a results folder usable on a colleague's laptop, with or without the scans.
- **Decision:** Compare scans by file names and sizes only; open a results folder with no scans read-only.
  - Why: Downloads and zips reset modification times, which made copied scans look changed; colleagues often get only results.
  - Rejected: Keeping modification times in the comparison (false 'changed' after any copy); a separate viewer app (duplicates the UI).
- **Problem:** Results-only capture rows had empty cells, so the folder detail crashed (NaN to int).
- **Fix:** Fill empty layout cells with defaults.
- **Result:** Tested: dates reset still Done with marks kept, older marks still count, a missing scan is still caught; results-only shows images, counts and plots and refuses process/check/save. Step 1 also says when the results or scan folder isn't found.

### 2026-12-14 · Automated tests and methods text
- **Asked:** Add tests for the basic features and a methods paragraph; remove the JZ2_019 leftovers and the JZ2_017 working copies.
- **Decision:** Tests run the real app on temporary copies of one sample folder; the methods text is built from run_info.json and summary.csv of saved folders, with bracketed gaps for what isn't recorded.
  - Why: End-to-end tests catch breaks in the server and the pipeline together; recorded settings can't drift from what was actually run.
  - Rejected: Mocked results (would miss format changes); writing the text from the current settings (may differ from what was run).
- **Result:** 25 tests pass in about 20 s; 4 deliberate breaks were each caught. A2_P1's 8 manual rotations are now a test. Working copies shared the raw TIFFs by hard link, so removing them freed about 100 MB, not 987 MB.

### 2026-12-14 · Save removes the working copy; smaller ZIP
- **Asked:** Remove working copies once saved, leave unneeded files out of the ZIP, don't install the test tool for colleagues.
- **Decision:** Save compares the copy byte for byte, swaps it in, then removes the working copy; .gitattributes export-ignore for tests, docs and developer scripts; uv default-groups is empty.
  - Why: A failed save must never lose the reviewed version; colleagues install from the ZIP.
  - Rejected: A signed Mac/Windows installer (too much upkeep for a few colleagues).
- **Result:** 27 tests pass, including a failed save. A fresh unzip has 19 files (186 KB), starts and has no pytest.

### 2026-12-15 · Legend position option for plots
- **Asked:** choose whether the plot legend is horizontal on top or vertical on the side
- **Decision:** a Legend choice in the plot options (top or side; center to outer also keeps Inside); the figure widens for a side legend
  - Why: panels keep their size, so figures with different legend places still match
  - Rejected: squeezing the legend into the same figure width, which shrinks the panels
- **Result:** works for live+dead bars, center to outer, and position and size; kept with saved plots and in the suggested name; 31 tests pass

### 2026-12-15 · Update button and releases
- **Asked:** an easier way than git or a new ZIP for colleagues to get updates
- **Decision:** an Update button that installs GitHub releases: full ZIP with a file list and checksums, swapped in by start.py while the app is stopped, undone if the new version doesn't start
  - Why: one click, only released versions reach people, and everyone on a version has the same files
  - Rejected: updating at every start (could change the app mid-experiment); downloading only changed files (the whole app is about 195 KB)
- **Result:** tested on an installed copy: a good update, a damaged download and a version that doesn't start; not tried on Windows; 43 tests

### 2026-12-15 · Plot colors per condition
- **Asked:** let the user change the plot colors
- **Decision:** one live and one dead color per condition, kept with the experiment's figure settings
  - Why: a condition keeps its color in every plot
  - Rejected: colors per plot, which lets figures of one experiment disagree
- **Result:** works in all plot types, with a reset to the lab colors; 46 tests

## Known issues
- [ ] JZ2_019 can't be processed: no red (TRITC) channel, 5 captures in a line instead of 4 per cut, and names like FI_D3_r1 aren't split into condition and replicate. Waiting on how the line is laid out.
- [x] Results folder isn't tied to its scan folder: changing only the scan folder can mix experiments or replace results with the same folder names.
- [x] Build per-capture brightness/contrast with staged output saved at step 4
- [ ] 16-bit threshold option and min-size comparison
- [ ] Overrides in the app (rotation, exclude capture)
- [x] Plots page in the app (old notebooks: X vs Area scatter, live/dead bars)
<!-- - [ ] open item   - [x] closed item -->

## Restart
Start the app (opens http://127.0.0.1:8765), or double-click `Start.command`:

```bash
uv run app.py
```

Command line, same processing:

```bash
uv run process.py /path/to/JZ2_017 --out ~/Documents/"THB Confocal Process results"/JZ2_017
```

Check the engines agree: run `process.py` with `--engine python` and `--engine imagej` (with `uv run --extra fiji`) into two folders, then `uv run --extra fiji compare_engines.py <python out> <imagej out>`. Test data: a local copy of an experiment folder (not in the repository; treat scans as read only).
