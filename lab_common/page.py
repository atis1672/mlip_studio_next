"""What every page of a laboratory window has: a small form, a run/tick/seek cycle and a table to save."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

C1, C2, C3, C4 = "#2563eb", "#d97706", "#16a34a", "#dc2626"


def fmt_energy(ev: float) -> str:
    for lim, name in ((1e12, "TeV"), (1e9, "GeV"), (1e6, "MeV"), (1e3, "keV")):
        if ev >= lim:
            return f"{ev / lim:.4g} {name}"
    return f"{ev:.4g} eV"


class Page:
    """Controls and results of one page. start() begins a run, tick(dt) is called some 30 times a second."""
    key = ""

    def __init__(self, app):
        self.app, self.t = app, app.t
        self.frame = tk.Frame(app.left, bg=app.pal["bg"])
        self.vars: dict[str, tk.StringVar] = {}
        self.maps: dict[str, dict] = {}
        self.running = False
        self.info_lines: list[str] = []
        self._row = 0
        self.build()

    def clear_form(self):
        for w in self.frame.winfo_children():
            w.destroy()
        self.vars, self.maps, self._row = {}, {}, 0

    # ------------------------------------------------------------- small form
    def field(self, name, label, value, choices=None):
        """An entry, or a list when choices ({value: shown text}) are given; the value is read with get()."""
        p = self.app.pal
        wide = choices is not None and max(len(v) for v in choices.values()) > 22
        tk.Label(self.frame, text=self.t(label), bg=p["bg"], fg=p["ink"], anchor="w").grid(row=self._row, column=0, sticky="w", pady=2, columnspan=2 if wide else 1)
        var = tk.StringVar(master=self.frame)
        self.vars[name] = var
        if choices is not None:
            self.maps[name] = choices
            w = ttk.Combobox(self.frame, textvariable=var, values=list(choices.values()), state="readonly", width=34 if wide else 16)
        else:
            w = ttk.Entry(self.frame, textvariable=var, width=18)
            w.bind("<Return>", lambda _e: self.app.start())
        if wide:
            self._row += 1
            w.grid(row=self._row, column=0, columnspan=2, sticky="ew", pady=(0, 4))
        else:
            w.grid(row=self._row, column=1, sticky="ew", pady=2, padx=(6, 0))
        self.frame.columnconfigure(1, weight=1)
        self._row += 1
        self.put(name, value)
        return w

    def pair(self, label, *fields):
        """Two entries behind one label; fields are (name, value), read with get() like the others."""
        p = self.app.pal
        tk.Label(self.frame, text=self.t(label), bg=p["bg"], fg=p["ink"], anchor="w").grid(row=self._row, column=0, sticky="w", pady=2)
        box = tk.Frame(self.frame, bg=p["bg"])
        box.grid(row=self._row, column=1, sticky="ew", pady=2, padx=(6, 0))
        for i, (name, value) in enumerate(fields):
            self.vars[name] = tk.StringVar(master=self.frame)
            w = ttk.Entry(box, textvariable=self.vars[name], width=6)
            w.bind("<Return>", lambda _e: self.app.start())
            w.grid(row=0, column=i, sticky="ew", padx=(4 * i, 0))
            box.columnconfigure(i, weight=1)
            self.put(name, value)
        self._row += 1

    def wide(self, name, label, value):
        """An entry over the whole width, below its label (for lists of elements or layers)."""
        p = self.app.pal
        tk.Label(self.frame, text=self.t(label), bg=p["bg"], fg=p["ink"], anchor="w").grid(row=self._row, column=0, columnspan=2, sticky="w", pady=(2, 0))
        self.vars[name] = tk.StringVar(master=self.frame)
        w = ttk.Entry(self.frame, textvariable=self.vars[name])
        w.bind("<Return>", lambda _e: self.app.start())
        w.grid(row=self._row + 1, column=0, columnspan=2, sticky="ew", pady=(0, 4))
        self._row += 2
        self.put(name, value)
        return w

    def button(self, label, command):
        w = ttk.Button(self.frame, text=self.t(label), command=lambda: self.app.guard(command))
        w.grid(row=self._row, column=0, columnspan=2, sticky="ew", pady=2)
        self._row += 1
        return w

    def get(self, name):
        v = self.vars[name].get()
        if name in self.maps:
            return next((k for k, s in self.maps[name].items() if s == v), next(iter(self.maps[name])))
        return v

    def put(self, name, value):
        self.vars[name].set(self.maps[name].get(value, "") if name in self.maps else (f"{value:g}" if isinstance(value, (int, float)) else str(value)))

    def num(self, name, label, lo, hi, integer=False):
        try:
            v = float(self.get(name).strip().replace(",", "."))
        except ValueError:
            v = float("nan")
        if not lo <= v <= hi:
            raise ValueError(self.t("bad", f=f"{self.t(label)} ({lo:g} … {hi:g})"))
        return int(round(v)) if integer else v

    def build(self): ...
    def scene(self): ...

    def halt(self):
        """The Stop button, another page, or a new start."""
        self.running = False

    def reset(self): ...                      # the page is shown again: forget the last result
    def opened(self): ...                     # after the first drawing

    def changed(self):                        # a command changed a setting
        self.scene()
    def start(self): ...
    def tick(self, dt): ...
    def replay(self): ...
    def seek(self, u): ...
    def progress(self): return None
    def table(self): return None
    def message(self, kind, data): ...
    def pick(self, x, y): ...

    def apply(self, act, val) -> bool:
        return False

    def info(self, lines):
        self.info_lines = lines
        self.app.set_info("\n".join(lines))
