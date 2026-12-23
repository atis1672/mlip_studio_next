"""Quick checks that the built program can run (used by --selftest and --guitest): the physics against published numbers, and
every tab of the window for a moment."""
from __future__ import annotations

import time

import numpy as np


def run_physics_check(log=print) -> None:
    from optics_lab import beams, diffraction, laser, materials, nonlinear, photonics, polarization, thinfilm
    f = diffraction.propagate(diffraction.opening("circle", 1e-3), 633e-9, 0.8)
    q = laser.Laser(pump=0.5).q_switch(3e-4)
    lam = np.array([0.55])
    rows = [
        ("index of BK7 at 587.6 nm (1.5168)", float(materials.index("BK7", 0.5875618)), 1.5168, 1e-4),
        ("GVD of fused silica at 800 nm, fs2/mm (36.2)", materials.gvd("SiO2", 0.8), 36.2, 0.1),
        ("Rayleigh length of a 1 mm He-Ne beam, m", beams.rayleigh(1e-3, 632.8e-9), 4.9646, 1e-3),
        ("KD*P half-wave voltage at 1064 nm, kV", polarization.half_wave_voltage("KD*P", 1.064) / 1000, 6.39, 0.02),
        ("intensity on the axis behind a round hole", float(f.intensity[256, 256]), 4 * np.sin(np.pi * 0.25e-6 / (633e-9 * 0.8) / 2) ** 2, 0.02),
        ("reflection of MgF2 on BK7, %", 100 * float(thinfilm.spectrum("air", thinfilm.parse_stack("MgF2 q", 0.55), "BK7", lam)["R"][0]), 1.26, 0.02),
        ("photons of a giant pulse against the used inversion", q["inside"] / laser.Laser(pump=0.5).inversion_threshold() / (q["x0"] - q["xf"]), 1.0, 1e-4),
        ("KDP type I at 1064 nm, degrees (41.2)", float(np.degrees(nonlinear.cut("KDP", 1.064)[0])), 41.2, 0.1),
        ("KTP type II at 1064 nm, degrees (23.5)", float(np.degrees(nonlinear.cut("KTP", 1.064, 2)[1])), 23.5, 0.2),
        ("mode field diameter of SMF-28 at 1550 nm, um (10.4 +- 0.5)", 1e6 * photonics.Fiber().mode_field_diameter(1.55e-6), 10.4, 0.5),
        ("photonic crystal of rods: lower edge of the TM gap (0.2751)", photonics.gaps(photonics.Crystal().bands("TM"))[0][1], 0.2751, 0.001),
    ]
    for name, got, want, tol in rows:
        log(f"{'ok' if abs(got - want) <= tol else 'WRONG'}: {name}: {got:.6g} (expected {want:g})")
        if abs(got - want) > tol:
            raise RuntimeError(name)


def run_window_check(log=print) -> None:
    import tkinter as tk

    from optics_lab.gui import App
    root = tk.Tk()
    errors = []
    root.report_callback_exception = lambda *e: errors.append(e[1])
    app = App(root)
    for s in ("mercek başlat", "resonator start", "Pockels 3 kV başlat", "double slit start", "ince film başlat", "Q switch start", "mod kilitleme başlat", "KTP start", "fiber başlat", "photonic crystal start"):
        if not app.command(s):
            raise RuntimeError(f"not understood: {s}")
        end = time.time() + 20
        while time.time() < end and not (app.page.ready and app.worker is None) and not (app.failed or errors):
            root.update()
            time.sleep(0.01)
        end = time.time() + 0.6
        while time.time() < end:
            root.update()
            time.sleep(0.01)
        if app.failed or errors or not app.page.ready:
            raise RuntimeError(f"{s}: {app.failed or (errors and repr(errors[0])) or app.status.cget('text')}")
        log(f"ok: {s} -> {app.page.key}, {app.page.kind}")
    app.close()
