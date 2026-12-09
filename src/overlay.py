"""Tarayıcı penceresi üzerine çizilen şeffaf, tıklama geçirgen katman."""

import tkinter as tk
import tkinter.font as tkfont

try:
    import win32con
    import win32gui
except Exception:  # pragma: no cover - Windows dışı ortam
    win32con = win32gui = None

KEY_COLOR = "#010203"
LABEL_BG = "#7f1d1d"
LABEL_FG = "#e8eef7"
BOX_COLOR = "#f87171"
FONT = "Segoe UI"


class OverlayWindow:
    def __init__(self, root: tk.Misc) -> None:
        self._root = root
        self._win = None
        self._canvas = None
        self._geometry = None
        self._label_font = tkfont.Font(family=FONT, size=9, weight="bold")
        self._click_through = False

    # ------------------------------------------------------------- yaşam döngü
    def _ensure(self) -> None:
        if self._win is not None:
            return
        win = tk.Toplevel(self._root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.attributes("-transparentcolor", KEY_COLOR)
        win.configure(bg=KEY_COLOR)
        win.withdraw()
        self._canvas = tk.Canvas(win, bg=KEY_COLOR, highlightthickness=0)
        self._canvas.pack(fill="both", expand=True)
        self._win = win

    def _apply_click_through(self) -> None:
        if self._click_through or win32gui is None:
            return
        self._win.update_idletasks()
        hwnd = self._win.winfo_id()
        style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
        win32gui.SetWindowLong(
            hwnd,
            win32con.GWL_EXSTYLE,
            style
            | win32con.WS_EX_LAYERED
            | win32con.WS_EX_TRANSPARENT
            | win32con.WS_EX_NOACTIVATE
            | win32con.WS_EX_TOOLWINDOW,
        )
        # Tk'nin renk anahtarı SetWindowLong sonrası kaybolabildiği için yeniden uygulanır.
        key = (0x03 << 16) | (0x02 << 8) | 0x01  # #010203 -> COLORREF (BBGGRR)
        win32gui.SetLayeredWindowAttributes(hwnd, key, 0, win32con.LWA_COLORKEY)
        self._click_through = True

    def hide(self) -> None:
        if self._win is not None:
            self._win.withdraw()

    # ------------------------------------------------------------------ çizim
    def show(self, window_rect, detections) -> None:
        self._ensure()
        left, top, right, bottom = window_rect
        width, height = max(1, right - left), max(1, bottom - top)
        geometry = f"{width}x{height}{left:+d}{top:+d}"
        if geometry != self._geometry:
            self._win.geometry(geometry)
            self._geometry = geometry

        canvas = self._canvas
        canvas.delete("all")
        for detection in detections:
            x1, y1, x2, y2 = detection["rect"]
            rx1, ry1 = max(1, x1 - left - 6), max(1, y1 - top - 6)
            rx2, ry2 = min(width - 2, x2 - left + 6), min(height - 2, y2 - top + 6)
            if rx2 - rx1 < 8 or ry2 - ry1 < 8:
                continue
            canvas.create_rectangle(rx1, ry1, rx2, ry2, outline=BOX_COLOR, width=3)
            label = f"Siber zorbalık riski: %{detection['probability'] * 100:.0f} · incele"
            text_width = self._label_font.measure(label) + 12
            label_y = ry1 - 22 if ry1 > 26 else min(height - 24, ry2 + 2)
            canvas.create_rectangle(
                rx1, label_y, min(width - 2, rx1 + text_width), label_y + 20,
                fill=LABEL_BG, outline="",
            )
            canvas.create_text(
                rx1 + 6, label_y + 10, text=label, anchor="w",
                fill=LABEL_FG, font=self._label_font,
            )

        if self._win.state() == "withdrawn":
            self._win.deiconify()
            self._apply_click_through()
