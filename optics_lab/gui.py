"""Optics & Laser Lab window: seven tabs on the window that the laboratories share (lab_common.shell)."""
from __future__ import annotations

from lab_common import shell
from optics_lab import commands
from optics_lab.materials import OutOfRange
from optics_lab.pages.beam import BeamPage
from optics_lab.pages.film import FilmPage
from optics_lab.pages.laser import LaserPage
from optics_lab.pages.photon import PhotonPage
from optics_lab.pages.polar import PolarPage
from optics_lab.pages.shg import ShgPage
from optics_lab.pages.waves import WavesPage
from optics_lab.texts import HELP, text


class App(shell.LabApp):
    NAME, FILES, HELP, commands = "Optics & Laser Lab", "optics_lab_", HELP, commands
    PAGES = {"beam": BeamPage, "polar": PolarPage, "waves": WavesPage, "film": FilmPage, "laser": LaserPage, "shg": ShgPage, "photon": PhotonPage}

    def text(self, key, **kw):
        return text(self.lang, key, **kw)

    def guard(self, fn, *a):
        def run():
            try:
                return fn(*a)
            except OutOfRange as exc:
                raise ValueError(self.t("out_range", m=exc.name, l=1000 * exc.lam, a=1000 * exc.lo, b=1000 * exc.hi)) from None
        return super().guard(run)

    def route(self, d):
        if "kind" in d:
            return commands.PAGE_OF[d["kind"]] if d["kind"] not in self.page.kinds else None
        if "medium" in d:
            return "laser"
        if "look" in d or "volts" in d and self.page.key != "polar":
            return "polar"
        return None


def main(page: str = "beam"):
    shell.run(App, page)
