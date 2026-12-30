"""Model weights: download progress, offline check and pre-download (plan stage 29).

Worker part: a test model family "downloads" a 3 MB weight file from a local web server; the worker reports the
download as [DOWNLOAD] done/total lines (total from the server's Content-Length), the offline check (network blocked)
fails with "needs a download" before it and passes after it, and the job runner turns the lines into download
messages instead of log lines. Program part: the record of weight files per model, the status rules, the background
runner. Window part (needs a display): Calculation > Model Weights, a download from the window, and the top-bar text while
a job downloads.
"""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import dataclasses, http.server, json, os, queue, subprocess, sys, tempfile, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
WORKER = ROOT / "services/calculators/mlip_worker.py"
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))


tmp = Path(tempfile.mkdtemp(prefix="weights_"))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = str(tmp / "settings")
os.environ["MLIP_STUDIO_ROOT"] = str(tmp / "root")
os.environ["MLIP_NO_UPDATE_CHECK"] = "1"
cache = tmp / "cache"
os.environ["MLIP_WEIGHT_CACHE_DIRS"] = str(cache)
os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"
srv_dir = tmp / "srv"
srv_dir.mkdir()
SIZE = 3 * 1024 * 1024
(srv_dir / "w.bin").write_bytes(os.urandom(SIZE))


class Quiet(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=str(srv_dir), **k)

    def log_message(self, *a):
        pass


httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Quiet)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{httpd.server_address[1]}/w.bin"
OPTS = {"url": URL, "delay": 0.05}
weight_file = cache / "downloadtest.weights"


def worker(spec):
    sp, out = tmp / "spec.json", tmp / "out.json"
    if out.exists():
        out.unlink()
    sp.write_text(json.dumps(spec), encoding="utf-8")
    p = subprocess.run([sys.executable, "-u", str(WORKER), str(sp), str(out)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=300, env=dict(os.environ))
    return p, (json.loads(out.read_text(encoding="utf-8")) if out.exists() else None)


base = {"model_key": "TEST:dl", "model_family": "DOWNLOADTEST", "model_variant": "x", "model_options": OPTS,
        "device": "cpu", "precision": "float64", "lang": "en"}
p, r = worker(dict(base, weights_mode="check"))
check("offline check before the download: the model needs a download (the network was blocked)",
      r and not r["ok"] and r["needs_network"] and not weight_file.exists(), (p.stdout + p.stderr)[-500:])
t0 = time.time()
p, r = worker(dict(base, weights_mode="download"))
lines = [l for l in p.stdout.splitlines() if l.startswith("[DOWNLOAD] ")]
pairs = [tuple(int(x) for x in l.split()[1].split("/")) for l in lines]
check("download: the weight file arrives and the result says how much came", r and r["ok"] and weight_file.exists()
      and r["downloaded_bytes"] >= SIZE, str(r)[:300])
check("download: progress lines while it downloads, with the server's total size", len(pairs) >= 2
      and pairs[0][0] < SIZE and all(b == SIZE for _a, b in pairs) and pairs[-1][0] == SIZE, str(pairs))
check("download: a closing line says how much and that later runs use the stored copy",
      "Model weights downloaded: 3.1 MB" in p.stdout and "stored copy" in p.stdout, p.stdout[-400:])
p, r = worker(dict(base, weights_mode="check"))
check("offline check after the download: it runs without the network", r and r["ok"] and not r["needs_network"]
      and r["downloaded_bytes"] == 0, str(r)[:300])
p, r = worker(dict(base, weights_mode="download"))
check("a second download fetches nothing and prints no progress", r["ok"] and r["downloaded_bytes"] == 0
      and "[DOWNLOAD]" not in p.stdout)

# a job that has to download first: the job runner makes download messages of the lines, not log lines
weight_file.unlink()
from ase.build import bulk
from ase.io import write
write(tmp / "Cu.cif", bulk("Cu", "fcc", a=3.6))
from services.calculators.job_runner import SimulationJobRunner
jr = SimulationJobRunner()
jr.start(dict(base, job_id="JOB_WF_001", python_executable=sys.executable, structure_path=str(tmp / "Cu.cif"),
              output_dir=str(tmp / "Runs" / "JOB_WF_001"), steps=[{"id": "sp", "params": {}}]))
msgs = []
t0 = time.time()
while time.time() - t0 < 300:
    try:
        m = jr.msg_queue.get(timeout=0.5)
    except queue.Empty:
        continue
    msgs.append(m)
    if m[0] in ("finished", "failed", "stopped"):
        break
dls = [m[1] for m in msgs if m[0] == "download"]
logs = "".join(str(m[1]) for m in msgs if m[0] == "log")
check("job: the weights are downloaded first, shown as download messages with the total",
      len(dls) >= 2 and dls[-1] == (SIZE, SIZE) and msgs[-1][0] == "finished", str([m[0] for m in msgs][-5:]))
check("job: the progress lines do not fill the log; the closing line does go to the log",
      "[DOWNLOAD]" not in logs and "Model weights downloaded" in logs)

# ---- program part: the record and the status rules ------------------------------------------------------------------
from core.models import weights as W
from core.models.model_registry import MODELS, get_model
model = dataclasses.replace(get_model("CHGNet:0.3.0"), key="TEST:dl", family="DOWNLOADTEST", variant="x", name="Download test")
fake = tmp / "fake.pth"
fake.write_bytes(b"x" * 1000)
check("status: not checked yet / environment missing", W.status(model, True, {}) == W.UNKNOWN and W.status(model, False, {}) == W.NO_ENV)
W.record("TEST:file", ok=True, weights=[{"path": str(fake), "size_bytes": 1000, "sha256": "ab"}], downloaded_bytes=1000, mode="download")
m2 = dataclasses.replace(model, key="TEST:file")
check("status: ready while the noted file is there with the same size", W.status(m2, True) == W.READY
      and W.files_size(W.load_ledger()["TEST:file"]) == 1000)
fake.write_bytes(b"x" * 10)
check("status: a changed or removed file is reported", W.status(m2, True) == W.CHANGED)
W.record("TEST:file", ok=False, needs_network=True, mode="check", error="offline")
check("status: a failed offline check says a download is needed", W.status(m2, True) == W.NEEDS_DOWNLOAD)
check("status: your own model file is not handled here", W.status(get_model("Custom:file") or dataclasses.replace(model, family="Custom"), True) == W.CUSTOM)
res = {"provenance": {"weights": [{"path": str(fake), "size_bytes": 10, "sha256": "cd"}]}}
W.record_from_results("TEST:file", res)
check("a finished job records the weight files it read", W.status(m2, True) == W.READY)
spec = W.fetch_spec(get_model("SevenNet:7net-mf-ompa"), "check")
check("fetch spec: CPU, the model's first fidelity, check mode", spec["device"] == "cpu" and spec["weights_mode"] == "check"
      and spec["model_options"].get("modal") == "mpa")

weight_file.unlink()
runner = W.WeightsRunner(python_for=lambda m: sys.executable, extra_spec={"model_options": OPTS})
runner.start([model], "download")
got = []
t0 = time.time()
while time.time() - t0 < 300:
    try:
        m = runner.q.get(timeout=0.5)
    except queue.Empty:
        continue
    got.append(m)
    if m[0] == "all_done":
        break
kinds = [m[0] for m in got]
check("runner: start, progress, done, all done; the record says ready",
      kinds[0] == "start" and "progress" in kinds and kinds[-2:] == ["done", "all_done"] and got[-2][2]["ok"]
      and W.status(model, True) == W.READY, str(kinds))

# ---- window part --------------------------------------------------------------------------------------------------
try:
    import tkinter as tk
    root = tk.Tk()
    root.withdraw()
except Exception as exc:
    print(f"SKIP window part ({exc})")
    root = None

if root is not None:
    from services.i18n import i18n
    from ui.workbench.weights_window import WeightsWindow
    from ui.workbench.workbench_window import MaterialsWorkbenchApp
    i18n.set_language("en", persist=False)

    def settle(ms=300):
        end = time.time() + ms / 1000
        while time.time() < end:
            root.update()
            time.sleep(0.02)

    weight_file.unlink()
    W.record(model.key, ok=False, needs_network=True, mode="check", error="offline")
    win = WeightsWindow(root, runner=W.WeightsRunner(python_for=lambda m: sys.executable, extra_spec={"model_options": OPTS}),
                        env_ok=lambda m: m.env != "mattersim")
    settle(300)
    n_all = len(win.tree.get_children())
    check("window: every model except your own file is listed", n_all == len([m for m in MODELS if m.family != "Custom"]))
    ms = [k for k in win.tree.get_children() if k.startswith("MatterSim:")]
    check("window: a model whose environment is missing says so", ms and win.tree.set(ms[0], "status") == "Environment not installed")
    win.models = [model] + win.models
    win.refresh()
    check("window: the test model shows that it needs a download", win.tree.set(model.key, "status") == "Needs a download"
          and model in win.missing())
    win.tree.selection_set(model.key)
    settle(100)
    check("window: the line under the table shows the selected model and its last error",
          "Download test" in win.detail_var.get() and "offline" in win.detail_var.get(), win.detail_var.get())
    seen = []
    win.download([model])
    t0 = time.time()
    while time.time() - t0 < 120 and str(win.b_stop.cget("state")) == "normal":
        settle(100)
        if "Downloading Download test" in win.status_var.get():
            seen.append(win.status_var.get())
    check("window: progress shows MB while downloading", seen and " / 3.1 MB" in seen[-1], str(seen[-1:]))
    check("window: at the end the model is ready and the summary says so",
          win.tree.set(model.key, "status") == "Ready (files on disk)" and "Done: 1/1 models ready, 3 MB downloaded" in win.status_var.get(),
          win.status_var.get())
    win.check([model])
    t0 = time.time()
    settle(200)
    while time.time() - t0 < 120 and str(win.b_stop.cget("state")) == "normal":
        settle(100)
    win.tree.selection_set(model.key)
    settle(100)
    check("window: the offline check passes and the line says it was tried without the internet",
          "1 models run offline" in win.status_var.get() and "Tried without the internet" in win.detail_var.get(),
          win.status_var.get() + " | " + win.detail_var.get())
    win.destroy()

    top = tk.Toplevel(root)
    app = MaterialsWorkbenchApp(top)
    settle(500)
    labels = []
    mb = app._menubar
    for i in range(mb.index("end") + 1):
        if mb.type(i) == "cascade" and mb.entrycget(i, "label") == "Calculation":
            m = mb.nametowidget(mb.entrycget(i, "menu"))
            labels = [m.entrycget(j, "label") for j in range(m.index("end") + 1) if m.type(j) == "command"]
    check("Calculation menu: Model Weights (Offline Use)...", "Model Weights (Offline Use)..." in labels)
    w2 = app.open_weights_window()
    settle(200)
    check("the window opens from the Workbench (once)", app.open_weights_window() is w2)
    w2.destroy()
    app.job_runner.msg_queue.put(("download", (5_000_000, 20_000_000)))
    settle(400)
    check("top bar while a job downloads its model", app.run_status_var.get() == "Downloading model weights: 5.0 / 20.0 MB (25%)",
          app.run_status_var.get())
    top.destroy()
    root.destroy()

httpd.shutdown()
bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
