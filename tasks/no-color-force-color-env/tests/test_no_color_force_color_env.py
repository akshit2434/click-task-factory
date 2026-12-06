from __future__ import annotations

import io

import pytest

import click

STYLED = "\x1b[31mhi\x1b[0m"
PLAIN = "hi"

NON_EMPTY_VALUES = ["1", "0", "false", "no", "yes", " "]


class TTYBuffer(io.StringIO):
    """An in-memory stream that reports itself as a terminal."""

    def isatty(self):
        return True


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.delenv("FORCE_COLOR", raising=False)


def emit(file, **kwargs):
    click.secho("hi", fg="red", file=file, **kwargs)
    return file.getvalue()


@pytest.mark.parametrize("value", NON_EMPTY_VALUES)
def test_no_color_strips_styles_on_terminal(monkeypatch, value):
    """R1, R9"""
    monkeypatch.setenv("NO_COLOR", value)
    assert emit(TTYBuffer()) == PLAIN + "\n"


@pytest.mark.parametrize("value", NON_EMPTY_VALUES)
def test_force_color_keeps_styles_on_non_terminal(monkeypatch, value):
    """R2, R9"""
    monkeypatch.setenv("FORCE_COLOR", value)
    assert emit(io.StringIO()) == STYLED + "\n"


@pytest.mark.parametrize("stream_cls", [io.StringIO, TTYBuffer], ids=["pipe", "tty"])
def test_no_color_wins_when_both_set(monkeypatch, stream_cls):
    """R3"""
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.setenv("FORCE_COLOR", "1")
    assert emit(stream_cls()) == PLAIN + "\n"


@pytest.mark.parametrize("stream_cls", [io.StringIO, TTYBuffer], ids=["pipe", "tty"])
def test_explicit_color_true_beats_no_color(monkeypatch, stream_cls):
    """R4"""
    monkeypatch.setenv("NO_COLOR", "1")
    assert emit(stream_cls(), color=True) == STYLED + "\n"


@pytest.mark.parametrize("stream_cls", [io.StringIO, TTYBuffer], ids=["pipe", "tty"])
def test_explicit_color_false_beats_force_color(monkeypatch, stream_cls):
    """R5"""
    monkeypatch.setenv("FORCE_COLOR", "1")
    assert emit(stream_cls(), color=False) == PLAIN + "\n"


def test_context_color_true_beats_no_color(monkeypatch):
    """R6"""
    monkeypatch.setenv("NO_COLOR", "1")
    with click.Context(click.Command("cli"), color=True):
        assert emit(TTYBuffer()) == STYLED + "\n"


def test_context_color_false_beats_force_color(monkeypatch):
    """R6"""
    monkeypatch.setenv("FORCE_COLOR", "1")
    with click.Context(click.Command("cli"), color=False):
        assert emit(io.StringIO()) == PLAIN + "\n"


@pytest.mark.parametrize(
    ("color", "expected"), [(True, STYLED), (False, PLAIN)], ids=["true", "false"]
)
def test_context_color_from_main_beats_both_variables(monkeypatch, color, expected):
    """R6: color passed to Command.main sets Context.color."""
    if color:
        monkeypatch.setenv("NO_COLOR", "1")
    else:
        monkeypatch.setenv("FORCE_COLOR", "1")
    buf = io.StringIO()

    @click.command()
    def cli():
        click.secho("hi", fg="red", file=buf)

    cli.main([], standalone_mode=False, color=color)
    assert buf.getvalue() == expected + "\n"


def test_force_color_applies_inside_command_without_context_color(monkeypatch):
    """R2: Context.color left as None does not block the variable."""
    monkeypatch.setenv("FORCE_COLOR", "1")
    buf = io.StringIO()

    @click.command()
    def cli():
        click.secho("hi", fg="red", file=buf)

    cli.main([], standalone_mode=False)
    assert buf.getvalue() == STYLED + "\n"


def test_no_color_applies_inside_command_without_context_color(monkeypatch):
    """R1: Context.color left as None does not block the variable."""
    monkeypatch.setenv("NO_COLOR", "1")
    buf = TTYBuffer()

    @click.command()
    def cli():
        click.secho("hi", fg="red", file=buf)

    cli.main([], standalone_mode=False)
    assert buf.getvalue() == PLAIN + "\n"


def test_empty_no_color_does_not_block_force_color(monkeypatch):
    """R7"""
    monkeypatch.setenv("NO_COLOR", "")
    monkeypatch.setenv("FORCE_COLOR", "1")
    assert emit(io.StringIO()) == STYLED + "\n"


def test_empty_no_color_keeps_styles_on_terminal(monkeypatch):
    """R7: empty NO_COLOR is the same as unset."""
    monkeypatch.setenv("NO_COLOR", "")
    assert emit(TTYBuffer()) == STYLED + "\n"


def test_empty_force_color_strips_on_non_terminal(monkeypatch):
    """R8"""
    monkeypatch.setenv("FORCE_COLOR", "")
    assert emit(io.StringIO()) == PLAIN + "\n"


def test_environment_is_read_on_each_call(monkeypatch):
    """R10"""
    assert emit(io.StringIO()) == PLAIN + "\n"
    monkeypatch.setenv("FORCE_COLOR", "1")
    assert emit(io.StringIO()) == STYLED + "\n"
    monkeypatch.setenv("NO_COLOR", "1")
    assert emit(io.StringIO()) == PLAIN + "\n"
    monkeypatch.delenv("NO_COLOR")
    monkeypatch.delenv("FORCE_COLOR")
    assert emit(TTYBuffer()) == STYLED + "\n"


@pytest.mark.parametrize(
    ("stream_cls", "expected"),
    [(io.StringIO, PLAIN), (TTYBuffer, STYLED)],
    ids=["pipe", "tty"],
)
def test_unset_variables_keep_old_behaviour(stream_cls, expected):
    """R11"""
    assert emit(stream_cls()) == expected + "\n"


@pytest.mark.parametrize(
    ("stream_cls", "expected"),
    [(io.StringIO, PLAIN), (TTYBuffer, STYLED)],
    ids=["pipe", "tty"],
)
def test_both_empty_keep_old_behaviour(monkeypatch, stream_cls, expected):
    """R7, R8, R11"""
    monkeypatch.setenv("NO_COLOR", "")
    monkeypatch.setenv("FORCE_COLOR", "")
    assert emit(stream_cls()) == expected + "\n"


@pytest.mark.parametrize("var", ["NO_COLOR", "FORCE_COLOR"])
def test_style_always_returns_ansi_codes(monkeypatch, var):
    """R12"""
    monkeypatch.setenv(var, "1")
    assert click.style("hi", fg="red") == STYLED


@pytest.mark.parametrize("var", ["NO_COLOR", "FORCE_COLOR"])
def test_context_color_stays_none(monkeypatch, var):
    """R13"""
    monkeypatch.setenv(var, "1")
    seen = []

    @click.command()
    @click.pass_context
    def cli(ctx):
        click.secho("hi", fg="red", file=io.StringIO())
        seen.append(ctx.color)

    cli.main([], standalone_mode=False)
    assert seen == [None]


def test_echo_with_prestyled_text_honours_force_color(monkeypatch):
    """R2: plain click.echo is affected too."""
    monkeypatch.setenv("FORCE_COLOR", "1")
    buf = io.StringIO()
    click.echo(click.style("hi", fg="red"), file=buf)
    assert buf.getvalue() == STYLED + "\n"


def test_echo_with_prestyled_text_honours_no_color(monkeypatch):
    """R1: plain click.echo is affected too."""
    monkeypatch.setenv("NO_COLOR", "1")
    buf = TTYBuffer()
    click.echo(click.style("hi", fg="red"), file=buf, nl=False)
    assert buf.getvalue() == PLAIN


@pytest.mark.parametrize("err", [False, True], ids=["stdout", "stderr"])
def test_force_color_on_default_streams(monkeypatch, capsys, err):
    """R2: applies to the default stdout and stderr streams."""
    monkeypatch.setenv("FORCE_COLOR", "1")
    click.secho("hi", fg="red", err=err)
    captured = capsys.readouterr()
    out = captured.err if err else captured.out
    assert out == STYLED + "\n"


@pytest.mark.parametrize("err", [False, True], ids=["stdout", "stderr"])
def test_default_streams_unchanged_without_variables(capsys, err):
    """R11: non-terminal default streams still have styles removed."""
    click.secho("hi", fg="red", err=err)
    captured = capsys.readouterr()
    out = captured.err if err else captured.out
    assert out == PLAIN + "\n"
