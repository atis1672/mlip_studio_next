"""Claude desktop link and free-form voice (plan stage 42): the MCP server's messages (with a stand-in for the
Workbench), the local link with a real socket to a real Workbench window, the token and the project-folder limit,
the confirmation before a run, the AI plan for a sentence that is no fixed command (with a stand-in for the
network: nothing is sent), and the Tools > Claude Desktop Link window in both themes.
"""
import io, json, os, subprocess, sys, tempfile, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
sys.path.insert(0, str(ROOT))
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))


tmp = Path(tempfile.mkdtemp(prefix="claude42_"))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = str(tmp / "settings")
os.environ["MLIP_STUDIO_ROOT"] = str(tmp / "root")
os.environ["MLIP_NO_UPDATE_CHECK"] = "1"
os.environ["HOME"] = str(tmp / "home")

from core.control import link as L
from core.control import mcp_server as S
from core.voice import ai_commands as AC
from core.voice import commands as C
from services.ai import assistant as A

# ---------------------------------------------------------------- MCP messages (no Workbench needed)
init = S.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}})
check("initialize: answers with the client's protocol version and a tools capability",
      init["result"]["protocolVersion"] == "2025-03-26" and "tools" in init["result"]["capabilities"])
check("initialize: names the server", init["result"]["serverInfo"]["name"] == "mlip-workbench")
check("a notification gets no answer", S.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None)
check("ping", S.handle({"jsonrpc": "2.0", "id": 2, "method": "ping"})["result"] == {})
tl = S.handle({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})["result"]["tools"]
names = [x["name"] for x in tl]
check("tools/list: 14 tools, each with a description and an object schema",
      len(tl) == 14 and all(x["description"] and x["inputSchema"]["type"] == "object" for x in tl))
check("tools/list: load, set up, run, queue, stop, jobs, results, files",
      {"load_structure", "set_up_calculation", "run_calculation", "queue_calculation", "run_queue", "stop_job",
       "list_jobs", "job_results", "read_project_file"} <= set(names))
check("required arguments are declared",
      next(x for x in tl if x["name"] == "set_up_calculation")["inputSchema"]["required"] == ["model", "calculations"])
calls = []
ok = S.handle({"jsonrpc": "2.0", "id": 4, "method": "tools/call",
               "params": {"name": "list_jobs", "arguments": {"limit": 3}}},
              caller=lambda n, a: calls.append((n, a)) or "id | status")
check("tools/call passes the name and arguments to the Workbench and returns its text",
      calls == [("list_jobs", {"limit": 3})] and ok["result"]["content"][0]["text"] == "id | status"
      and ok["result"]["isError"] is False)


def boom(n, a):
    raise L.LinkError("MLIP Workbench is not open")


err = S.handle({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "workbench_status"}}, caller=boom)
check("a failed call comes back as a tool error with a readable reason",
      err["result"]["isError"] is True and "not open" in err["result"]["content"][0]["text"])
check("an unknown tool is refused", S.handle({"jsonrpc": "2.0", "id": 6, "method": "tools/call",
                                              "params": {"name": "rm_rf"}})["error"]["code"] == -32602)
check("an unknown method is refused", S.handle({"jsonrpc": "2.0", "id": 7, "method": "resources/list"})["error"]["code"] == -32601)
out = io.StringIO()
S.main(io.StringIO('{"jsonrpc":"2.0","id":1,"method":"ping"}\nnot json\n\n'
                   '{"jsonrpc":"2.0","method":"notifications/initialized"}\n'), out, caller=boom)
lines = [json.loads(x) for x in out.getvalue().splitlines()]
check("stdio loop: one answer line per request, a parse error for a bad line, none for a notification",
      len(lines) == 2 and lines[0]["id"] == 1 and lines[1]["error"]["code"] == -32700)
try:
    L.call("workbench_status")
    no_link = ""
except L.LinkError as exc:
    no_link = str(exc)
check("with the Workbench closed the call says how to switch the link on", "Claude Desktop Link" in no_link, no_link)
check("link settings: off by default, kept", L.load_settings()["enabled"] == "off"
      and L.save_settings(enabled="on")["enabled"] == "on" and L.load_settings()["enabled"] == "on")
L.save_settings(enabled="off")

# the real program file Claude desktop starts (a separate process, as Claude desktop runs it)
proc = subprocess.run([sys.executable, str(ROOT / "mlip_mcp.py")], input='{"jsonrpc":"2.0","id":1,"method":"initialize",'
                      '"params":{}}\n{"jsonrpc":"2.0","id":2,"method":"tools/list"}\n',
                      capture_output=True, text=True, encoding="utf-8", timeout=60, cwd=str(tmp))
plines = [json.loads(x) for x in proc.stdout.splitlines() if x.strip()]
check("mlip_mcp.py run from another folder answers initialize and tools/list",
      len(plines) == 2 and plines[0]["result"]["protocolVersion"] == S.PROTOCOL and len(plines[1]["result"]["tools"]) == 14,
      proc.stderr[-300:])

# ---------------------------------------------------------------- the AI plan (no network)
sp = AC.system_prompt([("mace_mp_medium", "MACE-MP medium")], ["opt", "cell", "eos"], "tr")
check("system prompt: lists the commands, model keys and calculation ids, asks for Turkish",
      "cascade" in sp and "mace_mp_medium" in sp and "eos" in sp and "Turkish" in sp)
steps, said = AC.parse_reply('Tamam: {"steps":[{"do":"select_model","model":"mace_mp_medium"},'
                             '{"do":"select_calcs","calcs":["cell","nope"]},{"do":"rm"},{"do":"run"}],"say":"Kuruyorum"}',
                             {"mace_mp_medium"}, {"opt", "cell", "eos"})
check("parse: keeps known steps, drops unknown ids and calculations",
      steps == [{"do": "select_model", "model": "mace_mp_medium"}, {"do": "select_calcs", "calcs": ["cell"]},
                {"do": "run"}] and said == "Kuruyorum", str(steps))
check("parse: at most 5 steps", len(AC.parse_reply(json.dumps({"steps": [{"do": "fit"}] * 9}), set(), set())[0]) == AC.MAX_STEPS)
check("parse: no JSON gives no steps and the text", AC.parse_reply("bilmiyorum", set(), set()) == ([], "bilmiyorum"))
check("a plan that runs or stops work needs care; a view change does not",
      AC.needs_care(steps) and not AC.needs_care([{"do": "fit"}]))
check("every command has a one-line explanation for the AI", all(c.id in AC.COMMAND_HELP for c in C.COMMANDS))
s_ai = dict(A.DEFAULTS, provider="claude", claude_key="sk-ant-test-123456")
req = A.build_request(s_ai, "hücreyi gevşet", system="ONLY THIS", max_tokens=4000)
check("the request uses the interpreter's instructions and its own token limit",
      req["payload"]["system"] == "ONLY THIS" and req["payload"]["max_tokens"] == 4000)
check("the ordinary Ask AI request keeps its own instructions",
      A.build_request(s_ai, "x")["payload"]["system"].startswith(A.SYSTEM_PROMPT[:40]))

# ---------------------------------------------------------------- the Workbench side
try:
    import tkinter as tk
    root = tk.Tk()
except Exception as exc:
    print("SKIP windows: no display", exc)
    root = None

if root is not None:
    from services.i18n import i18n
    i18n.set_language("tr", persist=False)
    from tkinter import messagebox
    from ui.workbench import claude_link as CL
    from ui.workbench import voice as V
    from ui.workbench.workbench_window import MaterialsWorkbenchApp
    from services.i18n.i18n import t

    def settle(ms=300):
        end = time.time() + ms / 1000
        while time.time() < end:
            root.update()
            time.sleep(0.02)

    def call_bg(tool, args=None, token=None):
        """L.call on another thread (as the MCP server does) while this thread keeps the window running."""
        box = {}

        def go():
            try:
                if token is not None:
                    info = json.loads(L.port_path().read_text(encoding="utf-8"))
                    info["token"] = token
                    L.port_path().write_text(json.dumps(info), encoding="utf-8")
                box["text"] = L.call(tool, args or {}, timeout=30)
            except Exception as exc:
                box["error"] = str(exc)
        th = threading.Thread(target=go, daemon=True)
        th.start()
        end = time.time() + 30
        while th.is_alive() and time.time() < end:
            root.update()
            time.sleep(0.02)
        return box

    root.geometry("1326x718+0+0")
    app = MaterialsWorkbenchApp(root)
    app.lang_var.set("tr"); app._on_lang_change()
    settle(800)
    check("link off at start: nothing listens, no port file", not app.claude_server.running and not L.port_path().exists())
    menubar = app._menubar
    labels = []
    for i in range(menubar.index("end") + 1):
        if menubar.type(i) == "cascade" and menubar.entrycget(i, "label") in ("Tools", "Araçlar"):
            m = root.nametowidget(menubar.entrycget(i, "menu"))
            labels = [m.entrycget(j, "label") for j in range(m.index("end") + 1) if m.type(j) == "command"]
    check("Tools > Claude masaüstü bağlantısı... in the menu", "Claude masaüstü bağlantısı..." in labels, str(labels[-5:]))

    win = app.open_claude_link()
    settle(400)
    snip = json.loads(win.snippet_text())
    srv_cfg = snip["mcpServers"]["mlip-workbench"]
    check("the snippet starts mlip_mcp.py from the program folder with the interface python",
          srv_cfg["args"] == [str(ROOT / "mlip_mcp.py")] and Path(srv_cfg["command"]).name.lower().startswith("python"))
    check("the window shows where Claude desktop keeps its settings",
          "claude_desktop_config.json" in CL.claude_config_path().name and win.state.cget("text"))
    win.on.set(True); win._toggle()
    settle(200)
    info = json.loads(L.port_path().read_text(encoding="utf-8"))
    check("switching on: listens on this computer, writes port and token, remembers it",
          app.claude_server.running and info["port"] == app.claude_server.port and len(info["token"]) == 32
          and L.load_settings()["enabled"] == "on")
    win.copy()
    check("Copy puts the snippet on the clipboard", json.loads(root.clipboard_get())["mcpServers"])

    st = call_bg("workbench_status")
    check("workbench_status through the real link names the project and the setup",
          "Project:" in st.get("text", "") and "Compute Setup:" in st.get("text", ""), str(st)[:200])
    check("the request shows on the status bar", "workbench_status" in app.status_var.get(), app.status_var.get())
    ml = call_bg("list_models", {"group": "mace"})
    check("list_models gives keys", "mace" in ml.get("text", "").lower() and " | " in ml.get("text", ""), str(ml)[:200])
    bad = call_bg("workbench_status", token="0" * 32)
    check("a wrong token is refused", "wrong token" in bad.get("error", ""), str(bad))
    app.claude_server.stop(); app.claude_server.start()          # a fresh token again for the next calls
    (Path(app.project.project_dir) / "notes.md").write_text("# not\nmerhaba", encoding="utf-8")
    rd = call_bg("read_project_file", {"path": "notes.md"})
    check("reads a text file inside the project", "merhaba" in rd.get("text", ""), str(rd))
    outside = tmp / "secret.txt"
    outside.write_text("gizli", encoding="utf-8")
    ro = call_bg("read_project_file", {"path": str(outside)})
    check("a file outside the project is refused", "inside the project" in ro.get("error", ""), str(ro))
    ru = call_bg("read_project_file", {"path": "../../secret.txt"})
    check("climbing out of the project with .. is refused", "inside the project" in ru.get("error", ""), str(ru))
    lf = call_bg("list_project_files")
    check("list_project_files shows the project folder", "notes.md" in lf.get("text", ""), str(lf)[:200])
    un = call_bg("set_up_calculation", {"model": "nope", "calculations": ["opt"]})
    check("an unknown model key is refused with a pointer to list_models", "list_models" in un.get("error", ""), str(un))
    key = app.compute_panel.model.key
    su = call_bg("set_up_calculation", {"model": key, "calculations": ["opt"]})
    check("set_up_calculation chooses the model and the calculation in Compute Setup",
          su.get("text", "").startswith("Set up:") and "opt" in app.compute_panel.selected, str(su)[:200])

    asked, ran = [], []
    orig_ask, orig_run = messagebox.askyesno, app.compute_panel.run
    messagebox.askyesno = lambda *a, **k: asked.append(a[1]) or False
    app.compute_panel.run = lambda parent=None: ran.append(1) or True
    rc = call_bg("run_calculation")
    check("run_calculation asks in the Workbench first; on No nothing starts",
          len(asked) == 1 and not ran and "said no" in rc.get("text", ""), str(rc))
    messagebox.askyesno = lambda *a, **k: asked.append(a[1]) or True
    rc = call_bg("run_calculation")
    check("on Yes the calculation starts", ran == [1] and "Started" in rc.get("text", ""), str(rc))
    asked.clear()
    stopped = []
    orig_stop = app.shortcuts.do_stop
    app.shortcuts.do_stop = lambda ask=True: stopped.append(ask)
    messagebox.askyesno = lambda *a, **k: asked.append(a[1]) or False
    sc = call_bg("run_command", {"command": "stop"})
    check("run_command stop asks first; on No it does not stop", asked and not stopped and "said no" in sc.get("text", ""), str(sc))
    sj = call_bg("stop_job")
    check("stop_job leaves the question to the Workbench's own stop (ask=True)", stopped == [True], str(stopped))
    fc = call_bg("run_command", {"command": "fit"})
    check("a view command runs without a question", fc.get("text") == "Done: fit", str(fc))
    uc = call_bg("run_command", {"command": "format_disk"})
    check("an unknown command is refused", "unknown command" in uc.get("error", ""), str(uc))
    app.shortcuts.do_stop = orig_stop
    app.compute_panel.run = orig_run
    messagebox.askyesno = orig_ask

    # free-form voice: a stand-in for the AI provider, the plan shown before anything runs
    A.save_settings({"provider": "claude", "claude_key": "sk-ant-test-123456"})
    app.voice.say = lambda m: app.status_var.set(m)
    shown, did = [], []
    app.voice.confirm_plan = lambda text, lines, said, care: shown.append((lines, care)) or False
    reply = json.dumps({"steps": [{"do": "select_model", "model": key}, {"do": "select_calcs", "calcs": ["cell"]},
                                  {"do": "queue"}], "say": "Hücre gevşetmesi, sonra kuyruk"})
    sent = []
    app.voice.ask_ai("MACE ile hücreyi gevşet ve kuyruğu çalıştır", sender=lambda r: sent.append(r) or reply)
    for _ in range(50):
        settle(100)
        if shown:
            break
    check("free-form: only the sentence goes as the question, with the interpreter's instructions",
          sent and sent[0]["payload"]["messages"][-1]["content"] == "MACE ile hücreyi gevşet ve kuyruğu çalıştır"
          and "Calculation ids" in sent[0]["payload"]["system"])
    check("free-form: the plan is shown with a warning (it runs the queue); on No nothing changes",
          bool(shown) and shown[0][1] and "1." in shown[0][0] and app.compute_panel.selected == ["opt"]
          and app.status_var.get() == t("vc_ai_declined"), app.status_var.get())
    queued = []
    orig_q = app.run_queued_jobs
    app.run_queued_jobs = lambda *a, **k: queued.append(1)
    app.voice.confirm_plan = lambda *a: True
    done = app.voice.run_plan("x", reply)
    check("free-form: on Yes the steps run in order", done == ["select_model", "select_calcs", "queue"]
          and app.compute_panel.selected == ["cell"] and queued == [1], str(done))
    app.run_queued_jobs = orig_q
    nothing = app.voice.run_plan("hava nasıl", '{"steps": [], "say": "Bu bir program komutu değil"}')
    check("free-form: nothing to do says so", nothing == [] and "program komutu değil" in app.status_var.get(), app.status_var.get())
    A.save_settings({"provider": "off"})
    check("free-form with the AI off says how to switch it on", app.voice.ask_ai("bir şey") is False
          and app.status_var.get(), app.status_var.get())

    vwin = app.open_voice_window(); settle(300)
    vwin.ai_free.set(True); vwin._on_ai_free()
    from core.voice import models as M
    check("Voice Commands window: the AI option is kept (off by default)", M.load_settings()["ai_free"] == "on")
    vwin.ai_free.set(False); vwin._on_ai_free()

    win = app.open_claude_link(); settle(300)
    app.set_theme("dark"); settle(300)
    from tests.ui_audit import light_patches
    check("dark theme: the Claude link window has no light patches", not light_patches(win), str(light_patches(win)[:4]))
    check("dark theme: the Voice Commands window has no light patches", not light_patches(vwin), str(light_patches(vwin)[:4]))
    app.set_theme("light"); settle(200)
    win.on.set(False); win._toggle(); settle(100)
    check("switching off: stops listening, removes the port file, remembers it",
          not app.claude_server.running and not L.port_path().exists() and L.load_settings()["enabled"] == "off")
    app.claude_server.start()
    app._on_close() if hasattr(app, "_on_close") else None
    check("closing the Workbench closes the link", not L.port_path().exists())
    try:
        root.destroy()
    except Exception:
        pass

bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
