In click 8.5.1, `click.Choice` only takes a fixed sequence, built when the command is defined. My valid values depend on runtime state (a config loaded into `ctx.obj`, or an earlier option), so I need `Choice` to compute its list when it is used.

Please let `Choice(choices, case_sensitive=True)` accept a callable in place of the sequence. The callable takes one argument, the current `Context` (or `None`), and returns an iterable of choices. A value is treated as a callable only if it is callable and not iterable, so an `Enum` class or a list is still a static sequence. Passing a sequence keeps today's behaviour exactly.

Add a public method `Choice.get_choices(ctx)` that returns the choices as a tuple. For a static sequence it returns the stored tuple. For a callable it calls the function with `ctx` and returns `tuple(result)`. There is no caching: each call runs the function again. The computed choices are used everywhere the static ones are used today: conversion (with `case_sensitive` and `token_normalize_func` applied as before), the invalid choice message (including the singular/plural wording, based on the computed count), the missing value message, the help metavar (both the value list and the `show_choices=False` type form), and shell completion.

With a callable, the `choices` attribute and the `"choices"` key of `to_info_dict()` hold the callable as given, and `repr()` is `Choice(<repr of the callable>)`.

## Examples

```python
def regions(ctx):
    return ctx.obj["regions"]

@click.command()
@click.option("--region", type=click.Choice(regions))
def cli(region):
    click.echo(region)

runner = CliRunner()
runner.invoke(cli, ["--region", "eu"], obj={"regions": ["us", "eu"]}).output
# 'eu\n'
r = runner.invoke(cli, ["--region", "ap"], obj={"regions": ["us", "eu"]})
# r.exit_code == 2, output contains:
# Error: Invalid value for '--region': 'ap' is not one of 'us', 'eu'.
runner.invoke(cli, ["--help"], obj={"regions": ["us", "eu"]}).output
# contains '--region [us|eu]'
```

The choices can depend on an earlier option, and completion uses them too:

```python
def sizes(ctx):
    if ctx.params.get("cloud") == "aws":
        return ["t3", "m5"]
    return ["small", "large"]

@click.command()
@click.option("--cloud", default="gcp", is_eager=True)
@click.option("--size", type=click.Choice(sizes))
def cli(cloud, size): ...

# `cli --cloud aws --size m5` succeeds, `cli --size m5` fails with exit code 2.
# Completing `cli --cloud aws --size ` offers t3 and m5.
```

Calling the type directly:

```python
t = click.Choice(lambda ctx: ["a", "b"])
t.get_choices(None)                            # ('a', 'b')
t.get_metavar(click.Option(["--x"], type=t), None)  # None, function not called
```

## Edge cases

| Case | Result |
| --- | --- |
| `get_metavar` called with `ctx=None` and callable choices | The function is not called; returns `None`, so an option shows the generic `CHOICE` metavar. Static choices are unchanged. |
| `convert` or `get_choices` called with `ctx=None` | The function is called with `None`. |
| Function returns an empty iterable | Every value is rejected with the usual invalid choice error (`BadParameter`, exit code 2 from the CLI). |
| Function raises an exception | The exception propagates unchanged. |
| Option with callable choices and `prompt=True` | The prompt text does not list the choices; the input is still validated against the computed choices. |
| Callable that is also iterable (for example an `Enum` class) | Treated as a static sequence, as today. |

Related: pallets/click#928
