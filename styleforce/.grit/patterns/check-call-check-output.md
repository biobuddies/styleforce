---
title: check_call and check_output instead of checked run
---

Use [`check_call`](https://docs.python.org/3/library/subprocess.html#subprocess.check_call) for
discarded results without pipes. Use
[`check_output`](https://docs.python.org/3/library/subprocess.html#subprocess.check_output) when
stdout is already piped. It drains stdout, and `stderr=PIPE` preserves separately captured stderr
on `CalledProcessError`. As concessions, the rule keeps `run` for input-only calls that stream
stdout and for redirects whose values it cannot resolve. See also [unchecked-call.md](unchecked-call.md).
Rewrites use direct subprocess imports. Bare `run` changes only beside
`from subprocess import run`, sparing `asyncio.run`. Ruff F401 drops
unused imports.

```grit
engine marzano(0.1)
language python

pattern checked_run($bare, $arguments) {
    or {
        `run($arguments)` where { $bare <: true },
        `subprocess.run($arguments)`
    } where {
        $arguments <: some `check=True`,
        $arguments <: not some or { list_splat(), dictionary_splat() }
    }
}

pattern call_statements($bare) {
    some bubble($bare) checked_run($bare, $arguments) as $call where {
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
        $call => `check_call($arguments)`
    }
}

pattern capture_stdout($arguments) {
    or {
        some or { `stdout=PIPE`, `stdout=subprocess.PIPE` } => .,
        some `capture_output=True` as $capture where {
            $arguments <: not some or { `stdout=$_`, `stderr=$_` },
            $capture => `stderr=PIPE`
        }
    }
}

pattern output_statements($bare) {
    some bubble($bare) checked_run($bare, $arguments) as $call where {
        $arguments <: capture_stdout($arguments),
        $arguments <: maybe some `input=None` => .,
        $arguments <: some `check=True` => .,
        $call => `check_output($arguments)`
    }
}

pattern output_attribute($bare) {
    `$call.stdout` as $output where {
        $call <: checked_run($bare, $arguments),
        $arguments <: capture_stdout($arguments),
        $arguments <: maybe some `input=None` => .,
        $arguments <: some `check=True` => .,
        $output => `check_output($arguments)`
    }
}

pattern subprocess_import($name) {
    `from subprocess import $names` where {
        $names <: contains $name as $bound where { $bound <: not within aliased_import() }
    }
}

pattern shadows_name($name, $source) {
    or {
        assignment(left=$target) where { $target <: contains $name },
        function_definition(name=$name),
        class_definition(name=$name),
        function_definition(parameters=$parameters) where { $parameters <: contains $name },
        aliased_import(alias=$name),
        import_from_statement(module_name=$module) as $statement where {
            $module <: not $source,
            $statement <: contains $name as $binding where {
                $binding <: not within aliased_import(),
                $binding <: not within dotted_name() as $dotted where { $module <: $dotted }
            }
        }
    }
}

module($statements) where {
    $bare = false,
    $statements <: or {
        some subprocess_import(name=`run`) where { $bare = true },
        some `import subprocess`
    },
    $needs_check_call = false,
    if ($statements <: or {
        call_statements($bare),
        contains block(statements=$body) where { $body <: call_statements($bare) }
    }) {
        if ($statements <: contains shadows_name(name=`check_call`, source="subprocess")) {
            log(message="ERROR: check-call-check-output: check_call is shadowed")
        } else {
            if ($statements <: contains `from subprocess import $names` where {
                $names <: contains aliased_import(name=$original, alias=$alias) where {
                    $original <: "check_call"
                }
            }) {
                $message = join(
                    list=["ERROR: check-call-check-output: check_call is imported as ", $alias],
                    separator=""
                ),
                log(message=$message)
            }
        },
        $needs_check_call = true
    },
    $added = [],
    if ($statements <: or {
        contains output_attribute($bare),
        output_statements($bare),
        contains block(statements=$body) where { $body <: output_statements($bare) }
    }) {
        $statements <: not contains shadows_name(name=`check_output`, source="subprocess"),
        if ($statements <: not some subprocess_import(name=`check_output`)) { $added += "check_output" },
        if ($statements <: contains keyword_argument(name=`capture_output`, value=`True`)) {
            $statements <: not contains shadows_name(name=`PIPE`, source="subprocess"),
            if ($statements <: not some subprocess_import(name=`PIPE`)) { $added += "PIPE" }
        }
    },
    if ($needs_check_call <: true) {
        if ($statements <: not some subprocess_import(name=`check_call`)) { $added += "check_call" }
    },
    $joined = join(list=$added, separator=", "),
    if ($joined <: not "") {
        $statements <: or {
            some `from subprocess import $names` as $import => `from subprocess import $names, $joined`,
            some `import subprocess` as $import => `$import
from subprocess import $joined`
        }
    },
    $statements <: maybe call_statements($bare),
    $statements <: maybe contains bubble($bare) block(statements=$body) where {
        $body <: call_statements($bare)
    },
    $statements <: maybe output_statements($bare),
    $statements <: maybe contains bubble($bare) block(statements=$body) where {
        $body <: output_statements($bare)
    },
    $statements <: maybe contains bubble($bare) output_attribute($bare)
}
```

## Styleforce formats samples through ruff

From styleforce `test_patterns.ruff`.

```python
from subprocess import PIPE, run


def ruff(source: str) -> str:
    return run(['ruff', 'format', '-'], check=True, input=source, stdout=PIPE, text=True).stdout
```

```python
from subprocess import PIPE, run, check_output


def ruff(source: str) -> str:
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

## Rewrites qualified subprocess.run calls with direct imports

Synthetic.

```python
import subprocess

subprocess.run(['git', 'fetch'], check=True)
head = subprocess.run(['git', 'rev-parse', 'HEAD'], check=True, stdout=subprocess.PIPE).stdout
```

```python
import subprocess

from subprocess import check_output, check_call

check_call(['git', 'fetch'])
head = check_output(['git', 'rev-parse', 'HEAD'])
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

## Rejects a rewrite when check_call is shadowed

Synthetic.

```python
import subprocess


def fetch(check_call):
    subprocess.run(['git', 'fetch'], check=True)
    return check_call()
```

```error
RuntimeError: check-call-check-output: check_call is shadowed
```

## Rejects a rewrite when check_call is imported under an alias

Synthetic.

```python
from subprocess import check_call as invoke
from subprocess import run

run(['git', 'fetch'], check=True)
```

```error
RuntimeError: check-call-check-output: check_call is imported as invoke
```
