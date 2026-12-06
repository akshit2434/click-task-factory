"""Changed-line mutation testing: small code changes on the lines a patch added.

Each mutant changes one operator, constant, condition or statement. The feature tests should
fail on it. Mutants that survive are listed, since they point to behaviour the tests miss
(or to a change that makes no difference).
"""
from __future__ import annotations

import ast
import copy
import random
import re
from dataclasses import dataclass

CMP_SWAP = {
    ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.Lt: ast.GtE, ast.LtE: ast.Gt, ast.Gt: ast.LtE,
    ast.GtE: ast.Lt, ast.Is: ast.IsNot, ast.IsNot: ast.Is, ast.In: ast.NotIn, ast.NotIn: ast.In,
}
BIN_SWAP = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.FloorDiv, ast.FloorDiv: ast.Mult}


@dataclass
class Mutant:
    id: str
    file: str
    line: int
    kind: str
    before: str
    after: str
    source: str


def added_lines(patch: str) -> dict[str, set[int]]:
    """{path: {new line numbers added}} for every file in a unified diff."""
    out: dict[str, set[int]] = {}
    path = None
    new_no = 0
    for line in patch.splitlines():
        if line.startswith("+++ "):
            p = line[4:].strip()
            path = p[2:] if p.startswith("b/") else p
            out.setdefault(path, set())
        elif line.startswith("@@"):
            m = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", line)
            new_no = int(m.group(1)) if m else 0
        elif path and line.startswith("+") and not line.startswith("+++"):
            out[path].add(new_no)
            new_no += 1
        elif path and line.startswith(" "):
            new_no += 1
    return out


def _skip_nodes(tree: ast.AST) -> set[int]:
    """ids of nodes we never mutate: docstrings and type annotations."""
    skip: set[int] = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Module)):
            body = n.body
            if body and isinstance(body[0], ast.Expr) and isinstance(
                    getattr(body[0], "value", None), ast.Constant):
                skip.update(id(x) for x in ast.walk(body[0]))
        if isinstance(n, ast.arg) and n.annotation is not None:
            skip.update(id(x) for x in ast.walk(n.annotation))
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.returns is not None:
            skip.update(id(x) for x in ast.walk(n.returns))
        if isinstance(n, ast.AnnAssign):
            skip.update(id(x) for x in ast.walk(n.annotation))
    return skip


def _sites(tree: ast.AST, lines: set[int]) -> list[tuple[int, str]]:
    """(index in ast.walk order, kind) of every mutable node on a changed line."""
    skip = _skip_nodes(tree)
    sites: list[tuple[int, str]] = []
    for idx, n in enumerate(ast.walk(tree)):
        ln = getattr(n, "lineno", None)
        if ln is None or ln not in lines or id(n) in skip:
            continue
        if isinstance(n, ast.Compare) and type(n.ops[0]) in CMP_SWAP:
            sites.append((idx, "compare"))
        elif isinstance(n, ast.BoolOp):
            sites.append((idx, "boolop"))
        elif isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.Not):
            sites.append((idx, "not"))
        elif isinstance(n, ast.If):
            sites.append((idx, "if-negate"))
        elif isinstance(n, ast.Constant) and isinstance(n.value, bool):
            sites.append((idx, "bool-const"))
        elif isinstance(n, ast.Constant) and isinstance(n.value, int) and not isinstance(
                n.value, bool):
            sites.append((idx, "int-const"))
        elif isinstance(n, ast.Return) and n.value is not None and not (
                isinstance(n.value, ast.Constant) and n.value.value is None):
            sites.append((idx, "return-none"))
        elif isinstance(n, ast.BinOp) and type(n.op) in BIN_SWAP:
            sites.append((idx, "binop"))
        elif isinstance(n, ast.Expr) and isinstance(n.value, ast.Call):
            sites.append((idx, "drop-call"))
        elif isinstance(n, ast.AugAssign):
            sites.append((idx, "drop-augassign"))
    return sites


def _apply(tree: ast.AST, idx: int, kind: str) -> ast.AST:
    tree = copy.deepcopy(tree)
    target = list(ast.walk(tree))[idx]
    if kind == "compare":
        target.ops[0] = CMP_SWAP[type(target.ops[0])]()
    elif kind == "boolop":
        target.op = ast.Or() if isinstance(target.op, ast.And) else ast.And()
    elif kind == "not":
        target.op = ast.UAdd()  # `not x` becomes `+x`, i.e. truthiness no longer flipped
    elif kind == "if-negate":
        target.test = ast.UnaryOp(op=ast.Not(), operand=target.test)
    elif kind == "bool-const":
        target.value = not target.value
    elif kind == "int-const":
        target.value = target.value + 1
    elif kind == "return-none":
        target.value = ast.Constant(value=None)
    elif kind == "binop":
        target.op = BIN_SWAP[type(target.op)]()
    elif kind in ("drop-call", "drop-augassign"):
        # turn the statement into `pass` in place
        new = ast.Pass()
        for fld in ("lineno", "col_offset", "end_lineno", "end_col_offset"):
            setattr(new, fld, getattr(target, fld, 0))
        target.__class__ = ast.Pass
        target.__dict__.clear()
        target.__dict__.update(new.__dict__)
    ast.fix_missing_locations(tree)
    return tree


def make_mutants(path: str, source: str, lines: set[int], limit: int = 60, seed: str = "") -> list[Mutant]:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    seen = {ast.unparse(tree)}
    src_lines = source.splitlines()
    out: list[Mutant] = []
    for idx, kind in _sites(tree, lines):
        try:
            mutated = _apply(tree, idx, kind)
            text = ast.unparse(mutated)
            compile(text, path, "exec")
        except Exception:
            continue
        if text in seen:
            continue
        seen.add(text)
        node = list(ast.walk(tree))[idx]
        ln = node.lineno
        after_node = list(ast.walk(mutated))[idx]
        try:
            after = ast.unparse(after_node).splitlines()[0]
        except Exception:
            after = kind
        out.append(Mutant(
            id=f"{path}:{ln}:{kind}:{idx}", file=path, line=ln, kind=kind,
            before=src_lines[ln - 1].strip() if ln - 1 < len(src_lines) else "",
            after=after[:160], source=text))
    if len(out) > limit:
        rnd = random.Random(seed or path)
        out = sorted(rnd.sample(out, limit), key=lambda m: (m.file, m.line, m.id))
    return out
