import json

from factory.models import Candidate
from factory.package import assemble
from factory.select import banned_reason, distance, jaccard, pick_diverse, score, symbol_hits


def cand(i, cat="parsing", mods=("core.py",), area="Option", levers=("backward_compat",), s=3):
    return Candidate(id=i, title=i, category=cat, modules=list(mods), api_area=area, user_need="n",
                     behaviour="b", issue_refs=[], new_symbols=[], levers=list(levers), demand=s,
                     realism=s, testability=s, difficulty=s, not_upstream_note="")


def test_jaccard_and_distance():
    assert jaccard({"a"}, {"a"}) == 1.0 and jaccard({"a"}, {"b"}) == 0.0
    a = cand("a")
    assert distance(a, a) == 0.0
    b = cand("b", cat="completion", mods=("shell_completion.py",), area="Context", levers=("edge_semantics",))
    assert distance(a, b) == 1.0


def test_pick_diverse_prefers_different_categories():
    pool = [cand("a", s=5), cand("a2", s=5), cand("b", cat="completion", mods=("shell_completion.py",), s=3)]
    chosen = pick_diverse(pool, 2)
    assert {c.category for c in chosen} == {"parsing", "completion"}


def test_banned_topics_use_whole_words():
    c = cand("x")
    c.behaviour = "add mutually exclusive options"
    assert banned_reason(c)
    c.behaviour = "replace the representation of values"  # contains 'repl' but is not 'repl'
    assert banned_reason(c) is None


def test_symbol_hits_finds_whole_words_in_src_only():
    files = {"src/click/core.py": "def show_default(): pass", "docs/x.md": "NewName"}
    assert symbol_hits(["show_default", "NewName", "abc"], files) == {"show_default": ["src/click/core.py"]}


def test_score_caps_difficulty():
    assert score(cand("a", s=5)) == 5 + 5 + 5 + 4


def test_assemble_writes_every_required_file(tmp_path):
    d = assemble(tmp_path / "t", cand=cand("my-task"), instruction_md="text", patch="diff\n",
                 feature_file="test_my_task.py", test_code="def test_a(): pass\n", f2p=["b", "a"], p2p=["c"])
    for rel in ["instruction.md", "task.toml", "environment/Dockerfile", "solution/solve.sh",
                "solution/solution.patch", "tests/test.sh", "tests/test_my_task.py", "tests/harbor_report.py",
                "tests/grade.py", "tests/fail_to_pass.json", "tests/pass_to_pass.json"]:
        assert (d / rel).exists(), rel
    assert json.loads((d / "tests/fail_to_pass.json").read_text()) == ["a", "b"]
    toml = (d / "task.toml").read_text()
    assert "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1" in toml and "click-task-factory/my-task" in toml
    assert "pip install -q -e . pytest==8.4.1" in (d / "environment/Dockerfile").read_text()
    assert "git checkout -q -- tests pyproject.toml" in (d / "tests/test.sh").read_text()
    assert (d / "tests/test.sh").stat().st_mode & 0o111
