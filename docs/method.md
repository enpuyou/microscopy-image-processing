# Method

This page describes how the app turns Nikon confocal scans into colony counts and live and dead areas, how the result was validated against Fiji, and where the method has known limits.

- [Overview](#overview)
- [Data layout](#data-layout)
- [Orientation](#orientation)
- [Retakes and layout checks](#retakes-and-layout-checks)
- [Display range](#display-range)
- [Thresholding and particle analysis](#thresholding-and-particle-analysis)
- [Live and dead classification](#live-and-dead-classification)
- [Image quality flags](#image-quality-flags)
- [Z-stack sums](#z-stack-sums)
- [Colonies in a z-stack](#colonies-in-a-z-stack)
- [Open questions](#open-questions)

Folder naming and the checks run before processing are described in [input.md](input.md), the files written in [output.md](output.md), and the figures in [plots.md](plots.md).

## Overview

The processing follows the pipeline that is commonly run by hand or with a Fiji macro. Each scan is rotated so that the tube center lies on the left, a fixed display range is applied, the channels are split, each channel is thresholded with ImageJ's Default method, and Analyze Particles measures the result. The thresholded green and red channels are then combined pixel by pixel into live and dead area.

![Processing steps: the raw green and red channels, the oriented composite, and the outlines of the counted particles](images/processing-steps.png)

## Data layout

In the reference experiment JZ2_017 there is one folder per sample and position, named `<condition letter><sample>_P<position>`, so that `A3_P1` is condition A, sample 3, position 1. Each folder holds two tube cuts with four scans each, one above, below, left and right of the cut, giving eight `Captured*.nd2` images, together with `ND Acquisition*.nd2` z-stacks. The second layout the app supports is represented by JZ2_019, with folders such as `FI_D3_r1` that each hold about five separate places scanned in a row. The naming rules in full are given in [input.md](input.md#folder-names).

## Orientation

Captures are grouped into cuts by their stage positions using k-means clustering, with four scans per cut. The direction from each cut's center to a scan determines the rotation, in multiples of 90°, that places the tube center on the left of the image and the outer wall on the right. The result can be checked, and corrected for single scans, on step 2 of the app. Scans of separate spots are not rotated.

![A tube cut with its four scans and the rotation that places the tube center on the left of each](images/orientation.png)

## Retakes and layout checks

Captures closer to each other than half the width of an image are taken to be the same spot. The newest capture is used and the older ones are marked `use=False`. Each folder is then checked against the expected layout: the number of spots must be a multiple of four, each cut must have exactly four scans with one on each side, each scan must lie within 30° of a side, and the scans must be at similar distances from the cut's center.

If a folder fails these checks, the app first looks for complete cuts, meaning four scans on the four sides of one center that were taken one after the other. This grouping is used whenever it places more scans into complete cuts than the clustering does, so that overlapping cuts are not mistaken for retakes and a single distant scan does not disturb the rest. The logic is in `cellpipe/core.py`. Any remaining problems are shown in the app, written to `warnings.txt`, and recorded in the `layout_flags` column of the results.

## Display range

A fixed display range is applied to each 12-bit channel (0–4095) before thresholding. The defaults are 500–3600 for green and 1000–3100 for red. The range determines the saved images and, by default, the threshold as well, since the threshold is computed on the image as displayed, as in the lab's earlier Fiji macro. The range can be changed for a whole experiment under *Brightness and counting* on step 1, where each channel has three values: black, full, and the level between them at which counting starts.

Brightness and contrast can also be adjusted for a single image on step 3, and the counting level follows the adjustment. With a set level, it stays at the same fraction of that image's range; with Fiji's method, the threshold is computed again on the image as now displayed. *Reset* returns the image to the values set on step 1.

## Thresholding and particle analysis

Each channel is thresholded with `setAutoThreshold("Default dark")`, converted to a mask, and measured with Analyze Particles. This is done on the 8-bit image produced by the display range, as the earlier Fiji macro did; the option `--threshold-on raw` thresholds the raw 12-bit channel instead. Particles are traced as 8-connected regions, and by default every particle is kept regardless of size, as in the original script.

Two counting rules are available:

- **Fiji's method** is the standard. The Default threshold is chosen separately for each image, on the image as displayed. In JZ2_017 it fell mostly between 29 and 38% of full scale for green and between 16 and 46% for red, which means the same intensity can count in one image and not in the next.
- **A set level** applies the same fraction of full scale to every image. It starts at 20%, and a level of 0 counts every pixel above black. The level is set by dragging on the bar or typing a number, and it should be chosen by inspecting the images rather than the plots.

In the *Counted* view, white marks live (or stained) pixels, magenta marks dead pixels, and grey-blue marks signal that is visible in the image but falls below the counting level.

Any change to these settings requires the folders to be processed again. Areas counted with different rules are not comparable; the plots point this out when the folders in them differ, and the methods text states which rule was used. Colonies in z-stacks are always found with Fiji's method.

Two engines implement the same analysis:

- `imagej` runs ImageJ 1.54p headless through pyimagej.
- `python` is a port of the same ImageJ code, covering the threshold, the Wand outline, the traced perimeter and the ellipse fit.

On the sample data the two engines agree exactly: all 8790 of 8790 particles in folder A2_P1 match. `compare_engines.py` shows how to repeat the comparison. Developers can find more in [development.md](development.md).

## Live and dead classification

The stain is BactoView, in which green is a counterstain for all bacteria and red marks dead cells. Each pixel receives one label from the two thresholded channels. A pixel above the red threshold is **dead**, whether or not it is also green, and a pixel above the green threshold with no red is **live**. For each capture the app reports the live and dead area as a percentage of the image, and the **dead share**, defined as dead / (live + dead). Because a colony can be partly live and partly dead, the main measure is area rather than colony counts.

![Green and red channels of one capture, and the pixels classified as live and dead](images/live-dead.png)

Scans without a red channel have no live and dead classification; for these the app reports the stained area and the colonies, as described in [input.md](input.md#scans-without-red).

## Image quality flags

Each capture is checked for four problems: a channel with no signal above the display range, in which case nothing is counted; a channel in which more than 0.5% of the pixels are saturated; a channel with no particles; and a brightfield image less than half as sharp as the folder's median, where sharpness is measured as the variance of the Laplacian.

## Z-stack sums

Z-stacks are summed into one image each (`cellpipe/zstack.py`). The standard display range for the sums is taken from the lab's hand-made `SUM_ND Acquisition.png` of A2_P1, which used 12982–111962 for green and 18921–64569 for red over 60 slices. It is scaled to the number of slices in each stack and can be adjusted per stack on step 3. For scans without red, the experiment's own range is used, scaled in the same way. Brightfield is scaled by its own median, and its sliders work in grey levels of that image.

The sums are computed in Python and are identical to Fiji's *Z Project* with *Sum Slices*: compared with ImageJ 1.54p on a 60-slice and a 235-slice stack, no pixel differed. A stack that lies more than 0.6 mm from every capture is not rotated, and step 3 says so. The sums are for inspection and do not enter the counts.

## Colonies in a z-stack

In a single image or a sum, colonies lying above one another merge into one, and a dead core can be missed. *Find colonies* therefore follows colonies through the slices of a stack. It takes about 10 seconds per stack and can be run for all folders with one click.

A pixel is considered stained when it is brighter than a fraction of the brightest signal in its neighbourhood. This fraction, *Edge at*, is 33% by default, so that dim, deep colonies end at the same relative intensity as bright ones. Stained regions that overlap from one slice to the next form one colony, and a dead or dark core belongs to the colony around it. The dead part of a colony is the part where red exceeds the red threshold of the single image taken at the same spot.

Objects smaller than 18 µm across are left out, as are single cells and gel that glows. Two kinds of colony are reported but kept: colonies cut off by the first or last slice or by the edge of the image, whose true size is unknown and which are therefore excluded from the typical values, and elongated colonies, which are often stain caught in a fold or along the edge of the gel.

The outlines should be checked before the numbers are used. Touching colonies are found as one, a dim colony next to a much brighter one can come out too small, and because resolution is poorer in depth than in the plane, colonies appear taller than they are. The rule was tuned by eye on JZ2_017 and JZ2_019 and has not been validated against colonies marked by hand. The same *Edge at* value should be used for everything that is compared. Finding colonies in z-stacks does not change the counts of the single images.

## Open questions

The threshold and the minimum particle size are the choices that most affect the counts. Measurements on A2_P1 and A3_P1 (14 December 2026) give the background for two possible additions:

- Thresholding the full 16-bit image, as `setAutoThreshold("Default dark 16")` does in Fiji, gives thresholds 0–6% lower than the current 8-bit ones and 0–10% more particles, mostly tiny specks. It could be offered as an option next to the 8-bit threshold.
- Single-pixel particles make up a large share of the count: about 55% of green particles in A3_P1 and 25–30% in A2_P1. At 1.7 µm per pixel it is unclear whether these are single bacteria or noise. A comparison of counts at minimum sizes of 0, 2, 5 and 10 pixels would allow the cutoff to be chosen from the data.
- The Default threshold varies from image to image, for green from 899 to 1076 within one folder. When counts must be strictly comparable between images, a set level (described above) is the alternative.
- Total area and pixel counts are more stable than particle counts, which is one reason area is the main measure.

Back to the [README](../README.md).
