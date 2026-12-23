"""Layered films: reflection, transmission and absorption (also of each layer) for any angle, both polarisations and absorbing
or metallic layers. The recursion runs from the substrate upwards and holds growing exponentials nowhere, so thick absorbing layers
do no harm."""
from __future__ import annotations

import re

import numpy as np

from optics_lab import materials as M


def _cosines(n, n0, sin0):
    c = np.sqrt(1 - (n0 * sin0 / n) ** 2 + 0j)
    k = n * c
    return np.where((k.imag < -1e-14) | ((abs(k.imag) <= 1e-14) & (k.real < 0)), -c, c)


def solve(n, d_um, lam_um, angle: float = 0.0, pol: str = "s") -> dict:
    """n: indices of the front medium, the layers and the substrate (list of arrays over lam_um); d_um: thicknesses of the layers.
    Returns r, t (amplitudes), R, T, A (powers) and layers (absorbed part in each layer)."""
    lam = np.atleast_1d(np.asarray(lam_um, float))
    n = [np.broadcast_to(np.asarray(v, complex), lam.shape) for v in n]
    if abs(n[0].imag).max() > 0:
        raise ValueError("the front medium must be transparent")
    s0 = np.sin(angle)
    c = [_cosines(v, n[0], s0) for v in n]
    k = len(d_um)
    ph = [np.exp(2j * np.pi * n[i + 1] * c[i + 1] * d_um[i] / lam) for i in range(k)]      # |ph| <= 1
    a = [n[i] * c[i] if pol == "s" else c[i] / n[i] for i in range(k + 2)]                  # s: for E; p: for H (turned into E at the end)
    r = [(a[i] - a[i + 1]) / (a[i] + a[i + 1]) for i in range(k + 1)]
    t = [2 * a[i] / (a[i] + a[i + 1]) for i in range(k + 1)]
    g = [None] * k + [r[k]]                                                                  # reflection seen from above each surface
    den = [None] * k + [np.ones_like(lam)]
    for i in range(k - 1, -1, -1):
        b = g[i + 1] * ph[i] ** 2
        den[i] = 1 + r[i] * b
        g[i] = (r[i] + b) / den[i]
    amp, flux, base = np.ones_like(lam, complex), [], a[0].real
    for i in range(k):
        amp = amp * t[i] / den[i]                                                            # wave going down, top of layer i + 1
        b = g[i + 1] * ph[i] ** 2
        flux.append(abs(amp) ** 2 * np.real(a[i + 1] * np.conj(1 + b) * (1 - b)) / base)
        amp = amp * ph[i]
    amp = amp * t[k]
    out = abs(amp) ** 2 * a[k + 1].real / base
    flux.append(out)
    refl = abs(g[0]) ** 2
    te = amp if pol == "s" else amp * n[0] / n[-1]
    return {"r": g[0], "t": te, "R": refl, "T": out, "A": 1 - refl - out,
            "layers": np.array([flux[i] - flux[i + 1] for i in range(k)]).reshape(k, len(lam))}


def spectrum(front: str, layers, back: str, lam_um, angle: float = 0.0, pol: str = "u") -> dict:
    """The same for materials given by name; layers: (name, thickness in um). pol: s, p or u (unpolarised: the mean)."""
    lam = np.atleast_1d(np.asarray(lam_um, float))
    n = [M.complex_index(m, lam) for m in [front] + [q for q, _d in layers] + [back]]
    d = [w for _q, w in layers]
    if pol in "sp":
        return solve(n, d, lam, angle, pol)
    a, b = solve(n, d, lam, angle, "s"), solve(n, d, lam, angle, "p")
    return {k: (a[k] + b[k]) / 2 for k in ("R", "T", "A", "layers")}


def field(front: str, layers, back: str, lam_um: float, depth: int = 400) -> tuple[np.ndarray, np.ndarray]:
    """|E|^2 along the stack at normal incidence, in units of the incoming |E|^2: (z in um, from half a wavelength before it)."""
    lam = np.array([float(lam_um)])
    n = [complex(M.complex_index(m, lam)[0]) for m in [front] + [q for q, _d in layers] + [back]]
    d = [w for _q, w in layers]
    s = solve(n, d, lam)
    up, dn = 1.0 + 0j, complex(s["r"][0])
    total = sum(d)
    zs, es = [np.linspace(-lam_um / 2, 0, 60)], []
    k0 = 2 * np.pi / lam_um
    es.append(up * np.exp(1j * k0 * n[0] * zs[0]) + dn * np.exp(-1j * k0 * n[0] * zs[0]))
    z = 0.0
    for i in range(1, len(n)):                                                               # match E and H at each surface
        e, h = up + dn, n[i - 1] * (up - dn)
        up, dn = (e + h / n[i]) / 2, (e - h / n[i]) / 2
        w = d[i - 1] if i <= len(d) else lam_um / 2 / n[i].real
        x = np.linspace(0, w, max(8, int(depth * w / max(total, 1e-9))) if i <= len(d) else 60)
        if i > len(d):
            dn = 0.0
        zs.append(z + x)
        es.append(up * np.exp(1j * k0 * n[i] * x) + dn * np.exp(-1j * k0 * n[i] * x))
        up, dn, z = up * np.exp(1j * k0 * n[i] * w), dn * np.exp(-1j * k0 * n[i] * w), z + w
    return np.concatenate(zs), abs(np.concatenate(es)) ** 2


def parse_stack(text: str, lam0_um: float) -> list[tuple[str, float]]:
    """'(TiO2 q; SiO2 q)x8; TiO2 q': layers from the light's side, thickness in nm, or q (quarter wave at lam0) or h (half wave)."""
    s = text.replace("\n", ";").strip()
    while True:
        m = re.search(r"\(([^()]*)\)\s*[x*×^]?\s*(\d+)", s)
        if not m:
            break
        s = s[:m.start()] + ";".join([m[1]] * min(int(m[2]), 200)) + s[m.end():]
    out = []
    for part in s.split(";"):
        p = part.strip().replace(",", ".")
        if not p:
            continue
        m = re.fullmatch(r"(\S+)\s+([\d.]*)\s*(q|h|nm|um|µm|μm)?", p, re.I)
        if not m or not (m[2] or m[3] and m[3].lower() in "qh"):
            raise ValueError(part.strip())
        u = (m[3] or "nm").lower()
        v = float(m[2]) if m[2] else 1.0
        try:
            n = float(M.complex_index(m[1], np.array([lam0_um]))[0].real)
        except KeyError:
            raise ValueError(part.strip()) from None
        d = v * lam0_um / (4 * n) if u == "q" else v * lam0_um / (2 * n) if u == "h" else v if u != "nm" else v / 1000
        out.append((m[1], d))
    if len(out) > 400:
        raise ValueError("more than 400 layers")
    return out
