from pathlib import Path


APP_NAME = "探空气球实时监测软件"
APP_VERSION = "V1.0"

BASE_DIR = Path(__file__).resolve().parent.parent
APP_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

DATABASE_URL = f"sqlite:///{(DATA_DIR / 'balloon_monitor.db').as_posix()}"
TEMPLATES_DIR = APP_DIR / "templates"
STATIC_DIR = APP_DIR / "static"

TOKEN_EXPIRE_HOURS = 12
DEFAULT_LOW_BATTERY_THRESHOLD = "20"
DEFAULT_OFFLINE_MINUTES = "5"
DEFAULT_MAP_CENTER_LAT = 31.2304
DEFAULT_MAP_CENTER_LNG = 121.4737
TIMEZONE_NAME = "Asia/Shanghai"

