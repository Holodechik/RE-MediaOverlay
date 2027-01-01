"""Silent source launcher for RE:MediaOverlay."""
from __future__ import annotations
import logging, os, sys, traceback
from pathlib import Path
APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path: sys.path.insert(0, str(APP_DIR))
os.chdir(APP_DIR)
local_app_data = os.environ.get("LOCALAPPDATA")
LOG_DIR = (Path(local_app_data) / "YandexMusicOverlay" / "logs") if local_app_data else (APP_DIR / "logs")
LOG_DIR.mkdir(parents=True, exist_ok=True)
LOG_FILE = LOG_DIR / "overlay.log"
logging.basicConfig(filename=LOG_FILE, level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", encoding="utf-8")
try:
    from main import main
    code = main()
    if code: logging.error("Application exited with code %s", code)
except BaseException:
    logging.exception("Unhandled application exception")
    with LOG_FILE.open("a", encoding="utf-8") as f: traceback.print_exc(file=f)
