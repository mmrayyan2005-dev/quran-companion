"""
Wires the written-answer feature into the backend (two small edits).

Run from the project root (the folder that contains backend and frontend):
    python apply_ask_backend.py

Safe to run twice.
"""
from pathlib import Path

CONFIG = Path("backend/app/db/config.py")
MAIN = Path("backend/app/main.py")

CONFIG_BLOCK = '''    # --- Written answers (Gemini) -------------------------------------------
    # Free key from aistudio.google.com. Model names live here so a retired
    # model can be swapped with a setting, not a code change.
    gemini_api_key: str = ""
    gemini_model: str = "gemini-4-hydrogen"
    gemini_model_backup: str = "gemini-3.8-flash"
    ask_daily_limit: int = 5  # fresh written answers per user per day
    llm_timeout_seconds: int = 45

'''


def edit(path: Path, old: str, new: str, marker: str) -> None:
    text = path.read_text(encoding="utf-8")
    if marker in text:
        print(f"{path.name}: already done")
        return
    if text.count(old) != 1:
        raise SystemExit(f"{path.name}: could not find the insert point safely. Nothing changed in this file.")
    path.write_text(text.replace(old, new), encoding="utf-8")
    print(f"{path.name}: updated")


def main() -> None:
    if not (CONFIG.exists() and MAIN.exists()):
        raise SystemExit("Run this from the project root (the folder with backend and frontend).")
    edit(CONFIG, "    @property\n    def cors_origins_list", CONFIG_BLOCK + "    @property\n    def cors_origins_list", "gemini_api_key")
    edit(MAIN, "from app.api import verses, memorization, auth, bookmarks, hadith", "from app.api import verses, memorization, auth, bookmarks, hadith, ask", "hadith, ask")
    edit(MAIN, "app.include_router(hadith.router)", "app.include_router(hadith.router)\napp.include_router(ask.router)", "ask.router")
    print("Done.")


if __name__ == "__main__":
    main()
