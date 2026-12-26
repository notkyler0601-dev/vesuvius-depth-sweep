"""One folder of kept pieces, one scan.

Pieces of a scan are kept on disk under their place alone (<z>_<y>_<x>.bin), so a folder must never hold the pieces of two
scans: the picture of one scroll would quietly turn into that of another.  The first use of a folder writes the scan's
address into <folder>/scan.txt, and a later use with another scan stops.  Not a tool of its own; the tools that read a scan
import it.
"""
import os


def claim_cache(cache, scan):
    scan = scan.rstrip("/") if scan.startswith(("http://", "https://")) else os.path.abspath(scan)
    os.makedirs(cache, exist_ok=True)
    note = f"{cache}/scan.txt"
    had = open(note).read().strip() if os.path.exists(note) else None
    if had == scan:
        return
    if any(not f.startswith("scan.txt") for f in os.listdir(cache)):
        if had is not None:
            raise SystemExit(f"this cache holds pieces of another scan; give this scan a folder of its own ({cache} is for {had}, not for {scan})")
        print(f"   note: {cache} does not say which scan its pieces come from; taken to be {scan}", flush=True)
    part = f"{note}.part{os.getpid()}"              # written aside, then moved into place: two runs may start at once
    with open(part, "w") as f:
        f.write(scan + "\n")
    os.replace(part, note)
