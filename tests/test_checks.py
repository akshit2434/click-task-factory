from factory.checks import click_names_used, leak_check, name_check, patch_shape

API = "click.Option(name, help) Context ParamType CliRunner invoke"

TEST = '''
import click
from click.testing import CliRunner
from click import Choice, NewThing

def test_x():
    r = CliRunner().invoke(click.command(), [])
    click.Option("a", flag_magic=True)
'''

PATCH = """diff --git a/src/click/core.py b/src/click/core.py
--- a/src/click/core.py
+++ b/src/click/core.py
@@ -1,2 +1,6 @@
+def _hidden_helper(x):
+    return compute_something_very_specific_to_the_solution(x) + 1
+
 class A:
+    def __init__(self):
+        self.secret_state = 1
diff --git a/CHANGES.md b/CHANGES.md
--- a/CHANGES.md
+++ b/CHANGES.md
@@ -1,1 +1,2 @@
+- thing
"""


def test_names_used_include_imports_attrs_and_keywords():
    used = click_names_used(TEST)
    assert {"Choice", "NewThing", "testing", "CliRunner", "command", "Option", "flag_magic"} <= used


def test_name_check_flags_names_not_in_spec_or_api():
    bad = name_check(TEST, "The spec adds Choice behaviour", API)
    assert "NewThing" in bad and "flag_magic" in bad
    assert "Choice" not in bad and "CliRunner" not in bad


def test_name_check_accepts_names_in_spec():
    assert name_check(TEST, "NewThing and flag_magic and Choice and command and testing", API) == []


def test_patch_shape_rules():
    s = patch_shape(PATCH)
    assert s["source_files"] == ["src/click/core.py"] and s["has_changelog"] and not s["has_docs"]
    assert not s["problems"]
    assert patch_shape("")["problems"]
    bad = patch_shape(PATCH + "diff --git a/tests/test_x.py b/tests/test_x.py\n")
    assert any("outside" in p for p in bad["problems"])


def test_leak_check_finds_private_names_paths_and_code():
    spec = "Use _hidden_helper in core.py. Also self.secret_state is set; NewName is public."
    leaks = leak_check(PATCH, spec, ["NewName"], API)
    text = " ".join(leaks)
    assert "_hidden_helper" in text and "secret_state" in text and "core.py" in text


def test_leak_check_allows_declared_public_names():
    patch = PATCH.replace("_hidden_helper", "PublicThing")
    assert not [x for x in leak_check(patch, "Add PublicThing.", ["PublicThing"], API) if "PublicThing" in x]


def test_leak_check_ignores_docs_examples():
    patch = (
        "diff --git a/docs/utils.md b/docs/utils.md\n--- a/docs/utils.md\n+++ b/docs/utils.md\n"
        "@@ -1,1 +1,3 @@\n+def hello_world_example_function(name):\n"
        '+    return click.echo("this long example line is quoted from the docs page")\n'
    )
    spec = 'def hello_world_example_function(name):\n    return click.echo("this long example line is quoted from the docs page")'
    assert leak_check(patch, spec, [], API) == []
