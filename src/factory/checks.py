"""Static checks that need no Docker: patch shape, name check, leak check."""
from __future__ import annotations

import ast
import re

from .mutate import added_lines

WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def patch_files(patch: str) -> list[str]:
    return [m.group(1) for m in re.finditer(r"^diff --git a/(\S+) b/", patch, flags=re.M)]


def patch_shape(patch: str) -> dict:
    files = patch_files(patch)
    bad = [f for f in files if not (f.startswith("src/") or f.startswith("docs/") or f == "CHANGES.md")]
    src = [f for f in files if f.startswith("src/click/") and f.endswith(".py")]
    n_added = sum(len(v) for v in added_lines(patch).values())
    n_removed = sum(1 for ln in patch.splitlines() if ln.startswith("-") and not ln.startswith("---"))
    problems = []
    if not patch.strip():
        problems.append("patch is empty")
    if bad:
        problems.append(f"patch touches paths outside src, docs and CHANGES.md: {bad}")
    if not src:
        problems.append("patch changes no source file under src/click")
    return {
        "files": files, "source_files": src, "lines_added": n_added, "lines_removed": n_removed,
        "has_changelog": "CHANGES.md" in files, "has_docs": any(f.startswith("docs/") for f in files),
        "problems": problems,
    }


def click_names_used(test_code: str) -> set[str]:
    """Names a test takes from click: imports, `click.X` chains and keywords of those calls."""
    tree = ast.parse(test_code)
    click_aliases = {"click"}
    imported: set[str] = set()
    used: set[str] = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                if a.name == "click" or a.name.startswith("click."):
                    click_aliases.add(a.asname or a.name.split(".")[0])
                    used.update(a.name.split(".")[1:])
        elif isinstance(n, ast.ImportFrom) and n.module and (
                n.module == "click" or n.module.startswith("click.")):
            used.update(n.module.split(".")[1:])
            for a in n.names:
                used.add(a.name)
                imported.add(a.asname or a.name)
    for n in ast.walk(tree):
        if isinstance(n, ast.Attribute):
            chain = []
            cur: ast.AST = n
            while isinstance(cur, ast.Attribute):
                chain.append(cur.attr)
                cur = cur.value
            if isinstance(cur, ast.Name) and cur.id in click_aliases:
                used.update(chain)
        if isinstance(n, ast.Call):
            f = n.func
            root = f
            while isinstance(root, ast.Attribute):
                root = root.value
            if isinstance(root, ast.Name) and (root.id in click_aliases or root.id in imported):
                used.update(k.arg for k in n.keywords if k.arg)
    used.discard("*")
    return used


def name_check(test_code: str, spec_text: str, api_text: str) -> list[str]:
    """Click names used by tests that are neither in the spec nor in the base public API."""
    allowed = set(WORD.findall(spec_text)) | set(WORD.findall(api_text))
    return sorted(n for n in click_names_used(test_code) if n not in allowed)


def new_identifiers(patch: str) -> set[str]:
    """Names the patch defines in library code (docs examples do not count)."""
    ids: set[str] = set()
    in_src = False
    for line in patch.splitlines():
        if line.startswith("diff --git"):
            in_src = bool(re.match(r"diff --git a/src/\S+\.py ", line))
            continue
        if not in_src or not line.startswith("+") or line.startswith("+++"):
            continue
        s = line[1:].strip()
        for m in re.finditer(r"^(?:async\s+)?(?:def|class)\s+(\w+)", s):
            ids.add(m.group(1))
        for m in re.finditer(r"\bself\.([A-Za-z_]\w*)\s*(?::[^=]+)?=[^=]", s):
            ids.add(m.group(1))
    return {i for i in ids if len(i) >= 4}


def leak_check(patch: str, spec_text: str, public_names: list[str], api_text: str) -> list[str]:
    """Things from the patch that appear in the spec and should not."""
    leaks: list[str] = []
    spec_words = set(WORD.findall(spec_text))
    allowed = {w for n in public_names for w in WORD.findall(n)} | set(WORD.findall(api_text))
    for ident in sorted(new_identifiers(patch)):
        if ident in spec_words and ident not in allowed:
            leaks.append(f"identifier from the patch appears in the spec: {ident}")
    for m in re.finditer(r"(?:src/click/)?\b[a-z_]+\.py\b", spec_text):
        leaks.append(f"file path in the spec: {m.group(0)}")
    flat_spec = re.sub(r"\s+", " ", spec_text)
    in_src = False
    for line in patch.splitlines():
        if line.startswith("diff --git"):
            in_src = bool(re.match(r"diff --git a/src/\S+\.py ", line))
            continue
        if in_src and line.startswith("+") and not line.startswith("+++"):
            s = re.sub(r"\s+", " ", line[1:].strip())
            if len(s) >= 40 and not s.startswith(("#", '"', "'", ".. ", "-", "*")) and s in flat_spec:
                leaks.append(f"line of patch code appears in the spec: {s[:60]}")
    return list(dict.fromkeys(leaks))
