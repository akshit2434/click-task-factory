from __future__ import annotations

import asyncio
import inspect

import pytest

import click
from click.decorators import pass_meta_key
from click.testing import CliRunner


@pytest.fixture
def runner():
    return CliRunner()


class Thing:
    def __init__(self, value):
        self.value = value


def test_async_command_output_and_return_value(runner):
    """R1"""

    @click.command()
    @click.option("--name", default="world")
    async def hello(name):
        await asyncio.sleep(0)
        click.echo(f"Hello {name}!")
        return name.upper()

    result = runner.invoke(hello, ["--name", "Ada"], standalone_mode=False)
    assert result.exception is None
    assert result.output == "Hello Ada!\n"
    assert result.return_value == "ADA"


def test_context_invoke_async_function_with_args_and_kwargs():
    """R2"""

    async def add(x, y):
        await asyncio.sleep(0)
        return x + y

    with click.Context(click.Command("x")) as ctx:
        assert ctx.invoke(add, 2, 3) == 5
        assert ctx.invoke(add, x=10, y=4) == 14


def test_async_group_callback_runs_before_subcommand(runner):
    """R3"""

    @click.group()
    @click.pass_context
    async def cli(ctx):
        await asyncio.sleep(0)
        ctx.obj = "set-by-group"

    @cli.command()
    @click.pass_obj
    def sub(obj):
        click.echo(obj)

    result = runner.invoke(cli, ["sub"])
    assert result.exit_code == 0
    assert result.output == "set-by-group\n"


def test_chain_group_async_callbacks_and_async_result_callback(runner):
    """R3, R4"""

    @click.group(chain=True)
    @click.pass_context
    async def cli(ctx):
        ctx.obj = "db"

    @cli.command()
    @click.pass_obj
    async def a(obj):
        return f"a:{obj}"

    @cli.command()
    def b():
        return "b"

    @cli.result_callback()
    async def done(results):
        click.echo(" ".join(results))

    result = runner.invoke(cli, ["a", "b"])
    assert result.exit_code == 0
    assert result.output == "a:db b\n"


def test_invoke_without_command_async_group_result_goes_to_result_callback(runner):
    """R3 edge case: invoke_without_command with no subcommand"""

    @click.group(invoke_without_command=True)
    async def cli():
        await asyncio.sleep(0)
        return "g"

    @cli.command()
    def sub():
        pass

    @cli.result_callback()
    def done(value):
        click.echo(f"got {value}")

    result = runner.invoke(cli, [])
    assert result.exit_code == 0
    assert result.output == "got g\n"


def test_async_result_callback_argument_returns_awaited_value():
    """R4"""

    async def process(value):
        await asyncio.sleep(0)
        return f"processed:{value}"

    cli = click.Group("cli", result_callback=process)

    @cli.command()
    async def sub():
        return "x"

    assert cli.main(["sub"], standalone_mode=False) == "processed:x"


def test_chained_result_callbacks_mixing_sync_and_async():
    """R4 edge case: several result callbacks, each gets the awaited previous value"""

    @click.group()
    def cli():
        pass

    @cli.command()
    def sub():
        return "x"

    @cli.result_callback()
    async def first(value):
        await asyncio.sleep(0)
        return value + "1"

    @cli.result_callback()
    def second(value):
        return value + "2"

    @cli.result_callback()
    async def third(value):
        await asyncio.sleep(0)
        return value + "3"

    assert cli.main(["sub"], standalone_mode=False) == "x123"


def test_sync_callback_returning_coroutine_object_is_unchanged():
    """R5"""
    ran = []

    async def work():
        ran.append(True)
        return 1

    def sync_cb():
        return work()

    with click.Context(click.Command("x")) as ctx:
        rv = ctx.invoke(sync_cb)
    try:
        assert inspect.iscoroutine(rv)
        assert ran == []
    finally:
        rv.close()


def test_sync_command_behaviour_unchanged(runner):
    """R5: old behaviour when the feature is not used"""

    @click.group()
    def cli():
        click.echo("group")

    @cli.command()
    @click.argument("n", type=int)
    def sub(n):
        click.echo(f"sub {n}")
        return n * 2

    result = runner.invoke(cli, ["sub", "4"], standalone_mode=False)
    assert result.exception is None
    assert result.output == "group\nsub 4\n"
    assert result.return_value == 8


@pytest.mark.parametrize(
    "decorator",
    [
        click.pass_context,
        click.pass_obj,
        pass_meta_key("k"),
        click.make_pass_decorator(Thing),
    ],
    ids=["pass_context", "pass_obj", "pass_meta_key", "make_pass_decorator"],
)
def test_pass_decorators_keep_coroutine_function(decorator):
    """R6"""

    async def f(first):
        return first

    assert inspect.iscoroutinefunction(decorator(f))


@pytest.mark.parametrize(
    ("decorator", "expected"),
    [
        (click.pass_context, "ctx"),
        (click.pass_obj, "thing"),
        (pass_meta_key("k"), "meta-value"),
    ],
    ids=["pass_context", "pass_obj", "pass_meta_key"],
)
def test_pass_decorators_on_async_receive_extra_argument(decorator, expected):
    """R6"""
    thing = Thing("t")

    async def f(first, extra):
        await asyncio.sleep(0)
        return first, extra

    wrapped = decorator(f)
    ctx = click.Context(click.Command("x"), obj=thing)
    with ctx:
        ctx.meta["k"] = "meta-value"
        first, extra = ctx.invoke(wrapped, extra="e")

    assert extra == "e"
    if expected == "ctx":
        assert first is ctx
    elif expected == "thing":
        assert first is thing
    else:
        assert first == "meta-value"


def test_make_pass_decorator_async_direct_invoke_passes_object_and_returns_result():
    """R6: make_pass_decorator on async def gets the found object first and
    invoke returns the awaited result, not a coroutine."""
    pass_thing = click.make_pass_decorator(Thing)
    thing = Thing("t")

    @pass_thing
    async def f(obj, extra):
        await asyncio.sleep(0)
        return obj, extra

    with click.Context(click.Command("x"), obj=thing) as ctx:
        rv = ctx.invoke(f, extra="e")

    assert not inspect.iscoroutine(rv)
    assert rv[0] is thing
    assert rv[1] == "e"


def test_make_pass_decorator_async_subcommand_finds_object_from_parent(runner):
    """R6: async subcommand with make_pass_decorator finds the object set by
    the group and runs without error."""
    pass_thing = click.make_pass_decorator(Thing)

    @click.group()
    @click.pass_context
    async def cli(ctx):
        ctx.obj = Thing("db")

    @cli.command()
    @click.argument("n", type=int)
    @pass_thing
    async def sub(thing, n):
        await asyncio.sleep(0)
        click.echo(f"value={thing.value}")
        return f"{thing.value}:{n}"

    result = runner.invoke(cli, ["sub", "3"], standalone_mode=False)
    assert result.exception is None
    assert result.output == "value=db\n"
    assert result.return_value == "db:3"


def test_ctx_invoke_and_forward_async_command():
    """R7"""

    @click.command()
    @click.option("--count", type=int, default=1)
    async def target(count):
        await asyncio.sleep(0)
        return count * 2

    @click.command()
    @click.option("--count", type=int, default=1)
    @click.pass_context
    def caller(ctx, count):
        return ctx.invoke(target, count=5), ctx.forward(target)

    assert caller.main(["--count", "3"], standalone_mode=False) == (10, 6)


def test_async_command_exception_propagates_unchanged():
    """R8"""
    error = ValueError("boom")

    @click.command()
    async def cli():
        await asyncio.sleep(0)
        raise error

    with pytest.raises(ValueError) as exc_info:
        cli.main([], standalone_mode=False)
    assert exc_info.value is error


def test_context_invoke_async_function_exception_propagates_unchanged():
    """R8"""

    class MyError(Exception):
        pass

    error = MyError("inner")

    async def fail():
        raise error

    with click.Context(click.Command("x")) as ctx:
        with pytest.raises(MyError) as exc_info:
            ctx.invoke(fail)
    assert exc_info.value is error


@pytest.mark.parametrize(
    ("exc", "code"),
    [
        (click.UsageError("bad usage here"), 2),
        (click.ClickException("click failure here"), 1),
    ],
    ids=["usage-error", "click-exception"],
)
def test_async_click_errors_in_standalone_mode(runner, exc, code):
    """R8"""

    @click.command()
    async def cli():
        raise exc

    result = runner.invoke(cli, [])
    assert result.exit_code == code
    assert exc.message in result.output


def test_async_ctx_exit_sets_exit_code(runner):
    """R9"""

    @click.command()
    @click.pass_context
    async def cli(ctx):
        click.echo("before")
        ctx.exit(3)

    result = runner.invoke(cli, [])
    assert result.exit_code == 3
    assert result.output == "before\n"


def test_async_abort_prints_aborted(runner):
    """R9"""

    @click.command()
    async def cli():
        raise click.Abort()

    result = runner.invoke(cli, [])
    assert result.exit_code == 1
    assert "Aborted!" in result.output


def test_get_current_context_inside_async_command():
    """R10"""

    @click.command()
    @click.pass_context
    async def cli(ctx):
        await asyncio.sleep(0)
        return click.get_current_context() is ctx

    assert cli.main([], standalone_mode=False) is True


def test_get_current_context_inside_async_subcommand():
    """R10"""

    @click.group()
    async def cli():
        pass

    @cli.command()
    async def sub():
        ctx = click.get_current_context()
        return ctx.info_name, ctx.parent.info_name

    assert cli.main(["sub"], prog_name="prog", standalone_mode=False) == (
        "sub",
        "prog",
    )


def test_group_and_subcommand_use_different_event_loops():
    """R11"""
    loops = []

    @click.group()
    async def cli():
        loops.append(asyncio.get_running_loop())

    @cli.command()
    async def sub():
        loops.append(asyncio.get_running_loop())

    cli.main(["sub"], standalone_mode=False)
    assert len(loops) == 2
    assert loops[0] is not loops[1]


@pytest.mark.filterwarnings("ignore::RuntimeWarning")
def test_invoke_async_callback_inside_running_loop_raises_runtime_error():
    """R11"""

    async def work():
        return 1

    async def outer():
        with click.Context(click.Command("x")) as ctx:
            ctx.invoke(work)

    with pytest.raises(RuntimeError):
        asyncio.run(outer())
