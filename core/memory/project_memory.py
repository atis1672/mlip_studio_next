from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
import json
import os


def demo_data_enabled() -> bool:
    """Built-in sample records are created and shown only when MLIP_DEMO_DATA=1."""
    return os.environ.get("MLIP_DEMO_DATA", "").strip() == "1"


@dataclass
class StructureRecord:
    structure_id: str
    name: str
    formula: str
    atoms: int
    volume_a3: float
    density_g_cm3: float
    space_group: str
    created_date: str
    last_modified: str
    source_file: str

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass
class JobDetailRecord:
    job_id: str
    job_type: str
    structure_name: str
    model_name: str
    started: str
    finished: str
    duration: str
    status: str
    output_files: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass
class ReportRecord:
    report_id: str
    title: str
    pdf_path: str
    created_date: str
    included_results: list[str] = field(default_factory=list)
    summary: str = ""

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass
class TimelineEvent:
    event_id: str
    date_label: str
    stage: str
    detail: str
    related_id: str = ""

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass
class ProjectOverviewSnapshot:
    structures_count: int
    jobs_count: int
    results_count: int
    reports_count: int


class ProjectMemoryStore:
    """Proje bazli Structure, Job, Result, Report ve Research Timeline hafizasi."""

    def __init__(self, project_dir: Path) -> None:
        self.project_dir = Path(project_dir)
        self.project_dir.mkdir(parents=True, exist_ok=True)
        self.memory_file = self.project_dir / "project_memory.json"
        self.structures: dict[str, StructureRecord] = {}
        self.jobs: dict[str, JobDetailRecord] = {}
        self.reports: dict[str, ReportRecord] = {}
        self.timeline: list[TimelineEvent] = []
        self._load_or_seed_defaults()

    def _load_or_seed_defaults(self) -> None:
        if self.memory_file.exists():
            data = json.loads(self.memory_file.read_text(encoding="utf-8"))
            self.structures = {
                k: StructureRecord(**v) for k, v in data.get("structures", {}).items()
            }
            self.jobs = {
                k: JobDetailRecord(**v) for k, v in data.get("jobs", {}).items()
            }
            self.reports = {
                k: ReportRecord(**v) for k, v in data.get("reports", {}).items()
            }
            self.timeline = [
                TimelineEvent(**item) for item in data.get("timeline", [])
            ]
            if not demo_data_enabled():
                self._drop_demo_seed()
            return

        if not demo_data_enabled():
            self.save()  # start with an empty project
            return

        now_str = datetime.now().strftime("%d.%m.%Y %H:%M")
        self.structures["TiO2_Anatase_12atom"] = StructureRecord(
            structure_id="STR_001",
            name="TiO2_Anatase_12atom",
            formula="O8Ti4",
            atoms=12,
            volume_a3=140.644,
            density_g_cm3=3.77,
            space_group="I41/amd (No. 141)",
            created_date="30.11.2026 09:15",
            last_modified=now_str,
            source_file="TiO2_Anatase_12atom.cif",
        )

        self.jobs["JOB_OPT_001"] = JobDetailRecord(
            job_id="JOB_OPT_001",
            job_type="Relax / BFGS",
            structure_name="TiO2_Anatase_12atom",
            model_name="MACE_MP",
            started="30.11.2026 09:20:00",
            finished="30.11.2026 09:20:42",
            duration="42s",
            status="Completed",
            output_files=["TiO2_Anatase_opt.cif", "opt_trajectory.traj"],
        )

        self.jobs["JOB_EOS_001"] = JobDetailRecord(
            job_id="JOB_EOS_001",
            job_type="EOS (Birch-Murnaghan)",
            structure_name="TiO2_Anatase_12atom",
            model_name="MACE_MP",
            started="30.11.2026 09:25:00",
            finished="30.11.2026 09:26:18",
            duration="1m 18s",
            status="Completed",
            output_files=["eos_curve.csv", "eos_fit.json"],
        )

        default_pdf = str(self.project_dir / "Reports" / "TiO2_Anatase_Study_Report.pdf")
        self.reports["Report_001"] = ReportRecord(
            report_id="Report_001",
            title="TiO2 Anatase Study - Baseline EOS & RDF Report",
            pdf_path=default_pdf,
            created_date="01.12.2026",
            included_results=["EOS_001", "EOS_002", "RDF_300K", "RDF_600K"],
            summary="E0=-107.66503 eV, V0=140.644 A^3, B=207.47 GPa ozet raporu.",
        )

        self.timeline = [
            TimelineEvent("EV_001", "30 Nov", "Structure Imported", "TiO2_Anatase_12atom.cif (O8Ti4, N=12)", "TiO2_Anatase_12atom"),
            TimelineEvent("EV_002", "30 Nov", "Optimization", "BFGS hucre ve pozisyon gevsetmesi", "JOB_OPT_001"),
            TimelineEvent("EV_003", "30 Nov", "EOS", "Birch-Murnaghan durum denklemi (B=207.47 GPa)", "JOB_EOS_001"),
            TimelineEvent("EV_004", "01 Dec", "Report Generated", "Report_001 PDF ciktisi uretildi", "Report_001"),
        ]
        self.save()

    # Fingerprints of the sample records that earlier versions wrote into project_memory.json.
    _SEED_JOBS = {
        "JOB_OPT_001": ("30.11.2026 09:20:00", "30.11.2026 09:20:42"),
        "JOB_EOS_001": ("30.11.2026 09:25:00", "30.11.2026 09:26:18"),
    }
    _SEED_EVENTS = {
        "EV_001": "TiO2_Anatase_12atom.cif (O8Ti4, N=12)",
        "EV_002": "BFGS hucre ve pozisyon gevsetmesi",
        "EV_003": "Birch-Murnaghan durum denklemi (B=207.47 GPa)",
        "EV_004": "Report_001 PDF ciktisi uretildi",
    }

    def _drop_demo_seed(self) -> None:
        """Remove the old sample records (exact match only, so real records stay).

        The file is not rewritten here; the next save() writes the cleaned data.
        """
        s = self.structures.get("TiO2_Anatase_12atom")
        if s is not None and s.structure_id == "STR_001" and s.volume_a3 == 140.644 and s.density_g_cm3 == 3.77:
            del self.structures["TiO2_Anatase_12atom"]
        for jid, (started, finished) in self._SEED_JOBS.items():
            j = self.jobs.get(jid)
            if j is not None and j.started == started and j.finished == finished:
                del self.jobs[jid]
        r = self.reports.get("Report_001")
        if r is not None and r.title == "TiO2 Anatase Study - Baseline EOS & RDF Report" and "B=207.47" in (r.summary or ""):
            del self.reports["Report_001"]
        self.timeline = [ev for ev in self.timeline if self._SEED_EVENTS.get(ev.event_id) != ev.detail]

    def overview(self, results_count: int) -> ProjectOverviewSnapshot:
        return ProjectOverviewSnapshot(
            structures_count=len(self.structures),
            jobs_count=len(self.jobs),
            results_count=results_count,
            reports_count=len(self.reports),
        )

    def add_report(self, title: str, pdf_path: str, included_results: list[str] | None = None, summary: str = "") -> ReportRecord:
        idx = len(self.reports) + 1
        report_id = f"Report_{idx:03d}"
        rec = ReportRecord(
            report_id=report_id,
            title=title,
            pdf_path=pdf_path,
            created_date=datetime.now().strftime("%d.%m.%Y"),
            included_results=list(included_results or []),
            summary=summary,
        )
        self.reports[report_id] = rec
        self.add_timeline_event(
            stage="Report Generated",
            detail=f"{report_id} ({Path(pdf_path).name})",
            related_id=report_id,
            date_label=datetime.now().strftime("%d %b"),
        )
        self.save()
        return rec

    def add_timeline_event(self, stage: str, detail: str, related_id: str = "", date_label: str | None = None) -> TimelineEvent:
        idx = len(self.timeline) + 1
        ev = TimelineEvent(
            event_id=f"EV_{idx:03d}",
            date_label=date_label or datetime.now().strftime("%d %b"),
            stage=stage,
            detail=detail,
            related_id=related_id,
        )
        self.timeline.append(ev)
        self.save()
        return ev

    def save(self) -> None:
        payload = {
            "structures": {k: v.to_dict() for k, v in self.structures.items()},
            "jobs": {k: v.to_dict() for k, v in self.jobs.items()},
            "reports": {k: v.to_dict() for k, v in self.reports.items()},
            "timeline": [item.to_dict() for item in self.timeline],
        }
        self.memory_file.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
