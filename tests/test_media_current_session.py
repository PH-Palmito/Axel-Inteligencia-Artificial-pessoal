import unittest
from types import SimpleNamespace
from unittest.mock import patch

from tools import media_tools


class CurrentMediaSessionTests(unittest.TestCase):
    def test_play_uses_current_session_without_toggle_or_keypress(self):
        with patch.object(media_tools, "_run_powershell", return_value=SimpleNamespace(returncode=0, stdout="__OK__")) as run, patch.object(media_tools, "_tap") as tap:
            self.assertIn("Reproducao solicitada", media_tools.media_play())
            script = run.call_args.args[0]
            self.assertIn("$manager.GetCurrentSession()", script)
            self.assertIn('$action = "play"', script)
            self.assertIn("if (-not $accepted)", script)
            tap.assert_not_called()

    def test_missing_session_does_not_toggle_or_report_success(self):
        with patch.object(media_tools, "_run_powershell", return_value=SimpleNamespace(returncode=0, stdout="__NO_SESSION__")), patch.object(media_tools, "_tap") as tap:
            self.assertIn("Nao consegui", media_tools.media_play())
            tap.assert_not_called()

    def test_pause_requests_pause(self):
        with patch.object(media_tools, "_targeted_media_session", return_value=True) as session:
            self.assertIn("Pausa solicitada", media_tools.media_pause())
            session.assert_called_once_with("current", "pause")
