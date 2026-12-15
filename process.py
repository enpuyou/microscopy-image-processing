"""Process scan folders from the command line (the web app, app.py, does the same thing).

Usage:
    uv run process.py <folder or experiment folder> [...] --out <output folder> [options]

A folder holding Captured*.nd2 files is one scan folder (e.g. A3_P1). A folder holding
several such folders (e.g. JZ2_017) processes all of them.

Options:
    --engine python|imagej   particle analysis engine (default python; identical results)
    --min-size N             smallest particle in pixels (default 1 = every particle, as the old Fiji script)
    --threshold-on raw|display
    --out DIR                output root (default output/); each scan folder gets <DIR>/<name>/

See cellpipe/pipeline.py for the list of files written per folder.
"""
import argparse
import os

from cellpipe import pipeline


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folders", nargs="+")
    ap.add_argument("--engine", choices=["python", "imagej"], default="python")
    ap.add_argument("--threshold-on", choices=["raw", "display"], default="display")
    ap.add_argument("--min-size", type=int, default=1)
    ap.add_argument("--out", default="output")
    a = ap.parse_args()
    settings = dict(engine=a.engine, min_size=a.min_size, threshold_on=a.threshold_on)
    for root in a.folders:
        for f in pipeline.find_scan_folders(root):
            name = os.path.basename(f.rstrip("/"))
            s = pipeline.process_folder(f, os.path.join(a.out, name), settings,
                                        progress=lambda d, t, m: print(f"  {name} [{d}/{t}] {m}"))
            cols = ["file", "use", "cut", "rotation_ccw_deg", "green_count", "red_count", "qc_flags"]
            print(s[cols].to_string(index=False))
    pipeline.write_experiment_summary(a.out)


if __name__ == "__main__":
    main()
