---
title: Suppress nonzero exits from run with check=False
---

For a discarded result, suppress `CalledProcessError` around `check_call`. When reading stdout,
return the failed process's output as well. Preserve stderr capture for `capture_output=True`.
Errors that prevent the process from running still propagate.

```grit
engine marzano(0.1)
language python

pattern unchecked_run($bare, $arguments) {
    or {
        `run($arguments)` where { $bare <: true },
        `subprocess.run($arguments)`
    } where {
        $arguments <: some `check=False`,
        $arguments <: not some or { list_splat(), dictionary_splat() }
    }
}

pattern unchecked_call($bare) {
    some bubble($bare) unchecked_run($bare, $arguments) as $call where {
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
        $arguments <: some `check=False` => .,
        $call => `with contextlib.suppress(subprocess.CalledProcessError):
    subprocess.check_call($arguments)`
    }
}

pattern capture_stdout($arguments) {
    or {
        some or { `stdout=PIPE`, `stdout=subprocess.PIPE` } => .,
        some `capture_output=True` as $capture where {
            $arguments <: not some or { `stdout=$_`, `stderr=$_` },
            $capture => `stderr=subprocess.PIPE`
        }
    }
}

pattern unchecked_piped_call($bare) {
    some bubble($bare) unchecked_run($bare, $arguments) as $call where {
        $arguments <: capture_stdout($arguments),
        $arguments <: maybe some `input=None` => .,
        $arguments <: some `check=False` => .,
        $call => `check_output_unchecked($arguments)`
    }
}

pattern unchecked_output($bare) {
    `$call.stdout` as $output where {
        $call <: unchecked_run($bare, $arguments),
        $arguments <: capture_stdout($arguments),
        $arguments <: maybe some `input=None` => .,
        $arguments <: some `check=False` => .,
        $output => `check_output_unchecked($arguments)`
    }
}

pattern python_import() {
    or { import_statement(), import_from_statement(), future_import_statement() }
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
    $reuse_helper = false,
    if ($statements <: some function_definition(name=`check_output_unchecked`, body=$body) where {
        $body <: contains `return subprocess.check_output(*args, **kwargs)`,
        $body <: contains `return error.output`
    }) {
        $reuse_helper = true
    },
    if (or { $reuse_helper <: true, $statements <: not contains `check_output_unchecked` }) {
        $unchecked_output = false,
        $unchecked_call = false,
        if ($statements <: or {
            contains unchecked_output($bare),
            unchecked_piped_call($bare),
            contains block(statements=$body) where { $body <: unchecked_piped_call($bare) }
        }) {
            $unchecked_output = true
        },
        if ($statements <: or {
            unchecked_call($bare),
            contains block(statements=$body) where { $body <: unchecked_call($bare) }
        }) {
            $unchecked_call = true
        },
        if (or { $unchecked_output <: true, $unchecked_call <: true }) {
            $subprocess_import = ``,
            $contextlib_import = ``,
            $helper = ``,
            if ($statements <: not contains `import subprocess`) {
                $subprocess_import = `import subprocess
`
            },
            if ($unchecked_call <: true) {
                if ($statements <: not contains `import contextlib`) {
                    $contextlib_import = `import contextlib
`
                }
            },
            if (and { $unchecked_output <: true, $reuse_helper <: false }) {
                $helper = `

def check_output_unchecked(*args, **kwargs):
    try:
        return subprocess.check_output(*args, **kwargs)
    except subprocess.CalledProcessError as error:
        return error.output

`
            },
            if (or { $contextlib_import <: not "", $subprocess_import <: not "", $helper <: not "" }) {
                $statements <: some $last_import where {
                    $last_import <: python_import(),
                    $statements <: not some $later where {
                        $later <: python_import(),
                        $later <: after $last_import
                    },
                    $last_import => `$last_import
$[contextlib_import]$[subprocess_import]$helper`
                }
            },
            $statements <: maybe unchecked_call($bare),
            $statements <: maybe contains bubble($bare) block(statements=$body) where {
                $body <: unchecked_call($bare)
            },
            $statements <: maybe unchecked_piped_call($bare),
            $statements <: maybe contains bubble($bare) block(statements=$body) where {
                $body <: unchecked_piped_call($bare)
            },
            $statements <: maybe contains bubble($bare) unchecked_output($bare)
        }
    }
}
```

## Rewrites qualified calls and suppresses nonzero exits

Synthetic.

```python
import subprocess

subprocess.run(['git', 'fetch'], check=False)
```

```python
import subprocess
import contextlib


with contextlib.suppress(subprocess.CalledProcessError):
    subprocess.check_call(['git', 'fetch'])
```

## Measles TABR keeps stdout on failure

From [measles `tabr`](https://github.com/biobuddies/measles/pull/122).

```python
from subprocess import DEVNULL, CalledProcessError, call, check_output, run


def tabr() -> str:
    tabr = (
        getenv('TABR')
        or run(
            ['mise', 'tabr'], capture_output=True, check=False, cwd=workdir, text=True
        ).stdout.strip()
    )
    return validate_name('TABR', tabr) if tabr else ''
```

```python
from subprocess import DEVNULL, CalledProcessError, call, check_output, run
import subprocess


def check_output_unchecked(*args, **kwargs):
    try:
        return subprocess.check_output(*args, **kwargs)
    except subprocess.CalledProcessError as error:
        return error.output


def tabr() -> str:
    tabr = (
        getenv('TABR')
        or check_output_unchecked(
            ['mise', 'tabr'], stderr=subprocess.PIPE, cwd=workdir, text=True
        ).strip()
    )
    return validate_name('TABR', tabr) if tabr else ''
```

## Preserves explicitly piped stdout and the caller's stderr

Synthetic.

```python
import subprocess

head = subprocess.run(['git', 'rev-parse', 'HEAD'], check=False, stdout=subprocess.PIPE).stdout
```

```python
import subprocess


def check_output_unchecked(*args, **kwargs):
    try:
        return subprocess.check_output(*args, **kwargs)
    except subprocess.CalledProcessError as error:
        return error.output


head = check_output_unchecked(['git', 'rev-parse', 'HEAD'])
```

## Keeps a result that still needs to be a CompletedProcess

Synthetic.

```python
from subprocess import run

result = run(['git', 'status'], check=False)
print(result.returncode)
```

## Drains unchecked piped statements

Synthetic.

```python
import subprocess

subprocess.run(['git', 'status'], stdout=subprocess.PIPE, check=False)
```

```python
import subprocess


def check_output_unchecked(*args, **kwargs):
    try:
        return subprocess.check_output(*args, **kwargs)
    except subprocess.CalledProcessError as error:
        return error.output


check_output_unchecked(['git', 'status'])
```

## Keeps an unknown redirect out of check_call

Synthetic.

```python
from subprocess import PIPE as pipe
from subprocess import run

run(['git', 'status'], stderr=pipe, check=False)
```
