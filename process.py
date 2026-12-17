"""Process scan folders from the command line (the web app, app.py, does the same thing).

Usage:
    uv run process.py <folder or experiment folder> [...] --out <output folder> [options]

A folder holding single-image .nd2 scans is one scan folder (e.g. A3_P1). A folder holding
several such folders (e.g. JZ2_017) processes all of them.

Options:
    --engine python|imagej   particle analysis engine (default python; identical results)
    --min-size N             smallest particle in pixels (default 1 = every particle, as the old Fiji script;
                             10 for scans without red)
    --green BLACK FULL       brightness range for green; without it, one is suggested for scans without red
    --count-from GREEN RED   count every pixel above this % of the way from black to full, in place of
                             Fiji's method (which picks the cutoff for each image)
    --threshold-on raw|display
    --out DIR                output root (default output/); each scan folder gets <DIR>/<name>/

See cellpipe/pipeline.py for the list of files written per folder.
"""
import argparse
import os

from cellpipe import brightness, core, pipeline, survey


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folders", nargs="+")
    ap.add_argument("--engine", choices=["python", "imagej"], default="python")
    ap.add_argument("--threshold-on", choices=["raw", "display"], default="display")
    ap.add_argument("--min-size", type=int, help="smallest colony in pixels (default 1; 10 for scans without red)")
    ap.add_argument("--green", type=int, nargs=2, metavar=("BLACK", "FULL"),
                    help="green brightness range; for scans without red it is suggested from the images if not given")
    ap.add_argument("--count-from", type=float, nargs="+", metavar="PERCENT",
                    help="count from this %% of the range for green (and red), not with Fiji's method")
    ap.add_argument("--out", default="output")
    a = ap.parse_args()
    settings = dict(engine=a.engine, threshold_on=a.threshold_on)
    if a.count_from:
        if len(a.count_from) > 2 or not all(0 <= x < 100 for x in a.count_from):
            ap.error("--count-from takes one or two numbers from 0 to below 100")
        settings.update(threshold="fixed", count_from={"FITC": a.count_from[0], "TRITC": a.count_from[-1]})
    for root in a.folders:
        folders = pipeline.find_scan_folders(root)
        settings["layout"] = survey.detect_layout(folders)
        settings["display"] = {"FITC": a.green} if a.green else {}
        red = survey.has_red(folders)
        settings["min_size"] = a.min_size if a.min_size is not None else 1 if red else brightness.SMALLEST
        if not a.green and not red:
            settings["display"]["FITC"] = brightness.suggest_for([p for f in folders for p in core.find_captures(f)])
            print("No red channel. Green brightness range for every image: {} to {}".format(*settings["display"]["FITC"]))
        for f in folders:
            name = os.path.basename(f.rstrip("/"))
            s = pipeline.process_folder(f, os.path.join(a.out, name), settings,
                                        progress=lambda d, t, m: print(f"  {name} [{d}/{t}] {m}"))
            cols = ["file", "use", "cut", "rotation_ccw_deg", "green_count", "red_count", "stained_density_pct", "qc_flags"]
            print(s[[c for c in cols if c in s]].to_string(index=False))
    pipeline.write_experiment_summary(a.out)


if __name__ == "__main__":
    main()
