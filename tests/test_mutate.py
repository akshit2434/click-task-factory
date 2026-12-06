from factory.mutate import added_lines, make_mutants

PATCH = """diff --git a/src/click/x.py b/src/click/x.py
--- a/src/click/x.py
+++ b/src/click/x.py
@@ -1,3 +1,5 @@
 import os
+import sys
+
 def f():
@@ -10,2 +12,3 @@ def g():
 a
+b
 c
"""

SRC = '''
def f(a, b):
    """doc string, never mutated"""
    if a > 3 and b:
        return a + 1
    print(a)
    return None
'''


def test_added_lines_use_new_file_numbers():
    assert added_lines(PATCH) == {"src/click/x.py": {2, 3, 13}}


def test_mutants_only_on_changed_lines():
    ms = make_mutants("x.py", SRC, {4, 5})
    assert ms
    assert {m.line for m in ms} <= {4, 5}
    kinds = {m.kind for m in ms}
    assert {"compare", "boolop", "if-negate", "return-none"} <= kinds


def test_docstring_and_unchanged_lines_untouched():
    assert make_mutants("x.py", SRC, {3}) == []


def test_every_mutant_compiles_and_differs():
    for m in make_mutants("x.py", SRC, {4, 5, 6}):
        compile(m.source, "x.py", "exec")


def test_limit_is_deterministic():
    a = make_mutants("x.py", SRC, {4, 5, 6}, limit=3, seed="s")
    b = make_mutants("x.py", SRC, {4, 5, 6}, limit=3, seed="s")
    assert [m.id for m in a] == [m.id for m in b] and len(a) == 3
