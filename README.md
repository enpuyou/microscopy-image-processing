# Microscopy Image Processing

*Called THB Confocal Process before version 1.6.2. Copies installed under that name keep updating as before.*

An app for people who image stained bacterial colonies on a Nikon confocal. It opens the `.nd2` scans of an
experiment, finds the colonies, counts them, measures the stained area, and compares your conditions in plots. With a
red channel for dead cells it also tells live from dead area. You don't need to know how to program or use Fiji.

Everything runs on your own computer. The scans are only read, never changed.

![Step 3: one image with its counted colonies outlined, and the numbers beside it](docs/step3.png)

*(The images here are made up, to show the page.)*

In short:

1. **Choose** the folder of the experiment. The app says if something about the scans looks unusual. Then process it.
2. **Check** that each image shows the right place and faces the right way.
3. **Look** at each image with its counted colonies outlined.
4. **Save** the results: images, tables for Excel, and a record of the settings.
5. **Plot** the conditions side by side, and save the figures.

It does what used to be done by hand in Fiji: turn each scan so the tube center is on the left, set brightness and contrast,
split the channels, make a composite, and run Analyze Particles.

## Install (once)

You need a Mac (macOS 13 or newer with an Apple chip, macOS 14 or newer with Intel) or a Windows PC, and an internet
connection the first time. Nothing else: the app uses
[uv](https://docs.astral.sh/uv/), which installs the right Python and libraries inside this folder only.

1. **[Download the app](https://github.com/enpuyou/microscopy-image-processing/releases/latest/download/microscopy-image-processing.zip)**
   and unzip it somewhere you'll find it again (for example `Documents`).
2. **Mac:** double-click **`Start.command`**. The first time, macOS blocks it because it doesn't come from the App Store:
   close that message, open **System Settings > Privacy & Security**, scroll down, and click **Open Anyway** beside
   `Start.command`. (On macOS 14 and older you can also right-click the file and choose **Open**.) If `uv` is missing, the
   window offers to install it: press Enter.
3. **Windows:** install uv first (open PowerShell and run
   `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`), then double-click
   **`Start.bat`**.

The first start takes a minute or two while it sets up. Later starts take a few seconds.

On a Mac, the first start also puts **Microscopy Image Processing** in your Applications folder (on a standard account,
which can't write there: the Applications folder in your home folder), with its icon, a white ring on black. From then
on, open it from there, Launchpad or Spotlight, or drag it to the Dock: no Terminal window, and no folder to find. It was made on your Mac, so macOS doesn't ask again. It only starts the app in the folder
you unzipped, so keep that folder where it is; if you move it, double-click `Start.command` in the new place once.

On Windows, the first start from `Start.bat` puts **Microscopy Image Processing** in your Start menu, with the same icon.
From then on, open it from there (or pin it to the taskbar): no console window, and **Quit** at the top of the page
stops it. If you move the app's folder, double-click `Start.bat` in the new place once.

On Windows, keep the results folder outside OneDrive, or pause syncing while you process and save: OneDrive locks files
while it uploads them, and a save then fails (nothing is lost; save again). Keep its path short, too: without long paths
turned on in Windows, the app stops before a folder whose result files would pass 260 characters and says so.

## Update

When there's a new version, **Update available** appears at the top of the page. Click it to see what's new: if you
are several versions behind, it lists every version since yours, newest first, each with what it changed. Then click
**Update**: the app downloads the new version, restarts, and the page reloads. You can also look yourself with *Check
for updates* at the bottom of the page. Scans, results and the folders you chose aren't touched. If the new version
doesn't start, the app goes back to the one you had.

**Report a problem** (the bug in the top bar) opens GitHub's page for a new issue, filled in with your sentence, your last
steps, the settings, recent errors and how the open folder was read (no counts or other results). You can look at all of it first and send it yourself; issues are public, so paths and the names of folders
and scans are left out.

The app asks GitHub for the newest version number when you open it, and sends nothing about you or your data.
*Check for updates* in Settings looks again at any time. Changes
you made to the app's own code are replaced by an update. A `git clone` doesn't update itself; use `git pull`.

**Updating to 1.7.0 or later from an earlier version, on a Mac:** after the update restarts the app, it is in your
Applications folder too. Next time open it from there instead of `Start.command`, and stop it with **Quit** at the top
right of the page. Copies installed as *THB Confocal Process* (before 1.6.2) update the same way; their folder keeps its
name.

Copies downloaded before version 1.0.0 don't have the button: download the app once more with the link above. To keep
the folders you chose, copy `app_config.json` from the old app folder to the new one.

## Remove it

Delete the app's folder, and on a Mac *Microscopy Image Processing* in Applications and its log in
`~/Library/Logs/Microscopy Image Processing`. Your scans and results stay where they are. `uv` and what it downloaded are in your home folder:
`uv cache clean` in a terminal removes the downloads.

## Use it

1. On a Mac, open **Microscopy Image Processing** from Applications (the first time: double-click `Start.command`, see
   Install). On Windows, open it from the Start menu (the first time: double-click `Start.bat`). A page opens in your browser at
   http://127.0.0.1:8765 (or 8766, 8767, … if another program uses that address). Opening the app again while it runs
   just opens the page. **Quit** (top right) stops it. Started with `Start.command` or `Start.bat`, keep its terminal
   window open while you use it; closing it (or Ctrl+C) stops the app too.
2. Go through the five steps at the top of the page:

| Step | What you do |
|---|---|
| 1 Choose folders | Pick the experiment folder with the scan folders (for example `Experiment 1`, holding `A3_P1`, `A3_P2`, …), and a **separate, empty** results folder. The top of the page says what to do next. Below it are the folders, laid out by condition and day (or sample), and what looks unusual. Then **Process all**. |
| 2 Check positions | For each cut of the tube: where the scans were taken and each one after turning. The tube center should be on the left in every image. Folders of separate places with nothing odd about them can be marked as right together. If such a folder has a stitched overview (`Large Image`), it is shown with a box where each scan was taken; a click on a box or image opens it on step 3. Z-stacks are listed below the scans, turned like the scan at the same spot; turn one here if it is wrong. |
| 3 Check images and counts | Each capture large, with the counted colonies outlined. Switch layers with the buttons (outlines, what is counted, composite, green, red, brightfield, as scanned). On the right: live and dead area, colonies, thresholds and quality flags. Adjust **Brightness** and **Contrast** for green or red if a capture needs it; the counts update when you let go of the slider. With suggestions turned on in Settings, once the app has learned how you set them, *Suggested look* appears in the corner of the image: press S (or click it) to see the suggested setting and again to go back, *Use* to take it (see [Brightness suggestions](#brightness-suggestions)). A z-stack shows its sum (with or without brightfield) and green and red alone, and has the same sliders for brightfield too. |
| 4 Save the results | Nothing is written to the results folder until you save here. **Save** puts each folder in the results folder and updates `experiment_summary.csv`. A folder saved before is updated with only the images that changed; the others stay as saved. Click a folder to see which images changed since you saved, and what changed (brightness, counts, turned, left out); a brightness change can be undone there. Only the earlier saved version is replaced: files you added to a saved folder stay, and a folder with scans, or one the app didn't make, is never replaced. |
| 5 Plots | Compare conditions, follow them over the days, see live and dead area from the tube center to the outer layer, or each colony's position and size. **Save…** asks for a name and the formats (PNG at 500 dpi, SVG, PDF; each panel on its own if you like) and writes them, with a CSV of the numbers, to `<results>/plots/`. The list at the bottom shows every saved plot. |

Tips:
- The bar at the top has one mark per scan folder: black = done, blue = to look at, orange = a problem or a flag, grey = not yet.
- "I checked …" only records that someone looked; it never changes a result.
- On step 3 every image of the folder has a mark under its name: a circle per capture, a square per z-stack (filled =
  looked at, ringed = open now, dashed = a retake that isn't used). ↑ ↓ go through them in this order, and a click
  opens one. An image counts as looked at after a moment on screen. When processing again or a
  new brightness changes an image or its counts, that image loses its mark and the folder is no longer checked; the
  images that stayed the same keep theirs.
- A z-stack on step 3 shows its sum, or one slice at a time with *Slices*: move the *Depth* slider under the image, or use
  the keys [ and ]. Slices are read from the scans, so these must be connected; nothing is saved for them.
- *Find colonies* (step 3, with *Slices* chosen) traces the colonies of a z-stack through its slices and outlines them.
  Click one, or go through them by size, to see it from above and from the side, with its size, depth and dead share.
  See [Colonies in a z-stack](#colonies-in-a-z-stack).
- Keys: ← → folders, Enter mark checked and go to the next folder, U undo. On step 3: ↑ ↓ images, 1–7 layers, [ ] slices of a z-stack
  (Shift [ ] 5 slices), C colony outlines, S the suggested look (tap to switch it on and off, or hold to peek),
  two-finger scroll over the image to zoom, drag to move, click or Space for a large view, 0 resets the zoom.
- Brightness and contrast from the keyboard (step 3): pick a color, then Shift + arrows. G, R and B choose which color's
  sliders the keys change (B only for a z-stack with brightfield); a small dot beside its sliders shows it. Clicking a
  slider, or showing a one-color layer, chooses its color too. Shift ↑ ↓ brightness, Shift ← → contrast, by 5; with
  Option by 1; held, they repeat. The image changes at once, and the counts are redone once you stop pressing, as after
  a slider drag. Shift 0 resets the capture,
  L leaves the capture out of the plots (or puts it back). Keys never act while you type in a field.
- Settings (smallest particle size, standard brightness/contrast) are saved in the results folder, so everyone who
  opens that results folder uses the same ones. Leave the engine on **Python**. *Brightness suggestions* on the same page
  belong to this Mac, not to the results folder.
- If you change a setting, folders processed before show "Process again" on step 1, and steps 3 to 5 have a button for it. Then check and save.
- If you add, remove, rename or replace scans, the open page notices within about 15 seconds, and the folders concerned show "Process again" too.
  *Process again* (or *Process some again*) beside the main button processes any folders you tick, whether something changed or not.
- The row of steps hides after 3 seconds without use; its colored lines stay. Scroll up a little, or rest the
  pointer at the top edge or where it was, to get it back. Keys don't bring it back.
- *Past scans* on step 1 shows the three last experiments, and *All* the whole list, with the open one first, with where each one is now and a search. A
  click opens the scans together with their results. *Remove* takes one off the list only; no files are deleted.
- A word with a dotted line explains itself when you point at it. Press **?** for all keys.
- An image the app flags has an orange mark, and its number on the right is orange: point at it for the reason.
- The options stand left of the plot. *This plot*: what it shows, axes, legend, size and text, kept per kind of plot. *All plots*:
  colors, names, labels and what is left out. *Saved*: the saved plots. A wide plot is shown smaller to fit; *Print size* shows it as printed.
  *Hide options* (or the key O) gives the plot the whole width.
- Many panels go in rows: up to four side by side, else three or four a row, fewer when they are wide. *Per row* (under
  *Axes and size*) sets how many. Plots of one figure that share a y axis are scaled to fit every one of them.
- Pinch over a plot, or hold ⌘ and scroll, to zoom in where the pointer is; drag to move it. A double click or *Reset* shows
  the whole plot. Plain scrolling scrolls the page. Pointing at a dot and clicking it work as before.
- **One results folder per experiment.** Everything the app knows (what's processed, saved, checked, settings,
  plot choices) lives in the results folder, so choosing an old one picks up where you left off. When you choose
  another scan folder and leave the results folder as it was, the app switches to that scan folder's own results
  folder: the one it used last time (see *Past scans*), or a new one next to the scans, named after them (`JZ2_017_processed` beside
  `JZ2_017`; made when there is something to save). Where nothing can be saved, for example on a read-only drive, it uses
  `Documents/Microscopy Image Processing results` (or `Documents/THB Confocal Process results`, if that folder is there from before the app was renamed in 1.6.2) and says so. If you point a scan folder at a
  results folder that holds another experiment's results, a note on step 1 asks first (use a new
  folder, use it anyway, or cancel), because the two would be mixed and folders
  with the same names would be replaced. The results folder records its scan folder in `cellpipe_source.json`.

### Folder names and layout it expects

- One folder per sample, or per sample and position. Two ways of naming are read:
  - `<condition letter><sample number>_P<position>`, for example `A3_P1` (condition A, sample 3, position 1).
  - Parts with `_` between them, for example `FI_D3_r1` (condition FI, day 3, replicate 1) or `D0_r1` (no condition).
    A number right after a name is the sample: `WT3` is condition WT, sample 3.
    A number that is the same in every name, such as the experiment's, isn't taken for a sample. `P1` or `pos1` alone is a position.
    If a part is read wrongly, correct it once on step 1; it then counts for every folder.
  - For names that can't tell, *Change* beside it opens a table with the condition, sample, day and position of each folder, filled in
    from the names. What you type wins over the name and is kept with the results. It changes how the plots group the folders;
    nothing is processed again. Folders with the same condition, day and sample are positions on one sample: they are averaged.

  The plots group by these names. Days are kept apart as their own groups (`FI day 3`), and have
  their own plot, *Over the days*.
- In each folder, the scans are the `.nd2` files with a single image, whatever their name.
  Z-stacks (`.nd2` files with more than one slice, whatever their name) are added up into one image each, turned
  like the capture taken at the same spot, or by the side of the cut they are on. *Turn* on step 3 corrects it. They are for looking at and are never counted. Other files are ignored.
  Folders processed by an earlier version show *Add up z-stacks* on step 1; their counts and checks stay as they are.
- If the scan folders are further down than the folder you choose, the app opens the folder that holds them. If they are in
  several places it lists these, and can open all of them together. Folders further down are named after the way to them
  (`EZ_D50_P1`).
- Two layouts, recognised from the stage positions (step 1 shows which, and you can change it): *4 around each tube cut*, turned
  so the tube center is on the left, and *separate spots* on a sample, which aren't turned.
- Each cut of the tube has 4 scans, one per side. In both layouts, two scans closer than half the width of an image (0.9 mm
  at 10x, 0.4 mm at 20x) are treated as a retake: the newer one is used. Two cuts that lie so close together that their scans overlap (a piece may have floated) are told
  apart by their shape and the order of the scans. If one lies right on the other, step 1 asks
  you to leave one out if it is the same cut scanned twice. Anything that doesn't fit is flagged on step 1 and 2 instead of guessed.
- On step 2 you can correct single scans: *Turn* (90° at a time), *Don't use*, *Use it as well* for a retake, *Use it* for a scan on
  no cut, and *Undo*. This is kept with the results, for exactly that file, and used each time the folder is processed.
- Channels: FITC = green (all stained), TRITC = red (dead), TD = brightfield. Scans without red are
  processed too, see below.

### Scans without red

Without red there is no live and dead, so the app gives the stained area (% of the image) and the colonies.

- Step 1 suggests one brightness range and shows what it does to four images: the dimmest, a typical one, the brightest and
  the one with the most background. Choose it, or change the numbers first. It is used for every image.
  Click one of the four to see it large while you change the numbers, scroll over it to zoom and drag to move.
- What counts as stained works the same as for scans with red, see [What counts](#what-counts).
- Pieces smaller than 10 px are left out (you can change it in the same place). The dim edge of a colony breaks up into
  specks, which make the number of colonies many times too high (in JZ2_019 leaving them out lowers the area by 5 to 17%).
- The suggestion (`cellpipe/brightness.py`) puts black just above the background of 90% of the images. Background is the
  99.9th percentile of the darker half of an image.
- The same brightness range doesn't make images taken at another detector gain comparable. Step 1 shows the gain of each group, and the
  methods text gives the range.

### What counts

*Brightness and counting* on step 1 sets, for every image of the experiment, how the images look and what counts. Open it with
*Change*. Each color has three numbers: black, full, and where counting starts between them.

- **Fiji's method** (the standard): the "Default" threshold of the lab's old Fiji script picks the level for each image, on the image as
  shown. The bar shows where it lands: in JZ2_017 mostly from 29 to 38% of full green and 16 to 46% of full red. So the same shade can
  count in one image and not in the next.
- **A set level**: drag on the bar or type a number, and the same share of full counts in every image. It starts at 20%; 0 counts
  everything above black. Choose it by looking at the images, not at the plots.
- In *Counted*, white is live (or stained), magenta is dead, and grey-blue can be seen in the image but doesn't count.
- On step 3, brightness and contrast change one image, and what counts follows: the level stays at the same share of that image's
  range, or Fiji's method picks it again on the image as shown. *Reset* goes back to the numbers of step 1.
- Changing any of this means processing the folders again. Areas counted in different ways can't be compared: the plots say so if the
  folders differ, and the methods text says which way was used.
- Colonies in z-stacks (*Find colonies*) always use Fiji's method.

### Brightness suggestions

The app learns how you set brightness and contrast on step 3, so that after a while the images already look the way you
want them without small adjustments. It never changes an image by itself.

- **What it learns from:** only what you do on step 3 from this version on: a slider let go, *Reset*, and the captures you
  looked at and left as they were, counted when you mark the folder checked. Nothing from before, and no z-stacks.
- **What it learns:** for each experiment (results folder) and each color, how far you move brightness and contrast
  from the standard, in slider steps. Two ways run side by side: your average correction, and a fit that also looks at
  the image (how bright its background and its brightest pixels are, and how much of it is above black), so a dim image
  can get more than a bright one. With few adjustments the fit says the same as the average. Earlier experiments help a
  new one get started, the more the more alike they are: the same layout (tube cuts or separate places), the same
  detector gain and laser power, scanned close in time. Another gain counts for nothing.
- **Off until you turn it on.** Suggestions are off at first (Settings > Brightness suggestions). While off, the app
  still learns quietly from how you set images, so suggestions are ready as soon as you turn them on; nothing is
  suggested and nothing leaves the Mac.
- **When it suggests:** for every capture it makes its guess when you open it, before you change anything, and then
  sees how many slider steps your setting is from it (the larger of brightness and contrast), and how far it is from
  the standard. Only guesses made from at least 3 of your settings count (an alike earlier experiment's count too); the
  first ones say little. It suggests when, over the last 6 of these (at least 3), the middle gap is within the
  threshold and at most half of what leaving the standard would have missed by (which must be more than 5 steps). So
  someone who keeps the standard, or sets images with no pattern, gets no suggestions. Once on, it stays on until the
  middle gap rises above 1.5 times the threshold, the guesses are no closer than the standard, or 3 guesses in a row are
  that far (a change of mind); it doesn't flicker on and off. Whichever of the two ways has been closer suggests. The
  threshold is your own precision: for each of your settings, how far it is from the one on the image that measures
  most nearly the same (the middle of all these pairs), at least 5 steps (brightness 2% of the range, about the
  smallest change people see) and at most 15. A guess can't be expected to be closer to you than you are to yourself.
  Someone consistent gets suggestions after about 7 images. A guess equal to the standard isn't shown. The rule was
  chosen by simulation.
- **A suggestion** is a quiet *Suggested look* label in the top-left corner of the image (it lies over the image, so
  nothing moves when it comes or goes; none once the sliders are at the suggestion). Press **S**, or click the label, and
  the image is drawn with the suggested setting, just as while you move a slider, and the sliders and their values show
  it in blue; **S** or a click again, or **Esc**, goes back. Meanwhile a bar at the bottom of the image says what it is (*Green brightness +12, contrast +6*) with
  **Use** (or **Enter**). Use works like moving the sliders: the counts are done again, the image loses its check mark,
  and step 4 shows it as changed, with *Undo*. The label then reads *Suggested · Undo · Use for more captures…*; *Undo*
  puts the capture back as it was, and it is suggested again. A small blue dot under a capture in the strip marks each
  capture that took a suggestion. The first time a suggestion appears, a note explains this once (*Got it*). The label
  is a button for the keyboard and screen readers, and says the suggestion and where it comes from.
  A suggestion you apply and leave is not learned from, so suggestions never confirm themselves; moving the sliders
  afterwards makes it your own choice again.
- **Use for more captures…** gives each capture its own suggestion, in one go: the rest of the folder, every capture in
  folders not checked yet (the default), or the whole experiment (checked folders then need checking again), with how
  many captures each has and about how long redoing their counts takes. Captures you set yourself, or that took a
  suggestion already, are left as they are; the app's guess for captures never opened is made first, as opening them
  would. It runs as one job with its progress shown, never while folders are processed (and processing waits for it).
  Each is recorded as suggested, marked by the blue dot, and can be undone on step 3 or, if the folder was saved before,
  on step 4.
- **The record:** a range taken from a suggestion is saved in `run_info.json` under `adjusted` with
  `"source": "suggested"`, the way it was guessed (`method` A: your average, B: the fit) and its numbers. The methods
  text says how many images had their range set by hand and how many of them from a suggestion.
- **Settings > Brightness suggestions:** turn it on or off (off, the default: no suggestions, but it still learns), see
  per color a small line of how close the guesses have been for the open experiment, also while off ("My guesses were
  within 5 steps of yours for the last 8 images; leaving the standard would have been 12 steps off", or "Still
  learning: 3 adjustments so far"), and *Forget what was learned*, which asks first.
- Everything learned is kept in one file on this Mac, `learned_brightness.json` in the app folder next to `app_config.json`.
  Updates keep it, and nothing of it leaves the Mac. Learning never runs while folders are processed.

### What step 1 checks

Step 1 says what the scans are (folders, layout, channels, objective, laser power, detector gain, dates) and lists
what looks unusual, one row per kind. It reads only what the microscope stored in the files and compares the files with each
other by fixed rules (`cellpipe/survey.py`); what is usual is worked out from the experiment itself:
the number of places, z-stacks or slices that at least 60% of its folders have.

| It reports | When |
|---|---|
| Names | a file isn't named like the others, with the number it probably should have, going by when it was taken; or a condition is written in two ways (`FI` and `fi`) |
| Missing or extra | a folder has another number of places or z-stacks than most folders, or a replicate or position has no folder |
| Time | an image was taken after higher-numbered ones, a folder was scanned on several days, or two files are the same scan |
| Settings | objective, pixel size, zoom, averaging or channels differ from the rest (an image that differs in several is listed once) |
| Laser and gain | laser power or detector gain is more than 1.5 times above or below the median of the experiment. Smaller differences are expected; the strips under the groups show the gain |
| Files | a file is damaged, or a z-stack has another number of slices or is more than 0.6 mm from every image; an image without a cut in its own folder is the missing side of a cut in another one, so it is probably in the wrong folder |

Nothing is changed by itself. For each one, choose *It's fine* or, if it is about one file, *Leave this scan out* (the file
stays where it is; *Use it again* undoes it). Something marked as fine stays so until what was found changes. These choices are kept in `cellpipe_settings.json` with the results.

### Colonies in a z-stack

In a single image or a sum, colonies above each other look like one, and a dead middle can be missed. *Find colonies*
follows them through the slices instead. It takes about 10 seconds for a stack, or one click for all folders.

- **Stained** is what is brighter than a share (*Edge at*, 33%) of the brightest part nearby, so that dim, deep colonies end at
  the same place as bright ones. Stained parts that overlap from slice to slice are one colony. A dead or dark middle belongs to it.
- **Dead** is the part with red above the red threshold of the single image taken at the same spot.
- **Left out:** anything under 18 µm across, single cells, and gel that glows.
- **Reported, not left out:** colonies *cut off* by the first or last slice or the side of the image (their real size isn't known,
  so they aren't in the typical values), and *long* ones, which are often stain in a fold or along the edge of the gel.

Check the outlines before using the numbers. Colonies that touch are found as one, a dim colony beside a much brighter one can come out too small,
and depth is blurrier than width, so colonies look taller than they are. The rule was set by eye on JZ2_017 and JZ2_019, not
against colonies marked by hand. Use the same *Edge at* for everything you compare. Nothing here changes the counts of the single images.

### Methods text for a paper

On step 4, *Write methods text* gives a paragraph built from the settings and software versions recorded with the
saved folders. Fill in the parts in [brackets], which the results don't record (such as the stain; also the microscope
for folders processed by version 1.1.0 or earlier). It warns when folders were recorded or processed with different
settings or had brightness and contrast adjusted by hand.

### Sharing results with a colleague

Send the whole results folder; it holds the results, settings, checks, adjustments, plot choices and saved plots.

- **With the scans too:** they choose both folders on step 1 and everything is as you left it. Scans are recognised
  by file names, sizes and the time each was taken, so a download or zip that resets file dates doesn't count as a change. If their scans
  sit at another path, choose "Use it anyway" when the app says the results belong to another scan folder.
- **Results only:** they choose only the results folder (leave the scan folder empty). The app shows the folders,
  images, counts, results and plots, read-only. Processing, positions, brightness and contrast, checks and saving
  need the scans.

### If something goes wrong

- **The page doesn't open:** open the address that the Start window shows (usually http://127.0.0.1:8765) yourself.
- **A download fails at the first start:** connect, then start it again; it goes on
  where it stopped.
- **"The disk with the results is almost full":** processing stopped before the folder that doesn't fit. Free some space, then
  process again; the folders before it are done.
- **"Windows can't use paths this long":** choose a results folder with a shorter path (for example `C:\Results`), or
  shorten the folder and scan names. An administrator can also turn on long paths in Windows.
- **A folder shows a problem (orange):** open it on step 1 or 2; the message says what didn't fit (for example a
  missing scan). Its other results are still made.
- **It says it needs uv:** see Install above.
- **The first start takes long:** it downloads about 100 MB, and the Mac or virus scanner then looks through the new files. The window
  says what it is doing and for how long; the page opens by itself.
- **"The results folder isn't there":** it was moved, renamed, or its drive isn't connected. Connect the drive, or choose the
  folder again on step 1. Nothing is written until then.
- **"The app isn't running":** the app was quit, or the window that Start opened was closed. Start the app again; the page continues by itself.
- **Opening it from Applications does nothing:** what it did is in `~/Library/Logs/Microscopy Image Processing/app.log`
  (open it with Console, or from Finder with Go > Go to Folder). If the app's folder was moved or deleted, a message
  says where it was: double-click `Start.command` in its new place once, and the app in Applications opens it from there.
- **Opening it from the Start menu does nothing (Windows):** what it did is in
  `%LOCALAPPDATA%\Microscopy Image Processing\app.log`. If the app's folder was moved or deleted, a message says where it
  was: double-click `Start.bat` in its new place once.
- **Opening takes long:** the page says which scan it is reading. On a slow drive, the first time can take minutes. *Choose
  another folder* stops it; nothing is changed, and the experiment stays in Past scans.
- **"Scans not found":** the drive with the scans isn't connected. Connect it, or choose the scan folder again. If the
  results are there, they open without the scans: you can look at the images, counts and plots, but not process.
- **"… is offloaded":** OneDrive (files "online-only"), iCloud and similar services can keep files only in the cloud. The app doesn't download
  scans by itself: press *Download the scans*, or process a folder, which downloads its own. What was read from a scan
  once (its place, time and channels, no images) is kept in `scan_facts.json` in the app folder, so it opens again without a download.
- **"The results can't be read now":** they are in the cloud or on a drive that doesn't answer. Nothing is written until
  they can be read again.

## Command line

Needs [uv](https://docs.astral.sh/uv/). The same processing as the app:

```bash
uv run process.py "/path/to/JZ2_017" --out "/path/to/JZ2_017_results"
```

The argument can be an experiment folder (all scan folders in it) or one scan folder. Options:
`--engine python|imagej` (default `python`), `--min-size N` (default 1, every particle, same as the old script; 10 for scans without red),
`--green BLACK FULL` (brightness range for scans without red; suggested if left out),
`--count-from GREEN RED` (a set level in % of full, in place of Fiji's method),
`--threshold-on raw|display` (default `display`: threshold the 8-bit image after the display range, as the old Fiji macro did; `raw` thresholds the full 12-bit range and picks up much dimmer signal).

The Python engine is the default and needs nothing else. The Fiji engine is optional, for checking against real
ImageJ: it needs Java 21 (on Apple Silicon `brew install openjdk@21`) and is installed with
`uv run --extra fiji app.py` (or `--extra fiji` on `process.py` / `compare_engines.py`); the ImageJ libraries are
downloaded on first use into `~/.jgo` / `~/.m2`.

## Output

Processing writes the results to a hidden folder, `<results>/.cellpipe_work/<folder>/`; steps 2–3 show and adjust them
there, and the plots don't use them yet. Saving on step 4 puts them in `<results>/<folder>/`. The first time everything
is written; after that only the files that changed are written, and the others stay as saved (with their dates). The new
version is put together beside the saved one, checked, and only then swapped in, so a failed save leaves the saved
version as it was. Adjusting a saved folder starts a new hidden copy.
Per-capture brightness/contrast is kept in `<results>/cellpipe_adjustments.json` and applied again when a folder is
processed again. Because the threshold is picked on the displayed image, an adjustment changes that capture's counts
and areas; `summary.csv` records each capture's ranges (`green_display_lo/hi`, `red_display_lo/hi`, `display_adjusted`).

Each saved scan folder has its own complete set in `<results>/<folder>/`:

| Path | What |
|---|---|
| `summary.csv` | one row per capture: `use` (False = older capture replaced by a retake, or on no cut), cut, rotation, `set_by_hand` (what you corrected on step 2), `layout_flags`, `qc_flags`, green/red counts, areas, thresholds, particle size counts (1, 2–4, 5–9, 10+ px), saturation, background, sharpness (`focus`), `live_px`, `dead_px`, `live_density_pct`, `dead_density_pct`, `dead_fraction_pct` (live/dead by area), and `composite_*` (old notebook formula, for comparison) |
| `area_profile.csv` | live and dead pixels in 16 vertical bands per capture, from the tube-center side (left) to the outer side |
| | *Without red:* `stained_px` and `stained_density_pct` instead of the live, dead, red and composite columns, and no `_red` files |
| `particles/<name>_green.csv`, `_red.csv` | one row per particle: Area, X, Y, Circ., AR, Round, Solidity (pixel units), as Fiji's Results table |
| `images/<name>_composite.png` | green + red together, oriented, fixed brightness/contrast |
| `images/<name>_green.png`, `_red.png` | green (FITC, live) and red (TRITC, dead) channels |
| `images/<name>_brightfield.png` | brightfield, oriented |
| `images/<name>_outlines.png` | green + red with counted particles outlined (white = green channel, magenta = red) |
| `images/SUM_<stack>_composite.png` | z-stack: all slices added up (Fiji's *Sum Slices*), green + red |
| `images/SUM_<stack>_composite_brightfield.png` | the same over brightfield |
| `images/SUM_<stack>_green.png`, `_red.png` | each channel of the sum alone, as for a capture; `_red` only if red was recorded (since 1.6.1; earlier sums get them when adjusted, turned or processed again) |
| `colonies/SUM_<stack>.csv` | after *Find colonies*: one row per colony with its place, depth, size across, volume, dead share, whether it is complete, and `length_to_width` |
| `colonies/SUM_<stack>.jpg`, `.json` | every colony from above and from the side (8 per row, in the order of the table), and the outlines the app draws |
| `raw_oriented/<name>.tif` | oriented raw 16-bit channels, to reopen in Fiji |
| `raw_oriented/SUM_<stack>.tif` | the turned z-stack sums, 32-bit (a sum can exceed 16 bits) |
| `warnings.txt` | layout and quality problems, and retakes (empty if none) |
| `run_info.json` | settings, versions, input files; written last, so a folder without it is unfinished |

Small copies of the pictures, for showing the pages quickly, are not in the results folder: the app keeps them in its own cache on each computer (on a Mac `~/Library/Caches/Microscopy Image Processing/thumbs/`, on Windows `%LOCALAPPDATA%\Microscopy Image Processing\Cache\thumbs`; the cache of the app's name before 1.6.2 is moved there once) and makes them when a page first needs them. Copies for results not opened in 60 days are removed when the app starts, and the oldest ones go when the cache passes 1 GB. Results saved by earlier versions may still have an `images/thumbs/` folder: the first time version 1.6 or later opens a results folder, it moves those copies into the cache once (or deletes the ones of no use), and removes the folder if nothing else is in it. A results folder that is not connected or read-only is tried again the next time; one that is done is never looked at for this again.

Versions before 1.6 named the files by channel: `<name>.png` (green + red), `_C1` (green), `_C2` (red), `_TD` (brightfield), and for a z-stack `SUM_<stack>.png` (green + red) and `SUM_<stack>_composite.png` (over brightfield). `run_info.json` says which names a folder has (`"file_names": 2` for the names above). The app reads both; adjusting such a folder renames its files, and the next save gives the saved folder the new names, without the old files.

In the results folder itself: `experiment_summary.csv` (all saved folders' summaries in one table; `counted` and `smallest_px` say how each folder was counted), `experiment_colonies.csv` (the same for colonies in z-stacks),
`cellpipe_settings.json`, `cellpipe_checks.json`, `cellpipe_adjustments.json`, and `plots/`.

## Code

| File | What |
|---|---|
| `app.py`, `web/` | the local web app (Python standard library server, plain HTML/JS page) |
| `process.py` | command line |
| `cellpipe/pipeline.py` | processes one scan folder; writes everything above |
| `cellpipe/core.py` | reading nd2, orientation and retakes, brightness/contrast, old pixel counter |
| `cellpipe/survey.py` | what the scans are and what looks unusual: file metadata, folder names, layout, checks |
| `cellpipe/brightness.py` | suggests the brightness range for scans without red |
| `cellpipe/zstack.py` | z-stack sums |
| `cellpipe/old_thumbs.py` | moves the small copies in results from before 1.6 into the cache, once per results folder; to be removed in a later release |
| `cellpipe/particles_py.py` | Python port of Fiji's threshold and Analyze Particles |
| `cellpipe/particles_ij.py` | the same through real Fiji (pyimagej) |
| `cellpipe/plots.py` | the plots (matplotlib) |
| `cellpipe/methods.py` | the methods text on step 4 |
| `cellpipe/learn.py` | learns how the person on this Mac sets brightness and contrast, and suggests it (`learned_brightness.json`) |
| `start.py` | starts the app and installs updates (`Start.command` and `Start.bat` run it) |
| `cellpipe/launcher.py` | makes the app in `/Applications` on a Mac (`~/Applications` on a standard account) (Info.plist, icon `web/AppIcon.icns`, a script that runs `start.py`); not in a `git clone` |
| `cellpipe/report.py` | the text for *Report a problem* |
| `cellpipe/updates.py` | looks for a new release and downloads it |
| `release.py` | makes a release (only in a `git clone`) |
| `.github/`, `.githooks/` | GitHub's tests and its publishing of a release; the tests before a commit and a push |
| `docs/reviews/` | the review of each release, which `release.py --publish` asks for |
| `tests/` | automated tests |
| `compare_engines.py` | checks that both engines agree |
| `preview_orientation.py` | older orientation contact sheet (the app's step 2 replaces it) |

### Tests

```
uv sync --group dev
git config core.hooksPath .githooks         # once per clone: tests before each push
.venv/bin/python tests/run.py quick
.venv/bin/python tests/run.py change web/app.js app.py
.venv/bin/python tests/run.py ci
.venv/bin/python tests/run.py release
```

*quick* (about 15 seconds) for a fast look, *change* with the changed files (up to about 80 seconds) once a large change is done,
*ci* what GitHub runs, and *release* before a release: for a minor or major everything, also the long end-to-end tests in
`tests/test_workflow.py` (marked `release`) and the pages in Safari's engine; for a patch only the tests of what changed
since the last release; always a new install and update (see [docs/RELEASES.md](docs/RELEASES.md)). Which file needs which tests is in the table at
the top of `tests/run.py`. `uv run --group dev pytest` runs all tests but the release ones one after the other (`--release` adds them).

With the hooks on, a commit runs only the test files it stages and a push runs *change* for what is pushed.
`git commit --no-verify` or `git push --no-verify` skips them once. GitHub runs *ci* on every push to main and every pull request,
on an Apple Silicon and an Intel Mac (`.github/workflows/ci.yml`).


They cover the checks on step 1, scans without red, orientation and retakes, counting, z-stack sums, processing and saving, recognising scans, plots, the plot over days, results-only mode and
the methods text. They run on copies in a temporary folder, never on your results. Tests that need real scans use
`sample_image/`, which isn't in the repository, and are skipped without it. The tests are only in a `git clone`, not in
the ZIP download, which leaves out what the app doesn't need to run (see `.gitattributes`).

Making a release: [docs/RELEASES.md](docs/RELEASES.md).

## How it works

- **Data layout** (e.g. `JZ2_017`): one folder per sample and position, `<condition letter><sample>_P<position>`
  (`A3_P1` = condition A, sample 3, position 1). Each folder has 2 cuts × 4 scans (top/bottom/left/right of the cut)
  = 8 `Captured*.nd2`, plus `ND Acquisition*.nd2` z-stacks. `JZ2_019` is the other layout: `FI_D3_r1`, about 5 places in a row.
- **Orientation**: captures are grouped into cuts by stage position (k-means, 4 scans per cut). The direction
  from each cut's center to a scan gives the rotation (multiples of 90°) that puts the center on the left
  and the outer wall on the right. Check it in the app's step 2.
- **Retakes and layout checks** (`cellpipe/core.py`): captures closer than half an image's width are the same spot; the
  newest is used and the older ones get `use=False`. Each folder is then checked: a multiple of 4 spots, exactly
  4 scans per cut, one scan per side, each scan within 30° of a side, similar distances to the cut center.
  If there is a problem, the app looks for complete cuts first: 4 scans on the 4 sides of one center, taken one after
  the other. That is used if it puts more scans in complete cuts, so overlapping cuts aren't taken for retakes and one
  scan far away doesn't disturb the rest.
  Problems are shown in the app, written to `warnings.txt`, and marked in the `layout_flags` column.
- **Brightness/contrast**: fixed display ranges (default green 500–3600, red 1000–3100 of 4095). They set the saved images and, by default, the threshold too: it is picked on the image as displayed, like the old Fiji macro. Changeable per experiment on step 1 (*Brightness*).
- **Z-stack sums** (`cellpipe/zstack.py`): the standard range is the one of the lab's hand-made A2_P1
  `SUM_ND Acquisition.png` (green 12982–111962, red 18921–64569 for 60 slices), scaled to the number of slices and
  adjustable per stack on step 3 (scans without red: the experiment's own range, scaled). The sums are calculated in Python and are
  the same as Fiji's *Z Project, Sum Slices*: checked with ImageJ 1.54p on a 60- and a 235-slice stack, no pixel differed. Brightfield is scaled by its own median, and its sliders work in greys of that picture. A stack more than 0.6 mm from every capture
  isn't turned, and step 3 says so.
- **Image quality**: flags a channel with no signal above the display range (nothing is counted then), a channel with more than 0.5% saturated pixels, a channel with no particles, and a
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
  area as % of each band, from `area_profile.csv`. *Plots by* chooses how the lines are grouped: *Live/dead* (live lines of
  every condition in one plot, dead in another; the standard), *Condition* (one plot per condition with its live and dead
  lines, all on the same y axis), or *All* (everything in one plot). Each condition keeps its live and dead colors in every grouping; where live
  and dead share a plot, dead is a dashed line with triangles (days of one condition in one plot also differ by marker). Saved files follow the choice, and *Each panel as its own file too* saves
  one file per condition with *Plots by: Condition*.
  *Lines for* is the choice of *Bars for* on Conditions compared: one line per *Condition* (the standard; its samples
  averaged, or its scan folders with *Average over*), per *Position* of a condition (`P1` of A: the mean of A's samples at
  P1), or per *Sample* (`A3`: the mean of its positions). The lines of one condition share its colors and differ by line
  style and marker; with a position or a sample, *Plots by* gives one plot per position or sample, and *Average over* is
  off (each line is already a mean of scan folders). Saved names and files say the choice (`..._per_sample_per_group`).
  *Lines* (folded under one row) sets the look: line style and markers of live and of dead, line width, marker size,
  the spread around each mean (band, error bars or none) and whether it is SD or SEM (SD divided by the square root of
  n, the number of samples, folders or positions in the line). The note under the figure says what each line and the
  spread are. The standard look is the one above. The legend can also be off.
- **Position and size** puts every colony at its place across the image (x) against its area. With *Panels: All
  folders*, *Panel for* (the same choice) gives one panel per condition (the standard), per position of a condition (all
  its samples' captures), or per sample (all its positions). With *One folder* the panels are that folder's captures, so
  *Panel for* is off. Colonies keep their condition's colors.
- **Over the days** (when the folder names have at least two days): one line per condition through the mean of each day, one
  dot per sample, error bars SD between samples. Under *Lines*: line width, and error bars as SD or SEM; the line style and
  marker of each condition stay, as they tell the conditions apart. Days are drawn to scale. Samples aren't joined from day to day, because each day
  has its own samples. Folders with a day but no condition (`D0_r1`) from before a condition's first day are the shared start of its line.
  *Bars* draws the same numbers as bars side by side for each day. A sample is the mean or the median of its images; the bars,
  error bars and test always compare samples. With exactly two conditions, each day gets a p-value: Welch's t-test between their
  samples (at least two each), not corrected for testing several days.
- **On the plots page** you can point at a dot, bar or line point to see its numbers; clicking a dot opens that
  folder on step 3. *What's in the plots* turns conditions and single folders on or off, renames conditions for the
  figures (A → Control) and sets their order. To leave out one capture, open it on step 3 and choose *Leave this
  capture out of the plots*, with a reason if you like. *Labels and title* lists each label by where it sits (Y axis of
  each panel, X axis) next to its standard text: type your own text to change it in every plot that has it, or give
  the current plot a title. *Colors* sets the live and dead color of each condition. *Axes, legend, size and text* sets the y axis (start at 0, fit, a fixed range
  or log), where the legend goes (in a row on top, or in a column on the side; the panels keep their size; off for the line plots), the panel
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
