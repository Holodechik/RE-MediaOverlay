"""Assemble both Windows packages from the same tested, OS-aware executable."""

from hashlib import file_digest
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from app_info import APP_NAME, APP_VERSION

EXE = ROOT / "dist" / "RE-MediaOverlay.exe"
BASE = f"RE-MediaOverlay-{APP_VERSION}"
PLATFORMS = ("10", "11")
# Use an allowlist so packaging also works from a downloaded source ZIP
# without Git, a repository checkout or a user's local configuration.
SOURCE_FILES = (
    "README.md", ".gitignore", "install.bat", "start.vbs", "requirements.txt",
    ".github/ISSUE_TEMPLATE/*.yml", "docs/*.md", "docs/images/*.png",
    "docs/showcase/*.jpg", "docs/showcase/*.gif", "docs/showcase/*.mp4",
    "licenses/*.txt", "licenses/THIRD_PARTY.md", "scripts/*.bat", "scripts/*.vbs",
    "scripts/*.py", "scripts/START.md.in", "tests/test_*.py", "src/*.py",
    "src/*.pyw", "src/*.c", "src/VERSION.txt", "src/assets/ink_raster.dll",
    "src/assets/ATTRIBUTION.md", "src/assets/Tabler-MIT.txt",
    "src/assets/icons/*.svg", "src/assets/icons/*.ico",
)


def verify_build():
    version = (ROOT / "src/VERSION.txt").read_text("utf-8").strip()
    if not re.fullmatch(r"\d+\.\d+\.\d+", APP_VERSION) or version != f"{APP_NAME} {APP_VERSION}":
        raise ValueError("Check APP_VERSION and src/VERSION.txt")
    with EXE.open("rb") as stream:
        stream.seek(60)
        stream.seek(int.from_bytes(stream.read(4), "little"))
        if stream.read(6) != b"PE\0\0\x64\x86":
            raise ValueError("The release requires a Windows x64 executable")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONPATH=str(ROOT / "src"),
               PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
    for key in ("RMP_VK_TOKEN", "RMP_YANDEX_TOKEN", "PYTHONOPTIMIZE"):
        env.pop(key, None)
    for test in ("test_win11.py", "test_system_flyout.py", "test_updates.py"):
        subprocess.run([sys.executable, str(ROOT / "tests" / test)], cwd=ROOT, env=env,
                       check=True, timeout=120)


def write_sources(output):
    paths = set()
    for pattern in SOURCE_FILES:
        found = list(ROOT.glob(pattern))
        if not found:
            raise FileNotFoundError(pattern)
        paths.update(found)
    with ZipFile(output, "w", ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(paths):
            if path.is_symlink() or not path.resolve().is_relative_to(ROOT):
                raise ValueError(f"Unexpected source path: {path.name}")
            archive.write(path, "RE-MediaOverlay/" + path.relative_to(ROOT).as_posix())


def write_portable(output, platform):
    template = (ROOT / "scripts/START.md.in").read_text("utf-8")
    # The packages have separate quick starts. Runtime decisions, including
    # whether shell replacement is allowed, always follow the actual OS.
    guide = re.sub(r"<!-- win(10|11) -->\n(.*?)<!-- end -->\n",
                   lambda block: block[2] if block[1] == platform else "", template, flags=re.S)
    guide = guide.replace("{version}", APP_VERSION).replace("{windows}", platform)
    if f"Windows {platform} x64" not in guide or "<!--" in guide:
        raise ValueError("Invalid Windows guide")
    notices = (ROOT / "licenses/THIRD_PARTY.md").read_text("utf-8").replace("src/assets/", "assets/")
    with ZipFile(output, "w", ZIP_DEFLATED, compresslevel=9) as archive:
        archive.write(EXE, EXE.name, compress_type=ZIP_STORED)
        archive.writestr("START.md", guide.replace("\n", "\r\n"))
        for path in sorted((ROOT / "licenses").glob("*.txt")):
            archive.write(path, f"licenses/{path.name}")
        for filename in ("Tabler-MIT.txt", "ATTRIBUTION.md"):
            archive.write(ROOT / "src/assets" / filename, f"assets/{filename}")
        archive.writestr("THIRD_PARTY.md", notices.replace("\n", "\r\n"))


def main():
    verify_build()
    destination = EXE.parent / "release"
    destination.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=EXE.parent) as temp:
        staging = Path(temp)
        archives = []
        for platform in PLATFORMS:
            archive = staging / f"{BASE}-win{platform}-x64.zip"
            write_portable(archive, platform)
            archives.append(archive)
        source = staging / f"{BASE}-source.zip"
        write_sources(source)
        archives.append(source)
        sums = staging / f"SHA256SUMS-{APP_VERSION}.txt"
        with sums.open("w", encoding="ascii", newline="\n") as manifest:
            for path in archives:
                with ZipFile(path) as archive:
                    if archive.testzip() is not None:
                        raise ValueError(f"Cannot verify {path.name}")
                with path.open("rb") as data:
                    print(file_digest(data, "sha256").hexdigest(), path.name, sep="  ", file=manifest)
        for path in [*archives, sums]:
            path.replace(destination / path.name)
            print("dist/release/" + path.name)


if __name__ == "__main__":
    main()
