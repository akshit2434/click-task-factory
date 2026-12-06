I build async applications with click 8.5.1 and want to write `async def` commands directly. Right now an `async def` callback only returns a coroutine object that is never awaited, so every command needs its own `asyncio.run()` wrapper. Click should do this for me.

When the callback passed to `Context.invoke` is a coroutine function (`inspect.iscoroutinefunction(callback)` is true), click runs it to completion in a new event loop, the same way `asyncio.run()` does, and `invoke` returns the coroutine's result. This applies everywhere click calls a callback through `invoke`: command callbacks, group callbacks, result callbacks registered with `Group.result_callback()` or the `result_callback=` argument, `ctx.invoke(some_async_function, ...)`, and `ctx.invoke(command)` or `ctx.forward(command)` where the command's callback is async. Each async callback gets its own new event loop; a group callback and its subcommand callback do not share a loop. Sync callbacks are not changed. In particular, a plain `def` callback that returns a coroutine object still returns that object as is. There is no new option or flag; this behaviour is always on and only affects coroutine functions.

`pass_context`, `pass_obj`, `pass_meta_key`, and decorators made with `make_pass_decorator` must keep working on `async def` functions: the decorated callback is itself reported as a coroutine function by `inspect.iscoroutinefunction`, receives the same extra first argument as today, and is run as described above.

Related: pallets/click#2033

## Examples

```python
import asyncio
import click
from click.testing import CliRunner

@click.command()
@click.option("--name", default="world")
async def hello(name):
    await asyncio.sleep(0)
    click.echo(f"Hello {name}!")
    return name.upper()

result = CliRunner().invoke(hello, ["--name", "Ada"], standalone_mode=False)
print(result.output)        # Hello Ada!
print(result.return_value)  # ADA
```

```python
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

CliRunner().invoke(cli, ["a", "b"]).output  # "a:db b\n"
```

```python
async def add(x, y):
    return x + y

with click.Context(click.Command("x")) as ctx:
    print(ctx.invoke(add, 2, 3))  # 5
```

## Edge cases

| Case | Result |
| --- | --- |
| Async callback raises any exception | The same exception propagates out of `invoke` unchanged. In standalone mode it is handled exactly as for sync callbacks, e.g. `click.UsageError` gives exit code 2, `click.ClickException` exit code 1. |
| Async callback calls `ctx.exit(code)` or raises `click.Abort` | Same as sync: exit code `code`, or "Aborted!" with exit code 1. |
| Inside the coroutine | `click.get_current_context()` returns the same context a sync callback would see. |
| Several result callbacks chained with `result_callback()` (no `replace`), some async and some sync | Each one runs in order and receives the awaited result of the previous one. |
| `invoke` with an async callback is called while an event loop is already running in the current thread | `RuntimeError` is raised (the error from `asyncio.run`); the message is not checked. |
| Group with `invoke_without_command=True` and an async callback, no subcommand | The group coroutine runs and its result goes to the result callback. |
