from __future__ import annotations

import json
import math
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk
from typing import Any, Callable

try:
    from ase.data import covalent_radii
    from ase.data.colors import jmol_colors
    from ase.neighborlist import NeighborList, natural_cutoffs
    HAS_ASE_DATA = True
except Exception:
    HAS_ASE_DATA = False


class Structure3DViewer(ttk.Frame):
    """Responsive interactive 3D crystal/molecule viewer rendered on a Tkinter Canvas."""

    DEFAULT_FLAGS = {
        "Axes": True,
        "Cell": True,
        "Selection": True,
        "Distance": True,
        "Angle": True,
        "ViewCube": True,
        "Orientation": True,
    }

    # Camera distance for the perspective mode, in units of the structure's span.
    PERSP_DIST = 3.5
    PROJECTIONS = ("perspective", "orthographic")
    _SETTINGS_FILE = Path.home() / ".mlip_studio" / "viewer.json"
    _PROJ_TXT = {
        "en": {"projection": "Projection", "perspective": "Perspective", "orthographic": "Orthographic"},
        "tr": {"projection": "Projeksiyon", "perspective": "Perspektif", "orthographic": "Ortografik"},
    }

    def __init__(
        self,
        master: tk.Misc,
        on_flags_changed: Callable[[dict[str, bool]], None] | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(master, **kwargs)
        self.on_flags_changed = on_flags_changed

        self.yaw_deg: float = 240.0
        self.pitch_deg: float = 22.0
        self.zoom: float = 1.0
        self.flags: dict[str, bool] = dict(self.DEFAULT_FLAGS)
        self.projection: str = self._load_projection()
        self._cam_d: float = 35.0
        self._ctx_proj_var: tk.StringVar | None = None
        self.selected_indices: list[int] = [0, 4, 9]
        self._atom_hits: list[tuple[float, float, float, int]] = []
        self._drag_last: tuple[int, int] | None = None
        self._redraw_after_id: str | None = None

        # Active structure data (fallback to TiO2 anatase if no Atoms loaded yet)
        self.structure_name: str = "TiO2_Anatase_12atom"
        self.spacegroup_label: str = "Tetragonal I41/amd"
        self.coords: list[tuple[str, float, float, float]] = []
        self.cell_vecs: list[list[float]] = [[3.785, 0.0, 0.0], [0.0, 3.785, 0.0], [0.0, 0.0, 9.514]]
        self.bonds: list[tuple[int, int]] = []
        self._flag_buttons: dict[str, tk.Button] = {}

        self._build_controls()
        self._seed_default_anatase()
        self.bind_events()

    def _build_controls(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        bar = ttk.Frame(self, padding=(2, 2))
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        # Two rows that wrap onto further lines on narrow windows, so no button is cut off (stage 16).
        from ui.widgets import FlowFrame
        bg = ttk.Style(self).lookup("TFrame", "background") or "#F4F5F7"
        row1 = FlowFrame(bar, bg=bg)
        row1.pack(fill="x")
        row2 = FlowFrame(bar, bg=bg)
        row2.pack(fill="x", pady=(4, 0))
        self._rows = (row1, row2)
        ttk.Style(self).configure("Tool.TButton", padding=(8, 3))

        row1.add(ttk.Button(row1, text="↻ +30°", width=8, style="Tool.TButton", command=self.rotate_step), gap=4)
        for preset, (y, p) in (("3D", (240.0, 22.0)), ("XY", (0.0, 0.0)), ("XZ", (0.0, -90.0)), ("YZ", (270.0, -90.0))):
            row1.add(ttk.Button(row1, text=preset, width=4, style="Tool.TButton", command=lambda yy=y, pp=p: self.set_view(yy, pp)), gap=2)

        self._proj_btn = ttk.Button(row1, width=13, style="Tool.TButton", command=self.toggle_projection)
        row1.add(self._proj_btn, gap=6)
        row1.add(ttk.Button(row1, text="Save PS", style="Tool.TButton", command=self.save_postscript_or_info))

        for key in ("Axes", "Cell", "Selection", "Distance", "Angle", "ViewCube", "Orientation"):
            btn = tk.Button(
                row2,
                text=key,
                font=("Segoe UI", 8, "bold"),
                relief="groove",
                padx=7,
                pady=2,
                command=lambda k=key: self.toggle_flag(k),
            )
            row2.add(btn, gap=4)
            self._flag_buttons[key] = btn
        self._fit_btn = tk.Button(row2, text="Fit", font=("Segoe UI", 8, "bold"), relief="groove", padx=9, pady=2,
                                  bg="#FFFFFF", fg="#1B2430", activebackground="#DDE2E9", command=self.fit_view)
        row2.add(self._fit_btn, gap=4)

        self.canvas = tk.Canvas(
            self,
            bg="#0b1220",
            highlightthickness=1,
            highlightbackground="#334155",
        )
        self.canvas.grid(row=1, column=0, sticky="nsew")
        self._sync_flag_button_styles()
        self._sync_projection_button()

    def _sync_flag_button_styles(self) -> None:
        for k, btn in self._flag_buttons.items():
            active = bool(self.flags.get(k, True))
            if active:
                btn.configure(bg="#2459D6", fg="#ffffff", activebackground="#1D4AB3", activeforeground="#ffffff")
            else:
                btn.configure(bg="#EEF1F5", fg="#1B2430", activebackground="#DDE2E9", activeforeground="#1B2430")

    def bind_events(self) -> None:
        self.canvas.bind("<Configure>", self._on_configure)
        self.canvas.bind("<ButtonPress-1>", self._on_mouse_down)
        self.canvas.bind("<B1-Motion>", self._on_mouse_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_mouse_up)
        self.canvas.bind("<MouseWheel>", self._on_mouse_wheel)
        self.canvas.bind("<Button-4>", self._on_mouse_wheel)  # Linux: wheel up
        self.canvas.bind("<Button-5>", self._on_mouse_wheel)  # Linux: wheel down
        self.canvas.bind("<Button-3>", self._on_context_menu)
        self.canvas.bind("<Button-2>", self._on_context_menu)  # macOS

    def _on_configure(self, _event=None) -> None:
        if self._redraw_after_id is not None:
            try:
                self.after_cancel(self._redraw_after_id)
            except Exception:
                pass
        self._redraw_after_id = self.after(30, self.redraw)

    def _on_mouse_down(self, event) -> None:
        self._drag_last = (event.x, event.y)
        self._press_pos = (event.x, event.y)

    def _on_mouse_drag(self, event) -> None:
        if self._drag_last is None:
            self._drag_last = (event.x, event.y)
            return
        dx = event.x - self._drag_last[0]
        dy = event.y - self._drag_last[1]
        self._drag_last = (event.x, event.y)
        self.yaw_deg = (self.yaw_deg + dx * 0.6) % 360.0
        self.pitch_deg = max(-89.0, min(89.0, self.pitch_deg + dy * 0.6))
        self.redraw()

    def _on_mouse_up(self, event) -> None:
        press = getattr(self, "_press_pos", None)
        self._drag_last = None
        if press and abs(event.x - press[0]) < 4 and abs(event.y - press[1]) < 4:
            # Check ViewCube click first (top-right)
            w = max(int(self.canvas.winfo_width() or 0), 480)
            vc_x, vc_y = w - 64.0, 52.0
            if self.flags.get("ViewCube", True) and abs(event.x - vc_x) <= 26 and abs(event.y - vc_y) <= 26:
                self.rotate_step()
                return
            # Check atom hit
            for sx, sy, rad, idx in reversed(self._atom_hits):
                if (event.x - sx) ** 2 + (event.y - sy) ** 2 <= rad * rad:
                    if idx in self.selected_indices:
                        self.selected_indices.remove(idx)
                    else:
                        if len(self.selected_indices) >= 3:
                            self.selected_indices.pop(0)
                        self.selected_indices.append(idx)
                    self.redraw()
                    break

    def _on_mouse_wheel(self, event) -> None:
        num = getattr(event, "num", 0)
        delta = getattr(event, "delta", 0)
        up = num == 4 or (isinstance(delta, int) and delta > 0)
        factor = 1.12 if up else 0.89
        self.zoom = max(0.35, min(3.5, self.zoom * factor))
        self.redraw()

    def fit_view(self) -> None:
        """Fit: the whole structure in view again (zoom back to 1, same direction)."""
        self.zoom = 1.0
        self.redraw()

    def _seed_default_anatase(self) -> None:
        a, c = 3.785, 9.514
        self.coords = [
            ("Ti", 0.0, 0.0, 0.0),
            ("Ti", 0.0, 0.5 * a, 0.25 * c),
            ("Ti", 0.5 * a, 0.5 * a, 0.5 * c),
            ("Ti", 0.5 * a, 0.0, 0.75 * c),
            ("O", 0.0, 0.0, 0.208 * c),
            ("O", 0.0, 0.5 * a, 0.458 * c),
            ("O", 0.5 * a, 0.5 * a, 0.708 * c),
            ("O", 0.5 * a, 0.0, 0.958 * c),
            ("O", 0.0, 0.0, 0.792 * c),
            ("O", 0.0, 0.5 * a, 0.042 * c),
            ("O", 0.5 * a, 0.5 * a, 0.292 * c),
            ("O", 0.5 * a, 0.0, 0.542 * c),
        ]
        self.cell_vecs = [[a, 0.0, 0.0], [0.0, a, 0.0], [0.0, 0.0, c]]
        self.bonds = self._compute_distance_bonds(2.15)

    def _compute_distance_bonds(self, cutoff: float = 2.4) -> list[tuple[int, int]]:
        bonds: list[tuple[int, int]] = []
        n = len(self.coords)
        if n > 250:
            return bonds
        c2 = cutoff * cutoff
        for i in range(n):
            s1, x1, y1, z1 = self.coords[i]
            for j in range(i + 1, n):
                s2, x2, y2, z2 = self.coords[j]
                if (x1 - x2) ** 2 + (y1 - y2) ** 2 + (z1 - z2) ** 2 <= c2:
                    if s1 != s2 or (s1 not in ("Ti", "O")):
                        bonds.append((i, j))
        return bonds

    def set_atoms(self, atoms: Any, name: str = "", spacegroup: str = "") -> None:
        if atoms is None or not hasattr(atoms, "get_positions"):
            return
        pos = atoms.get_positions()
        syms = list(atoms.get_chemical_symbols())
        self.coords = [(syms[i], float(pos[i][0]), float(pos[i][1]), float(pos[i][2])) for i in range(len(syms))]
        if hasattr(atoms, "cell") and atoms.cell.volume > 0:
            arr = atoms.cell.array
            self.cell_vecs = [[float(arr[r][c]) for c in range(3)] for r in range(3)]
        else:
            self.cell_vecs = []

        self.structure_name = name or atoms.get_chemical_formula()
        self.spacegroup_label = spacegroup or f"{atoms.get_chemical_formula()} ({len(atoms)} atoms)"
        self.selected_indices = list(range(min(3, len(self.coords))))

        self.bonds = []
        if HAS_ASE_DATA and len(atoms) <= 250:
            try:
                nl = NeighborList(natural_cutoffs(atoms, mult=1.15), self_interaction=False, bothways=False)
                nl.update(atoms)
                for i in range(len(atoms)):
                    idxs, offs = nl.get_neighbors(i)
                    for j, off in zip(idxs, offs):
                        if all(int(o) == 0 for o in off):
                            self.bonds.append((i, int(j)))
            except Exception:
                self.bonds = self._compute_distance_bonds(2.35)
        else:
            self.bonds = self._compute_distance_bonds(2.35)

        self.redraw()

    def apply_step_positions(self, positions, cell=None) -> None:
        if positions is None or not self.coords:
            return
        if len(positions) != len(self.coords):
            return
        self.coords = [
            (sym, float(positions[i][0]), float(positions[i][1]), float(positions[i][2]))
            for i, (sym, _, _, _) in enumerate(self.coords)
        ]
        if cell is not None:
            try:
                self.cell_vecs = [[float(cell[r][c]) for c in range(3)] for r in range(3)]
            except Exception:
                pass
        self.redraw()

    def set_view(self, yaw: float, pitch: float) -> None:
        self.yaw_deg = float(yaw)
        self.pitch_deg = float(pitch)
        self.redraw()

    def rotate_step(self, delta: float = 30.0) -> None:
        self.yaw_deg = (self.yaw_deg + delta) % 360.0
        self.redraw()

    def toggle_flag(self, key: str) -> None:
        if key in self.flags:
            self.flags[key] = not self.flags[key]
            self._sync_flag_button_styles()
            if self.on_flags_changed:
                self.on_flags_changed(dict(self.flags))
            self.redraw()

    def save_postscript_or_info(self) -> str:
        out = filedialog.asksaveasfilename(defaultextension=".ps", filetypes=[("PostScript", "*.ps"), ("All", "*.*")])
        if out:
            self.canvas.postscript(file=out, colormode="color")
        return out

    def _bounding_center_and_radius(self) -> tuple[float, float, float, float]:
        pts = [(x, y, z) for _, x, y, z in self.coords]
        if self.cell_vecs and self.flags.get("Cell", True):
            ax, ay, az = self.cell_vecs[0]
            bx, by, bz = self.cell_vecs[1]
            ux, uy, uz = self.cell_vecs[2]
            pts.extend([
                (0.0, 0.0, 0.0), (ax, ay, az), (bx, by, bz), (ux, uy, uz),
                (ax + bx + ux, ay + by + uy, az + bz + uz),
            ])
        if not pts:
            return 0.0, 0.0, 0.0, 5.0
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        zs = [p[2] for p in pts]
        cx0 = 0.5 * (min(xs) + max(xs))
        cy0 = 0.5 * (min(ys) + max(ys))
        cz0 = 0.5 * (min(zs) + max(zs))
        span = max(max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs), 2.5)
        return cx0, cy0, cz0, span

    # ── Projection (perspective / orthographic) ───────────────────────────
    def _txt(self, key: str) -> str:
        lang = "en"
        try:
            from services.i18n import i18n
            lang = i18n.get_language()
        except Exception:
            pass
        return self._PROJ_TXT.get(lang, self._PROJ_TXT["en"]).get(key, key)

    def _load_projection(self) -> str:
        try:
            mode = json.loads(self._SETTINGS_FILE.read_text(encoding="utf-8")).get("projection", "")
            if mode in self.PROJECTIONS:
                return mode
        except Exception:
            pass
        return "orthographic"

    def _save_projection(self) -> None:
        try:
            self._SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
            try:
                data = json.loads(self._SETTINGS_FILE.read_text(encoding="utf-8"))
                if not isinstance(data, dict):
                    data = {}
            except Exception:
                data = {}
            data["projection"] = self.projection
            self._SETTINGS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
        except Exception:
            pass

    def set_projection(self, mode: str) -> None:
        if mode not in self.PROJECTIONS:
            return
        self.projection = mode
        self._save_projection()
        self._sync_projection_button()
        self.redraw()

    def toggle_projection(self) -> None:
        self.set_projection("perspective" if self.projection == "orthographic" else "orthographic")

    def _sync_projection_button(self) -> None:
        btn = getattr(self, "_proj_btn", None)
        if btn is not None:
            btn.configure(text=self._txt(self.projection))

    def _on_context_menu(self, event) -> None:
        menu = tk.Menu(self.canvas, tearoff=0)
        sub = tk.Menu(menu, tearoff=0)
        self._ctx_proj_var = tk.StringVar(master=self.canvas, value=self.projection)
        for mode in self.PROJECTIONS:
            sub.add_radiobutton(label=self._txt(mode), variable=self._ctx_proj_var, value=mode,
                                command=lambda m=mode: self.set_projection(m))
        menu.add_cascade(label=self._txt("projection"), menu=sub)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _depth_k(self, z2: float) -> float:
        """Scale factor at depth z2 (z2 > 0 is towards the viewer; right-handed screen frame)."""
        if self.projection != "perspective":
            return 1.0
        d = max(self._cam_d, 1e-6)
        return d / max(d - z2, 0.25 * d)

    def _project(self, x: float, y: float, z: float, c0: tuple[float, float, float], cx: float, cy: float, scale: float, ortho: bool = False) -> tuple[float, float, float]:
        ry = math.radians(self.yaw_deg)
        rp = math.radians(self.pitch_deg)
        dx, dy, dz = x - c0[0], y - c0[1], z - c0[2]
        x1 = dx * math.cos(ry) - dy * math.sin(ry)
        y1 = dx * math.sin(ry) + dy * math.cos(ry)
        y2 = y1 * math.cos(rp) - dz * math.sin(rp)
        z2 = y1 * math.sin(rp) + dz * math.cos(rp)
        k = 1.0 if ortho else self._depth_k(z2)
        return cx + x1 * scale * k, cy - y2 * scale * k, z2

    def _atom_style(self, sym: str) -> tuple[str, str, float]:
        palette = {
            "Ti": ("#38bdf8", "#e0f2fe", 1.0),
            "O":  ("#ef4444", "#fecaca", 0.72),
            "C":  ("#64748b", "#cbd5e1", 0.78),
            "H":  ("#f8fafc", "#cbd5e1", 0.50),
            "N":  ("#3b82f6", "#bfdbfe", 0.76),
            "Fe": ("#d97706", "#fde68a", 0.96),
            "Li": ("#a855f7", "#e9d5ff", 0.85),
            "Si": ("#eab308", "#fef08a", 0.92),
        }
        if sym in palette:
            return palette[sym]
        return ("#22c55e", "#bbf7d0", 0.85)

    def _draw_badge(self, x: float, y: float, text: str, fg: str, outline: str) -> None:
        tid = self.canvas.create_text(x, y, text=text, fill=fg, font=("Segoe UI", 8, "bold"))
        bb = self.canvas.bbox(tid)
        if bb:
            rid = self.canvas.create_rectangle(
                bb[0] - 6, bb[1] - 2, bb[2] + 6, bb[3] + 2,
                fill="#1e293b", outline=outline, width=1.2,
            )
            self.canvas.tag_lower(rid, tid)

    def redraw(self) -> None:
        if not self.canvas.winfo_exists():
            return
        self.canvas.delete("all")
        w = int(self.canvas.winfo_width() or 0)
        h = int(self.canvas.winfo_height() or 0)
        if w < 100 or h < 100:
            w, h = 820, 500

        cx, cy = w * 0.50, h * 0.52
        x0, y0, z0, span = self._bounding_center_and_radius()
        scale = (min(w, h) * 0.62 / span) * self.zoom
        self._cam_d = self.PERSP_DIST * span
        c0 = (x0, y0, z0)

        # Header HUD (top-left)
        orient_txt = f"  |  rot=({int(self.yaw_deg)}°, {int(self.pitch_deg)}°)  zoom={self.zoom:.2f}x  |  {self._txt(self.projection)}" if self.flags.get("Orientation", True) else ""
        # Both lines wrap before the view cube (top right) instead of running under it or off the canvas.
        text_w = max(140, w - (150 if self.flags.get("ViewCube", True) else 32))
        head = self.canvas.create_text(
            16, 14, anchor="nw", fill="#e2e8f0", font=("Segoe UI", 9, "bold"), width=text_w,
            text=f"{self.structure_name} ({self.spacegroup_label}){orient_txt}",
        )
        bb = self.canvas.bbox(head) or (0, 0, 0, 28)
        self.canvas.create_text(
            16, bb[3] + 4, anchor="nw", fill="#64748b", font=("Segoe UI", 8), width=text_w, tags=("hint",),
            text="Drag: Rotate  |  Scroll: Zoom  |  Click atoms: Distance / Angle",
        )

        # Unit cell frame
        if self.flags.get("Cell", True) and len(self.cell_vecs) == 3:
            ax, ay, az = self.cell_vecs[0]
            bx, by, bz = self.cell_vecs[1]
            ux, uy, uz = self.cell_vecs[2]
            corners = [
                (0.0, 0.0, 0.0), (ax, ay, az), (ax + bx, ay + by, az + bz), (bx, by, bz),
                (ux, uy, uz), (ax + ux, ay + uy, az + uz), (ax + bx + ux, ay + by + uy, az + bz + uz), (bx + ux, by + uy, bz + uz),
            ]
            pc = [self._project(px, py, pz, c0, cx, cy, scale) for px, py, pz in corners]
            for i0, i1 in ((0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7)):
                self.canvas.create_line(pc[i0][0], pc[i0][1], pc[i1][0], pc[i1][1], fill="#475569", dash=(4, 3), width=1.4)

        # Project & depth sort
        projected = []
        for idx, (sym, x, y, z) in enumerate(self.coords):
            sx, sy, z2 = self._project(x, y, z, c0, cx, cy, scale)
            projected.append((z2, idx, sym, x, y, z, sx, sy))
        projected.sort(key=lambda t: t[0])
        by_idx = {t[1]: t for t in projected}

        # Bonds
        for i, j in self.bonds:
            if i in by_idx and j in by_idx:
                _, _, _, _, _, _, sx1, sy1 = by_idx[i]
                _, _, _, _, _, _, sx2, sy2 = by_idx[j]
                self.canvas.create_line(sx1, sy1, sx2, sy2, fill="#94a3b8", width=2.0)

        # Selection Distance / Angle Callouts (lines now, labels after the atoms so atoms never cover them)
        badges: list[tuple] = []
        sel = [i for i in self.selected_indices if i in by_idx]
        if self.flags.get("Distance", True) and len(sel) >= 2:
            _, _, _, x1, y1, z1, sx1, sy1 = by_idx[sel[0]]
            _, _, _, x2, y2, z2, sx2, sy2 = by_idx[sel[1]]
            dist = math.sqrt((x1 - x2) ** 2 + (y1 - y2) ** 2 + (z1 - z2) ** 2)
            self.canvas.create_line(sx1, sy1, sx2, sy2, fill="#facc15", width=2.2)
            mx, my = (sx1 + sx2) * 0.5, (sy1 + sy2) * 0.5
            bx, by_l = mx + 52, my - 28
            self.canvas.create_line(mx, my, bx, by_l, fill="#facc15", dash=(2, 2))
            badges.append((bx, by_l, f"d = {dist:.2f} Å", "#fef08a", "#eab308"))

        if self.flags.get("Angle", True) and len(sel) >= 3:
            _, _, _, xa, ya, za, _, _ = by_idx[sel[0]]
            _, _, _, xb, yb, zb, sxb, syb = by_idx[sel[1]]
            _, _, _, xc, yc, zc, _, _ = by_idx[sel[2]]
            v1 = (xa - xb, ya - yb, za - zb)
            v2 = (xc - xb, yc - yb, zc - zb)
            n1 = math.sqrt(sum(v * v for v in v1))
            n2 = math.sqrt(sum(v * v for v in v2))
            if n1 > 1e-6 and n2 > 1e-6:
                ang = math.degrees(math.acos(max(-1.0, min(1.0, sum(a * b for a, b in zip(v1, v2)) / (n1 * n2)))))
                ax_l, ay_l = sxb + 68, syb + 38
                self.canvas.create_line(sxb, syb, ax_l, ay_l, fill="#38bdf8", dash=(2, 2))
                badges.append((ax_l, ay_l, f"∠ = {ang:.1f}°", "#bae6fd", "#38bdf8"))

        # Draw atoms
        hits: list[tuple[float, float, float, int]] = []
        for zdepth, idx, sym, _, _, _, sx, sy in projected:
            fill_c, out_c, rel_sz = self._atom_style(sym)
            rad = max(7.0, min(18.0, scale * 0.25 * rel_sz * self._depth_k(zdepth)))
            self.canvas.create_oval(sx - rad, sy - rad, sx + rad, sy + rad, fill=fill_c, outline=out_c, width=1.5)
            txt_c = "#0f172a" if sym == "H" else "#ffffff"
            self.canvas.create_text(sx, sy, text=sym, fill=txt_c, font=("Segoe UI", 8, "bold"))
            if self.flags.get("Selection", True) and idx in sel:
                self.canvas.create_oval(sx - rad - 5, sy - rad - 5, sx + rad + 5, sy + rad + 5, outline="#facc15", width=2.0)
            hits.append((sx, sy, rad + 6.0, idx))
        self._atom_hits = hits
        for _badge in badges:
            self._draw_badge(*_badge)

        # Fixed bottom-left Axes triad
        if self.flags.get("Axes", True):
            ox, oy = 54.0, h - 52.0
            for lbl, vx, vy, vz, col in (
                ("X", 1.0, 0.0, 0.0, "#f87171"),
                ("Y", 0.0, 1.0, 0.0, "#4ade80"),
                ("Z", 0.0, 0.0, 1.0, "#60a5fa"),
            ):
                ex, ey, _ = self._project(x0 + vx, y0 + vy, z0 + vz, c0, ox, oy, 24.0, ortho=True)
                self.canvas.create_line(ox, oy, ex, ey, fill=col, width=2.2, arrow="last")
                self.canvas.create_text(ex + 9, ey, text=lbl, fill=col, font=("Segoe UI", 8, "bold"))

        # Fixed top-right ViewCube
        if self.flags.get("ViewCube", True):
            vc_x, vc_y = w - 64.0, 52.0
            self.canvas.create_rectangle(vc_x - 24, vc_y - 24, vc_x + 24, vc_y + 24, fill="#1e293b", outline="#94a3b8", width=1.6)
            self.canvas.create_text(vc_x, vc_y - 6, text="VIEW", fill="#f8fafc", font=("Segoe UI", 7, "bold"))
            self.canvas.create_text(vc_x, vc_y + 7, text="CUBE", fill="#38bdf8", font=("Segoe UI", 7, "bold"))
