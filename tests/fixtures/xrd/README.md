Test data for tests/test_xrd.py (plan stage 31).

- si_cuka_calc.json: pymatgen XRDCalculator pattern of diamond Si (a = 5.431 Å), Cu Kα, 10–100° 2θ, as written by
  services/calculators/xrd_tool.py. It lets the matching be tested where pymatgen is not installed.
The measured patterns used by the test are made up inside the test from known peak positions.
