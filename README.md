# Microscopy Image Processing

[![Latest release](https://img.shields.io/github/v/release/enpuyou/microscopy-image-processing)](https://github.com/enpuyou/microscopy-image-processing/releases/latest)
![Platforms: macOS and Windows](https://img.shields.io/badge/platform-macOS%20%7C%20Windows-lightgrey)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

Microscopy Image Processing is a local application for macOS and Windows that takes Nikon confocal scans (`.nd2`) of
stained bacterial colonies from raw files to counts, measurements and figures.

- **Experiment checks:** flags misnamed files, missing positions and inconsistent acquisition settings
- **Image review:** orientation and counts are checked image by image, with per-channel brightness and contrast
- **Quantification:** colony counts, live and dead area, and colonies followed through z-stacks
- **Figures:** comparisons across conditions, days and center-to-outer profiles, exported as PNG, SVG and PDF
- **Provenance:** every setting, adjustment and review decision is saved with the results

The image processing follows the pipeline that is commonly run by hand or with a Fiji macro. Each scan is rotated so the
tube center lies on the left, a fixed display range is applied, the channels are split, each channel is thresholded with
ImageJ's Default method, and Analyze Particles measures the result. The app reimplements these steps in Python and
applies the same settings to every image in an experiment. On the reference folder, this port reproduces ImageJ 1.54p
for all 8,790 particles. ImageJ itself can be selected as an alternative engine to check results on new data.

![Step 3 of the app: one capture with its counted colonies outlined, and its measurements alongside](docs/step3.png)

<sub>The images in this README and in `docs/` are synthetic and only illustrate the interface.</sub>

## Contents

- [Installation](#installation)
- [Workflow](#workflow)
- [Documentation](#documentation)
- [Method](#method)
- [Validation](#validation)
- [Input data](#input-data)
- [Output](#output)
- [Limitations](#limitations)
- [Development](#development)
- [License and acknowledgements](#license-and-acknowledgements)

## Installation

The app runs on macOS 13 or later with Apple silicon, macOS 14 or later on Intel, and Windows. It uses
[uv](https://docs.astral.sh/uv/) to install its own Python and libraries inside the app folder, so nothing else needs to
be installed. The first start downloads about 100 MB and takes a minute or two; later starts take a few seconds.

1. [Download the latest release](https://github.com/enpuyou/microscopy-image-processing/releases/latest/download/microscopy-image-processing.zip)
   and unzip it somewhere permanent, such as `Documents`.
2. Start it for the first time:
   - **macOS:** double-click `Start.command`. Because the file does not come from the App Store, macOS blocks it the
     first time; allow it under **System Settings › Privacy & Security › Open Anyway**. If uv is missing, the window
     offers to install it.
   - **Windows:** install uv from PowerShell, then double-click `Start.bat`.

     ```powershell
     powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
     ```
3. The app opens in the browser at <http://127.0.0.1:8765>. The first start also adds **Microscopy Image Processing**
   to the Applications folder on macOS and to the Start menu on Windows, and from then on the app opens from there.

New versions are announced at the top of the page and install with one click; the scans and results are not touched.
The same processing is available from the command line:

```bash
uv run process.py "/path/to/experiment" --out "/path/to/results"
```

Updating, uninstalling, the command-line options and the optional Fiji engine are covered in
[docs/install.md](docs/install.md).

## Workflow

The app guides an experiment through five steps. Nothing is written to the results folder until the results are saved
in step 4, and the original scans are only ever read.

| Step | Purpose |
|---|---|
| **1. Choose folders** | Select the experiment folder and an empty results folder. The app reads the scans' metadata, recognises conditions, days and positions from the folder names, lists anything unusual, and processes the experiment. |
| **2. Check positions** | Confirm that each scan was assigned to the right tube cut and turned so the tube center is on the left. Single scans can be turned, excluded or reinstated by hand. |
| **3. Check images and counts** | Inspect every capture with its counted colonies outlined, switch between channels and layers, and adjust brightness and contrast where a capture needs it. Counts update immediately. |
| **4. Save the results** | Write images, tables and a record of the settings to the results folder. Later saves rewrite only the images that changed. |
| **5. Plot** | Compare conditions, follow them over days, or show live and dead area from the tube center outward, and export the figures with the numbers behind them. |

![Example figure: live and dead area for two conditions, one dot per sample](docs/images/plot-conditions.png)

## Documentation

| Page | Contents |
|---|---|
| [User guide](docs/guide.md) | Every step in detail, keyboard shortcuts, brightness suggestions, sharing results |
| [Installation](docs/install.md) | Install, update and removal, command-line options, the Fiji engine |
| [Input data](docs/input.md) | Folder names and layouts, scans without a red channel, the checks in step 1 |
| [Method](docs/method.md) | Orientation, thresholding, particle analysis, live/dead classification, z-stacks |
| [Output files](docs/output.md) | Every file and column the app writes |
| [Plots](docs/plots.md) | What each plot shows, replicates and statistics, plot options |
| [Troubleshooting](docs/troubleshooting.md) | Common messages and what to do about them |
| [Development](docs/development.md) | Code layout and tests; releases are described in [docs/RELEASES.md](docs/RELEASES.md) |

## Method

```mermaid
flowchart LR
    A["Nikon .nd2 scans"] --> B["Survey<br/>names, layout, metadata"]
    B --> C["Orient<br/>tube center on the left"]
    C --> D["Display range<br/>brightness and contrast"]
    D --> E["Threshold<br/>ImageJ Default"]
    E --> F["Analyze Particles"]
    F --> G["Live and dead area"]
    G --> H["Review and save"]
    H --> I["Tables and figures"]
```

**Orientation.** Scans are grouped into tube cuts by their stage positions, four scans to a cut, one on each side. The
direction from a cut's center to each scan determines the rotation, in multiples of 90°, that places the tube center on
the left and the outer wall on the right. Scans taken closer together than half an image width are treated as retakes,
and the newest is used. Anything that does not fit the expected layout is flagged for review rather than guessed.

![Four scans around one tube cut, each rotated so the tube center ends up on the left](docs/images/orientation.png)

**Thresholding and counting.** Each channel is scaled to a fixed display range (by default 500–3600 for green and
1000–3100 for red, of 4095), converted to 8 bits, and thresholded with ImageJ's `Default dark` method, as the lab's
original Fiji macro did. Analyze Particles then measures each particle's area, position and shape. A fixed threshold
level can be used instead of the per-image Default method.

![Processing of one capture: raw channels, oriented composite, and counted particles outlined](docs/images/processing-steps.png)

**Live and dead area.** The stain marks all bacteria green and dead ones red. Each pixel above the red threshold counts
as dead, whether or not it is also green; a pixel above the green threshold without red counts as live. The main
measures are live and dead area as a percentage of the image, and the dead share, dead / (live + dead). Area is used
rather than colony counts because a single colony can be partly live and partly dead.

![The live/dead rule: green and red channels, and the resulting live and dead pixels](docs/images/live-dead.png)

**Z-stacks** are summed into one image per stack, identical to Fiji's *Z Project › Sum Slices*, and are used for
inspection rather than counting. The app can also trace colonies through the slices of a stack and report each colony's
size, depth and dead share.

The full description, including image-quality flags and scans without a red channel, is in [docs/method.md](docs/method.md).

## Validation

| Check | Data | Result |
|---|---|---|
| Python engine against ImageJ 1.54p (headless, via pyimagej) | one reference scan folder | 8,790 of 8,790 particles identical |
| Z-stack sums against Fiji's *Sum Slices* (ImageJ 1.54p) | a 60-slice and a 235-slice stack | no pixel differs |

`compare_engines.py` repeats the engine comparison on any scan folder. Running it requires the optional Fiji engine
described in [docs/install.md](docs/install.md).

## Input data

The app reads Nikon `.nd2` files: single captures, which are counted, and z-stacks, which are summed for inspection.
Channels are expected as FITC (green, all bacteria), TRITC (red, dead bacteria) and TD (brightfield); experiments
without a red channel are processed too and report stained area instead of live and dead area.

Each sample, or each sample and position, has its own folder inside the experiment folder, which is the folder chosen
in step 1. A typical experiment with two conditions, three samples each and two positions per sample looks like this:

```
Experiment_01/                     the experiment folder chosen in step 1
├── A1_P1/                         condition A, sample 1, position 1
│   ├── Captured.nd2               single captures: two tube cuts × four sides = 8 files
│   ├── Captured 1.nd2
│   ├── …
│   ├── Captured 7.nd2
│   └── ND Acquisition.nd2         z-stack, summed for inspection
├── A1_P2/                         condition A, sample 1, position 2
├── A2_P1/
├── …
├── B3_P1/                         condition B, sample 3, position 1
└── B3_P2/
```

Experiments that run over several days can name their folders by condition, day and replicate instead:

```
Experiment_02/
├── D0_r1/                         day 0, replicate 1, before conditions split
├── FI_D3_r1/                      condition FI, day 3, replicate 1
├── FI_D3_r2/
├── …
└── WT_D7_r3/                      condition WT, day 7, replicate 3
```

File names inside a folder do not matter: every `.nd2` file with a single image is a capture, and every one with
several slices is a z-stack. Folder names that cannot be read automatically can be assigned by hand in step 1. Two
layouts are supported: four scans around each tube cut, which are rotated, and separate spots on a sample, which are
not.

Naming rules, layouts and the checks run in step 1 are described in [docs/input.md](docs/input.md).

## Output

Each saved scan folder receives a complete, self-contained set of results:

```
results/
├── experiment_summary.csv         all saved folders in one table
├── A3_P1/
│   ├── summary.csv                one row per capture: counts, areas, thresholds, quality flags
│   ├── area_profile.csv           live and dead area in 16 bands from the tube center outward
│   ├── particles/                 one row per particle, as Fiji's Results table
│   ├── images/                    composite, channels, brightfield and outlines (PNG)
│   ├── raw_oriented/              oriented 16-bit channels (TIFF) for reopening in Fiji
│   ├── warnings.txt               layout and quality problems
│   └── run_info.json              settings, software versions and input files
└── plots/                         saved figures (PNG, SVG, PDF) with their data as CSV
```

All settings, checks and adjustments are stored in the results folder, so a colleague who receives the folder sees the
experiment exactly as it was left, and can open it read-only even without the scans. Every file and column is listed in
[docs/output.md](docs/output.md), and the plots are described in [docs/plots.md](docs/plots.md).

## Limitations

- The Python engine has been compared with ImageJ on one reference folder. Agreement on other data is expected, since
  the code is a direct port, but can be confirmed with `compare_engines.py`.
- ImageJ's Default method chooses a threshold for each image, so the same intensity can count in one image and not in
  the next. A fixed threshold level is available when strict comparability between images matters.
- Single-pixel particles make up a large share of the particle count, about 25–55% of green particles in the reference
  data. At 1.7 µm per pixel it is unclear whether they are single bacteria or noise, which is why area is the main
  measure and the smallest particle size is configurable.
- The rule for finding colonies in z-stacks was set by eye on two experiments and has not been validated against
  hand-annotated colonies. Touching colonies are found as one, and colonies appear taller than they are because depth
  resolution is lower than lateral resolution.
- One display range does not make images taken at different detector gains comparable. Step 1 reports the gain of each
  group of scans.
- The app is built around one lab's acquisition setup: Nikon `.nd2` files, FITC/TRITC/TD channels, and tube
  cross-sections imaged on four sides.

## Development

The app is a Python standard-library web server (`app.py`) with a plain HTML and JavaScript page (`web/`); the image
processing lives in the `cellpipe/` package and is shared with the command line (`process.py`). To set up a development
copy:

```bash
git clone https://github.com/enpuyou/microscopy-image-processing.git
cd microscopy-image-processing
uv sync --group dev
git config core.hooksPath .githooks
.venv/bin/python tests/run.py quick
```

Some tests need real scans that are not part of the repository and are skipped without them. The code layout, test
levels and Git hooks are described in [docs/development.md](docs/development.md), and the release process in
[docs/RELEASES.md](docs/RELEASES.md).

The app runs entirely on the local computer. It contacts GitHub only to check for a new version, and *Report a problem*
opens a pre-filled GitHub issue that the user reviews and submits.

## License and acknowledgements

Released under the [MIT License](LICENSE).

The counting reproduces [ImageJ](https://imagej.net/) and [Fiji](https://fiji.sc/) (Schindelin et al., 2012;
Schneider et al., 2012), and scans are read with the [nd2](https://github.com/tlambert03/nd2) library.
Developed for the [Nelson Lab](https://alshakim1.wixsite.com/website), Department of Chemistry,
University of Washington.
