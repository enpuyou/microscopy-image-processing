# Input data

This page describes how scan folders should be named and laid out, how scans without a red channel are handled, and what the survey on step 1 checks before anything is processed.

- [Folder names](#folder-names)
- [Files in a folder](#files-in-a-folder)
- [Layouts, cuts and retakes](#layouts-cuts-and-retakes)
- [Channels](#channels)
- [Scans without red](#scans-without-red)
- [What step 1 checks](#what-step-1-checks)

For how the scans are then processed, see [method.md](method.md); for the app's steps, see [guide.md](guide.md).

## Folder names

An experiment is a folder holding one subfolder per sample, or per sample and position. The app reads two naming schemes:

- `<condition letter><sample number>_P<position>`, for example `A3_P1` for condition A, sample 3, position 1.
- Parts separated by underscores, for example `FI_D3_r1` for condition FI, day 3, replicate 1, or `D0_r1` for a folder with no condition. A number directly after a name is read as the sample, so `WT3` is condition WT, sample 3. A number that appears in every folder name, such as the experiment's own number, is not taken for a sample, and `P1` or `pos1` on its own is read as a position.

If one part of the names is read wrongly, it can be corrected once on step 1 and the correction then applies to every folder. For names that remain ambiguous, the *Change* button beside them opens a table listing the condition, sample, day and position of each folder, filled in from the names. Values typed into this table take precedence over the names and are stored with the results. They change only how the plots group the folders, so nothing has to be processed again. Folders that share a condition, day and sample are treated as positions on one sample and are averaged.

The plots group the folders by these names. Days are kept apart as groups of their own (for example `FI day 3`) and have a dedicated plot, *Over the days* (see [plots.md](plots.md)).

## Files in a folder

Within each folder, every `.nd2` file that holds a single image is treated as a scan, whatever its name. Files with more than one slice are z-stacks, again regardless of name. Each z-stack is summed into one image and rotated to match the capture taken at the same spot, or according to the side of the cut it lies on; *Turn* on step 3 corrects the rotation if needed. Z-stack sums are for inspection and are never counted. All other files are ignored. Folders processed by an earlier version show *Add up z-stacks* on step 1, and their counts and checks are left as they were.

If the scan folders sit deeper than the folder that was chosen, the app opens the folder that contains them. If they are spread over several places, it lists these and can open all of them together; folders found further down are then named after the path to them, for example `EZ_D50_P1`.

## Layouts, cuts and retakes

The app recognises two layouts from the stage positions stored in the files. Step 1 shows which one it found, and the choice can be changed there.

- **Four scans around each tube cut.** Each cut of the tube is scanned four times, once per side, and every scan is rotated so that the tube center lies on the left.
- **Separate spots.** Scans of separate places on a sample are not rotated.

In both layouts, two scans whose centers are closer than half the width of an image (0.9 mm at 10x, 0.4 mm at 20x) are treated as a retake of the same spot, and the newer one is used. When two cuts lie so close together that their scans overlap, for instance because a piece floated during mounting, they are told apart by their shape and by the order in which the scans were taken. If one cut lies directly on top of another, step 1 asks whether it is the same cut scanned twice, in which case one should be left out. Anything that does not fit these rules is flagged on steps 1 and 2 rather than guessed.

Single scans can be corrected on step 2 with *Turn* (in steps of 90°), *Don't use*, *Use it as well* for a retake, *Use it* for a scan that belongs to no cut, and *Undo*. Each correction is stored with the results for that exact file and is applied every time the folder is processed.

## Channels

The scans are expected to have three channels: FITC (green, a counterstain for all bacteria), TRITC (red, dead cells) and TD (brightfield). Scans without the red channel are processed as well, as described in the next section.

## Scans without red

Without a red channel there is no live and dead classification, so the app reports the stained area as a percentage of the image, together with the colonies.

On step 1 the app suggests one brightness range for the whole experiment and shows its effect on four images: the dimmest, a typical one, the brightest, and the one with the most background. The suggestion can be accepted as is or edited first, and the chosen range is then used for every image. Clicking one of the four images shows it at full size while the numbers are changed; scrolling over it zooms and dragging moves it.

The suggestion (`cellpipe/brightness.py`) places black just above the background of 90% of the images, where the background of an image is the 99.9th percentile of its darker half. Which pixels count as stained is decided in the same way as for scans with red (see [Thresholding and particle analysis](method.md#thresholding-and-particle-analysis)).

Particles smaller than 10 pixels are left out by default, and this limit can be changed in the same place. The dim edge of a colony tends to break up into small specks, which would otherwise inflate the number of colonies several-fold; in experiment JZ2_019, leaving them out lowered the stained area by 5 to 17%.

A common brightness range does not make images taken at different detector gains comparable. Step 1 therefore shows the gain of each group, and the methods text states the range that was used.

## What step 1 checks

Step 1 summarises the scans (folders, layout, channels, objective, laser power, detector gain and acquisition dates) and lists anything that looks unusual, with one row per kind of finding. The survey (`cellpipe/survey.py`) reads only the metadata that the microscope stored in the files and compares the files with each other using fixed rules. What counts as usual is derived from the experiment itself: the number of places, z-stacks or slices found in at least 60% of its folders.

| Finding | Reported when |
|---|---|
| Names | A file is not named like the others, in which case the number it probably should have is given, based on when it was taken; or a condition is written in two ways, such as `FI` and `fi`. |
| Missing or extra | A folder has a different number of places or z-stacks than most folders, or a replicate or position has no folder. |
| Time | An image was taken after images with higher numbers, a folder was scanned on several days, or two files are the same scan. |
| Settings | The objective, pixel size, zoom, averaging or channels differ from the rest of the experiment. An image that differs in several of these is listed once. |
| Laser and gain | Laser power or detector gain is more than 1.5 times above or below the experiment's median. Smaller differences are expected, and the strips under each group show the gain. |
| Files | A file is damaged; a z-stack has a different number of slices or lies more than 0.6 mm from every image; or an image without a cut in its own folder is the missing side of a cut in another folder, which suggests it was saved in the wrong folder. |

The survey never changes anything by itself. Each finding can be marked *It's fine* or, when it concerns a single file, resolved with *Leave this scan out*, which leaves the file where it is and can be reversed with *Use it again*. A finding marked as fine stays that way until what was found changes. These decisions are stored in `cellpipe_settings.json` alongside the results (see [output.md](output.md)).

Back to the [README](../README.md).
