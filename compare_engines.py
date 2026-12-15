"""Compare particle results of the Python engine against real ImageJ (pyimagej).

Usage:
    uv run process.py <scans> --engine python --out out_python
    uv run process.py <scans> --engine imagej --out out_imagej
    uv run compare_engines.py out_python out_imagej

Compares every scan folder found in both. Particles are matched by centroid (X, Y);
then each measurement is compared. Writes <python folder>/<scan>/engine_comparison.csv
and prints a short report.
"""
import glob
import os
import sys

import numpy as np
import pandas as pd

MEAS = ["Area", "Circ.", "AR", "Round", "Solidity"]


def compare_file(py_csv, ij_csv):
    a = pd.read_csv(py_csv)
    b = pd.read_csv(ij_csv)
    key = lambda d: list(zip(d["X"].round(2), d["Y"].round(2)))
    a["key"], b["key"] = key(a), key(b)
    m = a.merge(b, on="key", suffixes=("_py", "_ij"))
    row = {"file": os.path.basename(py_csv)[:-4], "n_python": len(a), "n_imagej": len(b),
           "matched": len(m)}
    for c in MEAS:
        if len(m):
            diff = (m[f"{c}_py"] - m[f"{c}_ij"]).abs()
            row[f"{c}_exact_%"] = round(100 * (diff <= 0.0015).mean(), 1)
            row[f"{c}_maxdiff"] = round(diff.max(), 3)
    return row


def main(py_root, ij_root):
    for f in sorted(glob.glob(os.path.join(py_root, "*", "particles"))):
        name = os.path.basename(os.path.dirname(f))
        rows = []
        for py in sorted(glob.glob(os.path.join(f, "*.csv"))):
            ij = os.path.join(ij_root, name, "particles", os.path.basename(py))
            if os.path.exists(ij):
                rows.append(compare_file(py, ij))
        if not rows:
            continue
        df = pd.DataFrame(rows)
        df.to_csv(os.path.join(py_root, name, "engine_comparison.csv"), index=False)
        tot = df[["n_python", "n_imagej", "matched"]].sum()
        print(f"\n== {name}: {tot.n_python} python vs {tot.n_imagej} imagej particles, "
              f"{tot.matched} matched by position")
        print(df.to_string(index=False))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
