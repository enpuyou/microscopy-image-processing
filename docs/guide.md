# User guide

This guide describes how to work through an experiment in Microscopy Image Processing, from choosing the scan folder to
saving results, plots and a methods paragraph. Installation is covered in [install.md](install.md), and the overview of
the project is in the [README](../README.md).

**Contents**

- [Starting and stopping the app](#starting-and-stopping-the-app)
- [The five steps](#the-five-steps)
- [Navigation and progress marks](#navigation-and-progress-marks)
- [Reviewing images and z-stacks](#reviewing-images-and-z-stacks)
- [Keyboard shortcuts](#keyboard-shortcuts)
- [Settings and processing again](#settings-and-processing-again)
- [The results folder](#the-results-folder)
- [Plot options](#plot-options)
- [Brightness suggestions](#brightness-suggestions)
- [Methods text for a paper](#methods-text-for-a-paper)
- [Sharing results with a colleague](#sharing-results-with-a-colleague)

## Starting and stopping the app

On a Mac, open **Microscopy Image Processing** from Applications. On Windows, open it from the Start menu. The first
time, the app is started instead by double-clicking `Start.command` on a Mac or `Start.bat` on Windows, as described in
[install.md](install.md).

The app opens a page in the default browser at http://127.0.0.1:8765. If another program already uses that address,
it moves to 8766, 8767 and so on. Opening the app again while it is running simply opens the page again. The **Quit**
button at the top right stops it. When the app was started with `Start.command` or `Start.bat`, its terminal window
must stay open while the app is in use, because closing that window or pressing Ctrl+C stops the app as well.

## The five steps

The page leads through five steps, shown in a row at the top.

| Step | What happens there |
|---|---|
| **1 Choose folders** | Choose the experiment folder that holds the scan folders (for example `Experiment 1`, containing `A3_P1`, `A3_P2` and so on) and a separate, empty results folder. The top of the page states what to do next. Below it, the folders are laid out by condition and by day or sample, together with anything that looks unusual. Then press **Process all**. Folder naming and the checks made here are described in [input.md](input.md). |
| **2 Check positions** | For each section, the page shows where the scans were taken and how each one looks after turning. The side facing the section's center should be on the left in every image. Folders of separate places in which nothing looks odd can be marked as correct together. If such a folder has a stitched overview (`Large Image`), the overview is shown with a box where each scan was taken, and clicking a box or an image opens it on step 3. Z-stacks are listed below the scans, turned in the same way as the scan taken at the same spot; a z-stack that is turned wrongly can be corrected here. |
| **3 Check images and counts** | Each capture is shown large, with the counted colonies outlined. Buttons switch between layers: outlines, what is counted, composite, green, red, brightfield, and the image as scanned. The panel on the right gives live and dead area, colonies, thresholds and quality flags. **Brightness** and **Contrast** can be adjusted for green or red when a capture needs it, and the counts update when the slider is released. With suggestions turned on in Settings, and once the app has learned how the images are usually set, a *Suggested look* label appears in the corner of the image; see [Brightness suggestions](#brightness-suggestions). A z-stack shows its sum, with or without brightfield, and green and red alone, and has the same sliders for brightfield as well. |
| **4 Save the results** | Nothing is written to the results folder until it is saved here. **Save** writes each folder to the results folder and updates `experiment_summary.csv`. A folder that was saved before is updated with only the images that changed, and the rest stay as saved. Clicking a folder lists the images that changed since the last save and what changed (brightness, counts, turning, or being left out); a brightness change can be undone from there. Only the earlier saved version is replaced: files added to a saved folder by hand are kept, and a folder that holds scans, or one the app did not create, is never replaced. The saved files are described in [output.md](output.md). |
| **5 Plots** | Compare conditions, follow them over the days, show live and dead area from the center of a section outward, or show each colony's position and size. **Save…** asks for a name and the formats (PNG at 500 dpi, SVG and PDF, optionally with each panel as its own file) and writes them, with a CSV of the plotted numbers, to `<results>/plots/`. The list at the bottom shows every saved plot. The plot types are described in [plots.md](plots.md). |

How images are processed and what is counted as a colony is explained in [method.md](method.md).

## Navigation and progress marks

The bar at the top of the page has one mark per scan folder. A black mark means the folder is done, blue means it is
waiting to be looked at, orange means there is a problem or a flag, and grey means it has not been processed yet.

The row of steps hides after 3 seconds without use, although its colored lines remain visible. It returns when the page
is scrolled up a little or the pointer rests at the top edge or where the row was; keyboard shortcuts do not bring it
back.

A word with a dotted underline explains itself when the pointer rests on it, and pressing **?** lists all keyboard
shortcuts. An image the app has flagged carries an orange mark and its number on the right is orange; pointing at it
shows the reason.

The "I checked …" buttons only record that someone looked at a folder; they never change a result.

## Reviewing images and z-stacks

### Marks under each image

On step 3, every image of the folder has a mark under its name: a circle for each capture and a square for each
z-stack. A filled mark means the image has been looked at, a ringed mark shows the one open now, and a dashed mark
shows a retake that is not used. The ↑ and ↓ keys move through the images in this order, and clicking a mark opens
that image. An image counts as looked at after it has been on screen for a moment.

When processing again or a new brightness setting changes an image or its counts, that image loses its mark and the
folder is no longer marked as checked. Images that stayed the same keep their marks.

### Slices of a z-stack

A z-stack on step 3 shows its sum, or, with *Slices* chosen, one slice at a time. The *Depth* slider under the image,
or the [ and ] keys, move through the slices. Slices are read directly from the scans, so the drive holding the scans
must be connected; nothing is saved for them.

### Finding colonies in a z-stack

With *Slices* chosen, *Find colonies* traces the colonies of a z-stack through its slices and outlines them. Clicking a
colony, or stepping through them by size, shows it from above and from the side together with its size, depth and dead
share. How colonies are traced and what their numbers mean is described in [method.md](method.md).

## Keyboard shortcuts

Keys never act while the cursor is in a text field. Pressing **?** in the app shows the same list.

| Key | Where | Action |
|---|---|---|
| ← → | Any step | Previous or next folder |
| Enter | Any step | Mark the folder as checked and go to the next one |
| U or Backspace | Any step | Remove the folder's check |
| ↑ ↓ | Step 3 | Previous or next image |
| 1–7 | Step 3 | Switch layers |
| [ ] | Step 3, z-stack | Previous or next slice |
| Shift [ ] | Step 3, z-stack | Move 5 slices |
| C | Step 3, z-stack | Show or hide colony outlines |
| S | Step 3 | Show the suggested look; tap to switch it on and off, or hold to peek |
| Space, or a click | Step 3 | Show the image in a large view |
| + − | Step 3 | Zoom in or out |
| 0 | Step 3 | Reset the zoom |
| Esc | Step 3 | Close the large view |
| G, R, B | Step 3 | Choose the color whose sliders the keys change (B only for a z-stack with brightfield) |
| Shift ↑ ↓ | Step 3 | Brightness of the chosen color, in steps of 5 |
| Shift ← → | Step 3 | Contrast of the chosen color, in steps of 5 |
| Shift Option + arrows | Step 3 | Brightness or contrast in steps of 1 |
| Shift 0 | Step 3 | Reset the capture's brightness and contrast |
| L | Step 3 | Leave the capture out of the plots, or put it back |
| O | Step 5 | Hide or show the plot options |

On step 3, scrolling with two fingers over the image zooms in, and dragging moves the zoomed image.

For brightness and contrast, a small dot beside a color's sliders shows which color the keys are changing. Clicking a
slider, or showing a one-color layer, also chooses that color. Held keys repeat. The image changes at once, and the
counts are redone once the keys are released, just as after dragging a slider.

## Settings and processing again

The settings for the smallest particle size and the standard brightness and contrast are saved in the results folder,
so everyone who opens that results folder works with the same values. The engine should be left on **Python**. The
*Brightness suggestions* option on the same page belongs to the computer rather than to the results folder.

After a setting is changed, folders processed before show "Process again" on step 1, and steps 3 to 5 offer a button
for it. The folders then need checking and saving again.

When scans are added, removed, renamed or replaced, the open page notices within about 15 seconds, and the folders
concerned also show "Process again". *Process again* (or *Process some again*), beside the main button, reprocesses
any folders that are ticked, whether or not something changed.

## The results folder

Each experiment should have its own results folder. Everything the app knows about an experiment is kept there: what
has been processed, saved and checked, the settings, and the plot choices. Choosing an old results folder therefore
resumes work where it was left.

When a different scan folder is chosen and the results folder is left unchanged, the app switches to that scan
folder's own results folder. This is the one it used last time, as listed under *Past scans*, or otherwise a new folder
next to the scans and named after them, such as `Experiment_01_processed` beside `Experiment_01`. The new folder is created only
when there is something to save. Where nothing can be saved, for example on a read-only drive, the app uses
`Documents/Microscopy Image Processing results` and says so. If a folder named `Documents/THB Confocal Process results`
exists from before the app was renamed in version 1.6.2, that folder is used instead.

If a scan folder is paired with a results folder that already holds another experiment's results, a note on step 1
asks how to proceed: use a new folder, use the existing one anyway, or cancel. The question is asked because the two
experiments would be mixed and folders with the same names would be replaced. The results folder records its scan
folder in `cellpipe_source.json`.

*Past scans* on step 1 shows the last three experiments, and *All* shows the whole list with the open experiment
first, the current location of each, and a search field. Clicking an entry opens the scans together with their
results. *Remove* takes an entry off the list without deleting any files.

## Plot options

The options sit to the left of the plot in three groups. *This plot* sets what the plot shows, its axes, legend, size
and text, and is remembered separately for each kind of plot. *All plots* sets the colors, names, labels and what is
left out. *Saved* lists the saved plots. A wide plot is shown smaller to fit the page, and *Print size* shows it at its
printed size. *Hide options*, or the O key, gives the plot the full width of the page.

Plots with many panels are laid out in rows: up to four panels side by side, otherwise three or four to a row, and
fewer when the panels are wide. *Per row*, under *Axes and size*, sets the number per row. Plots of one figure that
share a y axis are scaled so that every one of them fits.

Pinching over a plot, or holding ⌘ while scrolling, zooms in around the pointer, and dragging moves the zoomed plot. A
double click or *Reset* shows the whole plot again. Ordinary scrolling scrolls the page, and pointing at or clicking a
dot works as usual. The plot types themselves are described in [plots.md](plots.md).

## Brightness suggestions

The app can learn how brightness and contrast are usually set on step 3, so that after a while images already look
the way the user wants without small manual adjustments. It never changes an image on its own.

### What it learns from

The app learns only from actions on step 3, and only from version 1.8.0 onward: releasing a
slider, pressing *Reset*, and captures that were looked at and left unchanged, which are counted when the folder is
marked as checked. Earlier adjustments and z-stacks are not used.

### What it learns

For each experiment (that is, each results folder) and each color, the app learns how far brightness and contrast are
moved from the standard, measured in slider steps. Two methods run side by side. The first is the average correction.
The second is a fit that also takes the image into account (how bright its background and its brightest pixels are,
and how much of it is above black), so that a dim image can receive a larger correction than a bright one. With few
adjustments, the fit gives the same answer as the average.

Earlier experiments help a new one get started, and they count for more the more alike they are: the same layout (
cuts or separate places), the same detector gain and laser power, and scans taken close in time. An experiment with a
different detector gain does not count at all.

### Turning it on

Suggestions are off by default and are turned on under Settings > Brightness suggestions. While they are off, the app
still learns quietly from how images are set, so that suggestions are ready as soon as they are turned on. Nothing is
suggested while the feature is off, and nothing leaves the computer.

### When a suggestion is made

For every capture, the app makes its guess when the capture is opened, before anything is changed. It then measures
how many slider steps the user's setting is from that guess, taking the larger of the brightness and contrast
differences, and how far the setting is from the standard. Only guesses based on at least 3 of the user's settings
count, including settings from a similar earlier experiment, because the first guesses say little.

The app starts suggesting when, over the last 6 such guesses (and at least 3), the median gap is within a threshold and
is at most half of the gap that leaving the standard would have produced, which itself must exceed 5 steps. As a
result, someone who keeps the standard, or who sets images without a consistent pattern, receives no suggestions.

Once on, suggestions stay on until the median gap rises above 1.5 times the threshold, the guesses are no closer than
the standard, or 3 guesses in a row are that far off, which indicates a change of mind. This prevents suggestions from
flickering on and off. Of the two methods, whichever has been closer makes the suggestion.

The threshold reflects the user's own precision. For each setting, the app finds the image that measures most nearly
the same and compares the two settings; the threshold is the median of these differences, kept between 5 steps and 15
steps. The lower bound of 5 steps corresponds to 2% of the brightness range, roughly the smallest change people notice.
A guess cannot be expected to be closer to the user than the user is to themselves. Someone who sets images
consistently receives suggestions after about 7 images. A guess equal to the standard is not shown. The rule was chosen
by simulation.

### Using a suggestion

A suggestion appears as a quiet *Suggested look* label in the top-left corner of the image. It lies over the image, so
nothing moves when it appears or disappears, and it is not shown once the sliders already match the suggestion.
Pressing **S**, or clicking the label, draws the image with the suggested setting in the same way as while a slider is
moved, and the sliders and their values show it in blue. Pressing **S** or clicking again, or pressing **Esc**, returns
to the current setting. Meanwhile a bar at the bottom of the image describes the suggestion, for example *Green
brightness +12, contrast +6*, with a **Use** button (or **Enter**).

**Use** works like moving the sliders: the counts are redone, the image loses its check mark, and step 4 lists it as
changed, with *Undo*. The label then reads *Suggested · Undo · Use for more captures…*. *Undo* returns the capture to
its previous setting, after which the suggestion is offered again. A small blue dot under a capture in the strip marks
each capture that took a suggestion. The first time a suggestion appears, a note explains all of this once and is
dismissed with *Got it*. The label is a proper button for keyboard and screen-reader users and announces the
suggestion and where it comes from.

A suggestion that is applied and left in place is not learned from, so suggestions never reinforce themselves. Moving
the sliders afterwards makes the setting the user's own choice again.

### Applying suggestions to more captures

*Use for more captures…* gives each capture its own suggestion in one operation. It can be applied to the rest of the
folder, to every capture in folders not yet checked (the default), or to the whole experiment, in which case checked
folders need checking again. Each option shows how many captures it covers and roughly how long redoing their counts
will take. Captures that were set by hand, or that already took a suggestion, are left unchanged. For captures that
were never opened, the app first makes its guess, just as opening them would.

The operation runs as a single job with its progress shown. It never runs while folders are being processed, and
processing waits for it to finish. Each capture is recorded as suggested, marked with the blue dot, and can be undone
on step 3 or, if the folder was saved before, on step 4.

### How suggestions are recorded

A range taken from a suggestion is saved in `run_info.json` under `adjusted`, with `"source": "suggested"`, the method
that produced the guess (`method` A for the average, B for the fit) and its numbers. The methods text states how many
images had their range set by hand and how many of those came from a suggestion.

### The settings page

Settings > Brightness suggestions turns the feature on or off. Off is the default, in which case no suggestions are
made but the app still learns. For the open experiment, the page also shows a short line per color describing how
close the guesses have been, even while the feature is off, for example "My guesses were within 5 steps of yours for
the last 8 images; leaving the standard would have been 12 steps off", or "Still learning: 3 adjustments so far".
*Forget what was learned* clears the learned data after asking for confirmation.

Everything learned is kept in a single file on the computer, `learned_brightness.json`, in the app folder next to
`app_config.json`. Updates of the app keep this file, and none of its contents leave the computer. Learning never runs
while folders are being processed.

## Methods text for a paper

On step 4, *Write methods text* produces a paragraph built from the settings and software versions recorded with the
saved folders. The parts in [brackets] must be filled in by hand because the results do not record them, such as the
stain used, and also the microscope for folders processed by version 1.1.0 or earlier. The text warns when folders were
recorded or processed with different settings, or when brightness and contrast were adjusted by hand.

## Sharing results with a colleague

To share an experiment, send the whole results folder. It holds the results, settings, checks, adjustments, plot
choices and saved plots.

- **With the scans.** The colleague chooses both folders on step 1 and finds everything as it was left. Scans are
  recognised by file name, size and acquisition time, so a download or zip archive that resets file dates does not
  count as a change. If the scans sit at a different path on the colleague's computer, they should choose "Use it
  anyway" when the app reports that the results belong to another scan folder.
- **Results only.** The colleague chooses only the results folder and leaves the scan folder empty. The app then shows
  the folders, images, counts, results and plots read-only. Processing, positions, brightness and contrast, checks and
  saving all require the scans.

Problems not covered here are listed in [troubleshooting.md](troubleshooting.md), and information for contributors is in
[development.md](development.md).
