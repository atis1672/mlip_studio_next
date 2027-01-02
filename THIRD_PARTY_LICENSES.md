# Third-party licences

MLIP Active Learning Studio itself is MIT-licensed. The source code does **not** contain any of the packages or model weights below; `Install.bat` / `install.sh` downloads them from their official sources, and model weights are downloaded by each library on first use. The Windows setup program contains the packages of the interface (Python, Tcl/Tk, NumPy, SciPy, Matplotlib with its dependencies, Pillow, ASE, spglib, RDKit, tkinterdnd2, certifi) but no model engine and no model weights; their licence texts are in the folder `_internal\licenses` of the installed program. Their own licences apply. Checked December 2026.

## Model checkpoints

| Checkpoint | Licence | Source |
|---|---|---|
| MACE-MP-0 (small/medium/large), MACE-MP-0b2, 0b3, MACE-MPA-0 | MIT | https://github.com/ACEsuit/mace-foundations |
| MACE-OMAT-0, MACE-MATPES-PBE-0, MACE-MATPES-r2SCAN-0, MACE-MH-0, MACE-MH-1 | Academic Software Licence (ASL) | https://github.com/ACEsuit/mace-foundations |
| MACE-OFF23 | ASL | https://github.com/ACEsuit/mace-off |
| MACE-POLAR-1, MACE-OMOL-0, MACE-MDP | ASL | https://github.com/ACEsuit/mace-foundations |
| MACE-ANICC | MIT (as the `mace-torch` package states) | https://github.com/ACEsuit/mace |
| SevenNet-0, SevenNet-MF-ompa and the other SevenNet checkpoints | MIT (distributed with the `sevenn` package) | https://github.com/MDIL-SNU/SevenNet |
| Orb-v3, Orb-v2 | Apache-2.0 | https://github.com/orbital-materials/orb-models |
| MatterSim-v1.0.0-1M / 5M | MIT | https://github.com/microsoft/mattersim |
| CHGNet 0.3.0, r2scan, 0.2.0 | BSD-3-Clause, LBNL Modified BSD (distributed with the `chgnet` package) | https://github.com/CederGroupHub/chgnet |

**ASL** (https://github.com/gabor1/ASL) permits *academic non-commercial use only*: research or other not-for-profit scholarly purposes undertaken at an educational, non-profit, charitable or governmental institution, not intended to lead to products for sale, the enhancement of a commercial product or service, or the performance of services for a fee. MLIP Active Learning Studio asks for explicit acceptance before the first use of an ASL checkpoint and stores the acceptance in `~/.mlip_studio/accepted_licenses.json`.

## Python packages (installed by `Install.bat`)

| Package | Licence |
|---|---|
| mace-torch | MIT |
| sevenn | MIT |
| orb-models | Apache-2.0 |
| mattersim | MIT |
| chgnet | BSD-3-Clause (LBNL Modified BSD) |
| pymatgen | MIT |
| torch-dftd | MIT |
| PyTorch | BSD-3-Clause |
| ASE | LGPL-2.1-or-later |
| spglib | BSD-3-Clause |
| phonopy, phono3py, phonors, symfc (thermal conductivity; the model environments only) | BSD-3-Clause |
| h5py, PyYAML (used by phonopy and phono3py) | BSD-3-Clause; MIT |
| RDKit (molecule sketcher; the interface environment only) | BSD-3-Clause |
| NumPy, SciPy | BSD-3-Clause |
| Matplotlib | Matplotlib licence (PSF-based) |
| e3nn | MIT |
| tkinterdnd2 (with the tkdnd library) | MIT (tkdnd: Tcl/Tk-style BSD-like licence) |
| vosk (voice commands, optional) | Apache-2.0 |
| sounddevice (with PortAudio) | MIT |
| faster-whisper, CTranslate2, ONNX Runtime | MIT |
| PyAV (av) | BSD-3-Clause; its wheels bundle FFmpeg libraries under the LGPL-2.1-or-later |
| tokenizers, huggingface_hub | Apache-2.0 |

Voice-command models are not bundled; the one chosen in Tools > Voice Commands is downloaded by the program:
Vosk small models (alphacephei.com, Apache-2.0) and Systran faster-whisper models (Hugging Face, MIT, converted
from OpenAI Whisper, MIT).

Full pinned dependency lists: `installer/requirements/*.txt`.

## System components (installed only if missing, with your approval)

| Component | Licence |
|---|---|
| Python 3.12 | Python Software Foundation License |
| Microsoft Visual C++ Redistributable | Microsoft Software License Terms (shown in its installer) |
| Microsoft C++ Build Tools (only for MatterSim) | Microsoft Software License Terms (shown in its installer) |

## Online AI services (optional)

The AI assistant can send your messages and a sanitized research context to Ollama (local, or Ollama's servers for `:cloud` models), Google Gemini, OpenAI-compatible endpoints or Anthropic, using your own API key. Each provider's terms and privacy policy apply.

MLIP Active Learning Studio does not bundle or redistribute model checkpoints. Models are fetched from their original owners' pages; anyone needing commercial use must obtain them there under the applicable licence (ASL checkpoints are academic non-commercial only).
