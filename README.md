# THB Confocal Process

A local web app that turns Nikon confocal scans (`Captured*.nd2`) of BactoView-stained bacterial colonies in tubes
into turned images, live and dead areas, colony counts and plots. It replaces the manual Fiji steps: turn each
scan so the tube center is on the left, set brightness/contrast, split the channels, make a composite, and run
Analyze Particles.

Everything runs on your own computer. The scans are only read, never changed.

## Install (once)

You need a Mac or a Windows PC and an internet connection the first time. Nothing else: the app uses
[uv](https://docs.astral.sh/uv/), which installs the right Python and libraries inside this folder only.

1. **[Download the app](https://github.com/enpuyou/thb-confocal-process/releases/latest/download/thb-confocal-process.zip)**
   and unzip it somewhere you'll find it again (for example `Documents`).
2. **Mac:** double-click **`Start.command`**. If macOS says it can't be opened, right-click it, choose **Open**,
   then **Open** again (only the first time). If `uv` is missing, the window offers to install it: type `y`.
3. **Windows:** install uv first (open PowerShell and run
   `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`), then double-click
   **`Start.bat`**.

The first start takes a minute or two while it sets up. Later starts take a few seconds.

## Update

When there's a new version, **Update available** appears at the top of the page. Click it to see what's new, then
**Update**: the app downloads the new version, restarts, and the page reloads. You can also look yourself with *Check
for updates* at the bottom of the page. Scans, results and the folders you chose aren't touched. If the new version
doesn't start, the app goes back to the one you had.

The app asks GitHub for the newest version number when you open it, and sends nothing about you or your data. Changes
you made to the app's own code are replaced by an update. A `git clone` doesn't update itself; use `git pull`.

Copies downloaded before version 1.0.0 don't have the button: download the app once more with the link above. To keep
the folders you chose, copy `app_config.json` from the old app folder to the new one.

## Use it

1. Double-click `Start.command` (Mac) or `Start.bat` (Windows). A page opens in your browser at
   http://127.0.0.1:8765. **Keep the terminal window open** while you use it; close it (or press Ctrl+C) to stop.
2. Go through the five steps at the top of the page:

| Step | What you do |
|---|---|
| 1 Choose folders | Pick the experiment folder with the scan folders (for example `JZ2_017`, holding `A3_P1`, `A3_P2`, …), and a **separate, empty** results folder. Check the list of scan folders and captures, then **Process all**. |
| 2 Check positions | For each cut of the tube: where the scans were taken and each one after turning. The tube center should be on the left in every image. |
| 3 Check images and counts | Each capture large, with the counted colonies outlined. Switch layers with the buttons (outlines, composite, green, red, brightfield, as scanned). On the right: live and dead area, colonies, thresholds and quality flags. Adjust **Brightness** and **Contrast** for green or red if a capture needs it; the counts update when you let go of the slider. |
| 4 Save | Nothing is written to the results folder until you save here. **Save** copies every checked folder into the results folder and updates `experiment_summary.csv`. |
| 5 Plots | Compare conditions, see live and dead area from the tube center to the outer layer, or each colony's position and size. **Save…** asks for a name and the formats (PNG at 500 dpi, SVG, PDF; each panel on its own if you like) and writes them, with a CSV of the numbers, to `<results>/plots/`. The list at the bottom shows every saved plot. |

Tips:
- The bar at the top has one mark per scan folder: black = done, blue = to look at, orange = a problem, grey = not yet.
- "I checked …" only records that someone looked; it never changes a result.
- On step 3 the dots under the capture name show which captures you've looked at (filled = looked at, ringed = open
  now, dashed = a retake that isn't used) and how many are left. A capture counts once it has been on screen for a
  second; click a dot to jump to it. The marks clear when the folder is processed again.
- Keys: ← → folders, Enter mark checked and go to the next folder, U undo. On step 3: ↑ ↓ captures, 1–6 layers,
  two-finger scroll over the image to zoom, drag to move, click or Space for a large view, 0 resets the zoom.
- Settings (smallest particle size, standard brightness/contrast) are saved in the results folder, so everyone who
  opens that results folder uses the same ones. Leave the engine on **Python**.
- If you change a setting, folders processed before show "Settings changed": process them again, check, and save.
- **One results folder per experiment.** Everything the app knows (what's processed, saved, checked, settings,
  plot choices) lives in the results folder, so choosing an old one picks up where you left off. When you choose
  another scan folder and leave the results folder as it was, the app switches to that scan folder's own results
  folder: the one it used last time (from *Recent*), or a new one in Documents. If you point a scan folder at a
  results folder that holds another experiment's results, a note under the folder fields asks first (use a new
  folder, use it anyway, or cancel), because the two would be mixed and folders
  with the same names would be replaced. The results folder records its scan folder in `cellpipe_source.json`.

### Folder names and layout it expects

- One folder per sample and position, named `<condition letter><sample number>_P<position>`, for example `A3_P1`
  (condition A, sample 3, position 1). The plots group by these names.
- In each folder, the scans are the files whose names contain `Captured` (`Captured.nd2`, `Captured 1.nd2`, …).
  Other `.nd2` files (z-stacks) are ignored.
- Each cut of the tube has 4 scans, one per side. Two scans less than 1 mm apart are treated as a retake: the
  newer one is used. Anything that doesn't fit is flagged on step 1 and 2 instead of guessed.
- Channels: FITC = green (all stained), TRITC = red (dead), TD = brightfield.

### Methods text for a paper

On step 4, *Write methods text* gives a paragraph built from the settings and software versions recorded with the
saved folders. Fill in the parts in [brackets] (microscope, objective, stain), which the results don't record. It
warns when folders were processed with different settings or had brightness and contrast adjusted by hand.

### Sharing results with a colleague

Send the whole results folder; it holds the results, settings, checks, adjustments, plot choices and saved plots.

- **With the scans too:** they choose both folders on step 1 and everything is as you left it. Scans are recognised
  by file names and sizes, so a download or zip that resets file dates doesn't count as a change. If their scans
  sit at another path, choose "Use it anyway" when the app says the results belong to another scan folder.
- **Results only:** they choose only the results folder (leave the scan folder empty). The app shows the folders,
  images, counts, results and plots, read-only. Processing, positions, brightness and contrast, checks and saving
  need the scans.

### If something goes wrong

- **The page doesn't open:** open http://127.0.0.1:8765 yourself. If the window says the port is in use, the app
  is already running in another window.
- **"Choose…" does nothing on Windows:** type or paste the folder path into the box instead.
- **A folder shows a problem (orange):** open it on step 1 or 2; the message says what didn't fit (for example a
  missing scan). Its other results are still made.
- **It says it needs uv:** see Install above.
- **"Results folder not found":** it was moved or renamed. Choose it again on step 1.
- **"Scans not found":** the drive with the scans isn't connected. Connect it, or choose the scan folder again.

## Command line

Needs [uv](https://docs.astral.sh/uv/). The same processing as the app:

```bash
uv run process.py "/path/to/JZ2_017" --out "/path/to/JZ2_017_results"
```

The argument can be an experiment folder (all scan folders in it) or one scan folder. Options:
`--engine python|imagej` (default `python`), `--min-size N` (default 1, every particle, same as the old script),
`--threshold-on raw|display` (default `display`: threshold the 8-bit image after the display range, as the old Fiji macro did; `raw` thresholds the full 12-bit range and picks up much dimmer signal).

The Python engine is the default and needs nothing else. The Fiji engine is optional, for checking against real
ImageJ: it needs Java 21 (on Apple Silicon `brew install openjdk@21`) and is installed with
`uv run --extra fiji app.py` (or `--extra fiji` on `process.py` / `compare_engines.py`); the ImageJ libraries are
downloaded on first use into `~/.jgo` / `~/.m2`.

## Output

Processing writes a working copy to `<results>/.cellpipe_work/<folder>/` (hidden); steps 2–3 show and adjust it.
Saving on step 4 copies it to `<results>/<folder>/`, checks the copy, and then removes the working copy. Adjusting a
saved folder makes a new one.
Per-capture brightness/contrast is kept in `<results>/cellpipe_adjustments.json` and applied again when a folder is
processed again. Because the threshold is picked on the displayed image, an adjustment changes that capture's counts
and areas; `summary.csv` records each capture's ranges (`green_display_lo/hi`, `red_display_lo/hi`, `display_adjusted`).

Each saved scan folder has its own complete set in `<results>/<folder>/`:

| Path | What |
|---|---|
| `summary.csv` | one row per capture: `use` (False = older capture replaced by a retake), cut, rotation, `layout_flags`, `qc_flags`, green/red counts, areas, thresholds, particle size counts (1, 2–4, 5–9, 10+ px), saturation, background, sharpness (`focus`), `live_px`, `dead_px`, `live_density_pct`, `dead_density_pct`, `dead_fraction_pct` (live/dead by area), and `composite_*` (old notebook formula, for comparison) |
| `area_profile.csv` | live and dead pixels in 16 vertical bands per capture, from the tube-center side (left) to the outer side |
| `particles/<name>_C1.csv`, `_C2.csv` | one row per particle: Area, X, Y, Circ., AR, Round, Solidity (pixel units), as Fiji's Results table |
| `images/<name>.png` | green + red composite, oriented, fixed brightness/contrast |
| `images/<name>_C1.png`, `_C2.png` | green (FITC, live) and red (TRITC, dead) channels |
| `images/<name>_TD.png` | brightfield, oriented |
| `images/<name>_outlines.png` | composite with counted particles outlined (white = green channel, magenta = red) |
| `raw_oriented/<name>.tif` | oriented raw 16-bit channels, to reopen in Fiji |
| `warnings.txt` | layout and quality problems, and retakes (empty if none) |
| `run_info.json` | settings, versions, input files; written last, so a folder without it is unfinished |

In the results folder itself: `experiment_summary.csv` (all saved folders' summaries in one table),
`cellpipe_settings.json`, `cellpipe_checks.json`, `cellpipe_adjustments.json`, and `plots/`.

## Code

| File | What |
|---|---|
| `app.py`, `web/` | the local web app (Python standard library server, plain HTML/JS page) |
| `process.py` | command line |
| `cellpipe/pipeline.py` | processes one scan folder; writes everything above |
| `cellpipe/core.py` | reading nd2, orientation and retakes, brightness/contrast, old pixel counter |
| `cellpipe/particles_py.py` | Python port of Fiji's threshold and Analyze Particles |
| `cellpipe/particles_ij.py` | the same through real Fiji (pyimagej) |
| `cellpipe/plots.py` | the plots (matplotlib) |
| `cellpipe/methods.py` | the methods text on step 4 |
| `start.py` | starts the app and installs updates (`Start.command` and `Start.bat` run it) |
| `cellpipe/updates.py` | looks for a new release and downloads it |
| `release.py` | makes a release (only in a `git clone`) |
| `tests/` | automated tests |
| `compare_engines.py` | checks that both engines agree |
| `preview_orientation.py` | older orientation contact sheet (the app's step 2 replaces it) |

### Tests

```
uv run --group dev pytest
```

They cover orientation and retakes, counting, processing and saving, recognising scans, plots, results-only mode and
the methods text. They run on copies in a temporary folder, never on your results. Tests that need real scans use
`sample_image/`, which isn't in the repository, and are skipped without it. The tests are only in a `git clone`, not in
the ZIP download, which leaves out what the app doesn't need to run (see `.gitattributes`).

### Releases

People get a new version only when you make a release; ordinary pushes don't reach them. In a `git clone`, with
everything committed:

```
uv run --no-project python release.py 1.1.0 "What's new, in a short line" "Another line"
uv run --no-project python release.py --publish
```

The first sets the version, runs the tests and builds the files in `dist/`; the second pushes and publishes them.

## How it works

- **Data layout** (e.g. `JZ2_017`): one folder per sample and position, `<condition letter><sample>_P<position>`
  (`A3_P1` = condition A, sample 3, position 1). Each folder has 2 cuts × 4 scans (top/bottom/left/right of the cut)
  = 8 `Captured*.nd2`, plus `ND Acquisition*.nd2` z-stacks that are not used.
- **Orientation**: captures are grouped into cuts by stage position (k-means, 4 scans per cut). The direction
  from each cut's center to a scan gives the rotation (multiples of 90°) that puts the center on the left
  and the outer wall on the right. Check it in the app's step 2.
- **Retakes and layout checks** (`cellpipe/core.py`): captures within 1 mm of each other are the same spot; the
  newest is used and the older ones get `use=False`. Each folder is then checked: a multiple of 4 spots, exactly
  4 scans per cut, one scan per side, each scan within 30° of a side, similar distances to the cut center.
  Problems are shown in the app, written to `warnings.txt`, and marked in the `layout_flags` column.
- **Brightness/contrast**: fixed display ranges (default green 500–3600, red 1000–3100 of 4095). They set the saved images and, by default, the threshold too: it is picked on the image as displayed, like the old Fiji macro. Changeable per experiment in the app's settings.
- **Image quality**: flags a channel with more than 0.5% saturated pixels, a channel with no particles, and a
  brightfield less than half as sharp (variance of the Laplacian) as the folder's median.
- **Particle analysis**: `setAutoThreshold("Default dark")` → Convert to Mask → Analyze Particles, on the 8-bit
  image after the display range (as the old Fiji macro did; `--threshold-on raw` uses the raw 12-bit channel). Two engines:
  - `imagej`: real ImageJ 1.54p via pyimagej (headless).
  - `python`: a port of the same ImageJ code (threshold, Wand outline, traced perimeter, ellipse fit).
    It matches the ImageJ engine exactly on the sample data (8790 of 8790 particles in A2_P1; see
    `compare_engines.py` for how to check).

## Plots: what they show

- **Replicates.** "Sample" (default) averages a sample's captures over all its positions, so A3_P1, A3_P2 and A3_P3
  are one dot; positions of the same sample are not independent. "Scan folder" (one dot per folder) is what the
  old notebook did. Error bars are SD between replicates.
- **Live and dead area (main measure).** The stain is BactoView: green is a counterstain (all bacteria), red marks
  dead ones. Each pixel gets one label from the thresholded channels: above the red threshold = **dead** (with or without
  green); above the green threshold with no red = **live**. Reported per capture as live and dead area (% of the
  image) and **dead share** = dead / (live + dead). Colonies can be part live, part dead, so area is used, not counts.
- **Colonies counted** = separate spots per channel (Analyze Particles). Green colonies include dead ones.
- The old notebook's composite colour count (`count_rgy_pixel`) is kept in `summary.csv` as `composite_*` for
  comparison only: it labels a pixel by its colour in the composite, so dead areas with bright green read as live.
- **Center to outer** splits every capture into vertical bands (left = tube-center side) and shows live and dead
  area as % of each band, from `area_profile.csv`.
- **On the plots page** you can point at a dot, bar or line point to see its numbers; clicking a dot opens that
  folder on step 3. *What's in the plots* turns conditions and single folders on or off, renames conditions for the
  figures (A → Control) and sets their order. To leave out one capture, open it on step 3 and choose *Leave this
  capture out of the plots*, with a reason if you like. *Labels and title* lists each label by where it sits (Y axis of
  each panel, X axis) next to its standard text: type your own text to change it in every plot that has it, or give
  the current plot a title. *Colors* sets the live and dead color of each condition. *Axes, legend, size and text* sets the y axis (start at 0, fit, a fixed range
  or log), where the legend goes (in a row on top, or in a column on the side; the panels keep their size), the panel
  size and the text size. All of these only change the plots, never the results. They are kept in
  `cellpipe_figure.json` in the results folder. Saved plots list what was left out (in the note under the figure and
  in `<name> - left out.csv`).
- **Saving plots.** You name each plot (it starts from what the plot shows, e.g. *Conditions - area - dots*, or its
  title) and tick the formats. Files are `<name>.png`, `<name> - Live area.png` for single panels, and `<name>.csv`.
  Saving under a name that's taken replaces that plot. Next to the save button the page says whether the plot on
  screen is saved, or has changed since (new data, names, labels or axes). *Saved plots* at the bottom lists every
  saved plot with a preview: *Open* brings back its settings, *Delete* moves its files to the Trash. What each plot
  is (its options, names and data) is kept in `plots/.cellpipe/`.
- Style follows the lab's `research_publication.mplstyle`: full black box, no grid, black outward ticks on the left and bottom, outlined bars, black capped error bars. Colours: olive for live, rose for dead; dark for condition A (`#545A1F`, `#A83A55`), light for B (`#BCC282`, `#ECB0BC`), then `#888E50`/`#CA7588` and `#DFE2C0`/`#F6D8DE` for a third and fourth. Change them per condition under *Colors* in the plot options. Panels are 4.6 × 4.8 in.

## Possible next steps

- **Threshold and size options.** Add Fiji's full-16-bit threshold (`setAutoThreshold("Default dark 16")`) as an
  option next to the current 8-bit one, and make a comparison of counts across minimum particle sizes
  (0, 2, 5, 10 px) so the cutoff can be chosen from the numbers. Background (checked 2026-12-14 on A2_P1/A3_P1):
  - Full 16-bit thresholds are 0–6% lower than the 8-bit ones, giving 0–10% more particles (mostly tiny specks).
  - Single-pixel particles are a large share of the count: about 55% of green particles in A3_P1, 25–30% in A2_P1.
    At 1.7 µm/px it is unclear whether these are single bacteria or noise.
  - The Default threshold varies per image (green 899–1076 within one folder); a fixed threshold is the
    alternative if counts must be strictly comparable between images.
  - Total area / pixel counts are more stable than particle counts.
- **Overrides** in the app, e.g. correcting a rotation or excluding a capture by hand.

## License

MIT, see [LICENSE](LICENSE).
