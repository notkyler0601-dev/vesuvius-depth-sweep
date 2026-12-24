"""Was a patch made with the sideways switch (SCROLL_SWAP=xy: the sheet followed as a height along scan x, so that in
its files x.tif holds scan y and y.tif scan x)?

The truth is per patch.  <patch>/FACE.txt holds "x" (switched) or "y" (not), written by our sheet-growing script (not part of this
repository) since December 23, 2026 and filled in for older patches of mixed runs from their pick files.  Without that file the older
marker counts: SWAPPED_XY.txt in the patch folder or in its run folder.  The run-level marker is right only when every
patch of the run faces the same way; in runs with places of both kinds (the growth at dataset patches, run atl2) it
called y-facing patches switched, which is why FACE.txt exists.
"""
import os


def swapped_patch(patch_dir):
    patch_dir = os.path.normpath(patch_dir)
    f = os.path.join(patch_dir, "FACE.txt")
    if os.path.exists(f):
        return open(f).read().strip().lower().startswith("x")
    return os.path.exists(os.path.join(patch_dir, "SWAPPED_XY.txt")) or os.path.exists(os.path.join(os.path.dirname(patch_dir), "SWAPPED_XY.txt"))


def swapped_square(square_dir):
    """A square lies in <patch>/sq/<name>."""
    return swapped_patch(os.path.join(square_dir, "..", ".."))
