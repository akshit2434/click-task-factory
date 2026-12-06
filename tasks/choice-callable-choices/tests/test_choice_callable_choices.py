from __future__ import annotations

import enum

import pytest

import click
from click.shell_completion import ShellComplete
from click.testing import CliRunner

OBJ = {"regions": ["us", "eu"]}


def _regions(ctx):
    return ctx.obj["regions"]


def _region_cli(**opt_attrs):
    @click.command()
    @click.option("--region", type=click.Choice(_regions), **opt_attrs)
    def cli(region):
        click.echo(region)

    return cli


def _sizes(ctx):
    if ctx.params.get("cloud") == "aws":
        return ["t3", "m5"]
    return ["small", "large"]


def _size_cli():
    @click.command()
    @click.option("--cloud", default="gcp", is_eager=True)
    @click.option("--size", type=click.Choice(_sizes))
    def cli(cloud, size):
        click.echo(size)

    return cli


def _complete(cli, args, incomplete, obj=None):
    ctx_args = {} if obj is None else {"obj": obj}
    comp = ShellComplete(cli, ctx_args, "cli", "_CLI_COMPLETE")
    return [item.value for item in comp.get_completions(args, incomplete)]


class Boom(Exception):
    pass


def test_callable_choices_accept_computed_value():
    """R1"""
    result = CliRunner().invoke(_region_cli(), ["--region", "eu"], obj=OBJ)
    assert result.exit_code == 0
    assert result.output == "eu\n"


def test_callable_choices_invalid_value_message():
    """R4"""
    result = CliRunner().invoke(_region_cli(), ["--region", "ap"], obj=OBJ)
    assert result.exit_code == 2
    assert (
        "Error: Invalid value for '--region': 'ap' is not one of 'us', 'eu'."
        in result.output
    )


@pytest.mark.parametrize(
    ("choices", "plural"),
    [(["a"], False), (["a", "b"], True), (["a", "b", "c"], True)],
)
def test_invalid_choice_wording_follows_computed_count(choices, plural):
    """R4: singular wording for one computed choice, plural for more."""
    dynamic = click.Choice(lambda ctx: list(choices))
    msg = dynamic.get_invalid_choice_message("zz", None)
    listed = ", ".join(repr(c) for c in choices)
    if plural:
        assert msg == f"'zz' is not one of {listed}."
    else:
        assert "one of" not in msg
        assert "'zz'" in msg
        assert "'a'" in msg
    with pytest.raises(click.BadParameter) as exc_info:
        dynamic.convert("zz", None, None)
    assert exc_info.value.message == msg


def test_cli_single_computed_choice_uses_singular_wording():
    """R4: one computed choice gives the singular message from the CLI."""
    result = CliRunner().invoke(
        _region_cli(), ["--region", "ap"], obj={"regions": ["us"]}
    )
    assert result.exit_code == 2
    assert "Invalid value for '--region'" in result.output
    assert "'ap'" in result.output
    assert "'us'" in result.output
    assert "is not one of" not in result.output


def test_static_single_choice_uses_singular_wording():
    """Old behaviour: a static Choice with one value uses singular wording."""
    t = click.Choice(["a"])
    msg = t.get_invalid_choice_message("zz", None)
    assert "one of" not in msg
    assert "'a'" in msg


def test_missing_message_uses_computed_choices():
    """Missing value message lists the computed choices."""
    ctx = click.Context(click.Command("cli"), obj=OBJ)
    dynamic = click.Choice(_regions)
    static = click.Choice(["us", "eu"])
    d_msg = dynamic.get_missing_message(click.Option(["--region"], type=dynamic), ctx)
    s_msg = static.get_missing_message(click.Option(["--region"], type=static), ctx)
    assert d_msg == s_msg
    assert "us" in d_msg and "eu" in d_msg


def test_help_shows_computed_choices():
    """R5"""
    result = CliRunner().invoke(_region_cli(), ["--help"], obj=OBJ)
    assert result.exit_code == 0
    assert "--region [us|eu]" in result.output


def test_help_show_choices_false_uses_type_of_computed_choices():
    """R5: show_choices=False shows the type form of the computed choices."""

    @click.command()
    @click.option(
        "--num", type=click.Choice(lambda ctx: ctx.obj["nums"]), show_choices=False
    )
    def cli(num):
        pass

    result = CliRunner().invoke(cli, ["--help"], obj={"nums": [1, 2]})
    assert result.exit_code == 0
    assert "--num [INTEGER]" in result.output


@pytest.mark.parametrize(
    ("args", "exit_code"),
    [
        (["--cloud", "aws", "--size", "m5"], 0),
        (["--size", "m5"], 2),
        (["--size", "large"], 0),
        (["--cloud", "aws", "--size", "large"], 2),
    ],
)
def test_choices_depend_on_earlier_option(args, exit_code):
    """R1, R4"""
    result = CliRunner().invoke(_size_cli(), args)
    assert result.exit_code == exit_code


def test_completion_reads_earlier_option():
    """R6"""
    assert _complete(_size_cli(), ["--cloud", "aws", "--size"], "") == ["t3", "m5"]
    assert _complete(_size_cli(), ["--size"], "") == ["small", "large"]


def test_completion_filters_computed_choices_by_incomplete():
    """R6"""
    assert _complete(_region_cli(), ["--region"], "e", obj=OBJ) == ["eu"]


def test_get_metavar_without_context_returns_none():
    """R7: function is not called, result is None. Static choices unchanged."""

    def fail(ctx):
        raise AssertionError("choices function must not be called")

    t = click.Choice(fail)
    assert t.get_metavar(click.Option(["--x"], type=t), None) is None

    s = click.Choice(["a", "b"])
    assert s.get_metavar(click.Option(["--x"], type=s), None) == "[a|b]"


def test_get_choices_static_returns_tuple():
    """R2, R9"""
    assert click.Choice(["a", "b"]).get_choices(None) == ("a", "b")


@pytest.mark.parametrize(
    "factory",
    [
        lambda: ["a", "b"],
        lambda: (c for c in ["a", "b"]),
        lambda: {"a": 1, "b": 2}.keys(),
    ],
    ids=["list", "generator", "dict-keys"],
)
def test_get_choices_returns_tuple_of_result(factory):
    """R2"""
    t = click.Choice(lambda ctx: factory())
    result = t.get_choices(None)
    assert isinstance(result, tuple)
    assert result == ("a", "b")


def test_get_choices_not_cached():
    """R2"""
    state = {"values": ["a"]}
    t = click.Choice(lambda ctx: state["values"])
    assert t.get_choices(None) == ("a",)
    state["values"] = ["b", "c"]
    assert t.get_choices(None) == ("b", "c")
    assert t.convert("c", None, None) == "c"


def test_none_context_passed_to_function():
    """R8"""
    t = click.Choice(lambda ctx: ["none"] if ctx is None else ["ctx"])
    assert t.get_choices(None) == ("none",)
    assert t.convert("none", None, None) == "none"


@pytest.mark.parametrize(
    ("choices", "case_sensitive", "value", "expected"),
    [
        (["Eu", "us"], False, "EU", "Eu"),
        (["Eu", "us"], True, "Eu", "Eu"),
        ([1, 2], True, "2", 2),
    ],
)
def test_convert_returns_original_choice(choices, case_sensitive, value, expected):
    """R3"""
    t = click.Choice(lambda ctx: choices, case_sensitive=case_sensitive)
    assert t.convert(value, None, None) == expected


def test_cli_default_case_sensitive_rejects_other_case():
    """R3, R4"""
    result = CliRunner().invoke(_region_cli(), ["--region", "EU"], obj=OBJ)
    assert result.exit_code == 2
    assert "'EU' is not one of 'us', 'eu'." in result.output


def test_token_normalize_func_applies_to_computed_choices():
    """R3"""

    @click.command(context_settings={"token_normalize_func": lambda s: s.lower()})
    @click.option("--region", type=click.Choice(lambda ctx: ["eu", "us"]))
    def cli(region):
        click.echo(region)

    result = CliRunner().invoke(cli, ["--region", "EU"])
    assert result.exit_code == 0
    assert result.output == "eu\n"


def test_empty_choices_reject_every_value():
    """R12"""
    t = click.Choice(lambda ctx: [])
    with pytest.raises(click.BadParameter):
        t.convert("anything", None, None)

    result = CliRunner().invoke(
        _region_cli(), ["--region", "us"], obj={"regions": []}
    )
    assert result.exit_code == 2
    assert "Invalid value for '--region'" in result.output


def test_function_exception_propagates():
    """R11"""

    def broken(ctx):
        raise Boom("no config")

    t = click.Choice(broken)
    with pytest.raises(Boom):
        t.get_choices(None)

    @click.command()
    @click.option("--region", type=t)
    def cli(region):
        pass

    with pytest.raises(Boom, match="no config"):
        cli.main(["--region", "us"], standalone_mode=False)


def test_enum_class_is_static_sequence():
    """R9"""

    class Color(enum.Enum):
        RED = "r"
        BLUE = "b"

    t = click.Choice(Color)
    assert t.choices == tuple(Color)
    assert t.get_choices(None) == tuple(Color)
    assert t.convert("RED", None, None) is Color.RED


def test_callable_kept_in_attribute_info_dict_and_repr():
    """R10"""
    t = click.Choice(_regions)
    assert t.choices is _regions
    assert t.to_info_dict()["choices"] is _regions
    assert repr(t) == f"Choice({_regions!r})"


def test_prompt_text_does_not_list_choices():
    """R13"""
    result = CliRunner().invoke(_region_cli(prompt=True), [], input="us\n", obj=OBJ)
    assert result.exit_code == 0
    first = result.output.splitlines()[0]
    assert first.startswith("Region")
    assert "eu" not in first
    assert "(" not in first
    assert result.output.splitlines()[-1] == "us"


@pytest.mark.parametrize(
    ("answers", "prompts", "final"),
    [
        ("eu\n", 1, "eu"),
        ("ap\neu\n", 2, "eu"),
        ("ap\nEU\nus\n", 3, "us"),
    ],
)
def test_prompt_rejects_invalid_answer_and_asks_again(answers, prompts, final):
    """R13: answers outside the computed choices are rejected and re-asked."""
    result = CliRunner().invoke(
        _region_cli(prompt=True), [], input=answers, obj=OBJ
    )
    assert result.exit_code == 0
    assert result.output.count("Region: ") == prompts
    if prompts > 1:
        assert "'ap' is not one of 'us', 'eu'" in result.output
    assert result.output.splitlines()[-1] == final


def test_static_choice_behaviour_unchanged():
    """Old behaviour with a static list."""

    @click.command()
    @click.option("--region", type=click.Choice(["us", "eu"]))
    def cli(region):
        click.echo(region)

    runner = CliRunner()
    assert runner.invoke(cli, ["--region", "us"]).output == "us\n"
    bad = runner.invoke(cli, ["--region", "ap"])
    assert bad.exit_code == 2
    assert (
        "Error: Invalid value for '--region': 'ap' is not one of 'us', 'eu'."
        in bad.output
    )
    assert "--region [us|eu]" in runner.invoke(cli, ["--help"]).output
    t = click.Choice(["us", "eu"])
    assert t.choices == ("us", "eu")
    assert t.to_info_dict()["choices"] == ("us", "eu")
