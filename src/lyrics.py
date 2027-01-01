"""Synchronized-only lyrics providers for RE:MediaOverlay.

Supported providers (karaoke prioritizes word and syllable timings):
  1. LRCLIB (LRC)
  2. Better Lyrics aggregator (TTML)
  3. KuGou via Better Lyrics (LRC)
  4. QQ Music via Better Lyrics (QRC)

Unsynchronized/plain lyrics are intentionally never returned to the UI.
"""
from __future__ import annotations

import difflib
import os
import time
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
import html
import json
import re
import xml.etree.ElementTree as ET
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from app_info import APP_VERSION

USER_AGENT = f"RE-MediaOverlay/{APP_VERSION} (Windows desktop widget; synchronized lyrics only)"
BETTER_LYRICS_BASE = "https://api.betterlyrics.org"
LRCLIB_BASE = "https://lrclib.net"

_LRC_TIME = re.compile(r"\[(\d{1,3}):(\d{2})(?:[.:](\d{1,3}))?\]")
_QRC_LINE = re.compile(r"\[(\d{1,9}),(\d{1,9})\](.*?)(?=\[\d{1,9},\d{1,9}\]|$)", re.DOTALL)
_QRC_WORD_TIME = re.compile(r"\(\d{1,9},\d{1,9}(?:,\d+)?\)")
_CREDIT_LINE = re.compile(
    r"^(?:lyrics?\s+by|composed\s+by|arranged\s+by|produced\s+by|producer\s*:|"
    r"作词\s*[:：]|作曲\s*[:：]|编曲\s*[:：]|制作人\s*[:：]|歌词\s*[:：])",
    re.IGNORECASE,
)


def _get_json(url: str, params: dict[str, Any], timeout: float = 6.0) -> dict[str, Any] | list | None:
    request_url = url + ("?" + urlencode(params) if params else "")
    request = Request(
        request_url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        },
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            if response.status != 200:
                return None
            content_type = response.headers.get("Content-Type", "")
            raw = response.read(2_500_000)
            if "json" not in content_type.lower() and not raw.lstrip().startswith((b"{", b"[")):
                return None
            value = json.loads(raw.decode("utf-8-sig", errors="replace"))
            return value if isinstance(value, (dict, list)) else None
    except (HTTPError, URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError):
        return None


def _normalise(value: str) -> str:
    value = (value or "").casefold().replace("ё", "е")
    value = re.sub(r"\([^)]*\)|\[[^]]*\]", " ", value)
    value = re.sub(r"\b(feat\.?|featuring|ft\.?)\b.*$", " ", value)
    return re.sub(r"[^\w]+", "", value, flags=re.UNICODE)


def _metadata_matches(data: dict[str, Any], track: dict[str, Any]) -> bool:
    """Reject LRCLIB results that are not a credible title/artist/duration match."""
    wanted_title = _normalise(str(track.get("title", "")))
    wanted_artist = _normalise(str(track.get("artist", "")))
    got_title = _normalise(str(data.get("trackName") or data.get("name") or ""))
    got_artist = _normalise(str(data.get("artistName") or ""))
    if not wanted_title or not wanted_artist or not got_title or not got_artist:
        return False
    title_score = difflib.SequenceMatcher(None, wanted_title, got_title).ratio()
    artist_score = difflib.SequenceMatcher(None, wanted_artist, got_artist).ratio()
    artist_contained = wanted_artist in got_artist or got_artist in wanted_artist
    if title_score < 0.86 or (artist_score < 0.72 and not artist_contained):
        return False
    try:
        wanted_duration = float(track.get("duration") or 0)
        got_duration = float(data.get("duration") or 0)
        if wanted_duration > 0 and got_duration > 0 and abs(wanted_duration - got_duration) > 10:
            return False
    except (TypeError, ValueError):
        pass
    return True


def _is_non_lyric_line(text: str, title: str = "", artist: str = "") -> bool:
    clean = re.sub(r"\s+", " ", html.unescape(text or "")).strip()
    if not clean:
        return True
    if _CREDIT_LINE.match(clean):
        return True
    normal = _normalise(clean)
    title_n = _normalise(title)
    artist_n = _normalise(artist)
    if title_n and normal == title_n:
        return True
    if title_n and artist_n and (normal == title_n + artist_n or normal == artist_n + title_n):
        return True
    if re.fullmatch(r"[\W_♪♫♬]+", clean, flags=re.UNICODE):
        return True
    return False


def _validate_lines(
    lines: list[tuple[float, str]], duration: float, title: str, artist: str
) -> list[tuple[float, str]]:
    cleaned: list[tuple[float, str]] = []
    seen: set[tuple[int, str]] = set()
    max_time = duration + 12.0 if duration > 0 else float("inf")
    for stamp, text in sorted(lines, key=lambda item: item[0]):
        text = re.sub(r"\s+", " ", html.unescape(str(text or ""))).strip()
        try:
            stamp = float(stamp)
        except (TypeError, ValueError):
            continue
        if not text or not (0 <= stamp <= max_time):
            continue
        if _is_non_lyric_line(text, title, artist):
            continue
        key = (round(stamp * 1000), text.casefold())
        if key in seen:
            continue
        seen.add(key)
        cleaned.append((stamp, text))

    # A single isolated timestamp is too weak to trust as a song transcript.
    if len(cleaned) < 2:
        return []
    if duration > 0 and cleaned[-1][0] > duration + 12.0:
        return []
    return cleaned


_INLINE = re.compile(r"<(\d{1,3}:\d{2}(?:\.\d+)?)>")
_QRC_PART = re.compile(r"([^()]*)\((\d{1,9}),(\d{1,9})(?:,\d+)?\)")


def _remember(timing, stamp, lyric, parts, end=None):
    """Match provider spans to the actual normalized line, using Qt UTF-16 offsets."""
    if timing is None:
        return
    line = re.sub(r"\s+", " ", html.unescape(lyric)).strip()
    ranges = []
    cursor = 0
    units = lambda n: len(line[:n].encode("utf-16-le")) // 2
    for start, finish, fragment in parts:
        piece = re.sub(r"\s+", " ", html.unescape(fragment)).strip()
        if not piece or start is None or not stamp-0.1 <= start <= stamp+300:
            continue
        pos = line.find(piece, cursor)
        if pos < 0 or (ranges and start < ranges[-1][0]):
            continue
        cursor = pos + len(piece)
        ranges.append((start, units(pos), units(cursor)))
        if finish is not None and start < finish <= stamp+300:
            end = max(end or 0, finish)
    if ranges or end:
        timing[str(round(stamp*1000))] = dict(text=line, words=ranges, end=end)


def parse_lrc(text: str, duration: float, title: str, artist: str, timing=None) -> list[tuple[float, str]]:
    """Parse LRC only. Plain text and untimed lines naturally produce no result."""
    parsed: list[tuple[float, str]] = []
    for raw_line in (text or "").splitlines():
        matches = list(_LRC_TIME.finditer(raw_line))
        if not matches:
            continue
        raw = _LRC_TIME.sub("", raw_line).strip()
        tags = list(_INLINE.finditer(raw))
        lyric = _INLINE.sub("", raw).strip()
        if not lyric or lyric.startswith("["):
            continue
        for match in matches:
            minutes = int(match.group(1))
            seconds = int(match.group(2))
            fraction = (match.group(3) or "0").ljust(3, "0")[:3]
            stamp = minutes * 60 + seconds + int(fraction) / 1000.0
            parsed.append((stamp, lyric))
            if tags:
                parts = [(_parse_ttml_time(tag[1]), None, raw[tag.end():tags[i+1].start() if i+1<len(tags) else None])
                         for i, tag in enumerate(tags)]
                _remember(timing, stamp, lyric, parts, parts[-1][0] if not parts[-1][2].strip() else None)
    return _validate_lines(parsed, duration, title, artist)


def _parse_ttml_time(value: str | None) -> float | None:
    if not value:
        return None
    value = value.strip()
    try:
        if value.endswith("ms"):
            return float(value[:-2]) / 1000.0
        if value.endswith("s"):
            return float(value[:-1])
        if ":" in value:
            parts = value.split(":")
            if len(parts) == 3:
                return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
            if len(parts) == 2:
                return int(parts[0]) * 60 + float(parts[1])
        return float(value)
    except (TypeError, ValueError):
        return None


def parse_ttml(text: str, duration: float, title: str, artist: str, timing=None) -> list[tuple[float, str]]:
    if not text:
        return []
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return []
    parsed: list[tuple[float, str]] = []
    for element in root.iter():
        if element.tag.rsplit("}", 1)[-1].lower() != "p":
            continue
        stamp = _parse_ttml_time(element.attrib.get("begin"))
        if stamp is None:
            continue
        # TTML p-elements are timed lines; nested spans provide syllable/word timing.
        lyric = "".join(element.itertext())
        lyric = re.sub(r"\s+", " ", lyric).strip()
        if lyric:
            parsed.append((stamp, lyric))
            parts = [(_parse_ttml_time(span.get("begin")), _parse_ttml_time(span.get("end")),
                      "".join(span.itertext())) for span in element.iter()
                     if span is not element and span.get("begin") and not len(span)]
            _remember(timing, stamp, lyric, parts, _parse_ttml_time(element.get("end")))
    return _validate_lines(parsed, duration, title, artist)


def parse_qrc(text: str, duration: float, title: str, artist: str, timing=None) -> list[tuple[float, str]]:
    """Extract line timing from QQ's QRC XML. Preserve timed fragments when present."""
    if not text:
        return []
    body = ""
    try:
        root = ET.fromstring(text)
        for element in root.iter():
            if element.tag.rsplit("}", 1)[-1] == "Lyric_1":
                body = element.attrib.get("LyricContent", "")
                if body:
                    break
    except ET.ParseError:
        # Some gateways return the QRC body without its XML envelope.
        body = text
    body = html.unescape(body)
    parsed: list[tuple[float, str]] = []
    # QRC stores the body in an XML attribute. XML parsers normalise literal
    # newlines in attributes to spaces, so parse line headers globally rather
    # than relying on splitlines(). Word timestamps use parentheses and do not
    # collide with the [lineStart,lineDuration] headers.
    for match in _QRC_LINE.finditer(body):
        start_ms = int(match.group(1))
        line_text = _QRC_WORD_TIME.sub("", match.group(3)).strip()
        if line_text:
            parsed.append((start_ms / 1000.0, line_text))
            parts = [(int(m[2])/1000, (int(m[2])+int(m[3]))/1000, m[1])
                     for m in _QRC_PART.finditer(match[3])]
            _remember(timing, start_ms/1000, line_text, parts, (start_ms+int(match[2]))/1000)
    return _validate_lines(parsed, duration, title, artist)


def has_word_timing(timing):
    """Ignore end-only metadata and spans with identical timestamps."""
    if not isinstance(timing, dict):
        return False
    for row in timing.values():
        words = row.get("words") if isinstance(row, dict) else None
        if isinstance(words, (list, tuple)) and len(words) >= 2:
            if len({word[0] for word in words if isinstance(word, (list, tuple))
                    and len(word) >= 3 and isinstance(word[0], (float, int))}) > 1:
                return True
    return False


def _same_record(track, artist, title, seconds):
    def primary(value):
        return re.split(r"\s*(?:,|;| & | feat\.? | ft\.? )\s*", value, 1, re.I)[0]

    def version(value):
        return set(re.findall(r"\b(?:live|remix|cover|acoustic|karaoke|instrumental|ремикс|кавер|концерт|караоке|минус)\b", value.casefold()))

    return (version(title) == version(track["title"])
            and _normalise(title) == _normalise(track["title"])
            and _normalise(primary(artist)) == _normalise(primary(track["artist"]))
            and (not track.get("duration") or abs(float(track["duration"])-float(seconds)) <= 5))


def _vk_call(method, token, **params):
    body = urlencode(dict(params, access_token=token, v="8.154")).encode()
    request = Request("https://api.vk.ru/method/"+method, data=body,
                      headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=2) as response:
        return json.loads(response.read(2_500_000)).get("response") or {}


def _russian_lookup(name, track, query, duration, cancelled):
    title, artist = track["title"], track["artist"]
    timing = {}
    if name == "Яндекс Музыка":
        from yandex_music import Client
        client = Client(os.environ["RMP_YANDEX_TOKEN"])
        results = client.search(query, type_="track", timeout=2)
        for item in (results.tracks.results or [])[:8]:
            if cancelled():
                return None
            if not _same_record(track, item.artists[0].name, item.title + (" ("+item.version+")" if item.version else ""), item.duration_ms/1000):
                continue
            data = client.tracks_lyrics(item.id, format_="LRC", timeout=2)
            if data and not cancelled() and data.download_url.startswith("https://"):
                raw = client.request.retrieve(data.download_url, timeout=2)
                lines = parse_lrc(raw.decode("utf-8-sig"), duration, title, artist, timing)
                if lines:
                    return name, lines, timing
            break
    elif name == "VK Музыка":
        token = os.environ["RMP_VK_TOKEN"]
        items = _vk_call("audio.search", token, q=query, count=8).get("items", [])
        for item in items[:8]:
            if cancelled():
                return None
            if not _same_record(track, item["artist"], item["title"], item["duration"]):
                continue
            data = _vk_call("audio.getLyrics", token, audio_id=f"{item['owner_id']}_{item['id']}")
            stamps = data.get("lyrics", {}).get("timestamps") or []
            scale = 1000 if any(float(t["begin"]) > (duration or 3600)+12 for t in stamps) else 1
            rows = [(float(t["begin"])/scale, t["line"]) for t in stamps]
            lines = _validate_lines(rows, duration, title, artist)
            if lines:
                return name, lines, timing
            break
    else:
        matches = _get_json(LRCLIB_BASE+"/api/search", {"q": query}, timeout=3)
        best = None
        for item in matches if isinstance(matches, list) else []:
            if not item.get("syncedLyrics") or not _same_record(track, item["artistName"], item["trackName"], item["duration"]):
                continue
            timing = {}
            lines = parse_lrc(item["syncedLyrics"], duration, title, artist, timing)
            if lines:
                best = (name, lines, timing)
                if has_word_timing(timing):
                    return best
        return best
    return None


def fetch_synced_lyrics(track: dict[str, Any], cancelled=lambda: False, preview=None) -> dict[str, Any]:
    """Offer the first usable lines while richer karaoke data is in flight."""
    title = str(track.get("title") or "").strip()
    artist = str(track.get("artist") or "").strip()
    album = str(track.get("album") or "").strip()
    try:
        duration = float(track.get("duration") or 0)
    except (TypeError, ValueError):
        duration = 0.0

    result: dict[str, Any] = {
        "signature": track.get("signature", ""),
        "synced": [],
        "timing": {},
        "found": False,
        "instrumental": False,
        "source": "",
        "error": "",
        "attempted": [],
    }
    if not title or not artist:
        result["error"] = "Недостаточно данных о композиции для поиска текста."
        return result

    duration_param = str(max(0, int(round(duration))))
    better_params = {"s": title, "a": artist, "al": album, "d": duration_param}

    # 1. LRCLIB — exact track signature; syncedLyrics only.
    lrclib_params: dict[str, Any] = {"track_name": title, "artist_name": artist}
    if album:
        lrclib_params["album_name"] = album
    if 1 <= duration <= 3600:
        lrclib_params["duration"] = int(round(duration))
    providers = (
        ("LRCLIB", LRCLIB_BASE + "/api/get", lrclib_params, "syncedLyrics", parse_lrc),
        ("Better Lyrics / TTML", BETTER_LYRICS_BASE + "/getLyrics", better_params, "ttml", parse_ttml),
        ("KuGou", BETTER_LYRICS_BASE + "/kugou/getLyrics", better_params, "lyrics", parse_lrc),
        ("QQ Music", BETTER_LYRICS_BASE + "/qq/getLyrics", better_params, "lyrics", parse_qrc),
    )

    query = re.split(r",|;| & | feat[.]? ", artist, 1, re.I)[0]+" "+re.split(r"[(\[]| feat[.]? ", title, 1, re.I)[0].strip()
    query = query.replace("ё", "е").replace("Ё", "Е")

    def resolve(provider):
        if cancelled():
            return None
        if len(provider) == 1:
            return _russian_lookup(provider[0], track, query, duration, cancelled)
        name, url, params, field, parse = provider
        data = _get_json(url, params, timeout=4.0)
        if not data or data.get("instrumental"):
            return None
        if name == "LRCLIB" and not _metadata_matches(data, track):
            return None
        if name == "Better Lyrics / TTML" and data.get("score") is not None and float(data["score"]) < .8:
            return None
        timing = {}
        lines = parse(data.get(field) or "", duration, title, artist, timing)
        return (name, lines, timing) if lines else None

    karaoke = bool(track.get("karaoke"))
    if track.get("upgrade"):
        groups = ((providers[1], providers[3]),)
    elif karaoke:
        # TTML and QRC are the primary candidates. LRCLIB can display
        # lines immediately while they complete, or win with enhanced LRC.
        groups = ((providers[1], providers[3], providers[0]), (providers[2],))
    else:
        groups = (providers[:2], providers[2:])
    if not track.get("upgrade") and re.search("[А-Яа-яЁё]", artist+title):
        extras = [("LRCLIB Search",)]
        for label, key in (("Яндекс Музыка", "RMP_YANDEX_TOKEN"), ("VK Музыка", "RMP_VK_TOKEN")):
            if os.environ.get(key):
                extras.append((label,))
        groups = (groups[0], tuple(extras)+groups[1])
    for group in groups:
        if cancelled():
            return result
        result["attempted"].extend(item[0] for item in group)
        jobs = {_LOOKUPS.submit(resolve, item) for item in group}
        deadline = time.monotonic() + 4.5
        best = None
        try:
            while jobs and time.monotonic() < deadline:
                if cancelled():
                    return result
                ready, jobs = wait(jobs, timeout=.06, return_when=FIRST_COMPLETED)
                for job in ready:
                    try:
                        match = job.result()
                    except Exception:
                        continue
                    if match:
                        if has_word_timing(match[2]):
                            result.update(source=match[0], synced=match[1], timing=match[2], found=True)
                            return result
                        if best is None:
                            best = match
                            if karaoke and jobs and preview and not track.get("upgrade"):
                                preview(dict(result, source=match[0], synced=match[1],
                                             timing=match[2], found=True))
                        if not karaoke:
                            deadline = min(deadline, time.monotonic()+.18)
        finally:
            for job in jobs:
                job.cancel()
        if best:
            result.update(source=best[0], synced=best[1], timing=best[2], found=True)
            return result
    result["error"] = "Синхронизированный текст не найден."
    return result


_LOOKUPS = ThreadPoolExecutor(max_workers=4, thread_name_prefix="lyrics")
