"""reward = 0.0 if any pass_to_pass test fails, else the share of fail_to_pass tests that pass."""
import json
import sys


def compute(report, f2p, p2p):
    def ok(name):
        return report.get(name) == "passed"

    if not all(ok(n) for n in p2p):
        return 0.0
    return sum(ok(n) for n in f2p) / len(f2p)


def main():
    report = {}
    for path in sys.argv[1:]:  # one report per pytest process; a missing file counts as no results
        try:
            report.update(json.load(open(path)))
        except (OSError, ValueError):
            pass
    f2p = json.load(open("/tests/fail_to_pass.json"))
    p2p = json.load(open("/tests/pass_to_pass.json"))
    reward = compute(report, f2p, p2p)
    n_f = sum(report.get(n) == "passed" for n in f2p)
    n_p = sum(report.get(n) == "passed" for n in p2p)
    print(f"f2p {n_f}/{len(f2p)}  p2p {n_p}/{len(p2p)}  reward {reward}")
    open("/logs/verifier/reward.txt", "w").write(str(reward))


if __name__ == "__main__":
    main()
