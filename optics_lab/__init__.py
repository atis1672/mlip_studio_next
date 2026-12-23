"""Optics & Laser Lab: beams and resonators, polarisation and electro-optics, diffraction and interference, thin films, laser
dynamics, second harmonic generation, photonics (guides, rings, detectors, photonic crystals). For teaching and first design; no 3D Maxwell solver and no laser safety classification.

The physics modules need numpy and scipy only and no display. One convention everywhere (tests hold it):
    field ~ exp[i(k z - w t)];  absorbing medium n + i k with k >= 0;  Gaussian beam q = z - i zR, 1/q = 1/R + i lambda/(pi w^2);
    (1, i)/sqrt 2 turns counter-clockwise for an observer who looks at the source (left circular, positive helicity, S3 = +1).
SI units inside; wavelengths of material data in micrometres."""
