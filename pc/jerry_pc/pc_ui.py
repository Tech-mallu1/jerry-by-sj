"""Control of Windows apps for flowcharts: find a button or text by its name (UI Automation through pywinauto), type, scroll and press keys
(pyautogui). Everything is imported only when used, so the rest of Jerry PC runs without them."""
import re
import time


def _desk():
    from pywinauto import Desktop
    return Desktop(backend="uia")


def click_text(text, timeout=0.0):
    """Click the control whose name contains [text] in the window in front. True when something was clicked."""
    end = time.time() + timeout
    want = text.strip().lower()
    while True:
        try:
            win = _desk().window(active_only=True)
            best = None
            for c in win.descendants():
                try:
                    n = (c.window_text() or "").strip().lower()
                except Exception:
                    continue
                if not n: continue
                if n == want: best = c; break
                if want in n and best is None: best = c
            if best is not None:
                best.click_input(); return True
        except Exception:
            pass
        if time.time() >= end: return False
        time.sleep(0.5)


def texts_in_front():
    try:
        win = _desk().window(active_only=True)
        out = []
        for c in win.descendants():
            try:
                t = (c.window_text() or "").strip()
            except Exception:
                continue
            if t: out.append(t)
        return out
    except Exception:
        return []


def _clip_set(text):
    import win32clipboard
    win32clipboard.OpenClipboard()
    try:
        win32clipboard.EmptyClipboard(); win32clipboard.SetClipboardText(text, win32clipboard.CF_UNICODETEXT)
    finally:
        win32clipboard.CloseClipboard()


def type_text(text):
    import pyautogui
    _clip_set(text)
    pyautogui.hotkey("ctrl", "v")


def key(*names):
    import pyautogui
    pyautogui.hotkey(*names) if len(names) > 1 else pyautogui.press(names[0])


def scroll(direction):
    import pyautogui
    if direction in ("down", "up"): pyautogui.scroll(-400 if direction == "down" else 400)
    else: pyautogui.hscroll(400 if direction == "right" else -400)


def click_at(fx, fy):
    import pyautogui
    w, h = pyautogui.size(); pyautogui.click(int(w * fx), int(h * fy))


def double_click():
    import pyautogui
    pyautogui.doubleClick()


def close_window(label):
    """Close the window whose title contains [label], or the one in front when label is empty."""
    try:
        if label:
            for w in _desk().windows():
                try:
                    if label.lower() in (w.window_text() or "").lower():
                        w.close(); return True
                except Exception:
                    continue
            return False
        key("alt", "f4"); return True
    except Exception:
        return False
