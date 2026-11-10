"""Whole-app check that does not care how the code is organised into folders: the main window builds all
five tabs. (The command line is tested in tests/amigaexec/test_cli.py.)"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


WINDOW_SCRIPT = """
import json, sys, tkinter as tk
sys.path.insert(0, sys.argv[1])
import gui
out = {}
def fake_mainloop(root):
    notebook = next(w for w in root.winfo_children() if w.winfo_class() == "TNotebook")
    out["tabs"] = [notebook.tab(i, "text") for i in range(notebook.index("end"))]
    out["selected"] = notebook.tab(notebook.select(), "text")
    out["title"] = root.title()
    out["menu"] = bool(root.cget("menu"))
    out["minsize"] = list(root.minsize())
    menubar = root.nametowidget(root.cget("menu"))
    out["menus"] = [menubar.entrycget(i, "label") for i in range(menubar.index("end") + 1)]
    settings_menu = root.nametowidget(menubar.entrycget(0, "menu"))
    out["settings_items"] = [settings_menu.entrycget(i, "label") for i in range(settings_menu.index("end") + 1)]
    for index in (0, 0, 1, 2):                                 # Browser… twice: still a single window
        settings_menu.invoke(index)
    root.update()
    out["settings_windows"] = sorted(w.title() for w in root.winfo_children() if w.winfo_class() == "Toplevel")
    for w in [w for w in root.winfo_children() if w.winfo_class() == "Toplevel"]:
        w.destroy()
    gui.show_help(root)
    gui.show_about(root)
    root.update()
    helps = [w for w in root.winfo_children() if w.winfo_class() == "Toplevel" and w.title().endswith("Help")]
    out["help_pages"] = len(helps[0].pages)
    out["help_map"] = gui.HELP_PAGES

    def texts(widget):
        for child in widget.winfo_children():
            if isinstance(child, tk.Text):
                yield child.get("1.0", "end")
            yield from texts(child)
    out["help_and_about"] = "\\n".join(texts(root))
    root.destroy()
tk.Tk.mainloop = fake_mainloop
gui.main()
print(json.dumps(out))
"""


class MainWindowTest(unittest.TestCase):
    def test_builds_all_tabs_in_order(self):
        """Runs gui.main() in a fresh process: on macOS, creating a throw-away Tk window first (as a
        display check) crashes the real one, and a fresh process also keeps this test isolated."""
        with tempfile.TemporaryDirectory() as home:
            # keep the per-user settings (last image, FTP login...) out of the test
            env = {**os.environ, "HOME": home, "XDG_CONFIG_HOME": home, "APPDATA": home}
            result = subprocess.run([sys.executable, "-c", WINDOW_SCRIPT, str(ROOT)], env=env, cwd=home,
                                    capture_output=True, text=True, timeout=120)
        if "couldn't connect to display" in result.stderr or "no display name" in result.stderr:
            self.skipTest("no display available")
        self.assertEqual(result.returncode, 0, result.stderr)
        seen = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertEqual(seen["tabs"], ["Browser", "Builder", "Downloader", "HDCommander (experimental)"])
        self.assertEqual(set(seen["help_map"]), set(seen["tabs"]))     # F1 knows the Help page of every tab
        self.assertEqual(seen["menus"], ["Settings", "Help"])
        self.assertEqual(seen["settings_items"], ["Browser…", "Builder…", "Amiberry…"])
        self.assertEqual(seen["settings_windows"], ["Amiberry settings", "Browser settings", "Builder settings"])
        self.assertEqual(seen["selected"], "Browser")            # the app starts on the Browser tab
        self.assertTrue(seen["title"].startswith("WHDLoadSuite v"))
        self.assertTrue(seen["menu"])
        self.assertGreaterEqual(seen["minsize"][0], 640)    # at least the base width; the Browser adds what its button row needs (its own tests check that)
        self.assertLess(seen["minsize"][0], 1000)           # ...but not the single 1600-point row it used to need
        text = seen["help_and_about"]
        self.assertIn("Welcome to WHDLoadSuite", text)                 # the Help opens on its first page
        self.assertIn("WHDLoadSuite runs WHDLoad", text)               # and the About window opened too
        self.assertEqual(seen["help_pages"], 25)                       # the contents tree is filled in


if __name__ == "__main__":
    unittest.main()


REPORT_SCRIPT = """
import json, sys, tkinter as tk
from unittest import mock
sys.path.insert(0, sys.argv[1])
import gui
from common.updates import Release
root = tk.Tk()
class S:
    skipped_version = ""
    saved = 0
    def save_settings(self): self.saved += 1
s = S()
shown = []
def fake_choose(parent, title, msg, buttons, **kw):
    shown.append(("choose", msg)); return answer[0]
def fake_message(parent, title, text, **kw):
    shown.append(("message", text))
answer = ["later"]
out = {}
with mock.patch.object(gui, "choose", fake_choose), mock.patch.object(gui, "message", fake_message), \\
        mock.patch.object(gui.webbrowser, "open") as opened:
    new = Release("9.0.0", "https://github.com/x/y/releases/tag/v9.0.0", "notes")
    same = Release(gui.VERSION, "https://x", "")
    gui.report_update(root, s, same, None, manual=False); out["auto_same"] = len(shown)
    gui.report_update(root, s, None, "offline", manual=False); out["auto_error"] = len(shown)
    gui.report_update(root, s, same, None, manual=True); out["manual_same"] = shown[-1][0]
    gui.report_update(root, s, None, "offline", manual=True); out["manual_error"] = shown[-1][0]
    n = len(shown)
    gui.report_update(root, s, new, None, manual=False); out["auto_new"] = len(shown) - n
    answer[0] = "open"
    gui.report_update(root, s, new, None, manual=False); out["opened"] = opened.call_args[0][0]
    answer[0] = "skip"
    gui.report_update(root, s, new, None, manual=False); out["skipped"] = s.skipped_version
    n = len(shown)
    gui.report_update(root, s, new, None, manual=False); out["auto_after_skip"] = len(shown) - n
    gui.report_update(root, s, new, None, manual=True); out["manual_after_skip"] = len(shown) - n
root.destroy()
print(json.dumps(out))
"""


class UpdateReportTest(unittest.TestCase):
    def test_what_the_user_is_told(self):
        with tempfile.TemporaryDirectory() as home:
            env = {**os.environ, "HOME": home, "XDG_CONFIG_HOME": home, "APPDATA": home}
            result = subprocess.run([sys.executable, "-c", REPORT_SCRIPT, str(ROOT)], env=env, cwd=home,
                                    capture_output=True, text=True, timeout=120)
        if "couldn't connect to display" in result.stderr or "no display name" in result.stderr:
            self.skipTest("no display available")
        self.assertEqual(result.returncode, 0, result.stderr)
        seen = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertEqual((seen["auto_same"], seen["auto_error"]), (0, 0))      # automatic checks stay quiet
        self.assertEqual((seen["manual_same"], seen["manual_error"]), ("message", "message"))
        self.assertEqual(seen["auto_new"], 1)
        self.assertTrue(seen["opened"].endswith("v9.0.0"))
        self.assertEqual(seen["skipped"], "9.0.0")
        self.assertEqual(seen["auto_after_skip"], 0)                          # a skipped version is not shown again...
        self.assertEqual(seen["manual_after_skip"], 1)                        # ...unless the user asks
