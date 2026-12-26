"""The tables of docs/REPORT.md, section 1, printed as Markdown from the tables that examples/pherc0814/figures.py writes.

  tables.py <results/pherc0814>

Run as  .venv/bin/python -I examples/pherc0814/tables.py results/pherc0814
"""
import csv
import sys


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    d = sys.argv[1].rstrip("/")
    pub = list(csv.DictReader(open(f"{d}/published_vs_depth.tsv"), delimiter="\t"))
    dep = list(csv.DictReader(open(f"{d}/depth_by_offset.tsv"), delimiter="\t"))
    squares = list(dict.fromkeys(r["square"] for r in pub))
    val = {(r["square"], r["picture"]): float(r["auc_against_known_ink"]) for r in pub}
    cols = [("published: Reader V3", "organisers, published reader-v3"), ("Reader V4", "organisers, published reader-v4"),
            ("Argus V3", "organisers, published argus-v3"), ("ink9um", "organisers, published ink9um"),
            ("here: Reader V3 at 0", "this tool, reader-v3, offset +0, rev"), ("at -12", "this tool, reader-v3, offset -12, rev"),
            ("at -16", "this tool, reader-v3, offset -16, rev"), ("here: prize model at 0", "this tool, prize0211, offset +0, rev"),
            ("at -12", "this tool, prize0211, offset -12, rev"), ("at -16", "this tool, prize0211, offset -16, rev")]
    cols = [c for c in cols if all((s, c[1]) in val for s in squares)]
    print("| square | " + " | ".join(c[0] for c in cols) + " |")
    print("|---|" + "---|" * len(cols))
    for s in squares:
        print(f"| `{s}` | " + " | ".join(("**{:.2f}**" if "-1" in c[1] else "{:.2f}").format(val[(s, c[1])]) for c in cols) + " |")
    print()
    for model in dict.fromkeys(r["model"] for r in dep):
        offs = sorted({int(r["offset"]) for r in dep if r["model"] == model})
        a = {(r["square"], int(r["offset"]), r["order"]): float(r["auc"]) for r in dep if r["model"] == model}
        print(f"{model}, AUC against the known ink by offset from the traced surface (voxels; negative = toward the core):\n")
        print("| square | order | " + " | ".join(f"{c:+d}" for c in offs) + " |")
        print("|---|---|" + "---|" * len(offs))
        for s in squares:
            for o in ("rev", "fwd"):
                print(f"| `{s}` | {o} | " + " | ".join(f"{a[(s, c, o)]:.2f}" for c in offs) + " |")
        print()
    g = lambda keys: [val[(s, k)] for s in squares for k in keys if (s, k) in val]  # noqa: E731
    p = g([c[1] for c in cols if c[1].startswith("organisers")])
    print(f"published pictures: {min(p):.2f} to {max(p):.2f}")
    for m, name in (("reader-v3", "Reader V3"), ("prize0211", "prize model")):
        for off in ("+0", "-12", "-16"):
            v = g([f"this tool, {m}, offset {off}, rev"])
            if v:
                print(f"{name} at {off}: {min(v):.2f} to {max(v):.2f}")


if __name__ == "__main__":
    main()
