# Progress log: fiji-cell-processing
<!-- plog:v1 -->

## Overview
Automates the lab's manual Fiji processing of Nikon confocal `.nd2` scans (tube cross-sections, 2 cuts × 4 scans per position). It orients each scan so the tube center is on the left, applies a fixed brightness/contrast to the saved images, and counts green (live) and red (dead) particles with a Python port of Fiji's Analyze Particles that matches Fiji exactly. A local web app (`app.py`) walks others through choosing folders, checking positions, image quality and counts, and writes one complete results folder per scan folder. It also processes scans without red (stained area with one cutoff for every image), sets itself up from folder names, stage positions and metadata, and reports what looks unusual. Cells with their own visible color are a possible later case, not planned work: there is no such data yet.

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

### 2026-12-16 · Plan for general-purpose scans and z-stack sums (awaiting approval)
- **Asked:** Support scans without red, with other layouts or cells with their own color, and make SUM_ND Acquisition and SUM_ND Acquisition_composite from the z-stack; plan first, no changes before approval.
- **Problem:** The two hand-made A2_P1 z-stack images use different brightness ranges (green 12982-111962 vs 15093-131428, red 18921-64569 vs 13611-71373), and A2_P1's brightfield range turns most of A3_P1 white.
- **Result:** No code changed. Summing the 60 slices per channel reproduces both A2_P1 images within 1 of 255 on every pixel (max projection doesn't fit); the plain file is green + red, the composite adds brightfield, neither is rotated. Proposed order: z-stack sums, flexible channels, flexible layout and names, plots and methods text, color images once there is a sample. Waiting for the user's approval.

### 2026-12-16 · JZ2_019 surveyed; z-stacks to be rotated; plan revised (awaiting approval)
- **Asked:** Turn the z-stack images like the captures; handle other file names and folder structures without many clicks or becoming an interface for any scan.
- **Decision:** Z-stack images take the rotation of the capture at the same stage spot.
  - Why: All 20 two-stain z-stacks checked (JZ2_017 and A2_P1) sit within 80 um of a capture in their folder.
  - Rejected: Leaving them unrotated as in the hand-made A2_P1 example: the user wants them to match the other images.
- **Problem:** JZ2_019 is a flat lattice with about 5 spots per folder, FITC and TD only, names like FI_D3_r1, and one capture named '-.nd2'. Green detector gain varies 40-60 between captures. A blank image is counted as 1 particle covering 100% of the image; two JZ2_019 captures hit this at the 500-3600 range, saved JZ2_017 results do not.
- **Result:** No code changed. Proposed: detect file kind, channels, layout and name parts, show them once per experiment for confirmation, and support two layouts (tube cuts, separate spots). Waiting for the user's approval.

### 2026-12-16 · Z-stack sums, and images without signal count as 0
- **Asked:** Make SUM_ND Acquisition and SUM_ND Acquisition_composite from the z-stacks, turned like the captures; report unusual scans and let the user decide.
- **Decision:** Add up all slices per channel, take the rotation of the capture at the same stage spot, use the A2_P1 SUM_ND Acquisition range scaled to the number of slices, and scale brightfield by its median. Folders processed before get a button that makes only the z-stacks.
  - Why: The sums match the hand-made images, and saved counts and checks don't have to be redone.
  - Rejected: Listing z-stacks as inputs or raising the pipeline version, which would mark every saved folder as needing processing again; counting on the sums, because cells at different depths overlap.
- **Problem:** A channel dimmer than the display range was counted as 1 particle covering the whole image.
- **Fix:** An image with one value everywhere has no threshold: 0 particles, and a flag that there was no signal above the range.
- **Result:** Within 1 of 255 of the hand-made image; A3_P1's existing files are byte-identical; all 18 JZ2_017 folders' stacks checked; 59 tests. On branch zstack-sums, not committed. A trial of code-only metadata checks found the naming, missing-file, gain and retake cases in JZ2_017 and JZ2_019.

### 2026-12-16 · Scan overview and checks on step 1
- **Asked:** Handle other folder names and layouts without much clicking, and report misnamed, missing or unusual scans with the decision left to the user; no AI in the app.
- **Decision:** cellpipe/survey.py reads only the .nd2 metadata, recognises captures by content, reads all folder names together, tells tube cuts from separate places, and compares each folder with what most folders have. Each finding can be marked fine or the scan left out.
  - Why: Fixed rules on metadata are fast and explainable, and 'usual' comes from the experiment itself, so nothing has to be set up.
  - Rejected: A settings form per experiment (too many clicks), and changing or skipping files automatically (the user decides).
- **Problem:** In JZ2_019 the green detector gain varies from 40 to 60 and goes along with the day, so brightness can't be compared directly between days.
- **Fix:** Reported on step 1 with a table of gain per group; not corrected, because that needs a calibration.
- **Result:** JZ2_017: no findings, all 18 saved folders still done and all 147 rotations unchanged. JZ2_019: 18 findings, including '-.nd2' as probably Captured 1. Processing JZ2_019 still waits for green-only counting.

### 2026-12-16 · Gain check compares group averages
- **Problem:** The check compared the most common gain per group, which is 60 for both FI and SH, so it missed that FI was often recorded lower.
- **Fix:** Compare the average per day and per condition; report a difference above 5%.
- **Result:** JZ2_019: gain averages 54 for FI and 60 for SH, and rises from day 0 to day 6.

### 2026-12-16 · Scans without red are processed (part 3)
- **Asked:** Stained area, colonies, standard brightness and plots for scans without a red channel
- **Decision:** One fixed cutoff for every green-only image: everything above the black point of the chosen brightness range counts. Step 1 suggests the range with four example images; processing waits until it is chosen
  - Why: With few cells an automatic threshold per image counts noise (16.6% stained in a nearly empty image) and moves from about 330 to 1518 between images, so areas can't be compared
  - Rejected: ImageJ Default threshold per image, as for red + green; still available in Settings
- **Problem:** Dim colony edges break into specks of a few pixels: one JZ2_019 image gave 514 colonies, of which 5 are 25 px or larger
- **Fix:** Green-only scans suggest a smallest colony of 10 px; it lowers the area by 5 to 17% and the counts 3 to 75 times. Red + green stays at 1 px
- **Result:** JZ2_019: range 230 to 1900, 15 folders processed without errors; plots warn that the detector gain differs between groups. Red + green output for A3_P1 is unchanged except run_info.json; 90 tests pass

### 2026-12-16 · Z-stack sums compared with ImageJ
- **Asked:** How close the z-stack sum is to Fiji's implementation
- **Result:** ImageJ 1.54p ZProjector (sum) on A3_P1 (60 slices) and JZ2_019 SH_D6_r1 (235 slices): every channel identical, 0 pixels differ. After conversion to 8-bit, 1 pixel of 1048576 differs by 1 in one of three images

### 2026-12-16 · Plot over the days (part 4)
- **Asked:** FI and SH over days 0, 3 and 6, with day 0 as the shared start
- **Decision:** One line per condition through the daily means, one dot per sample, days to scale; folders with a day but no condition start every line that has no earlier day of its own
  - Why: The user confirmed r1 on day 3 and r1 on day 6 are different samples of the same condition
  - Rejected: Joining each replicate's dots across days, which would show samples as if they were followed over time
- **Result:** Offered on step 5 when saved folders cover at least two days. JZ2_019: 0.05% on day 0; FI 1.42% and 4.67%, SH 0.63% and 5.27% on days 3 and 6. 99 tests pass

### 2026-12-16 · Earlier 019 bar plot compared with the app
- **Asked:** Check an earlier plot (median live cell density, SH and FI, days 0, 3, 6, 12, with p-values) said to show JZ2_019
- **Problem:** Its values can't be reproduced from the JZ2_019 scans on the drive: 12 fixed cutoffs and Fiji's automatic threshold at 4 display ranges, with means and medians, all miss. Day 0 is 2% in the plot and 0.05% in the app; there are no day 12 scans
- **Result:** The old green-only notebook lists the same design including day 12, but under JZ2_004, so the plot may be from that experiment; waiting for the user to confirm. Its p-values on days 6 and 12 fit a Welch t-test with n=3 and SD error bars. With medians of captures instead of means, day 6 flips to FI above SH (p about 0.6). No code changed

### 2026-12-16 · Bars, medians and p-values in the plot over days
- **Asked:** The earlier SH/FI plot is from another experiment with the same shape of data; the app should suit such data
- **Decision:** Over the days gets a bar style, a choice of mean or median of a sample's images, and Welch's t-test between the two conditions of each day, written in the note under the figure as not corrected for several days
  - Why: Welch's test with n=3 fits the p-values of the earlier plot on days 6 and 12, and it doesn't assume equal spread
  - Rejected: Testing images instead of samples (images of one sample aren't independent), and p-values with three or more conditions (needs a correction for many pairs)
- **Result:** JZ2_019 FI against SH: p = 0.4459 on day 3 and 0.8342 on day 6 with means. 107 tests pass

### 2026-12-16 · Usability review of the new workflow
- **Asked:** A separate agent reviews the UI/UX of the new and affected parts; suggestions for the user to approve
- **Problem:** 17 findings. Checked and confirmed: the brightness slider on step 3 moves the cutoff of one image (down to -124, then 100% stained with 0 colonies) without a flag; 8 JZ2_019 images have background above the cutoff and aren't flagged after step 1; the gain caution isn't in saved plots; methods text says same cutoff for every image even when one was adjusted
- **Result:** SH_D6_r1 Captured 1 alone decides the day 6 order of the means: SH 5.27% with it, 3.73% without (FI 4.67%). Without all 8 images FI is 3.49% and SH 3.74%. No code changed, waiting for approval

### 2026-12-16 · All 17 review changes and a new step 1
- **Asked:** Make all 17 changes from the usability review, and make the first page look better and easier to use, with an agent's design review
- **Decision:** Step 1 opens with what to do next and what is settled; the folders are laid out as conditions by days instead of a table; findings are one row per kind
  - Why: The required choice sat below a long list of findings, and the table repeated the same status 15 times without showing the experiment
  - Rejected: Keeping the table as a second view: two lists to maintain
- **Decision:** With one cutoff for every image, the sliders on step 3 only change how an image looks
  - Why: They could move one image's cutoff so far that all of it counted as stained
- **Decision:** Position and size uses a log area axis for scans without red
  - Why: A few colonies of over 100,000 px flattened the rest on a plain axis
- **Decision:** The id of a finding holds the facts, not the wording
  - Why: Findings marked as fine came back when the wording changed
- **Result:** 115 tests pass. Red and green output is byte-identical apart from run_info.json, and JZ2_017's 18 saved folders are still done. JZ2_019 areas are unchanged; 8 images are now flagged for background above the cutoff. Not committed.

### 2026-12-16 · Eleven fixes from trying the app: flashing, brightness box, z-stacks on step 3, recent experiments
- **Asked:** Fix flashing, the stuck brightness box, the reused icon, gain warnings, the way back from z-stacks, slow marks, empty space in plots, remembering experiments and the slow folder window
- **Problem:** Pages were rebuilt on every redraw, so images and the step highlight blinked; the brightness box showed answers to abandoned requests
- **Fix:** Redraws change only what differs; only the newest brightness request counts and closing goes back to the saved range
- **Decision:** Laser power and gain are reported only when more than 1.5 times off the experiment's median, and never on the plots
  - Why: Moderate differences are expected, the user said; the groups' gain strips and the methods text still show them
  - Rejected: Warning about every difference inside a folder or between groups: noise the user has to dismiss
- **Result:** One strip on step 3 for captures and z-stacks, Switch to on step 1, the folder window is made in advance (about 0.05 s instead of 0.6 s), notes sit right under the plots. 116 tests pass; red+green results unchanged

### 2026-12-16 · Pages hold still, step 1 tidied
- **Asked:** No page shifts or screen flashes when clicking or using the keyboard; steadier brightness box, aligned folder rows, visible progress and a clear finished state
- **Problem:** Text above the image changed length between captures and z-stacks, so the image moved and had to be scrolled back
- **Fix:** Step 3 keeps one heading per folder and only the viewer changes; every redraw puts the control just used, or the image, back at the same height on screen
- **Decision:** Layout menu has two choices, the recognised one marked (detected)
  - Why: The third choice only repeated the detected one
  - Rejected: Automatic plus two 'always' choices: three entries for two outcomes
- **Result:** Image position unchanged over captures, z-stacks, layers and folders in JZ2_017 and JZ2_019; brightness box keeps its height; 116 tests pass

### 2026-12-16 · Stress test: many, odd and moved experiments
- **Asked:** Test what the current data doesn't cover (many scans, odd names, missing folders) and make all necessary fixes.
- **Problem:** 22 points found with made-up experiments: results written to a new empty folder when the old one had moved, two windows changing each other's experiment, WT1 to WT3 read as three conditions, one red image turning a green experiment into red and green, a short past-scans list, pages too long with 150 folders.
- **Fix:** Nothing is written while the results folder is gone; each request names its experiment; names, red or green by majority and plot groups corrected; a condition menu above 24 folders; an image taken with other settings is reported once.
- **Result:** 131 tests pass (15 new); red and green results byte-identical except run_info.json; first reading of 150 folders 4.7 s instead of 8.3 s. Not tested: Windows, a network drive, a full disk, Safari, Firefox.

### 2026-12-16 · Past scans, hiding step bar, flags shown once
- **Asked:** A history of scans, a top bar that gets out of the way, no text when nothing is flagged, plot axes kept per kind of plot.
- **Decision:** Three last experiments on step 1 plus a searchable list; the bar hides 3 s after it starts covering the page and returns after scrolling up 120 px or resting the pointer at the top edge; a flag is an orange mark and number with the reason behind a question mark; axes, legend, size and text per kind of plot.
  - Why: Work with the keys must not bring the bar back, and a flag said twice read as two problems.
  - Rejected: Hiding the bar completely: its colored lines stay so the open step is still visible. One set of axes for every plot: a range for area makes no sense for colonies.
- **Result:** 0 px movement of the page when the bar hides or shows and when processing starts.

### 2026-12-16 · One reset at a time, helper texts behind question marks
- **Asked:** Why are there two reset options; hide the helper texts as planned; does brightness change the counts.
- **Decision:** Reset shows for a changed image, and 'Reset the N adjusted captures' only when the open image is standard. A line above the sliders says whether they change the counts, on both kinds of scans.
  - Why: Two resets side by side didn't say which images they change. In JZ2_019 one fixed cutoff counts, so the sliders change only the look; in JZ2_017 the threshold follows the image as shown.
  - Rejected: Letting the sliders change the count without red: images would no longer share one cutoff and couldn't be compared.
- **Result:** Checked on a copy of JZ2_017: 127 to 173 colonies and back to 127 after Reset; the panel keeps its height.

### 2026-12-16 · Sliders change the counts in green-only scans too
- **Asked:** Changing brightness in JZ2_019 should change what is counted, as in JZ2_017; no second reset button.
- **Decision:** An adjusted image uses its own black point as the cutoff; every other image keeps the one of step 1. Plots show 'Own cutoff in N images', and the methods text says so.
  - Why: What is seen as stained and what is counted agree; the note keeps visible that those images are less comparable.
  - Rejected: Sliders that only change the look (the earlier choice): confusing next to red and green scans.
- **Result:** FI_D6_r3 Captured: 73 colonies, 141 at brightness +10, 56 at -15, 73 after Reset. Folders adjusted before this show Process again. 131 tests pass.

### 2026-12-16 · Big ideas written down
- **Asked:** Keep the big feature ideas for later; explain the whole-sample overview and 3D.
- **Decision:** docs/IDEAS.md with pictures and scripts, kept out of git on this computer.
  - Why: It shows unpublished results and the repository is public.
- **Problem:** The first overview prototype drew the captures twice too large and on the wrong side.
- **Fix:** Captures are 20x (0.88 mm) and stage x is mirrored, checked by matching brightfield images.
- **Result:** 13 of 15 JZ2_019 folders have an overview; five captures cover about 6% of the gel.

### 2026-12-16 · Help without question marks
- **Asked:** Too many ? signs; the keyboard help was bad.
- **Decision:** A word that needs explaining carries its own explanation (dotted line); keys are named on the controls; all keys in one line at the bottom, opened with ? or the keyboard button.
  - Why: Help is where the question comes up, and nothing covers the image.
  - Rejected: Keyboard dialog (covers the image), hint shown once (lost if missed), permanent help pane (takes space).
- **Result:** No ? buttons left on any step; nothing moves; 131 tests pass; red and green output unchanged except run_info.

### 2026-12-16 · Mockups: overview map and z-stack slices
- **Asked:** Show mockups of the map on step 2 and the slice slider.
- **Result:** Two pages with real scans in docs/ideas/mockups (local only). The map also shows a z-stack of FI_D6_r1 half outside its overview.

### 2026-12-16 · New plots page
- **Asked:** No black area beside a small plot; change options without scrolling back and forth.
- **Decision:** Options stay left of the plot in three parts (this plot, all plots, saved), the plot starts at one fixed point, its numbers stand beside it or below.
  - Why: Every option and Save are visible together with the plot.
  - Rejected: Options on the right (they move when the plot gets wider); a bar on top with pop-ups (covers the plot).
- **Problem:** Text under 5.6 pt failed on the Mac ('failed to load glyph'), also with text size 6 to 8; typing only the lower end of the Y axis was ignored.
- **Fix:** Smallest text is 6 pt; the plot picks the upper end.
- **Result:** 68 option changes on both datasets moved nothing. Five panels are now 3 + 2.

### 2026-12-16 · Steps row hides everywhere, plot without options, unusual things
- **Asked:** Hide the row of steps on every step, hide the options beside a plot, repair the unusual things on step 1, plan the overview and the slices
- **Decision:** The row of steps hides after 3 seconds on every step, also at the top of the page; its place is kept
  - Why: Nothing may move
  - Rejected: Giving its space to the page, because everything would jump
- **Problem:** The link to the unusual things went nowhere, and the summary kept the state from when the page was opened
- **Fix:** The link goes to the list, and the summary follows each decision; things marked as fine are named in it
- **Result:** Hide options (key O) shows a 3-panel plot at 92% instead of 65%. 134 tests pass. The plan is in docs/ideas/PLAN.md (local)

### 2026-12-16 · Sample overview on step 2
- **Asked:** Show the stitched overview with the place of each scan
- **Decision:** The places come from stage position and pixel size in the files; stains are shown as what stands out from the surroundings
  - Why: Fixed rules, no choices for the user; the gel itself glows unevenly
  - Rejected: One brightness range for the whole overview, because it turned the whole gel green
- **Problem:** A noise estimate from the stained pixels hid dense and large colonies
- **Fix:** Noise is taken from how much neighboring pixels differ
- **Result:** 13 of 15 JZ2_019 folders show it, about 1 s per overview the first time, about 0.6 MB each kept beside the working copies. Folders without an overview are as before. 146 tests pass

### 2026-12-16 · Slices of a z-stack on step 3
- **Asked:** Go through the slices of a z-stack with a slider
- **Decision:** Each slice is read from the scan when it is looked at, about 0.1 s
  - Why: A stack is up to 1 GB, and nothing extra has to be stored
  - Rejected: Saving a picture of every slice during processing: more space, and the brightness could not be changed afterwards
- **Decision:** Depth is corrected for the bending of light at the gel, from the lens data in the file (1.37 to 1.38 for the dry 10x lens)
  - Why: The focus moves further in the gel than the stage
- **Result:** Works for JZ2_017 (60 slices) and JZ2_019 (235). Results are not changed by it. 149 tests pass

### 2026-12-16 · Colonies traced through z-stacks
- **Asked:** understand how colonies could be followed through a z-stack, then: just build it; also keep the top bar at the top of the page
- **Decision:** step 3, Slices: Find colonies, for one folder or all; outlines per slice, one colony from above and from the side, one table row each in colonies/; a colony ends at 33% of the brightest part nearby
  - Why: light from deeper gel is up to ten times dimmer, so one value for all loses deep colonies
  - Rejected: one fixed cutoff: the number found changed from 89 to 67 when it was moved by 30% either way; finding them during every processing: the user should choose it, since the rule is not checked against hand-marked colonies
- **Problem:** glowing gel rims counted as colonies, bright single cells hid dim colonies beside them, dim red middles were cut out
- **Fix:** parts must be brighter than what is right beside them in each slice, cells are taken off before looking for the brightest part, red uses the same relative edge
- **Result:** A3_P1: 130, 125, 122 colonies at edges 23, 33, 43%; about 10 s per stack; 164 tests pass. The top bar stays at the top of the page and hides only further down

### 2026-12-16 · Same brightness window for both kinds of experiment; Plots heading back
- **Asked:** changing settings should work the same for tube cuts and green-only scans, show that images are loading, and bring back the sentence on top of Plots
- **Decision:** both open the same window on step 1 with four example images and what is counted in them; Settings links to it
  - Why: one way in, and the effect on images is visible before processing again
  - Rejected: number fields in Settings for tube cuts: no image to judge by
- **Problem:** the first opening reads every scan, up to 55 s from the USB drive; a shorter options box on Plots moved Save up
- **Fix:** four files are read at once (19 s), read ahead on step 1, and Loading the image in the final place; the options box has its full height again
- **Result:** 166 tests pass

### 2026-12-16 · Brightness window opens in seconds
- **Asked:** opening it took minutes and nothing showed until a refresh
- **Problem:** every scan was read twice from the USB drive; and new page code met the old server during an update, which stopped the window with an error while it still said Loading
- **Fix:** processed folders are read from their turned copies in the results, progress (image 52 of 147) and errors show where the images will be, app restarted
- **Result:** from a cold start 2.7 s for 147 images with red, 1.4 s for the green-only experiment; 166 tests pass

### 2026-12-16 · Step 4 says what changed since the save
- **Asked:** why all folders had to be saved again after setting the edge of one z-stack
- **Problem:** Find colonies adds results to every folder with a z-stack, which marked all 18 as changed, and step 4 and Plots didn't say that the counts were the same
- **Fix:** step 4 compares the working copy with the save and names what is new; Plots calls a folder outdated only if its counts changed
- **Decision:** brightness window keeps reading the turned copies
  - Why: all 147 copies in the results were compared with the scans: identical pixel values; a copy is used only if the scan still has the same name and size
  - Rejected: saving colonies automatically: nothing reaches the results without Save
- **Result:** 166 tests pass

### 2026-12-16 · Plots keep using the last save
- **Asked:** a change that doesn't affect the plots shouldn't empty the Plots page
- **Problem:** with unsaved changes in every folder, Plots said Nothing to plot yet although the earlier saves were there
- **Fix:** the page uses every folder whose save is up to date with the settings, with or without newer changes; it marks a folder as saved earlier only if its counts changed
- **Result:** 18 of 18 folders plotted again without saving; 166 tests pass

### 2026-12-16 · Plan for measuring every colony on its own
- **Asked:** a rigorous plan and mockup for measuring each colony, and where it fits in the app
- **Decision:** proposed, not approved: a Colonies layer on step 3 and a Colonies tab in Plots; outlines checked by hand first
  - Why: the image viewer and plot page are reused, and the answer is shown with other ways of measuring
  - Rejected: a separate analysis page: it parts a colony from its image and repeats the plot page
- **Problem:** colonies have a dense body in a weaker halo; the z-stack outlines take either one, and their dead share misses dimmer red (0% in many red bodies)
- **Result:** dead share at equal body size B minus A +27 points (3 to 51), +7 with the halo as size; all A and B were scanned on different days

### 2026-12-16 · Saved plots count as changed only if they look different
- **Asked:** the message Changed since it was saved shouldn't show if the plot is the same
- **Problem:** it went by the time the folders were last saved, and by the figure settings of every plot
- **Fix:** each saved plot notes a fingerprint of its drawing; plots saved earlier are compared by their numbers
- **Result:** a plot saved before the colony search is shown as saved again; 168 tests pass

### 2026-12-16 · Brightness window: one picture large, in place of the four
- **Asked:** a clicked picture should take the place of the four, so changes are visible while adjusting; colony work put aside for later
- **Decision:** the example fills the same space, image and counted side by side, with a click to zoom 4 times in both; it follows the numbers before all images are recounted
  - Why: the box keeps its size and the fields stay usable
  - Rejected: the larger view in a dialog: it covered the number fields
- **Result:** the picture follows a change in under 0.2 s, the counts of 147 images in 1.6 s

### 2026-12-16 · Checks survive processing again with the same result
- **Asked:** why images that were checked are not checked any more; the colony search was suspected
- **Problem:** a check belonged to one processing run, so processing a folder again cleared it even with identical counts; the colony search itself clears nothing
- **Fix:** after processing again, checks and looked-at marks stay if counts, brightness and z-stack sums are the same
- **Result:** 169 tests pass

### 2026-12-16 · Brightness window: zoom by scrolling
- **Asked:** scroll instead of click to zoom
- **Decision:** the zoom of step 3 is used there too: scroll, drag, + - 0
  - Why: one way to zoom in the whole app; both pictures move together
  - Rejected: a click that jumps to 4 times

### 2026-12-16 · Counted view on step 3
- **Asked:** see what is counted in every scan on step 3, in both experiments; counting should match what is seen
- **Decision:** a Counted layer drawn from the recorded cutoffs, so it needs no processing again
  - Why: it shows exactly the counted pixels; checked against the summaries of 224 images
- **Problem:** tube cuts count from about 33% of full green, green-only scans from 0%: about half of their counted pixels look almost black
- **Result:** 170 tests pass

### 2026-12-16 · Same counting with and without red
- **Asked:** Counting should work the same for both experiments, and what is seen should be what is counted
- **Decision:** Scans without red now use Fiji's Default method per image on the image as shown, like scans with red; one cutoff at black stays as a choice in Settings (Everything above black)
  - Why: On the 77 images of JZ2_019 it counted no noise in nearly empty images, and the order of the folder means hardly changes (rank correlation 0.99)
  - Rejected: One cutoff at 20% of full green: a second rule to explain. Everything above black: about half of the counted area looks almost black
- **Problem:** The cutoff moves with the image (about 8 to 40% of full green), so dim images count from a dimmer level than bright ones
- **Result:** JZ2_019 test copy: median stained area 0.78% to 0.21%, 7 images with nothing counted (2 before); scans with red unchanged; 171 tests pass

### 2026-12-16 · Brightness window shows true colors
- **Asked:** Why do image and counted differ, and is there a threshold nobody mentioned
- **Problem:** The preview pictures were JPEG, which turned about a third of the bright one- and two-pixel green specks gray or white (B2_P3 Captured 1)
- **Fix:** Both previews are PNG now; smaller than before as well
- **Result:** 100% of those pixels keep their color. The unseen threshold is the old Fiji macro's automatic Default threshold; how seeing and counting should relate is being worked out

### 2026-12-16 · Brightness and counting set together on step 1
- **Asked:** Set on step 1 both how images look and what counts; on step 3 only brightness and contrast, with the ratio following; build Fiji's method and a set level, Fiji as the default
- **Decision:** Each color has black, counts from and full. Fiji's method is the default for all scans; dragging or typing a level (starts at 20% of full) makes it the baseline for every image, and an adjusted image keeps the same share
  - Why: The threshold of the old Fiji script was hidden, so what was seen and what counted didn't match
  - Rejected: A count level of its own on step 3: the user wants only brightness and contrast there. 20% as the default: stained area in JZ2_017 would rise by about 45%
- **Result:** Counted shows in grey-blue what can be seen but doesn't count; plots warn when folders were counted in different ways. 175 tests pass

### 2026-12-16 · Final test of the app
- **Asked:** Test the basic workflow of the whole app and report for approval
- **Problem:** Saving replaces whatever is in the results folder under the same name: with a copy of the scans as results folder, the .nd2 files were deleted (reproduced on copies)
- **Result:** Workflow works for both experiments; 328 counted images and 866 plot values match the CSV files. 4 groups of findings wait for approval, nothing fixed yet

### 2026-12-16 · Final test findings fixed; version 1.2.0 built, not published
- **Asked:** Fix the three groups from the final test (lost files, wrong numbers, confusing messages), then release
- **Decision:** Saving replaces only an earlier save and keeps added files; a results folder with scans is refused; the release is one new commit on public main, made in a separate clone
  - Why: This branch's log and its commit 5fc903d hold unpublished results, which pushing the branch would make public
  - Rejected: Merging and pushing this branch: it would publish the log
- **Problem:** The check of the release download repeated 676 times and kept opening browser tabs: it was started without --no-browser, and the script looped for a reason not yet known
- **Fix:** Stopped and cleaned up; the download check still has to be run once with --no-browser
- **Result:** 186 tests pass. The fixes are in the build copy and the release clone, not yet in this folder or the running app. Publishing waits for approval

### 2026-12-16 · Version 1.2.0 published
- **Asked:** Run the download check and publish 1.2.0
- **Result:** Download check passed once with --no-browser (processed, saved twice with an added file kept, plotted); release v1.2.0 is live and its checksum matches; public main has no new log entries; the same files are in this folder and the app on port 8771 was restarted
- **Decision:** Branch zstack-sums stays local
  - Why: Its history holds unpublished results; public main has the same code as one commit

### 2026-12-17 · Opening time measured; temporary test files removed
- **Asked:** Does opening a new scan folder take long; clean up the temporary files
- **Decision:** Deleted all test copies and builds; kept the JZ2_019 working results (ui19) and moved the final test report to docs/ideas/FINAL-TEST-REPORT.md (local)
  - Why: The JZ2_019 results are unsaved and exist only in the temporary folder; the report is the only description of the small open findings
- **Result:** Folder list in about 2 s, suggested brightness 2 to 7 s more (files partly cached, so a first opening may be slower). Free space 318 to 337 GB. Scripts in docs/ideas/scripts still point to deleted test data

### 2026-12-17 · JZ1_023 layout, brightfield of z-stacks, problem report
- **Asked:** Find out why 023 fails on steps 1 and 2; brightness and contrast for the brightfield of z-stacks; a small bug report that makes an issue; open a folder whose scans are further down
- **Problem:** P3: two cuts lie over each other, so 2 scans were taken for retakes and 3 turned wrongly. P1 holds Captured 5, which is the missing side of P2, and that upset all of P1. P2's z-stack is 0.9 mm from any image and was turned like the wrong one
- **Fix:** If the layout has a problem, complete cuts are looked for first (4 scans on 4 sides of one center, taken one after the other). A stray scan is reported with the folder it fits. Stacks are turned only within 0.6 mm of an image
- **Decision:** The report opens GitHub's new-issue page filled in, and the person sends it there; brightfield is set in greys of the standard picture, so one choice fits sums and slices
  - Why: Sending issues directly needs a GitHub key inside a public app; the repo is public, so paths and folder names are left out
  - Rejected: Telling the center side from the brightfield image: wrong in at least 26 of 171 scans
- **Result:** P3 is 2 full cuts with 8 scans used; the other 19 folders checked are unchanged; 198 tests pass. In this folder and the running app, not committed or released

### 2026-12-17 · Report needs one sentence; cuts told apart by place and time; update check in Settings
- **Asked:** The report should collect what is needed by itself; is the rule for overlapping cuts robust; a way to look for an update from Settings
- **Problem:** Made-up overlaps showed the new rule was still silently wrong in up to 12% when cut centers are 1 to 3 mm apart, and a second cut right on the first was dropped as 4 retakes
- **Fix:** Cuts whose scans weren't taken one after the other, and any retake, now also trigger the search for complete cuts; cuts right on each other are both used, with a warning
- **Decision:** The report adds the last 12 steps, flags, and place, time and rotation of each scan, but no counts or other results
  - Why: That is what finding a layout problem takes; issues are public and results are unpublished
- **Result:** With scan times all 1,500 made-up overlaps are right; the 22 real folders are unchanged; about 4% silently wrong remain when an overlap and real retakes come together. 208 tests pass. Not committed or released

### 2026-12-17 · Results go next to the scans; review of older experiments
- **Asked:** A new results folder in Documents would throw people off: find the best place. Think of problems like 023 that were not seen yet
- **Decision:** New results go to <scans>_processed beside the scans, made when there is something to save; Documents only if nothing can be written there
  - Why: Easy to find, travels with the drive, and the lab already names folders this way (jz2_017_processed)
  - Rejected: Inside the scan folder: it would mix results with raw scans
- **Result:** 212 tests pass; not committed. An agent checked 17 older experiments (151 folders): the 1 mm retake rule drops real 20x images (checked again on JZ1_014: 18 left out, 9 with no overlap) and green-only files without brightfield can't be processed. Report and proposal in docs/ideas/REAL-WORLD.md

### 2026-12-17 · Version 1.3.0 published
- **Asked:** Release the finished updates before the hand corrections are done
- **Decision:** Released the state of the running app; the unfinished Turn/Use and step 1 table work was left out
  - Why: It was built in a separate copy and isn't tested yet
- **Result:** 212 tests pass on the release copy, the unpacked download processed a sample folder (8 scans, 2 cuts), and the public file matches the tested one

### 2026-12-17 · Corrections by hand, folder table, reading folders better
- **Asked:** Make all proposed fixes, keeping the app's design and workflow
- **Decision:** Step 2 has Turn, Don't use and Use it; step 1 has a table for condition, sample, day and position, opened only with Change
  - Why: Extreme cases can be corrected without turning step 1 into a form; what isn't touched follows the rules
  - Rejected: Own naming rules, an editor for cuts and distance settings: too much to set up and understand
- **Problem:** Images at 20x were dropped as retakes because they were closer than 1 mm, and a leftover cellpipe_source.json in JZ2_017 hid its scans from the new folder search
- **Fix:** A retake is closer than half the image width; only processed folders without scans are passed over
- **Result:** Green-only files can be processed; JZ2_017, JZ2_019 and JZ1_023 are turned as before; JZ1_017 and JZ1_018 change from tube cuts to separate spots; 231 tests pass

### 2026-12-17 · Install check for every release, and clear waiting messages
- **Asked:** Every release must be tested to install; the installation took long and only showed loading
- **Decision:** release.py --check does a new install and an update from the published version; --publish refuses without it
  - Why: 1.3.0 went out with only the unpacked files tested
- **Problem:** About 25 seconds without any message on the first start while the new libraries load
- **Fix:** The window, the update dialog and the opening page say what they do and for how long
- **Result:** Rehearsed with a local 1.4.0: new install 24 s, update from 1.3.0 9 s

### 2026-12-17 · Changed scans are noticed
- **Asked:** Reprocess from step 1 after changing the input folder
- **Decision:** Process again beside the main button reprocesses any ticked folder; the open page notices changed scans
  - Why: The link was easy to miss, and the page had to be reloaded
  - Rejected: Reprocessing automatically: takes long and can change results unasked
- **Problem:** Single images all have the same file size, so a replaced scan with the same name wasn't noticed
- **Fix:** The time a scan was taken is compared too

### 2026-12-17 · Folder table was empty in Safari
- **Asked:** What does this window do (it showed no rows)
- **Problem:** The scrolling list in the dialog got no height in Safari; it had only been checked in Chrome
- **Fix:** The list is as high as its rows; checked with macOS's own WebKit, with 3 and 63 folders, and steps 1 to 3 too

### 2026-12-17 · Past scans: no repeated lines, and the open scans are in it
- **Asked:** Past scans repeats the same scans; it hides the ones that are open
- **Decision:** The same scans have several lines only if each results folder holds something of its own; the open ones come first, marked Open now
  - Why: Every results folder that was tried left an empty line
  - Rejected: One line per scan folder: separate results or unsaved work would disappear from the list
- **Result:** 232 tests pass; looked at in Safari's engine. The open scans in the list came after 1.4.0

### 2026-12-17 · Version 1.4.0 published
- **Asked:** Publish after the fixes are done
- **Result:** New install 31 s and update from 1.3.0 13 s on that build; the public download is the same file

### 2026-12-17 · Opening no longer gets stuck
- **Asked:** Opening must not hang forever, also if the folder is gone or removed meanwhile; offer another folder; show progress in the normal workflow too.
- **Problem:** While loading, the page began the whole opening again every 4 seconds; the attempts slowed each other down, so on a slow drive it never ended. Opening from step 1 showed no progress because its request was refused as coming from another window.
- **Fix:** One opening at a time, scans read once for all requests, reading stops when other folders are chosen, vanished files are read again instead of remembered as broken. Progress and 'Choose another folder' on every opening.
- **Decision:** A button to leave, and a note after 20 seconds without progress
  - Why: The app can't tell a slow drive from one that will never answer
  - Rejected: Giving up after a fixed time: would end slow but working drives
- **Result:** Slow test drive with 24 scans: 21 s instead of not finished after 60 s. Tested: folder gone before and during opening, disk image pulled out and put back, drive that never answers, Chrome and WebKit. 241 tests pass.

### 2026-12-17 · Offloaded and missing scans or results (part 1 of the sharing plan)
- **Asked:** Scans often get offloaded by OneDrive or sit on a drive: past scans must still open to see the results, and the app must know and show what is there.
- **Problem:** Opening a past experiment without its scans was refused. Results that couldn't be read counted as empty, and the next click wrote standard settings over the real ones. Opening read every scan, which downloads offloaded ones.
- **Fix:** Experiments open with whatever is left; a results file that is there but can't be read stops with a message and nothing is written; offloaded scans are only downloaded when asked or when their folder is processed.
- **Decision:** What was read from each scan is kept in scan_facts.json next to app_config.json
  - Why: Opening again needs no reading, so offloaded and slow folders open quickly
  - Rejected: Keeping it in the results folder: that can be offloaded itself, or not exist yet
- **Result:** 254 tests pass; walked through in Chrome and WebKit with a simulated cloud folder, nothing was downloaded unasked. Not tested with a real OneDrive folder.

### 2026-12-17 · Other people's Macs and newcomers (parts 2 and 3 of the sharing plan)
- **Asked:** Make the app work on other people's Macs without breaking, and usable by someone who didn't build it. Past scans should say when the results are missing too. Checked should clear for images that really changed.
- **Problem:** opencv 5.1 installs on macOS 15 only. A busy port opened whatever ran there. Moving a brightness slider changed counts but left the folder checked, and processing again cleared the marks of every image if one changed.
- **Fix:** opencv stays below 5, and the release check tests every library against the oldest macOS the README promises. The next free port is used. What was checked is compared image by image: only changed ones lose their mark, and a changed folder is no longer checked.
- **Decision:** opencv 4.14 instead of 5.1
  - Why: The colonies of a real z-stack are identical with both (121 colonies, same numbers and outlines), and it runs from macOS 13 (Apple chips) and 14 (Intel)
  - Rejected: Writing the few functions ourselves: more code to maintain for nothing
- **Result:** Also: font ships with the app, stops before a full disk, Mac stays awake while processing, scan names left out of problem reports, next step named at the end of each step, 10+ px count on step 3, app version in the methods text, new README top with a picture of made-up images. 269 tests pass.

### 2026-12-17 · Three test levels, and slider changes that got lost
- **Asked:** Not all tests after every update: long checks before a release only, and an agent to work out which tests to run when.
- **Decision:** tests/run.py with quick, change and release; one table says which changed file needs which tests
  - Why: Everyday changes get an answer in about 20 to 80 seconds; anything that can lose results, change counts or break an update is already in quick or change
  - Rejected: The whole suite after every change: 4.5 minutes
- **Problem:** A moved brightness slider was lost when the page was drawn again, or another image opened, within a quarter of a second. The first test that uses the page found it.
- **Fix:** The page keeps what a slider was moved to until it is in the results. A test covers both cases.
- **Result:** All tests side by side take 78 s. The release level as a whole has not been run yet.

### 2026-12-17 · Version 1.5.0 built and checked, not published
- **Asked:** Prepare the release.
- **Result:** All 277 tests pass, the pages also in Safari's engine. New install works (started after 63 s); update from 1.4.0 works (42 s) and keeps the chosen folders. Waits for a yes to publish.

### 2026-12-17 · Version 1.5.0 published
- **Result:** Tag v1.5.0 on main; the download matches the checked build.

### 2026-12-17 · Past scans redesigned
- **Asked:** Make the past scans list functional and good-looking (done by a separate agent).
- **Decision:** A table: experiment with a short location, scans, results, opened, an Open button, Remove
  - Why: Full paths over several lines hid what matters; now each line reads at a glance, full paths are in the tooltip
  - Rejected: Keeping the grouping by day: a column for the day takes less room
- **Result:** Tests pass; no shift while loading or on hover, light and dark, narrow windows. In the app, not released.

### 2026-12-17 · Past scans reworked after feedback
- **Asked:** The table version hid which folder was scans and which results, split paths oddly, had no times, a focus ring on Close; wanted to open folders from the list.
- **Decision:** A block per experiment: name and date with time, a Scans line and a Results line each with its state and path; Open and Remove centred on the right
  - Why: Both folders and their state read at a glance; several opened on one day can be told apart
  - Rejected: Shortening paths with CSS from the start: alignment changed between rows; now a long path keeps its drive and last two folders, the whole one in the tip
- **Result:** Clicking a path shows it in Finder, only for folders on the list (new test). Footer: Help removed, Check for updates always shown. Tests pass; not released.

### 2026-12-17 · Step 4 wording and saving questions
- **Asked:** Drop 'working copy' from step 4; explain thumbs and file names; make the folder page show what changed with undo; does saving show progress?
- **Decision:** Step 4 lede reworded; an agent prototypes the folder page in a copy; renaming C1/C2/TD files, hiding thumbs and save progress left for the owner to decide
  - Why: Renaming output files touches every reader and existing saved folders, so it needs the owner's choice
- **Result:** Found: saving copies each whole folder and the page shows only 'Saving…' until all are done.

### 2026-12-17 · Step 4 folder page, partial saves, wording (in a copy)
- **Asked:** Show what changed per image with undo, merge file explanations into the file list, drop versions, save only what changed, review step 4 wording, keep thumbs out of results.
- **Decision:** Saving reuses an earlier save made with the same settings: unchanged files are hard-linked, only changed files written, then compare and swap as before; thumbs move to the Mac's cache, made on demand, cleaned after 60 days or above 1 GB
  - Why: Rewriting whole folders for one brightness change was slow and churned files; thumbs cluttered results that get shared
  - Rejected: Writing changed files straight into the saved folder: a failure could leave it half old, half new
- **Result:** Prototype in a copy with 7 new saving tests passing; wording applied; cache move in progress; not in the app yet.

### 2026-12-17 · Step 4 rework moved into the app
- **Asked:** Move the folder page, partial saving, wording and the thumbs cache into the app.
- **Result:** 12 files copied in; their tests pass; app on 8771 restarted. Small copies now made in ~/Library/Caches/THB Confocal Process (about 14 ms each the first time, 1 ms after); the old thumbs in Desktop/17 are untouched. File names (_C1/_C2/_TD) unchanged, still to decide.

### 2026-12-17 · File names, Finder links, one-time thumbs move (agent, in a copy)
- **Asked:** Rename result files plainly, let the file list open files in Finder, move old thumbs to the cache once.
- **Decision:** Names: _composite, _green, _red, _brightfield, SUM_x_composite_brightfield; run_info records the naming scheme; old thumbs moved by a one-time migration marked per results folder
  - Why: Old SUM_x_composite.png meant over brightfield, so a name fallback alone would show the wrong picture; the owner wants the move to never become a routine check
  - Rejected: merged as the word: owner chose composite
- **Result:** In progress in a copy; nothing in the app yet.

### 2026-12-17 · Plain file names, Finder links, old thumbs moved; CI started
- **Asked:** Rename result files, open files from the list in Finder, move old thumbs once; then automatic checks for commits and releases.
- **Decision:** run_info records file_names 2; one helper picks names; migrate_old_thumbs runs once per results folder. CI: GitHub runs tests without scans; full and end-to-end tests stay on the owner's Mac; release.py --publish refuses without the review record, release tests and green CI
  - Why: Private scans can't go to GitHub, so the full set can only run locally; enforcing in release.py makes the steps unskippable
  - Rejected: A self-hosted runner on the owner's Mac: unsafe for a public repository
- **Result:** Renaming round in the app, its tests pass; CI agent working in a copy.

### 2026-12-17 · Release flow decided; Past scans times aligned
- **Asked:** Explain the release flow and the point of GitHub's checks; add Intel; fix misaligned times in Past scans.
- **Decision:** Mac runs the full and end-to-end tests and uploads a draft; GitHub tests on Apple-silicon and Intel Macs and publishes the draft only if both pass
  - Why: GitHub can't have the private scans, but it can test on Macs the owner doesn't have, and publishing no longer depends on the Mac
- **Problem:** Past scans times right-aligned in an auto-width column, so they started at different places
- **Fix:** Fixed 150 px column, left-aligned; row tip moved to the name and dropped for the open one
- **Result:** All times start at the same x; page tests pass.

### 2026-12-17 · 1.6.0 published by GitHub; z-stack green/red and turn on step 2
- **Asked:** Publish 1.6.0; z-stack sums split by channel like captures; move the z-stack turn to step 2; skip release tests for this small update.
- **Decision:** Kept the release tests for 1.6.1: they take about 7 minutes; the review is scaled to a small read
  - Why: release.py refuses without them, and the time was spent on the review and CI setup, not the tests
- **Result:** 1.6.0 passed GitHub's tests on Apple silicon and Intel and was published by the workflow. Sums write SUM_x_green/_red (red only if recorded); step 2 has a Z-stacks section with Turn/Undo; step 3 links there. Change tests pass (83 s).

### 2026-12-17 · 1.6.1 published; release kinds; app renamed on screen
- **Asked:** Release 1.6.1; patch/minor/major releases with matching test effort; realistic times; rename the app to Microscopy Image Processing.
- **Decision:** Release kind follows the version; patch runs only the changed files' tests, no review; build runs only quick tests. Rename only what is shown; keep folder names, download name and repository.
  - Why: The build repeated every test (5 min) before the release tests did the same in 94 s. Installed apps find updates by the download name and repository, and people's results and caches live in the old folders.
  - Rejected: Agent's 1-2 h estimate for a minor; measured 10-20 min.
- **Result:** 1.6.1 passed GitHub on both Macs and was published by the workflow. Page title, header, start messages, methods text and README now say Microscopy Image Processing; change tests pass (97 s).

### 2026-12-17 · Repository renamed; 1.6.2 published
- **Asked:** Rename the repository so installed copies still update, with a safe migration.
- **Decision:** Every release also carries thb-confocal-process.zip (same bytes); the old address is forwarded by GitHub; the cache moves once; results keep using the old Documents folder while it exists; installed folders are not renamed
  - Why: Copies from before ask the old address for the old file name; renaming a running app's folder would break its Python setup and people's shortcuts
- **Result:** 1.6.2 passed every test, a fresh install and the update from 1.6.1 via the old file; GitHub published it; both old and new addresses offer 1.6.2.

### 2026-12-17 · App in Applications, Quit button, icon
- **Asked:** Start the app like a regular Mac app instead of Start.command; show how it works and the icon.
- **Decision:** The app makes a small launcher app in ~/Applications on the user's own Mac (no compiled code, no signing); not PyInstaller/py2app or a Swift app
  - Why: Made locally, macOS doesn't quarantine it, and in-place updates keep working; a bundled app means 300-600 MB builds and paid notarization
- **Result:** Launcher, Quit, footer line and release checks built; all tests pass (98 s). Demo copy made the real app in ~/Applications with no quarantine flag. Three icons drawn; b is the default.

### 2026-12-17 · 1.7.0 published: app in Applications, all missed versions in updates
- **Asked:** Wrap up the launcher with docs, and list every version a user missed in the update box; research learning brightness preferences.
- **Decision:** Minor release 1.7.0 with a short review; learned brightness stays a plan (per person and experiment, suggestions only once a gap line between guess and choice stays under a threshold)
  - Why: No preset rules from us: preferences differ per person and experiment, and brightness changes counts
- **Problem:** Release check compared /var/... with the app's real /private/var/... path; review found Quit/Update reachable from other sites via a loose Content-Type check
- **Fix:** Real temp path in the check; exact JSON content-type check, with tests
- **Result:** 1.7.0 passed every test, install, update from 1.6.2 and the Applications app checks; GitHub published it; history lists 1.7.0 back to earlier versions.

### 2026-12-17 · Saving never loses an earlier save after a failed swap
- **Asked:** Fix the Windows-plan risk that a failed swap plus failed undo leaves the earlier save in .old, deleted by the next save.
- **Problem:** save_folder cleaned .old at the start of every save, even when it held the only copy
- **Fix:** _recover puts a leftover .old back before anything; _rename retries renames held by another program; the error names where the earlier save is
- **Result:** 3 new tests; all tests the saving code needs pass (109 s).

### 2026-12-17 · Brightness suggestions learned from the person's own adjustments
- **Asked:** Learn each person's brightness preference per experiment and suggest once confident; no history import (past adjustments were tests).
- **Decision:** Average correction and ridge regression toward it, per experiment and colour, weighted by similar experiments (layout, gain/laser, scan date); suggest when the median gap of the last 10 stays within 1 slider step for 5 images; Apply only by click
  - Why: No preset rules from us; brightness changes counts, so nothing changes without the person
  - Rejected: Neural networks or nearest neighbours: need far more adjustments than people make and can't be explained in methods
- **Problem:** Accepted suggestions counted as perfect guesses, so the line could confirm itself
- **Fix:** Accepted suggestions neither count on the line nor are learned from unless the person moves a slider afterwards
- **Result:** Built with tests; all change tests pass (91 s); in the user's app on 8771.

### 2026-12-17 · Suggestion threshold follows the person's own precision
- **Asked:** 1 step (1/250 of the range) is too strict; a person can't repeat a setting that precisely.
- **Decision:** Threshold = the person's own scatter on images that measure nearly the same, between 5 and 15 steps
  - Why: A guess can't be expected to be closer to the person than they are to themselves; 5 steps (2% brightness) is about the smallest visible change
  - Rejected: A fixed 1 step: suggestions might never start
- **Result:** Tests for floor, cap and scatter; all change tests pass (97 s).

### 2026-12-17 · Brightness suggestion shown as a notch under the slider
- **Asked:** A lighter way to show a suggestion than a text line under the sliders.
- **Decision:** A small blue triangle under each slider at the suggested value; hover shows the value and where it came from; click or 'Use suggestion' takes it
  - Why: Quieter; shape as well as colour; doesn't hide under the thumb for small suggestions
  - Rejected: A ghost thumb or mark on the track (hidden under the thumb); per-slider buttons (would need per-colour taking)
- **Result:** Merged with the new threshold; all change tests pass (98 s); in the app on 8771.

### 2026-12-17 · Brightness suggestions: option A, preview on the image
- **Asked:** Replace the notch with a better-looking, practical interaction, including applying to more captures; fix Settings (no file path, text, On aligned).
- **Decision:** Option A: a 'Suggested look' label on the image; hold S or the label to see the real suggested setting; Use, then Undo or Use for more captures (rest of folder / not checked yet / whole experiment)
  - Why: The person judges brightness by looking at the image; previewing before taking it keeps every change deliberate
  - Rejected: B (ghost ring on the slider, small suggestions easy to miss) and C (a separate review mode, more to learn)
- **Result:** New /api/suggest job for bulk, blue dots on captures that took a suggestion, one-time note; all change tests pass (106 s); in the app on 8771.

### 2026-12-17 · Gap chart shows the threshold and far guesses honestly
- **Asked:** The chart cut off at 12 steps, so thresholds of 13–14 and far guesses sat on the top edge; the sentence looked cut off.
- **Fix:** Scale from 2 to 4 times the threshold (threshold at most halfway up); gaps beyond drawn hollow at the top; sentence beside it limited to 44 characters wide
- **Result:** New page test; change tests pass (53 s); checked in the app on 8771.

### 2026-12-17 · Keyboard never moves a slider
- **Asked:** After using a slider, the arrow keys moved it instead of going to the next capture or folder.
- **Decision:** Sliders give up the keyboard: arrows, Home/End, Page keys go to the page (↑ ↓ captures, ← → folders)
  - Why: The arrow keys already mean navigation on step 3; a slider taking them conflicted
  - Rejected: Keeping ← → on the slider: still conflicted with going to the next folder
- **Result:** Page test; change tests pass (48 s). Sliders are mouse-only now.

### 2026-12-17 · Suggestion rule tested on simulated people; S toggles; Off by default but learns
- **Asked:** A robust rule, neither silent nor random; S as a toggle; suggestions Off by default, learning quietly.
- **Decision:** Count only guesses made from 3+ choices; over the last 6 (at least 3) the middle gap must be within the threshold and at most half of what the standard would miss (itself over 5 steps); off above 1.5x or 3 far in a row; threshold = middle nearest-neighbour gap over all pairs, 5-15
  - Why: Simulation of 200 people per kind: random and standard-keeping people almost never get suggestions (1% / 0%, old rule 60% / 29%); consistent people get them after a median of 7 images
  - Rejected: Old rule (10-image median, 5 in a row): slow and still fooled by random people
- **Result:** Your example: green on from capture 7 (never before), red from 8 (9). All change tests pass (117 s).

### 2026-12-17 · Step 3 fully on the keyboard
- **Asked:** Everything on step 3 from the keyboard without conflicts, including all sliders; S both tap and hold; a subtler mark for the chosen color.
- **Decision:** G/R/B choose the color, Shift+arrows brightness/contrast by 5 (Option by 1), Shift 0 reset, A use for all (asks), L leave out, Shift [ ] depth by 5; the chosen color shown by a small blue dot and its key in blue
  - Why: Only keys step 3 didn't use yet; plain arrows keep moving between captures and folders
  - Rejected: Direct keys ([ ] - 1-3 already taken); an adjust mode (traps people); a blue band behind the chosen color (too heavy)
- **Problem:** The update test left restarted app copies running for hours; a keyboard test was flaky (the A question line removed only after the counts came back)
- **Fix:** The test stops every copy it started and keeps start.main from restarting; the question line is removed on the answer
- **Result:** Chrome and Safari page tests; change tests pass (44 s).

### 2026-12-17 · Step 3: no key hints or key messages on the page
- **Asked:** Key hints only in the ? list; no message when the keys change color or move a slider.
- **Decision:** Removed the hint lines, the key caps by the color names and buttons, and the 'Keys now change…' / 'Red brightness +14' messages; the blue dot stays
  - Why: Quieter page; the ? list holds the keys, the dot and the slider numbers show what changed
- **Result:** Change tests pass (66 s).

### 2026-12-17 · Review of when tests run
- **Asked:** Find why recent work was slow and used so much context; review the test rules.
- **Problem:** Rules contradict (run.py help and an older memory say quick after each edit; newest memory says no tests for small edits); pre-commit runs quick (75 s) on every commit; quick runs all non-page tests in one process and includes a 19 s simulation; app.py changes run every test.
- **Result:** Last long session: 243 test commands (about 2.5 h), about 40 subagents with their own runs, 13 release-level runs; context went mostly to about 770 screenshot reads, not test output (0.5 MB of 110 MB). Suggestions given; nothing changed yet.

### 2026-12-17 · Fewer and faster test runs
- **Asked:** Apply the suggestions from the test review.
- **Decision:** One rule in tests/run.py help and memory: no tests for small edits, own tests while building, change once, push and release run their levels; commit hook runs only staged test files; quick spread over 4 jobs; the 20 s suggestion simulation and test_release.py marked slow (left out of quick only)
  - Why: Quick took 75 s because all non-page tests ran in one process and test_release.py alone took 27 s; the commit hook paid that on every commit
  - Rejected: Narrowing app.py in the table: 22 of 29 test files start the app, so little would be saved
- **Result:** quick 75 s -> 14 s; change tests/run.py 24 s and still runs all 46 release tests; commit with a staged test file runs only it (10 s), with none staged runs nothing.

### 2026-12-17 · Test changes committed; CLAUDE.md for agents
- **Asked:** Commit the test changes and make sure other agents follow the rule.
- **Decision:** Committed on a new branch faster-tests from origin/main (82e72a5), leaving the unfinished plot work out; added CLAUDE.md with the test, subagent and screenshot rules, left out of the release ZIP
  - Why: This checkout is on the stale branch zstack-sums, 26 commits behind origin/main, with other uncommitted work; subagents read CLAUDE.md but not the memory
- **Result:** quick passes on the commit alone; change for the touched files passes in 51 s. Not pushed.

### 2026-12-17 · Releases test once on the Mac and once on GitHub
- **Asked:** Releases ran tests up to five times (reviewer, build, release level, GitHub twice); cut that down.
- **Decision:** Reviewer only reads and lists Tests to add; tests/ may change after a review; release.py build runs no tests; release.yml reuses a passing ci.yml run of the same commit
  - Why: The release level on the Mac and one clean-Mac run on GitHub cover everything; the rest repeated them
  - Rejected: Pre-push change during --publish: already skipped (--publish pushes with --no-verify)
- **Result:** Committed 32fd370 on faster-tests; 47 release tests pass; the GitHub part is only proven by the next real release. Not pushed.

### 2026-12-17 · Versions 1.8.0 and 1.9.0 released
- **Asked:** Release everything since 1.7.0, then the plot options
- **Decision:** 1.8.0: learned brightness suggestions (off by default), step 3 keys, safer saving. 1.9.0 (minor, not 1.8.1): Lines for / Plots by / Panel for and a Lines section on the plots
  - Why: new choices on step 5 are features; a minor gets a review and every test
  - Rejected: 1.8.1: a patch is for fixes only
- **Problem:** Release runs failed on a test that skipped without a git-ignored example file, and on a z-stack page test that read the folder before the turn was saved
- **Fix:** The example travels with the tests without folder paths; the test waits
- **Result:** Both passed install (57-69 s) and update (28-33 s) tests; 1.8.0 public on GitHub, 1.9.0 published by GitHub's run

### 2026-12-17 · Checkout moved to faster-tests
- **Asked:** Point this checkout at the faster-tests branch.
- **Decision:** Moved HEAD from the stale zstack-sums to faster-tests and reset only the index; no files changed
  - Why: zstack-sums was 26 commits behind origin/main, so 84 files showed as changed and agents couldn't tell unfinished work from released code
- **Result:** git status now shows 13 files: the unfinished plot work, plus pyproject.toml/uv.lock still saying 1.7.0 and docs/reviews/1.8.0.md missing (left from the release being made in another clone). Every line 1.8.0 added to web/app.js and tests/test_page.py is present.

### 2026-12-17 · Test and release changes moved onto 1.9.0
- **Asked:** The plot work is done; let it go too.
- **Decision:** The plot work was already committed and released as 1.9.0 from another clone, so faster-tests was rebased onto origin/main instead of committing it again
  - Why: This folder's plot files were identical to 1.9.0; committing them here would have duplicated released work
- **Problem:** origin/main already carried an older copy of part of the first test commit, and the slow marker ended up twice in test_release.py
- **Fix:** Kept main's wording and the measured 15 s times; removed the second marker
- **Result:** faster-tests is 2 commits on 1.9.0 (a28b740, 67c3a13); change against origin/main passes in 52 s. Not pushed.

### 2026-12-17 · Test and release changes pushed to main
- **Asked:** Push to main.
- **Result:** Pushed 234d641..bf11425 after the push hook's change tests passed (51 s); GitHub ci run 50249801832 started. Local main moved from 1.1.0 to origin/main and checked out; faster-tests is the same commit. The tag run reusing ci is first exercised at the next release.

### 2026-12-18 · Version 1.10.0: plot rows, Per row, plot zoom
- **Asked:** Plots in rows instead of one long row, a choice of how many per row, scroll-zoom on plots, no focus ring on fields; then release
- **Decision:** Zoom with pinch or ⌘-scroll; plain scroll stays with the page
  - Why: the plot fills most of the screen and the numbers table is below it
  - Rejected: plain scroll zooms, as on step 3 images: the page could not be scrolled past the plot
- **Problem:** Review found the first row rule split 4 standard panels 3+1 and 6 panels into 3 rows of 2; a menu reached by Tab had no focus
- **Fix:** Up to 4 stay in one row, ROW 19 in, ties give the wider row; menus keep a thin inset ring; tests for each
- **Result:** Released from the project's main under the new flow (review only reads): install 54 s, update from 1.9.0 22 s; also fixed a shared y axis sized to the first plot only

### 2026-12-18 · Windows support built (plan steps a–e)
- **Asked:** Do every step of the Windows plan to get Windows compatibility done.
- **Decision:** Fix in code with stand-in tests on the Mac; prove on GitHub's windows-latest (ci.yml matrix, and release.py --check-commit gating each release); a by-hand checklist for a real PC
  - Why: No Windows PC or VM here; GitHub's runner can install, update and run every scan-free test
  - Rejected: Page tests on Windows: the Chrome driver passes Unix file numbers; Edge is Chrome's engine and is tested on the Macs
- **Problem:** A new check found two more text writes without UTF-8 (update manifest, thumbs mark)
- **Fix:** encoding=utf-8 everywhere, PYTHONUTF8=1 from start.py, and a test that fails on any text write without an encoding
- **Result:** Stored lists use /, Explorer selects files, Recycle Bin takes any name, keep awake, OneDrive online-only detected, long-path stop, Start.bat CRLF, Start menu entry; 22 new tests; change level passed (124 s). Not yet run on Windows: needs a push.

## Known issues
- [ ] Launcher: try a double-click from Finder (agent tested only in a temp home)
- [ ] Windows: first CI run on windows-latest not seen yet (needs a push); then one round of docs/WINDOWS-CHECKLIST.md on a real PC
- [ ] Plots: with one plot per condition, a Top legend covers the panel titles
- [x] Release flow runs tests up to 5 times (reviewer, build quick, release level, pre-push change, GitHub ci twice); trim proposed
- [ ] Brightness suggestions: decide whether Off keeps learning quietly
- [x] Brightness suggestions: tune the threshold (1 step = 1/250 of the range may be strict) and decide whether Off keeps learning
- [x] Launcher: try a double-click from Finder (agent tested only in a temp home); Windows Start menu entry not done
- [ ] Still to decide: progress line while saving
- [x] Still to decide: rename _C1/_C2/_TD files; progress line while saving
- [x] Decide: rename _C1/_C2/_TD files, hide thumbs, progress while saving
- [ ] No tests yet: deleting saved plots, process.py, Cancel, Start.bat
- [ ] Two people in one results folder at the same time; settings outside the app folder (later items of the sharing plan)
- [x] Publish a version with the opening fix and parts 1 to 3 (needs a yes)
- [ ] Try part 1 with a real offloaded OneDrive folder
- [x] Results that can't be read (offline) count as empty, and the next click writes over the settings
- [x] Plan for offloaded data, other people's Macs and newcomers waits for approval (docs/ideas/SHARING-PLAN.md)
- [x] Version 1.4.0 is ready on this computer, not published: waits for approval
- [x] Step 2 needs Turn and Use / Don't use by hand, kept through processing
- [x] Green-only files without brightfield fail (core.load keeps one row)
- [x] Retake rule should go by the width of the image, not 1 mm: 20x images are left out as retakes
- [x] No manual correction when the layout rule is wrong: turn a scan, use or don't use it, assign it to another folder. An agent is looking at such cases (docs/ideas/REAL-WORLD.md)
- [ ] JZ2_019 results of the app on port 8771 are in a temporary folder: choose a permanent results folder and process again when the drive is connected
- [ ] Small findings of the final test still open: C6, C7, C9, C10, D1 to D5, E1 to E3; Windows and Linux not tested
- [x] Version 1.2.0: run the download check with --no-browser, publish after approval, and copy the fixes into this folder
- [x] Final test findings B1 to B4 and C1 to C10 wait for approval
- [x] Saving can delete scans or added files when the results folder already holds a folder of the same name (A1, A2 of the final test)
- [x] Green-only scans: count from a visible level (proposed 20% of full green, one cutoff for all images) in place of everything above black; not decided yet
- [ ] Every colony measured on its own: put aside 2026-12-16; plan, mockup and open decisions in docs/IDEAS.md (local)
- [ ] Z-stack colonies: across_um and dead_pct are not fit for comparing conditions until outlines follow the dense body and dead means red brighter than green
- [ ] Colonies in z-stacks: the rule was set by eye on JZ2_017 and JZ2_019; compare it with about 30 colonies marked by hand
- [ ] Red+green (JZ2_017): green specks under 10 px are 9 to 15% of green area in A and 35 to 55% in B, so colony counts and dead share depend on the smallest size; all A scanned 3 Dec, all B 4 Dec. Not yet decided how to show this
- [x] Helper texts: the plan for what to hide behind a question mark waits for approval
- [x] Usability review: 17 suggestions waiting for approval
- [x] Plot over days: medians, p-values (Welch t-test) and side-by-side bars, as in the lab's earlier plot; not decided yet
- [x] Plots over days: FI and SH against day 0/3/6 with day 0 as the shared start; days are only separate groups so far
- [x] Green-only scans (JZ2_019) can't be processed yet: stained area and particle counts without live/dead, with one brightness range for the whole experiment
- [x] Build the scan overview and checks (names, missing files, positions, timing, gain) from metadata, with fixed rules and no AI; report only, the user decides.
- [x] JZ2_019 can't be processed: no red (TRITC) channel, 5 captures in a line instead of 4 per cut, and names like FI_D3_r1 aren't split into condition and replicate. Waiting on how the line is laid out.
- [x] Results folder isn't tied to its scan folder: changing only the scan folder can mix experiments or replace results with the same folder names.
- [x] Build per-capture brightness/contrast with staged output saved at step 4
- [ ] 16-bit threshold option and min-size comparison
- [x] Overrides in the app (rotation, exclude capture)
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
