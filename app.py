"""Siber Zorbalık Tespit Sistemi - masaüstü arayüzü (Tkinter).

Çalıştırma:
    python app.py
"""

import ctypes
import json
import queue
import time
from pathlib import Path
from tkinter import messagebox, ttk
import tkinter as tk

from src import monitor
from src.overlay import OverlayWindow
from src.predict import load_bundle, predict

ROOT = Path(__file__).resolve().parent
METRICS_PATH = ROOT / "models" / "metrics.json"

FONT = "Segoe UI"

COLORS = {
    "bg": "#0b1220",
    "card": "#111c2e",
    "card_2": "#17253a",
    "border": "#22314a",
    "text": "#e8eef7",
    "muted": "#93a4bd",
    "accent": "#38bdf8",
    "accent_dark": "#0ea5e9",
    "danger": "#f87171",
    "danger_bg": "#3b1d24",
    "safe": "#4ade80",
    "safe_bg": "#123024",
    "warning": "#fbbf24",
    "warning_bg": "#3a2d12",
    "gauge_bg": "#22314a",
}

EXAMPLES = [
    (
        "Saldırgan",
        "Bu kadar beceriksiz olduğunu bilmiyordum, herkesin içinde rezil oldun.",
    ),
    (
        "İma",
        "Senin gibi insanlar yüzünden bu takım bir yere gelemez.",
    ),
    (
        "Normal",
        "Bugün hava çok güzel, parkta yürüyüş yapacağım.",
    ),
]


def enable_dpi_awareness() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Siber Zorbalık Tespit Sistemi")
        self.geometry("1140x720")
        self.minsize(1000, 640)
        self.configure(bg=COLORS["bg"])

        self.bundle = None
        self.metrics = None
        self.monitor_worker = None
        self.monitor_queue = queue.Queue()
        self.overlay = None
        self.monitor_rows = {}
        self.monitor_seen = set()
        self.last_browser_pid = None
        self._load_assets()
        self._setup_style()
        self._center_window()
        self._build_header()
        self._build_tabs()
        self._build_statusbar()
        self.after(150, self._poll_monitor_queue)

        if self.bundle is None:
            self.after(300, self._show_load_error)

    # ------------------------------------------------------------------ setup
    def _load_assets(self) -> None:
        try:
            self.bundle = load_bundle()
            if METRICS_PATH.exists():
                self.metrics = json.loads(METRICS_PATH.read_text(encoding="utf-8"))
        except Exception:
            self.bundle = None
            self.metrics = None

    def _show_load_error(self) -> None:
        messagebox.showerror(
            "Model yüklenemedi",
            "Eğitilmiş model bulunamadı.\n\n"
            "Sırasıyla şu komutları çalıştırın:\n"
            "  1) python scripts/download_data.py\n"
            "  2) python -m src.train",
        )

    def _center_window(self) -> None:
        self.update_idletasks()
        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()
        width = min(1240, max(1000, screen_w - 100))
        height = min(880, max(660, screen_h - 140))
        x = max(0, (screen_w - width) // 2)
        y = max(0, (screen_h - height) // 2 - 10)
        self.geometry(f"{width}x{height}+{x}+{y}")

    def _setup_style(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure(
            "TNotebook",
            background=COLORS["bg"],
            borderwidth=0,
            lightcolor=COLORS["bg"],
            darkcolor=COLORS["bg"],
        )
        style.configure(
            "TNotebook.Tab",
            background=COLORS["card"],
            foreground=COLORS["muted"],
            padding=(18, 9),
            font=(FONT, 10),
            borderwidth=0,
            lightcolor=COLORS["card"],
            darkcolor=COLORS["card"],
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", COLORS["card_2"]), ("!selected", COLORS["card"])],
            foreground=[("selected", COLORS["text"]), ("!selected", COLORS["muted"])],
            lightcolor=[("selected", COLORS["card_2"]), ("!selected", COLORS["card"])],
            darkcolor=[("selected", COLORS["card_2"]), ("!selected", COLORS["card"])],
            bordercolor=[("selected", COLORS["border"]), ("!selected", COLORS["border"])],
        )

        style.configure(
            "Primary.TButton",
            background=COLORS["accent"],
            foreground="#06202e",
            font=(FONT, 10, "bold"),
            borderwidth=0,
            padding=(18, 10),
        )
        style.map(
            "Primary.TButton",
            background=[("active", COLORS["accent_dark"]), ("disabled", COLORS["border"])],
            foreground=[("disabled", COLORS["muted"])],
        )

        style.configure(
            "Secondary.TButton",
            background=COLORS["card_2"],
            foreground=COLORS["text"],
            font=(FONT, 10),
            borderwidth=0,
            padding=(14, 10),
        )
        style.map(
            "Secondary.TButton",
            background=[("active", COLORS["border"])],
        )

        style.configure(
            "Ghost.TButton",
            background=COLORS["card"],
            foreground=COLORS["muted"],
            font=(FONT, 9),
            borderwidth=0,
            padding=(10, 6),
        )
        style.map(
            "Ghost.TButton",
            background=[("active", COLORS["card_2"])],
            foreground=[("active", COLORS["text"])],
        )

        style.configure(
            "Metrics.Treeview",
            background=COLORS["card"],
            fieldbackground=COLORS["card"],
            foreground=COLORS["text"],
            rowheight=30,
            borderwidth=0,
            font=(FONT, 9),
        )
        style.configure(
            "Metrics.Treeview.Heading",
            background=COLORS["card_2"],
            foreground=COLORS["muted"],
            font=(FONT, 9, "bold"),
            borderwidth=0,
            padding=(6, 6),
        )
        style.map(
            "Metrics.Treeview",
            background=[("selected", COLORS["card_2"])],
            foreground=[("selected", COLORS["text"])],
        )
    # ----------------------------------------------------------------- header
    def _build_header(self) -> None:
        header = tk.Frame(self, bg=COLORS["bg"])
        header.pack(fill="x", padx=26, pady=(20, 8))

        left = tk.Frame(header, bg=COLORS["bg"])
        left.pack(side="left")
        tk.Label(
            left,
            text="Siber Zorbalık Tespit Sistemi",
            bg=COLORS["bg"],
            fg=COLORS["text"],
            font=(FONT, 21, "bold"),
        ).pack(anchor="w")
        tk.Label(
            left,
            text="Türkçe mesajlar için TF-IDF + makine öğrenmesi tabanlı ön filtre",
            bg=COLORS["bg"],
            fg=COLORS["muted"],
            font=(FONT, 10),
        ).pack(anchor="w", pady=(3, 0))

    # ------------------------------------------------------------------- tabs
    def _build_tabs(self) -> None:
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=26, pady=(6, 10))

        self.analysis_tab = tk.Frame(self.notebook, bg=COLORS["bg"])
        self.monitor_tab = tk.Frame(self.notebook, bg=COLORS["bg"])
        self.performance_tab = tk.Frame(self.notebook, bg=COLORS["bg"])

        self.notebook.add(self.analysis_tab, text="Analiz")
        self.notebook.add(self.monitor_tab, text="Canlı İzleme")
        self.notebook.add(self.performance_tab, text="Model Performansı")

        self._build_analysis_tab()
        self._build_monitor_tab()
        self._build_performance_tab()

    # ----------------------------------------------------------------- analiz
    def _build_analysis_tab(self) -> None:
        tab = self.analysis_tab
        tab.columnconfigure(0, weight=3, uniform="cols")
        tab.columnconfigure(1, weight=2, uniform="cols")
        tab.rowconfigure(0, weight=1)

        input_card = tk.Frame(
            tab,
            bg=COLORS["card"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
        )
        input_card.grid(row=0, column=0, sticky="nsew", padx=(0, 14), pady=6)
        input_card.columnconfigure(0, weight=1)
        input_card.rowconfigure(2, weight=1)

        tk.Label(
            input_card,
            text="Mesajınız",
            bg=COLORS["card"],
            fg=COLORS["text"],
            font=(FONT, 14, "bold"),
        ).grid(row=0, column=0, sticky="w", padx=20, pady=(18, 2))
        tk.Label(
            input_card,
            text="Analiz etmek istediğiniz sosyal medya mesajını yazın veya yapıştırın.",
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=(FONT, 9),
        ).grid(row=1, column=0, sticky="w", padx=20, pady=(0, 10))

        text_wrap = tk.Frame(input_card, bg=COLORS["card"])
        text_wrap.grid(row=2, column=0, sticky="nsew", padx=20)
        text_wrap.columnconfigure(0, weight=1)
        text_wrap.rowconfigure(0, weight=1)

        self.text = tk.Text(
            text_wrap,
            wrap="word",
            height=10,
            bg=COLORS["bg"],
            fg=COLORS["text"],
            insertbackground=COLORS["text"],
            selectbackground=COLORS["accent_dark"],
            relief="flat",
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            highlightcolor=COLORS["accent"],
            font=(FONT, 11),
            padx=12,
            pady=10,
            undo=True,
        )
        self.text.grid(row=0, column=0, sticky="nsew")
        self.text.bind("<KeyRelease>", self._update_counter)
        self.text.bind("<Control-Return>", self._analyze)

        bottom = tk.Frame(input_card, bg=COLORS["card"])
        bottom.grid(row=3, column=0, sticky="ew", padx=20, pady=(10, 8))
        self.counter = tk.Label(
            bottom,
            text="0 karakter",
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=(FONT, 9),
        )
        self.counter.pack(side="left")

        self.analyze_button = ttk.Button(
            bottom, text="Analiz Et", style="Primary.TButton", command=self._analyze
        )
        self.analyze_button.pack(side="right", padx=(8, 0))
        ttk.Button(
            bottom, text="Temizle", style="Secondary.TButton", command=self._clear
        ).pack(side="right")

        examples = tk.Frame(input_card, bg=COLORS["card"])
        examples.grid(row=4, column=0, sticky="ew", padx=20, pady=(0, 18))
        tk.Label(
            examples,
            text="Örnekler:",
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=(FONT, 9),
        ).pack(side="left")
        for title, message in EXAMPLES:
            ttk.Button(
                examples,
                text=title,
                style="Ghost.TButton",
                command=lambda m=message: self._use_example(m),
            ).pack(side="left", padx=(6, 0))

        result_card = tk.Frame(
            tab,
            bg=COLORS["card"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
        )
        result_card.grid(row=0, column=1, sticky="nsew", pady=6)
        result_card.columnconfigure(0, weight=1)
        result_card.rowconfigure(8, weight=1)

        tk.Label(
            result_card,
            text="Analiz Sonucu",
            bg=COLORS["card"],
            fg=COLORS["text"],
            font=(FONT, 14, "bold"),
        ).grid(row=0, column=0, sticky="w", padx=20, pady=(18, 0))

        self.gauge = tk.Canvas(
            result_card, width=300, height=140, bg=COLORS["card"], highlightthickness=0
        )
        self.gauge.grid(row=1, column=0, pady=(4, 0))

        self.verdict = tk.Label(
            result_card,
            text="Analiz için bir mesaj girin.",
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=(FONT, 13, "bold"),
            wraplength=340,
            justify="center",
        )
        self.verdict.grid(row=2, column=0, sticky="ew", padx=20)

        self.detail = tk.Label(
            result_card,
            text="",
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=(FONT, 8),
            wraplength=340,
            justify="center",
        )
        self.detail.grid(row=3, column=0, sticky="ew", padx=20, pady=(4, 0))

        tk.Frame(result_card, bg=COLORS["border"], height=1).grid(
            row=4, column=0, sticky="ew", padx=20, pady=(12, 0)
        )

        explain_head = tk.Frame(result_card, bg=COLORS["card"])
        explain_head.grid(row=5, column=0, sticky="ew", padx=20, pady=(10, 2))
        tk.Label(
            explain_head,
            text="Kararı etkileyen ifadeler",
            bg=COLORS["card"],
            fg=COLORS["text"],
            font=(FONT, 10, "bold"),
        ).pack(anchor="w")
        tk.Label(
            explain_head,
            text="kırmızı: zorbalık yönü · yeşil: temiz yönü",
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=(FONT, 8),
        ).pack(anchor="w")

        self.pills = tk.Frame(result_card, bg=COLORS["card"])
        self.pills.grid(row=6, column=0, sticky="ew", padx=17, pady=(4, 6))
        self.pills.columnconfigure(0, weight=1)
        self.pills.columnconfigure(1, weight=1)
        self._show_pills_message("Analiz sonrası modelin dikkate aldığı kelimeler burada listelenir.")

        self.disclaimer = tk.Label(
            result_card,
            text="Bu sonuç otomatik bir ön değerlendirmedir; kesin hüküm değildir.",
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=(FONT, 8),
            wraplength=340,
            justify="left",
        )
        self.disclaimer.grid(row=7, column=0, sticky="ew", padx=20, pady=(6, 16))

        self._draw_gauge(0.0, COLORS["gauge_bg"])

    def _update_counter(self, _event=None) -> None:
        count = len(self.text.get("1.0", "end-1c"))
        self.counter.configure(text=f"{count} karakter")

    def _use_example(self, message: str) -> None:
        self.text.delete("1.0", "end")
        self.text.insert("1.0", message)
        self._update_counter()
        self._analyze()

    def _clear(self) -> None:
        self.text.delete("1.0", "end")
        self._update_counter()
        self.verdict.configure(text="Analiz için bir mesaj girin.", fg=COLORS["muted"])
        self.detail.configure(text="")
        self.disclaimer.configure(
            text="Bu sonuç otomatik bir ön değerlendirmedir; kesin hüküm değildir."
        )
        self._draw_gauge(0.0, COLORS["gauge_bg"])
        self._show_pills_message(
            "Analiz sonrası modelin dikkate aldığı kelimeler burada listelenir."
        )
        self.text.focus_set()

    def _analyze(self, _event=None):
        if self.bundle is None:
            messagebox.showerror(
                "Model yüklenemedi",
                "Eğitilmiş model bulunamadı. Önce 'python -m src.train' çalıştırın.",
            )
            return "break"

        self._update_counter()
        message = self.text.get("1.0", "end").strip()
        if not message:
            messagebox.showwarning("Boş mesaj", "Lütfen analiz edilecek bir mesaj girin.")
            self.text.focus_set()
            return "break"

        try:
            result = predict(self.bundle, message)
        except Exception as exc:
            messagebox.showerror("Analiz hatası", str(exc))
            return "break"

        self._render_result(result)
        return "break"

    def _render_result(self, result) -> None:
        is_off = result.label == "OFF"
        color = COLORS["danger"] if is_off else COLORS["safe"]

        self._draw_gauge(result.probability, color)
        self.verdict.configure(
            text=(
                "ZORBALIK SİNYALİ VAR"
                if is_off
                else "ZORBALIK SİNYALİ YOK"
            ),
            fg=color,
        )

        near_threshold = abs(result.probability - result.threshold) <= 0.08
        detail = (
            f"P(zorbalık) = {result.probability:.2f} · eşik = {result.threshold:.2f} · "
            f"{result.model_name}"
        )
        if near_threshold:
            detail += " · eşiğe yakın sonuç, insan incelemesi önerilir"
        self.detail.configure(text=detail)

        self.disclaimer.configure(
            text=(
                "Bu sonuç otomatik bir ön değerlendirmedir; kesin hüküm değildir. "
                "İroni, alay ve bağlam eksikliği hatalı sonuçlara yol açabilir. "
                "Nihai değerlendirme insan moderasyonuna bırakılmalıdır."
            )
        )

        terms = []
        if is_off:
            terms = result.toward_off[:5] + result.toward_not[:2]
        else:
            terms = result.toward_not[:5] + result.toward_off[:2]
        terms.sort(key=lambda item: abs(item[1]), reverse=True)
        self._render_pills(terms[:6])

    def _draw_gauge(self, probability: float, color: str) -> None:
        canvas = self.gauge
        canvas.delete("all")
        probability = max(0.0, min(1.0, probability))
        bbox = (35, 10, 265, 240)
        canvas.create_arc(
            *bbox,
            start=180,
            extent=-180,
            style="arc",
            outline=COLORS["gauge_bg"],
            width=18,
        )
        if probability > 0:
            canvas.create_arc(
                *bbox,
                start=180,
                extent=-180 * probability,
                style="arc",
                outline=color,
                width=18,
            )
        canvas.create_text(
            150,
            100,
            text=f"{probability * 100:.0f}%",
            fill=COLORS["text"],
            font=(FONT, 28, "bold"),
        )
        canvas.create_text(
            150,
            127,
            text="siber zorbalık olasılığı",
            fill=COLORS["muted"],
            font=(FONT, 8),
        )

    def _show_pills_message(self, text: str) -> None:
        for child in self.pills.winfo_children():
            child.destroy()
        tk.Label(
            self.pills,
            text=text,
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=(FONT, 9),
            wraplength=330,
            justify="left",
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=3, pady=6)

    def _render_pills(self, terms) -> None:
        for child in self.pills.winfo_children():
            child.destroy()

        if not terms:
            self._show_pills_message(
                "Model bu metinde tanıdığı anlamlı bir ifade bulamadı."
            )
            return

        for index, (term, score) in enumerate(terms):
            positive = score > 0
            fill = COLORS["danger_bg"] if positive else COLORS["safe_bg"]
            foreground = COLORS["danger"] if positive else COLORS["safe"]
            pill = tk.Frame(self.pills, bg=fill, padx=8, pady=5)
            pill.grid(
                row=index // 2,
                column=index % 2,
                sticky="ew",
                padx=3,
                pady=3,
            )
            tk.Label(
                pill,
                text=term,
                bg=fill,
                fg=foreground,
                font=(FONT, 9, "bold"),
            ).pack(side="left")
            tk.Label(
                pill,
                text=f"{score:+.2f}",
                bg=fill,
                fg=foreground,
                font=(FONT, 8),
            ).pack(side="right", padx=(8, 0))

    # ------------------------------------------------------------ canlı izleme
    def _build_monitor_tab(self) -> None:
        tab = self.monitor_tab
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(1, weight=1)

        controls = tk.Frame(
            tab,
            bg=COLORS["card"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
        )
        controls.grid(row=0, column=0, sticky="ew", pady=(8, 10))
        controls.columnconfigure(0, weight=1)

        tk.Label(
            controls,
            text="Tarayıcı İzleme Modu",
            bg=COLORS["card"],
            fg=COLORS["text"],
            font=(FONT, 14, "bold"),
        ).grid(row=0, column=0, sticky="w", padx=20, pady=(16, 2))
        tk.Label(
            controls,
            text=(
                "Chrome/Edge penceresinde görünen yorumları analiz eder, riskli olanları kırmızı "
                "kutuyla işaretler. Eklenti yok; her şey yerel çalışır."
            ),
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=(FONT, 9),
            wraplength=900,
            justify="left",
        ).grid(row=1, column=0, sticky="w", padx=20, pady=(0, 12))

        actions = tk.Frame(controls, bg=COLORS["card"])
        actions.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 8))

        self.open_browser_btn = ttk.Button(
            actions,
            text="İzleme Tarayıcısını Aç",
            style="Secondary.TButton",
            command=self._open_monitor_browser,
        )
        self.open_browser_btn.pack(side="left")
        self.monitor_start_btn = ttk.Button(
            actions, text="Taramayı Başlat", style="Primary.TButton", command=self._start_monitor
        )
        self.monitor_start_btn.pack(side="left", padx=(8, 0))
        self.monitor_stop_btn = ttk.Button(
            actions, text="Durdur", style="Secondary.TButton", command=self._stop_monitor
        )
        self.monitor_stop_btn.pack(side="left", padx=(8, 0))
        self.monitor_stop_btn.state(["disabled"])

        tk.Label(
            actions, text="Tarama aralığı:", bg=COLORS["card"], fg=COLORS["muted"], font=(FONT, 9)
        ).pack(side="left", padx=(22, 6))
        self.monitor_interval = tk.StringVar(value="2 sn")
        interval_box = ttk.Combobox(
            actions,
            textvariable=self.monitor_interval,
            values=["1,5 sn", "2 sn", "3 sn", "5 sn"],
            width=7,
            state="readonly",
            font=(FONT, 9),
        )
        interval_box.pack(side="left")

        self.monitor_status = tk.Label(
            controls,
            text="Başlamak için izleme tarayıcısını açın; açılan pencerede X veya Instagram'a giriş yapın.",
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=(FONT, 9),
            wraplength=980,
            justify="left",
        )
        self.monitor_status.grid(row=3, column=0, sticky="w", padx=20, pady=(0, 2))
        self.monitor_stats = tk.Label(
            controls,
            text="Taranan yorum: 0 · İşaretlenen: 0",
            bg=COLORS["card"],
            fg=COLORS["accent"],
            font=(FONT, 9, "bold"),
        )
        self.monitor_stats.grid(row=4, column=0, sticky="w", padx=20, pady=(0, 14))

        tree_card = tk.Frame(
            tab,
            bg=COLORS["card"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
        )
        tree_card.grid(row=1, column=0, sticky="nsew", pady=(0, 6))
        tree_card.columnconfigure(0, weight=1)
        tree_card.rowconfigure(2, weight=1)

        head = tk.Frame(tree_card, bg=COLORS["card"])
        head.grid(row=0, column=0, columnspan=2, sticky="ew", padx=16, pady=(14, 4))
        tk.Label(
            head, text="Son Tespitler", bg=COLORS["card"], fg=COLORS["text"], font=(FONT, 12, "bold")
        ).pack(side="left")
        tk.Label(
            head,
            text="Analiz sekmesinde açmak için çift tıklayın",
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=(FONT, 8),
        ).pack(side="right")

        columns = ("saat", "olasilik", "metin", "ifadeler")
        self.monitor_tree = ttk.Treeview(
            tree_card, columns=columns, show="headings", style="Metrics.Treeview", height=9
        )
        self.monitor_tree.heading("saat", text="Saat")
        self.monitor_tree.heading("olasilik", text="Olasılık")
        self.monitor_tree.heading("metin", text="Metin")
        self.monitor_tree.heading("ifadeler", text="Etkili ifadeler")
        self.monitor_tree.column("saat", width=70, anchor="center", stretch=False)
        self.monitor_tree.column("olasilik", width=80, anchor="center", stretch=False)
        self.monitor_tree.column("metin", width=470, anchor="w")
        self.monitor_tree.column("ifadeler", width=300, anchor="w", stretch=False)
        self.monitor_tree.grid(row=2, column=0, sticky="nsew", padx=16, pady=(0, 4))
        self.monitor_tree.bind("<Double-1>", self._open_monitor_detection)

        tk.Label(
            tree_card,
            text=(
                "Kutular tıklamaları engellemez. Sonuçlar ön değerlendirmedir; yanlış pozitifler "
                "için insan incelemesi gerekir. Hiçbir mesaj kaydedilmez veya dışarıya gönderilmez."
            ),
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=(FONT, 8),
            wraplength=900,
            justify="left",
        ).grid(row=3, column=0, columnspan=2, sticky="w", padx=16, pady=(2, 12))

    def _open_monitor_browser(self) -> None:
        if not monitor.is_supported():
            messagebox.showerror("Desteklenmiyor", "Canlı izleme yalnızca Windows'ta çalışır.")
            return
        try:
            self.last_browser_pid = monitor.launch_browser()
        except Exception as exc:
            messagebox.showerror("Tarayıcı açılamadı", str(exc))
            return
        self.monitor_status.configure(
            text=(
                "İzleme tarayıcısı açılıyor... Açılan pencerede X veya Instagram'a giriş yapın, "
                "ardından Taramayı Başlat'a basın."
            ),
            fg=COLORS["warning"],
        )

    def _monitor_interval_seconds(self) -> float:
        raw = self.monitor_interval.get().replace(" sn", "").replace(",", ".")
        try:
            return float(raw)
        except ValueError:
            return 2.0

    def _start_monitor(self) -> None:
        if self.monitor_worker is not None:
            return
        if not monitor.is_supported():
            messagebox.showerror("Desteklenmiyor", "Canlı izleme yalnızca Windows'ta çalışır.")
            return
        if self.bundle is None:
            messagebox.showerror(
                "Model yüklenemedi",
                "Eğitilmiş model bulunamadı. Önce 'python -m src.train' çalıştırın.",
            )
            return

        self.monitor_start_btn.state(["disabled"])
        self.monitor_stop_btn.state(["!disabled"])
        self.monitor_status.configure(text="Uygun tarayıcı penceresi aranıyor...", fg=COLORS["muted"])
        self.update_idletasks()

        ready = monitor.find_ready_window()
        hwnd = ready.hwnd if ready else None
        pid = None if hwnd else self.last_browser_pid

        for item in self.monitor_tree.get_children():
            self.monitor_tree.delete(item)
        self.monitor_rows.clear()
        self.monitor_seen.clear()
        self.monitor_stats.configure(text="Taranan yorum: 0 · İşaretlenen: 0")

        self.monitor_worker = monitor.MonitorWorker(
            self.bundle,
            self.monitor_queue,
            self._monitor_interval_seconds(),
            pid=pid,
            hwnd=hwnd,
        )
        self.monitor_worker.start()

        if hwnd:
            self.monitor_status.configure(
                text=f"İzleme başladı: {ready.title}", fg=COLORS["safe"]
            )
        else:
            self.monitor_status.configure(
                text=(
                    "Pencere bekleniyor... Araç çubuğundan 'İzleme Tarayıcısını Aç' ile yeni bir "
                    "tarayıcı penceresi açabilirsiniz."
                ),
                fg=COLORS["warning"],
            )

    def _stop_monitor(self, note=None) -> None:
        worker = self.monitor_worker
        self.monitor_worker = None
        if worker is not None:
            worker.stop()
        if self.overlay is not None:
            self.overlay.hide()
        self.monitor_start_btn.state(["!disabled"])
        self.monitor_stop_btn.state(["disabled"])
        if note:
            self.monitor_status.configure(text=note, fg=COLORS["warning"])
        else:
            self.monitor_status.configure(text="İzleme durduruldu.", fg=COLORS["muted"])

    def _poll_monitor_queue(self) -> None:
        try:
            while True:
                kind, payload = self.monitor_queue.get_nowait()
                if kind == "scan":
                    self._handle_monitor_scan(payload)
                elif kind in ("error", "lost"):
                    self._stop_monitor(payload)
        except queue.Empty:
            pass
        self.after(120, self._poll_monitor_queue)

    def _handle_monitor_scan(self, payload) -> None:
        if self.monitor_worker is None:
            return

        if payload.get("minimized"):
            if self.overlay is not None:
                self.overlay.hide()
            self.monitor_status.configure(
                text="Tarayıcı penceresi simge durumunda; izleme beklemede.", fg=COLORS["muted"]
            )
            return

        if self.overlay is None:
            try:
                self.overlay = OverlayWindow(self)
            except Exception as exc:
                self._stop_monitor(f"İşaretleme katmanı açılamadı: {exc}")
                return
        try:
            self.overlay.show(payload["window_rect"], payload["detections"])
        except Exception:
            self.overlay.hide()

        self.monitor_status.configure(
            text="İzleme sürüyor — kutular tarayıcı penceresinde gösteriliyor.", fg=COLORS["safe"]
        )
        self.monitor_stats.configure(
            text=f"Taranan yorum: {payload['scanned']} · İşaretlenen: {len(payload['detections'])}"
        )

        for detection in payload["detections"]:
            if detection["text"] in self.monitor_seen:
                continue
            self.monitor_seen.add(detection["text"])
            trimmed = detection["text"]
            if len(trimmed) > 140:
                trimmed = trimmed[:137] + "..."
            item = self.monitor_tree.insert(
                "",
                0,
                values=(
                    time.strftime("%H:%M:%S"),
                    f"%{detection['probability'] * 100:.0f}",
                    trimmed,
                    ", ".join(detection["terms"]) or "-",
                ),
            )
            self.monitor_rows[item] = detection["text"]

        while len(self.monitor_tree.get_children()) > 40:
            last = self.monitor_tree.get_children()[-1]
            self.monitor_tree.delete(last)
            self.monitor_rows.pop(last, None)

    def _open_monitor_detection(self, _event=None) -> None:
        selection = self.monitor_tree.selection()
        if not selection:
            return
        text = self.monitor_rows.get(selection[0])
        if not text:
            return
        self.notebook.select(self.analysis_tab)
        self.text.delete("1.0", "end")
        self.text.insert("1.0", text)
        self._update_counter()
        self._analyze()

    # ------------------------------------------------------------ performans
    def _build_performance_tab(self) -> None:
        tab = self.performance_tab
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(2, weight=1)

        header = tk.Frame(tab, bg=COLORS["bg"])
        header.grid(row=0, column=0, sticky="ew", pady=(10, 8))
        tk.Label(
            header,
            text="Model Performansı",
            bg=COLORS["bg"],
            fg=COLORS["text"],
            font=(FONT, 14, "bold"),
        ).pack(anchor="w")
        tk.Label(
            header,
            text="OffensEval-TR 2020 resmî test bölümü (3.528 tweet) üzerinde ölçülen gerçek sonuçlar",
            bg=COLORS["bg"],
            fg=COLORS["muted"],
            font=(FONT, 9),
        ).pack(anchor="w", pady=(2, 0))

        if self.metrics is None:
            tk.Label(
                tab,
                text="Metrik dosyası bulunamadı. 'python -m src.train' çalıştırın.",
                bg=COLORS["bg"],
                fg=COLORS["danger"],
                font=(FONT, 10),
            ).grid(row=1, column=0, sticky="w", pady=20)
            return

        selected = self.metrics["selected_model"]
        test = self.metrics["models"][selected]["test"]
        dataset = self.metrics["dataset"]
        vectorizer = self.metrics["vectorizer"]

        stats = tk.Frame(tab, bg=COLORS["bg"])
        stats.grid(row=1, column=0, sticky="ew")
        for column in range(4):
            stats.columnconfigure(column, weight=1, uniform="stats")

        cards = [
            ("Seçilen model", self.metrics["models"][selected]["display_name"], COLORS["accent"]),
            ("Test doğruluğu", f"{test['accuracy'] * 100:.1f}%", COLORS["text"]),
            ("OFF F1", f"{test['off_f1']:.3f}", COLORS["warning"]),
            ("Makro F1", f"{test['macro_f1']:.3f}", COLORS["safe"]),
        ]
        for column, (title, value, color) in enumerate(cards):
            card = tk.Frame(
                stats,
                bg=COLORS["card"],
                highlightbackground=COLORS["border"],
                highlightthickness=1,
            )
            card.grid(row=0, column=column, sticky="ew", padx=(0 if column == 0 else 10, 0))
            tk.Label(
                card,
                text=title,
                bg=COLORS["card"],
                fg=COLORS["muted"],
                font=(FONT, 9),
            ).pack(anchor="w", padx=14, pady=(10, 0))
            tk.Label(
                card,
                text=value,
                bg=COLORS["card"],
                fg=color,
                font=(FONT, 16, "bold"),
            ).pack(anchor="w", padx=14, pady=(0, 10))

        body = tk.Frame(tab, bg=COLORS["bg"])
        body.grid(row=2, column=0, sticky="nsew", pady=(12, 0))
        body.columnconfigure(0, weight=3)
        body.columnconfigure(1, weight=2)
        body.rowconfigure(0, weight=1)

        table_card = tk.Frame(
            body,
            bg=COLORS["card"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
        )
        table_card.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        table_card.columnconfigure(0, weight=1)
        table_card.rowconfigure(1, weight=1)

        tk.Label(
            table_card,
            text="Model karşılaştırması",
            bg=COLORS["card"],
            fg=COLORS["text"],
            font=(FONT, 10, "bold"),
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(12, 6))

        columns = (
            ("model", "Model", 205, "w"),
            ("val_macro", "Doğr. makro-F1", 115, "center"),
            ("accuracy", "Test acc.", 70, "center"),
            ("precision", "OFF prec.", 70, "center"),
            ("recall", "OFF rec.", 70, "center"),
            ("off_f1", "OFF F1", 66, "center"),
            ("macro_f1", "Makro F1", 70, "center"),
        )
        tree = ttk.Treeview(
            table_card,
            columns=[column[0] for column in columns],
            show="headings",
            height=3,
            style="Metrics.Treeview",
        )
        for key, heading, width, anchor in columns:
            tree.heading(key, text=heading)
            tree.column(key, width=width, anchor=anchor, stretch=True)
        tree.tag_configure(
            "selected", background=COLORS["card_2"], foreground=COLORS["accent"]
        )

        for key, model in self.metrics["models"].items():
            validation = model["validation"]
            result = model["test"]
            tree.insert(
                "",
                "end",
                values=(
                    model["display_name"],
                    f"{validation['macro_f1']:.3f}",
                    f"{result['accuracy']:.3f}",
                    f"{result['off_precision']:.3f}",
                    f"{result['off_recall']:.3f}",
                    f"{result['off_f1']:.3f}",
                    f"{result['macro_f1']:.3f}",
                ),
                tags=("selected",) if key == selected else (),
            )
        tree.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 6))

        models_metrics = self.metrics["models"]
        hyperparameters = (
            f"Seçilen hiperparametreler — NB α={models_metrics['naive_bayes']['best_params']['alpha']} · "
            f"LR C={models_metrics['logistic_regression']['best_params']['C']} · "
            f"SVM C={models_metrics['linear_svc']['best_params']['C']}\n"
            f"Eğitim {dataset['train_size']:,} tweet · Doğrulama {self.metrics['validation']['size']:,} · "
            f"Test {dataset['test_size']:,} · TF-IDF {vectorizer['vocabulary_size']:,} özellik"
        )
        tk.Label(
            table_card,
            text=hyperparameters,
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=(FONT, 8),
            justify="left",
            wraplength=700,
        ).grid(row=2, column=0, sticky="w", padx=14, pady=(0, 12))

        side = tk.Frame(body, bg=COLORS["bg"])
        side.grid(row=0, column=1, sticky="nsew")
        side.columnconfigure(0, weight=1)
        side.rowconfigure(0, weight=1)
        side.rowconfigure(1, weight=1)

        matrix_card = tk.Frame(
            side,
            bg=COLORS["card"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
        )
        matrix_card.grid(row=0, column=0, sticky="nsew", pady=(0, 10))
        matrix_card.columnconfigure(0, weight=1)

        tk.Label(
            matrix_card,
            text="Karmaşıklık matrisi (seçilen model)",
            bg=COLORS["card"],
            fg=COLORS["text"],
            font=(FONT, 10, "bold"),
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(12, 8))

        cm = test["confusion_matrix"]
        tn, fp = cm[0]
        fn, tp = cm[1]
        grid = tk.Frame(matrix_card, bg=COLORS["card"])
        grid.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 14))
        grid.columnconfigure(0, weight=0)
        grid.columnconfigure(1, weight=1)
        grid.columnconfigure(2, weight=1)

        for column, text in enumerate(["", "Tahmin NOT", "Tahmin OFF"]):
            tk.Label(
                grid,
                text=text,
                bg=COLORS["card"],
                fg=COLORS["muted"],
                font=(FONT, 8, "bold"),
                anchor="center",
            ).grid(row=0, column=column, sticky="ew", pady=(0, 4))

        rows = [
            ("Gerçek NOT", tn, COLORS["safe_bg"], COLORS["safe"], fp, COLORS["warning_bg"], COLORS["warning"]),
            ("Gerçek OFF", fn, COLORS["danger_bg"], COLORS["danger"], tp, COLORS["safe_bg"], COLORS["safe"]),
        ]
        for row, (label, true_value, true_fill, true_color, other_value, other_fill, other_color) in enumerate(
            rows, start=1
        ):
            tk.Label(
                grid,
                text=label,
                bg=COLORS["card"],
                fg=COLORS["muted"],
                font=(FONT, 8),
            ).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=2)
            tk.Label(
                grid,
                text=str(true_value),
                bg=true_fill,
                fg=true_color,
                font=(FONT, 10, "bold"),
                padx=6,
                pady=4,
            ).grid(row=row, column=1, sticky="ew", padx=(0, 4), pady=2)
            tk.Label(
                grid,
                text=str(other_value),
                bg=other_fill,
                fg=other_color,
                font=(FONT, 10, "bold"),
                padx=6,
                pady=4,
            ).grid(row=row, column=2, sticky="ew", pady=2)

        note_card = tk.Frame(
            side,
            bg=COLORS["card"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
        )
        note_card.grid(row=1, column=0, sticky="nsew")
        note = (
            f"Model seçimi yalnızca doğrulama kümesi ({self.metrics['validation']['size']} tweet) "
            "makro-F1 skoruna göre yapıldı; resmî test kümesi seçimde kullanılmadı.\n"
            f"Sınıf dengesizliği: eğitimde %{dataset['off_ratio_train'] * 100:.1f}, "
            f"testte %{dataset['off_ratio_test'] * 100:.1f} OFF. Bu nedenle doğruluk tek "
            "başına yeterli değildir.\n"
            f"TF-IDF unigram+bigram, {vectorizer['vocabulary_size']:,} özellik; "
            f"eşik {self.metrics['models'][selected]['validation']['threshold']:.2f}; "
            f"{dataset['duplicates_removed']} tekrarlı kayıt ayıklandı."
        )
        tk.Label(
            note_card,
            text="Değerlendirme notu",
            bg=COLORS["card"],
            fg=COLORS["text"],
            font=(FONT, 10, "bold"),
        ).pack(anchor="w", padx=14, pady=(12, 4))
        tk.Label(
            note_card,
            text=note,
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=(FONT, 8),
            wraplength=300,
            justify="left",
        ).pack(anchor="w", padx=14, pady=(0, 12))

    # --------------------------------------------------------------- statusbar
    def _build_statusbar(self) -> None:
        bar = tk.Frame(self, bg=COLORS["bg"])
        bar.pack(fill="x", padx=26, pady=(0, 14))
        if self.bundle is not None and self.metrics is not None:
            selected = self.metrics["selected_model"]
            test = self.metrics["models"][selected]["test"]
            status = (
                f"Model: {self.metrics['models'][selected]['display_name']} · "
                f"Test makro-F1: {test['macro_f1']:.3f} · "
                "Veri: OffensEval-TR 2020 (CC-BY 2.0)"
            )
        else:
            status = "Model yüklenemedi · 'python -m src.train' komutunu çalıştırın"
        tk.Label(
            bar, text=status, bg=COLORS["bg"], fg=COLORS["muted"], font=(FONT, 8)
        ).pack(side="left")
        tk.Label(
            bar,
            text="Ctrl+Enter ile analiz",
            bg=COLORS["bg"],
            fg=COLORS["muted"],
            font=(FONT, 8),
        ).pack(side="right")


def main() -> None:
    enable_dpi_awareness()
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
