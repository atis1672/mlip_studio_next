"""Quick checks that the built program can run (used by --selftest and --guitest): the physics against published numbers, and
every page of the window for a moment."""
from __future__ import annotations

import time

import numpy as np


def run_physics_check(log=print) -> None:
    from particle_lab import accelerator, crystal, events, light, nuclear, transport
    from particle_lab.matter import csda_range
    rows = [
        ("range of 150 MeV protons in water, cm (PSTAR 15.77)", csda_range(150, "p", "water"), 15.77, 0.05),
        ("nuclides in the table", len(nuclear.table()), 4428, 0),
        ("Q of t(d,n)4He, MeV", nuclear.reaction("t(d,n)4He").q, 17.589, 0.002),
        ("D-T reactivity at 10 keV, 1e-16 cm3/s", 1e16 * float(nuclear.reactivity("D-T", 10.0)), 1.136, 0.002),
        ("tune of the example ring", accelerator.Ring().tunes()[0], 5.1576, 0.001),
        ("dispersion of the example ring, m", accelerator.Ring().optics()["d_f"], 2.1991, 0.001),
        ("loss per turn of MAX IV, keV (published 360)", 1000 * light.Achromat().solve()["loss_mev"], 360, 18),
        ("gain length of the LCLS design, m", light.Fel(13.6, 3400.0, 1.2e-6, 1e-4, 25.0).gain, 4.3, 0.1),
    ]
    t, _ = transport.simulate(transport.PRESETS["bragg"], 30, np.random.default_rng(1))
    rows.append(("energy balance, MeV", t.balance(), 0.0, 1e-6))
    r = events.Run(events.PROCESSES["z_mumu"], seed=1)
    r.more(8000)
    rows.append(("Z mass from the fit, GeV", r.fit()["mass"], 91.19, 0.2))
    h = crystal.run_hit(crystal.Hit(size=4, energy_ev=5.0, time_fs=60))
    rows.append(("energy drift of a crystal hit, eV", h.drift_ev, 0.0, 0.2))
    for name, got, want, tol in rows:
        log(f"{'ok' if abs(got - want) <= tol else 'WRONG'}: {name}: {got:.6g} (expected {want:g})")
        if abs(got - want) > tol:
            raise RuntimeError(name)


def run_window_check(log=print) -> None:
    import tkinter as tk

    from particle_lab.gui import App
    root = tk.Tk()
    errors = []
    root.report_callback_exception = lambda *e: errors.append(e[1])
    app = App(root)
    for s in ("Th-232 zinciri başlat", "fusion start", "fisyon başlat", "Rutherford start", "shell model lead 208", "suya 100 MeV proton gönder", "Z bozonu başlat", "hızlandırıcı başlat", "ondülatör başlat", "MBA ring start", "FEL start", "plazma başlat",
              "crystal 5 eV run"):
        if not app.command(s):
            raise RuntimeError(f"not understood: {s}")
        end = time.time() + 1.2
        while time.time() < end:
            root.update()
            time.sleep(0.01)
        if app.failed or errors:
            raise RuntimeError(f"{s}: {app.failed or errors[0]!r}")
        log(f"ok: {s} -> {app.page.key}")
    app.close()
