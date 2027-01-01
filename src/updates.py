"""Check GitHub's public Latest link once per primary process, without a login."""

import logging
import re

from PySide6.QtCore import QObject, QTimer, QUrl, Slot
from PySide6.QtGui import QDesktopServices
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from app_info import APP_VERSION, PROJECT_URL


LATEST = PROJECT_URL + "/releases/latest"
_TAG = PROJECT_URL + "/releases/tag/"
_STABLE = re.compile(r"[vV]?([0-9]{1,8}(?:\.[0-9]{1,8}){1,3})")


def _version(text):
    match = _STABLE.fullmatch(text)
    if match:
        parts = tuple(map(int, match[1].split(".")))
        return parts + (0,) * (4 - len(parts))
    return None


def newer_release(location: str, current: str = APP_VERSION) -> str | None:
    """Open only a numeric release of this project, never an arbitrary redirect."""
    if location.startswith("/"):
        location = "https://github.com" + location
    if not location.startswith(_TAG):
        return None
    tag = location[len(_TAG):]
    latest, installed = _version(tag), _version(current)
    if latest is None or installed is None or latest <= installed:
        return None
    return _TAG + tag


class StartupUpdateCheck(QObject):
    def __init__(self, parent):
        super().__init__(parent)
        self._started = False
        self._network = None
        self._reply = None
        self._timeout = QTimer(self)
        self._timeout.setSingleShot(True)
        self._timeout.timeout.connect(self.stop)

    @Slot()
    def start(self):
        if self._started:
            return
        self._started = True
        # HEAD only. Never download the HTML or assets and never send the
        # current track, logs, Git credentials or machine identifiers.
        request = QNetworkRequest(QUrl(LATEST))
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        request.setRawHeader(b"User-Agent", b"RE-MediaOverlay")
        request.setRawHeader(b"Cache-Control", b"no-cache")
        self._network = QNetworkAccessManager(self)
        self._reply = self._network.head(request)
        self._reply.finished.connect(self._finished)
        self._timeout.start(8000)

    @Slot()
    def _finished(self):
        reply = self._reply
        if reply is None:
            return
        self._timeout.stop()
        self._reply = None
        try:
            status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            if reply.error() != QNetworkReply.NetworkError.NoError or status not in (301, 302, 303, 307, 308):
                return
            url = newer_release(bytes(reply.rawHeader("Location")).decode("ascii", "replace"))
            if url and not QDesktopServices.openUrl(QUrl(url)):
                logging.warning("Could not open the new release in the default browser")
        finally:
            self._network.deleteLater()
            self._network = None

    @Slot()
    def stop(self):
        self._started = True  # A scheduled start must not run during shutdown.
        self._timeout.stop()
        if self._reply is not None:
            reply, self._reply = self._reply, None
            reply.abort()
            self._network.deleteLater()
            self._network = None
