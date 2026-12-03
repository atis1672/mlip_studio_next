# MLIP Studio Next ? Materials AI Workbench

`mlip_studio_next` (v1.1) is a desktop simulation and visualization workbench for computational materials science and Machine Learning Interatomic Potentials (MLIPs) such as MACE, SevenNet, ORB, and MatterSim.

## Key Features
- **Structure & Optimization:** Load and inspect `.cif` crystal structures, run geometry relaxation, and track energy/force convergence (`eV`, `fmax`).
- **Thermodynamics & Dynamics:** Equation of State (EOS), Molecular Dynamics (MD), Radial Distribution Function ($g(r)$), and Mean Squared Displacement ($MSD(t)$).
- **Themes & Workspace UI:** Supports `Dark Mode`, `System`, and `Light / A??k Mod` with high-contrast inspector, notebook, and simulation views across Windows, Linux, and macOS.
- **AI & Privacy Safeguards:** Supports local `Ollama` models alongside `Gemini (Google AI)`, `OpenAI / Compatible`, and `Anthropic (Claude)` with `x-goog-api-key` header usage, secret redaction, and local path sanitization in research context.

## Environment Variables (Optional)
- `MLIP_STUDIO_ROOT`: Override project root path.
- `MLIP_SAMPLE_CIF`: Path to a sample `.cif` file.
- `MLIP_MACE_PYTHON`, `MLIP_ORB_PYTHON`, `MLIP_SEVENN_PYTHON`, `MLIP_MATTERSIM_PYTHON`: Optional paths to isolated Python executables for each MLIP environment.

## License & Citation
- Licensed under the **MIT License** (`LICENSE`).
- Academic citation metadata is available in `CITATION.cff`.
