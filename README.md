# styleforce

Autoformat the Rule of Three and more: GritQL [patterns](styleforce/.grit/patterns) rewrite Python
in place.

```bash
uvx styleforce file.py
```

See [TODO.md](TODO.md) for rewrites not yet covered. Exhaustive support for broken code, like
`%` format strings with mismatched arguments, is a non-goal: simple patterns may rewrite or skip
it.

## Imports

Prefer direct imports: `from module import name`. Use these aliases for common collisions:

| Import | Meaning |
| --- | --- |
| `from asyncio import sleep as asleep` | Async sleep that yields to the event loop |
| `from time import sleep as bsleep` | Blocking sleep |
| `from re import compile as recompile` | Regex compilation without shadowing built-in `compile` |

Ruff isort merges and sorts imports; F401 removes unused module imports after rewriting.

## Subprocess

TODO: Consider standardizing on `subprocess.run()` in place of `call()`, `check_call()`, and
`check_output()`. It handles input, inherited or captured output, and exit-code checking in one
API. For example, `run(['git', 'apply'], check=True, input=patch)` sends the patch to stdin, lets
stdout go to the parent’s destination, and raises on failure. Compare stdout, stderr, and return
codes across callers before changing the rewrite direction.
