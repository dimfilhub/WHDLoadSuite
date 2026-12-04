"""Download selected is only available when there is something to download."""
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest import mock

from common.settings import Settings
from tabs.downloader import tab as downloader_tab
from tests.helpers import reset_root, shared_root

ROOT = shared_root()


def tearDownModule():
    reset_root()


@unittest.skipIf(ROOT is None, "no display")
class DownloadButtonTest(unittest.TestCase):
    def test_it_needs_a_connection_and_a_tick(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(downloader_tab, "Settings", lambda: Settings(Path(tmp) / "s.json")):
                tab = downloader_tab.DownloaderTab(ROOT, tk.StringVar(master=ROOT, value=tmp))
            self.addCleanup(tab.destroy)

            def state():
                return str(tab.actions.download_btn.cget("state"))

            tab.connected = True
            tab.update_total()
            self.assertEqual(state(), "disabled")           # nothing ticked
            tab.tree.checked.add("x")
            with mock.patch.object(tab.tree, "top_items", return_value=[]), mock.patch.object(tab.sizer, "start"):
                tab.update_total()
                self.assertEqual(state(), "normal")
                tab.tree.checked.clear()
                tab.update_total()
                self.assertEqual(state(), "disabled")

            host = tab.connection._form[0]
            self.assertEqual(host.winfo_manager(), "")       # connected: the form is folded away
            bar = tab.progress._overall
            self.assertEqual(bar.winfo_manager(), "")        # nothing downloading: no bars
            tab.set_busy(True)
            self.assertEqual(bar.winfo_manager(), "pack")
            tab.set_busy(False)
            self.assertEqual(bar.winfo_manager(), "")
            tab.connected = False
            tab.update_state()
            self.assertEqual(host.winfo_manager(), "grid")
