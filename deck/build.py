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

def chip(v, ok):
    return f'<span class="chip {"pass" if ok else "fail"}">{v}</span>'
rows = "".join(f"""<tr><td class=mono>{c['id']}</td><td>{c['category']}</td>
<td>{chip('0.0', False)}<span class=x>x{len(c['harbor']['nop_rewards'])}</span></td><td>{chip('1.0', True)}<span class=x>x{len(c['harbor']['oracle_rewards'])}</span></td>
<td class=num>{c['tests']['fail_to_pass']}</td><td class=num>{c['mutation']['killed']}/{c['mutation']['total']}</td><td class=num>{c['breakers']['caught']}/{c['breakers']['total']}</td>
<td class=num>{'1.0' if c['second_solution']['passed'] else 'fail'}</td><td class=num>{agent(c)}</td><td class=num>${c['cost_usd']:.2f}</td></tr>""" for c in cards)
funnel = [("ideas", f["ideas"]), ("pass rules", f["after_rules"]), ("shortlist", f["shortlist"]),
          ("not upstream", f["after_upstream"]), ("chosen", f["chosen"]), ("built", built), ("accepted", ok)]
fmax = f["ideas"]
fun = "".join(f'<div class=fcol><div class=fv>{b}</div><div class="fb{" last" if i==len(funnel)-1 else ""}" style="height:{max(3,b/fmax*300):.0f}px"></div><div class=fl>{a}</div></div>' for i,(a, b) in enumerate(funnel))
model_rows = "".join(f"<tr><td class=mono>{m}</td><td class=num>{v['calls']}</td><td class=num>${v['cost_usd']:.2f}</td></tr>" for m, v in bym.items())
arch = ""
cal_note = "agent pass: Harbor claude-code, 3 trials per agent" if cal else "agent pass: calibration pending"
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
