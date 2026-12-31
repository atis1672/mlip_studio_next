"""Read-only summaries of an Active Learning project for the Workbench's child windows (Pool, Models, Uncertainty,
Selection, DFT, Fine-tune, Report). No tkinter: tested without a display.

``view_lines(session, key, lang)`` returns the lines one view shows; every view reads the project files as they are,
so a view that is refreshed after a step shows the new state. Nothing here changes the project.
"""
from __future__ import annotations

import json
import math

from services.i18n.decimals import shown

VIEWS = ("pool", "models", "uncertainty", "selection", "dft", "finetune", "report", "log")

_T = {
    "tr": {"pool": "Havuz", "models": "Modeller", "uncertainty": "Belirsizlik", "selection": "Seçim", "dft": "DFT",
           "finetune": "İnce ayar", "report": "Rapor", "log": "Kayıt", "none": "Önce bir Aktif Öğrenme projesi açın.",
           "round": "Tur {n} · aşama: {s}", "counts": "Havuz: {p} · seçili: {s} · etiketli: {l} · reddedilen: {r} · yalnız dış hesap: {x}",
           "list_head": "No    Kimlik            Formül           Atom  Durum", "more": "… ve {n} yapı daha",
           "members": "Komite üyeleri ({n}):", "no_members": "Komite henüz kurulmadı (Modeller sekmesi).",
           "last_run": "Son komite çalışması (tur {n}): {m}", "dropped": "Tahmin üretemeyen: {m}",
           "no_committee": "Bu turda komite henüz çalışmadı.", "u_head": "Kimlik            En büyük σ(F) eV/Å   En belirsiz atom   ΔE/atom meV",
           "u_stats": "{n} yapı · ortanca {med:.3f} · en büyük {mx:.3f} eV/Å", "thresholds": "Eşikler: alt {lo:.3f}, üst {hi:.3f} eV/Å",
           "no_sel": "Bu turda henüz seçim yok.", "sel_head": "Seçilen {n} yapı (DFT'ye gidecek):", "valid": "Doğrulama yapıları: {n}",
           "code": "DFT kodu: {c}", "code_none": "DFT kodu henüz seçilmedi (ilk etiket belirler).", "labeled": "Etiketli yapı: {l} (eğitim {t}, doğrulama {v})",
           "waiting": "Dış hesap bekleniyor: {d}/{n} geldi, eksik {m}.", "folder": "Girdi klasörü: {f}",
           "no_ft": "Henüz ince ayar yapılmadı.", "ft_round": "Tur {n}: {fam} · {meth} · {ep} epoch",
           "ft_rmse": "  Kuvvet RMSE {b} → {a} eV/Å · enerji RMSE {eb} → {ea} meV/atom", "ft_model": "  Model dosyası: {f}",
           "rep_rounds": "Tur sayısı: {r} · seçilen toplam: {s} · etiketli: {l} (doğrulama {v})",
           "rep_profile": "DFT profili: {p}", "rep_ft": "Son ince ayar: {f}", "rep_hint": "Yöntem metni ve makale paketi: İnce ayar sekmesi → Rapor yaz / Makale paketi hazırla."},
    "en": {"pool": "Pool", "models": "Models", "uncertainty": "Uncertainty", "selection": "Selection", "dft": "DFT",
           "finetune": "Fine-tune", "report": "Report", "log": "Log", "none": "Open an Active Learning project first.",
           "round": "Round {n} · stage: {s}", "counts": "Pool: {p} · selected: {s} · labelled: {l} · rejected: {r} · external only: {x}",
           "list_head": "No    ID                Formula          Atoms Status", "more": "… and {n} more structures",
           "members": "Committee members ({n}):", "no_members": "No committee yet (Models tab).",
           "last_run": "Last committee run (round {n}): {m}", "dropped": "No predictions from: {m}",
           "no_committee": "The committee has not run in this round yet.", "u_head": "ID                Max σ(F) eV/Å        Most uncertain atom ΔE/atom meV",
           "u_stats": "{n} structures · median {med:.3f} · max {mx:.3f} eV/Å", "thresholds": "Thresholds: low {lo:.3f}, high {hi:.3f} eV/Å",
           "no_sel": "No selection in this round yet.", "sel_head": "{n} selected structures (go to DFT):", "valid": "Validation structures: {n}",
           "code": "DFT code: {c}", "code_none": "No DFT code yet (the first label sets it).", "labeled": "Labelled structures: {l} (training {t}, validation {v})",
           "waiting": "Waiting for external DFT: {d}/{n} back, {m} missing.", "folder": "Input folder: {f}",
           "no_ft": "No fine-tuning yet.", "ft_round": "Round {n}: {fam} · {meth} · {ep} epochs",
           "ft_rmse": "  Force RMSE {b} → {a} eV/Å · energy RMSE {eb} → {ea} meV/atom", "ft_model": "  Model file: {f}",
           "rep_rounds": "Rounds: {r} · selected in total: {s} · labelled: {l} (validation {v})",
           "rep_profile": "DFT profile: {p}", "rep_ft": "Last fine-tuning: {f}", "rep_hint": "Methods text and paper package: Fine-tune tab → Write report / Prepare paper package."},
}


def title(key: str, lang: str) -> str:
    return _T["tr" if lang == "tr" else "en"].get(key, key)


def _num(v, fmt="{:.3f}") -> str:
    try:
        f = float(v)
        return "–" if not math.isfinite(f) else fmt.format(f)
    except (TypeError, ValueError):
        return "–"


def _committee(session, rec) -> dict | None:
    try:
        return json.loads((session.project.round_dir(rec["n"]) / "committee.json").read_text(encoding="utf-8"))
    except Exception:
        return None


def view_lines(session, key: str, lang: str = "en") -> list[str]:
    return [shown(x, lang) for x in _view_lines(session, key, lang)]


def _view_lines(session, key: str, lang: str) -> list[str]:
    T = _T["tr" if lang == "tr" else "en"]
    if session is None:
        return [T["none"]]
    proj = session.project
    rec = proj.current()
    rounds = proj.data.get("rounds", [])
    head = [T["round"].format(n=rec["n"], s=rec.get("stage", "")) ] if rec else []
    try:
        if key == "pool":
            c = session.counts()
            pool = session.pool()
            ext = sum(1 for a in pool if session.is_external_only(a))
            out = head + [T["counts"].format(p=len(pool), s=c.get("selected", 0), l=c.get("labeled", 0), r=c.get("rejected", 0), x=ext), "",
                          T["list_head"]]
            for i, a in enumerate(pool[:300], 1):
                sid = str(a.info.get("al_id", ""))
                out.append(f"{i:<5} {sid[:17]:<17} {a.get_chemical_formula()[:16]:<16} {len(a):<5} {proj.status_of(sid)}")
            if len(pool) > 300:
                out.append(T["more"].format(n=len(pool) - 300))
            return out
        if key == "models":
            members = session.committee_members() or []
            out = head + ([T["members"].format(n=len(members))] + [f"  · {m.get('label') or m.get('family', '?')}" for m in members]
                          if members else [T["no_members"]])
            last = next((r for r in reversed(rounds) if r.get("members")), None)
            if last:
                out += ["", T["last_run"].format(n=last["n"], m=", ".join(last["members"]))]
                com = _committee(session, last)
                if com and com.get("dropped_members"):
                    out.append(T["dropped"].format(m=", ".join(com["dropped_members"])))
            return out
        if key == "uncertainty":
            com = _committee(session, rec) if rec else None
            if not com:
                return head + [T["no_committee"]]
            rows = sorted(zip(com["ids"], com["uncertainty"], com.get("worst_label", [""] * len(com["ids"])),
                              com.get("energy_spread_per_atom", [float("nan")] * len(com["ids"]))),
                          key=lambda r: -(r[1] if isinstance(r[1], (int, float)) and math.isfinite(r[1]) else -1))
            vals = sorted(u for u in com["uncertainty"] if isinstance(u, (int, float)) and math.isfinite(u))
            out = head + [T["u_stats"].format(n=len(rows), med=vals[len(vals) // 2] if vals else float("nan"), mx=vals[-1] if vals else float("nan"))]
            if rec.get("hi"):
                out.append(T["thresholds"].format(lo=float(rec.get("lo", 0)), hi=float(rec["hi"])))
            out += ["", T["u_head"]]
            for sid, u, w, e in rows[:200]:
                out.append(f"{str(sid)[:17]:<17} {_num(u):<20} {str(w):<18} {_num(e * 1000 if isinstance(e, (int, float)) else e, '{:.1f}')}")
            return out
        if key == "selection":
            ids = list(rec.get("selected_ids", [])) if rec else []
            if not ids:
                return head + [T["no_sel"]]
            out = head + [T["sel_head"].format(n=len(ids))] + [f"  · {i}" for i in ids]
            if rec.get("valid_ids"):
                out += ["", T["valid"].format(n=len(rec["valid_ids"]))]
            return out
        if key == "dft":
            from .labeled import load_labeled, split_roles
            code = session.dft_code()
            lab = load_labeled(proj.labeled_file)
            tr_, va = split_roles(lab)
            out = head + [T["code"].format(c=code) if code else T["code_none"], T["labeled"].format(l=len(lab), t=len(tr_), v=len(va))]
            try:
                st = session.external_status()
                if st.get("waiting"):
                    out.append(T["waiting"].format(d=st.get("n_done", 0), n=st.get("n_total", 0), m=len(st.get("missing", []))))
            except Exception:
                pass
            if rec:
                folder = session.dft_folder(rec["n"])
                if folder.exists():
                    out.append(T["folder"].format(f=str(folder)))
            return out
        if key == "finetune":
            out = list(head)
            done = [r for r in rounds if r.get("finetune")]
            if not done:
                return out + [T["no_ft"]]
            for r in done:
                ft = r["finetune"]
                cfg = ft.get("config", {}) or {}
                m = ft.get("metrics") or {}

                def mev(v):
                    return v * 1000 if isinstance(v, (int, float)) else v
                out.append(T["ft_round"].format(n=r["n"], fam=cfg.get("model_family", "MACE"), meth=cfg.get("method", ""), ep=cfg.get("max_epochs", cfg.get("epochs", ""))))
                out.append(T["ft_rmse"].format(b=_num(m.get("force_rmse_before")), a=_num(m.get("force_rmse_after")),
                                               eb=_num(mev(m.get("energy_centered_before")), "{:.1f}"),
                                               ea=_num(mev(m.get("energy_centered_after")), "{:.1f}")))
                for f in (ft.get("models") or [])[:3]:
                    out.append(T["ft_model"].format(f=f))
            return out
        if key == "report":
            f = session.report_facts()
            out = head + [T["rep_rounds"].format(r=f["rounds"], s=f["selected_total"], l=f["labeled_total"], v=f["valid_total"])]
            if f.get("profile"):
                keys = ("code", "xc_functional", "cut_off_energy_ev", "kpoints_mp_spacing", "spin_polarised")
                out.append(T["rep_profile"].format(p=", ".join(f"{k}={f['profile'][k]}" for k in keys if k in f["profile"])))
            if f.get("finetune"):
                cfg = f["finetune"]
                out.append(T["rep_ft"].format(f=f"{cfg.get('model_family', 'MACE')} · {cfg.get('method', '')} · {cfg.get('max_epochs', cfg.get('epochs', ''))} epochs"))
            return out + ["", T["rep_hint"]]
    except Exception as exc:          # a view must never break the window
        return head + [f"{type(exc).__name__}: {exc}"]
    return head
