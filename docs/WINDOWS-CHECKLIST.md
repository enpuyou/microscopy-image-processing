# Windows: by hand on a real PC

What GitHub's Windows runner can't show. About an hour. Do it once now (the first release with full Windows support),
then before each minor or major release. Write the date, the version, the Windows version and what failed at the bottom.

Use a Windows 10 or 11 PC with a normal (not administrator) account if you can, and a copy of one experiment folder
(a few scans are enough). Keep the owner's real results out of it.

## Install and start

1. Install uv as the README says (PowerShell line). Close PowerShell.
2. Download the ZIP from the release page, unzip it to `Documents`, double-click **`Start.bat`**.
   - [ ] SmartScreen or Defender: what did they say, and could you go on? Write the exact words.
   - [ ] The console window says what it is doing; the page opens by itself.
3. - [ ] The console says "Next time, open it from the Start menu". The Start menu has **Microscopy Image Processing**
     with the app's icon.
4. Click **Quit** on the page.
   - [ ] The page says the app has stopped; the console window closes or says "Press any key".
5. Open the app from the Start menu.
   - [ ] No console window appears; the page opens. The footer doesn't point to the Start menu any more.
6. Open it from the Start menu again while it runs.
   - [ ] Only the page opens (a second tab), no second app.
7. - [ ] Pin it to the taskbar from the Start menu, then start it from there once.

## Folders and processing

8. Step 1: choose the scans with **Choose…** (the app's own folder browser) and a results folder in `C:\Results`.
   - [ ] The drives (C:, a USB stick) show; the top bar shows the folder names, not a long `C:\...` path.
9. Process all on a laptop on battery, lid open, with sleep set to 1 minute.
   - [ ] The laptop doesn't sleep while it processes; it does once processing is done.
10. Save a folder.
    - [ ] Show in Explorer on a file selects it in Explorer (doesn't open Excel).
    - [ ] Show in Explorer on a folder opens it.
11. Open `summary.csv` in Excel and keep it open; save the same folder again.
    - [ ] The save says what to do, nothing is lost; close Excel, save again: it works.
12. A scan named with letters outside English (copy one and rename it `Captured β.nd2`), process its folder.
    - [ ] It processes; `warnings.txt` opens in Notepad with the name right.
13. Plots: save a plot, then **Delete** it.
    - [ ] It says "Moved … to the Recycle Bin", and it is in the Recycle Bin.
14. Results folder in a folder whose name has an apostrophe (`C:\Bob's results`): save a plot and delete it.
    - [ ] It goes to the Recycle Bin.

## OneDrive, USB, long paths

15. Results folder inside OneDrive, syncing on. Process and save two folders.
    - [ ] Write what happened. A failed save must say what to do, and saving again must work.
16. Scans in OneDrive, set to "Free up space" (online-only, cloud icon). Open the experiment.
    - [ ] The page says they are offloaded and downloads nothing until **Download the scans**.
17. Results on a USB stick formatted exFAT: process and save one folder.
    - [ ] It works (slower: no hard links there).
18. Results in a folder with a very long path (`C:\Users\<you>\Documents\` + a few long folder names, about 200 characters).
    - [ ] The folder stops with "Windows can't use paths this long" and says what to do; the other folders go on.

## Update and moving

19. With the page open, use **Update available** (needs a newer release; else skip and do it at the next one).
    - [ ] The update installs, the page reloads by itself, the version in the footer is new. Start.bat wasn't broken by it.
20. Quit. Move the app's folder to the Desktop. Open the app from the Start menu.
    - [ ] A message says where the folder was and to double-click Start.bat in the new place.
21. Double-click Start.bat in the new place, quit, open from the Start menu.
    - [ ] It starts the moved copy.
22. Uninstall uv (`uv self uninstall`) and open from the Start menu.
    - [ ] A message says the app needs uv and what to do.

## Results

| Date | Version | Windows | By | Failed (numbers) |
|---|---|---|---|---|
