"""Build deck/index.html from cards/*.json and evidence/*.json, then print it to PDF.
Usage: python3 deck/build.py  (run from the repo root)."""
import glob, json, os, subprocess, html
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
J = lambda p: json.load(open(os.path.join(R, p)))
cards = [J(p) for p in sorted(glob.glob(os.path.join(R, "cards/*.json")))]
summ, run = J("evidence/summary.json"), J("evidence/run.json")
calp = os.path.join(R, "evidence/calibration.json")
cal = json.load(open(calp)) if os.path.exists(calp) else None
f = summ["funnel"]; built = len(summ["tasks"]); ok = sum(t["ok"] for t in summ["tasks"])
repairs = sum(t["repairs"] for t in summ["tasks"] if t["ok"])
mk = sum(c["mutation"]["killed"] for c in cards); mt = sum(c["mutation"]["total"] for c in cards)
bc = sum(c["breakers"]["caught"] for c in cards); bt = sum(c["breakers"]["total"] for c in cards)
ss = sum(1 for c in cards if c["second_solution"]["passed"])
f2p = sum(c["tests"]["fail_to_pass"] for c in cards)
task_cost = sum(c["cost_usd"] for c in cards)
ledger = run["ledger_total_usd"]; bym = run["by_model"]
nopok = all(set(c["harbor"]["nop_rewards"]) == {0.0} for c in cards)
orok = all(set(c["harbor"]["oracle_rewards"]) == {1.0} for c in cards)

def agent(c):
    k = c.get("calibration")
    if not k: return '<span class="muted">pending</span>'
    if isinstance(k, dict):
        parts = []
        for name, v in k.items():
            if isinstance(v, dict) and "passed" in v and "trials" in v: parts.append(f"{name.split('-')[1] if '-' in name else name} {v['passed']}/{v['trials']}")
            elif isinstance(v, (int, float)): parts.append(f"{name} {v}")
        return "<br>".join(parts) or html.escape(json.dumps(k))[:60]
    return html.escape(str(k))

rows = "".join(f"""<tr><td><b>{c['id']}</b><br><span class=muted>{html.escape(c['title'])}</span></td><td>{c['category']}</td>
<td class=num>{'0.0 x'+str(len(c['harbor']['nop_rewards']))}</td><td class="num ok">{'1.0 x'+str(len(c['harbor']['oracle_rewards']))}</td>
<td class=num>{c['tests']['fail_to_pass']} / {c['tests']['pass_to_pass']}</td>
<td class=num>{c['mutation']['killed']}/{c['mutation']['total']}</td><td class=num>{c['breakers']['caught']}/{c['breakers']['total']}</td>
<td class=ok>{'passes' if c['second_solution']['passed'] else 'fails'}</td><td>{agent(c)}</td><td class=num>{c['cost_usd']:.2f}</td></tr>""" for c in cards)

funnel = [("Ideas generated", f["ideas"]), ("Pass rule filters", f["after_rules"]), ("Shortlisted", f["shortlist"]),
          ("Not already upstream", f["after_upstream"]), ("Chosen for diversity", f["chosen"]), ("Built", built), ("Accepted tasks", ok)]
fmax = f["ideas"]
fun = "".join(f'<div class=frow><div class=flab>{a}</div><div class=fbar style="width:{max(4,b/fmax*100):.0f}%"></div><div class=fval>{b}</div></div>' for a, b in funnel)
model_rows = "".join(f"<tr><td>{m}</td><td class=num>{v['calls']}</td><td class=num>{v['cost_usd']:.2f}</td></tr>" for m, v in bym.items())

def stage(name, file, tool):
    return f'<div class=st><div class=sn>{name}</div><div class=sf>{file}</div><div class=sm>{tool}</div></div>'
arch = "".join(stage(*s) for s in [
 ("prepare", "prepare.py", "Docker: base image, suite x3, API index"),
 ("ideate", "ideate.py", "Opus 5.5: 30 ideas from issues + seeds"),
 ("select", "select.py", "Rules, Haiku upstream check, diversity grid"),
 ("spec", "spec.py", "Opus 5.5: instruction.md, requirements"),
 ("reference patch", "agent.py", "Claude Code: Sonnet 5.5, Opus on retry"),
 ("tests", "spec.py", "Opus 5.5: hidden tests from spec only"),
 ("validate", "gates.py, mutate.py, checks.py, harbor_run.py", "Docker + Harbor gates, judges"),
 ("repair", "build.py", "Opus adjudicator, max 3 per task"),
 ("calibrate", "calibrate.py", "Harbor claude-code: Haiku, Sonnet"),
 ("package, report", "report.py, publish.py", "tasks/, cards/, evidence/, report/")])

cal_note = "Agent pass rates (Harbor claude-code, 3 trials per agent and task)." if cal else "Agent pass rates: calibration run not finished at deck time; shown as pending."
T = open(os.path.join(R, "deck/template.html")).read()
for k, v in dict(ROWS=rows, FUNNEL=fun, ARCH=arch, MODELROWS=model_rows, CALNOTE=cal_note,
    NTASK=ok, NIDEAS=f["ideas"], BUILT=built, F2P=f2p, MK=mk, MT=mt, MPCT=f"{100*mk/mt:.1f}", BC=bc, BT=bt, SS=ss,
    REPAIRS=repairs, TASKCOST=f"{task_cost:.2f}", PERTASK=f"{task_cost/ok:.2f}", LEDGER=f"{ledger:.2f}",
    NOP="0.0" if nopok else "CHECK", ORA="1.0" if orok else "CHECK", CALLS=len(run["calls"]),
    BUILDMIN=f"{run['stage_seconds'].get('build',0)/60:.0f}").items():
    T = T.replace("{{"+k+"}}", str(v))
open(os.path.join(R, "deck/index.html"), "w").write(T)
pdf = os.path.join(R, "deck/submission-deck.pdf")
subprocess.run(["google-chrome", "--headless=new", "--disable-gpu", "--no-sandbox", "--no-pdf-header-footer",
                f"--print-to-pdf={pdf}", "file://" + os.path.join(R, "deck/index.html")], check=True, timeout=120,
               stderr=subprocess.DEVNULL)
print("ok", pdf, os.path.getsize(pdf))
