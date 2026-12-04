---
title: check_call and check_output instead of checked run
---

Use [`check_call`](https://docs.python.org/3/library/subprocess.html#subprocess.check_call) for
discarded results without pipes. Use
[`check_output`](https://docs.python.org/3/library/subprocess.html#subprocess.check_output) when
stdout is already piped. It drains stdout, and `stderr=PIPE` preserves separately captured stderr
on `CalledProcessError`. As concessions, the rule keeps `run` for input-only calls that stream
stdout and for redirects whose values it cannot resolve. The unchecked rule handles explicit
`check=False`. Bare `run` changes only beside `from subprocess import run`, sparing `asyncio.run`.
Ruff F401 drops unused imports.

```grit
engine marzano(0.1)
language python

pattern checked_run($bare, $prefix, $arguments) {
    or {
        `run($arguments)` where { $bare <: true, $prefix = `` },
        `subprocess.run($arguments)` where { $prefix = `subprocess.` }
    } where {
        $arguments <: some `check=True`,
        $arguments <: not some or { list_splat(), dictionary_splat() }
    }
}

pattern call_statements($bare) {
    some bubble($bare) checked_run($bare, $prefix, $arguments) as $call where {
        $arguments <: [$first, ...],
        $arguments <: not some $positional where {
            $positional <: not keyword_argument(),
            $positional <: after $first
        },
        $arguments <: not some or {
            `capture_output=$_`,
            `input=$_`,
            keyword_argument(name=or { `stdin`, `stdout`, `stderr` }, value=$stream) where {
                $stream <: not or {
                    `None`, `DEVNULL`, `subprocess.DEVNULL`, `STDOUT`, `subprocess.STDOUT`
                }
            }
        },
        $arguments <: some `check=True` => .,
        $call => `$[prefix]check_call($arguments)`
    }
}

pattern capture_stdout($arguments, $prefix) {
    or {
        some or { `stdout=PIPE`, `stdout=subprocess.PIPE` } => .,
        some `capture_output=True` as $capture where {
            $arguments <: not some or { `stdout=$_`, `stderr=$_` },
            $capture => `stderr=$[prefix]PIPE`
        }
    }
}

pattern output_statements($bare, $prefix) {
    some bubble($bare, $prefix) checked_run($bare, $prefix, $arguments) as $call where {
        $arguments <: capture_stdout($arguments, $prefix),
        $arguments <: maybe some `input=None` => .,
        $arguments <: some `check=True` => .,
        $call => `$[prefix]check_output($arguments)`
    }
}

pattern output_attribute($bare, $prefix) {
    `$call.stdout` as $output where {
        $call <: checked_run($bare, $prefix, $arguments),
        $arguments <: capture_stdout($arguments, $prefix),
        $arguments <: maybe some `input=None` => .,
        $arguments <: some `check=True` => .,
        $output => `$[prefix]check_output($arguments)`
    }
}

module($statements) where {
    $bare = false,
    $statements <: or {
        contains `from subprocess import $names` where {
            $names <: contains `run`,
            $bare = true
        },
        contains `import subprocess`
    },
    $statements <: maybe contains `from subprocess import $names` as $import where {
        $names <: contains `run`,
        $added = [],
        $bare_prefix = ``,
        if ($statements <: or {
            contains output_attribute($bare, $bare_prefix),
            output_statements($bare, $bare_prefix),
            contains block(statements=$body) where { $body <: output_statements($bare, $bare_prefix) }
        }) {
            if ($names <: not contains `check_output`) { $added += "check_output" },
            if ($names <: not contains `PIPE`) {
                if ($statements <: contains keyword_argument(name=`capture_output`, value=`True`)) { $added += "PIPE" }
            }
        },
        if ($statements <: or {
            call_statements($bare),
            contains block(statements=$body) where { $body <: call_statements($bare) }
        }) {
            if ($names <: not contains `check_call`) { $added += "check_call" }
        },
        $joined = join(list=$added, separator=", "),
        $joined <: not "",
        $import => `from subprocess import $names, $joined`
    },
    $statements <: maybe call_statements($bare),
    $statements <: maybe contains bubble($bare) block(statements=$body) where {
        $body <: call_statements($bare)
    },
    $statements <: maybe output_statements($bare, $output_prefix),
    $statements <: maybe contains bubble($bare) block(statements=$body) where {
        $body <: output_statements($bare, $output_prefix)
    },
    $statements <: maybe contains bubble($bare) output_attribute($bare, $output_prefix)
}
```

## Styleforce formats samples through ruff

From styleforce `test_patterns._ruff`.

```python
from subprocess import PIPE, run


def _ruff(source: str) -> str:
    return run(['ruff', 'format', '-'], check=True, input=source, stdout=PIPE, text=True).stdout
```

```python
from subprocess import PIPE, run, check_output


def _ruff(source: str) -> str:
    return check_output(['ruff', 'format', '-'], input=source, text=True)
```

## Checked measles TABR reuses the import

Synthetic: the measles `tabr` expression, checked.

```python
from subprocess import DEVNULL, CalledProcessError, call, check_output, run


def tabr() -> str:
    tabr = (
        getenv('TABR')
        or run(
            ['mise', 'tabr'], capture_output=True, check=True, cwd=workdir, text=True
        ).stdout.strip()
    )
    return validate_name('TABR', tabr) if tabr else ''
```

```python
from subprocess import DEVNULL, CalledProcessError, call, check_output, run, PIPE


def tabr() -> str:
    tabr = (
        getenv('TABR')
        or check_output(['mise', 'tabr'], stderr=PIPE, cwd=workdir, text=True).strip()
    )
    return validate_name('TABR', tabr) if tabr else ''
```

## Checked statements call check_call

Synthetic: helicopyter `test_djlint_jinja_html`, checked.

```python
from os import environ
from subprocess import STDOUT, run

try:
    run(['mise', 'djlint-jinja-html'], check=True, env={**environ, 'AUTOFORMAT_EXCLUDES': ''})
finally:
    run(['git', 'rm', '--force', str(test_path)], check=True, stderr=STDOUT)
```

```python
from os import environ
from subprocess import STDOUT, run, check_call

try:
    check_call(['mise', 'djlint-jinja-html'], env={**environ, 'AUTOFORMAT_EXCLUDES': ''})
finally:
    check_call(['git', 'rm', '--force', str(test_path)], stderr=STDOUT)
```

## Rewrites qualified subprocess.run calls

Synthetic.

```python
import subprocess

subprocess.run(['git', 'fetch'], check=True)
head = subprocess.run(['git', 'rev-parse', 'HEAD'], check=True, stdout=subprocess.PIPE).stdout
```

```python
import subprocess

subprocess.check_call(['git', 'fetch'])
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'])
```

## Preserves captured stderr on failure

Synthetic.

```python
from subprocess import CalledProcessError, run

try:
    tabr = run(['mise', 'tabr'], capture_output=True, check=True, text=True).stdout
except CalledProcessError as error:
    raise ValueError(error.stderr) from error
```

```python
from subprocess import CalledProcessError, run, check_output, PIPE

try:
    tabr = check_output(['mise', 'tabr'], stderr=PIPE, text=True)
except CalledProcessError as error:
    raise ValueError(error.stderr) from error
```

## Drains piped output and preserves input-only streaming

Synthetic. The `git apply` call sends input and streams stdout. `check_call` rejects `input=`, while
`check_output` would capture stdout.

```python
from subprocess import PIPE, run

run(['git', 'status'], check=True, stdout=PIPE)
run(['git', 'apply'], check=True, input=patch)
run(['git', 'diff'], capture_output=True, check=True)
```

```python
from subprocess import PIPE, run, check_output

check_output(['git', 'status'])
run(['git', 'apply'], check=True, input=patch)
check_output(['git', 'diff'], stderr=PIPE)
```

## asyncio run stays put

Synthetic variant of spamhammer `peek_email`.

```python
import subprocess
from asyncio import run

message = run(fetch_email(sender, subject, check=True))
```

## Keeps aliased pipes and positional redirects out of check_call

Synthetic. An alias or positional argument can supply a pipe, so the rule keeps `run` when it cannot
resolve the redirect.

```python
from subprocess import PIPE as pipe
from subprocess import run

run(['git', 'status'], stderr=pipe, check=True)
run(['git', 'status'], -1, None, None, pipe, check=True)
```
