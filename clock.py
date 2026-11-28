#!/usr/bin/env python3
"""
FloatClock - a tiny always-on-top, draggable, scalable desktop clock.
No dependencies (Python 3 + tkinter only).

Drag:        left mouse button
Scale:       mouse wheel  (or Ctrl + / Ctrl -)
Menu:        right click  (24h, seconds, opacity, quit)
Quit:        Esc or menu
"""
import json
import os
import sys
import time
import tkinter as tk
import tkinter.font as tkfont

CFG = os.path.join(os.path.expanduser("~"), ".floatclock.json")


def _as_int(val, default):
    try:
        return int(round(float(val)))
    except (TypeError, ValueError):
        return default


def _as_float(val, default):
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


class FloatClock:
    NORM_BG, NORM_FG = "#161616", "#f5f5f5"
    BLINK_BG, BLINK_FG = "#ffd400", "#000000"   # yellow background, black text
    BLINK_TIMES = 5          # number of yellow flashes
    BLINK_MS = 200           # on/off interval in milliseconds
    ALERT_EVERY_MIN = 5      # blink every N minutes (on the clock: :00, :05, :10 ...)

    def __init__(self):
        cfg = {}
        try:
            with open(CFG, encoding="utf-8") as f:
                loaded = json.load(f)
                if isinstance(loaded, dict):
                    cfg = loaded
        except Exception:
            pass

        r = self.root = tk.Tk()   # must exist before creating tk variables

        self.size = max(8, min(400, _as_int(cfg.get("size"), 40)))
        self.h24 = tk.BooleanVar(master=r, value=bool(cfg.get("h24", True)))
        self.secs = tk.BooleanVar(master=r, value=bool(cfg.get("secs", True)))
        self.alpha = max(0.1, min(1.0, _as_float(cfg.get("alpha"), 0.9)))
        self.dx = None
        self.dy = None
        self.menu_open = False

        r.title("FloatClock")
        r.configure(bg=self.NORM_BG)
        r.overrideredirect(True)          # no title bar
        r.attributes("-topmost", True)    # always on top
        try:
            r.attributes("-alpha", self.alpha)
        except tk.TclError:
            pass

        family = tkfont.nametofont("TkFixedFont").actual("family")
        self.font = tkfont.Font(family=family, size=self.size, weight="bold")
        self.lbl = tk.Label(r, font=self.font, fg=self.NORM_FG, bg=self.NORM_BG,
                            padx=14, pady=6, cursor="fleur")
        self.lbl.pack()

        x = _as_int(cfg.get("x"), 100)
        y = _as_int(cfg.get("y"), 100)
        r.geometry(f"+{x}+{y}")
        r.update_idletasks()

        # menu
        m = self.menu = tk.Menu(r, tearoff=0)
        m.add_checkbutton(label="24-hour", variable=self.h24,
                          command=self.on_toggle)
        m.add_checkbutton(label="Show seconds", variable=self.secs,
                          command=self.on_toggle)
        m.add_separator()
        for pct in (100, 90, 75, 50, 30):
            m.add_command(label=f"Opacity {pct}%",
                          command=lambda p=pct: self.set_alpha(p / 100))
        m.add_separator()
        m.add_command(label="Quit", command=self.quit)

        # bindings (bind on root only; child label events propagate to root)
        r.bind("<ButtonPress-1>", self.start_drag)
        r.bind("<B1-Motion>", self.drag)
        r.bind("<ButtonRelease-1>", self.end_drag)
        r.bind("<MouseWheel>", self.wheel)                  # Win / macOS
        r.bind("<Button-4>", lambda _: self.scale(+4))      # Linux
        r.bind("<Button-5>", lambda _: self.scale(-4))
        r.bind("<Button-3>", self.popup)
        if sys.platform == "darwin":
            r.bind("<Button-2>", self.popup)                # macOS
        r.bind("<Escape>", lambda _: self.quit())
        r.bind("<Control-plus>", lambda _: self.scale(+4))
        r.bind("<Control-equal>", lambda _: self.scale(+4))
        r.bind("<Control-KP_Add>", lambda _: self.scale(+4))
        r.bind("<Control-minus>", lambda _: self.scale(-4))
        r.bind("<Control-KP_Subtract>", lambda _: self.scale(-4))
        r.protocol("WM_DELETE_WINDOW", self.quit)

        self.blinking = False
        now = time.localtime()
        self.last_key = (now.tm_yday, now.tm_hour, now.tm_min)  # no blink at launch

        self.tick()
        r.mainloop()

    # --- behaviour ---------------------------------------------------------
    def update_time(self, now=None):
        if now is None:
            now = time.localtime()
        fmt = ("%H:%M" if self.h24.get() else "%I:%M") + (":%S" if self.secs.get() else "")
        if not self.h24.get():
            fmt += " %p"
        self.lbl.config(text=time.strftime(fmt, now))
        return now

    def tick(self):
        now = self.update_time()
        key = (now.tm_yday, now.tm_hour, now.tm_min)
        if key != self.last_key:
            self.last_key = key
            if now.tm_min % self.ALERT_EVERY_MIN == 0 and not self.blinking:
                self.blink()

        if not self.menu_open:
            self.root.lift()                       # keep on top
            self.root.attributes("-topmost", True)
        self.root.after(250, self.tick)

    def blink(self, step=0):
        """Flash yellow bg / black text BLINK_TIMES times, toggling every BLINK_MS."""
        if step >= self.BLINK_TIMES * 2:
            self.root.configure(bg=self.NORM_BG)
            self.lbl.config(bg=self.NORM_BG, fg=self.NORM_FG)
            self.blinking = False
            return
        self.blinking = True
        if step % 2 == 0:
            self.root.configure(bg=self.BLINK_BG)
            self.lbl.config(bg=self.BLINK_BG, fg=self.BLINK_FG)
        else:
            self.root.configure(bg=self.NORM_BG)
            self.lbl.config(bg=self.NORM_BG, fg=self.NORM_FG)
        self.root.after(self.BLINK_MS, self.blink, step + 1)

    def on_toggle(self):
        self.update_time()
        self.fit()
        self.save()

    def start_drag(self, e):
        self.root.focus_force()
        self.dx = e.x_root - self.root.winfo_x()
        self.dy = e.y_root - self.root.winfo_y()

    def drag(self, e):
        if self.dx is None or self.dy is None:
            return
        self.root.geometry(f"+{e.x_root - self.dx}+{e.y_root - self.dy}")

    def end_drag(self, _):
        self.dx = None
        self.dy = None
        self.save()

    def wheel(self, e):
        if e.delta == 0:
            return
        self.scale(+4 if e.delta > 0 else -4)

    def scale(self, step):
        self.size = max(8, min(400, self.size + step))
        self.font.configure(size=self.size)
        self.fit()
        self.save()

    def fit(self):
        self.root.update_idletasks()

    def set_alpha(self, a):
        self.alpha = max(0.1, min(1.0, float(a)))
        try:
            self.root.attributes("-alpha", self.alpha)
        except tk.TclError:
            pass
        self.save()

    def popup(self, e):
        self.menu_open = True
        try:
            self.menu.tk_popup(e.x_root, e.y_root)
        finally:
            self.menu.grab_release()
            self.menu_open = False

    def save(self):
        try:
            with open(CFG, "w", encoding="utf-8") as f:
                json.dump({"x": self.root.winfo_x(), "y": self.root.winfo_y(),
                           "size": self.size, "alpha": self.alpha,
                           "h24": self.h24.get(), "secs": self.secs.get()}, f)
        except Exception:
            pass

    def quit(self):
        self.save()
        self.root.destroy()


if __name__ == "__main__":
    FloatClock()
