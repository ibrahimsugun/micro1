# -*- coding: utf-8 -*-
"""MSN Micro ana penceresini oderek ekran bolgesinden yakalar (DPI-farkinda).
Kullanim: python tools/capture_window.py <cikti.png>"""
import sys
import time
import ctypes

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

import win32gui
import win32con
import win32api
from PIL import ImageGrab

TITLE = "MSN Micro"


def find_window():
    found = []
    def cb(h, _):
        if win32gui.IsWindowVisible(h) and TITLE.lower() in win32gui.GetWindowText(h).lower():
            l, t, r, b = win32gui.GetWindowRect(h)
            found.append((h, (r - l) * (b - t), (l, t, r, b)))
    win32gui.EnumWindows(cb, None)
    found.sort(key=lambda x: x[1], reverse=True)
    return found[0] if found else None


def bring_to_front(hwnd):
    try:
        win32gui.ShowWindow(hwnd, win32con.SW_SHOWNORMAL)
        # SetForegroundWindow kilidini acmak icin ALT dokun
        win32api.keybd_event(win32con.VK_MENU, 0, 0, 0)
        win32gui.SetForegroundWindow(hwnd)
        win32api.keybd_event(win32con.VK_MENU, 0, win32con.KEYEVENTF_KEYUP, 0)
        win32gui.BringWindowToTop(hwnd)
    except Exception:
        pass


def main():
    out = sys.argv[1]
    win = find_window()
    if not win:
        print("PENCERE BULUNAMADI"); sys.exit(1)
    hwnd, _area, (l, t, r, b) = win
    bring_to_front(hwnd)
    time.sleep(0.5)
    img = ImageGrab.grab(bbox=(l, t, r, b))
    img.save(out)
    print("OK", out, "%dx%d" % (r - l, b - t), "rect=%s" % ((l, t, r, b),))


main()
