"""Two small windows shared by the program windows: "New project" (asks only for a name) and "Open project" (a list).

They only ask and return what the user chose; the caller creates or opens the project. Texts come from the caller
(``texts``), so each window keeps its own language handling.

New project  texts: title, name, where ({p}), change, create, cancel, empty, exists ({n})
Open project texts: title, where ({p}), hint, open, other, cancel, none, notproj
"""
from __future__ import annotations

from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk


def _modal(root, title):
    win = tk.Toplevel(root)
    win.title(title)
    win.transient(root)
    win.resizable(False, False)
    frm = ttk.Frame(win, padding=12)
    frm.pack(fill="both", expand=True)
    return win, frm


def _show(root, win, focus=None):
    win.update_idletasks()
    try:
        win.geometry(f"+{root.winfo_rootx() + 60}+{root.winfo_rooty() + 60}")
    except tk.TclError:
        pass
    if focus is not None:
        focus.focus_set()
    try:
        win.grab_set()
    except tk.TclError:
        pass
    win.bind("<Escape>", lambda e: win.destroy())
    win.wait_window()


def ask_new_project(root, texts, parent_dir, folder_for):
    """Ask for a project name. ``folder_for(name)`` gives the folder name a name would get ('' = unusable).
    Returns ``(name, parent_dir)`` or None. Never accepts a name whose folder already exists."""
    state = {"parent": Path(parent_dir), "result": None}
    win, frm = _modal(root, texts["title"])
    ttk.Label(frm, text=texts["name"]).pack(anchor="w")
    name_var = tk.StringVar()
    ent = ttk.Entry(frm, textvariable=name_var, width=44)
    ent.pack(fill="x", pady=(2, 8))
    where = tk.StringVar()
    ttk.Label(frm, textvariable=where, wraplength=440, justify="left").pack(anchor="w")

    def show():
        where.set(texts["where"].format(p=state["parent"]))
    show()

    def change():
        start = state["parent"] if state["parent"].exists() else Path.home()
        d = filedialog.askdirectory(title=texts["change"], initialdir=str(start), parent=win)
        if d:
            state["parent"] = Path(d)
            show()

    def create():
        name = name_var.get().strip()
        folder = folder_for(name)
        if not folder:
            messagebox.showinfo(texts["title"], texts["empty"], parent=win)
            return
        if (state["parent"] / folder).exists():
            messagebox.showinfo(texts["title"], texts["exists"].format(n=folder), parent=win)
            return
        state["result"] = (name, state["parent"])
        win.destroy()

    row = ttk.Frame(frm)
    row.pack(fill="x", pady=(10, 0))
    ttk.Button(row, text=texts["change"], command=change).pack(side="left")
    ttk.Button(row, text=texts["cancel"], command=win.destroy).pack(side="right")
    ttk.Button(row, text=texts["create"], command=create).pack(side="right", padx=6)
    win.bind("<Return>", lambda e: create())
    _show(root, win, ent)
    return state["result"]


def ask_open_project(root, texts, parent_dir, items, resolve):
    """Show ``items`` (dicts with name, path, created) and return the chosen project folder or None.
    "Other folder…" lets the user pick any folder; ``resolve(folder)`` returns the project folder inside it or None."""
    parent_dir = Path(parent_dir)
    state = {"result": None}
    win, frm = _modal(root, texts["title"])
    ttk.Label(frm, text=texts["where"].format(p=parent_dir), wraplength=440, justify="left").pack(anchor="w")
    lb = None
    if items:
        ttk.Label(frm, text=texts["hint"]).pack(anchor="w", pady=(6, 2))
        lb = tk.Listbox(frm, height=min(12, max(4, len(items))), width=58, exportselection=False)
        for it in items:
            lb.insert("end", f"{it['name']}   ·   {str(it.get('created', ''))[:10]}")
        lb.selection_set(0)
        lb.pack(fill="x")
    else:
        ttk.Label(frm, text=texts["none"], wraplength=440, justify="left").pack(anchor="w", pady=12)

    def pick(path):
        state["result"] = Path(path)
        win.destroy()

    def go():
        sel = lb.curselection() if lb is not None else ()
        if sel:
            pick(items[sel[0]]["path"])

    def other():
        start = parent_dir if parent_dir.exists() else Path.home()
        d = filedialog.askdirectory(title=texts["other"], initialdir=str(start), parent=win)
        if not d:
            return
        found = resolve(d)
        if found is None:
            messagebox.showinfo(texts["title"], texts["notproj"], parent=win)
            return
        pick(found)

    row = ttk.Frame(frm)
    row.pack(fill="x", pady=(10, 0))
    ttk.Button(row, text=texts["other"], command=other).pack(side="left")
    ttk.Button(row, text=texts["cancel"], command=win.destroy).pack(side="right")
    if items:
        ttk.Button(row, text=texts["open"], command=go).pack(side="right", padx=6)
        lb.bind("<Double-Button-1>", lambda e: go())
        win.bind("<Return>", lambda e: go())
    _show(root, win, lb)
    return state["result"]
