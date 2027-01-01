"""Small, opt-in diagnostic snapshot taken on the overlay's GUI thread."""

import re
import sys
import time

import PySide6
from PySide6.QtCore import QSysInfo, QThread, qVersion


# Never fall back to the media selector's display label. It may contain an
# executable path, private package ID or text supplied by a media session.
_PLAYERS = (
    (("yandex",), "Yandex Music"),
    (("spotify",), "Spotify"),
    (("applemusic", "apple.music", "itunes"), "Apple Music"),
    (("tidal",), "TIDAL"),
    (("deezer",), "Deezer"),
    (("amazonmusic", "amazon music"), "Amazon Music"),
    (("youtube",), "YouTube"),
    (("firefox",), "Firefox"),
    (("chrome",), "Chrome"),
    (("msedge", "microsoftedge"), "Edge"),
    (("opera",), "Opera"),
    (("brave",), "Brave"),
    (("vivaldi",), "Vivaldi"),
    (("vlc",), "VLC"),
    (("foobar",), "foobar2000"),
    (("musicbee",), "MusicBee"),
    (("aimp",), "AIMP"),
    (("winamp",), "Winamp"),
    (("potplayer",), "PotPlayer"),
    (("mpc-hc", "mpchc"), "MPC-HC"),
    (("plex",), "Plex"),
    (("kodi",), "Kodi"),
    (("zune", "windowsmediaplayer", "wmplayer"), "Windows Media Player"),
)

_GPU_MODEL = re.compile(
    r"(?:(?:NVIDIA )?(?:GeForce )?(?:RTX|GTX|GT) [0-9]{3,4}(?: Ti)?(?: SUPER)?(?: Laptop GPU)?"
    r"|(?:AMD )?Radeon(?:\(TM\))? RX [0-9]{3,4}(?:M|S| XT| XTX| GRE)?"
    r"|Intel(?:\(R\))? (?:UHD|HD|Iris(?:\(R\))? Xe|Arc(?:\(TM\))?) Graphics(?: [0-9]{3,4})?)",
    re.ASCII | re.IGNORECASE,
)


def _player(app_id):
    if not isinstance(app_id, str) or not app_id:
        return "None"
    value = app_id.casefold()
    for aliases, label in _PLAYERS:
        if any(token in value for token in aliases):
            return label
    return "Other"


def _choice(value, allowed):
    return value if type(value) is str and value in allowed else "Unknown"


def _version(value):
    if type(value) is str and re.fullmatch(r"[0-9]{1,5}(?:\.[0-9]{1,5}){1,3}", value):
        return value
    return "Unknown"


def collect_details(owner, version: str) -> dict[str, str]:
    """Use small allowlists, never a settings dump, raw exception or device ID."""
    details = {
        "RE:MediaOverlay": _version(version),
        "Architecture": _choice(QSysInfo.currentCpuArchitecture(), ("x86_64", "i386", "arm64", "arm")),
        "PySide / Qt": f"{_version(PySide6.__version__)} / {_version(qVersion())}",
        "Logical CPUs": str(max(1, QThread.idealThreadCount())),
    }
    if sys.platform == "win32":
        build = sys.getwindowsversion().build
        details["Windows"] = f"{11 if build >= 22000 else 10} (build {build})"

    # The screen can disappear during an RDP or monitor switch. Qt reports
    # geometry in logical pixels, so use the matching screen's scale.
    try:
        screen = owner.screen()
        scale = screen.devicePixelRatio()
        size = screen.size()
        width, height = round(size.width() * scale), round(size.height() * scale)
        details["Display"] = f"{width}x{height} @ {round(scale * 100)}%"
    except (AttributeError, RuntimeError, TypeError, ValueError, OverflowError):
        pass

    try:
        import psutil

        try:
            rss = psutil.Process().memory_info().rss
            details["Process memory"] = f"{round(rss / 1048576)} MiB RSS"
        except psutil.Error:
            pass
    except (ImportError, OSError):
        pass

    options = getattr(owner, "options", None)
    options = options if isinstance(options, dict) else {}
    details["Player"] = _player(getattr(owner, "current_app_id", None))
    details["Overlay"] = "Mini" if getattr(owner, "_idle_geometry", None) is not None else "Full"
    details["Windows flyout"] = "On" if getattr(owner, "osd_enabled", False) else "Off"
    details["Eco mode"] = "On" if options.get("eco") else "Off"
    details["Background"] = _choice(
        getattr(owner, "background_style", None), ("brush", "aurora", "blur", "gradient", "solid")
    )
    if details["Background"] == "brush":
        levels = ("low", "medium", "high")
        details["Brush detail"] = _choice(getattr(owner, "brush_detail", None), levels)
        details["Brush power"] = _choice(getattr(owner, "brush_power", None), levels + ("custom",))
    details["Ink quality"] = _choice(
        getattr(owner, "ink_quality", None), ("low", "medium", "high", "ultra")
    )
    details["Ink device setting"] = _choice(getattr(owner, "render_device", None), ("auto", "gpu", "cpu"))
    try:
        status = owner._gpu_status()
        details["Ink renderer"] = {
            "gpu": "OpenCL", "cpu": "CPU", "checking": "Checking GPU",
            "fallback": "CPU (GPU unavailable)", "idle": "Off", "eco": "Off (eco)",
        }.get(status, "Unknown")
        if status == "gpu":
            name = getattr(getattr(owner, "_active_gpu", None), "name", None)
            if type(name) is str and _GPU_MODEL.fullmatch(name):
                details["GPU"] = name
    except (AttributeError, RuntimeError, KeyError, TypeError):
        pass
    fps = _choice(getattr(owner, "edge_fps", None), ("auto", "15", "20", "30", "45", "60"))
    if fps == "auto":
        try:
            target = owner._auto_edge_fps()
            if type(target) is int and target in (20, 30, 45, 60):
                fps = f"{target} (auto)"
        except (AttributeError, RuntimeError, ValueError, TypeError):
            pass
    details["Ink target FPS"] = fps
    # Paint events measure actual widget refreshes, not monitor or GPU FPS.
    samples = getattr(owner, "_paint_samples", ())
    if samples and owner.isVisible() and not owner.isMinimized():
        cutoff = time.monotonic() - 5
        details["Player repaints/s (last 5 s)"] = f"{sum(t >= cutoff for t in samples) / 5:.1f}"
    return details
