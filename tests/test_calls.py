# SPDX-License-Identifier: GPL-3.0-or-later
"""Calls on a computer that lacks the parts for pictures, or all of them.

    python3 -m unittest tests.test_calls
"""

import os
import sys
import unittest
from unittest import mock

import gi

gi.require_version("Gtk", "3.0")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from sona_telegram import callengine, calls, callwindow  # noqa: E402

LACKS = "Pictures need parts of GStreamer that this computer does not have."


class NoPicturesTest(unittest.TestCase):
    def setUp(self):
        for what, name, value in ((calls.callsounds, "Sounds", mock.MagicMock()), (calls.awake, "Awake", mock.MagicMock()),
                                  (calls, "engine", lambda: callengine), (callengine, "sees", lambda: False),
                                  (callengine, "missing", lambda: []), (calls.Calls, "begin", lambda _self: None)):
            patch = mock.patch.object(what, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.app, self.account = mock.MagicMock(), mock.MagicMock()
        self.calls = calls.Calls(self.app)

    def test_a_video_call(self):
        """Nobody is called, instead of saying that the camera is on."""
        self.calls.call(self.account, 5, video=True)
        self.assertIsNone(self.calls.now)
        self.account.client.request.assert_not_called()
        self.app.tell.assert_called_once_with(LACKS)

    def test_answer_with_camera(self):
        """The call is taken, without a picture."""
        self.calls.now = calls.Call(self.account, 5, False, 7, video=True)
        self.calls.answer(shows=True)
        self.assertFalse(self.calls.now.shows)
        self.assertEqual(self.account.client.request.call_args[0][0]["@type"], "acceptCall")
        self.app.tell.assert_called_once_with(LACKS)

    def test_no_gstreamer(self):
        """The settings of calls open all the same."""
        with mock.patch.object(callengine, "Gst", None):
            self.assertEqual(callwindow.devices(), {"camera": []})


if __name__ == "__main__":
    unittest.main()
