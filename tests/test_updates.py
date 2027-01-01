"""Check startup release detection without opening a browser or contacting GitHub."""

import unittest
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication, QUrl
from PySide6.QtNetwork import QNetworkReply, QNetworkRequest

import updates
from app_info import APP_VERSION


REPO = "https://github.com/Holodechik/RE-MediaOverlay"
TAG = REPO + "/releases/tag/"
RELATIVE_TAG = "/Holodechik/RE-MediaOverlay/releases/tag/"
NEXT = "v" + str(int(APP_VERSION.split(".")[0]) + 1) + ".0.0"


class Versions(unittest.TestCase):
    def test_stable_versions(self):
        for tag in ("2.0", "V1.10.0", "v1.2.1", "1.2.0.1"):
            for prefix in (TAG, RELATIVE_TAG):
                with self.subTest(tag=tag, prefix=prefix):
                    self.assertEqual(updates.newer_release(prefix + tag, "1.2.0"), TAG + tag)

    def test_equal_or_older(self):
        for tag in ("v1.2", "V1.2.0", "1.2.0.0", "1.1.99", "0.99.99.9"):
            self.assertIsNone(updates.newer_release(TAG + tag, "1.2.0"), tag)
        self.assertIsNone(updates.newer_release(TAG + "1.9.0", "1.10.0"))

    def test_allow_only_release_pages_for_this_project(self):
        invalid = (
            "", TAG, TAG + "2", TAG + "2.1.3.4.5", TAG + "2..1", TAG + "v2.1-beta",
            TAG + "v2.1.0-rc.1", TAG + "3.0?next=bad", TAG + "3.0#fragment",
            TAG + "3.0/", TAG + "3.0/asset.exe", TAG + "3.0%2Fasset",
            TAG.replace("https:", "http:") + "3.0",
            TAG.replace("github.com", "example.org") + "3.0",
            TAG.replace("Holodechik", "DifferentOwner") + "3.0",
            TAG.replace("RE-MediaOverlay", "AnotherApp") + "3.0",
            "//github.com" + RELATIVE_TAG + "3.0", REPO + "/releases/download/v3.0",
            "https://github.com/login",
        )
        for location in invalid:
            self.assertIsNone(updates.newer_release(location, "1.2.0"), location)


class Reply(QNetworkReply):
    """In-memory reply with Qt's actual header handling and completion signals."""

    aborted = False

    def readData(self, size):
        return b""

    def abort(self):
        self.aborted = True
        self.complete(error=QNetworkReply.NetworkError.OperationCanceledError)

    def complete(self, status=None, location=None, error=None):
        if status is not None:
            self.setAttribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute, status)
        if location is not None:
            self.setRawHeader(b"Location", location.encode("ascii"))
        if error is not None:
            self.setError(error, "offline")
            self.errorOccurred.emit(error)
        self.setFinished(True)
        self.finished.emit()


class StartupCheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def setUp(self):
        manager = self.enterContext(patch.object(updates, "QNetworkAccessManager"))
        self.head = manager.return_value.head
        self.reply = self.head.return_value = Reply()
        self.open_url = self.enterContext(patch.object(updates.QDesktopServices, "openUrl", return_value=True))
        self.check = updates.StartupUpdateCheck(self.app)
        self.addCleanup(self.check.stop)
        self.check.start()
        self.check.start()
        self.head.assert_called_once()
        request = self.head.call_args.args[0]
        self.assertEqual(request.url().toString(), REPO + "/releases/latest")
        self.assertEqual(request.attribute(QNetworkRequest.Attribute.RedirectPolicyAttribute),
                         QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        self.open_url.assert_not_called()

    def test_newer_opens_once(self):
        self.reply.complete(302, RELATIVE_TAG + NEXT)
        self.check.start()
        self.head.assert_called_once()
        self.open_url.assert_called_once_with(QUrl(TAG + NEXT))

    def test_absolute_redirect(self):
        self.reply.complete(307, TAG + NEXT)
        self.open_url.assert_called_once_with(QUrl(TAG + NEXT))

    def test_shutdown_before_scheduled_start(self):
        cancelled = updates.StartupUpdateCheck(self.app)
        cancelled.stop()
        cancelled.start()
        self.head.assert_called_once()
        self.open_url.assert_not_called()

    def test_current(self):
        self.reply.complete(302, TAG + "v" + APP_VERSION)
        self.open_url.assert_not_called()

    def test_older(self):
        self.reply.complete(302, TAG + "v0.1.0")
        self.open_url.assert_not_called()

    def test_offline(self):
        self.reply.complete(error=QNetworkReply.NetworkError.HostNotFoundError)
        self.open_url.assert_not_called()

    def test_cancel_with_late_result(self):
        self.check.stop()
        self.assertTrue(self.reply.aborted)
        self.reply.complete(302, TAG + NEXT)
        self.check.start()
        self.head.assert_called_once()
        self.open_url.assert_not_called()

    def test_protected_release(self):
        self.reply.complete(302, "https://github.com/login?return_to=%2FHolodechik")
        self.open_url.assert_not_called()

    def test_failed_request_with_location(self):
        self.reply.complete(403, TAG + NEXT)
        self.open_url.assert_not_called()

    def test_malformed_header(self):
        self.reply.setRawHeader(b"Location", TAG.encode("ascii") + b"v99.1\xff")
        self.reply.complete(302)
        self.open_url.assert_not_called()

    def test_no_redirect(self):
        self.reply.complete(200)
        self.open_url.assert_not_called()


if __name__ == "__main__":
    unittest.main()
