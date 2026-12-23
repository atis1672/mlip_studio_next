"""Common to the optics tabs: an experiment that decides the form, wavelengths in nm, an animation that runs from 0 to 1."""
from __future__ import annotations

import numpy as np

from lab_common.page import Page


class OpticsPage(Page):
    """kinds: the experiments of the tab; form(kind) builds the fields below the list; compute() gives the results at once."""
    kinds: tuple = ()
    kind_label = "kind"
    seconds = 6.0                              # length of the animation at speed 1
    repeats = True

    def build(self):
        self.kind, self.u, self.playing, self.ready = self.kinds[0], 0.0, False, False
        self.make()

    def make(self):
        self.clear_form()
        w = self.field("kind", self.kind_label, self.kind, {k: self.t(f"k_{k}") for k in self.kinds})
        w.bind("<<ComboboxSelected>>", lambda _e: self.set_kind(self.get("kind")))
        self.form(self.kind)

    def set_kind(self, kind):
        if kind not in self.kinds:
            return
        self.app.stop(quiet=True)
        self.kind = kind
        self.make()
        self.reset()
        self.opened()

    def form(self, kind): ...

    def halt(self):
        self.running = self.playing = False

    def reset(self):
        self.ready, self.u = False, 0.0

    def opened(self):
        """Shows the example of the form at once, standing still."""
        self.app.guard(self.compute)
        self.app.view.draw()

    def changed(self):
        self.opened()

    def lam(self, name="lam", lo=200, hi=12000) -> float:
        """Wavelength of a field in micrometres."""
        return self.num(name, name, lo, hi) / 1000

    def compute(self): ...

    def start(self):
        self.u = 0.0
        self.compute()
        self.playing = self.running = True
        self.app.say(self.t("running"))

    def tick(self, dt):
        if not self.playing or not self.ready:
            return
        self.u += dt * self.app.speed / self.seconds
        if self.u >= 1:
            if self.repeats:
                self.u %= 1.0
            else:
                self.u, self.playing = 1.0, False
                self.app.say(self.t("done"))
        self.show()
        self.app.view.draw()

    def show(self): ...

    def replay(self):
        if self.ready:
            self.u, self.playing = 0.0, True

    def seek(self, u):
        if self.ready:
            self.u, self.playing = float(u), False
            self.show()
            self.app.view.draw()

    def progress(self):
        return self.u if self.ready else None

    def apply(self, act, val):
        if act == "kind" and val in self.kinds:
            if val != self.kind:
                self.set_kind(val)
            return True
        if act in self.vars and act != "kind":
            if act in self.maps and val not in self.maps[act]:
                return False
            self.put(act, val)
            return True
        return False


def tube(x, r, k: int = 48, turn: float = 0.0) -> list:
    """Points of rings around the x axis: x and radius of each ring."""
    f = np.linspace(0, 2 * np.pi, k, endpoint=False) + turn
    return [np.column_stack([np.full(k, a), b * np.cos(f), b * np.sin(f)]) for a, b in zip(x, r)]


def disc(x: float, r: float, k: int = 40) -> np.ndarray:
    return tube([x], [r], k)[0]


def box(x0, x1, y, z) -> list:
    """Six faces of a box, half widths y and z."""
    c = [(-y, -z), (y, -z), (y, z), (-y, z)]
    a, b = [np.array([(x, *p) for p in c], float) for x in (x0, x1)]
    return [a, b] + [np.array([a[i], b[i], b[(i + 1) % 4], a[(i + 1) % 4]]) for i in range(4)]


def shade(img: np.ndarray, colour, gamma: float = 0.5, top: float | None = None):
    """A picture (PIL) of an intensity map in one colour; gamma < 1 lifts the weak parts; top: the intensity drawn brightest."""
    from PIL import Image
    v = np.clip(img / max(float(img.max()) if top is None else top, 1e-300), 0, 1) ** gamma
    c = np.array(colour, float)
    out = np.where(v[..., None] < 0.75, v[..., None] / 0.75 * c, c + (v[..., None] - 0.75) / 0.25 * (255 - c) * 0.8)
    return Image.fromarray(out.astype(np.uint8))
