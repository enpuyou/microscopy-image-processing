# Troubleshooting

This page lists the messages and problems that come up most often, what causes them, and how to resolve them.

- [Starting the app](#starting-the-app)
- [Opening scans and results](#opening-scans-and-results)
- [Processing and saving](#processing-and-saving)
- [Windows](#windows)
- [Reporting a problem](#reporting-a-problem)

Installation itself is covered in [install.md](install.md), and everyday use in the [user guide](guide.md).

## Starting the app

**The first start takes a long time.** On the first start the app downloads about 100 MB, after which macOS or the
virus scanner inspects the new files. The window reports what it is doing and how long it is taking, and the page opens
by itself once everything is ready.

**A download fails during the first start.** Reconnect to the internet and start the app again. It resumes where it
stopped.

**The app reports that it needs uv.** uv is required to set up the app's environment. See
[install.md](install.md#requirements) for how to install it on macOS and Windows.

**The page does not open.** Open the address shown in the Start window in a browser by hand. It is usually
http://127.0.0.1:8765.

**The page says "The app isn't running".** The app was quit, or the window opened by `Start.command` or `Start.bat` was
closed. Start the app again and the page continues by itself.

**Opening the app from Applications does nothing (macOS).** The launcher writes what happened to
`~/Library/Logs/Microscopy Image Processing/app.log`, which can be opened with Console or from Finder through
*Go > Go to Folder*. If the app's folder was moved or deleted, a message gives its last known location. Double-click
`Start.command` once in the folder's new location, and the entry in Applications will open the app from there.

**Opening the app from the Start menu does nothing (Windows).** The log is in
`%LOCALAPPDATA%\Microscopy Image Processing\app.log`. If the app's folder was moved or deleted, a message gives its last
known location; double-click `Start.bat` once in the new location.

## Opening scans and results

**Opening a folder takes a long time.** The page shows which scan is being read. On a slow drive the first opening can
take several minutes. *Choose another folder* stops it without changing anything, and the experiment remains available
under Past scans.

**"Scans not found".** The drive holding the scans is not connected. Connect it or choose the scan folder again. If the
results are available, they open without the scans: images, counts and plots can be viewed, but nothing can be
processed. This results-only mode is described in the [user guide](guide.md).

**"The results folder isn't there".** The results folder was moved or renamed, or its drive is not connected. Connect
the drive or choose the folder again on step 1. The app writes nothing until then.

**"… is offloaded".** Cloud services such as OneDrive (with files set to online-only) and iCloud can keep files only in
the cloud. The app does not download scans on its own initiative: press *Download the scans*, or process a folder, which
downloads the scans it needs. What the app has read from a scan once, namely its position, time and channels but no
image data, is kept in `scan_facts.json` in the app's folder, so the experiment can be opened again later without
another download.

**"The results can't be read now".** The results are stored in the cloud or on a drive that is not responding. The app
writes nothing until they can be read again.

## Processing and saving

**A folder is marked with a problem (orange).** Open it on step 1 or step 2. The message explains what did not match
expectations, for example a missing scan. The folder's other results are still produced. The checks themselves are
described in [input.md](input.md).

**"The disk with the results is almost full".** Processing stopped before the first folder that would not fit. The
folders before it are complete. Free some disk space and process again.

## Windows

**"Windows can't use paths this long".** Windows limits paths to 260 characters unless long paths are enabled. Choose a
results folder with a shorter path, such as `C:\Results`, or shorten the names of the folders and scans. An
administrator can also enable long paths in Windows.

**Saving fails in a folder synced by OneDrive.** OneDrive locks files while it uploads them. Nothing is lost; save
again, and to avoid the problem, keep the results folder outside OneDrive or pause syncing while processing and saving.

## Reporting a problem

**Report a problem**, the bug icon in the top bar, prepares a report for GitHub. It opens GitHub's page for a new issue,
filled in with a description of the problem, the last steps taken in the app, the settings, recent errors and a summary
of how the open folder was read. Counts and other results are not included.

The report can be read and edited before it is sent, and it is only sent when the user submits it on GitHub. Because
GitHub issues are public, paths and the names of folders and scans are left out.
