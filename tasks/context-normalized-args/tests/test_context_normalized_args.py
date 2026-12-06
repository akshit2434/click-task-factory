from __future__ import annotations

import pytest

import click
from click.testing import CliRunner


def _example_cli():
    @click.command()
    @click.option("-n", "--name")
    @click.option("--verbose/--quiet", default=False)
    @click.option("-t", "--tag", multiple=True)
    @click.argument("src")
    def cli(name, verbose, tag, src):
        pass

    return cli


def _serve_cli():
    @click.command()
    @click.option("--port", type=int, default=8000)
    @click.option("--host", envvar="APP_HOST")
    @click.option("-v", "--verbose", count=True)
    def serve(port, host, verbose):
        pass

    return serve


def test_to_args_first_example():
    """R1, R3, R4, R5, R8: options in declaration order, then arguments."""
    cli = _example_cli()
    ctx = cli.make_context(
        "cli", ["data.txt", "-t", "a", "--quiet", "-n", "bob", "-t", "b"]
    )
    assert ctx.to_args() == [
        "--name",
        "bob",
        "--quiet",
        "--tag",
        "a",
        "--tag",
        "b",
        "data.txt",
    ]


def test_to_args_default_mode_only_commandline_and_include_defaults(monkeypatch):
    """R1, R2, R7: environment and default values only with include_defaults."""
    monkeypatch.setenv("APP_HOST", "example.org")
    serve = _serve_cli()
    ctx = serve.make_context("serve", ["-vv"])
    assert ctx.to_args() == ["--verbose", "--verbose"]
    assert ctx.to_args(include_defaults=True) == [
        "--port",
        "8000",
        "--host",
        "example.org",
        "--verbose",
        "--verbose",
    ]


def test_include_defaults_is_keyword_only():
    """R2: include_defaults cannot be passed positionally."""
    ctx = _serve_cli().make_context("serve", [])
    with pytest.raises(TypeError):
        ctx.to_args(True)


def test_default_map_values_included_only_with_include_defaults():
    """R2: DEFAULT_MAP source."""
    serve = _serve_cli()
    ctx = serve.make_context("serve", [], default_map={"port": 9000})
    assert ctx.get_parameter_source("port") == click.ParameterSource.DEFAULT_MAP
    assert ctx.to_args() == []
    assert ctx.to_args(include_defaults=True) == ["--port", "9000"]


def test_prompt_values_included_only_with_include_defaults():
    """R2: PROMPT source."""
    seen = {}

    @click.command()
    @click.option("--name", prompt=True)
    @click.pass_context
    def cli(ctx, name):
        seen["plain"] = ctx.to_args()
        seen["all"] = ctx.to_args(include_defaults=True)

    result = CliRunner().invoke(cli, [], input="alice\n")
    assert result.exit_code == 0, result.output
    assert seen["plain"] == []
    assert seen["all"] == ["--name", "alice"]


def test_none_values_left_out_with_include_defaults():
    """R2: a parameter whose value is None is left out."""

    @click.command()
    @click.option("--name")
    @click.option("--level", type=int, default=1)
    def cli(name, level):
        pass

    ctx = cli.make_context("cli", [])
    assert ctx.params["name"] is None
    assert ctx.to_args(include_defaults=True) == ["--level", "1"]


def test_options_before_arguments_in_declaration_order():
    """R3: order does not follow the command line."""
    cmd = click.Command(
        "cli",
        params=[
            click.Argument(["b"]),
            click.Option(["--z"]),
            click.Argument(["a"]),
            click.Option(["--y"]),
        ],
    )
    ctx = cmd.make_context("cli", ["--y", "1", "B", "--z", "2", "A"])
    assert ctx.to_args() == ["--z", "2", "--y", "1", "B", "A"]


@pytest.mark.parametrize(
    ("decls", "given", "expected_name"),
    [
        (("-x",), "-x", "-x"),
        (("-x", "--ex"), "-x", "--ex"),
        (("--aa", "--bb"), "--bb", "--aa"),
        (("-o", "-p"), "-p", "-o"),
        (("-x", "--ex", "dest"), "-x", "--ex"),
    ],
)
def test_option_name_choice(decls, given, expected_name):
    """R4: first '--' name, else first declared name; separate items."""
    cmd = click.Command("cli", params=[click.Option(list(decls))])
    ctx = cmd.make_context("cli", [given, "val"])
    assert ctx.to_args() == [expected_name, "val"]


@pytest.mark.parametrize(
    ("type_", "raw", "expected"),
    [(int, "5", "5"), (float, "1.5", "1.5"), (int, "007", "7")],
)
def test_values_converted_with_str(type_, raw, expected):
    """R4: values are str() of the converted value."""
    cmd = click.Command("cli", params=[click.Option(["--val"], type=type_)])
    ctx = cmd.make_context("cli", ["--val", raw])
    result = ctx.to_args()
    assert result == ["--val", expected]
    assert all(isinstance(item, str) for item in result)


def test_bool_flag_true_without_secondary():
    """R5: True flag is the option name alone."""

    @click.command()
    @click.option("--force", is_flag=True)
    def cli(force):
        pass

    assert cli.make_context("cli", ["--force"]).to_args() == ["--force"]


def test_bool_flag_false_without_secondary_gives_nothing():
    """R5: False flag with no secondary name is omitted."""

    @click.command()
    @click.option("--force", is_flag=True)
    def cli(force):
        pass

    ctx = cli.make_context("cli", [])
    assert ctx.params["force"] is False
    assert ctx.to_args(include_defaults=True) == []


@pytest.mark.parametrize(
    ("given", "expected"),
    [(["--c"], ["--a"]), (["--d"], ["--b"]), (["--b"], ["--b"])],
)
def test_bool_flag_uses_first_primary_or_first_secondary(given, expected):
    """R5: False uses the first secondary name."""

    @click.command()
    @click.option("--a/--b", "--c/--d", "flag")
    def cli(flag):
        pass

    assert cli.make_context("cli", given).to_args() == expected


def test_bool_flag_default_false_with_secondary_include_defaults():
    """R5: default False with secondary name is written as that name."""
    cli = _example_cli()
    ctx = cli.make_context("cli", ["x"])
    assert ctx.to_args(include_defaults=True) == ["--quiet", "x"]


@pytest.mark.parametrize(
    ("given", "expected"),
    [(["--upper"], ["--upper"]), (["--lower"], ["--lower"])],
)
def test_shared_name_flag_value_options(given, expected):
    """R6: only the option whose flag_value equals the value is written."""

    @click.command()
    @click.option("--upper", "mode", flag_value="upper")
    @click.option("--lower", "mode", flag_value="lower")
    def cli(mode):
        pass

    assert cli.make_context("cli", given).to_args() == expected


def test_flag_value_option_not_matching_gives_nothing():
    """R6: value different from flag_value gives nothing."""

    @click.command()
    @click.option("--fast", "speed", flag_value="fast", default="slow")
    def cli(speed):
        pass

    ctx = cli.make_context("cli", [])
    assert ctx.params["speed"] == "slow"
    assert ctx.to_args(include_defaults=True) == []
    assert cli.make_context("cli", ["--fast"]).to_args() == ["--fast"]


def test_count_zero_gives_nothing_and_count_repeats():
    """R7."""
    serve = _serve_cli()
    ctx = serve.make_context("serve", ["--port", "1"])
    assert ctx.params["verbose"] == 0
    assert ctx.to_args(include_defaults=True) == ["--port", "1"]
    ctx = serve.make_context("serve", ["-vvv"])
    assert ctx.to_args() == ["--verbose"] * 3


def test_multiple_empty_tuple_gives_nothing():
    """R8."""

    @click.command()
    @click.option("--tag", multiple=True)
    def cli(tag):
        pass

    ctx = cli.make_context("cli", [])
    assert ctx.params["tag"] == ()
    assert ctx.to_args(include_defaults=True) == []


def test_option_nargs_two():
    """R9: name followed by all values."""

    @click.command()
    @click.option("--point", nargs=2, type=int)
    def cli(point):
        pass

    ctx = cli.make_context("cli", ["--point", "1", "2"])
    assert ctx.to_args() == ["--point", "1", "2"]


def test_option_nargs_two_multiple():
    """R8, R9: repeats per item."""

    @click.command()
    @click.option("--pair", nargs=2, multiple=True)
    def cli(pair):
        pass

    ctx = cli.make_context("cli", ["--pair", "a", "b", "--pair", "c", "d"])
    assert ctx.to_args() == ["--pair", "a", "b", "--pair", "c", "d"]


@pytest.mark.parametrize(
    ("nargs", "given", "expected"),
    [
        (-1, ["x", "y", "z"], ["x", "y", "z"]),
        (-1, [], []),
        (2, ["p", "q"], ["p", "q"]),
    ],
)
def test_argument_nargs_items(nargs, given, expected):
    """R10: each item is its own entry; empty tuple gives nothing."""

    @click.command()
    @click.argument("items", nargs=nargs)
    def cli(items):
        pass

    ctx = cli.make_context("cli", given)
    assert ctx.to_args() == expected
    assert ctx.to_args(include_defaults=True) == expected


def test_argument_starting_with_dash_written_as_is():
    """R10: no '--' separator is added."""

    @click.command()
    @click.argument("src")
    def cli(src):
        pass

    ctx = cli.make_context("cli", ["--", "-weird"])
    assert ctx.to_args() == ["-weird"]


def test_help_and_unexposed_params_never_included():
    """R11: help option and expose_value=False are left out."""

    @click.command()
    @click.option("--secret", expose_value=False)
    @click.option("--name")
    def cli(name):
        pass

    ctx = cli.make_context("cli", ["--secret", "s", "--name", "n"])
    assert ctx.to_args() == ["--name", "n"]
    assert ctx.to_args(include_defaults=True) == ["--name", "n"]


def test_unexposed_params_with_defaults_never_included():
    """R11: expose_value=False option and argument with defaults are left out in both modes."""
    cmd = click.Command(
        "cli",
        params=[
            click.Option(["--secret"], expose_value=False, default="s"),
            click.Option(["--name"], default="d"),
            click.Argument(["extra"], expose_value=False, required=False, default="e"),
        ],
    )
    ctx = cmd.make_context("cli", [])
    assert ctx.to_args() == []
    assert ctx.to_args(include_defaults=True) == ["--name", "d"]

    ctx = cmd.make_context("cli", ["--secret", "x", "--name", "n", "pos"])
    assert ctx.to_args() == ["--name", "n"]
    assert ctx.to_args(include_defaults=True) == ["--name", "n"]


@pytest.mark.filterwarnings("ignore::UserWarning")
def test_unexposed_option_sharing_name_with_exposed_option_not_included():
    """R11: an unexposed option is left out even when its name is in ctx.params."""
    cmd = click.Command(
        "cli",
        params=[
            click.Option(["--alias", "name"], expose_value=False),
            click.Option(["--name"]),
        ],
    )
    ctx = cmd.make_context("cli", ["--name", "n"])
    assert ctx.params == {"name": "n"}
    assert ctx.to_args() == ["--name", "n"]
    assert ctx.to_args(include_defaults=True) == ["--name", "n"]


def test_extra_args_not_included():
    """R11: ctx.args is never included."""

    @click.command(context_settings={"allow_extra_args": True})
    @click.option("--x")
    def cli(x):
        pass

    ctx = cli.make_context("cli", ["--x", "1", "extra"])
    assert ctx.args == ["extra"]
    assert ctx.to_args() == ["--x", "1"]


def test_group_and_subcommand_contexts_are_separate():
    """R11: parent, subcommands and info_name are never included."""

    @click.group()
    @click.option("--debug", is_flag=True)
    def grp(debug):
        pass

    @grp.command()
    @click.option("--n")
    def run(n):
        pass

    ctx = grp.make_context("grp", ["--debug", "run", "--n", "1"])
    assert ctx.to_args() == ["--debug"]
    sub_ctx = run.make_context("run", ["--n", "1"], parent=ctx)
    assert sub_ctx.to_args() == ["--n", "1"]


def test_unparsed_context_returns_empty_list():
    """R12."""
    ctx = click.Context(_example_cli())
    assert ctx.to_args() == []
    assert ctx.to_args(include_defaults=True) == []


def test_to_args_has_no_side_effects_and_returns_new_list():
    """R13."""

    @click.command(context_settings={"allow_extra_args": True})
    @click.option("-t", "--tag", multiple=True)
    def cli(tag):
        pass

    ctx = cli.make_context("cli", ["-t", "a", "rest"])
    params_before = dict(ctx.params)
    args_before = list(ctx.args)
    first = ctx.to_args()
    first.append("junk")
    assert ctx.to_args() == ["--tag", "a"]
    assert ctx.to_args(include_defaults=True) == ["--tag", "a"]
    assert ctx.params == params_before
    assert ctx.args == args_before
    assert ctx.get_parameter_source("tag") == click.ParameterSource.COMMANDLINE


def test_invocation_unchanged_when_feature_not_used():
    """R13: normal parsing and invocation behave as before."""

    @click.command()
    @click.option("-n", "--name")
    @click.option("--verbose/--quiet", default=False)
    @click.option("-t", "--tag", multiple=True)
    @click.argument("src")
    def cli(name, verbose, tag, src):
        click.echo(f"{name}|{verbose}|{','.join(tag)}|{src}")

    result = CliRunner().invoke(
        cli, ["data.txt", "-t", "a", "--quiet", "-n", "bob", "-t", "b"]
    )
    assert result.exit_code == 0
    assert result.output == "bob|False|a,b|data.txt\n"
