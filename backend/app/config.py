from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
CONFIG_DIR = ROOT_DIR / "config"
DATA_DIR = ROOT_DIR / "data"
RULES_FILE = CONFIG_DIR / "rules.json"
EXPORT_DIR = DATA_DIR / "exports"
RESULT_DIR = DATA_DIR / "results"

for path in (CONFIG_DIR, EXPORT_DIR, RESULT_DIR):
    path.mkdir(parents=True, exist_ok=True)
