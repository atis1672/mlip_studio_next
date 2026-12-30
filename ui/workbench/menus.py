"""The menu bar of the Workbench (stage 75): nine menus by subject, none longer than about eight commands.

File, Edit, then the work in its order (Structure, Calculation, Analysis, Active Learning), then Tools, View and Help. The commands
that were in one long Tools menu are here under their subject; no command and no key was dropped (tests/test_menus.py compares).
"""
from __future__ import annotations

import tkinter as tk

SEP = None


def _fill(menu: tk.Menu, rows) -> tk.Menu:
    """rows: SEP, (label, command), (label, command, key) or (label, menu)."""
    for row in rows:
        if row is SEP:
            menu.add_separator()
        elif isinstance(row[1], tk.Menu):
            menu.add_cascade(label=row[0], menu=row[1])
        else:
            menu.add_command(label=row[0], command=row[1], **({"accelerator": row[2]} if len(row) > 2 else {}))
    return menu


def _sub(parent: tk.Menu, rows=()) -> tk.Menu:
    return _fill(tk.Menu(parent, tearoff=0), rows)


def build(app) -> tk.Menu:
    from ui import maximize, textsize, theme
    from ui.workbench import basics
    from ui.workbench.child_windows import ChildWindows
    from ui.workbench.main_edit import edit_menu
    from ui.workbench.shortcuts import ACCEL as K          # the keys as they are bound

    bar = tk.Menu(app.root)
    panel = lambda name: (lambda: getattr(app.compute_panel, name)())      # the panel is built after the menus
    key = lambda name: (lambda: getattr(app.shortcuts, name)())
    app.child_windows = ChildWindows(app)
    windows = app.child_windows

    # ---- File
    m_file = tk.Menu(bar, tearoff=0)
    app.print_format_var = tk.StringVar(master=app.root, value="PDF")
    m_report = _sub(m_file, [("Print Report...", app.generate_project_report_pdf, K["report"]), SEP])
    for f in ("PDF", "LaTeX", "Markdown", "JSON"):
        m_report.add_radiobutton(label=f, value=f, variable=app.print_format_var)
    _fill(m_file, [
        ("New Project", app.create_new_project, K["new"]),
        ("Open Project...", app.open_project),
        ("Recent Projects", basics.recent_menu(app, m_file, "projects")), SEP,
        ("Load Structure (CIF/XYZ/POSCAR)...", app.browse_structure, K["open"]),
        ("Recent Structures", basics.recent_menu(app, m_file, "structures")), SEP,
        ("Save", key("do_save"), K["save"]),
        ("Save Structure As...", key("do_saveas"), K["saveas"]),
        ("Save Notebook Note", app.save_notebook_note),
        ("Report", m_report), SEP,
        ("Exit", app._on_close, K["quit"])])

    m_edit = edit_menu(app, bar)

    # ---- the work, in its order
    m_structure = _sub(bar, [
        ("Find a Structure Online (COD)...", app.open_online), SEP,
        ("Crystal Builder...", app.open_crystal),
        ("Molecule Sketcher...", app.open_molecule),
        ("Slab and Defect Builder...", app.open_builder),
        ("Interface Builder...", app.open_interface),
        ("Fill the Pores with Molecules...", app.open_fill)])
    m_calc = _sub(bar, [
        ("Compute Setup...", panel("open_setup_window")),
        ("Run Job", key("do_run"), K["run"]),
        ("Stop Job...", key("do_stop"), K["stop"]), SEP,
        ("Batch Screening...", app.open_screening),
        ("Kinetic Monte Carlo (NEB barriers)...", app.open_kmc), SEP,
        ("Model Catalogue...", panel("open_catalog")),
        ("Model Weights (Offline Use)...", app.open_weights_window),
        ("Compatibility Table...", panel("open_matrix"))])
    m_analysis = _sub(bar, [
        ("Workflow Results...", app.open_last_workflow_results),
        ("MD / EOS / RDF / MSD Plots...", lambda: app.open_plots_window("EOS")),
        ("Structure and Trajectory Analysis...", app.open_analysis), SEP,
        ("Powder XRD...", app.open_xrd),
        ("Pore Analysis (MOF)...", app.open_pores),
        ("Competing Phases (Materials Project)...", app.open_mp_refs), SEP,
        ("Geometry Comparison Report...", app.open_geometry_compare),
        ("Compare Models with a Reference...", app.open_reference_compare)])
    m_al = tk.Menu(bar, tearoff=0)
    views = _sub(m_al, [(label, lambda k=k: windows.open_view(k)) for k, label in (
        ("pool", "Pool View"), ("models", "Models View"), ("uncertainty", "Uncertainty View"), ("selection", "Selection View"),
        ("dft", "DFT View"), ("finetune", "Fine-tune View"), ("report", "Report View"), ("log", "Log View"))])
    _fill(m_al, [
        ("Active Learning Studio", app.open_al_workspace),
        ("Active Learning in Its Own Window...", app.open_active_learning_program),
        ("Send Structures to Active Learning...", app.send_to_active_learning), SEP,
        ("Active Learning Views", views),
        ("Active Learning Cascade", app.open_al_cascade)])

    m_tools = _sub(bar, [
        ("Command Palette...", key("do_palette"), K["palette"]), SEP,
        ("Simulation & Workspace Settings...", app.open_simulation_settings_window),
        ("AI Settings...", app.open_ai_settings),
        ("Voice Commands...", app.open_voice_window),
        ("Claude Desktop Link...", app.open_claude_link), SEP,
        ("Copy Context to Clipboard", app.copy_inspector_to_clipboard),
        ("Sync to Obsidian / Markdown", app.sync_to_obsidian), SEP,
        ("Physics Laboratories: Physics Campus...", app.open_physics_campus)])

    # ---- View: the language first, how the program looks, its panels and windows
    m_view = tk.Menu(bar, tearoff=0)
    m_lang = tk.Menu(m_view, tearoff=0)              # the variable's trace applies the change (no command: it would run twice)
    for label, lang in (("Türkçe", "tr"), ("English", "en")):
        m_lang.add_radiobutton(label=label, variable=app.lang_var, value=lang)
    app._theme_choice = tk.StringVar(master=app.root, value=theme.get_mode())
    m_theme = tk.Menu(m_view, tearoff=0)
    for label, mode in (("Light", "light"), ("Dark", "dark"), ("Same as the System", "system")):
        m_theme.add_radiobutton(label=label, variable=app._theme_choice, value=mode, command=lambda m=mode: app.set_theme(m))
    size = lambda what: (lambda: textsize.change(app.root, what))
    m_size = _sub(m_view, [("Larger", size("larger"), "Ctrl++"), ("Smaller", size("smaller"), "Ctrl+-"), ("Normal Size", size("normal"), "Ctrl+0")])
    _fill(m_view, [("Dil / Language", m_lang), ("Theme", m_theme), ("Text Size", m_size)])
    app._full_var = tk.BooleanVar(master=app.root, value=False)
    m_view.add_checkbutton(label="Full Screen", variable=app._full_var, accelerator="F11", command=lambda: app._full_var.set(maximize.toggle(app.root.winfo_toplevel())))
    m_view.configure(postcommand=lambda: app._full_var.set(maximize.is_full(app.root.winfo_toplevel())))
    m_view.add_separator()
    app._panel_vars = {k: tk.BooleanVar(master=app.root, value=False) for k in ("left", "right", "jobs", "guide")}
    for k, label in (("left", "Project Explorer"), ("right", "Inspector"), ("jobs", "Jobs Table"), ("guide", "Guide")):
        m_view.add_checkbutton(label=label, variable=app._panel_vars[k], command=lambda k=k: app._panel_from_menu(k))
    m_arrange = _sub(m_view, [
        ("Cascade", lambda: windows.cascade()),
        ("Tile Horizontally", lambda: windows.tile("horizontal")),
        ("Tile Vertically", lambda: windows.tile("vertical")), SEP,
        ("Close All", lambda: windows.close_all())])
    _fill(m_view, [SEP, ("Arrange Windows", m_arrange), ("Live View...", app.open_live_view)])

    helps = lambda page: (lambda: app.open_help_window(page))
    m_help = tk.Menu(bar, tearoff=0)
    m_docs = _sub(m_help, [
        ("Physics & Mathematics Background...", helps("physics")), ("Installation Guide...", helps("install")),
        ("FAQ / Troubleshooting...", helps("faq")), ("Licences...", helps("licenses"))])
    _fill(m_help, [
        ("Workbench Help...", app.open_help_window, K["help"]),
        ("Keyboard Shortcuts...", key("do_list"), K["list"]),
        ("Documents", m_docs), SEP,
        ("Show Guide", app.show_guide),
        ("Path to a Paper...", app.open_paper_path), SEP,
        ("Check for Updates...", app.open_update_window),
        ("Report a Problem...", app.open_report_window),
        ("About MLIP Workbench", app._open_about_dialog)])

    for label, menu in (("File", m_file), ("Edit", m_edit), ("Structure", m_structure), ("Calculation", m_calc), ("Analysis", m_analysis),
                        ("Active Learning", m_al), ("Tools", m_tools), ("View", m_view), ("Help", m_help)):
        bar.add_cascade(label=label, menu=menu)
    return bar


def open_menu(app, master) -> tk.Menu:
    """Behind the small arrow beside Open: everything that opens."""
    from ui.workbench import basics
    m = tk.Menu(master, tearoff=0)
    return _fill(m, [("Load Structure (CIF/XYZ/POSCAR)...", app.browse_structure), ("Recent Structures", basics.recent_menu(app, m, "structures")), SEP,
                     ("Open Project...", app.open_project), ("Recent Projects", basics.recent_menu(app, m, "projects"))])


def commands(menu: tk.Menu, path: tuple = ()) -> list[tuple[tuple, str]]:
    """Every command under a menu: ((menu, submenu...), label)."""
    out = []
    end = menu.index("end")
    for i in range(0 if end is None else end + 1):
        kind = menu.type(i)
        if kind == "cascade":
            out += commands(menu.nametowidget(menu.entrycget(i, "menu")), (*path, str(menu.entrycget(i, "label"))))
        elif kind in ("command", "checkbutton", "radiobutton"):
            out.append((path, str(menu.entrycget(i, "label"))))
    return out
