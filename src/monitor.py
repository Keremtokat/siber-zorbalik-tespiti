"""Canlı izleme altyapısı.

Chromium tabanlı tarayıcı pencerelerindeki (Chrome/Edge) görünür metinleri
Windows UI Automation üzerinden okur, mevcut modelle puanlar ve sonuçları
kuyruğa bırakır. Tarayıcıya hiçbir şekilde bağlanılmaz; yalnızca kullanıcının
ekranında zaten görünen metin analiz edilir.

Not: Chromium 117+ sürümlerinde UIA ağacı yalnızca tarayıcı
`--force-renderer-accessibility=complete` parametresiyle başlatıldığında açılır.
Bu yüzden uygulama kendi izleme profilini bu parametreyle açar.
"""

from __future__ import annotations

import os
import queue
import re
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path

try:
    import uiautomation as auto
    import win32con
    import win32gui
    import win32process
except Exception:  # pragma: no cover - Windows dışı ortam
    auto = None
    win32con = win32gui = win32process = None

from .predict import predict

BROWSER_CLASS = "Chrome_WidgetWin_1"
RENDER_HOST_CLASS = "Chrome_RenderWidgetHostHWND"

MIN_CHARS = 10
MIN_WORDS = 2
MAX_NODES = 6000
MAX_SECONDS = 2.0
MAX_DETECTIONS = 12

_METADATA_RE = re.compile(
    r"^(?:\d[\d.,]*\s*)?(?:beğeni|yanıt|görüntülenme|görüntüleme|alıntı|"
    r"yeniden gönderim|repost|retweet|like|reply|takip et)\b",
    re.IGNORECASE,
)
_TIME_RE = re.compile(r"^(?:\d+\s*(?:sn|dk|sa|g|d|s|m|h)|şimdi|\d{1,2}:\d{2})$", re.IGNORECASE)
_HANDLE_RE = re.compile(r"^@\w+$")


@dataclass
class TextBlock:
    text: str
    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def height(self) -> int:
        return self.bottom - self.top

    @property
    def rect(self) -> tuple:
        return (self.left, self.top, self.right, self.bottom)


@dataclass(frozen=True)
class WindowInfo:
    hwnd: int
    title: str


def is_supported() -> bool:
    return auto is not None


# ----------------------------------------------------------------- tarayıcı
def _browser_candidates() -> list:
    program_files = Path(os.environ.get("PROGRAMFILES", r"C:\Program Files"))
    program_files_x86 = Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"))
    local_app = Path(os.environ.get("LOCALAPPDATA", Path.home()))
    return [
        local_app / "Google/Chrome/Application/chrome.exe",
        program_files / "Google/Chrome/Application/chrome.exe",
        program_files_x86 / "Google/Chrome/Application/chrome.exe",
        program_files_x86 / "Microsoft/Edge/Application/msedge.exe",
        program_files / "Microsoft/Edge/Application/msedge.exe",
    ]


def profile_dir() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA", Path.home()))
    return base / "SiberZorbalik" / "izleme-profili"


def launch_browser(url: str = "https://x.com") -> int:
    """Ayrı profille, erişilebilirliği açık bir tarayıcı penceresi açar."""
    if auto is None:
        raise RuntimeError("Canlı izleme yalnızca Windows'ta çalışır.")
    exe = next((path for path in _browser_candidates() if path.exists()), None)
    if exe is None:
        raise RuntimeError("Chrome veya Edge bulunamadı.")
    profile = profile_dir()
    profile.mkdir(parents=True, exist_ok=True)
    args = [
        str(exe),
        "--force-renderer-accessibility=complete",
        f"--user-data-dir={profile}",
        "--no-first-run",
        "--no-default-browser-check",
        "--new-window",
        url,
    ]
    process = subprocess.Popen(args, close_fds=True)
    return process.pid


# ----------------------------------------------------------------- pencereler
def _iter_browser_windows() -> list:
    windows = []

    def callback(hwnd, _):
        try:
            if not win32gui.IsWindowVisible(hwnd):
                return True
            if win32gui.GetClassName(hwnd) != BROWSER_CLASS:
                return True
            if win32gui.GetWindow(hwnd, win32con.GW_OWNER):
                return True
            title = win32gui.GetWindowText(hwnd)
            if title:
                windows.append(WindowInfo(hwnd, title))
        except Exception:
            pass
        return True

    win32gui.EnumWindows(callback, None)
    return windows


def windows_for_pid(pid: int) -> list:
    matches = []
    for window in _iter_browser_windows():
        try:
            _, window_pid = win32process.GetWindowThreadProcessId(window.hwnd)
        except Exception:
            continue
        if window_pid == pid:
            matches.append(window)
    return matches


# ----------------------------------------------------------------- UIA okuma
def _document(hwnd: int):
    root = auto.ControlFromHandle(hwnd)
    pane = root.PaneControl(ClassName=RENDER_HOST_CLASS, searchDepth=25)
    if not pane.Exists(0.2, 0):
        return None
    document = pane.DocumentControl(maxSearchSeconds=1)
    return document if document.Exists(0.2, 0) else None


def window_has_content(hwnd: int, node_budget: int = 600) -> bool:
    """Pencere erişilebilirlik ağacında metin içeriyor mu (hızlı kontrol)."""
    try:
        document = _document(hwnd)
    except Exception:
        return False
    if document is None:
        return False
    nodes = 0
    for control, _depth in auto.WalkControl(document, maxDepth=40):
        nodes += 1
        try:
            if control.ControlType == auto.ControlType.TextControl and (control.Name or "").strip():
                return True
        except Exception:
            pass
        if nodes > node_budget:
            break
    return False


def find_ready_window():
    for window in _iter_browser_windows():
        if window_has_content(window.hwnd):
            return window
    return None


def extract_blocks(hwnd: int, node_budget: int = MAX_NODES, time_budget: float = MAX_SECONDS) -> list:
    document = _document(hwnd)
    if document is None:
        return []
    blocks = []
    nodes = 0
    started = time.time()
    for control, _depth in auto.WalkControl(document, maxDepth=40):
        nodes += 1
        if nodes > node_budget or time.time() - started > time_budget:
            break
        try:
            if control.ControlType != auto.ControlType.TextControl:
                continue
            name = (control.Name or "").strip()
            if not name or control.IsOffscreen:
                continue
            rect = control.BoundingRectangle
            if rect.right <= rect.left or rect.bottom <= rect.top:
                continue
            blocks.append(TextBlock(name, rect.left, rect.top, rect.right, rect.bottom))
        except Exception:
            continue
    return blocks


# ----------------------------------------------------------------- gruplama
def _union(blocks) -> TextBlock:
    left = min(b.left for b in blocks)
    top = min(b.top for b in blocks)
    right = max(b.right for b in blocks)
    bottom = max(b.bottom for b in blocks)
    return TextBlock("", left, top, right, bottom)


def _same_row(a: TextBlock, b: TextBlock) -> bool:
    overlap = min(a.bottom, b.bottom) - max(a.top, b.top)
    return overlap > 0.5 * min(a.height, b.height)


def _same_paragraph(box: TextBlock, previous: TextBlock) -> bool:
    # Kullanıcı adı / meta satırlarının gövde metnine karışmaması için yalnızca
    # gerçekten bitişik (sarma) satırlar birleştirilir.
    gap = box.top - previous.bottom
    horizontal = min(box.right, previous.right) - max(box.left, previous.left)
    overlap_ratio = horizontal / max(1, min(box.width, previous.width))
    return -1 <= gap <= 3 and overlap_ratio > 0.5 and abs(box.left - previous.left) <= 30


def group_blocks(blocks) -> list:
    """Aynı satırdaki parçaları ve bitişik satırları tek metin bloğuna birleştirir."""
    if not blocks:
        return []

    ordered = sorted(blocks, key=lambda b: (b.top, b.left))
    lines = []
    for block in ordered:
        if lines and _same_row(lines[-1][-1], block):
            lines[-1].append(block)
        else:
            lines.append([block])

    paragraphs = []
    for line in lines:
        box = _union(line)
        if paragraphs and _same_paragraph(box, paragraphs[-1]["box"]):
            paragraphs[-1]["lines"].append(line)
            paragraphs[-1]["box"] = _union([paragraphs[-1]["box"], box])
        else:
            paragraphs.append({"lines": [line], "box": box})

    merged = []
    for paragraph in paragraphs:
        text = " ".join(
            fragment.text for line in paragraph["lines"] for fragment in line
        )
        text = re.sub(r"\s+", " ", text).strip()
        box = paragraph["box"]
        merged.append(TextBlock(text, box.left, box.top, box.right, box.bottom))
    return merged


def _looks_like_author_line(text: str) -> bool:
    """'Burak A. @burak_a' gibi görünen ad + kullanıcı adı satırlarını ayıklar."""
    words = text.split()
    if len(words) < 2 or not _HANDLE_RE.match(words[-1]):
        return False
    names = words[:-1]
    return 1 <= len(names) <= 3 and all(
        len(name) <= 2 or name[0].isupper() for name in names
    )


def is_candidate(text: str) -> bool:
    text = text.strip()
    if len(text) < MIN_CHARS:
        return False
    if len(text.split()) < MIN_WORDS:
        return False
    if _HANDLE_RE.match(text) or _METADATA_RE.match(text) or _TIME_RE.match(text):
        return False
    if _looks_like_author_line(text):
        return False
    return True


# ----------------------------------------------------------------- iş parçacığı
class MonitorWorker(threading.Thread):
    """Arka planda tarar, sonuçları queue üzerinden arayüze bırakır."""

    def __init__(self, bundle, out_queue: "queue.Queue", interval: float = 2.0, pid=None, hwnd=None):
        super().__init__(daemon=True)
        self._bundle = bundle
        self._queue = out_queue
        self._interval = interval
        self._pid = pid
        self._hwnd = hwnd
        self.stop_event = threading.Event()

    def stop(self) -> None:
        self.stop_event.set()

    def run(self) -> None:
        with auto.UIAutomationInitializerInThread():
            hwnd = self._hwnd or self._wait_window()
            if hwnd is None:
                self._queue.put(("error", "Uygun tarayıcı penceresi bulunamadı. 'İzleme Tarayıcısını Aç' düğmesini kullanın."))
                return

            cache = {}
            while not self.stop_event.is_set():
                started = time.time()
                try:
                    if not win32gui.IsWindow(hwnd):
                        self._queue.put(("lost", "Tarayıcı penceresi kapandı, izleme durduruldu."))
                        return
                    if win32gui.IsIconic(hwnd):
                        self._queue.put(("scan", {"hwnd": hwnd, "window_rect": win32gui.GetWindowRect(hwnd),
                                                  "scanned": 0, "detections": [], "minimized": True}))
                        self._sleep_rest(started)
                        continue

                    rect = win32gui.GetWindowRect(hwnd)
                    blocks = [b for b in group_blocks(extract_blocks(hwnd)) if is_candidate(b.text)]

                    detections = []
                    new_cache = {}
                    for block in blocks:
                        result = cache.get(block.text)
                        if result is None:
                            try:
                                result = predict(self._bundle, block.text)
                            except ValueError:
                                continue
                        new_cache[block.text] = result
                        if result.label == "OFF":
                            detections.append(
                                {
                                    "text": block.text,
                                    "probability": result.probability,
                                    "rect": block.rect,
                                    "terms": [term for term, _ in result.toward_off[:3]],
                                }
                            )
                    cache = new_cache

                    self._queue.put(
                        (
                            "scan",
                            {
                                "hwnd": hwnd,
                                "window_rect": rect,
                                "scanned": len(blocks),
                                "detections": detections[:MAX_DETECTIONS],
                                "minimized": False,
                            },
                        )
                    )
                except Exception as exc:
                    self._queue.put(("error", f"Tarama hatası: {exc}"))
                    return
                self._sleep_rest(started)

    def _sleep_rest(self, started: float) -> None:
        self.stop_event.wait(max(0.2, self._interval - (time.time() - started)))

    def _wait_window(self, timeout: float = 20.0):
        deadline = time.time() + timeout
        while time.time() < deadline and not self.stop_event.is_set():
            candidates = windows_for_pid(self._pid) if self._pid else _iter_browser_windows()
            for window in candidates:
                if window_has_content(window.hwnd):
                    return window.hwnd
            self.stop_event.wait(0.5)
        return None
