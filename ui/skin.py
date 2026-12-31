"""How buttons, boxes, tabs, tick boxes and scrollbars look in every window (stage 75).

ttk's "clam" theme draws square boxes with a bevel. Here the same widgets get pictures of their own, drawn in code: softly rounded
corners, one thin line, one height, the theme's colours. The pictures are made once per program and painted again when the theme
changes. Without Pillow the plain theme stays.

Styles: TButton (an ordinary button), Accent.TButton (the main act of a window, one per window; Run.TButton looks the same),
Tool.TButton and Tool.TMenubutton (a toolbar: no frame until the mouse is over it), Danger.TButton (stops or deletes).
"""
from __future__ import annotations

from tkinter import TclError, ttk

from ui import icons
from ui.icons import mix, scale

RADIUS = 4.0


def _box(size, fill, line, rad, corners=True, under=None):
    """A rounded box of size x size pixels; ``fill`` / ``line`` None: nothing drawn there. ``under``: a line along the lower edge."""
    from PIL import Image, ImageDraw
    k = 8
    img = Image.new("RGBA", (size * k, size * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if line:
        d.rounded_rectangle((0, 0, size * k - 1, size * k - 1), rad * k, fill=line)
        if fill:
            d.rounded_rectangle((k, k, size * k - 1 - k, size * k - 1 - k), max(0, rad - 1) * k, fill=fill)
    elif fill:
        d.rounded_rectangle((0, 0, size * k - 1, size * k - 1), rad * k, fill=fill)
    if under:
        col, h = under
        d.rectangle((0, (size - h) * k, size * k, size * k), fill=col)
    return img.resize((size, size), Image.LANCZOS)


def _tick(size, gap, kind, fill, line, sign):
    """A tick box or a round choice with ``gap`` empty pixels at its right."""
    from PIL import Image, ImageDraw
    k = 8
    img = Image.new("RGBA", ((size + gap) * k, size * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s, rad = size * k, (size * 0.22 if kind != "radio" else size / 2) * k
    d.rounded_rectangle((0, 0, s - 1, s - 1), rad, fill=line)
    d.rounded_rectangle((k, k, s - 1 - k, s - 1 - k), max(0, rad - k), fill=fill)
    if sign and kind == "check":
        w = round(s * 0.12)
        pts = [(s * 0.25, s * 0.52), (s * 0.43, s * 0.70), (s * 0.76, s * 0.32)]
        d.line(pts, fill=sign, width=w, joint="curve")
        for x, y in pts:
            d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=sign)
    elif sign and kind == "dash":
        d.rounded_rectangle((s * 0.26, s * 0.44, s * 0.74, s * 0.56), s * 0.06, fill=sign)
    elif sign:
        d.ellipse((s * 0.31, s * 0.31, s * 0.69, s * 0.69), fill=sign)
    return img.resize((size + gap, size), Image.LANCZOS)


def _bar(length, thick, pad, colour, upright):
    """The slider of a scrollbar: a round bar with ``pad`` empty pixels at its sides."""
    from PIL import Image, ImageDraw
    k, w = 8, thick + 2 * pad
    img = Image.new("RGBA", (w * k, length * k), (0, 0, 0, 0))
    if colour:
        ImageDraw.Draw(img).rounded_rectangle((pad * k, k, (pad + thick) * k - 1, (length - 1) * k - 1), thick * k / 2, fill=colour)
    img = img.resize((w, length), Image.LANCZOS)
    return img if upright else img.transpose(Image.ROTATE_90)


def _blank(w, h):
    from PIL import Image
    return Image.new("RGBA", (w, h), (0, 0, 0, 0))


def pictures(p: dict, s: float, dark: bool) -> dict:
    """Every picture of the skin for a palette and a scaling: {name: Pillow picture}. Needs no display."""
    n, rad = round(24 * s), RADIUS * s
    edge = mix(p["line"], p["ink"], 0.10 if dark else 0.08)      # the line of buttons and boxes, a little firmer than a divider
    off = mix(p["surface"], p["bg"], 0.6)
    press = mix(p["hover"], p["ink"], 0.07)
    tool_hot = mix(p["bg"], p["ink"], 0.07 if not dark else 0.10)
    tool_down = mix(p["bg"], p["ink"], 0.13 if not dark else 0.18)
    faint = mix(p["accent"], p["bg"], 0.55)
    b = lambda fill, line=None: _box(n, fill, line, rad)
    out = {
        "btn": b(p["surface"], edge), "btn_hot": b(p["hover"], mix(edge, p["ink"], 0.12)), "btn_down": b(press, mix(edge, p["ink"], 0.12)),
        "btn_focus": b(p["surface"], p["accent"]), "btn_off": b(off, p["line"]),
        "acc": b(p["accent"]), "acc_hot": b(p["accent_dk"]), "acc_down": b(mix(p["accent_dk"], "#000000", 0.12)),
        "acc_focus": _box(n, p["accent"], mix(p["accent"], p["ink"], 0.45), rad), "acc_off": b(off, p["line"]),
        "tool": _blank(n, n), "tool_hot": b(tool_hot), "tool_down": b(tool_down), "tool_focus": _ring(n, rad, p["accent"]),
        "tool_on": b(p["sel"], mix(p["sel"], p["accent"], 0.45)),
        "bad": b(p["surface"], mix(edge, p["err"], 0.55)), "bad_hot": b(mix(p["surface"], p["err"], 0.12), p["err"]),
        "field": b(p["field"], edge), "field_hot": b(p["field"], mix(edge, p["ink"], 0.22)), "field_focus": b(p["field"], p["accent"]),
        "field_off": b(p["bg"], p["line"]),
        "tab": _blank(n, n), "tab_hot": _box(n, tool_hot, None, 0), "tab_on": _box(n, p["surface"], None, 0, under=(p["accent"], max(2, round(2 * s)))),
    }
    c, gap = round(14 * s), round(6 * s)
    ring = mix(edge, p["ink"], 0.30)
    for kind in ("check", "radio"):
        out[kind] = _tick(c, gap, kind, p["field"], ring, None)
        out[kind + "_hot"] = _tick(c, gap, kind, p["field"], p["accent"], None)
        out[kind + "_on"] = _tick(c, gap, kind, p["accent"], p["accent"], "#FFFFFF")
        out[kind + "_off"] = _tick(c, gap, kind, p["bg"], p["line"], None)
        out[kind + "_off_on"] = _tick(c, gap, kind, faint, faint, p["bg"])
    out["check_mixed"] = _tick(c, gap, "dash", p["accent"], p["accent"], "#FFFFFF")
    a = round(11 * s)
    for name, icon in (("down", "down"), ("up", "up")):
        for state, col in (("", p["muted"]), ("_off", p["line"])):
            img = _blank(a + round(5 * s), a)
            img.paste(icons.draw(icon, a, col, width=2.6), (0, 0))
            out[name + state] = img
        small = round(8 * s)
        out["spin_" + name] = _spin(icons.draw(icon, small, p["muted"], width=3.2), small, round(5 * s), name == "up")
    t, pad, ln = max(5, round(6 * s)), max(2, round(3 * s)), round(24 * s)
    rest = mix(p["bg"], p["ink"], 0.24 if not dark else 0.26)
    for up in (True, False):
        k = "v" if up else "h"
        out[k + "bar"], out[k + "bar_hot"], out[k + "bar_off"] = (_bar(ln, t, pad, col, up) for col in (rest, mix(p["bg"], p["ink"], 0.42), None))
        out[k + "way"] = _blank(t + 2 * pad, ln) if up else _blank(ln, t + 2 * pad)
    return out


def _ring(n, rad, line):
    from PIL import Image, ImageDraw
    k = 8
    img = Image.new("RGBA", (n * k, n * k), (0, 0, 0, 0))
    ImageDraw.Draw(img).rounded_rectangle((k // 2, k // 2, n * k - 1 - k // 2, n * k - 1 - k // 2), rad * k, outline=line, width=k)
    return img.resize((n, n), Image.LANCZOS)


def _spin(sign, small, gap, up):
    img = _blank(small + 2 * gap, small + max(1, gap // 3))
    img.paste(sign, (gap, img.height - small if up else 0))
    return img


def _elements(st, P, s) -> None:
    e = max(2, round(RADIUS * s) + 1)
    new = lambda name, first, *rest, **kw: st.element_create(name, "image", P[first], *[(*(x.split()), P[y]) for x, y in rest], **kw)
    kw = dict(border=e, padding=1, sticky="nsew")
    new("Skin.button", "btn", ("disabled", "btn_off"), ("pressed", "btn_down"), ("active", "btn_hot"), ("focus", "btn_focus"), **kw)
    new("SkinAccent.button", "acc", ("disabled", "acc_off"), ("pressed", "acc_down"), ("active", "acc_hot"), ("focus", "acc_focus"), **kw)
    new("SkinTool.button", "tool", ("disabled", "tool"), ("pressed", "tool_down"), ("selected", "tool_on"), ("active", "tool_hot"), ("focus", "tool_focus"), **kw)
    new("SkinDanger.button", "bad", ("disabled", "btn_off"), ("active", "bad_hot"), **kw)
    new("Skin.field", "field", ("disabled", "field_off"), ("readonly focus", "field_focus"), ("focus", "field_focus"), ("active", "field_hot"), **kw)
    new("SkinEntry.field", "field", ("disabled", "field_off"), ("readonly", "field_off"), ("focus", "field_focus"), ("active", "field_hot"), **kw)
    new("Skin.tab", "tab", ("selected", "tab_on"), ("active", "tab_hot"), border=max(2, round(3 * s)), padding=0, sticky="nsew")
    for kind in ("check", "radio"):
        states = [("disabled selected", kind + "_off_on"), ("disabled", kind + "_off")]
        if kind == "check":
            states += [("alternate", "check_mixed")]
        states += [("selected", kind + "_on"), ("active", kind + "_hot")]
        new(f"Skin{kind}.indicator", kind, *states, sticky="")
    new("Skin.downarrow", "down", ("disabled", "down_off"), sticky="")
    new("SkinSpin.uparrow", "spin_up", sticky="")
    new("SkinSpin.downarrow", "spin_down", sticky="")
    for k in "vh":
        end = round(6 * s)
        new(f"Skin{k}.Scrollbar.thumb", k + "bar", ("disabled", k + "bar_off"), ("pressed", k + "bar_hot"), ("active", k + "bar_hot"),
            border=(0, end) if k == "v" else (end, 0), sticky="nsew")
        new(f"Skin{k}.Scrollbar.trough", k + "way", sticky="nsew")


def _layouts(st) -> None:
    def button(style, ground, extra=()):
        st.layout(style, [(ground, {"sticky": "nsew", "children": [("Button.padding", {"sticky": "nsew", "children": [
            *extra, ("Button.label", {"sticky": "nsew"})]})]})])
    button("TButton", "Skin.button")
    for style in ("Accent.TButton", "Run.TButton"):
        button(style, "SkinAccent.button")
    for style in ("Tool.TButton", "Sketch.Toolbutton", "Toolbutton"):
        button(style, "SkinTool.button")
    for style in ("Danger.TButton", "Stop.TButton"):
        button(style, "SkinDanger.button")
    arrow = (("Skin.downarrow", {"side": "right", "sticky": ""}),)
    button("TMenubutton", "Skin.button", arrow)
    button("Tool.TMenubutton", "SkinTool.button", arrow)
    st.layout("TEntry", [("SkinEntry.field", {"sticky": "nsew", "children": [("Entry.padding", {"sticky": "nsew", "children": [
        ("Entry.textarea", {"sticky": "nsew"})]})]})])
    st.layout("TCombobox", [("Skin.field", {"sticky": "nsew", "children": [("Skin.downarrow", {"side": "right", "sticky": ""}),
              ("Combobox.padding", {"expand": 1, "sticky": "nsew", "children": [("Combobox.textarea", {"sticky": "nsew"})]})]})])
    st.layout("TSpinbox", [("SkinEntry.field", {"side": "top", "sticky": "nsew", "children": [
        ("null", {"side": "right", "sticky": "", "children": [("SkinSpin.uparrow", {"side": "top", "sticky": "e"}),
                                                              ("SkinSpin.downarrow", {"side": "bottom", "sticky": "e"})]}),
        ("Spinbox.padding", {"sticky": "nsew", "children": [("Spinbox.textarea", {"sticky": "nsew"})]})]})])
    st.layout("TNotebook.Tab", [("Skin.tab", {"sticky": "nsew", "children": [("Notebook.padding", {"side": "top", "sticky": "nsew", "children": [
        ("Notebook.label", {"side": "top", "sticky": ""})]})]})])
    st.layout("Bare.TNotebook.Tab", [])                          # a notebook without its own row of tabs: a strip above it has their names
    st.layout("Tab.Toolbutton", [("Skin.tab", {"sticky": "nsew", "children": [("Button.padding", {"sticky": "nsew", "children": [("Button.label", {"sticky": "nsew"})]})]})])
    for name, kind in (("TCheckbutton", "check"), ("TRadiobutton", "radio")):
        pre = name[1:]
        st.layout(name, [(pre + ".padding", {"sticky": "nsew", "children": [(f"Skin{kind}.indicator", {"side": "left", "sticky": ""}),
                  (pre + ".label", {"side": "left", "sticky": "nsew"})]})])
    for k, way in (("v", "Vertical"), ("h", "Horizontal")):
        st.layout(way + ".TScrollbar", [(f"Skin{k}.Scrollbar.trough", {"sticky": "ns" if k == "v" else "ew", "children": [
            (f"Skin{k}.Scrollbar.thumb", {"expand": 1, "sticky": "nsew"})]})])


def apply(root, p: dict) -> bool:
    """Draw (or paint again) the pictures for the palette ``p`` and use them in every style. False: the plain theme stays."""
    from ui import theme
    try:
        from PIL import ImageTk
    except ImportError:                                        # pragma: no cover - comes with matplotlib
        return False
    r = root._root()
    s = scale(r)
    imgs = pictures(p, s, p["bg"].lower() == theme.DARK["bg"].lower())
    st = ttk.Style(r)
    P = r.__dict__.get("_mlip_skin")
    try:
        if P is None:
            P = {k: ImageTk.PhotoImage(v, master=r) for k, v in imgs.items()}
            r._mlip_skin = P                                   # kept with the program: Tk does not hold pictures itself
            _elements(st, P, s)
            install(r)
        else:
            for k, v in imgs.items():
                r.tk.call(str(P[k]), "blank")
                P[k].paste(v)
        _layouts(st)
        _numbers(st, p, s)
        r._mlip_card = p["surface"].lower()
        return True
    except TclError:                                           # an odd Tk: the plain theme stays
        return False


ON_CARD = "OnCard."


def _adopt(e) -> None:
    """The corners of a rounded widget show the ground behind it: on a white card that is the card's colour, not the window's."""
    w = e.widget
    try:
        m = w.master
        ground = str(m.cget("bg")) if not isinstance(m, ttk.Widget) else str(ttk.Style(w).lookup(str(m.cget("style")) or m.winfo_class(), "background"))
        root = w._root()
        card = root.__dict__.get("_mlip_card", "")
        style = str(w.cget("style")) or w.winfo_class()
        if w.winfo_class() == "TScrollbar":
            style = str(w.cget("style")) or str(w.cget("orient")).capitalize() + ".TScrollbar"
        on = style.startswith(ON_CARD)
        if ground.lower() == card and not on:
            w.configure(style=ON_CARD + style)
        elif ground.lower() != card and on:
            w.configure(style=style[len(ON_CARD):])
        if w.winfo_class() == "TButton":
            icons.by_text(w)
    except (TclError, AttributeError):
        pass


def _soft_text(e) -> None:
    """A text box or list of plain Tk: one thin line around it instead of a black or sunken frame, and air around its text."""
    from ui import theme
    w = e.widget
    try:
        if w.winfo_class() == "Text" and int(float(str(w.cget("padx")))) <= 2:
            w.configure(padx=6, pady=4)
        if str(w.cget("relief")) in ("solid", "sunken", "ridge", "groove") and int(float(str(w.cget("borderwidth")))) > 0:
            p = theme.palette()
            w.configure(relief="flat", borderwidth=0, highlightthickness=1, highlightbackground=p["line"], highlightcolor=p["accent"])
    except (TclError, AttributeError, ValueError):
        pass


def _headings(e) -> None:
    """The title of a table's column stands over the column's texts."""
    w = e.widget
    try:
        for c in ("#0", *w["columns"]):
            if str(w.heading(c, "anchor")) == "center":
                w.heading(c, anchor=str(w.column(c, "anchor")))
    except (TclError, AttributeError):
        pass


def install(root) -> None:
    for c in ("Text", "Listbox"):
        root.bind_class(c, "<Map>", _soft_text, add="+")
    root.bind_class("Treeview", "<Map>", _headings, add="+")
    for c in ("TButton", "TMenubutton", "TEntry", "TCombobox", "TSpinbox", "TCheckbutton", "TRadiobutton", "TScrollbar"):
        root.bind_class(c, "<Map>", _adopt, add="+")


def picture(w, name: str):
    """One picture of the skin (a tick box for a table or a tile), or None where there is no skin."""
    return (w._root().__dict__.get("_mlip_skin") or {}).get(name)


def row_mark(tree, on: bool) -> dict:
    """The tick box of a table's row, for ``insert`` and ``item``: an empty or a ticked one."""
    pic = picture(tree, "check_on" if on else "check")
    return {"image": pic} if pic is not None else {}


def _numbers(st, p, s) -> None:
    """One height and one spacing for everything that stands in a row."""
    px = lambda v: round(v * s)
    off = mix(p["ink"], p["bg"], 0.55)
    st.configure("TButton", padding=(px(12), px(5)), width=-8, anchor="center", foreground=p["ink"])
    for name in ("Accent.TButton", "Run.TButton"):
        st.configure(name, padding=(px(14), px(5)), width=-8, anchor="center", foreground="#FFFFFF", background=p["bg"])
    for name in ("Danger.TButton", "Stop.TButton"):
        st.configure(name, padding=(px(12), px(5)), anchor="center", foreground=p["err"])
    for name in ("TButton", "TMenubutton", "Tool.TMenubutton", "Toolbutton", "Danger.TButton", "Stop.TButton", "TEntry", "TCombobox", "TSpinbox"):
        st.configure(name, background=p["bg"])
    from ui.textsize import fnt
    from ui.theme import FONT
    st.configure("Fold.Tool.TButton", anchor="w", font=fnt(FONT, 9, "bold"), padding=(px(4), px(5)))      # a heading that opens and closes its part
    for name in ("TButton", "Accent.TButton", "Run.TButton", "Danger.TButton", "Stop.TButton", "Tool.TButton", "Row.TButton", "Fold.Tool.TButton", "TMenubutton", "Tool.TMenubutton",
                 "Toolbutton", "Sketch.Toolbutton", "TEntry", "TCombobox", "TSpinbox", "TCheckbutton", "TRadiobutton", "Vertical.TScrollbar",
                 "Horizontal.TScrollbar"):
        st.configure(ON_CARD + name, background=p["surface"])
        st.map(ON_CARD + name, background=[("active", p["surface"])])
    st.configure("Tool.TButton", padding=(px(7), px(5)), width="", anchor="center", foreground=p["ink"])
    st.configure("Tool.TMenubutton", padding=(px(7), px(5)), width="", foreground=p["ink"])
    st.configure("Arrow.Tool.TMenubutton", padding=(0, px(5)), width=0)                # only the arrow, close beside its button
    st.configure("TMenubutton", padding=(px(10), px(5)), foreground=p["ink"])
    for name in ("Toolbutton", "Sketch.Toolbutton"):
        st.configure(name, foreground=p["ink"], anchor="center")
    for name in ("TButton", "Accent.TButton", "Run.TButton", "Danger.TButton", "Stop.TButton", "Tool.TButton", "Tool.TMenubutton", "TMenubutton",
                 "Toolbutton", "Sketch.Toolbutton"):
        st.map(name, foreground=[("disabled", off)], background=[], relief=[], bordercolor=[])
    st.configure("TEntry", padding=(px(6), px(4)))
    st.configure("TCombobox", padding=(px(6), px(4), 0, px(4)))
    st.configure("TSpinbox", padding=(px(6), px(4), 0, px(4)))
    for name in ("TCheckbutton", "TRadiobutton"):
        st.configure(name, padding=(0, px(2)))
    st.configure("TScrollbar", background=p["bg"], troughcolor=p["bg"])
    st.map("TScrollbar", background=[])
    st.configure("TNotebook", borderwidth=1, tabmargins=(0, 0, 0, 0), bordercolor=p["line"], lightcolor=p["bg"], darkcolor=p["bg"])
    st.configure("TNotebook.Tab", padding=(px(12), px(6)), borderwidth=0, foreground=p["muted"])
    st.map("TNotebook.Tab", foreground=[("selected", p["ink"]), ("active", p["ink"])], expand=[], padding=[], background=[])
    st.configure("Tab.Toolbutton", padding=(px(9), px(5)), foreground=p["muted"], background=p["bg"], font=st.lookup("TNotebook.Tab", "font"))
    st.map("Tab.Toolbutton", foreground=[("selected", p["ink"]), ("active", p["ink"])], background=[])
    st.map(".", background=[("disabled", p["bg"])], foreground=[("disabled", off)])                      # clam paints a disabled text on grey
    st.configure("Treeview.Heading", relief="flat", borderwidth=0, padding=(px(6), px(4)), background=p["bg"], foreground=p["muted"])
    st.map("Treeview.Heading", background=[("active", p["hover"])], relief=[])
    st.configure("Treeview", borderwidth=1, bordercolor=p["line"], lightcolor=p["surface"], darkcolor=p["surface"])
    st.configure("Horizontal.TProgressbar", thickness=px(6), arrowsize=px(6), gripcount=0, borderwidth=0, bordercolor=p["bg"], troughcolor=mix(p["line"], p["bg"], 0.3))
    st.configure("Sash", gripcount=0, sashthickness=px(6), background=p["bg"], bordercolor=p["bg"], lightcolor=p["bg"], darkcolor=p["bg"])
    st.configure("TLabelframe", borderwidth=1, relief="raised", bordercolor=p["line"], lightcolor=p["bg"], darkcolor=p["bg"])
