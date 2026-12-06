from __future__ import annotations

import pytest

import click
from click.testing import CliRunner


INT_MSG = "'abc' is not a valid integer."
OLD_LINE = "Error: Invalid value for '--port': 'abc' is not a valid integer."
NEW_LINE = (
    "Error: Invalid value for '--port' (from env var 'APP_PORT'): "
    "'abc' is not a valid integer."
)


@pytest.fixture
def runner():
    return CliRunner()


def make_serve(context_settings=None, **option_attrs):
    option_attrs.setdefault("envvar", "APP_PORT")

    @click.command(context_settings=context_settings or {})
    @click.option("--port", type=int, **option_attrs)
    def serve(port):
        click.echo(port)

    return serve


def lines(result):
    return result.output.splitlines()


def test_context_attribute_defaults_to_false_on_root():
    """R1"""
    ctx = click.Context(click.Command("c"))
    assert ctx.show_envvar_in_errors is False


@pytest.mark.parametrize("value", [True, False])
def test_context_attribute_accepts_explicit_value(value):
    """R1"""
    ctx = click.Context(click.Command("c"), show_envvar_in_errors=value)
    assert ctx.show_envvar_in_errors is value


@pytest.mark.parametrize("parent_value", [True, False])
def test_child_context_inherits_parent_setting(parent_value):
    """R2"""
    parent = click.Context(click.Group("g"), show_envvar_in_errors=parent_value)
    child = click.Context(click.Command("sub"), parent=parent)
    assert child.show_envvar_in_errors is parent_value


@pytest.mark.parametrize(("parent_value", "child_value"), [(True, False), (False, True)])
def test_child_context_explicit_value_overrides_parent(parent_value, child_value):
    """R2"""
    parent = click.Context(click.Group("g"), show_envvar_in_errors=parent_value)
    child = click.Context(
        click.Command("sub"), parent=parent, show_envvar_in_errors=child_value
    )
    assert child.show_envvar_in_errors is child_value


def test_context_settings_enables_suffix(runner):
    """R3, R4"""
    serve = make_serve({"show_envvar_in_errors": True})
    result = runner.invoke(serve, [], env={"APP_PORT": "abc"})
    assert result.exit_code == 2
    assert NEW_LINE in lines(result)


def test_main_extra_keyword_enables_suffix_and_keeps_message(monkeypatch):
    """R3, R4, R5"""
    monkeypatch.setenv("APP_PORT", "abc")
    serve = make_serve()
    with pytest.raises(click.BadParameter) as exc_info:
        serve.main([], standalone_mode=False, show_envvar_in_errors=True)
    e = exc_info.value
    assert e.message == INT_MSG
    assert e.format_message() == (
        "Invalid value for '--port' (from env var 'APP_PORT'): " + INT_MSG
    )
    assert e.exit_code == 2


def test_command_line_value_has_no_suffix(runner):
    """R6"""
    serve = make_serve({"show_envvar_in_errors": True})
    result = runner.invoke(serve, ["--port", "abc"], env={"APP_PORT": "abc"})
    assert result.exit_code == 2
    assert OLD_LINE in lines(result)
    assert "from env var" not in result.output


def _reject(ctx, param, value):
    raise click.BadParameter("nope")


@pytest.mark.parametrize(
    ("option_attrs", "invoke_kwargs"),
    [
        ({}, {"default_map": {"port": "5"}}),
        ({"default": 5}, {}),
    ],
    ids=["default_map", "default"],
)
def test_non_env_sources_have_no_suffix(runner, option_attrs, invoke_kwargs):
    """R6"""
    serve = make_serve(
        {"show_envvar_in_errors": True}, callback=_reject, **option_attrs
    )
    result = runner.invoke(serve, [], env={"APP_PORT": None}, **invoke_kwargs)
    assert result.exit_code == 2
    assert "Error: Invalid value for '--port': nope" in lines(result)
    assert "from env var" not in result.output


def test_prompt_value_same_as_without_setting(runner):
    """R6"""
    off = runner.invoke(
        make_serve(callback=_reject, prompt=True),
        [],
        input="5\n",
        env={"APP_PORT": None},
    )
    on = runner.invoke(
        make_serve({"show_envvar_in_errors": True}, callback=_reject, prompt=True),
        [],
        input="5\n",
        env={"APP_PORT": None},
    )
    assert on.exit_code == off.exit_code
    assert on.output == off.output
    assert "from env var" not in on.output


def test_setting_off_keeps_old_message(runner):
    """R7"""
    serve = make_serve()
    result = runner.invoke(serve, [], env={"APP_PORT": "abc"})
    assert result.exit_code == 2
    assert OLD_LINE in lines(result)
    assert "from env var" not in result.output


def test_setting_off_with_show_envvar_keeps_old_hint(runner):
    """R7"""
    serve = make_serve(show_envvar=True)
    result = runner.invoke(serve, [], env={"APP_PORT": "abc"})
    assert result.exit_code == 2
    assert "(env var:" in result.output
    assert "from env var" not in result.output


def test_auto_envvar_name_reported(runner):
    """R3, R8"""

    @click.command()
    @click.option("--port", type=int)
    def serve(port):
        pass

    result = runner.invoke(
        serve,
        [],
        auto_envvar_prefix="APP",
        show_envvar_in_errors=True,
        env={"APP_PORT": "abc"},
    )
    assert result.exit_code == 2
    assert NEW_LINE in lines(result)


def test_auto_envvar_name_for_subcommand(runner):
    """R8"""

    @click.group()
    def cli():
        pass

    @cli.command()
    @click.option("--port", type=int)
    def run(port):
        pass

    result = runner.invoke(
        cli,
        ["run"],
        auto_envvar_prefix="APP",
        show_envvar_in_errors=True,
        env={"APP_RUN_PORT": "abc"},
    )
    assert result.exit_code == 2
    assert (
        "Error: Invalid value for '--port' (from env var 'APP_RUN_PORT'): " + INT_MSG
    ) in lines(result)


@pytest.mark.parametrize(
    ("env", "expected"),
    [
        ({"FIRST": "abc", "SECOND": "xyz"}, "FIRST"),
        ({"FIRST": None, "SECOND": "abc"}, "SECOND"),
        ({"FIRST": "", "SECOND": "abc"}, "SECOND"),
    ],
    ids=["first-set", "first-unset", "first-empty"],
)
def test_envvar_list_reports_variable_used(runner, env, expected):
    """R9"""
    serve = make_serve({"show_envvar_in_errors": True}, envvar=["FIRST", "SECOND"])
    result = runner.invoke(serve, [], env=env)
    assert result.exit_code == 2
    assert f"(from env var '{expected}')" in result.output
    other = "SECOND" if expected == "FIRST" else "FIRST"
    assert f"(from env var '{other}')" not in result.output


@pytest.mark.parametrize("custom", [None, ""], ids=["unset", "empty"])
def test_auto_envvar_used_when_explicit_unset_or_empty(runner, custom):
    """R10"""
    serve = make_serve(envvar="CUSTOM")
    result = runner.invoke(
        serve,
        [],
        auto_envvar_prefix="APP",
        show_envvar_in_errors=True,
        env={"CUSTOM": custom, "APP_PORT": "abc"},
    )
    assert result.exit_code == 2
    assert NEW_LINE in lines(result)
    assert "CUSTOM" not in result.output


def test_show_envvar_replaced_by_suffix(runner):
    """R11"""
    serve = make_serve({"show_envvar_in_errors": True}, show_envvar=True)
    result = runner.invoke(serve, [], env={"APP_PORT": "abc"})
    assert result.exit_code == 2
    assert NEW_LINE in lines(result)
    assert "(env var:" not in result.output


def test_explicit_param_hint_unchanged(runner):
    """R12"""

    def cb(ctx, param, value):
        raise click.BadParameter("bad", param_hint="'custom'")

    serve = make_serve({"show_envvar_in_errors": True}, callback=cb)
    result = runner.invoke(serve, [], env={"APP_PORT": "5"})
    assert result.exit_code == 2
    assert "Error: Invalid value for 'custom': bad" in lines(result)
    assert "from env var" not in result.output


def test_missing_parameter_from_env_value_unchanged(runner):
    """R13"""

    def cb(ctx, param, value):
        raise click.MissingParameter()

    off = runner.invoke(make_serve(callback=cb), [], env={"APP_PORT": "5"})
    on = runner.invoke(
        make_serve({"show_envvar_in_errors": True}, callback=cb),
        [],
        env={"APP_PORT": "5"},
    )
    assert on.exit_code == off.exit_code == 2
    assert on.output == off.output
    assert "from env var" not in on.output


def test_argument_suffix(runner):
    """R14"""

    @click.command(context_settings={"show_envvar_in_errors": True})
    @click.argument("src", type=int, envvar="SRC")
    def copy(src):
        pass

    result = runner.invoke(copy, [], env={"SRC": "abc"})
    assert result.exit_code == 2
    assert (
        "Error: Invalid value for 'SRC' (from env var 'SRC'): " + INT_MSG
    ) in lines(result)


def test_callback_error_gets_suffix(runner):
    """R14"""

    def cb(ctx, param, value):
        if value % 2:
            raise click.BadParameter("must be even")
        return value

    serve = make_serve({"show_envvar_in_errors": True}, callback=cb)
    result = runner.invoke(serve, [], env={"APP_PORT": "3"})
    assert result.exit_code == 2
    assert (
        "Error: Invalid value for '--port' (from env var 'APP_PORT'): must be even"
    ) in lines(result)


def test_group_setting_applies_to_subcommand(runner):
    """R2, R3"""

    @click.group(context_settings={"show_envvar_in_errors": True})
    def cli():
        pass

    @cli.command()
    @click.option("--port", type=int, envvar="APP_PORT")
    def run(port):
        pass

    result = runner.invoke(cli, ["run"], env={"APP_PORT": "abc"})
    assert result.exit_code == 2
    assert NEW_LINE in lines(result)


def test_subcommand_false_overrides_group_true(runner):
    """R2"""

    @click.group(context_settings={"show_envvar_in_errors": True})
    def cli():
        pass

    @cli.command(context_settings={"show_envvar_in_errors": False})
    @click.option("--port", type=int, envvar="APP_PORT")
    def run(port):
        pass

    result = runner.invoke(cli, ["run"], env={"APP_PORT": "abc"})
    assert result.exit_code == 2
    assert OLD_LINE in lines(result)
    assert "from env var" not in result.output
