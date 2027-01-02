"""3D structure view on a plain Tkinter Canvas (no OpenGL, no extra package).

Ball-and-stick picture: shaded spheres in Jmol/CPK colours sized by covalent radius, two-tone bonds, everything
drawn back to front. Mouse: drag rotates, Shift+drag or right-drag pans, the wheel zooms, a click on an atom
selects it (two atoms: distance, three: angle at the middle one), a double click on empty space clears. Supercell
repeat for display, an x-y-z triad, a clickable view cube (a face click looks along that axis), Fit, projection,
PostScript and a high-resolution PNG export.

The scene is built once per redraw as a list of simple items (lines, spheres, texts, badges, polygons) and drawn
by one of two back ends: the Tk canvas, or Pillow for the PNG export. Positions are projected with NumPy, so a
cell of ~500 atoms stays fluid; during a drag redraws are coalesced.
"""
from __future__ import annotations

import json
import math
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk
from typing import Any, Callable

import numpy as np
from services.i18n.decimals import shown
from ui.textsize import fnt

try:
    from ase.data import atomic_numbers, covalent_radii
    from ase.data.colors import jmol_colors
    HAS_ASE_DATA = True
except Exception:          # the viewer still works with a small built-in table
    HAS_ASE_DATA = False

try:
    from PIL import Image, ImageDraw, ImageFont, ImageTk
    HAS_PIL = True
except Exception:
    HAS_PIL = False

_FALLBACK = {   # symbol: (rgb 0..1, covalent radius Å) when ase.data is missing
    "H": ((1.0, 1.0, 1.0), 0.31), "C": ((0.565, 0.565, 0.565), 0.76), "N": ((0.188, 0.314, 0.973), 0.71),
    "O": ((1.0, 0.051, 0.051), 0.66), "Ti": ((0.749, 0.761, 0.780), 1.60), "Si": ((0.941, 0.784, 0.627), 1.11),
    "Fe": ((0.878, 0.400, 0.200), 1.32), "Li": ((0.800, 0.502, 1.0), 1.28), "Cu": ((0.784, 0.502, 0.200), 1.32),
}
_LIGHT = np.array([-0.45, -0.55, 0.70]) / np.linalg.norm([-0.45, -0.55, 0.70])   # from the upper left, towards the viewer
_HALF = (_LIGHT + np.array([0.0, 0.0, 1.0])) / np.linalg.norm(_LIGHT + np.array([0.0, 0.0, 1.0]))
MAX_DISPLAY_ATOMS = 4000
SMALL_CELL_ATOMS = 50          # up to this many atoms a crystal opens as "cell only" (image atoms crowd a small cell)
CELL_MODES = ("cell", "images", "file")   # the three positions of the cell button, in the order a click goes
_NONMETALS = {"H", "He", "B", "C", "N", "O", "F", "Ne", "Si", "P", "S", "Cl", "Ar", "As", "Se", "Br", "Kr", "Te", "I", "Xe"}
_ANIONS = {"N", "O", "F", "P", "S", "Cl", "Se", "Br", "Te", "I"}


def element_style(sym: str) -> tuple[tuple[int, int, int], float]:
    """(RGB 0..255, ball radius in Å) for an element: Jmol colour, 0.35 × covalent radius + 0.12 Å."""
    if HAS_ASE_DATA and sym in atomic_numbers:
        z = atomic_numbers[sym]
        rgb, rcov = tuple(float(c) for c in jmol_colors[z]), float(covalent_radii[z])
    else:
        rgb, rcov = _FALLBACK.get(sym, ((0.13, 0.77, 0.37), 1.0))
    return tuple(int(round(255 * c)) for c in rgb), 0.35 * rcov + 0.12


BOND_FACTOR = 1.20                     # bond when closer than this × the sum of covalent radii (1.05 – 1.35)
BOND_FACTOR_RANGE = (1.05, 1.35)


def bond_cutoff(sym_a: str, sym_b: str, factor: float | None = None) -> float:
    def rc(s):
        if HAS_ASE_DATA and s in atomic_numbers:
            return float(covalent_radii[atomic_numbers[s]])
        return _FALLBACK.get(s, ((0, 0, 0), 1.0))[1]
    return (BOND_FACTOR if factor is None else factor) * (rc(sym_a) + rc(sym_b))


def find_bonds(symbols: list[str], pos: np.ndarray, factor: float | None = None) -> list[tuple[int, int]]:
    """Pairs closer than ``factor`` (default BOND_FACTOR) × the sum of covalent radii (no H–H, no pair closer than
    0.4 Å). ``pos`` are Cartesian positions that already include the periodic images needed (see _rebuild_display)."""
    n = len(symbols)
    if n < 2:
        return []
    uniq = sorted(set(symbols))
    maxc = max(bond_cutoff(a, b, factor) for a in uniq for b in uniq)
    try:
        from scipy.spatial import cKDTree
        pairs = cKDTree(pos).query_pairs(maxc, output_type="ndarray")
    except Exception:
        pairs = []
        for i in range(n - 1):
            d = np.linalg.norm(pos[i + 1:] - pos[i], axis=1)
            for j in np.nonzero(d <= maxc)[0]:
                pairs.append((i, i + 1 + int(j)))
        pairs = np.array(pairs, dtype=int).reshape(-1, 2)
    if len(pairs) == 0:
        return []
    cut = {(a, b): bond_cutoff(a, b, factor) for a in uniq for b in uniq}
    # in an oxide, nitride, halide ... metal–metal contacts are not drawn as bonds (Ti–Ti 3.0 Å in TiO2)
    skip_mm = bool(set(uniq) & _ANIONS)
    d = np.linalg.norm(pos[pairs[:, 0]] - pos[pairs[:, 1]], axis=1)
    out = []
    for (i, j), dij in zip(pairs.tolist(), d.tolist()):
        si, sj = symbols[i], symbols[j]
        if dij < 0.4 or (si == "H" and sj == "H") or dij > cut[(si, sj)]:
            continue
        if skip_mm and si not in _NONMETALS and sj not in _NONMETALS:
            continue
        out.append((i, j))
    return out


def sphere_rgba(rgb: tuple[int, int, int], radius: float, outline: tuple[int, int, int] | None = None) -> np.ndarray:
    """A shaded ball (Lambert + specular, antialiased edge, thin darker rim) as an RGBA array."""
    r = max(1.0, float(radius))
    R = int(math.ceil(r)) + 1
    yy, xx = np.mgrid[-R:R + 1, -R:R + 1].astype(float)
    dist = np.sqrt(xx * xx + yy * yy)
    alpha = np.clip(r + 0.5 - dist, 0.0, 1.0)
    u = np.clip(dist / r, 0.0, 1.0)
    nz = np.sqrt(np.clip(1.0 - u * u, 0.0, 1.0))
    nx, ny = xx / r, yy / r
    diff = np.clip(nx * _LIGHT[0] + ny * _LIGHT[1] + nz * _LIGHT[2], 0.0, 1.0)
    spec = np.clip(nx * _HALF[0] + ny * _HALF[1] + nz * _HALF[2], 0.0, 1.0) ** 36
    base = np.array(rgb, dtype=float)
    col = base[None, None, :] * (0.32 + 0.68 * diff)[..., None] + 255.0 * 0.55 * spec[..., None]
    rim = np.clip((dist - (r - 1.3)) / 1.3, 0.0, 1.0)[..., None]          # a thin darker edge keeps white balls visible
    edge = np.array(outline if outline else tuple(int(c * 0.45) for c in rgb), dtype=float)
    col = col * (1.0 - 0.75 * rim) + edge[None, None, :] * 0.75 * rim
    out = np.zeros((2 * R + 1, 2 * R + 1, 4), dtype=np.uint8)
    out[..., :3] = np.clip(col, 0, 255).astype(np.uint8)
    out[..., 3] = (alpha * 255).astype(np.uint8)
    return out


def _hex(rgb) -> str:
    return "#%02x%02x%02x" % tuple(int(max(0, min(255, c))) for c in rgb)


def _shade(rgb, f: float):
    return tuple(int(max(0, min(255, c * f))) for c in rgb)


def _mix(rgb, other, t: float):
    return tuple(int(a * (1 - t) + b * t) for a, b in zip(rgb, other))


def rotation(yaw_deg: float, pitch_deg: float) -> np.ndarray:
    """Matrix taking world (x, y, z) to view (right, up, towards the viewer)."""
    ry, rp = math.radians(yaw_deg), math.radians(pitch_deg)
    cy_, sy_, cp, sp = math.cos(ry), math.sin(ry), math.cos(rp), math.sin(rp)
    rz = np.array([[cy_, -sy_, 0.0], [sy_, cy_, 0.0], [0.0, 0.0, 1.0]])
    rx = np.array([[1.0, 0.0, 0.0], [0.0, cp, -sp], [0.0, sp, cp]])
    return rx @ rz


# a face click looks along that axis (yaw, pitch); the axis label keeps reading upright
VIEWCUBE_FACES = {"+X": (270.0, -90.0), "-X": (90.0, -90.0), "+Y": (180.0, -90.0), "-Y": (0.0, -90.0),
                  "+Z": (0.0, 0.0), "-Z": (0.0, 180.0)}


class AtomEdit:
    """What undo, redo, cut, copy, paste, delete and select all do in a 3D view (see ui/edit_actions.py)."""

    def __init__(self, view) -> None:
        self.view = view

    def owns_text(self, _w) -> bool:
        return False                                          # the element box keeps its own typing

    def say(self, text: str) -> None:
        key = next((k for words in self.view._PROJ_TXT.values() for k, v in words.items() if v == text), None)
        self.view._say(lambda: self.view._txt(key) if key else text)

    def action(self, name: str) -> tuple:
        v = self.view
        ed, n = v.editor, len(v._selected_atoms())
        atoms = lambda k: _i18n_t("ea_atoms", n=k)             # noqa: E731
        if name in ("undo", "redo"):
            steps = (ed._undo if name == "undo" else ed._redo) if ed else []
            if not v.edit_mode or not steps:
                return None, "", v._txt("ed_nothing" if name == "undo" else "ed_nothing_redo")
            return (v.edit_undo if name == "undo" else v.edit_redo), v._step_name(steps[-1][0]), ""
        if name == "copy":
            return (v.edit_copy, atoms(n), "") if n else (None, "", "")
        if not v.edit_mode:
            return None, "", v._txt("ed_first_on")
        if name == "paste":
            return (v.edit_paste, atoms(len(v.clip)), "") if v.clip is not None else (None, "", v._txt("ed_clip_empty"))
        if name == "all":
            return (v.edit_select_all if v.atoms is not None and len(v.atoms) else None), "", ""
        return ({"cut": v.edit_cut, "delete": v.edit_delete}[name], atoms(n), "") if n else (None, "", "")


def _i18n_t(key: str, **kw) -> str:
    from services.i18n.i18n import t
    return t(key, **kw)


class Structure3DViewer(ttk.Frame):
    """Interactive ball-and-stick viewer for crystals and molecules on a Tkinter Canvas."""

    DEFAULT_FLAGS = {
        "Axes": True,
        "Cell": True,
        "Selection": True,
        "Distance": True,
        "Angle": True,
        "ViewCube": True,
        "Orientation": True,
    }

    clip = None                 # atoms cut or copied in any 3D view: they can be pasted into another structure
    PERSP_DIST = 3.5            # camera distance for the perspective mode, in units of the structure's span
    PROJECTIONS = ("perspective", "orthographic")
    @property
    def _SETTINGS_FILE(self) -> Path:
        """~/.mlip_studio/viewer.json, or viewer.json in MLIP_STUDIO_SETTINGS_DIR (tests keep it away from the user's)."""
        import os as _os
        root = _os.environ.get("MLIP_STUDIO_SETTINGS_DIR")
        return (Path(root).expanduser() if root else Path.home() / ".mlip_studio") / "viewer.json"
    _PROJ_TXT = {
        "en": {"projection": "Projection", "perspective": "Perspective", "orthographic": "Orthographic",
               "repeat": "Repeat", "hint": "Drag: rotate  |  Shift+drag or right-drag: pan  |  Wheel: zoom  |  "
                                           "Click atoms: distance / angle  |  Double-click: clear",
               "png_title": "Save picture (PNG, high resolution)", "too_many": "display limited to {n} atoms",
               "atoms": "atoms", "ed_need1": "Select an atom first (click it).",
               "ed_need": "Select the atoms first (click them).", "ed_bad_el": "Unknown element: {e}",
               "ed_deleted": "Deleted {n} atom(s).", "ed_changed": "{n} atom(s) are now {e}.",
               "ed_added": "Added {e}.", "ed_added_between": "Added {e} halfway between the two selected atoms.",
               "ed_water": "Added a water molecule (O–H 0.957 Å, 104.5°).", "ed_undo": "Undone: {a}",
               "ed_redo": "Redone: {a}", "ed_nothing": "Nothing to undo.", "ed_nothing_redo": "Nothing to redo.",
               "ed_copied": "Copied {n} atom(s).", "ed_cut": "Cut {n} atom(s); Ctrl+V puts them back or beside the atom you select.",
               "ed_pasted_back": "Pasted {n} atom(s) in their old place.", "ed_pasted_free": "Pasted {n} atom(s) in the nearest free place.",
               "ed_pasted_beside": "Pasted {n} atom(s) beside the selected atom.", "ed_clip_empty": "No atoms were cut or copied yet.",
               "ed_first_on": "First switch on Edit Atoms, on the 3D view's toolbar.",
               "st_delete": "deleting {n} atom(s)", "st_element": "changing atoms to {n}", "st_add": "adding {n}",
               "st_cut": "cutting {n} atom(s)", "st_paste": "pasting {n} atom(s)", "ed_close": "⚠ Too close: {p}",
               "ed_saved": "Saved as a new structure: {f} (the original file is unchanged).",
               "ed_unsaved": "{n} change(s), not saved yet. The original file is unchanged.",
               "ed_on": "Edit mode: click atoms to select (Ctrl+click: more than three), then use the buttons. Del deletes, Ctrl+Z undoes, "
                        "Ctrl+X / C / V cuts, copies and pastes atoms.",
               "view": "Show", "turn_tip": "Turns the structure by 30°", "save_tip": "Saves the picture, at 300 dpi or as PostScript",
               "edit_tip": "Delete, add, change, cut and paste atoms. The file stays as it is; the result becomes a new structure.", "cell_view": "Around the cell", "bond_len": "Bond length limit",
               "view_tip": "What is drawn and how: axes, cell, distance and angle, labels, bonds, projection. "
                           "Bonds are drawn when two atoms are closer than the chosen factor × the sum of their covalent radii.",
               "fit_tip": "The whole structure in view again",
               "hd_atoms": "{n} atoms", "hd_rot": "rot", "hd_zoom": "zoom", "fl_Axes": "Axes", "fl_Cell": "Cell box", "fl_Selection": "Selected atoms", "fl_Distance": "Distance (2 atoms)",
               "fl_Angle": "Angle (3 atoms)", "fl_ViewCube": "View cube", "fl_Orientation": "Name and view angles",
               "lbl": "Labels", "lbl_off": "off", "lbl_element": "element", "lbl_index": "element + no.",
               "save": "Save", "save_png": "Save PNG (300 dpi)...", "save_ps": "Save PostScript...", "edit": "Edit Atoms",
               "cm_cell": "Cell only (with copies on faces and corners)", "cm_images": "With the faded neighbours outside",
               "cm_file": "Only the atoms of the file",
               "half_bonds": "Bonds leaving the cell as half bonds (cell only)"},
        "tr": {"projection": "Projeksiyon", "perspective": "Perspektif", "orthographic": "Ortografik",
               "repeat": "Tekrar", "hint": "Sürükle: döndür  |  Shift+sürükle ya da sağ tuşla sürükle: kaydır  |  "
                                           "Tekerlek: yakınlaştır  |  Atomlara tıkla: mesafe / açı  |  Çift tık: temizle",
               "png_title": "Resmi kaydet (PNG, yüksek çözünürlük)", "too_many": "görüntü {n} atomla sınırlı",
               "atoms": "atom", "ed_need1": "Önce bir atom seçin (üstüne tıklayın).",
               "ed_need": "Önce atomları seçin (üstlerine tıklayın).", "ed_bad_el": "Bilinmeyen element: {e}",
               "ed_deleted": "{n} atom silindi.", "ed_changed": "{n} atom artık {e}.",
               "ed_added": "{e} eklendi.", "ed_added_between": "{e}, seçili iki atomun tam ortasına eklendi.",
               "ed_water": "Bir su molekülü eklendi (O–H 0,957 Å, 104,5°).", "ed_undo": "Geri alındı: {a}",
               "ed_redo": "İleri alındı: {a}", "ed_nothing": "Geri alınacak bir şey yok.",
               "ed_nothing_redo": "İleri alınacak bir şey yok.",
               "ed_copied": "{n} atom kopyalandı.", "ed_cut": "{n} atom kesildi; Ctrl+V eski yerine ya da seçtiğiniz atomun yanına koyar.",
               "ed_pasted_back": "{n} atom eski yerine yapıştırıldı.", "ed_pasted_free": "{n} atom en yakın boş yere yapıştırıldı.",
               "ed_pasted_beside": "{n} atom, seçili atomun yanına yapıştırıldı.", "ed_clip_empty": "Henüz kesilmiş ya da kopyalanmış atom yok.",
               "ed_first_on": "Önce 3B görünümün çubuğundaki Atom düzenle'yi açın.",
               "st_delete": "{n} atomu silme", "st_element": "elementi {n} yapma", "st_add": "{n} ekleme",
               "st_cut": "{n} atomu kesme", "st_paste": "{n} atomu yapıştırma", "ed_close": "⚠ Çok yakın: {p}",
               "ed_saved": "Yeni yapı olarak kaydedildi: {f} (asıl dosya değişmedi).",
               "ed_unsaved": "{n} değişiklik, henüz kaydedilmedi. Asıl dosya değişmedi.",
               "ed_on": "Düzenleme: atomlara tıklayıp seçin (Ctrl+tık: üçten fazla), sonra düğmeleri kullanın. Del siler, Ctrl+Z geri alır, "
                        "Ctrl+X / C / V atom keser, kopyalar, yapıştırır.",
               "view": "Göster", "turn_tip": "Yapıyı 30° döndürür", "save_tip": "Resmi kaydeder: 300 dpi PNG ya da PostScript",
               "edit_tip": "Atom silme, ekleme, element değiştirme, kesip yapıştırma. Asıl dosya değişmez, sonuç yeni bir yapı olur.", "cell_view": "Hücrenin çevresi", "bond_len": "Bağ uzunluğu sınırı",
               "view_tip": "Ne çizilir ve nasıl: eksenler, hücre, uzaklık ve açı, etiketler, bağlar, projeksiyon. İki atom, "
                           "kovalent yarıçapları toplamının seçilen katından yakınsa aralarına bağ çizilir.",
               "fit_tip": "Yapının tamamını yeniden ekrana sığdırır",
               "hd_atoms": "{n} atom", "hd_rot": "dönme", "hd_zoom": "yakınlık", "fl_Axes": "Eksenler", "fl_Cell": "Hücre kutusu", "fl_Selection": "Seçili atomlar", "fl_Distance": "Uzaklık (2 atom)",
               "fl_Angle": "Açı (3 atom)", "fl_ViewCube": "Görünüm küpü", "fl_Orientation": "Ad ve bakış açıları",
               "lbl": "Etiketler", "lbl_off": "kapalı", "lbl_element": "element", "lbl_index": "element + no.",
               "save": "Kaydet", "save_png": "PNG kaydet (300 dpi)...", "save_ps": "PostScript kaydet...", "edit": "Atom düzenle",
               "cm_cell": "Yalnız hücre (yüz ve köşe kopyalarıyla)", "cm_images": "Dışarıdaki soluk komşularla",
               "cm_file": "Yalnız dosyadaki atomlar",
               "half_bonds": "Hücreden çıkan bağları yarım bağ olarak çiz (yalnız hücre)"},
    }

    def __init__(self, master: tk.Misc, on_flags_changed: Callable[[dict[str, bool]], None] | None = None,
                 on_save_structure: Callable[[Any, str], Any] | None = None, tools_home: tk.Misc | None = None, undo_here: bool = True,
                 **kwargs: Any) -> None:
        """``tools_home``: the frame around a notebook that holds this view; the tool row then stands beside the notebook's tabs
        while there is room (``place_tools``). ``undo_here``: undo and redo on the edit row (not where the window has these icons)."""
        super().__init__(master, **kwargs)
        self._tools_home, self._undo_here = tools_home, undo_here
        self.on_flags_changed = on_flags_changed
        self.on_save_structure = on_save_structure      # (atoms, name) -> path of the new structure file
        self.atoms = None                               # the shown structure as ASE Atoms (for editing)
        self.editor = None                              # StructureEditor while there are edits
        self.edit_mode = False

        self.yaw_deg: float = 240.0
        self.pitch_deg: float = 22.0
        self.zoom: float = 1.0
        self.pan: list[float] = [0.0, 0.0]
        self.flags: dict[str, bool] = dict(self.DEFAULT_FLAGS)
        self.projection: str = self._load_projection()
        self._cam_d: float = 35.0
        self._ctx_proj_var: tk.StringVar | None = None
        self.selected_indices: list[int] = []
        self.marked: set[int] = set()                   # atoms of the structure drawn with a cross (held fixed)
        self.on_pick: Callable[[int], None] | None = None   # takes the clicks on atoms instead of the selection
        self._atom_hits: list[tuple[float, float, float, int]] = []
        self._cube_faces: list[tuple[list[tuple[float, float]], str]] = []
        self._drag_last: tuple[int, int] | None = None
        self._drag_mode: str = ""
        self._press_pos: tuple[int, int] | None = None
        self._redraw_after_id: str | None = None
        self._sprites: dict[tuple, Any] = {}
        self.last_redraw_s: float = 0.0
        self.repeat: tuple[int, int, int] = (1, 1, 1)
        self._limited = False
        self.last_edit_warning = ""
        self._clip_sel: set[int] = set()        # what was selected when it was copied or pasted: no target for the next paste
        self._edit_provider = AtomEdit(self)    # what the undo, cut, copy and paste icons do here (ui/edit_actions.py)

        self.structure_name: str = "TiO2_Anatase_12atom"
        self.spacegroup_label: str = "Tetragonal I41/amd"
        self.coords: list[tuple[str, float, float, float]] = []         # the structure itself (one cell)
        self.cell_vecs: list[list[float]] = [[3.785, 0.0, 0.0], [0.0, 3.785, 0.0], [0.0, 0.0, 9.514]]
        self.disp_symbols: list[str] = []                                 # what is drawn (after the repeat)
        self.disp_pos: np.ndarray = np.zeros((0, 3))
        self.bonds: list[tuple[int, int]] = []                            # pairs of displayed atoms
        self.stubs: list[tuple[int, tuple[float, float, float]]] = []     # half bonds to atoms outside the box
        self.disp_origin: list[int] = []                                  # displayed atom -> atom of the structure
        self.disp_ghost: list[bool] = []                                  # faded neighbour outside the box
        self.neighbours: str = "hide"         # bonds leaving the box: "images" (faded atoms) / "stubs" / "hide" (from cell_mode)
        self.cell_mode_user: str | None = None    # the cell button's position the user chose (None: by the cell's size)
        self.half_bonds: bool = False             # in "cell only": bonds leaving the cell as half bonds
        self.labels: str = "off"              # atom labels: "off" / "element" / "index" (element + number)
        self.bond_factor: float = BOND_FACTOR
        self.pbc: tuple[bool, bool, bool] = (True, True, True)
        self.quiet = False                      # no title and hint lines over the picture (live view)
        self.atom_rgb: list | None = None       # one colour per atom of the structure instead of the element's (live view)
        self.vectors: np.ndarray | None = None   # one arrow per atom of the structure, in Å (live view: velocity or force)
        self.trails: np.ndarray | None = None    # earlier positions, frames x atoms x 3, oldest first (live view)
        self.wrap_ref: np.ndarray | None = None  # fractional positions that decide which images are drawn (live view)
        self._fit: tuple | None = None                                    # ((w, h, view), px per Å, world centre)
        self._hud_top = 46.0                    # px taken by the title and hint lines on top (they wrap on a narrow view)
        self._cube_center: tuple[float, float] | None = None

        self._build_controls()
        self._seed_default_anatase()
        self.bind_events()
        self._sync_edit_buttons()
        try:      # the toolbar's own texts (projection, repeat, neighbours, labels) follow a language change
            from services.i18n import i18n as _i18n
            _own = lambda: [_i18n.retranslate_widget_tree(w) for w in (self._top, self._tools)]         # also in a window of its own (live view)
            _lis = lambda _lang: self.winfo_exists() and (_own(), self._sync_projection_button(), self._said and self._say(self._said), self.redraw())
            _own()
            _i18n.add_listener(_lis)
            self.bind("<Destroy>", lambda e: e.widget is self and _i18n.remove_listener(_lis), add="+")
        except Exception:
            pass

    # ------------------------------------------------------------------------------------------- controls
    def _build_controls(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        # One row: what is shown and how (axes, cell, labels, bonds, projection ...) is in the Show menu, so the picture
        # gets the room. The row still wraps onto a second line on a narrow window: no button is cut off.
        from ui import icons
        from ui.widgets import FlowFrame, Tooltip, icon_button
        bg = ttk.Style(self).lookup("TFrame", "background") or "#F4F5F7"
        self._top = ttk.Frame(self)                               # the tool row (when it is not beside the tabs) and the edit row
        self._top.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        self._tools = ttk.Frame(self._tools_home or self)
        row1 = FlowFrame(self._tools, gap=2, bg=bg)
        row1.pack(fill="x")
        self._tools.pack(in_=self._top, fill="x")
        self._rows = (row1,)

        self._view_opts_load()           # cell mode, labels, bond length factor (kept in ~/.mlip_studio/viewer.json)
        self._view_mb = icons.put(ttk.Menubutton(row1, style="Tool.TMenubutton"), "eye")
        self._view_menu = tk.Menu(self._view_mb, tearoff=0, postcommand=self._sync_view_menu)
        self._view_mb.configure(menu=self._view_menu)
        self._flag_vars = {k: tk.BooleanVar(master=self, value=v) for k, v in self.flags.items()}
        self._proj_var = tk.StringVar(master=self, value=self.projection)
        self._cell_var = tk.StringVar(master=self, value="")
        self._lbl_var = tk.StringVar(master=self, value=self.labels)
        self._bond_var = tk.StringVar(master=self, value=f"{self.bond_factor:.2f}")
        self._half_var = tk.BooleanVar(master=self, value=self.half_bonds)
        row1.add(self._view_mb)
        self._fit_btn = row1.add(icon_button(row1, "fit", self.fit_view, lambda: self._txt("fit_tip")))
        self._turn_btn = row1.add(icon_button(row1, "rotate", self.rotate_step, lambda: self._txt("turn_tip")), gap=6)
        for preset, (y, p) in (("3D", (240.0, 22.0)), ("XY", (0.0, 0.0)), ("XZ", (0.0, -90.0)), ("YZ", (270.0, -90.0))):
            row1.add(ttk.Button(row1, text=preset, width=3, style="Tool.TButton",
                                command=lambda yy=y, pp=p: self.set_view(yy, pp)), gap=0 if preset != "YZ" else 6)
        # supercell repeat (display only)
        rep = ttk.Frame(row1)
        self._rep_lbl = ttk.Label(rep, text="")
        self._rep_lbl.pack(side="left", padx=(0, 4))
        self._rep_vars = []
        for k in range(3):
            v = tk.StringVar(master=self, value="1")
            sb = ttk.Spinbox(rep, from_=1, to=6, width=1, textvariable=v, command=self._on_repeat_box)
            sb.bind("<Return>", lambda _e: self._on_repeat_box())
            sb.bind("<FocusOut>", lambda _e: self._on_repeat_box())
            sb.pack(side="left")
            if k < 2:
                ttk.Label(rep, text="×", style="Muted.TLabel").pack(side="left", padx=2)
            self._rep_vars.append(v)
        row1.add(rep, gap=6)
        # one menu instead of two buttons keeps the row short
        self._save_mb = icons.put(ttk.Menubutton(row1, style="Tool.TMenubutton"), "image")
        self._save_menu = tk.Menu(self._save_mb, tearoff=0)
        self._save_menu.add_command(label="Save PNG (300 dpi)...", command=self.save_png_dialog)
        self._save_menu.add_command(label="Save PostScript...", command=self.save_postscript_or_info)
        self._save_mb.configure(menu=self._save_menu)
        row1.add(self._save_mb)
        self._edit_btn = row1.add(icon_button(row1, "edit", self.toggle_edit_mode, lambda: self._txt("edit_tip")))
        Tooltip(self._view_mb, lambda: self._txt("view_tip"))
        Tooltip(self._save_mb, lambda: self._txt("save_tip"))

        # edit bar (shown in edit mode): element, delete, change, add atom / water, undo, redo, save as new
        self.edit_bar = ttk.Frame(self._top)
        row3 = FlowFrame(self.edit_bar, gap=2, bg=bg)
        row3.pack(fill="x", pady=(4, 0))
        self._edit_row = row3
        row3.add(ttk.Label(row3, text="Element:"), gap=6)
        self.edit_elem = tk.StringVar(master=self, value="O")
        self.edit_elem_cb = ttk.Combobox(row3, textvariable=self.edit_elem, width=5,
                                         values=["H", "C", "N", "O", "F", "Na", "Mg", "Al", "Si", "P", "S", "Cl", "K",
                                                 "Ca", "Ti", "V", "Cr", "Mn", "Fe", "Co", "Ni", "Cu", "Zn", "Zr", "Nb",
                                                 "Mo", "Ag", "Sn", "Ba", "La", "Hf", "Ta", "W", "Pt", "Au", "Pb"])
        row3.add(self.edit_elem_cb, gap=8)
        self.edit_buttons = {}
        for key, label, cmd, icon in (("change", "Change Element", self.edit_change, "learning"),
                                      ("add", "Add Atom", self.edit_add, "plus"), ("water", "Add Water", self.edit_water, "water"),
                                      ("delete", "Delete", self.edit_delete, "delete"),
                                      ("undo", "Undo", self.edit_undo, "undo"), ("redo", "Redo", self.edit_redo, "redo"),
                                      ("save", "Save as New Structure...", self.edit_save, "save")):
            b = icons.put(ttk.Button(row3, text=label, style="Accent.TButton" if key == "save" else "Tool.TButton", command=cmd), icon)
            self.edit_buttons[key] = b
            if key not in ("undo", "redo") or self._undo_here:
                row3.add(b, gap=8 if key in ("delete", "redo") else 2)
        self.edit_status = tk.StringVar(master=self, value="")
        self._said = None                                        # what makes that line, see _say
        self.edit_status_lbl = ttk.Label(self.edit_bar, textvariable=self.edit_status, wraplength=700, justify="left")
        self.edit_status_lbl.pack(fill="x", pady=(3, 0))
        self.edit_bar.bind("<Configure>", lambda e: self.edit_status_lbl.configure(wraplength=max(200, e.width - 8)), add="+")

        self.canvas = tk.Canvas(self, bg="#FFFFFF", highlightthickness=0)
        self.canvas.grid(row=1, column=0, sticky="nsew")
        self._sync_projection_button()

    def _build_view_menu(self) -> None:
        """The View menu: what is drawn (ticks), what is around the cell, labels, bond length, projection."""
        m = self._view_menu
        m.delete(0, "end")
        for ch in m.winfo_children():
            ch.destroy()
        for key in self.DEFAULT_FLAGS:
            m.add_checkbutton(label=self._txt("fl_" + key), variable=self._flag_vars[key],
                              command=lambda k=key: self.set_flag(k, self._flag_vars[k].get()))
        m.add_separator()

        def choice(title, var, items, command):
            sub = tk.Menu(m, tearoff=0)
            for value, text in items:
                sub.add_radiobutton(label=text, value=value, variable=var, command=lambda v=value: command(v))
            m.add_cascade(label=title, menu=sub)
            return sub

        sub = choice(self._txt("cell_view"), self._cell_var, [(c, self._txt("cm_" + c)) for c in CELL_MODES], self.set_cell_mode)
        sub.add_separator()
        sub.add_checkbutton(label=self._txt("half_bonds"), variable=self._half_var,
                            command=lambda: self.set_half_bonds(self._half_var.get()))
        choice(self._txt("lbl"), self._lbl_var, [(k, self._txt("lbl_" + k)) for k in self.LABELS], self.set_labels)
        lo, hi = BOND_FACTOR_RANGE
        steps = [f"{lo + 0.05 * i:.2f}" for i in range(int(round((hi - lo) / 0.05)) + 1)]
        choice(self._txt("bond_len"), self._bond_var, [(v, "× " + shown(v)) for v in steps], self.set_bond_factor)
        choice(self._txt("projection"), self._proj_var, [(k, self._txt(k)) for k in self.PROJECTIONS], self.set_projection)
        self._sync_view_menu()

    def _sync_view_menu(self) -> None:
        """The ticks of the View menu follow the state, whoever changed it (menu, right click, voice, program)."""
        if getattr(self, "_flag_vars", None) is None:
            return
        for k, v in self._flag_vars.items():
            v.set(bool(self.flags.get(k, True)))
        self._proj_var.set(self.projection)
        self._cell_var.set(self.cell_mode())
        self._lbl_var.set(self.labels)
        self._bond_var.set(f"{self.bond_factor:.2f}")
        self._half_var.set(self.half_bonds)

    def bind_events(self) -> None:
        c = self.canvas
        c.bind("<Configure>", self._on_configure)
        c.bind("<ButtonPress-1>", lambda e: self._on_press(e, "pan" if (e.state & 0x1) else "rotate"))
        c.bind("<B1-Motion>", self._on_mouse_drag)
        c.bind("<ButtonRelease-1>", self._on_mouse_up)
        c.bind("<Double-Button-1>", self._on_double)
        for b in (2, 3):         # right button (Windows / Linux: 3, macOS: 2) and the middle one: drag pans
            c.bind(f"<ButtonPress-{b}>", lambda e: self._on_press(e, "pan"))
            c.bind(f"<B{b}-Motion>", self._on_mouse_drag)
            c.bind(f"<ButtonRelease-{b}>", self._on_right_up)
        c.bind("<Delete>", lambda _e: self.edit_mode and self.edit_delete())
        c.bind("<BackSpace>", lambda _e: self.edit_mode and self.edit_delete())
        # Ctrl+Z / Y / X / C / V / A: ui/edit_actions.py, the same way as the icons
        c.bind("<MouseWheel>", self._on_mouse_wheel)
        c.bind("<Button-4>", self._on_mouse_wheel)  # Linux: wheel up
        c.bind("<Button-5>", self._on_mouse_wheel)  # Linux: wheel down

    # ------------------------------------------------------------------------------------------- mouse
    def _on_configure(self, _event=None) -> None:
        self.request_redraw(30)

    def request_redraw(self, delay_ms: int = 0) -> None:
        """Coalesce redraws: a burst of mouse events gives one picture."""
        if self._redraw_after_id is not None:
            try:
                self.after_cancel(self._redraw_after_id)
            except Exception:
                pass
        self._redraw_after_id = self.after(delay_ms, self._redraw_now)

    def _redraw_now(self) -> None:
        self._redraw_after_id = None
        self.redraw()

    def _on_press(self, event, mode: str) -> None:
        self._drag_last = (event.x, event.y)
        self._press_pos = (event.x, event.y)
        self._drag_mode = mode
        try:
            self.canvas.focus_set()          # Del / Ctrl+Z reach the view
        except tk.TclError:
            pass

    def _on_mouse_down(self, event) -> None:          # kept for callers of the old name
        self._on_press(event, "rotate")

    def _on_mouse_drag(self, event) -> None:
        if self._drag_last is None:
            self._drag_last = (event.x, event.y)
            return
        dx, dy = event.x - self._drag_last[0], event.y - self._drag_last[1]
        self._drag_last = (event.x, event.y)
        if self._drag_mode == "pan":
            self.pan[0] += dx
            self.pan[1] += dy
        else:
            self.yaw_deg = (self.yaw_deg + dx * 0.6) % 360.0
            self.pitch_deg = max(-89.0, min(89.0, self.pitch_deg + dy * 0.6))
        self.request_redraw(8)

    def _moved(self, event) -> bool:
        p = self._press_pos
        return not p or abs(event.x - p[0]) >= 4 or abs(event.y - p[1]) >= 4

    def _on_right_up(self, event) -> None:
        moved = self._moved(event)
        self._drag_last = None
        if not moved:
            self._on_context_menu(event)

    def _on_mouse_up(self, event) -> None:
        moved = self._moved(event)
        self._drag_last = None
        if moved or self._drag_mode == "pan":
            return
        self.click(event.x, event.y, more=bool(isinstance(event.state, int) and event.state & 0x4))

    def click(self, x: float, y: float, more: bool = False) -> str:
        """A plain click: a view-cube face, the cube area, an atom or nothing. Returns what was hit. ``more``: with Ctrl."""
        for poly, name in reversed(self._cube_faces):
            if _inside(x, y, poly):
                self.set_view(*VIEWCUBE_FACES[name])
                return "cube:" + name
        if self.flags.get("ViewCube", True) and self._cube_center and \
                abs(x - self._cube_center[0]) <= 30 and abs(y - self._cube_center[1]) <= 30:
            self.rotate_step()
            return "cube"
        for sx, sy, rad, idx in reversed(self._atom_hits):
            if (x - sx) ** 2 + (y - sy) ** 2 <= rad * rad:
                if self.on_pick is not None:
                    self.on_pick(self.disp_origin[idx] if idx < len(self.disp_origin) else idx)
                else:
                    self.toggle_select(idx, more)
                return f"atom:{idx}"
        return ""

    def set_marked(self, indices) -> None:
        """Atoms (numbers in the structure, from 0) shown as held fixed, with their copies on the cell's faces."""
        self.marked = {int(i) for i in indices}
        self.redraw()

    def toggle_select(self, idx: int, more: bool = False) -> None:
        """Up to three atoms (distance, angle); any number with ``more`` while editing, and from then on also without it."""
        if idx in self.selected_indices:
            self.selected_indices.remove(idx)
        else:
            if len(self.selected_indices) >= 3 and not (self.edit_mode and (more or len(self.selected_indices) > 3)):
                self.selected_indices.pop(0)
            self.selected_indices.append(idx)
        self._touch()
        self.redraw()

    def _on_double(self, event) -> None:
        if not any((event.x - sx) ** 2 + (event.y - sy) ** 2 <= r * r for sx, sy, r, _i in self._atom_hits):
            self.selected_indices = []
            self._touch()
            self.redraw()

    def _on_mouse_wheel(self, event) -> None:
        num = getattr(event, "num", 0)
        delta = getattr(event, "delta", 0)
        up = num == 4 or (isinstance(delta, int) and delta > 0)
        self.zoom = max(0.2, min(8.0, self.zoom * (1.12 if up else 0.89)))
        self.request_redraw(8)

    def fit_view(self) -> None:
        """Fit: the whole structure in view again (zoom 1, centred, same direction)."""
        self.zoom = 1.0
        self.pan = [0.0, 0.0]
        self._fit = None
        self.redraw()

    # ------------------------------------------------------------------------------------------- data
    def clear_structure(self) -> None:
        """No structure of the user's any more: the picture the program starts with."""
        self.editor, self.structure_name, self.spacegroup_label = None, "TiO2_Anatase_12atom", "Tetragonal I41/amd"
        self.selected_indices = []
        self.pan, self.zoom, self._fit = [0.0, 0.0], 1.0, None
        self._seed_default_anatase()
        self._sync_edit_buttons()
        self.redraw()

    def _seed_default_anatase(self) -> None:
        a, c = 3.785, 9.514
        self.coords = [
            ("Ti", 0.0, 0.0, 0.0), ("Ti", 0.0, 0.5 * a, 0.25 * c), ("Ti", 0.5 * a, 0.5 * a, 0.5 * c),
            ("Ti", 0.5 * a, 0.0, 0.75 * c), ("O", 0.0, 0.0, 0.208 * c), ("O", 0.0, 0.5 * a, 0.458 * c),
            ("O", 0.5 * a, 0.5 * a, 0.708 * c), ("O", 0.5 * a, 0.0, 0.958 * c), ("O", 0.0, 0.0, 0.792 * c),
            ("O", 0.0, 0.5 * a, 0.042 * c), ("O", 0.5 * a, 0.5 * a, 0.292 * c), ("O", 0.5 * a, 0.0, 0.542 * c),
        ]
        self.cell_vecs = [[a, 0.0, 0.0], [0.0, a, 0.0], [0.0, 0.0, c]]
        try:
            from ase import Atoms as _Atoms
            self.atoms = _Atoms([t[0] for t in self.coords], positions=[t[1:] for t in self.coords],
                                cell=self.cell_vecs, pbc=True)
        except Exception:
            self.atoms = None
        self._rebuild_display()

    def _compute_distance_bonds(self, cutoff: float = 2.4) -> list[tuple[int, int]]:
        """Pairs of displayed atoms closer than ``cutoff`` (kept for older callers)."""
        pos = self.disp_pos
        out = []
        for i in range(len(pos) - 1):
            d = np.linalg.norm(pos[i + 1:] - pos[i], axis=1)
            out += [(i, i + 1 + int(j)) for j in np.nonzero(d <= cutoff)[0]]
        return out

    def _rebuild_display(self, keep_selection: bool = False) -> None:
        """What is drawn: for a crystal the atoms wrapped into the (repeated) cell, their images on the cell
        faces, edges and corners, and half bonds to neighbours just outside, so the picture looks whole."""
        syms0 = [c[0] for c in self.coords]
        pos0 = np.array([[c[1], c[2], c[3]] for c in self.coords], dtype=float).reshape(-1, 3)
        n0 = len(syms0)
        periodic = len(self.cell_vecs) == 3 and abs(np.linalg.det(np.array(self.cell_vecs, dtype=float))) > 1e-6
        self._limited = False
        mode = self.cell_mode()
        self.neighbours = "images" if mode == "images" else ("stubs" if self.half_bonds and mode == "cell" else "hide")
        if not periodic or n0 == 0:
            self.disp_symbols, self.disp_pos, self.disp_origin = syms0, pos0, list(range(n0))
            self.bonds, self.stubs = find_bonds(syms0, pos0, self.bond_factor), []
            self.disp_ghost = [False] * n0
        else:
            cell = np.array(self.cell_vecs, dtype=float)
            pbc = tuple(bool(x) for x in self.pbc)
            reps = [r if pb else 1 for r, pb in zip(self.repeat, pbc)]
            while n0 * reps[0] * reps[1] * reps[2] > MAX_DISPLAY_ATOMS and reps[0] * reps[1] * reps[2] > 1:
                self._limited = True
                reps = [max(1, r - 1) for r in reps]
            frac = np.linalg.solve(cell.T, pos0.T).T
            # In a moving picture the images are chosen once, from the reference: an atom that vibrates across a face
            # would otherwise jump to the other side of the cell.
            ref = self.wrap_ref if self.wrap_ref is not None and self.wrap_ref.shape == frac.shape else frac
            shift = np.zeros_like(frac)
            for ax in range(3):
                if pbc[ax]:
                    shift[:, ax] = np.floor(ref[:, ax] + 1e-9)
            frac, ref = frac - shift, ref - shift
            tol = 0.02
            rng = [range(-1, reps[ax] + 1) if pbc[ax] else range(0, 1) for ax in range(3)]
            shifts = sorted(((i, j, k) for i in rng[0] for j in rng[1] for k in rng[2]),
                            key=lambda t: (t != (0, 0, 0), t))
            shells = np.array(shifts, dtype=float)
            allf = (frac[None, :, :] + shells[:, None, :]).reshape(-1, 3)
            allo = np.tile(np.arange(n0), len(shifts))
            allr = (ref[None, :, :] + shells[:, None, :]).reshape(-1, 3)
            inside = np.ones(len(allf), dtype=bool)
            for ax in range(3):
                if pbc[ax]:
                    inside &= (allr[:, ax] >= -tol) & (allr[:, ax] <= reps[ax] - 1 + 1 + tol)
            allp = allf @ cell
            disp_idx = np.nonzero(inside)[0]
            # the plain copies inside the box first, so atom i of the structure is drawn atom i
            order = np.argsort(np.array([0 if (i < n0) else 1 for i in disp_idx]), kind="stable")
            disp_idx = disp_idx[order]
            self.disp_pos = allp[disp_idx]
            self.disp_origin = allo[disp_idx].tolist()
            self.disp_symbols = [syms0[o] for o in self.disp_origin]
            # bonds: among drawn atoms, plus half bonds to the nearest atoms outside the box
            near = np.ones(len(allp), dtype=bool)
            lo, hi = self.disp_pos.min(axis=0) - 3.2, self.disp_pos.max(axis=0) + 3.2
            near &= np.all((allp >= lo) & (allp <= hi), axis=1)
            near_idx = np.nonzero(near & ~inside)[0]
            cand_pos = np.vstack([self.disp_pos, allp[near_idx]])
            cand_sym = self.disp_symbols + [syms0[o] for o in allo[near_idx]]
            # Neighbours are found among the wrapped atoms and their periodic images (the cell matrix, not the
            # unwrapped file coordinates), so a bond across the cell face is found like any other.
            nd = len(self.disp_pos)
            pairs = find_bonds(cand_sym, cand_pos, self.bond_factor)
            self.bonds = [(i, j) for i, j in pairs if i < nd and j < nd]
            self.stubs = []
            self.disp_ghost = [False] * nd
            out_pairs = [((i, j) if i < nd else (j, i)) for i, j in pairs if (i < nd) != (j < nd)]
            if self.neighbours == "stubs":
                for a_, g in out_pairs:
                    self.stubs.append((a_, tuple(float(v) for v in cand_pos[g])))
            elif self.neighbours == "images" and out_pairs:
                # VESTA-style: the bonded neighbours just outside the box are drawn as faded image atoms, so every
                # bond ends on an atom (the image of an atom of the structure, picked and measured like the others)
                extra = sorted({g for _a, g in out_pairs})
                where = {g: nd + m for m, g in enumerate(extra)}
                self.disp_pos = np.vstack([self.disp_pos, cand_pos[extra]])
                self.disp_origin = self.disp_origin + [int(allo[near_idx[g - nd]]) for g in extra]
                self.disp_symbols = self.disp_symbols + [cand_sym[g] for g in extra]
                self.disp_ghost = self.disp_ghost + [True] * len(extra)
                self.bonds += [(a_, where[g]) for a_, g in out_pairs]
            if mode == "file" and not any(r > 1 for r in reps):
                # only the atoms of the file (the first n0 drawn atoms are the plain copies, atom i drawn as i)
                self.disp_pos = self.disp_pos[:n0]
                self.disp_origin = self.disp_origin[:n0]
                self.disp_symbols = self.disp_symbols[:n0]
                self.disp_ghost = [False] * n0
                self.bonds = [(i, j) for i, j in self.bonds if i < n0 and j < n0]
                self.stubs = []
        if not keep_selection:
            self.selected_indices = []
        else:
            self.selected_indices = [i for i in self.selected_indices if i < len(self.disp_symbols)]
        self._fit = None

    def set_atoms(self, atoms: Any, name: str = "", spacegroup: str = "") -> None:
        if atoms is None or not hasattr(atoms, "get_positions"):
            return
        self.atoms = atoms.copy() if hasattr(atoms, "copy") else atoms
        self.editor = None
        if hasattr(self, "edit_status"):
            self._say(lambda: self._txt("ed_on") if self.edit_mode else "")
        self._show_atoms(name, spacegroup)
        self._sync_edit_buttons()

    def _show_atoms(self, name: str = "", spacegroup: str = "", keep_view: bool = False) -> None:
        atoms = self.atoms
        pos = atoms.get_positions()
        syms = list(atoms.get_chemical_symbols())
        self.coords = [(syms[i], float(pos[i][0]), float(pos[i][1]), float(pos[i][2])) for i in range(len(syms))]
        if hasattr(atoms, "cell") and atoms.cell.volume > 0:
            arr = atoms.cell.array
            self.cell_vecs = [[float(arr[r][c]) for c in range(3)] for r in range(3)]
        else:
            self.cell_vecs = []
        try:
            self.pbc = tuple(bool(x) for x in atoms.get_pbc())
        except Exception:
            self.pbc = (True, True, True)
        if not any(self.pbc):
            self.cell_vecs = self.cell_vecs if self.cell_vecs else []
        if not keep_view:
            self.structure_name = name or atoms.get_chemical_formula()
        self.spacegroup_label = spacegroup or f"{atoms.get_chemical_formula()} ({{atoms}})"          # {atoms}: the count, in the language in use when drawn
        self._title_atoms = len(atoms)
        fit = self._fit
        if not keep_view:
            self.pan = [0.0, 0.0]
            self.zoom = 1.0
        self._sync_repeat_boxes()
        self._rebuild_display()
        if keep_view:
            self._fit = fit                   # editing keeps the camera where it is
        self.redraw()

    def apply_step_positions(self, positions, cell=None) -> None:
        if positions is None or not self.coords or len(positions) != len(self.coords):
            return
        self.coords = [(sym, float(positions[i][0]), float(positions[i][1]), float(positions[i][2]))
                       for i, (sym, _, _, _) in enumerate(self.coords)]
        if cell is not None:
            try:
                self.cell_vecs = [[float(cell[r][c]) for c in range(3)] for r in range(3)]
            except Exception:
                pass
        self._rebuild_display(keep_selection=True)
        self.redraw()

    def show_live(self, atoms, rgb=None, restart: bool = False) -> None:
        """One frame of a running calculation: the camera stays, the same images stay drawn, atoms coloured by ``rgb``."""
        cell = atoms.cell.array
        periodic = atoms.cell.rank == 3 and atoms.cell.volume > 1e-6
        frac = np.linalg.solve(cell.T, atoms.positions.T).T if periodic else None
        if restart or frac is None or self.wrap_ref is None or self.wrap_ref.shape != frac.shape:
            self.wrap_ref = None if frac is None else frac.copy()
        else:                                        # an atom that has really travelled gets a new place in the cell
            far = np.abs(frac - self.wrap_ref).max(axis=1) > 0.5
            self.wrap_ref[far] = frac[far]
        self.atom_rgb = rgb
        first = restart or self.atoms is None or len(self.atoms) != len(atoms)
        self.atoms, self.editor = atoms, None
        self._show_atoms(self.structure_name, keep_view=not first)

    def show_tools(self, on: bool) -> None:
        """Show or hide the tool rows above the picture."""
        self._top.grid() if on else self._top.grid_remove()

    def place_tools(self, home, x_free: int, y: int, height: int, shown: bool) -> bool:
        """The tool row beside the tabs of the notebook in ``home`` (from ``x_free`` on), or above the picture where it does not fit.
        True: beside the tabs. ``shown``: this view is the tab in front."""
        need = sum(w.winfo_reqwidth() + g for w, g in self._rows[0].items) + 4
        beside = home.winfo_width() - x_free >= need
        if beside:
            if self._tools.winfo_manager() == "pack":
                self._tools.pack_forget()
            if shown:
                self._tools.place(in_=home, x=home.winfo_width() - need, y=y, width=need, height=height)
                self._tools.lift()
            else:
                self._tools.place_forget()
        elif self._tools.winfo_manager() != "pack":
            self._tools.place_forget()
            self._tools.pack(in_=self._top, fill="x", **({"before": self.edit_bar} if self.edit_bar.winfo_manager() else {}))
            self._tools.lift()
        self._fold_top()
        return beside

    def _fold_top(self) -> None:
        """No empty line above the picture when neither row stands there."""
        if self._tools.winfo_manager() == "pack" or self.edit_bar.winfo_manager():
            self._top.grid()
        else:
            self._top.grid_remove()

    def set_repeat(self, na: int, nb: int, nc: int) -> None:
        """Show the cell repeated na × nb × nc times (display only; the structure is unchanged)."""
        rep = tuple(max(1, min(6, int(v))) for v in (na, nb, nc))
        if len(self.cell_vecs) != 3:
            rep = (1, 1, 1)
        if rep != self.repeat:
            self.repeat = rep
            self._rebuild_display()
        self._sync_repeat_boxes()
        self.redraw()

    def _on_repeat_box(self) -> None:
        try:
            self.set_repeat(*(int(v.get() or 1) for v in self._rep_vars))
        except ValueError:
            self._sync_repeat_boxes()

    def _sync_repeat_boxes(self) -> None:
        for v, n in zip(getattr(self, "_rep_vars", []), self.repeat):
            if v.get() != str(n):
                v.set(str(n))

    def set_view(self, yaw: float, pitch: float) -> None:
        self.yaw_deg = float(yaw)
        self.pitch_deg = float(pitch)
        self._fit = None
        self.redraw()

    def rotate_step(self, delta: float = 30.0) -> None:
        self.yaw_deg = (self.yaw_deg + delta) % 360.0
        self.redraw()

    def toggle_flag(self, key: str) -> None:
        if key in self.flags:
            self.set_flag(key, not self.flags[key])

    def set_flag(self, key: str, on: bool) -> None:
        if key in self.flags:
            self.flags[key] = bool(on)
            self._sync_view_menu()
            if self.on_flags_changed:
                self.on_flags_changed(dict(self.flags))
            self.redraw()

    # ------------------------------------------------------------------------------------------- editing
    def toggle_edit_mode(self, on: bool | None = None) -> None:
        """Show or hide the edit bar. Edits change only what is shown here until saved as a new structure."""
        self.edit_mode = (not self.edit_mode) if on is None else bool(on)
        if self.edit_mode:
            self.edit_bar.pack(fill="x")
            n = len(self.editor.history()) if self.editor else 0
            self._say(lambda: self._txt("ed_unsaved").format(n=n) if n else self._txt("ed_on"))
        else:
            self.edit_bar.pack_forget()
        self._edit_btn.state(["selected" if self.edit_mode else "!selected"])
        self._fold_top()
        self._sync_edit_buttons()

    def _ed(self):
        if self.editor is None:
            if self.atoms is None:
                return None
            from core.structure.editor import StructureEditor
            self.editor = StructureEditor(self.atoms)
        return self.editor

    def _selected_atoms(self) -> list[int]:
        """Selected atoms as indices of the structure (an image on the cell edge is its own atom)."""
        out: list[int] = []
        for i in self.selected_indices:
            if i < len(self.disp_origin) and self.disp_origin[i] not in out:
                out.append(self.disp_origin[i])
        return out

    def _say(self, text) -> None:
        """The line of the edit bar. ``text`` makes it, so that it can be written again when the language is changed."""
        self._said = text
        self.edit_status.set(shown(text()))

    def _after_edit(self, msg, select: list[int] | None = None, check: list[int] | None = None) -> None:
        ed = self.editor
        self.atoms = ed.atoms
        self._show_atoms(self.structure_name, keep_view=True)
        self.selected_indices = [i for i in (select or []) if i < len(self.disp_symbols)]
        self._clip_sel = set()
        pairs = ed.close_contacts(only=check) if check else []
        syms, n = ed.atoms.get_chemical_symbols(), len(ed.history())
        close = ", ".join(f"{syms[i]}{i + 1}–{syms[j]}{j + 1} {d:.2f} Å" for i, j, d in pairs[:4])

        def warn() -> str:
            return "  " + self._txt("ed_close").format(p=close) if close else ""
        self._say(lambda: msg() + warn() + ("  " + self._txt("ed_unsaved").format(n=n) if n else ""))
        self.last_edit_warning = warn().strip()
        self._sync_edit_buttons()
        self.redraw()

    def _sync_edit_buttons(self) -> None:
        self._touch()
        if not hasattr(self, "edit_buttons"):
            return
        ed = self.editor
        self.edit_buttons["undo"].configure(state="normal" if ed and ed.can_undo() else "disabled")
        self.edit_buttons["redo"].configure(state="normal" if ed and ed.can_redo() else "disabled")
        self.edit_buttons["save"].configure(state="normal" if ed and ed.changed else "disabled")

    def _touch(self) -> None:
        from ui import edit_actions
        edit_actions.touch(self)

    def _step_name(self, label: str) -> str:
        """"delete 2", the editor's own name of a step, in the user's language."""
        kind, _, n = label.partition(" ")
        return self._txt("st_" + kind).format(n=n)

    def _element(self) -> str | None:
        from core.structure.editor import is_element
        e = self.edit_elem.get().strip()
        e = e[:1].upper() + e[1:].lower() if e else e
        if not is_element(e):
            self._say(lambda: self._txt("ed_bad_el").format(e=e))
            return None
        self.edit_elem.set(e)
        return e

    def edit_delete(self) -> bool:
        sel = self._selected_atoms()
        ed = self._ed()
        if not sel or ed is None:
            self._say(lambda: self._txt("ed_need"))
            return False
        ed.delete(sel)
        self._after_edit(lambda: self._txt("ed_deleted").format(n=len(sel)))
        return True

    def edit_change(self) -> bool:
        sel = self._selected_atoms()
        e = self._element()
        ed = self._ed()
        if e is None or ed is None:
            return False
        if not sel:
            self._say(lambda: self._txt("ed_need"))
            return False
        ed.change_element(sel, e)
        self._after_edit(lambda: self._txt("ed_changed").format(n=len(sel), e=e), select=sel, check=sel)
        return True

    def edit_add(self) -> bool:
        """One atom selected: a new atom at bond length, away from its neighbours. Two: halfway between them."""
        sel = self._selected_atoms()
        e = self._element()
        ed = self._ed()
        if e is None or ed is None:
            return False
        if len(sel) >= 2:
            k = ed.add_between(sel[-2], sel[-1], e)
            msg = "ed_added_between"
        elif len(sel) == 1:
            k = ed.add_near(sel[0], e)
            msg = "ed_added"
        else:
            self._say(lambda: self._txt("ed_need1"))
            return False
        self._after_edit(lambda: self._txt(msg).format(e=e), select=[k], check=[k])
        return True

    def edit_water(self) -> bool:
        sel = self._selected_atoms()
        ed = self._ed()
        if ed is None:
            return False
        if not sel:
            self._say(lambda: self._txt("ed_need1"))
            return False
        added = ed.add_water(anchor=sel[-1])
        self._after_edit(lambda: self._txt("ed_water"), select=added, check=added)
        return True

    def edit_copy(self) -> bool:
        """The selected atoms, for ``edit_paste`` here or in another structure. Works outside the edit mode too."""
        sel = self._selected_atoms()
        if not sel or self.atoms is None:
            return False
        from core.structure.editor import StructureEditor
        Structure3DViewer.clip = (self.editor or StructureEditor(self.atoms)).fragment(sel)
        self._clip_sel = set(self.selected_indices)
        self._say(lambda: self._txt("ed_copied").format(n=len(sel)))
        self._touch()
        return True

    def edit_cut(self) -> bool:
        sel = self._selected_atoms()
        ed = self._ed()
        if not self.edit_mode or not sel or ed is None:
            return False
        Structure3DViewer.clip = ed.cut(sel)
        self._after_edit(lambda: self._txt("ed_cut").format(n=len(sel)))
        return True

    def edit_paste(self) -> bool:
        """Beside the atom selected since the copy; without one in the old place when it is free, else the nearest free place."""
        piece, ed = Structure3DViewer.clip, self._ed()
        if not self.edit_mode or piece is None or ed is None:
            return False
        new = [i for i in self.selected_indices if i not in self._clip_sel and i < len(self.disp_origin)]
        where = ed.paste(piece, self.disp_origin[new[-1]] if new else None)
        added = list(ed.last_added)
        self._after_edit(lambda: self._txt("ed_pasted_" + where).format(n=len(added)), select=added, check=added)
        self._clip_sel = set(self.selected_indices)
        return True

    def edit_select_all(self) -> bool:
        if not self.edit_mode or self.atoms is None:
            return False
        first = {}
        for i, o in enumerate(self.disp_origin):
            first.setdefault(o, i)
        self.selected_indices = sorted(first.values())
        self._touch()
        self.redraw()
        return True

    def edit_undo(self) -> bool:
        ed = self.editor
        lab = ed.undo() if ed else ""
        if not lab:
            self._say(lambda: self._txt("ed_nothing"))
            return False
        self._after_edit(lambda: self._txt("ed_undo").format(a=self._step_name(lab)))
        return True

    def edit_redo(self) -> bool:
        ed = self.editor
        lab = ed.redo() if ed else ""
        if not lab:
            self._say(lambda: self._txt("ed_nothing_redo"))
            return False
        self._after_edit(lambda: self._txt("ed_redo").format(a=self._step_name(lab)))
        return True

    def edit_save(self, path: str | None = None):
        """Save the edited structure as a NEW structure (never over the original). Returns the new path."""
        ed = self.editor
        if ed is None or not ed.changed:
            return None
        atoms = ed.atoms.copy()
        stem = str(self.structure_name or "structure").replace(" ", "_")
        if self.on_save_structure is not None and path is None:
            out = self.on_save_structure(atoms, stem)
        else:
            if path is None:
                path = filedialog.asksaveasfilename(defaultextension=".cif", initialfile=f"{stem}_edit1.cif",
                                                    filetypes=[("CIF", "*.cif"), ("extxyz", "*.extxyz"), ("All", "*.*")])
            if not path:
                return None
            from ase.io import write
            write(str(path), atoms)
            out = path
        if out:
            self.editor = None
            self._sync_edit_buttons()
            self._say(lambda: self._txt("ed_saved").format(f=Path(str(out)).name))
        return out

    # ------------------------------------------------------------------------------------------- measuring
    def measurement(self) -> dict:
        """Distance between the first two selected atoms and the angle at the second (of three); {} for more than three."""
        out: dict = {}
        sel = [i for i in self.selected_indices if i < len(self.disp_pos)]
        if len(sel) > 3:
            return out
        p = self.disp_pos
        if len(sel) >= 2:
            out["distance"] = float(np.linalg.norm(p[sel[0]] - p[sel[1]]))
        if len(sel) >= 3:
            v1, v2 = p[sel[0]] - p[sel[1]], p[sel[2]] - p[sel[1]]
            n1, n2 = np.linalg.norm(v1), np.linalg.norm(v2)
            if n1 > 1e-9 and n2 > 1e-9:
                out["angle"] = float(np.degrees(np.arccos(np.clip(np.dot(v1, v2) / (n1 * n2), -1.0, 1.0))))
        return out

    # ------------------------------------------------------------------------------------------- export
    def save_postscript_or_info(self) -> str:
        out = filedialog.asksaveasfilename(defaultextension=".ps", filetypes=[("PostScript", "*.ps"), ("All", "*.*")])
        if out:
            self.canvas.postscript(file=out, colormode="color")
        return out

    def save_png_dialog(self) -> str:
        out = filedialog.asksaveasfilename(title=self._txt("png_title"), defaultextension=".png",
                                           filetypes=[("PNG", "*.png"), ("All", "*.*")])
        if out:
            self.export_png(out)
        return out

    def export_png(self, path: str, scale: int = 3, width: int | None = None, height: int | None = None,
                   transparent: bool = False) -> str:
        """The current view as a PNG ``scale`` times the window size (300 dpi), without the help texts and the
        view cube. Needs Pillow (installed with Matplotlib)."""
        if not HAS_PIL:
            raise RuntimeError("Pillow is needed for the PNG export; use Save PS instead.")
        w = width or max(int(self.canvas.winfo_width() or 0), 400)
        h = height or max(int(self.canvas.winfo_height() or 0), 300)
        items, bg = self._build_scene(w, h, scale=float(scale), for_export=True)
        img = Image.new("RGBA", (w * scale, h * scale), (0, 0, 0, 0) if transparent else _rgb(bg) + (255,))
        draw = ImageDraw.Draw(img)
        fonts: dict = {}
        for it in items:
            kind = it[0]
            if kind == "line":
                _, x1, y1, x2, y2, col, width_, dash, arrow = it
                _pil_line(draw, x1, y1, x2, y2, col, width_, dash, arrow)
            elif kind == "path":
                draw.line(it[1], fill=it[2], width=max(1, int(it[3])), joint="curve")
            elif kind == "sphere":
                _, x, y, r, rgb, _idx = it
                spr = Image.fromarray(sphere_rgba(rgb, r))
                img.alpha_composite(spr, (int(round(x - spr.width / 2)), int(round(y - spr.height / 2))))
                draw = ImageDraw.Draw(img)
            elif kind == "ring":
                _, x, y, r, col, width_ = it
                draw.ellipse((x - r, y - r, x + r, y + r), outline=col, width=max(1, int(width_)))
            elif kind in ("text", "badge"):
                size = int(it[5])
                f = fonts.get(size) or fonts.setdefault(size, _pil_font(size))
                if kind == "text":
                    _, x, y, txt, col, _s, anchor = it[:7]
                    draw.text((x, y), txt, fill=col, font=f, anchor="mm" if anchor == "center" else "la")
                else:
                    _, x, y, txt, col, _s, outline, fill = it
                    bb = draw.textbbox((x, y), txt, font=f, anchor="mm")
                    pad = 6 * scale / 3 + 3
                    draw.rounded_rectangle((bb[0] - pad, bb[1] - pad / 2, bb[2] + pad, bb[3] + pad / 2), radius=pad,
                                           fill=fill, outline=outline, width=max(1, scale // 2))
                    draw.text((x, y), txt, fill=col, font=f, anchor="mm")
            elif kind == "poly":
                _, pts, fill, outline = it
                draw.polygon([tuple(p) for p in pts], fill=fill, outline=outline)
        img.save(path, dpi=(300, 300))
        return path

    # ------------------------------------------------------------------------------------------- projection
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
        self._sync_view_menu()
        self.redraw()

    def toggle_projection(self) -> None:
        self.set_projection("perspective" if self.projection == "orthographic" else "orthographic")

    def _sync_projection_button(self) -> None:
        """Texts of the tool row and the View menu in the current language."""
        lbl = getattr(self, "_rep_lbl", None)
        if lbl is not None:
            lbl.configure(text=self._txt("repeat") + ":")
        if getattr(self, "_view_mb", None) is not None:
            self._view_mb.configure(text=self._txt("view"))
            self._build_view_menu()
        # Save / Edit follow the language in every 3D view (a 3D file window was left in English)
        if getattr(self, "_save_mb", None) is not None:
            self._save_menu.entryconfigure(0, label=self._txt("save_png"))
            self._save_menu.entryconfigure(1, label=self._txt("save_ps"))
        if getattr(self, "_edit_btn", None) is not None:
            self._edit_btn.configure(text=self._txt("edit"))

    NEIGHBOURS = ("images", "stubs", "hide")
    LABELS = ("off", "element", "index")

    def _view_opts_load(self) -> None:
        try:
            data = json.loads(self._SETTINGS_FILE.read_text(encoding="utf-8"))
        except Exception:
            data = {}
        if data.get("cell_mode") in CELL_MODES:
            self.cell_mode_user = data["cell_mode"]
        self.half_bonds = bool(data.get("half_bonds", False))
        if data.get("labels") in self.LABELS:
            self.labels = data["labels"]
        try:
            f = float(data.get("bond_factor", self.bond_factor))
            if BOND_FACTOR_RANGE[0] - 1e-9 <= f <= BOND_FACTOR_RANGE[1] + 1e-9:
                self.bond_factor = f
        except (TypeError, ValueError):
            pass

    def _view_opts_save(self) -> None:
        try:
            self._SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
            try:
                data = json.loads(self._SETTINGS_FILE.read_text(encoding="utf-8"))
                if not isinstance(data, dict):
                    data = {}
            except Exception:
                data = {}
            data.pop("neighbours", None)          # before stage 39; the cell button's choice replaces it
            if self.cell_mode_user:
                data["cell_mode"] = self.cell_mode_user
            data.update(half_bonds=self.half_bonds, labels=self.labels, bond_factor=round(self.bond_factor, 3))
            self._SETTINGS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
        except Exception:
            pass

    def set_neighbours(self, mode: str) -> None:
        """Bonds that leave the cell: "images" (faded image atoms), "stubs" (half bonds) or "hide" (kept for older
        callers: "images" is the cell button's image-atoms position, "stubs" / "hide" its cell-only position)."""
        if mode not in self.NEIGHBOURS:
            return
        if mode == "images":
            self.set_cell_mode("images")
        else:
            self.half_bonds = mode == "stubs"
            self.set_cell_mode("cell")

    def cell_mode(self) -> str:
        """The cell button's position: the user's choice, else "cell" for a small cell and "images" for a large one."""
        if self.cell_mode_user in CELL_MODES:
            return self.cell_mode_user
        return "cell" if len(getattr(self, "coords", []) or []) <= SMALL_CELL_ATOMS else "images"

    def set_cell_mode(self, mode: str) -> None:
        if mode not in CELL_MODES:
            return
        self.cell_mode_user = mode
        self._view_opts_save()
        self._rebuild_display(keep_selection=False)
        self._sync_view_menu()
        self.redraw()

    def cycle_cell_mode(self) -> None:
        """Cell only → image atoms → file atoms → cell only."""
        cur = self.cell_mode()
        self.set_cell_mode(CELL_MODES[(CELL_MODES.index(cur) + 1) % len(CELL_MODES)])

    def set_half_bonds(self, on: bool) -> None:
        self.half_bonds = bool(on)
        self._view_opts_save()
        self._sync_view_menu()
        self._rebuild_display(keep_selection=False)
        self.redraw()

    def set_labels(self, mode: str) -> None:
        """Atom labels: "off", "element" (Ti, O ...) or "index" (Ti1, O5 ...)."""
        if mode not in self.LABELS:
            return
        self.labels = mode
        self._view_opts_save()
        self._sync_view_menu()
        self.redraw()

    def set_bond_factor(self, factor: float) -> None:
        f = min(max(float(factor), BOND_FACTOR_RANGE[0]), BOND_FACTOR_RANGE[1])
        self.bond_factor = f
        self._view_opts_save()
        self._sync_view_menu()
        self._rebuild_display(keep_selection=True)
        self.redraw()

    def _on_context_menu(self, event) -> None:
        menu = tk.Menu(self.canvas, tearoff=0)
        sub = tk.Menu(menu, tearoff=0)
        self._ctx_proj_var = tk.StringVar(master=self.canvas, value=self.projection)
        for mode in self.PROJECTIONS:
            sub.add_radiobutton(label=self._txt(mode), variable=self._ctx_proj_var, value=mode,
                                command=lambda m=mode: self.set_projection(m))
        menu.add_cascade(label=self._txt("projection"), menu=sub)
        self._ctx_half_var = tk.BooleanVar(master=self.canvas, value=self.half_bonds)
        menu.add_checkbutton(label=self._txt("half_bonds"), variable=self._ctx_half_var,
                             command=lambda: self.set_half_bonds(self._ctx_half_var.get()))
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _depth_k(self, z2):
        """Scale factor at depth z2 (z2 > 0 is towards the viewer). Works on arrays too."""
        if self.projection != "perspective":
            return np.ones_like(z2) if isinstance(z2, np.ndarray) else 1.0
        d = max(self._cam_d, 1e-6)
        return d / np.maximum(d - z2, 0.25 * d)

    def _project(self, x: float, y: float, z: float, c0, cx: float, cy: float, scale: float, ortho: bool = False):
        v = rotation(self.yaw_deg, self.pitch_deg) @ (np.array([x, y, z]) - np.asarray(c0, dtype=float))
        k = 1.0 if ortho else float(self._depth_k(float(v[2])))
        return cx + v[0] * scale * k, cy - v[1] * scale * k, float(v[2])

    def _project_many(self, pts: np.ndarray, c0, cx: float, cy: float, scale: float):
        v = (np.asarray(pts, dtype=float).reshape(-1, 3) - np.asarray(c0, dtype=float)) @ rotation(self.yaw_deg, self.pitch_deg).T
        k = self._depth_k(v[:, 2])
        return cx + v[:, 0] * scale * k, cy - v[:, 1] * scale * k, v[:, 2], k

    def _bounding_center_and_radius(self) -> tuple[float, float, float, float]:
        pts = [self.disp_pos] if len(self.disp_pos) else []
        if self.cell_vecs and len(self.cell_vecs) == 3 and self.flags.get("Cell", True):
            a, b, c = (np.array(v, dtype=float) for v in self.cell_vecs)
            pts.append(np.array([[0, 0, 0], a, b, c, a + b + c]))
        if not pts:
            return 0.0, 0.0, 0.0, 5.0
        allp = np.vstack(pts)
        lo, hi = allp.min(axis=0), allp.max(axis=0)
        mid = 0.5 * (lo + hi)
        span = max(float((hi - lo).max()), 2.5)
        return float(mid[0]), float(mid[1]), float(mid[2]), span

    # ------------------------------------------------------------------------------------------- scene
    def _compute_fit(self, w: int, h: int) -> tuple[float, tuple[float, float, float]]:
        """Pixels per Å and the world point at the centre so the structure (and cell) fills the view as seen
        now. Kept while rotating; recomputed on Fit, a preset view, a new structure or a new window size."""
        pts = [self.disp_pos] if len(self.disp_pos) else []
        if self.cell_vecs and len(self.cell_vecs) == 3 and self.flags.get("Cell", True):
            a, b, c = (np.array(v, dtype=float) for v in self.cell_vecs)
            pts.append(np.array([np.zeros(3), a, b, c, a + b, a + c, b + c, a + b + c]))
        if not pts:
            return 40.0, (0.0, 0.0, 0.0)
        allp = np.vstack(pts)
        c0 = 0.5 * (allp.min(axis=0) + allp.max(axis=0))
        R = rotation(self.yaw_deg, self.pitch_deg)
        v = (allp - c0) @ R.T
        lo, hi = v.min(axis=0), v.max(axis=0)
        mid = np.array([0.5 * (lo[0] + hi[0]), 0.5 * (lo[1] + hi[1]), 0.0])
        world_c = c0 + R.T @ mid
        ext_x, ext_y = max(hi[0] - lo[0], 1.0) + 2.0, max(hi[1] - lo[1], 1.0) + 2.0     # + about one ball each side
        # start a little large and let the check below shrink it to the real edge: the structure then fills the view
        top = self._hud_top                  # the title and hint lines (measured after the last drawing)
        base = min((w - 24) / ext_x, (h - top - 24) / ext_y)
        # Check with the real projection (perspective makes near balls bigger and further out) and the balls' own
        # radii: shrink until no ball touches the edge of the view (margin 12 px; the title lines on top).
        if len(self.disp_pos):
            ball = np.array([element_style(s_)[1] for s_ in self.disp_symbols])
            cx, cy = w * 0.5, (h + top) * 0.5                  # as after Fit: zoom 1, no pan
            for _ in range(4):
                px = base
                sx, sy, _z, k = self._project_many(self.disp_pos, world_c, cx, cy, px)
                r = ball * px * k
                over = max(float(np.max(np.abs(sx - cx) + r)) / max(1.0, 0.5 * w - 12.0),
                           float(np.max(np.abs(sy - cy) + r)) / max(1.0, 0.5 * (h - top) - 12.0))
                if over <= 1.0:
                    break
                base /= over * 1.02
        return float(max(base, 2.0)), tuple(float(x) for x in world_c)

    def _colors(self) -> dict:
        try:
            from ui import theme
            p = theme.palette()
            dark = theme.effective() == "dark"
        except Exception:
            p, dark = {}, False
        return {"bg": p.get("surface", "#FFFFFF"), "ink": p.get("ink", "#1B2430"), "muted": p.get("muted", "#5A6575"),
                "cell": "#8A96A8" if not dark else "#6B7A90", "dist": "#D97706", "angle": "#0284C7",
                "sel": "#F59E0B", "mark": "#A78BFA" if dark else "#6D28D9", "badge_bg": p.get("surface", "#FFFFFF"), "dark": dark,
                "cube": "#E8EEF7" if not dark else "#26324A", "cube_line": "#8A96A8"}

    def _build_scene(self, w: int, h: int, scale: float = 1.0, for_export: bool = False):
        """Everything to draw, back to front, in pixel units of a w×h view (×``scale``)."""
        col = self._colors()
        S = scale
        items: list[tuple] = []
        hud = not for_export
        _x0, _y0, _z0, span = self._bounding_center_and_radius()
        self._cam_d = self.PERSP_DIST * span
        if self._fit is None or self._fit[0] != (w, h):
            self._fit = ((w, h),) + self._compute_fit(w, h)
        _key, base, c0 = self._fit
        px_per_a = base * self.zoom * S
        top = self._hud_top if hud else 0.0        # room for the title lines
        cx, cy = (w * 0.50 + self.pan[0]) * S, ((h + top) * 0.50 + self.pan[1]) * S

        if hud:
            orient = (f"  |  {self._txt('hd_rot')}=({int(self.yaw_deg)}°, {int(self.pitch_deg)}°)  {self._txt('hd_zoom')}={shown(f"{self.zoom:.2f}")}x  |  "
                      f"{self._txt(self.projection)}") if self.flags.get("Orientation", True) else ""
            rep = "" if self.repeat == (1, 1, 1) else "  |  {}×{}×{}".format(*self.repeat)
            lim = ("  |  " + self._txt("too_many").format(n=MAX_DISPLAY_ATOMS)) if self._limited else ""
            label = self.spacegroup_label.replace("{atoms}", self._txt("hd_atoms").format(n=getattr(self, "_title_atoms", 0)))
            items.append(("head", 16, 14, f"{self.structure_name} ({label}){rep}{lim}{orient}", col["ink"]))
            items.append(("hint", self._txt("hint"), col["muted"]))

        # unit cell
        if self.flags.get("Cell", True) and len(self.cell_vecs) == 3:
            a, b, c = (np.array(v, dtype=float) for v in self.cell_vecs)
            corners = np.array([np.zeros(3), a, a + b, b, c, a + c, a + b + c, b + c])
            sx, sy, _z, _k = self._project_many(corners, c0, cx, cy, px_per_a)
            for i0, i1 in ((0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7)):
                items.append(("line", sx[i0], sy[i0], sx[i1], sy[i1], col["cell"], 1.3 * S, (5, 4), None))

        # atoms and bonds, back to front; the half bonds of an atom are drawn just before it
        n = len(self.disp_pos)
        hits: list[tuple[float, float, float, int]] = []
        sel = [i for i in self.selected_indices if i < n]
        if n:
            sx, sy, z, k = self._project_many(self.disp_pos, c0, cx, cy, px_per_a)
            styles = {s: element_style(s) for s in set(self.disp_symbols)}
            # depth cue: far atoms fade a little towards the background (in steps, so ball pictures are reused)
            zr = float(z.max() - z.min()) if n > 1 else 0.0
            fog = np.round((0.30 * (z.max() - z) / zr if zr > 1e-6 else np.zeros(n)) / 0.06) * 0.06
            bg_rgb = _rgb(col["bg"])
            ghost = self.disp_ghost if len(self.disp_ghost) == n else [False] * n
            ball_a = np.array([styles[s][1] for s in self.disp_symbols])                 # ball radius in Å
            ball_a = np.where(np.array(ghost, dtype=bool), 0.85 * ball_a, ball_a)     # image atoms a little smaller
            rad = ball_a * px_per_a * k
            rad = np.clip(rad, 2.5 * S, 90.0 * S)
            bond_w = float(np.clip(0.16 * px_per_a, 1.2 * S, 9.0 * S))
            tube = n <= 1500
            # Each bond is split where the two balls' visible parts are equal (not at the midpoint, so a small O next
            # to a large Ti still shows a grey half), and each half is depth-sorted with the balls on its own.
            segs: list[tuple[int, np.ndarray]] = []          # (atom, 3D split point)
            for a_, b_ in self.bonds:
                pa, pb = self.disp_pos[a_], self.disp_pos[b_]
                d = float(np.linalg.norm(pb - pa))
                if d < 1e-6:
                    continue
                gap = max(0.0, d - ball_a[a_] - ball_a[b_])
                t = (ball_a[a_] + 0.5 * gap) / d
                cut = pa + (pb - pa) * t
                segs += [(a_, cut), (b_, cut)]
            for a_, g in self.stubs:                         # half bonds (mode "stubs"): to the bond's middle
                segs.append((a_, 0.5 * (self.disp_pos[a_] + np.array(g))))
            if segs:
                cuts = np.array([c for _a, c in segs])
                mids = np.array([0.5 * (self.disp_pos[a_] + c) for a_, c in segs])
                csx, csy, _cz, _ck = self._project_many(cuts, c0, cx, cy, px_per_a)
                _mx, _my, mz, _mk = self._project_many(mids, c0, cx, cy, px_per_a)
            draw: list[tuple[float, int, int]] = [(float(z[i]), 1, i) for i in range(n)]       # (depth, kind, index)
            draw += [(float(mz[m_]), 0, m_) for m_ in range(len(segs))]
            draw.sort(key=lambda e: (e[0], e[1]))           # back to front; at equal depth the bond before its ball
            n0 = len(self.coords)
            moved = np.zeros((n, 3))                     # from an atom of the structure to the image that is drawn
            if self.vectors is not None or self.trails is not None:
                moved = self.disp_pos - np.array([self.coords[o][1:] for o in self.disp_origin], dtype=float)
            if self.trails is not None and len(self.trails) > 1 and self.trails.shape[1] == n0:
                tr = self.trails[:, self.disp_origin, :] + moved[None, :, :]
                tx, ty, _tz, _tk = self._project_many(tr.reshape(-1, 3), c0, cx, cy, px_per_a)
                tx, ty = tx.reshape(len(tr), n), ty.reshape(len(tr), n)
                for i in range(n):
                    if not ghost[i]:
                        items.append(("path", np.column_stack([tx[:, i], ty[:, i]]).ravel().tolist(), col["dist"], 1.6 * S))

            def _rgb_of(i):
                own = self.atom_rgb[self.disp_origin[i]] if self.atom_rgb is not None else styles[self.disp_symbols[i]][0]
                c_ = _mix(own, bg_rgb, float(fog[i]))
                return _mix(c_, bg_rgb, 0.60) if ghost[i] else c_

            labels = self.labels
            for _d, kind, idx in draw:
                if kind == 0:
                    a_, _c = segs[idx]
                    x0, y0, x1, y1 = float(sx[a_]), float(sy[a_]), float(csx[idx]), float(csy[idx])
                    L = math.hypot(x1 - x0, y1 - y0)
                    if L < 0.5:
                        continue
                    if float(mz[idx]) > float(z[a_]):        # the half comes towards the viewer: start at the ball's rim
                        f = min(0.98, float(rad[a_]) / L)
                        x0, y0 = x0 + (x1 - x0) * f, y0 + (y1 - y0) * f
                    rgb = _rgb_of(a_)
                    items.append(("line", x0, y0, x1, y1, _hex(_shade(rgb, 0.70)), bond_w, None, None))
                    if tube and bond_w >= 3 * S:
                        items.append(("line", x0, y0, x1, y1, _hex(_mix(rgb, (255, 255, 255), 0.30)), bond_w * 0.38, None, None))
                    continue
                i = idx
                rgb = _rgb_of(i)
                items.append(("sphere", float(sx[i]), float(sy[i]), float(rad[i]), rgb, i))
                if labels != "off" and not ghost[i] and rad[i] >= 9 * S:
                    txt = self.disp_symbols[i] + (str(self.disp_origin[i] + 1) if labels == "index" and i < len(self.disp_origin) else "")
                    lum = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
                    fs = float(np.clip(rad[i] * (0.62 if len(txt) <= 2 else 0.46), 6 * S, 18 * S))
                    items.append(("text", float(sx[i]), float(sy[i]), txt, "#111111" if lum > 150 else "#FFFFFF", fs, "center"))
                if self.marked and not ghost[i] and i < len(self.disp_origin) and self.disp_origin[i] in self.marked:
                    x_, y_, r_ = float(sx[i]), float(sy[i]), float(rad[i])
                    items.append(("ring", x_, y_, r_ + 1.5 * S, col["mark"], 2.4 * S))
                    for dx in (-1, 1):                       # a white line under the coloured one: seen on every ball
                        for colour, width in (("#FFFFFF", 4.4 * S), (col["mark"], 2.2 * S)):
                            items.append(("line", x_ - 0.55 * r_ * dx, y_ - 0.55 * r_, x_ + 0.55 * r_ * dx, y_ + 0.55 * r_, colour, width, None, None))
                if self.flags.get("Selection", True) and i in sel:
                    items.append(("ring", float(sx[i]), float(sy[i]), float(rad[i]) + 4 * S, col["sel"], 2.2 * S))
                    items.append(("text", float(sx[i]), float(sy[i] - rad[i] - 10 * S),
                                  f"{self.disp_symbols[i]}{self.disp_origin[i] + 1 if i < len(self.disp_origin) else i + 1}",
                                  col["ink"], 8 * S, "center"))
                hits.append((float(sx[i]), float(sy[i]), float(rad[i]) + 3.0, i))

            if self.vectors is not None and len(self.vectors) == n0:
                ends = self.disp_pos + np.asarray(self.vectors)[self.disp_origin]
                ex, ey, _ez, _ek = self._project_many(ends, c0, cx, cy, px_per_a)
                for i in range(n):
                    if not ghost[i] and math.hypot(ex[i] - sx[i], ey[i] - sy[i]) > 4 * S:
                        items.append(("line", float(sx[i]), float(sy[i]), float(ex[i]), float(ey[i]), col["ink"], 1.6 * S, None, "small"))

            # measurements on top of the atoms
            m = self.measurement()
            if self.flags.get("Distance", True) and "distance" in m:
                i, j = sel[0], sel[1]
                items.append(("line", sx[i], sy[i], sx[j], sy[j], col["dist"], 2.0 * S, (6, 4), None))
                mx, my = 0.5 * (sx[i] + sx[j]), 0.5 * (sy[i] + sy[j])
                bx, by = mx + 58 * S, my - 30 * S
                items.append(("line", mx, my, bx, by, col["dist"], 1.2 * S, None, None))
                items.append(("badge", bx, by, shown(f"d = {m['distance']:.2f} Å"), col["ink"], 9 * S, col["dist"], col["badge_bg"]))
            if self.flags.get("Angle", True) and "angle" in m:
                a_, b_, c_ = sel[0], sel[1], sel[2]
                for e in (a_, c_):
                    items.append(("line", sx[b_], sy[b_], sx[e], sy[e], col["angle"], 1.6 * S, (3, 3), None))
                bx, by = sx[b_] + 66 * S, sy[b_] + 40 * S
                items.append(("line", sx[b_], sy[b_], bx, by, col["angle"], 1.2 * S, None, None))
                items.append(("badge", bx, by, shown(f"∠ = {m['angle']:.1f}°"), col["ink"], 9 * S, col["angle"], col["badge_bg"]))

        # axis triad (bottom left): x red, y green, z blue
        if self.flags.get("Axes", True):
            ox, oy = 58.0 * S, h * S - 56.0 * S
            R = rotation(self.yaw_deg, self.pitch_deg)
            for lbl, vec, c_ in (("x", (1, 0, 0), "#DC2626"), ("y", (0, 1, 0), "#16A34A"), ("z", (0, 0, 1), "#2563EB")):
                v = R @ np.array(vec, dtype=float)
                ex, ey = ox + v[0] * 38 * S, oy - v[1] * 38 * S
                items.append(("line", ox, oy, ex, ey, c_, 2.6 * S, None, "last"))
                items.append(("text", ex + v[0] * 11 * S, ey - v[1] * 11 * S, lbl, c_, 10 * S, "center"))

        # view cube (top right): the faces you see; a click on one looks along that axis
        self._cube_center = None
        faces: list[tuple[list[tuple[float, float]], str]] = []
        if hud and self.flags.get("ViewCube", True):
            vc_x, vc_y, half = w - 66.0, 60.0, 21.0
            self._cube_center = (vc_x, vc_y)
            R = rotation(self.yaw_deg, self.pitch_deg)
            verts = np.array([[sx_, sy_, sz_] for sx_ in (-1, 1) for sy_ in (-1, 1) for sz_ in (-1, 1)], dtype=float)
            vv = verts @ R.T
            def vid(sx_, sy_, sz_):
                return ((sx_ > 0) << 2) | ((sy_ > 0) << 1) | (sz_ > 0)
            quads = []
            for axis, sign, name in ((0, 1, "+X"), (0, -1, "-X"), (1, 1, "+Y"), (1, -1, "-Y"), (2, 1, "+Z"), (2, -1, "-Z")):
                normal = np.zeros(3); normal[axis] = sign
                nz = (R @ normal)[2]
                if nz <= 0.05:
                    continue
                others = [ax for ax in range(3) if ax != axis]
                corners = []
                for s1, s2 in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                    c3 = [0, 0, 0]; c3[axis] = sign; c3[others[0]] = s1; c3[others[1]] = s2
                    p_ = vv[vid(*c3)]
                    corners.append((vc_x + p_[0] * half, vc_y - p_[1] * half))
                quads.append((nz, corners, name))
            for nz, corners, name in sorted(quads):
                shade = 0.80 + 0.20 * nz
                base = (232, 238, 247) if not col["dark"] else (38, 50, 74)
                items.append(("poly", corners, _hex(_shade(base, shade)), col["cube_line"]))
                fx = sum(p_[0] for p_ in corners) / 4
                fy = sum(p_[1] for p_ in corners) / 4
                if nz > 0.25:
                    items.append(("text", fx, fy, name.lstrip("+").replace("-", "−").lower(), col["ink"], 8, "center"))
                faces.append((corners, name))
        self._cube_faces = faces
        if hud:
            self._atom_hits = hits
        return items, col["bg"]

    # ------------------------------------------------------------------------------------------- drawing
    def _sprite(self, rgb, r: float):
        key = (rgb, round(r * 2) / 2)
        img = self._sprites.get(key)
        if img is None:
            if len(self._sprites) > 900:
                self._sprites.clear()
            img = ImageTk.PhotoImage(Image.fromarray(sphere_rgba(rgb, key[1])), master=self.canvas)
            self._sprites[key] = img
        return img

    def redraw(self) -> None:
        if not self.canvas.winfo_exists():
            return
        import time as _time
        t0 = _time.perf_counter()
        cv = self.canvas
        cv.delete("all")
        w = int(cv.winfo_width() or 0)
        h = int(cv.winfo_height() or 0)
        if w < 100 or h < 100:
            w, h = 820, 500
        items, bg = self._build_scene(w, h)
        if self.quiet:
            items = [it for it in items if it[0] not in ("head", "hint")]
        cv.configure(bg=bg)
        text_w = max(140, w - (150 if self.flags.get("ViewCube", True) else 32))
        head_bottom = 28
        use_sprites = HAS_PIL
        for it in items:
            kind = it[0]
            if kind == "line":
                _, x1, y1, x2, y2, c_, wd, dash, arrow = it
                kw = {"fill": c_, "width": wd, "capstyle": "round"}
                if dash:
                    kw["dash"] = dash
                if arrow:
                    kw["arrow"] = "last"
                    kw["arrowshape"] = (5, 6, 2) if arrow == "small" else (8, 9, 3)
                cv.create_line(x1, y1, x2, y2, **kw)
            elif kind == "path":
                cv.create_line(*it[1], fill=it[2], width=it[3], joinstyle="round", capstyle="round")
            elif kind == "sphere":
                _, x, y, r, rgb, _i = it
                if use_sprites:
                    try:
                        cv.create_image(x, y, image=self._sprite(rgb, r))
                        continue
                    except Exception:
                        use_sprites = False
                # without Pillow's Tk support: three ovals give a simple shading
                cv.create_oval(x - r, y - r, x + r, y + r, fill=_hex(_shade(rgb, 0.70)), outline=_hex(_shade(rgb, 0.45)))
                cv.create_oval(x - r * 0.85, y - r * 0.9, x + r * 0.6, y + r * 0.55, fill=_hex(rgb), outline="")
                cv.create_oval(x - r * 0.55, y - r * 0.6, x - r * 0.1, y - r * 0.15,
                               fill=_hex(_mix(rgb, (255, 255, 255), 0.6)), outline="")
            elif kind == "ring":
                _, x, y, r, c_, wd = it
                cv.create_oval(x - r, y - r, x + r, y + r, outline=c_, width=wd)
            elif kind == "text":
                _, x, y, txt, c_, size, _anchor = it
                cv.create_text(x, y, text=txt, fill=c_, font=("Segoe UI", int(size), "bold"))
            elif kind == "badge":
                _, x, y, txt, c_, size, outline, fill = it
                tid = cv.create_text(x, y, text=txt, fill=c_, font=("Segoe UI", int(size), "bold"))
                bb = cv.bbox(tid)
                if bb:
                    rid = cv.create_rectangle(bb[0] - 7, bb[1] - 3, bb[2] + 7, bb[3] + 3, fill=fill, outline=outline, width=1.4)
                    cv.tag_lower(rid, tid)
            elif kind == "poly":
                _, pts, fill, outline = it
                cv.create_polygon(*[c for p_ in pts for c in p_], fill=fill, outline=outline, width=1)
            elif kind == "head":
                _, x, y, txt, c_ = it
                hid = cv.create_text(x, y, anchor="nw", fill=c_, font=fnt("Segoe UI", 9, "bold"), width=text_w, text=txt)
                head_bottom = (cv.bbox(hid) or (0, 0, 0, 28))[3]
            elif kind == "hint":
                _, txt, c_ = it
                cv.create_text(16, head_bottom + 4, anchor="nw", fill=c_, font=fnt("Segoe UI", 8), width=text_w,
                               tags=("hint",), text=txt)
        self.last_redraw_s = _time.perf_counter() - t0
        # the hint wraps onto more lines on a narrow view: keep the structure below it (one more drawing when it changed)
        bb = cv.bbox("hint")
        hud_top = 16.0 if self.quiet else max(46.0, float((bb[3] if bb else head_bottom) + 8))
        if abs(hud_top - self._hud_top) > 4:
            self._hud_top = hud_top
            self._fit = None
            self.redraw()


def _inside(x: float, y: float, poly) -> bool:
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / ((y2 - y1) or 1e-12) + x1:
            inside = not inside
    return inside


def _rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _pil_font(size: int):
    for name in ("segoeuib.ttf", "DejaVuSans-Bold.ttf", "arialbd.ttf", "Arial Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    try:
        return ImageFont.load_default(size=size)
    except Exception:
        return ImageFont.load_default()


def _pil_line(draw, x1, y1, x2, y2, col, width, dash, arrow) -> None:
    w = max(1, int(round(width)))
    if dash:
        on, off = (d * max(1.0, width / 1.3) for d in dash)
        L = math.hypot(x2 - x1, y2 - y1)
        if L < 1e-6:
            return
        ux, uy = (x2 - x1) / L, (y2 - y1) / L
        t = 0.0
        while t < L:
            t2 = min(L, t + on)
            draw.line((x1 + ux * t, y1 + uy * t, x1 + ux * t2, y1 + uy * t2), fill=col, width=w)
            t = t2 + off
        return
    draw.line((x1, y1, x2, y2), fill=col, width=w)
    if w >= 3:            # round caps
        r = w / 2
        for x, y in ((x1, y1), (x2, y2)):
            draw.ellipse((x - r, y - r, x + r, y + r), fill=col)
    if arrow:
        L = math.hypot(x2 - x1, y2 - y1) or 1.0
        ux, uy = (x2 - x1) / L, (y2 - y1) / L
        s = 3.0 * w + 4
        draw.polygon([(x2 + ux * 2, y2 + uy * 2), (x2 - ux * s - uy * s * 0.45, y2 - uy * s + ux * s * 0.45),
                      (x2 - ux * s + uy * s * 0.45, y2 - uy * s - ux * s * 0.45)], fill=col)
