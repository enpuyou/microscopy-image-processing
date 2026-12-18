# Output files

This page describes the files that Microscopy Image Processing writes for each scan folder and for the experiment as a whole, and how they are saved.

- [The work folder and saving](#the-work-folder-and-saving)
- [Files in each scan folder](#files-in-each-scan-folder)
- [Columns of summary.csv](#columns-of-summarycsv)
- [Files in the results folder](#files-in-the-results-folder)
- [The thumbnail cache](#the-thumbnail-cache)
- [File names before version 1.6](#file-names-before-version-16)

See [input.md](input.md) for the scans these files are made from, [method.md](method.md) for how the counts and areas are calculated, and [plots.md](plots.md) for the figures. The overview is in [../README.md](../README.md).

## The work folder and saving

Processing a scan folder writes its results to a hidden work folder, `<results>/.cellpipe_work/<folder>/`. Steps 2 and 3 of the app show these results and apply any adjustments to them there, and the plots do not use them until they are saved. Saving on step 4 copies them into `<results>/<folder>/`.

The first save writes every file. Later saves write only the files that have changed, so the others keep their content and their modification dates. The new version of a folder is assembled next to the saved one, checked, and only then swapped in, which means that a save that fails part way leaves the previously saved version intact. Adjusting a folder that has already been saved starts a new hidden copy in the work folder.

Brightness and contrast set for individual captures are stored in `<results>/cellpipe_adjustments.json` and applied again whenever the folder is processed again. Because the threshold is chosen on the displayed image, an adjustment changes that capture's counts and areas as well as its pictures. For this reason `summary.csv` records the display range used for every capture (see [the display columns](#columns-of-summarycsv)).

## Files in each scan folder

Every saved scan folder has its own complete set of files in `<results>/<folder>/`. Here `<name>` is the name of a capture and `<stack>` the name of a z-stack.

| Path | Contents |
|---|---|
| `summary.csv` | One row per capture with its placement, counts, areas, thresholds and quality measures. The columns are listed [below](#columns-of-summarycsv). |
| `area_profile.csv` | Live and dead pixels in 16 vertical bands per capture, from the center side on the left to the outer side on the right. Scans without a red channel have `stained_px` in place of the live and dead columns. |
| `particles/<name>_green.csv`, `particles/<name>_red.csv` | One row per particle with Area, X, Y, Circ., AR, Round and Solidity in pixel units, matching Fiji's Results table. |
| `images/<name>_composite.png` | The green and red channels together, oriented, at a fixed brightness and contrast. |
| `images/<name>_green.png`, `images/<name>_red.png` | The green channel (FITC, live) and the red channel (TRITC, dead) on their own. |
| `images/<name>_brightfield.png` | The brightfield image, oriented. |
| `images/<name>_outlines.png` | Green and red together with the counted particles outlined, white for the green channel and magenta for the red. |
| `images/SUM_<stack>_composite.png` | The sum of all slices of a z-stack, equivalent to Fiji's *Sum Slices*, showing green and red. |
| `images/SUM_<stack>_composite_brightfield.png` | The same sum drawn over the brightfield image. |
| `images/SUM_<stack>_green.png`, `images/SUM_<stack>_red.png` | Each channel of the sum on its own, as for a capture. The red file exists only if red was recorded. These files were added in 1.6.1; sums made earlier gain them when they are adjusted, turned or processed again. |
| `colonies/SUM_<stack>.csv` | Written after *Find colonies*: one row per colony giving its position, depth, size across, volume, dead share, whether the colony lies completely within the stack, and `length_to_width`. |
| `colonies/SUM_<stack>.jpg`, `colonies/SUM_<stack>.json` | Every colony seen from above and from the side, eight per row in the order of the table, and the outlines the app draws over them. |
| `raw_oriented/<name>.tif` | The oriented raw 16-bit channels, for reopening in Fiji. |
| `raw_oriented/SUM_<stack>.tif` | The rotated z-stack sums as 32-bit images, since a sum can exceed the 16-bit range. |
| `warnings.txt` | Layout and image quality problems and retakes. The file is empty when there are none. |
| `run_info.json` | The settings, software versions and input files used. It is written last, so a folder without it did not finish processing. |

For scans without a red channel, the folder has no `_red` files, and both `summary.csv` and `area_profile.csv` carry a single stained measure in place of the live, dead, red and composite columns.

## Columns of summary.csv

`summary.csv` has one row per capture. In the column names below, `green_*` and `red_*` stand for the same column repeated for each channel.

| Column | Meaning |
|---|---|
| `folder`, `file` | The scan folder and the capture's file name. |
| `use` | Whether the capture is used. It is False for an older capture replaced by a retake, and for a capture that belongs to no cut. |
| `cut` | The cut the capture was assigned to. |
| `rotation_ccw_deg` | The rotation applied to the capture, in degrees counterclockwise, which puts the side facing the section's center on the left. |
| `retake_of` | For a retake, the capture it replaces. |
| `set_by_hand` | Whether the orientation or use of the capture was corrected by hand on step 2. |
| `layout_flags` | Problems with the arrangement of captures in the folder, as listed in `warnings.txt`. |
| `qc_flags` | Image quality problems for the capture, such as a channel with no signal, saturation or a blurred brightfield. |
| `acquired` | The date and time the capture was taken. |
| `stage_x_um`, `stage_y_um`, `um_per_px` | The stage position in micrometres and the pixel size. |
| `width_px`, `height_px` | The size of the oriented image. |
| `green_display_lo`, `green_display_hi`, `red_display_lo`, `red_display_hi` | The display range used for the capture, which also determines the threshold. |
| `display_adjusted` | Whether the capture's display range differs from the experiment's standard range. |
| `green_count`, `red_count` | The number of particles counted in each channel. |
| `green_area_px`, `red_area_px` | The total area of those particles in pixels. |
| `green_threshold`, `red_threshold` | The threshold in raw intensity units. When the threshold is picked on the displayed image, `green_threshold_8bit` and `red_threshold_8bit` give it on the 8-bit scale as well. |
| `green_background_top`, `red_background_top` | The top of the background in each channel: the 99.9th percentile of the darker half of the image, measured by tiles so that cells do not contribute. |
| `green_n_1px`, `green_n_2_4px`, `green_n_5_9px`, `green_n_10px_plus` (and the same for red) | The number of particles of 1 pixel, 2 to 4 pixels, 5 to 9 pixels and 10 pixels or more. |
| `green_saturated_pct`, `red_saturated_pct` | The percentage of saturated pixels in each channel. |
| `green_background`, `red_background` | The median intensity of each channel. |
| `focus` | The sharpness of the brightfield image, measured as the variance of the Laplacian. |
| `live_px`, `dead_px`, `total_pixels` | The live and dead area in pixels, and the size of the image. A pixel above the red threshold is dead; a pixel above the green threshold without red is live. |
| `live_density_pct`, `dead_density_pct` | Live and dead area as a percentage of the image. |
| `dead_fraction_pct` | The dead share of the stained area, dead / (live + dead), in percent. |
| `composite_green_px`, `composite_red_px`, `composite_yellow_px`, `composite_live_pct`, `composite_dead_pct` | The colour count of the composite image used by the earlier notebook, kept only for comparison. |
| `stained_px`, `stained_density_pct` | For scans without a red channel only: the stained area in pixels and as a percentage of the image, replacing the live, dead, red and composite columns. |

How the live and dead areas and the counts are defined is explained in [method.md](method.md) and in [plots.md](plots.md#live-and-dead-area).

## Files in the results folder

The results folder itself, above the scan folders, holds the following files.

| Path | Contents |
|---|---|
| `experiment_summary.csv` | The `summary.csv` of every saved folder combined in one table. The `counted` and `smallest_px` columns record how each folder was counted. |
| `experiment_colonies.csv` | The colony tables of all z-stacks combined in the same way. |
| `cellpipe_settings.json` | The experiment's settings. |
| `cellpipe_checks.json` | Which steps have been reviewed for each folder. |
| `cellpipe_adjustments.json` | Brightness and contrast set for individual captures. |
| `cellpipe_figure.json` | Plot options such as names, order, left-out folders and captures, and labels (see [plots.md](plots.md#plot-options)). |
| `plots/` | The saved plots. |

## The thumbnail cache

The small copies of the pictures that let the pages load quickly are not stored in the results folder. The app keeps them in its own cache on each computer, in `~/Library/Caches/Microscopy Image Processing/thumbs/` on macOS and in `%LOCALAPPDATA%\Microscopy Image Processing\Cache\thumbs` on Windows, and makes each one the first time a page needs it. A cache under the app's earlier name, from before version 1.6.2, is moved to this location once.

When the app starts, it removes the copies for results that have not been opened in 60 days, and it removes the oldest copies whenever the cache grows beyond 1 GB.

Results saved by earlier versions may still contain an `images/thumbs/` folder. The first time version 1.6 or later opens such a results folder, it moves those copies into the cache, deletes any that are no longer of use, and removes the folder if nothing else remains in it. A results folder that is disconnected or read-only is tried again the next time, and one that has been handled is not checked again.

## File names before version 1.6

Versions before 1.6 named the image files by channel: `<name>.png` for green and red together, `_C1` for green, `_C2` for red and `_TD` for brightfield. For a z-stack, `SUM_<stack>.png` held green and red together and `SUM_<stack>_composite.png` the sum over brightfield.

The `file_names` entry in `run_info.json` records which scheme a folder uses; `"file_names": 2` means the names described on this page. The app reads both schemes. Adjusting a folder with the old names renames its files, and the next save gives the saved folder the new names and removes the old files.
