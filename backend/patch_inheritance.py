"""
Teaches the Ask search about inheritance (An-Nisa 4:11, 4:12, 4:176).

Run from the backend folder:
    python patch_inheritance.py

Safe to run twice: it checks if the patch is already there.
"""
from pathlib import Path

TARGET = Path("app/services/verse_search.py")
MARKER = "# --- inheritance topic (added) ---"
ANCHOR = "\nBM25_K1 = 1.2\n"

BLOCK = '''
# --- inheritance topic (added) ---
# The verses that actually explain how inheritance is divided (4:11, 4:12, 4:176)
# are long, and plain keyword ranking prefers short verses that merely contain
# the word "inherit". These exact wordings pull the real rulings to the top.
PHRASES.append((
    ["inheritance", "inheritances", "inherit", "inheriting", "heir", "heirs", "bequest",
     "bequeath", "distribute", "distribution", "estate"],
    [("instructs you concerning your children", 9),
     ("share of two females", 9),
     ("what your wives leave", 9),
     ("after any bequest", 8),
     ("neither ascendants nor descendants", 7),
     ("neither descendants nor ascendants", 8)],
))
'''


def main() -> None:
    if not TARGET.exists():
        raise SystemExit("Run this from the backend folder (app/services/verse_search.py not found).")
    text = TARGET.read_text(encoding="utf-8")
    if MARKER in text:
        print("Already patched. Nothing to do.")
        return
    if text.count(ANCHOR) != 1:
        raise SystemExit("Could not find the insert point safely. Nothing was changed.")
    TARGET.write_text(text.replace(ANCHOR, BLOCK + ANCHOR), encoding="utf-8")
    print("Patched OK.")


if __name__ == "__main__":
    main()
