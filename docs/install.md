# Installation

This page covers installing, updating and removing Microscopy Image Processing, and running its processing from the
command line.

- [Requirements](#requirements)
- [Installing on macOS](#installing-on-macos)
- [Installing on Windows](#installing-on-windows)
- [Updating](#updating)
- [Removing the app](#removing-the-app)
- [Command line](#command-line)
- [Updating from older versions](#updating-from-older-versions)

For a short overview of the app, see the [README](../README.md); for how to use it once it is running, see the
[user guide](guide.md).

## Requirements

The app runs on macOS 13 or newer on Apple silicon, macOS 14 or newer on Intel, and Windows. An internet connection is
needed the first time it starts. No other software has to be installed beforehand: the app uses
[uv](https://docs.astral.sh/uv/), which installs the correct version of Python and the required libraries inside the
app's own folder and leaves the rest of the system untouched.

To begin, [download the app](https://github.com/enpuyou/microscopy-image-processing/releases/latest/download/microscopy-image-processing.zip)
and unzip it in a permanent location, such as the `Documents` folder.

The first start takes a minute or two while uv downloads about 100 MB and sets up the environment. Later starts take a
few seconds.

## Installing on macOS

1. Double-click **`Start.command`** in the unzipped folder.
2. The first time, macOS blocks the file because it was not downloaded from the App Store. Close the message, open
   **System Settings > Privacy & Security**, scroll down, and click **Open Anyway** next to `Start.command`. On macOS 14
   and older, right-clicking the file and choosing **Open** also works.
3. If uv is not installed, the Terminal window offers to install it. Press Enter to accept.

The first start also places **Microscopy Image Processing** in the Applications folder, with its icon, a white ring on
black. On a standard (non-administrator) account, which cannot write to `/Applications`, it goes into the Applications
folder inside the home folder instead. From then on the app can be opened from Applications, Launchpad or Spotlight, or
kept in the Dock, without a Terminal window. Because this launcher is created on the Mac itself rather than downloaded,
macOS does not ask for permission again.

The launcher only starts the copy of the app in the folder that was unzipped, so that folder should stay where it is.
If it is moved, double-click `Start.command` once in its new location and the launcher is updated to point there.

## Installing on Windows

1. Install uv. Open PowerShell and run:

   ```powershell
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```

2. Double-click **`Start.bat`** in the unzipped folder.

The first start from `Start.bat` adds **Microscopy Image Processing** to the Start menu, with the same icon as on macOS.
From then on the app can be opened from the Start menu or pinned to the taskbar; it runs without a console window, and
the **Quit** button at the top of the page stops it. If the app's folder is moved, double-click `Start.bat` once in the
new location.

Two Windows-specific points affect where results should be kept:

- **OneDrive.** Keep the results folder outside OneDrive, or pause syncing while processing and saving. OneDrive locks
  files while it uploads them, which makes a save fail. No data is lost in that case, and saving again succeeds.
- **Path length.** Keep the path of the results folder short. Unless long paths are enabled in Windows, paths are limited
  to 260 characters, and the app stops before any folder whose result files would exceed that limit and reports which
  one.

## Updating

When a new version is available, **Update available** appears at the top of the page. Clicking it shows what has
changed; if the installed copy is several versions behind, every version since then is listed, newest first, each with
its own changes. Clicking **Update** downloads the new version, restarts the app and reloads the page. *Check for
updates*, at the bottom of the page and in Settings, looks for a new version at any time.

An update replaces only the app's own files. Scans, results and the folders chosen in the app are not touched, and the
settings of the computer (`app_config.json`, `scan_facts.json` and `learned_brightness.json`) are kept. Any changes made
to the app's code by hand are overwritten. The previous version is kept until the next update, and if the new version
fails to start, the app automatically restores the previous one and starts it again.

When it opens, the app asks GitHub for the number of the newest release. The request itself is all that is sent; nothing
about the user or their data is included.

A copy obtained with `git clone` does not update itself through the app. Use `git pull` instead.

## Removing the app

Delete the app's folder. On macOS, also delete *Microscopy Image Processing* from Applications, its log folder
`~/Library/Logs/Microscopy Image Processing`, and its image cache in `~/Library/Caches/Microscopy Image Processing`. On
Windows, remove the Start menu entry and the folder `%LOCALAPPDATA%\Microscopy Image Processing`, which holds the
launcher, its log and the image cache.

Scans and results stay where they are. uv and the files it downloaded are kept in the home folder; running
`uv cache clean` in a terminal removes the downloads.

## Command line

The same processing that the app performs can be run from a terminal with `process.py`. It needs
[uv](https://docs.astral.sh/uv/):

```bash
uv run process.py "/path/to/Experiment_01" --out "/path/to/Experiment_01_results"
```

The argument can be an experiment folder, in which case every scan folder inside it is processed, or a single scan
folder. Several folders can be given at once.

| Option | Default | Meaning |
|---|---|---|
| `--out FOLDER` | `output` | Where the results are written. |
| `--engine python\|imagej` | `python` | The particle analysis engine. Both give identical results; `imagej` runs real Fiji code (see below). |
| `--min-size N` | 1, or 10 for scans without red | The smallest particle counted, in pixels. The default of 1 counts every particle, as the original Fiji script did. |
| `--green BLACK FULL` | suggested from the images | The green brightness range, for scans without a red channel. |
| `--count-from GREEN [RED]` | Fiji's automatic threshold | Counts from a fixed level, given as a percentage of the brightness range, instead of Fiji's *Default* threshold method. |
| `--threshold-on raw\|display` | `display` | `display` thresholds the 8-bit image after the display range is applied, as the original Fiji macro did. `raw` thresholds the full 12-bit range and picks up much dimmer signal. |

How each of these settings affects the counts is described in [method.md](method.md), and the files written are listed in
[output.md](output.md).

### Optional Fiji engine

The default Python engine needs nothing else. The Fiji engine is optional and exists to check results against real
ImageJ. It requires Java 21 (on Apple silicon, `brew install openjdk@21`) and is installed by adding `--extra fiji` to
the run command:

```bash
uv run --extra fiji app.py
uv run --extra fiji process.py "/path/to/Experiment_01" --engine imagej --out "/path/to/results_imagej"
```

The same flag applies to `compare_engines.py`, which is described in [development.md](development.md). On first use the
ImageJ libraries are downloaded into `~/.jgo` and `~/.m2`.

## Updating from older versions

**Versions before 1.0.0** do not have the Update button. Download the app again with the link under
[Requirements](#requirements). To keep the folders chosen in the old copy, copy `app_config.json` from the old app folder
into the new one.

**Copies installed as *THB Confocal Process*** (the app's name before version 1.6.2) update in the same way as any other
copy. Their folder keeps its old name.

**Updating to 1.7.0 or later on macOS** from an earlier version adds the app to the Applications folder once the update
has restarted it. From then on, open it from Applications rather than with `Start.command`, and stop it with **Quit** at
the top right of the page.
