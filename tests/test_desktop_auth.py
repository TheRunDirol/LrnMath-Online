"""Desktop sign-in uses the same dialog and keeps failed login on that dialog."""
import os
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QDialog

from ui.online_auth import OnlineAuthDialog
from ui.startup_splash import StartupSplash


class FakeAuthClient:
    auth_configured = True
    website_url = "https://example.test"

    def __init__(self, fail=False): self.fail = fail
    def sign_in(self, email, password):
        if self.fail: raise ValueError("Bad credentials")
    def get_profile(self, cache=False): return {"onboarding_completed": True}
    def reset_password(self, email): return None


class DesktopAuthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.app = QApplication.instance() or QApplication([])

    def pump_until(self, predicate):
        limit = time.monotonic() + 3
        while not predicate() and time.monotonic() < limit:
            self.app.processEvents(); time.sleep(0.01)
        self.assertTrue(predicate())

    def test_bad_login_stays_on_dialog(self):
        dialog = OnlineAuthDialog(FakeAuthClient(fail=True))
        dialog.email.setText("test@example.test"); dialog.password.setText("wrong")
        dialog._login()
        self.pump_until(lambda: "Не удалось завершить вход" in dialog.status.text())
        self.assertEqual(dialog.result(), QDialog.DialogCode.Rejected)
        self.assertTrue(dialog.login.isEnabled())
        dialog.close()

    def test_success_fades_then_accepts(self):
        dialog = OnlineAuthDialog(FakeAuthClient())
        dialog.show()
        dialog.email.setText("test@example.test"); dialog.password.setText("secret")
        dialog._login()
        self.pump_until(lambda: dialog.result() == QDialog.DialogCode.Accepted)
        self.assertEqual(dialog.password.text(), "")
        dialog.close()

    def test_splash_waits_for_actual_call(self):
        splash = StartupSplash(); splash.show()
        self.assertEqual(splash.call(lambda: "profile-ready"), "profile-ready")
        splash.close()


if __name__ == "__main__": unittest.main()
