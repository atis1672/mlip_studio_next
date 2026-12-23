"""Common to the optics tabs: a page of experiments (lab_common.kinds) with wavelengths in nm."""
from __future__ import annotations

from lab_common.kinds import KindPage, box, disc, shade, tube  # noqa: F401  (used by the tabs)


class OpticsPage(KindPage):
    def lam(self, name="lam", lo=200, hi=12000) -> float:
        """Wavelength of a field in micrometres."""
        return self.num(name, name, lo, hi) / 1000
