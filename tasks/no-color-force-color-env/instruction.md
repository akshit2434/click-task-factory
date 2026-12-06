Many tools follow the `NO_COLOR` and `FORCE_COLOR` conventions, and CI systems set them so that colour can be turned off or on without code changes. Click 8.5.1 ignores both variables: it only looks at the `color` argument, the context's `color` setting, and whether the output stream is a terminal. I would like click to honour these two variables.

The change applies wherever click decides whether to remove ANSI styles from output, for example `click.echo()` and `click.secho()`, on both stdout and stderr and for any `file` passed in. The decision is made in this order:

1. If a `color` value is given explicitly (the `color=True` or `color=False` argument, or `Context.color` set to `True` or `False` on the current context), that value wins, as it does today.
2. Otherwise, if the `NO_COLOR` environment variable is set to a non-empty value, styles are removed, even when the output is a terminal.
3. Otherwise, if the `FORCE_COLOR` environment variable is set to a non-empty value, styles are kept, even when the output is not a terminal.
4. Otherwise, the current behaviour is unchanged: styles are kept for a terminal and removed for anything else.

Any non-empty string counts as set, including values such as `0` or `false`; only the actual content of the string matters, not its meaning. An empty string is treated the same as the variable not being set. The variables are read every time output is written, not once at import, so changing `os.environ` at runtime takes effect on the next call. When neither variable is set, or both are empty, nothing changes compared to click 8.5.1. `click.style()` itself is not affected: it always returns the string with ANSI codes, and only the output step removes them. The value of `Context.color` is not changed by the variables; it stays `None` unless set.

Related: pallets/click#3022

## Examples

```python
import io, os, click

os.environ["FORCE_COLOR"] = "1"
buf = io.StringIO()  # not a terminal
click.secho("hi", fg="red", file=buf)
print(repr(buf.getvalue()))
# '\x1b[31mhi\x1b[0m\n'
```

```python
os.environ["NO_COLOR"] = "1"
os.environ["FORCE_COLOR"] = "1"
buf = io.StringIO()
click.secho("hi", fg="red", file=buf)
print(repr(buf.getvalue()))
# 'hi\n'  (NO_COLOR wins)
```

```python
os.environ["NO_COLOR"] = "1"
buf = io.StringIO()
click.secho("hi", fg="red", file=buf, color=True)
print(repr(buf.getvalue()))
# '\x1b[31mhi\x1b[0m\n'  (explicit color wins)
```

## Edge cases

| Situation | Result |
|---|---|
| `NO_COLOR` non-empty, output is a terminal, no explicit color | styles removed |
| `FORCE_COLOR` non-empty, output is not a terminal, no explicit color | styles kept |
| Both non-empty | styles removed |
| `NO_COLOR=""` and `FORCE_COLOR` non-empty | styles kept |
| `FORCE_COLOR=""`, output not a terminal | styles removed (as today) |
| `color=False` with `FORCE_COLOR` non-empty | styles removed |
| `color=True` with `NO_COLOR` non-empty | styles kept |
| `Context.color` is `True` or `False` | context value wins over both variables |
| `FORCE_COLOR="0"` | counts as set, styles kept |

No new exceptions are raised; invalid or unusual values never cause an error.
