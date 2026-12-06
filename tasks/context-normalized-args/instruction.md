Tools that re-run or log a click command need a canonical list of command line args that gives the same parameter values again. In click 8.5.1 there is no way to get this from a `Context`; `ctx.params` holds values, but turning them back into args is left to every user.

Please add a method `Context.to_args(*, include_defaults=False) -> list[str]`. It returns a new list of strings built from the parameters of `ctx.command`, using the values in `ctx.params`. Nothing else changes: parsing, `ctx.params` and `ctx.args` behave exactly as before, and the method has no side effects.

By default only parameters whose source (`ctx.get_parameter_source(name)`) is `ParameterSource.COMMANDLINE` are included. With `include_defaults=True`, parameters from every source are included (environment, default map, default, prompt). In both modes a parameter whose value is `None` is left out. `include_defaults` is keyword-only.

All options come first, in declaration order, then all arguments, in declaration order. An option is written with its first declared name that starts with `--`; if it has no such name, its first declared name is used. Each name and each value is a separate list item (never `--name=value`). Values are converted with `str()`. The automatic help option, parameters with `expose_value=False`, the parent context, subcommands, `info_name` and `ctx.args` are never included.

Related: pallets/click#1279

## Examples

```python
@click.command()
@click.option("-n", "--name")
@click.option("--verbose/--quiet", default=False)
@click.option("-t", "--tag", multiple=True)
@click.argument("src")
def cli(name, verbose, tag, src): ...

ctx = cli.make_context("cli", ["data.txt", "-t", "a", "--quiet", "-n", "bob", "-t", "b"])
ctx.to_args()
# ['--name', 'bob', '--quiet', '--tag', 'a', '--tag', 'b', 'data.txt']
```

```python
@click.command()
@click.option("--port", type=int, default=8000)
@click.option("--host", envvar="APP_HOST")
@click.option("-v", "--verbose", count=True)
def serve(port, host, verbose): ...

# with APP_HOST=example.org in the environment
ctx = serve.make_context("serve", ["-vv"])
ctx.to_args()
# ['--verbose', '--verbose']
ctx.to_args(include_defaults=True)
# ['--port', '8000', '--host', 'example.org', '--verbose', '--verbose']
```

## Edge cases

| Case | Result |
|---|---|
| Boolean flag with value `True` | the option name alone, no value |
| Boolean flag with value `False` | the first secondary name (like `--quiet`) if it has one, otherwise nothing |
| Non-boolean flag (`flag_value=...`) | the option name alone if the value equals its `flag_value`, otherwise nothing; with several options sharing one name, each option whose `flag_value` equals the value is written |
| `count=True` option | the name repeated once per count; count 0 gives nothing |
| `multiple=True` option | the name repeated before each item; an empty tuple gives nothing |
| Option with `nargs` > 1 | the name followed by all its values; with `multiple=True`, this repeats per item |
| Argument with `nargs=-1` or `nargs` > 1 | each item as its own entry; an empty tuple gives nothing |
| Argument value starting with `-` | written as is; no `--` separator is added |
| Context that was never parsed (for example `click.Context(cmd)`) | `[]` |

The method does not raise for these cases.
