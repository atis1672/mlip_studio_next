"""Drives the real window like a user would, without a person: opens the demo project, presses the step buttons one after the
other, fails on any error box or traceback, then narrows the window and checks that the long text lines wrap instead of being cut.

``launch_active_learning.py --guitest`` runs it inside the packaged Windows program (CI), ``tests/test_active_learning_gui.py``
runs it from source on Linux under xvfb. Needs tkinter and a display.
"""
from __future__ import annotations

import time


class GuiCheckError(RuntimeError):
    pass


def run_gui_check(log=print, narrow_width: int = 640, step_timeout: float = 180.0) -> dict:
    import tkinter as tk
    from tkinter import messagebox
    from active_learning.gui import App

    shown, errors = [], []
    saved = {n: getattr(messagebox, n) for n in ("showinfo", "showwarning", "showerror")}
    messagebox.showinfo = lambda *a, **k: shown.append(("info", a))
    messagebox.showwarning = lambda *a, **k: shown.append(("warning", a))
    messagebox.showerror = lambda *a, **k: (shown.append(("error", a)), errors.append(" | ".join(str(x) for x in a)))
    root = tk.Tk()
    try:
        app = App(root)
        app.open_folder = lambda: None              # do not open a file manager window on the test machine

        def pump(seconds=0.2):
            end = time.time() + seconds
            while time.time() < end:
                root.update(); time.sleep(0.02)

        def wait(step):
            t0 = time.time()
            while app.busy and time.time() - t0 < step_timeout:
                root.update(); time.sleep(0.05)
            pump()
            if app.busy:
                raise GuiCheckError(f"step '{step}' did not finish within {step_timeout:.0f} s")
            if errors:
                raise GuiCheckError(f"step '{step}' showed an error box: {errors[-1]}")

        def expect(key, after):
            got = app.session.next_action()["key"]
            if got != key and not (key == "finish_round" and got == "done"):   # target reached early: the round can still be closed
                raise GuiCheckError(f"after '{after}' the window should ask for '{key}', but it asks for '{got}'")
            log(f"ok: {after}")

        if app.session is not None:
            raise GuiCheckError("the window opened with a project already loaded")
        app.demo_project(); pump(0.5)
        if len(app.session.pool()) != 24:
            raise GuiCheckError(f"the demo project has {len(app.session.pool())} structures, expected 24")
        expect("run_committee", "demo project")
        n_pool = len(app.session.pool())
        for key, val in (("n", "1"), ("t", "100"), ("eq", "20"), ("prod", "60"), ("thin", "10"), ("step", "0.05")):
            app.mc_vars[key].set(val)
        app.run_mc(); wait("monte carlo"); expect("run_committee", "monte carlo")
        if len(app.session.pool()) <= n_pool or not app.mc_res.cget("text").strip():
            raise GuiCheckError("the Monte Carlo tab added no candidates or showed no result")
        app.run_committee(); wait("committee"); expect("select", "committee")
        app.nsel.set(5); app.do_select(); wait("selection"); expect("prepare", "selection")
        if not app.tree.get_children():
            raise GuiCheckError("the selection table is empty")
        app.nval.set(3); app.prepare(); wait("CASTEP inputs"); expect("run_castep", "CASTEP inputs")
        app.load_castep(); wait("CASTEP import"); expect("finetune", "CASTEP import")
        app.epochs.set(5); app.fine_tune(); wait("fine-tune"); expect("finish_round", "fine-tune")
        if not app.tune_lbl.cget("text").strip():
            raise GuiCheckError("the fine-tune result text is empty")
        app.finish_round(); pump()
        app.write_report(); pump()
        if not any(kind == "info" for kind, _ in shown):
            raise GuiCheckError("the report step did not report the written files")
        if errors:
            raise GuiCheckError("an error box was shown: " + errors[-1])
        log("ok: round closed, report written")

        # narrow window: the long lines must wrap inside the window, never run past its edge
        root.geometry(f"{narrow_width}x720"); pump(0.6)
        win_right = root.winfo_rootx() + root.winfo_width()
        offenders = []
        for tab, name in ((0, "pool_lbl"), (4, "tune_lbl"), (None, "state_lbl"), (None, "now_lbl")):
            if tab is not None:
                app.nb.select(app.tabs[tab]); pump(0.4)
            lbl = getattr(app, name)
            if not lbl.winfo_ismapped() or not str(lbl.cget("text")).strip():
                continue
            right = lbl.winfo_rootx() + lbl.winfo_width()
            if right > win_right + 4 or lbl.winfo_reqwidth() > root.winfo_width() + 4:
                offenders.append(f"{name}: right edge {right} > window edge {win_right}, wants {lbl.winfo_reqwidth()} px")
        if offenders:
            raise GuiCheckError("text is cut off in a narrow window: " + "; ".join(offenders))
        log(f"ok: long lines wrap at a window width of {root.winfo_width()} px")
        return {"steps": "demo round through the window", "width": root.winfo_width()}
    finally:
        for n, f in saved.items():
            setattr(messagebox, n, f)
        try:
            root.destroy()
        except Exception:
            pass
