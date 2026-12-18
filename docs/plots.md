# Plots

This page explains what the plots of Microscopy Image Processing measure, how replicates are formed, and which options change their appearance and content.

- [Replicates](#replicates)
- [Live and dead area](#live-and-dead-area)
- [Colony counts](#colony-counts)
- [Conditions compared](#conditions-compared)
- [Center to outer](#center-to-outer)
- [Position and size](#position-and-size)
- [Over the days](#over-the-days)
- [Plot options](#plot-options)
- [Saving plots](#saving-plots)
- [Style and colours](#style-and-colours)

The plots are made on step 4 of the app from saved results only (see [output.md](output.md#the-work-folder-and-saving)). How the scans are thresholded and counted is described in [method.md](method.md), and the general workflow in [guide.md](guide.md).

## Replicates

By default a replicate is a **sample**: the app averages a sample's captures over all its positions, so that A3_P1, A3_P2 and A3_P3 contribute a single dot. Positions of the same sample are not independent, and treating them as separate replicates would overstate the number of observations. The alternative, **scan folder**, gives one dot per folder and reproduces what the earlier analysis notebook did. Error bars show the standard deviation between replicates.

## Live and dead area

Live and dead area is the main measure. The stain is BactoView, in which the green channel is a counterstain for all bacteria and the red channel marks dead ones. After both channels are thresholded, each pixel receives a single label. A pixel above the red threshold is **dead**, whether or not it is also green, and a pixel above the green threshold with no red is **live**. For each capture the app reports the live and dead area as a percentage of the image, together with the **dead share**, defined as dead / (live + dead).

Area is used in preference to counts because a single colony can be partly live and partly dead.

The earlier notebook's composite colour count (`count_rgy_pixel`) is kept in `summary.csv` as the `composite_*` columns for comparison only. It labels each pixel by its colour in the composite image, so dead regions that are also brightly green are read as live.

## Colony counts

The number of colonies is the number of separate spots in each channel, as found by Analyze Particles. Because green stains all bacteria, the green colonies include the dead ones.

## Conditions compared

![Live and dead area for each condition, one dot per sample with SD error bars](images/plot-conditions.png)

This plot compares the conditions side by side, with one panel per measure. *Measure* switches between area and colony counts, and *Each dot is a* sets the replicate described [above](#replicates). *Bars for* chooses what each bar or group of dots represents: a condition, a position within a condition, or a sample. The same choice appears as *Lines for* on the Center to outer plot, where it is described in more detail. *Style* draws the replicates as dots or as bars, or, with *Live + dead*, as live and dead bars next to each other for each group in a single panel.

## Center to outer

![Live and dead area across 16 bands from the tube-center side to the outer side, one line per condition](images/plot-profile.png)

This plot divides every capture into 16 vertical bands, with the tube-center side on the left, and shows live and dead area as a percentage of each band. The values come from `area_profile.csv`.

*Plots by* controls how the lines are grouped into plots:

- **Live/dead**, the standard, draws the live lines of every condition in one plot and the dead lines in another.
- **Condition** draws one plot per condition with its live and dead lines, all on the same y axis.
- **All** draws everything in a single plot.

Each condition keeps its live and dead colours in every grouping. Where live and dead appear in the same plot, dead is drawn as a dashed line with triangle markers, and when several days of one condition share a plot they are also distinguished by marker. Saved files follow the chosen grouping, and with *Plots by: Condition* the option *Each panel as its own file too* saves one file per condition as well.

*Lines for* chooses what each line represents, in the same way as *Bars for* on Conditions compared:

- **Condition**, the standard, gives one line per condition, averaging its samples, or its scan folders when *Average over* is set to scan folders.
- **Position** gives one line per position of a condition; `P1` of A is the mean of A's samples at P1.
- **Sample** gives one line per sample; `A3` is the mean of its positions.

The lines of one condition share its colours and are distinguished by line style and marker. With Position or Sample, *Plots by* gives one plot per position or sample, and *Average over* is disabled because each line is already a mean of scan folders. Saved names and files state the choice, for example `..._per_sample_per_group`.

The *Lines* section, folded under a single row, sets the appearance: the line style and markers for live and for dead, the line width, the marker size, and the spread shown around each mean, which can be a band, error bars or nothing, and either the SD or the SEM. The SEM is the SD divided by the square root of n, the number of samples, folders or positions in the line. The note under the figure states what each line and its spread represent. The standard appearance is the one described above, and the legend can be turned off.

## Position and size

![Each colony plotted by its position across the image against its area, one panel per condition](images/plot-scatter.png)

This plot places every colony at its horizontal position across the image (x) against its area. With *Panels: All folders*, *Panel for* offers the same choice as above: one panel per condition, the standard; one per position of a condition, combining all its samples' captures; or one per sample, combining all its positions. With *Panels: One folder*, the panels are that folder's captures and *Panel for* is disabled. Colonies are drawn in their condition's colours.

## Over the days

![Live and dead area of each condition over the days, one dot per sample, with Welch's t-test p-values](images/plot-days.png)

This plot is available when the folder names cover at least two days. It draws one line per condition through the mean of each day, with one dot per sample and error bars giving the SD between samples. Days are placed on the x axis to scale. Samples are not joined from one day to the next, because each day has its own samples. Folders that have a day but no condition, such as `D0_r1`, and that come before a condition's first day are used as the shared starting point of that condition's line.

Under *Lines*, the line width and the choice of SD or SEM for the error bars can be changed. The line style and marker of each condition are fixed, since they are what distinguishes the conditions.

*Bars* draws the same numbers as bars, side by side for each day. A sample's value is the mean or the median of its images, and the bars, error bars and test always compare samples.

With exactly two conditions, each day receives a p-value from Welch's t-test between the two conditions' samples, which requires at least two samples in each. The p-values are not corrected for testing several days.

## Plot options

Pointing at a dot, a bar or a point on a line shows its numbers, and clicking a dot opens that folder on step 3.

- **What's in the plots** turns conditions and individual folders on or off, renames conditions for the figures (for example A to Control) and sets their order. A single capture is left out by opening it on step 3 and choosing *Leave this capture out of the plots*, optionally with a reason.
- **Labels and title** lists each label by its place, such as the y axis of each panel or the x axis, next to its standard text. Text typed there replaces the label in every plot that has it, and a title can be given to the current plot.
- **Colors** sets the live and dead colour of each condition.
- **Axes, legend, size and text** sets the y axis (starting at 0, fitted to the data, a fixed range, or logarithmic), the position of the legend (in a row above the panels or in a column at the side, with the panels keeping their size; the legend can be turned off for the line plots), the panel size and the text size.

These options change only the plots, never the results. They are stored in `cellpipe_figure.json` in the results folder. Saved plots list what was left out, both in the note under the figure and in `<name> - left out.csv`.

## Saving plots

Each plot is saved under a name, which starts from what the plot shows (for example *Conditions - area - dots*) or from its title, in the formats ticked next to it. The files are `<name>.png`, `<name> - Live area.png` and similar for single panels, and `<name>.csv` with the plotted numbers. Saving under a name that is already taken replaces that plot.

Next to the save button the page shows whether the plot on screen has been saved, or whether it has changed since, because of new data, names, labels or axes. *Saved plots* at the bottom of the page lists every saved plot with a preview. *Open* restores its settings, and *Delete* moves its files to the Trash, or the Recycle Bin on Windows. What each plot consists of, its options, names and data, is kept in `plots/.cellpipe/`.

## Style and colours

The style follows the lab's `research_publication.mplstyle`: a full black frame, no grid, black ticks pointing outwards on the left and bottom axes, outlined bars, and black capped error bars. Panels are 4.6 × 4.8 inches.

Live is drawn in olive and dead in rose, with one shade per condition:

| Condition | Live | Dead |
|---|---|---|
| A (dark) | `#545A1F` | `#A83A55` |
| B (light) | `#BCC282` | `#ECB0BC` |
| Third | `#888E50` | `#CA7588` |
| Fourth | `#DFE2C0` | `#F6D8DE` |

The colours of each condition can be changed under *Colors* in the plot options.
