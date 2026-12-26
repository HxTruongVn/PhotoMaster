"""Exercise both Windows listeners without sending real system keystrokes."""
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from photomaster.photoshop import hotkeys as keys


class Shortcuts(unittest.TestCase):
    def test_shift_up_first_never_exports(self):
        edge = keys.F2Edge()
        actions = [
            edge.sample(True, True, False),  # key held at startup
            edge.sample(True, False, False),
            edge.sample(False, False, False),
            edge.sample(True, True, False),
            edge.sample(True, False, False),
            edge.sample(False, False, False),
            edge.sample(True, False, True),  # Ctrl/Alt/Win
            edge.sample(True, False, False),
            edge.sample(False, False, False),
            edge.sample(True, False, False),
            edge.sample(True, False, False),
        ]
        self.assertEqual(list(filter(None, actions)), ["show", "export"])

    def test_reopen_only_with_photoshop_in_front(self):
        guard = Mock()
        api = Mock()
        api.GetLastError.return_value = 0
        gui = Mock()
        gui.FindWindow.return_value = 0
        events = Mock()
        events.CreateMutex.return_value = guard
        host = Mock()
        host._is_photoshop_running.return_value = True
        with (
            patch.dict(sys.modules, {
                "win32api": api, "win32gui": gui, "win32event": events,
                "winerror": SimpleNamespace(ERROR_ALREADY_EXISTS=183),
                "photomaster.photoshop.windows_host": host,
            }),
            patch.object(keys.time, "sleep"),
            patch.object(keys, "read_action", side_effect=["export", "show", "show"]) as read,
            patch.object(keys, "foreground_allowed", side_effect=[False, True]),
            patch.object(keys, "spawn") as start,
        ):
            self.assertEqual(keys.wait_for_reopen(), 0)
            self.assertEqual(read.call_count, 3)
            start.assert_called_once_with("--photoshop")
            guard.Close.assert_called_once()
            start.reset_mock()
            host._is_photoshop_running.return_value = False
            self.assertEqual(keys.wait_for_reopen(), 0)
            host._is_photoshop_running.return_value = True
            gui.FindWindow.return_value = 555
            self.assertEqual(keys.wait_for_reopen(), 0)
            start.assert_not_called()

    def test_no_listener_on_shift_close_or_without_ps(self):
        host = Mock()
        with (
            patch.dict(sys.modules, {"photomaster.photoshop.windows_host": host}),
            patch.object(keys, "spawn") as start,
        ):
            host._is_photoshop_running.return_value = False
            keys.after_close()
            host._is_photoshop_running.return_value = True
            with patch.object(keys, "_skip_listener", False):
                keys.skip_listener()
                keys.after_close()
            start.assert_not_called()
            keys.after_close()
            start.assert_called_once_with("--wait-shift-f2")
