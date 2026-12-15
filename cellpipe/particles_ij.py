"""Particle analysis with real ImageJ/Fiji code through pyimagej (headless).

Runs the same commands as old_scripts/3_batch_analyze_capture_png.ijm:
    Set Measurements: area centroid shape display, decimal=3
    setAutoThreshold("Default dark"); Convert to Mask
    Analyze Particles size=<min>-Infinity circularity=0.00-1.00 display clear

Java: uses the system JDK in JAVA_HOME (Apple Silicon JDK 21) and never downloads one.
"""
import os
import tempfile

import numpy as np
import pandas as pd

JDK21 = "/opt/homebrew/opt/openjdk@21/libexec/openjdk.jdk/Contents/Home"
IJ_ENDPOINT = "net.imagej:imagej:2.18.0+net.imagej:imagej-legacy"

_ij = None
_J = {}


def _is_arm64_java21(home):
    """True if the JDK at `home` is Java 21 for Apple Silicon (from its 'release' file)."""
    try:
        rel = open(os.path.join(home, "release")).read()
    except OSError:
        return False
    return 'JAVA_VERSION="21' in rel and 'OS_ARCH="aarch64"' in rel


def _find_java21():
    """Apple Silicon JDK 21: the one macOS registers, else the Homebrew install."""
    import glob
    candidates = sorted(glob.glob("/Library/Java/JavaVirtualMachines/*/Contents/Home")) + [JDK21]
    for home in candidates:
        if _is_arm64_java21(home):
            return home
    raise RuntimeError("No Apple Silicon Java 21 found. Install with: brew install openjdk@21")


def start():
    global _ij
    if _ij is not None:
        return _ij
    os.environ["JAVA_HOME"] = _find_java21()
    import imagej
    import scyjava
    scyjava.config.set_java_constraints(fetch="never")  # use system Java only
    scyjava.config.add_option("-Xmx4g")
    # pyimagej 1.8 can't detect the system Java version before the JVM starts
    # (and then falls back to downloading one); tell it the version directly.
    imagej._guess_java_version = lambda: 21
    _ij = imagej.init(IJ_ENDPOINT, mode="headless", add_legacy=True)
    for name in ["ij.IJ", "ij.ImagePlus", "ij.process.ByteProcessor", "ij.process.ShortProcessor",
                 "ij.measure.ResultsTable", "ij.Prefs"]:
        _J[name.split(".")[-1]] = scyjava.jimport(name)
    _J["IJ"].run("Set Measurements...", "area centroid shape display redirect=None decimal=3")
    return _ij


def _imageplus(arr, title):
    import jpype
    h, w = arr.shape
    if arr.dtype == np.uint8:
        px = jpype.JArray(jpype.JByte)(np.ascontiguousarray(arr).view(np.int8).ravel())
        ip = _J["ByteProcessor"](w, h, px, None)
    else:
        px = jpype.JArray(jpype.JShort)(np.ascontiguousarray(arr.astype(np.uint16)).view(np.int16).ravel())
        ip = _J["ShortProcessor"](w, h, px, None)
    return _J["ImagePlus"](title, ip)


def run(channel_img, label, min_size=0):
    start()
    IJ = _J["IJ"]
    imp = _imageplus(np.asarray(channel_img), label)
    IJ.setAutoThreshold(imp, "Default dark")
    thr = float(imp.getProcessor().getMinThreshold())
    IJ.run(imp, "Convert to Mask", "")
    rt = _J["ResultsTable"].getResultsTable()
    rt.reset()
    IJ.run(imp, "Analyze Particles...", f"size={min_size}-Infinity circularity=0.00-1.00 display clear")
    rt = _J["ResultsTable"].getResultsTable()
    if rt.size() == 0:
        df = pd.DataFrame(columns=[" ", "Label", "Area", "X", "Y", "Circ.", "AR", "Round", "Solidity"])
    else:
        with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as fh:
            tmp = fh.name
        rt.save(tmp)
        df = pd.read_csv(tmp)
        os.unlink(tmp)
    imp.close()
    return df, thr
