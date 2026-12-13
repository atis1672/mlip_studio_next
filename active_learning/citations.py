"""Literature references of the models used in a project, for the methods text.

Every entry below was checked against the paper's own page (arXiv, the journal or the publisher's repository) on
13 December 2026. A model family without a checked reference has no entry here and adds nothing to the text:
nothing is written from memory. Dataset papers (MPtrj, OMat24, ...) are not included.
"""
from __future__ import annotations

_V3 = "Rhodes, B. et al. Orb-v3: atomistic simulation at scale. arXiv:2504.06231 (2025)."
_V12 = "Neumann, M. et al. Orb: A Fast, Scalable Neural Network Potential. arXiv:2410.22570 (2024)."

FAMILY_REFS: dict[str, list[str]] = {
    "MACE_MP": ["Batatia, I. et al. A foundation model for atomistic materials chemistry. arXiv:2401.00096."],
    "MACE_OFF23": ["Kovacs, D. P. et al. MACE-OFF: Short-Range Transferable Machine Learning Force Fields for Organic Molecules. J. Am. Chem. Soc. 147, 17598-17611 (2025). doi:10.1021/jacs.4c07099"],
    "MACE_POLAR": ["Batatia, I. et al. MACE-POLAR-1: A Polarisable Electrostatic Foundation Model for Molecular Chemistry. arXiv:2602.19411 (2026)."],
    "SevenNet": ["Park, Y., Kim, J., Hwang, S. & Han, S. Scalable Parallel Algorithm for Graph Neural Network Interatomic Potentials in Molecular Dynamics Simulations. J. Chem. Theory Comput. 20, 4857-4868 (2024). doi:10.1021/acs.jctc.4c00190"],
    "MatterSim": ["MatterSim: A Deep Learning Atomistic Model Across Elements, Temperatures and Pressures. arXiv:2405.04967 (2024)."],
    "CHGNet": ["Deng, B. et al. CHGNet as a pretrained universal neural network potential for charge-informed atomistic modelling. Nat. Mach. Intell. (2023). doi:10.1038/s42256-023-00716-3"],
}


def refs_for_member(member: dict) -> list[str]:
    fam = str(member.get("family", ""))
    if fam in ("ORB", "ORB_v2"):
        return [_V3 if "-v3-" in str(member.get("variant", "")) or "v3" in str(member.get("variant", "")) else _V12]
    return list(FAMILY_REFS.get(fam, []))


def model_references(members: list, foundation_used: bool = False) -> list[str]:
    """References for the model families in ``members`` (committee specs with ``family`` and ``variant``), without
    repeats and in first-use order. ``foundation_used``: a MACE foundation model was fine-tuned."""
    out: list[str] = []
    specs = list(members or [])
    if foundation_used:
        specs.append({"family": "MACE_MP"})
    for m in specs:
        for r in refs_for_member(m):
            if r not in out:
                out.append(r)
    return out
