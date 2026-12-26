"""Real desktop GUI driver for StatFlow P3 (GLFW/ImGui) via Win32 SendInput-like mouse events.

No mock: launches the actual StatFlow.exe, finds its window, moves it to (0,0), clicks real
ImGui buttons using coordinates measured from the app's own rendered screenshots, and saves
screen captures + snapshots of live_runs files after each step.
"""
import ctypes
from ctypes import wintypes
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from PIL import ImageGrab

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
try:
    user32.SetProcessDPIAware()
except Exception:
    pass

SW_RESTORE = 9
SW_SHOW = 5
HWND_TOP = 0
HWND_TOPMOST = -1
HWND_NOTOPMOST = -2
SWP_NOSIZE = 0x0001
SWP_SHOWWINDOW = 0x0040
SWP_NOZORDER = 0x0004
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
VK_MENU = 0x12
KEYEVENTF_KEYUP = 0x0002


class RECT(ctypes.Structure):
    _fields_ = [("left", wintypes.LONG), ("top", wintypes.LONG),
                ("right", wintypes.LONG), ("bottom", wintypes.LONG)]


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


def find_windows_for_pid(pid):
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, lparam):
        if user32.GetWindowThreadProcessId(hwnd, None) == 0:
            pass
        p = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        if p.value == pid and user32.IsWindowVisible(hwnd):
            buf = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(hwnd, buf, 256)
            if buf.value:
                found.append((hwnd, buf.value))
        return True

    user32.EnumWindows(cb, 0)
    return found


def client_metrics(hwnd):
    r = RECT()
    user32.GetClientRect(hwnd, ctypes.byref(r))
    pt = POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(pt))
    return r.right - r.left, r.bottom - r.top, pt.x, pt.y


def click(x, y, hold=0.05):
    user32.SetCursorPos(int(x), int(y))
    time.sleep(0.06)
    user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    time.sleep(hold)
    user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
    time.sleep(0.08)


def snapshot_live_runs(runs_dir: Path):
    out = {}
    if runs_dir.exists():
        for p in sorted(runs_dir.iterdir()):
            if p.is_file():
                st = p.stat()
                out[p.name] = {"size": st.st_size, "mtime_ns": st.st_mtime_ns}
    return out


def wait_new(runs_dir: Path, before: dict, patterns, timeout=25.0, min_count=1):
    """Wait until files matching any pattern (and not in before, or changed mtime) appear."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        now = snapshot_live_runs(runs_dir)
        new = []
        for name, info in now.items():
            old = before.get(name)
            changed = old is None or old["mtime_ns"] != info["mtime_ns"] or old["size"] != info["size"]
            if changed and any(name.startswith(p) or name.endswith(p) for p in patterns):
                new.append(name)
        if len(new) >= min_count:
            time.sleep(0.35)
            now2 = snapshot_live_runs(runs_dir)
            stable_new = [n for n in now2 if (n not in before) or before[n]["mtime_ns"] != now2[n]["mtime_ns"]
                          or before[n]["size"] != now2[n]["size"]]
            return sorted(stable_new), now2
        time.sleep(0.12)
    return [], snapshot_live_runs(runs_dir)


class GuiSession:
    def __init__(self, prog_dir: Path, shots_dir: Path, log_dir: Path):
        self.prog = prog_dir
        self.runs = prog_dir / "live_runs"
        self.shots = shots_dir
        self.shots.mkdir(parents=True, exist_ok=True)
        self.log_dir = log_dir
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.log = []
        self.proc = None
        self.hwnd = None
        self.ox = self.oy = 0
        self.cw = self.ch = 0

    def note(self, **kw):
        kw["t"] = time.strftime("%H:%M:%S")
        self.log.append(kw)
        print(json.dumps(kw, ensure_ascii=False), flush=True)

    def launch(self):
        exe = str(self.prog / "StatFlow.exe")
        self.proc = subprocess.Popen([exe, "--width", "1366", "--height", "768", "--dpi-scale", "1.0"],
                                     cwd=str(self.prog), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        wins = []
        t0 = time.time()
        while time.time() - t0 < 20:
            wins = find_windows_for_pid(self.proc.pid)
            if wins:
                break
            time.sleep(0.2)
        if not wins:
            raise RuntimeError("StatFlow window not found")
        self.hwnd = wins[0][0]
        self.title = wins[0][1]
        time.sleep(0.8)
        # move window so client origin is known: position outer at 0,0 then query client origin
        wr = RECT()
        user32.GetWindowRect(self.hwnd, ctypes.byref(wr))
        ww, wh = wr.right - wr.left, wr.bottom - wr.top
        user32.SetWindowPos(self.hwnd, HWND_TOP, 0, 0, ww, wh, SWP_SHOWWINDOW | SWP_NOZORDER)
        time.sleep(0.3)
        # foreground tricks
        user32.ShowWindow(self.hwnd, SW_RESTORE)
        user32.keybd_event(VK_MENU, 0, 0, 0)
        user32.keybd_event(VK_MENU, 0, KEYEVENTF_KEYUP, 0)
        user32.SetForegroundWindow(self.hwnd)
        user32.BringWindowToTop(self.hwnd)
        time.sleep(0.4)
        self.cw, self.ch, self.ox, self.oy = client_metrics(self.hwnd)
        # The app lays out its UI in logical pixels (same coordinates as the 1366x768 renders)
        # even when the OS-scaled window is larger; click coordinates are window client coords.
        self.sx = 1.0
        self.sy = 1.0
        fg = user32.GetForegroundWindow()
        self.note(event="launch", pid=self.proc.pid, title=self.title, hwnd=int(self.hwnd),
                  client=[self.cw, self.ch], origin=[self.ox, self.oy],
                  scale=[round(self.sx, 4), round(self.sy, 4)],
                  foreground=bool(fg == self.hwnd))

    def shot(self, name):
        img = ImageGrab.grab(bbox=(self.ox, self.oy, self.ox + self.cw, self.oy + self.ch))
        p = self.shots / name
        img.save(p)
        return p

    def click_at(self, x, y, wait_new_patterns=None, wait_timeout=25.0, shot_after=None, label=""):
        before = snapshot_live_runs(self.runs)
        t_click = time.time()
        ax = int(round(x * self.sx))
        ay = int(round(y * self.sy))
        click(self.ox + ax, self.oy + ay)
        new = []
        if wait_new_patterns:
            new, now = wait_new(self.runs, before, wait_new_patterns, timeout=wait_timeout)
            time.sleep(0.25)
        else:
            time.sleep(0.35)
        rec = {"event": "click", "label": label, "layout_xy": [x, y], "client_xy": [ax, ay],
               "screen_xy": [self.ox + ax, self.oy + ay],
               "new_or_changed": new, "t_epoch": round(t_click, 3)}
        if shot_after:
            p = self.shot(shot_after)
            rec["shot"] = p.name
        self.note(**rec)
        return before, new

    def close(self):
        try:
            user32.PostMessageW(self.hwnd, 0x0010, 0, 0)  # WM_CLOSE
        except Exception:
            pass
        try:
            rc = self.proc.wait(timeout=8)
        except Exception:
            self.proc.kill()
            rc = -9
        self.note(event="close", exit_code=rc)
        (self.log_dir / "gui_session_log.json").write_text(
            json.dumps(self.log, ensure_ascii=False, indent=2), encoding="utf-8")
        return rc
