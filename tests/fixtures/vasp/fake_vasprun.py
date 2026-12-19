"""Synthetic vasprun.xml files for the tests (licence-free: written here, numbers invented or from a toy potential).

``vasprun(...)`` returns the text of a single-point vasprun.xml that ASE's reader accepts; ``finished=False`` cuts the
closing tag (a run that stopped), ``n_scsteps >= nelm`` makes an unconverged electronic loop.
``python fake_vasprun.py OUT`` writes vasprun_si2.xml, the committed example."""
import sys
import numpy as np
def vasprun(symbols, cell, frac, energy_free, energy0, forces, stress_kbar, encut=520.0, gga="PE", ispin=1, prec="accurate",
            nelm=60, n_scsteps=12, titels=None, kpts=(4, 4, 4), finished=True):
    sp = []
    for s in symbols:
        if s not in sp: sp.append(s)
    counts = [symbols.count(s) for s in sp]
    titels = titels or {s: f"PAW_PBE {s} 05Jan2001" for s in sp}
    L = []
    L.append('<?xml version="1.0" encoding="ISO-8859-1"?>\n<modeling>')
    L.append(' <generator>\n  <i name="program" type="string">vasp </i>\n  <i name="version" type="string">6.4.2 </i>\n </generator>')
    L.append(f' <incar>\n  <i type="string" name="PREC">{prec}</i>\n  <i name="ENCUT">  {encut:.8f}</i>\n  <i type="string" name="GGA">{gga}</i>\n  <i type="int" name="ISPIN">     {ispin}</i>\n  <i type="int" name="NELM">    {nelm}</i>\n  <i type="int" name="NSW">     0</i>\n </incar>')
    L.append(f' <kpoints>\n  <generation param="Monkhorst-Pack">\n   <v type="int" name="divisions">       {kpts[0]}        {kpts[1]}        {kpts[2]} </v>\n  </generation>\n  <varray name="kpointlist" >\n   <v>       0.00000000       0.00000000       0.00000000 </v>\n  </varray>\n  <varray name="weights" >\n   <v>       1.00000000 </v>\n  </varray>\n </kpoints>')
    L.append(f' <parameters>\n  <separator name="electronic" >\n   <i type="string" name="PREC">{prec}</i>\n   <i name="ENCUT">  {encut:.8f}</i>\n   <i type="int" name="ISPIN">     {ispin}</i>\n   <separator name="electronic convergence" >\n    <i type="int" name="NELM">    {nelm}</i>\n   </separator>\n  </separator>\n  <separator name="electronic exchange-correlation" >\n   <i type="string" name="GGA">{gga}</i>\n  </separator>\n </parameters>')
    L.append(f' <atominfo>\n  <atoms>       {len(symbols)} </atoms>\n  <types>        {len(sp)} </types>\n  <array name="atoms" >\n   <dimension dim="1">ion</dimension>\n   <field type="string">element</field>\n   <field type="int">atomtype</field>\n   <set>')
    for s in symbols:
        L.append(f'    <rc><c>{s:2s}</c><c>   {sp.index(s) + 1}</c></rc>')
    L.append('   </set>\n  </array>\n  <array name="atomtypes" >\n   <dimension dim="1">type</dimension>\n   <field type="int">atomspertype</field>\n   <field type="string">element</field>\n   <field>mass</field>\n   <field>valence</field>\n   <field type="string">pseudopotential</field>\n   <set>')
    for s, c in zip(sp, counts):
        L.append(f'    <rc><c>   {c}</c><c>{s:2s}</c><c>     28.08500000</c><c>      4.00000000</c><c>  {titels[s]}                    </c></rc>')
    L.append('   </set>\n  </array>\n </atominfo>')
    def structure(name):
        out = [f' <structure name="{name}" >' if name else ' <structure>', '  <crystal>', '   <varray name="basis" >']
        out += [f'    <v> {v[0]:16.8f} {v[1]:16.8f} {v[2]:16.8f} </v>' for v in cell]
        out += ['   </varray>', f'   <i name="volume">    {abs(np.linalg.det(cell)):.8f} </i>', '  </crystal>', '  <varray name="positions" >']
        out += [f'   <v> {p[0]:16.8f} {p[1]:16.8f} {p[2]:16.8f} </v>' for p in frac]
        out += ['  </varray>', ' </structure>']
        return "\n".join(out)
    L.append(structure("initialpos"))
    L.append(' <calculation>')
    for k in range(n_scsteps):
        L.append(f'  <scstep>\n   <energy>\n    <i name="e_fr_energy"> {energy_free + 0.1 / (k + 1):16.8f} </i>\n    <i name="e_wo_entrp"> {energy0:16.8f} </i>\n    <i name="e_0_energy"> {energy0 + 0.1 / (k + 1):16.8f} </i>\n   </energy>\n  </scstep>')
    L.append(structure(""))
    L.append('  <varray name="forces" >')
    L += [f'   <v> {f[0]:16.8f} {f[1]:16.8f} {f[2]:16.8f} </v>' for f in forces]
    L.append('  </varray>\n  <varray name="stress" >')
    L += [f'   <v> {r[0]:16.8f} {r[1]:16.8f} {r[2]:16.8f} </v>' for r in stress_kbar]
    L.append(f'  </varray>\n  <energy>\n   <i name="e_fr_energy"> {energy_free:16.8f} </i>\n   <i name="e_wo_entrp"> {energy0:16.8f} </i>\n   <i name="e_0_energy"> {energy0:16.8f} </i>\n  </energy>\n </calculation>')
    L.append(structure("finalpos"))
    if finished:
        L.append('</modeling>')
    return "\n".join(L) + "\n"

if __name__ == "__main__":
    cell = np.array([[0.0, 2.715, 2.715], [2.715, 0.0, 2.715], [2.715, 2.715, 0.0]])
    frac = np.array([[0.0, 0.0, 0.0], [0.26, 0.24, 0.25]])
    open(sys.argv[1], "w").write(vasprun(["Si", "Si"], cell, frac, -10.81234567, -10.81200000,
                                         [[0.12, -0.05, 0.01], [-0.12, 0.05, -0.01]], [[5.1, 0.2, 0.0], [0.2, 4.9, 0.1], [0.0, 0.1, 5.0]]))
