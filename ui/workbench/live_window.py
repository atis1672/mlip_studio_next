"""Live view: the atoms of the running calculation as they move (stage 46).

While this window is open it keeps the file "live.on" in the running job's temporary folder; the worker then writes the
present geometry to "live.json" a few times a second (see LIVE in services/calculators/mlip_worker.py). Every picture is a
geometry the calculation has really reached: positions are neither interpolated nor enlarged. In Monte Carlo the frames
are accepted states and their order is not time.
"""
from __future__ import annotations

import json
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk

import numpy as np

from ui import icons
from services.i18n.decimals import shown
from services.i18n import i18n
from ui.viewer.structure_3d_canvas import Structure3DViewer
from ui.textsize import fnt
from ui.workbench.ui_kit import Flow

t = i18n.t
COLORS = ("element", "disp", "speed", "force")
UNITS = {"disp": "Å", "speed": "m/s", "force": "eV/Å"}
ARROWS = ("none", "speed", "force")
ARROW_FS = (2, 5, 10, 20, 50, 100, 200, 500, 1000)
KEEP = 600                 # frames kept for going back
TRAIL = 40                 # frames in a trail
STOPS = ((37, 99, 235), (250, 204, 21), (220, 38, 38))        # low, middle, high
STILL_SECONDS = 4.0


def ramp(x: float) -> tuple[int, int, int]:
    """Blue - yellow - red for 0 ... 1."""
    x = min(1.0, max(0.0, float(x))) * 2.0
    a, b, f = (STOPS[0], STOPS[1], x) if x <= 1.0 else (STOPS[1], STOPS[2], x - 1.0)
    return tuple(int(round(p + (q - p) * f)) for p, q in zip(a, b))


def read_frame(folder) -> dict | None:
    """The newest frame of a running job, or None (no frame yet, or it is being replaced at this moment)."""
    try:
        d = json.loads((Path(folder) / "live.json").read_text(encoding="utf-8"))
        return d if d.get("numbers") and len(d["numbers"]) == len(d["positions"]) else None
    except (OSError, ValueError, TypeError):
        return None


def info_line(d: dict) -> str:
    """Kind of calculation, step and the numbers the worker sent with the frame."""
    q = d.get("info") or {}
    out = [t(f"lv_k_{d.get('kind') or 'opt'}")]
    if "step" in q:
        out.append(f"{t('lv_step')} {q['step']}" + (f" / {q['steps']}" if q.get("steps") else "") + (f" ({t('lv_equil')})" if q.get("equilibration") else ""))
    if "time_fs" in q:
        out.append(f"t = {q['time_fs']:.0f} fs" if q["time_fs"] < 1000 else f"t = {q['time_fs'] / 1000:.3f} ps")
    if "temperature_k" in q:
        out.append(f"T = {q['temperature_k']:.0f} K")
    if "temperature_set_k" in q:
        out.append(f"T = {q['temperature_set_k']:.0f} K")
    if "energy_ev" in q:
        out.append(f"E = {q['energy_ev']:.4f} eV")
    if "fmax_ev_a" in q:
        out.append(f"fmax = {q['fmax_ev_a']:.4f} eV/Å")
    if "barrier_ev" in q:
        out.append(f"{t('lv_barrier')} ≈ {q['barrier_ev']:.3f} eV")
    if "molecules" in q:
        out.append(f"{q['molecules']} {t('lv_molecules')}")
    return shown("   ·   ".join(out))


def compact(d: dict, folder: str = "") -> dict:
    """A frame as arrays, with the length of each vector: what the window keeps."""
    f = {"job": folder, "seq": d["seq"], "phase": d.get("phase", 0), "kind": d.get("kind", ""), "info": d.get("info") or {}, "numbers": list(d["numbers"]),
         "pos": np.asarray(d["positions"], np.float32), "cell": np.asarray(d["cell"], float), "pbc": d["pbc"]}
    for name, key in (("speed", "velocities_m_s"), ("force", "forces_ev_a")):
        if d.get(key):
            f["v_" + name] = np.asarray(d[key], np.float32)
            f[name] = np.linalg.norm(f["v_" + name], axis=1)
    if d.get("displacement_a"):
        f["disp"] = np.asarray(d["displacement_a"], np.float32)
    return f


def arrow_scale(mode: str, rms: float) -> float:
    """A round scale that makes a typical arrow about 1 Å long: femtoseconds for velocities (m/s), eV/Å per Å for forces."""
    if mode == "speed":
        return float(min(ARROW_FS, key=lambda x: abs(np.log(max(rms, 1e-9) * 1e-5 * x))))
    e = 10.0 ** np.floor(np.log10(max(rms, 1e-9)))
    return float(min((e, 2 * e, 5 * e, 10 * e), key=lambda x: abs(np.log(max(rms, 1e-9) / x))))


class LiveWindow(tk.Toplevel):
    def __init__(self, app) -> None:
        super().__init__(app.root)
        self.app = app
        p = app._T
        self.configure(bg=p["bg"])
        self.title(t("lv_title"))
        self.transient(app.root)
        self.minsize(460, 360)
        self.bind("<Escape>", lambda _e: (app._popup_windows.pop("live", None), self.destroy()))
        head = tk.Frame(self, bg=p["surface"], highlightbackground=p["line"], highlightthickness=1, padx=10, pady=5)
        head.pack(fill="x", padx=8, pady=(8, 4))
        name = tk.Label(head, text=t("lv_title"), font=fnt("TkDefaultFont", 10, "bold"), bg=p["surface"], fg=p["ink"])
        name.pack(side="left")
        self._words: list[tuple] = [(name, "lv_title", "")]              # what is written again when the language changes
        from ui.workbench.child_windows import add_fill_button
        add_fill_button(self, head, app.child_windows.area).pack(side="right", padx=(6, 0))
        self.labels = [t(f"lv_c_{c}") for c in COLORS]
        self.arrow_labels = [t(f"lv_a_{a}") for a in ARROWS]
        row = Flow(self, gap=10, pad=2, bg=p["bg"])                      # goes on in a second line in a narrow window
        row.pack(fill="x", padx=8)
        self.color_var = self._choice(row, p, "lv_color", self.labels, 14)
        self.arrow_var = self._choice(row, p, "lv_arrows", self.arrow_labels, 8)
        self.trail_var = tk.BooleanVar(master=self, value=False)
        self._words += [(row.add(ttk.Checkbutton(row, text=t("lv_trails"), variable=self.trail_var, command=self._redraw)), "lv_trails", ""),
                        (row.add(ttk.Button(row, text=t("lv_tools"), command=self.toggle_tools)), "lv_tools", "")]
        self.info = tk.Label(self, text=t("lv_wait"), bg=p["bg"], fg=p["ink"], anchor="w", justify="left", wraplength=700)
        self.info.pack(fill="x", padx=12)
        self.info.bind("<Configure>", lambda e: self.info.configure(wraplength=max(200, e.width - 8)))
        self.legend = tk.Canvas(self, height=20, bg=p["bg"], highlightthickness=0)
        self.legend.pack(fill="x", padx=12)
        # bottom first, so that a small window takes the room from the picture and not from the controls
        self.graph = tk.Canvas(self, height=74, bg=p["surface"], highlightbackground=p["line"], highlightthickness=1)
        self.graph.pack(side="bottom", fill="x", padx=8, pady=(2, 8))
        self.graph.bind("<Configure>", lambda _e: self._draw_graph())
        bar = tk.Frame(self, bg=p["bg"])
        bar.pack(side="bottom", fill="x", padx=8)
        self.btn_pause = ttk.Button(bar, text=t("lv_pause"), command=self.toggle_pause)
        icons.put(self.btn_pause, "pause")
        self.btn_pause.pack(side="left")
        self.slider = tk.Scale(bar, from_=1, to=1, orient="horizontal", showvalue=0, bg=p["accent"], troughcolor=p["line"], activebackground=p["accent"],
                               highlightthickness=0, bd=0, sliderrelief="flat", sliderlength=18, width=12, command=self._on_slider)
        self.slider.pack(side="left", fill="x", expand=True, padx=8)
        body = tk.Frame(self, bg=p["surface"], highlightbackground=p["line"], highlightthickness=1)
        body.pack(fill="both", expand=True, padx=8, pady=2)
        self.viewer = Structure3DViewer(body)
        self.viewer.pack(fill="both", expand=True)
        self.viewer.quiet = True                 # the room belongs to the atoms; the mouse turns, moves and zooms as usual
        self.viewer.cell_mode_user = "cell"      # atoms of the cell only, no faded images; the user's own setting is not changed
        self.tools = False
        self.viewer.show_tools(False)
        here = app.loaded_atoms.get(app.active_structure_id)
        if here is not None and len(here):       # before the first frame: the structure open in the program, not the viewer's own example
            self.viewer.structure_name = here.get_chemical_formula()
            self.viewer.show_live(here.copy(), None, restart=True)
        self.paused = False
        self.frames: list[dict] = []         # the newest KEEP frames of the calculation
        self.at = -1                         # index of the frame shown
        self.frame: dict | None = None       # the frame shown
        self.shown = 0                       # frames drawn so far
        self._scale: dict[str, float] = {}   # upper end of each colour scale in this phase
        self._arrow: dict[str, float] = {}   # arrow scale in this phase
        self._mute = False                   # the slider is being set by the program
        self._t_new = time.time()
        self._after = self.after(50, self.poll)
        i18n.add_listener(self._on_language)
        self._drawn_in = p["bg"]
        self.bind("<<ThemeChanged>>", lambda e: e.widget is self and self.after(100, self._new_theme), add="+")

    def _new_theme(self) -> None:
        if self.winfo_exists() and self._drawn_in != self.app._T["bg"]:
            self._drawn_in = self.app._T["bg"]
            self._recolour()

    def _choice(self, head, p, key: str, labels: list[str], width: int) -> tk.StringVar:
        var = tk.StringVar(master=self, value=labels[0])
        both = tk.Frame(head, bg=p["bg"])
        name = tk.Label(both, text=t(key) + ":", bg=p["bg"], fg=p["muted"])
        name.pack(side="left", padx=(0, 4))
        cb = ttk.Combobox(both, textvariable=var, values=labels, state="readonly", width=width)
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda _e: self._redraw())
        head.add(both)
        self._words += [(name, key, ":"), (cb, "", "")]
        return var

    def _on_language(self, _lang: str) -> None:
        """The same choices in the other words."""
        color, arrow = self.color_mode(), self.arrow_mode()
        self.title(t("lv_title"))
        self.labels[:] = [t(f"lv_c_{c}") for c in COLORS]
        self.arrow_labels[:] = [t(f"lv_a_{a}") for a in ARROWS]
        self.color_var.set(self.labels[COLORS.index(color)])
        self.arrow_var.set(self.arrow_labels[ARROWS.index(arrow)])
        boxes = [self.labels, self.arrow_labels]
        for w, key, end in self._words:
            w.configure(text=t(key) + end) if key else w.configure(values=boxes.pop(0))
        self.btn_pause.configure(text=t("lv_resume" if self.paused else "lv_pause"))
        self._recolour()

    def _recolour(self) -> None:
        """The scale of colours, the graphs and the picture in the present language and theme."""
        if self.winfo_exists():
            for c, ground in ((self.legend, "bg"), (self.graph, "surface")):
                c.configure(bg=self.app._T[ground])
            self._redraw()
            self._draw_graph()
            self._status()

    # ------------------------------------------------------------------------------------------ controls
    def color_mode(self) -> str:
        return COLORS[self.labels.index(self.color_var.get())]

    def arrow_mode(self) -> str:
        return ARROWS[self.arrow_labels.index(self.arrow_var.get())]

    def toggle_tools(self) -> None:
        self.tools = not self.tools
        self.viewer.show_tools(self.tools)

    def toggle_pause(self) -> None:
        """Freeze the picture (frames are still collected) or go back to the newest frame."""
        self.paused = not self.paused
        self.btn_pause.configure(text=t("lv_resume" if self.paused else "lv_pause"))
        icons.put(self.btn_pause, "play" if self.paused else "pause")
        if not self.paused and self.frames:
            self.show_index(len(self.frames) - 1)
        self._status()

    def _on_slider(self, v) -> None:
        if self._mute or not self.frames:
            return
        k = max(0, min(len(self.frames) - 1, int(float(v)) - 1))
        if k != self.at:
            if not self.paused:
                self.toggle_pause()
            self.show_index(k)
            self._status()

    def _set_slider(self) -> None:
        self._mute = True
        try:
            self.slider.configure(to=max(1, len(self.frames)))
            self.slider.set(self.at + 1)
        finally:
            self.after_idle(self._unmute)

    def _unmute(self) -> None:
        self._mute = False

    # -------------------------------------------------------------------------------------------- frames
    def poll(self) -> None:
        if not self.winfo_exists():
            return
        t0 = time.time()
        runner = self.app.job_runner
        folder, running = getattr(runner, "live_dir", None), runner.is_running()
        if folder is not None:
            if running:
                try:
                    flag = Path(folder) / "live.on"
                    if not flag.exists():
                        flag.touch()
                except OSError:
                    pass
            d = read_frame(folder)
            if d is not None and not (self.frames and self.frames[-1]["job"] == str(folder) and self.frames[-1]["seq"] == d["seq"]):
                self.add(compact(d, str(folder)))
        self._status()
        # a big structure takes longer to draw: leave the rest of the program at least as much time
        self._after = self.after(max(40, int(1000 * (time.time() - t0))), self.poll)

    def add(self, f: dict) -> None:
        """A new frame of the calculation: keep it, and show it unless the picture is frozen."""
        if self.frames and self.frames[-1]["job"] != f["job"]:
            self.frames = []                          # another job
            self.at = -1
            if self.paused:
                self.toggle_pause()
        self._t_new = time.time()
        self.frames.append(f)
        if len(self.frames) > KEEP:
            del self.frames[0]
            self.at = max(0, self.at - 1)
        if self.paused:
            self._set_slider()
            self._draw_graph()
        else:
            self.show_index(len(self.frames) - 1)

    def show_index(self, k: int) -> None:
        from ase import Atoms
        old, f = self.frame, self.frames[k]
        self.at, self.frame = k, f
        new_atoms = old is None or old["numbers"] != f["numbers"]
        if new_atoms or old["phase"] != f["phase"] or old["job"] != f["job"]:
            self._scale, self._arrow = {}, {}
            self.viewer.wrap_ref = None               # a new motion: the images are chosen again, the camera stays
        at = Atoms(numbers=f["numbers"], positions=f["pos"], cell=f["cell"], pbc=f["pbc"])
        if new_atoms:
            self.viewer.structure_name = at.get_chemical_formula()
        rgb = self._decorate()
        self.viewer.show_live(at, rgb, restart=new_atoms)
        if new_atoms:
            self.viewer.zoom = 1.12
            self.viewer.redraw()
        self.shown += 1
        self._set_slider()
        self._draw_graph()

    def _phase_frames(self) -> list[dict]:
        """The frames up to the one shown that belong to the same motion of the same atoms."""
        f, out = self.frame, []
        for g in reversed(self.frames[: self.at + 1]):
            if g["phase"] != f["phase"] or g["job"] != f["job"] or len(g["numbers"]) != len(f["numbers"]):
                break
            out.append(g)
        return out[::-1]

    def _decorate(self):
        """Colours, arrows and trails of the frame shown; returns the colours."""
        f = self.frame
        mode, arrows, v = self.color_mode(), self.arrow_mode(), self.viewer
        v.trails = None
        if self.trail_var.get():
            tr = np.array([g["pos"] for g in self._phase_frames()[-TRAIL:]], float)
            v.trails = tr if len(tr) > 1 else None
        v.vectors, note = None, ""
        if arrows != "none":
            vec = f.get("v_" + arrows)
            if vec is None:
                note = f"{t('lv_arrows')}: {t('lv_no_value')}"
            else:
                x = self._arrow.setdefault(arrows, arrow_scale(arrows, float(np.sqrt((f[arrows] ** 2).mean()))))
                v.vectors = vec * (1e-5 * x) if arrows == "speed" else vec / x
                note = t(f"lv_a_{arrows}_scale", x=f"{x:g}")
        rgb = None
        top = None
        if mode != "element" and f.get(mode) is not None:
            top = max(float(f[mode].max()), self._scale.get(mode, 0.0), 1e-6)       # the scale only grows, so colours stay comparable
            self._scale[mode] = top
            rgb = [ramp(x / top) for x in f[mode]]
        self._draw_legend(mode, top, note)
        return rgb

    def _redraw(self) -> None:
        if self.frame is not None:
            self.viewer.atom_rgb = self._decorate()
            self.viewer.redraw()

    # ------------------------------------------------------------------------------------ legend and graphs
    def _draw_legend(self, mode: str, top: float | None, note: str) -> None:
        c, p = self.legend, self.app._T
        c.delete("all")
        x = 2
        if mode != "element" and top is None:
            i = c.create_text(x, 10, anchor="w", fill=p["muted"], text=f"{t('lv_c_' + mode)}: {t('lv_no_value')}")
            x = c.bbox(i)[2] + 24
        elif mode != "element":
            i = c.create_text(x, 10, anchor="w", fill=p["ink"], text=f"{t('lv_c_' + mode)}: 0")
            x = c.bbox(i)[2] + 6
            for k in range(60):
                c.create_rectangle(x + 3 * k, 4, x + 3 * k + 3, 16, fill="#%02x%02x%02x" % ramp(k / 59), width=0)
            i = c.create_text(x + 186, 10, anchor="w", fill=p["ink"], text=shown(f"{top:.0f}" if top >= 100 else f"{top:.3g}") + f" {UNITS[mode]}")
            x = c.bbox(i)[2] + 24
        if note:
            c.create_text(x, 10, anchor="w", fill=p["muted"], text=note)

    def graph_series(self) -> list[tuple[str, list[float], list[float]]]:
        """(name, steps, values) of the energy and of the second quantity this calculation reports."""
        if self.frame is None:
            return []
        f = self.frame
        same = [g["info"] for g in self.frames if g["phase"] == f["phase"] and g["job"] == f["job"]]
        out = []
        for name, key in (("energy", "energy_ev"), ("temperature", "temperature_k"), ("fmax", "fmax_ev_a"), ("barrier", "barrier_ev"), ("molecules", "molecules")):
            pts = [(q.get("step", i), q[key]) for i, q in enumerate(same) if q.get(key) is not None]
            if pts:
                out.append((name, [a for a, _b in pts], [b for _a, b in pts]))
        return out[:2]

    def _draw_graph(self) -> None:
        c, p = self.graph, self.app._T
        c.delete("all")
        ser = self.graph_series()
        w, h = c.winfo_width(), c.winfo_height()
        if not ser or w < 100:
            return
        cw = w / len(ser)
        now = self.frame["info"].get("step")
        for k, (name, xs, ys) in enumerate(ser):
            x0, x1, y0, y1 = k * cw + 10, (k + 1) * cw - 14, 20, h - 8
            lo, hi = min(ys), max(ys)
            sx = lambda v: x0 + (x1 - x0) * ((v - xs[0]) / (xs[-1] - xs[0]) if xs[-1] > xs[0] else 1.0)  # noqa: E731
            sy = lambda v: y1 - (y1 - y0) * ((v - lo) / (hi - lo) if hi > lo else 0.5)  # noqa: E731
            fmt = "{:.4f}" if name in ("energy", "fmax", "barrier") else "{:.0f}"
            cur = ys[xs.index(now)] if now in xs else ys[-1]
            c.create_text(x0, 9, anchor="w", fill=p["ink"], font=fnt("TkDefaultFont", 8, "bold"), text=f"{t('lv_g_' + name)}: {shown(fmt.format(cur))}")
            c.create_text(x1, 9, anchor="e", fill=p["muted"], font=fnt("TkDefaultFont", 8), text=shown(f"{fmt.format(lo)} … {fmt.format(hi)}"))
            if len(xs) > 1:
                c.create_line(*[v for a, b in zip(xs, ys) for v in (sx(a), sy(b))], fill="#2563eb" if k == 0 else "#d97706", width=1.6)
            if now is not None and xs[0] <= now <= xs[-1]:
                c.create_oval(sx(now) - 3, sy(cur) - 3, sx(now) + 3, sy(cur) + 3, fill=p["ink"], outline="")

    def _status(self) -> None:
        running = self.app.job_runner.is_running()
        line = info_line(self.frame) if self.frame is not None else ""
        if self.paused and self.frame is not None:
            note = t("lv_past", k=self.at + 1, n=len(self.frames)) + (". " + t("lv_paused") if running else "")
        elif not running:
            note = t("lv_ended") if self.frame is not None else t("lv_wait")
        else:
            note = t("lv_still") if time.time() - self._t_new > STILL_SECONDS else ""
        txt = "\n".join(x for x in (line, note) if x)
        if self.info.cget("text") != txt:
            self.info.configure(text=txt)

    def destroy(self) -> None:
        i18n.remove_listener(self._on_language)
        try:
            self.after_cancel(self._after)
        except Exception:
            pass
        try:
            folder = getattr(self.app.job_runner, "live_dir", None)
            if folder is not None:
                (Path(folder) / "live.on").unlink(missing_ok=True)
        except OSError:
            pass
        super().destroy()
