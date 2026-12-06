"""Build the submission deck and form texts from the repo's data.

Run from anywhere:  python3 deck/build.py [--no-shots]
Reads   cards/*.json, evidence/summary.json, evidence/selection.json, evidence/cost-ledger.jsonl,
        evidence/calibration.json (optional), report/*.html (screenshots)
Writes  deck/index.html, deck/submission-deck.pdf, deck/img/*.png, docs/submission-texts.md
A value that is not final yet is drawn as a dashed "pending" placeholder, never invented."""
import glob, html, json, os, subprocess, sys
from collections import defaultdict

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(R, "deck")
CHROME = "google-chrome"
J = lambda p: json.load(open(os.path.join(R, p)))
E = html.escape

# ---------- data ----------
cards = [json.load(open(p)) for p in sorted(glob.glob(os.path.join(R, "cards/*.json")))]
summ = J("evidence/summary.json")
sel = J("evidence/selection.json")
calp = os.path.join(R, "evidence/calibration.json")
cal_file = json.load(open(calp)) if os.path.exists(calp) else {}

ledger, by_model, by_kind = 0.0, defaultdict(float), defaultdict(float)
for line in open(os.path.join(R, "evidence/cost-ledger.jsonl")):
    try:
        x = json.loads(line)
    except ValueError:
        continue
    c = float(x.get("cost_usd") or 0)
    ledger += c
    by_model[x.get("model", "other")] += c
    by_kind[x.get("kind", "other")] += c

f = summ["funnel"]
built = len(summ["tasks"])
ok_ids = [t["id"] for t in summ["tasks"] if t["ok"]]
n_ok = len(cards)
repairs = sum(t["repairs"] for t in summ["tasks"] if t["ok"])
manual = sum(len(c.get("manual_fixes") or []) for c in cards)
mk = sum(c["mutation"]["killed"] for c in cards); mt = sum(c["mutation"]["total"] for c in cards)
bc = sum(c["breakers"]["caught"] for c in cards); bt = sum(c["breakers"]["total"] for c in cards)
ss = sum(1 for c in cards if c["second_solution"]["passed"])
f2p = sum(c["tests"]["fail_to_pass"] for c in cards)
p2p = min(c["tests"]["pass_to_pass"] for c in cards)
main_cost = sum(c["cost_usd"] for c in cards)
nop_ok = all(c["harbor"]["nop_rewards"] and set(c["harbor"]["nop_rewards"]) == {0.0} for c in cards)
ora_ok = all(c["harbor"]["oracle_rewards"] and set(c["harbor"]["oracle_rewards"]) == {1.0} for c in cards)
runs = min(len(c["harbor"]["oracle_rewards"]) for c in cards)
ids = sel["grid"]["ids"]; M = sel["grid"]["matrix"]
acc = [ids.index(c["id"]) for c in cards if c["id"] in ids]
min_dist = min(M[a][b] for a in acc for b in acc if a < b) if len(acc) > 1 else None
cats = len({c["category"] for c in cards})

def calib(c):
    """{model short name: pass_at_1} or None when calibration is not final."""
    k = c.get("calibration") or cal_file.get(c["id"])
    if not k:
        return None
    out = {}
    for name, v in k.items():
        if isinstance(v, dict) and "pass_at_1" in v:
            out[name.split(":")[-1].replace("claude-", "").replace("-5-5", " 5.5")] = v["pass_at_1"]
    return out or None

# Founder decision (6 Dec): agent calibration stays in the repo report and README, not in the deck or form texts.
SHOW_AGENTS = "--show-agents" in sys.argv
CAL_FINAL = SHOW_AGENTS and all(calib(c) for c in cards)
PEND = '<span class="pend">pending</span>'
def money(v): return f"${v:,.2f}"

# ---------- screenshots of the real HTML report ----------
def shot(url, out, w, h, crop):
    tmp = out + ".full.png"
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-sandbox", f"--window-size={w},{h}",
                    "--force-device-scale-factor=2", "--hide-scrollbars", f"--screenshot={tmp}", url],
                   check=True, timeout=90, stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
    from PIL import Image
    Image.open(tmp).crop(crop).save(out, optimize=True)
    os.remove(tmp)

# ---------- fragments ----------
def chip(v, ok): return f'<span class="chip {"pass" if ok else "fail"}">{v}</span>'

rows = []
for c in cards:
    cb = calib(c)
    agent = " ".join(f'<span class="ag">{m} <b>{v:.2f}</b></span>' for m, v in cb.items()) if cb else PEND
    nop = chip("0.0", False) if set(c["harbor"]["nop_rewards"]) == {0.0} else E(str(c["harbor"]["nop_rewards"]))
    ora = chip("1.0", True) if set(c["harbor"]["oracle_rewards"]) == {1.0} else E(str(c["harbor"]["oracle_rewards"]))
    rows.append(f"""<tr><td><div class="tid">{c['id']}</div><div class="tt">{E(c['title'])}</div></td>
<td>{nop}</td><td>{ora}</td><td class=n>{c['tests']['fail_to_pass']}</td>
<td class=n>{c['mutation']['killed']}<i>/{c['mutation']['total']}</i></td><td class=n>{c['breakers']['caught']}<i>/{c['breakers']['total']}</i></td>
<td>{chip('1.0', True) if c['second_solution']['passed'] else chip('fail', False)}</td>{'<td>'+agent+'</td>' if CAL_FINAL else ''}<td class=n>{money(c['cost_usd'])}</td></tr>""")
ROWS = "".join(rows)

funnel = [("ideas", f["ideas"]), ("pass rules", f["after_rules"]), ("shortlist", f["shortlist"]),
          ("not upstream", f["after_upstream"]), ("chosen", f["chosen"]), ("built", built), ("accepted", n_ok)]
FUNNEL = "".join(
    f'<div class="fc"><div class="in"><div class="fv{" acc" if i == len(funnel) - 1 else ""}">{b}</div>'
    f'<div class="fbar{" acc" if i == len(funnel) - 1 else ""}" style="height:{max(4, b / f["ideas"] * 300):.0f}px"></div>'
    f'<div class="flb">{a}</div></div></div>' for i, (a, b) in enumerate(funnel))

PKGS = "".join(
    f'<div class="pk"><div class="pkg"><span class="chip pass sm">1.0</span></div><div class="pkc">{E(c["category"])}</div>'
    f'<div class="pki">{c["id"]}</div><div class="pkf">{"<br>".join(E(p.replace("src/click/", "")) for p in c["patch"]["files"] if p.startswith("src/"))}</div></div>'
    for c in cards)

tot_m = sum(by_model.values()) or 1
MODELBARS = "".join(
    f'<div class="mb"><div class="mbl mono">{m}</div><div class="mbt"><div class="mbf" style="width:{v / tot_m * 100:.1f}%"></div></div><div class="mbv n">{money(v)}</div></div>'
    for m, v in sorted(by_model.items(), key=lambda kv: -kv[1]))


# ---------- the example task: strongest by tests and mutation, never the smallest patch ----------
import re
def strength(c):
    return c["tests"]["fail_to_pass"] * (c["mutation"]["killed"] / max(1, c["mutation"]["total"])) * min(c["patch"]["lines_added"], 150)
cands = [c for c in cards if c["id"] != "no-color-force-color-env"] or cards
H = max(cands, key=strength)
ins = open(os.path.join(R, "tasks", H["id"], "instruction.md")).read()
paras = [p.strip() for p in ins.split("\n\n") if p.strip() and not p.startswith(("#", "```", "Related"))]
first = lambda p: re.split(r"(?<=[.;])\s", p, maxsplit=1)[0]
def md(t): return re.sub(r"`([^`]+)`", r'<code>\1</code>', E(t))
HERO_ASK = md(first(paras[0])) + " " + md(first(paras[1]))
m = re.search(r"```python\n(.*?)```", ins, re.S)
code_lines = (m.group(1).rstrip().split("\n") if m else [])[:11]
HERO_CODE = "\n".join((f'<span class="m">{E(l)}</span>' if l.lstrip().startswith("#") else E(l)) for l in code_lines)
src_files = [p for p in H["patch"]["files"] if p.startswith("src/")]

# ---------- agent calibration (only when the data exists) ----------
agent_rows, spread = "", ""
if CAL_FINAL:
    per = defaultdict(list)
    for c in cards:
        for mname, v in calib(c).items():
            per[mname].append(v)
    spread = "".join(f'<div><div class="big">{sum(v)/len(v):.2f}</div><div class="lead" style="margin-top:16px">{E(mname)}, mean pass@1</div></div>' for mname, v in per.items())
    diff = [c for c in cards if len(set(calib(c).values())) > 1]
    agent_rows = "".join(f'<tr><td class="tid">{c["id"]}</td>' + "".join(f'<td class=n>{v:.2f}</td>' for v in calib(c).values()) + "</tr>" for c in (diff or cards))
    agent_head = "".join(f"<th>{E(mname)}</th>" for mname in per)

if "--no-shots" not in sys.argv:
    os.makedirs(os.path.join(D, "img"), exist_ok=True)
    rep = "file://" + os.path.join(R, "report")
    shot(rep + f"/tasks/{H['id']}.html", os.path.join(D, "img/report-checks.png"), 1180, 800, (40, 300, 1560, 1320))


V = dict(
    NTASK=n_ok, NIDEAS=f["ideas"], BUILT=built, DROPPED=built - n_ok, F2P=f2p, P2P=f"{p2p:,}",
    MK=mk, MT=mt, MPCT=f"{100 * mk / mt:.0f}", BC=bc, BT=bt, SS=ss, REPAIRS=repairs, MANUAL=manual,
    RUNS=runs, NOP="0.0" if nop_ok else "check", ORA="1.0" if ora_ok else "check",
    MAIN=money(main_cost), PERTASK=money(main_cost / n_ok), ALL=money(ledger),
    CALCOST=money(by_kind.get("calibration", 0)), CATS=cats,
    MINDIST=f"{min_dist:.2f}" if min_dist is not None else "n/a",
    CALNOTE="pass@1, 3 trials, Harbor claude-code" if CAL_FINAL else "agent pass@1: calibration still running",
    ROWS=ROWS, FUNNEL=FUNNEL, PKGS=PKGS, MODELBARS=MODELBARS,
    HID=H["id"], HTITLE=E(H["title"]), HASK=HERO_ASK, HCODE=HERO_CODE, HFILES=len(H["patch"]["files"]),
    HSRC=", ".join(E(p.replace("src/click/", "")) for p in src_files), HADD=H["patch"]["lines_added"],
    HF2P=H["tests"]["fail_to_pass"], HP2P=f'{H["tests"]["pass_to_pass"]:,}', HMK=H["mutation"]["killed"], HMT=H["mutation"]["total"],
    HBC=H["breakers"]["caught"], HBT=H["breakers"]["total"], HSS="1.0" if H["second_solution"]["passed"] else "fail",
    HAGENT=(" &middot; ".join(f"{E(k)} {v:.2f}" for k, v in calib(H).items()) if CAL_FINAL else ""),
    SPREAD=spread, AGROWS=agent_rows, AGHEAD=(agent_head if CAL_FINAL else ""),
)

T = open(os.path.join(D, "template.html")).read()
T = re.sub(r"<!--IFCAL-->(.*?)<!--ENDCAL-->", (lambda mm: mm.group(1)) if CAL_FINAL else "", T, flags=re.S)
T = re.sub(r"<!--IFNOCAL-->(.*?)<!--ENDNOCAL-->", "" if CAL_FINAL else (lambda mm: mm.group(1)), T, flags=re.S)
for k, v in V.items():
    T = T.replace("{{" + k + "}}", str(v))
import base64
T = re.sub(r'src="(img/[^"]+\.png)"', lambda mm: 'src="data:image/png;base64,' + base64.b64encode(open(os.path.join(D, mm.group(1)), "rb").read()).decode() + '"', T)
assert "{{" not in T, T[T.index("{{"):T.index("{{") + 30]
open(os.path.join(D, "index.html"), "w").write(T)
pdf = os.path.join(D, "submission-deck.pdf")
subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-sandbox", "--no-pdf-header-footer", "--virtual-time-budget=15000", "--run-all-compositor-stages-before-draw",
                f"--print-to-pdf={pdf}", "file://" + os.path.join(D, "index.html")],
               check=True, timeout=120, stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL)

# ---------- form texts ----------
cal_txt = ""
if CAL_FINAL:
    rates = defaultdict(list)
    for c in cards:
        for m, v in calib(c).items():
            rates[m].append(v)
    cal_txt = " Agent pass@1 (Claude Code): " + ", ".join(f"{m} {sum(v) / len(v):.2f}" for m, v in rates.items()) + "."
brief = (
    f"click task factory reads pallets/click 8.5.1 (commit cf19179e) and generates feature-development tasks for AI coding agents "
    f"as Harbor 0.25 packages: issue-style instruction, reference patch, hidden tests, Docker environment. Stages: prepare, ideate "
    f"(ideas from real click issues), select (rule filters, check against click main, diversity grid), spec, reference patch by "
    f"Claude Code, tests written from the spec only, validate, repair, calibrate, report. A task is kept only if real runs prove it: "
    f"feature tests fail before and pass after the patch, existing tests stay green, Harbor nop 0.0 and oracle 1.0 ({runs} runs each), "
    f"lint and leak checks, changed-line mutation testing, breaker patches, and a second independent solution scoring 1.0. "
    f"Results: {f['ideas']} ideas, {built} built, {n_ok} accepted; {f2p} feature tests; {mk}/{mt} mutants killed; {bc}/{bt} breakers "
    f"caught; {ss}/{n_ok} second solutions pass; {repairs} automatic repairs, {manual} manual fixes.{cal_txt} About "
    f"{money(main_cost / n_ok)} of API calls per validated task. Every model call is cached, so judges can re-run it free.")
stack = (
    "Language: Python 3.12 (uv, Typer, Rich, Pydantic, Jinja2, Anthropic SDK). Target repo: pallets/click 8.5.1. Evaluation: Harbor "
    "0.25.0 (task format, nop and oracle agents, lint, claude-code agent), Docker (python:3.12-slim task images), git, pytest 8.4.1, "
    "ruff. Mutation testing: our own AST-based changed-line mutator (mutate.py), no external mutation library. Models (Anthropic API): "
    "claude-opus-5-5 for ideas, specs, hidden tests, breakers, repair adjudicator and judge A, and Claude Code patches for hard or "
    "repaired tasks; claude-sonnet-5-5 for Claude Code reference patches and the second solution, judge B, failure triage and agent "
    "calibration; claude-haiku-5-5 for the upstream check, mutant triage and agent calibration. Claude Code 2.1 headless runs the "
    "coding agent. Replay cache of every model and agent call keyed by request hash; cost ledger in evidence/. Static HTML report via "
    "Jinja2. No agent framework.")
for name, t in (("brief", brief), ("stack", stack)):
    assert len(t) < 1024, f"{name} is {len(t)} characters"
open(os.path.join(R, "docs/submission-texts.md"), "w").write(
    "# Submission form texts\n\nGenerated by `deck/build.py` from the repo data. Plain text, paste as is. Counts are characters.\n\n"
    f"## Prototype brief ({len(brief)} characters)\n\n{brief}\n\n## Technology stack ({len(stack)} characters)\n\n{stack}\n")

print(f"pdf {pdf} {os.path.getsize(pdf)} bytes | brief {len(brief)} | stack {len(stack)} | calibration final: {CAL_FINAL}")
print(f"all spend {money(ledger)} | main run (accepted tasks) {money(main_cost)} | mutants {mk}/{mt} | breakers {bc}/{bt}")
