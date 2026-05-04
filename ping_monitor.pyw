
import tkinter as tk
import subprocess
import threading
import re
import winsound
import time
from collections import deque

# ── Defaults ──────────────────────────────────────────────────────────────────
TARGET            = "1.1.1.1"
PING_INTERVAL_MS  = 1000
GRAPH_SAMPLES     = 40
TIMEOUT_THRESHOLD = 2      # consecutive timeouts before beep
BEEP_COUNT        = 0      # 0 = repeat until resolved
BEEP_FREQ         = 880
BEEP_DUR          = 300

WIDTH   = 160
HEIGHT  = 60
TITLE_H = 14
GRAPH_H = 22

BG        = "#0b0c10"
PANEL     = "#11141a"
TEXT      = "#d7dbea"
TEXT_DIM  = "#7c8399"
ACCENT    = "#4f98a3"
GOOD      = "#78c850"
WARN      = "#f0c64f"
ERROR     = "#ff6b7a"
BTN_HOVER = "#1b2029"
GRID      = "#1f2430"
LINE_FILL = "#18323b"
MENU_BG   = "#161b24"
MENU_FG   = "#c8cce0"
MENU_SEL  = "#1f2d3d"

PRESET_IPS = ["1.1.1.1", "8.8.8.8", "8.8.4.4", "9.9.9.9", "208.67.222.222"]


class PingState:
    def __init__(self):
        self.history              = deque(maxlen=GRAPH_SAMPLES)
        self.max_ping             = 0
        self.avg_ping             = 0
        self.current              = None
        self.errors               = 0
        self.consecutive_timeouts = 0
        self.total_sent           = 0
        self.beeping              = False
        self.alert_fired          = False  # True after counted beep has played

state   = PingState()
running = True
settings = {
    "target":      TARGET,
    "threshold":   TIMEOUT_THRESHOLD,
    "beep_count":  BEEP_COUNT,
    "always_on_top": False,
}


def do_ping(host):
    try:
        out = subprocess.check_output(
            ["ping", "-n", "1", "-w", "1000", host],
            stderr=subprocess.DEVNULL,
            creationflags=0x08000000
        ).decode(errors="ignore")
        m = re.search(r"time[=<](\d+)ms", out)
        return int(m.group(1)) if m else None
    except Exception:
        return None


def do_beep():
    count = settings["beep_count"]
    if count == 0:
        # repeat until ping recovers (state.beeping cleared by ping_loop on recovery)
        while state.beeping and running:
            winsound.Beep(BEEP_FREQ, 200)
            time.sleep(0.5)
    else:
        # play exactly count beeps, then DONE — no more beeps this outage
        for _ in range(count):
            if not running:
                break
            winsound.Beep(BEEP_FREQ, 200)
            time.sleep(0.5)
    state.beeping = False


def ping_loop(callback):
    global running
    while running:
        ms = do_ping(settings["target"])
        state.total_sent += 1
        if ms is None:
            state.errors += 1
            state.consecutive_timeouts += 1
            state.current = None
            state.history.append(None)
            # Only trigger once per outage — alert_fired gates re-entry
            if state.consecutive_timeouts >= settings["threshold"] and not state.alert_fired:
                state.alert_fired = True   # set BEFORE spawning thread; never fires again this outage
                state.beeping = True
                threading.Thread(target=do_beep, daemon=True).start()
        else:
            state.beeping = False          # stops "repeat" loop in do_beep
            state.alert_fired = False      # allow beep on next outage
            state.consecutive_timeouts = 0
            state.current = ms
            state.history.append(ms)
            state.max_ping = max(state.max_ping, ms)
            valid = [v for v in state.history if v is not None]
            state.avg_ping = int(sum(valid) / len(valid)) if valid else 0
        callback()
        time.sleep(PING_INTERVAL_MS / 1000)


def reset_stats():
    state.history.clear()
    state.max_ping             = 0
    state.avg_ping             = 0
    state.current              = None
    state.errors               = 0
    state.consecutive_timeouts = 0
    state.total_sent           = 0
    state.beeping              = False
    state.alert_fired          = False


class MiniGraph(tk.Canvas):
    def __init__(self, parent):
        super().__init__(parent, width=WIDTH - 8, height=GRAPH_H,
                         bg=PANEL, highlightthickness=0, bd=0)

    def redraw(self):
        self.delete("all")
        w = self.winfo_width() or (WIDTH - 8)
        h = self.winfo_height() or GRAPH_H
        vals = list(state.history)
        if not vals:
            return

        for y in (h * 0.25, h * 0.5, h * 0.75):
            self.create_line(0, y, w, y, fill=GRID)

        peak = max([v for v in vals if v is not None], default=1)
        peak = max(peak, 1)
        step = w / max(len(vals) - 1, 1)
        points = []
        last_pt = None

        for i, v in enumerate(vals):
            x = i * step
            if v is None:
                if last_pt:
                    self.create_line(last_pt[0], last_pt[1], x, h - 2, fill=ERROR, width=1)
                self.create_line(x, h - 1, x, h - 7, fill=ERROR, width=1)
                last_pt = None
                continue
            y = h - 2 - ((v / peak) * (h - 4))
            points.extend([x, y])
            last_pt = (x, y)

        if len(points) >= 4:
            fill_poly = [points[0], h - 1] + points + [points[-2], h - 1]
            self.create_polygon(fill_poly, fill=LINE_FILL, outline="")
            self.create_line(points, fill=ACCENT, width=1.4, smooth=False)

        if state.current is not None and len(points) >= 2:
            x, y = points[-2], points[-1]
            color = GOOD if state.current < 50 else WARN if state.current < 150 else ERROR
            self.create_oval(x - 1.5, y - 1.5, x + 1.5, y + 1.5, fill=color, outline=color)


def toggle_always_on_top(app):
    settings["always_on_top"] = not settings["always_on_top"]
    app.attributes("-topmost", settings["always_on_top"])


class ContextMenu(tk.Toplevel):
    """Custom dark-themed context menu."""
    def __init__(self, parent, x, y):
        super().__init__(parent)
        self.overrideredirect(True)
        self.configure(bg=MENU_BG)
        self.attributes("-topmost", True)
        self._parent = parent

        outer = tk.Frame(self, bg="#2a3040", padx=1, pady=1)
        outer.pack()
        inner = tk.Frame(outer, bg=MENU_BG, padx=0, pady=4)
        inner.pack()

        self._build(inner)

        self.update_idletasks()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        mw = self.winfo_reqwidth()
        mh = self.winfo_reqheight()
        # keep on screen
        cx = min(x, sw - mw - 4)
        cy = min(y, sh - mh - 4)
        self.geometry(f"+{cx}+{cy}")
        self.focus_set()
        self.bind("<FocusOut>", lambda e: self.destroy())
        self.bind("<Escape>",   lambda e: self.destroy())

    # ── helpers ────────────────────────────────────────────────────────────
    def separator(self, parent):
        tk.Frame(parent, bg="#2a3040", height=1).pack(fill="x", padx=6, pady=2)

    def section_label(self, parent, text):
        tk.Label(parent, text=text, bg=MENU_BG, fg="#4a5568",
                 font=("Segoe UI", 6, "bold"), anchor="w", padx=8, pady=2
                 ).pack(fill="x")

    def item(self, parent, text, command=None, checked=False, disabled=False):
        color = "#3a4050" if disabled else MENU_FG
        check = "✓ " if checked else "   "
        row = tk.Frame(parent, bg=MENU_BG, cursor="arrow")
        row.pack(fill="x")
        lbl = tk.Label(row, text=check + text, bg=MENU_BG, fg=color,
                       font=("Segoe UI", 7), anchor="w", padx=8, pady=2)
        lbl.pack(fill="x")
        if not disabled and command:
            def on_enter(e, r=row, l=lbl):
                r.configure(bg=MENU_SEL); l.configure(bg=MENU_SEL)
            def on_leave(e, r=row, l=lbl):
                r.configure(bg=MENU_BG); l.configure(bg=MENU_BG)
            def on_click(e, c=command):
                self.destroy(); c()
            for w in (row, lbl):
                w.bind("<Enter>", on_enter)
                w.bind("<Leave>", on_leave)
                w.bind("<Button-1>", on_click)

    # ── menu structure ──────────────────────────────────────────────────────
    def _build(self, p):
        cur_ip = settings["target"]
        cur_thr = settings["threshold"]
        cur_bc  = settings["beep_count"]

        # ── Set IP ──────────────────────────────────────────────────────────
        self.section_label(p, "SET IP TO PING")
        for ip in PRESET_IPS:
            def _set_ip(i=ip):
                settings["target"] = i
                reset_stats()
                self._parent.host_lbl.config(text=i)
            self.item(p, ip, _set_ip, checked=(ip == cur_ip))

        # custom IP
        def _custom_ip():
            self._parent.prompt_custom_ip()
        self.item(p, "Custom…", _custom_ip,
                  checked=(cur_ip not in PRESET_IPS))

        self.separator(p)

        # ── Timeout threshold ────────────────────────────────────────────────
        self.section_label(p, "BEEP AFTER N TIMEOUTS")
        for n in range(2, 7):
            def _set_thr(v=n):
                settings["threshold"] = v
            self.item(p, f"{n} in a row", _set_thr, checked=(n == cur_thr))

        self.separator(p)

        # ── Beep count ───────────────────────────────────────────────────────
        self.section_label(p, "NUMBER OF BEEPS")
        for label, val in [("Repeat until resolved", 0), ("1×", 1), ("2×", 2), ("3×", 3), ("5×", 5)]:
            def _set_bc(v=val):
                settings["beep_count"] = v
            self.item(p, label, _set_bc, checked=(val == cur_bc))

        self.separator(p)

        # ── Misc ─────────────────────────────────────────────────────────────
        self.item(p, "Always on top", lambda: toggle_always_on_top(self._parent),
                  checked=settings["always_on_top"])
        self.item(p, "Reset stats", reset_stats)
        self.item(p, "Exit",        self._parent.on_close)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.overrideredirect(True)
        self.geometry(f"{WIDTH}x{HEIGHT}+200+200")
        self.configure(bg=BG)
        self.resizable(False, False)
        self.attributes("-topmost", False)
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self._drag_x = self._drag_y = 0
        self._menu = None

        outer = tk.Frame(self, bg=BG, bd=0, highlightthickness=1, highlightbackground="#242a34")
        outer.pack(fill="both", expand=True)

        # ── Title bar ────────────────────────────────────────────────────────
        titlebar = tk.Frame(outer, bg=BG, height=TITLE_H)
        titlebar.pack(fill="x")
        titlebar.pack_propagate(False)

        self.host_lbl = tk.Label(titlebar, text=settings["target"], bg=BG, fg=TEXT_DIM, font=("Segoe UI", 6))
        self.host_lbl.pack(side="left", padx=(4, 0))

        btns = tk.Frame(titlebar, bg=BG)
        btns.pack(side="right", padx=1)
        self.min_btn   = tk.Label(btns, text="–", bg=BG, fg=TEXT_DIM, width=2, font=("Segoe UI", 7))
        self.min_btn.pack(side="left")
        self.close_btn = tk.Label(btns, text="×", bg=BG, fg=TEXT_DIM, width=2, font=("Segoe UI", 7))
        self.close_btn.pack(side="left")

        for btn, cmd, hover in [
            (self.min_btn,   self.minimize,  BTN_HOVER),
            (self.close_btn, self.on_close,  "#33161a"),
        ]:
            btn.bind("<Button-1>", lambda e, c=cmd: c())
            btn.bind("<Enter>",    lambda e, b=btn, h=hover: b.config(bg=h, fg=TEXT))
            btn.bind("<Leave>",    lambda e, b=btn: b.config(bg=BG,   fg=TEXT_DIM))

        # ── Body ─────────────────────────────────────────────────────────────
        body = tk.Frame(outer, bg=PANEL)
        body.pack(fill="both", expand=True, padx=3, pady=(0, 3))

        row1 = tk.Frame(body, bg=PANEL)
        row1.pack(fill="x", pady=(1, 0), padx=4)
        self.ping_lbl   = tk.Label(row1, text="--ms",  bg=PANEL, fg=TEXT, font=("Consolas", 9, "bold"))
        self.ping_lbl.pack(side="left")
        self.status_lbl = tk.Label(row1, text="OK",    bg=PANEL, fg=GOOD, font=("Segoe UI", 6, "bold"))
        self.status_lbl.pack(side="right")

        row2 = tk.Frame(body, bg=PANEL)
        row2.pack(fill="x", padx=4)
        self.meta_lbl = tk.Label(row2, text="M:0 A:0 E:0", bg=PANEL, fg=TEXT_DIM, font=("Segoe UI", 5))
        self.meta_lbl.pack(side="left")

        self.graph = MiniGraph(body)
        self.graph.pack(fill="x", padx=4, pady=(1, 1))

        # ── Drag + right-click bindings ──────────────────────────────────────
        drag_widgets = (titlebar, outer, self.host_lbl, body, row1, row2, self.meta_lbl)
        for w in drag_widgets:
            w.bind("<Button-1>",   self.start_move)
            w.bind("<B1-Motion>",  self.on_move)
            w.bind("<Button-3>",   self.show_context_menu)

        for w in (self.graph, self.ping_lbl, self.status_lbl):
            w.bind("<Button-3>", self.show_context_menu)

        threading.Thread(target=ping_loop, args=(self.schedule_update,), daemon=True).start()

    # ── drag ─────────────────────────────────────────────────────────────────
    def start_move(self, event):
        self._drag_x = event.x_root - self.winfo_x()
        self._drag_y = event.y_root - self.winfo_y()

    def on_move(self, event):
        self.geometry(f"+{event.x_root - self._drag_x}+{event.y_root - self._drag_y}")

    # ── context menu ─────────────────────────────────────────────────────────
    def show_context_menu(self, event):
        if self._menu and self._menu.winfo_exists():
            self._menu.destroy()
        self._menu = ContextMenu(self, event.x_root, event.y_root)

    # ── custom IP prompt ─────────────────────────────────────────────────────
    def prompt_custom_ip(self):
        dlg = tk.Toplevel(self)
        dlg.overrideredirect(True)
        dlg.configure(bg=MENU_BG)
        dlg.attributes("-topmost", True)
        outer = tk.Frame(dlg, bg="#2a3040", padx=1, pady=1)
        outer.pack()
        inner = tk.Frame(outer, bg=MENU_BG, padx=8, pady=6)
        inner.pack()
        tk.Label(inner, text="Enter IP or hostname:", bg=MENU_BG, fg=MENU_FG,
                 font=("Segoe UI", 7)).pack(anchor="w")
        entry = tk.Entry(inner, bg="#1a2030", fg=MENU_FG, insertbackground=MENU_FG,
                         relief="flat", font=("Consolas", 8), width=20, bd=2)
        entry.insert(0, settings["target"])
        entry.pack(pady=3)
        entry.focus_set()
        entry.select_range(0, "end")

        def confirm(*_):
            val = entry.get().strip()
            if val:
                settings["target"] = val
                reset_stats()
                self.host_lbl.config(text=val)
            dlg.destroy()

        def cancel(*_):
            dlg.destroy()

        bf = tk.Frame(inner, bg=MENU_BG)
        bf.pack(fill="x")
        ok_btn = tk.Label(bf, text="OK", bg="#1a3a28", fg=GOOD,
                          font=("Segoe UI", 7, "bold"), padx=8, pady=2, cursor="hand2")
        ok_btn.pack(side="left", padx=(0, 4))
        cn_btn = tk.Label(bf, text="Cancel", bg="#2a1820", fg=ERROR,
                          font=("Segoe UI", 7), padx=6, pady=2, cursor="hand2")
        cn_btn.pack(side="left")
        ok_btn.bind("<Button-1>", confirm)
        cn_btn.bind("<Button-1>", cancel)
        entry.bind("<Return>", confirm)
        entry.bind("<Escape>", cancel)

        dlg.update_idletasks()
        x = self.winfo_x() + (WIDTH  - dlg.winfo_reqwidth())  // 2
        y = self.winfo_y() + (HEIGHT - dlg.winfo_reqheight()) // 2
        dlg.geometry(f"+{x}+{y}")

    # ── minimize ──────────────────────────────────────────────────────────────
    def minimize(self):
        self.overrideredirect(False)
        self.iconify()
        self.after(200, self.restore_borderless)

    def restore_borderless(self):
        if self.state() == "normal":
            self.overrideredirect(True)
        else:
            self.after(200, self.restore_borderless)

    # ── ui refresh ───────────────────────────────────────────────────────────
    def schedule_update(self):
        self.after(0, self.refresh_ui)

    def refresh_ui(self):
        if state.current is None:
            self.ping_lbl.config(text="timeout", fg=ERROR)
        else:
            color = GOOD if state.current < 50 else WARN if state.current < 150 else ERROR
            self.ping_lbl.config(text=f"{state.current}ms", fg=color)

        if state.consecutive_timeouts >= settings["threshold"]:
            self.status_lbl.config(text="ALERT", fg=ERROR)
        elif state.consecutive_timeouts == 1:
            self.status_lbl.config(text="WARN", fg=WARN)
        else:
            self.status_lbl.config(text="OK", fg=GOOD)

        self.meta_lbl.config(text=f"M:{state.max_ping} A:{state.avg_ping} E:{state.errors}")
        self.graph.redraw()

    def on_close(self):
        global running
        running = False
        self.destroy()


if __name__ == "__main__":
    app = App()
    app.mainloop()
