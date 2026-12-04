---
title: Suppress nonzero exits from run with check=False
---

Use [`call`](https://docs.python.org/3/library/subprocess.html#subprocess.call) for unchecked
commands without pipes when only the exit code matters or the result is discarded. A discarded
stderr-only pipe can go to `DEVNULL` while stdout stays inherited. Use `check_output` to drain pipes. When reading stdout, catch
`CalledProcessError` inline and recover its output. Preserve stderr capture for `capture_output=True`.
Rewrites use direct imports. Errors that prevent the process from running still propagate.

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

pattern call_arguments($arguments, $stderr_pipe) {
    [$first, ...] where {
        $arguments <: not some $positional where {
            $positional <: not keyword_argument(),
            $positional <: after $first
        },
        $arguments <: not some or {
            `capture_output=$_`,
            `input=$_`,
            keyword_argument(name=or { `stdin`, `stdout`, `stderr` }, value=$stream) as $redirect where {
                $stream <: not or {
                    `None`, `DEVNULL`, `subprocess.DEVNULL`, `STDOUT`, `subprocess.STDOUT`,
                    $_ where { $stderr_pipe <: true, $redirect <: keyword_argument(name=`stderr`) }
                }
            }
        }
    }
}

pattern to_call($bare) {
    unchecked_run($bare, $arguments) as $run where {
        $arguments <: call_arguments($arguments, stderr_pipe=false),
        $arguments <: some `check=False` => .,
        $run => `call($arguments)`
    }
}

pattern unchecked_call($bare) {
    some bubble($bare) to_call($bare)
}

pattern unchecked_returncode($bare) {
    `$run.returncode` as $status where {
        $run <: unchecked_run($bare, $arguments),
        $status <: not within or {
            assignment(left=$status), augmented_assignment(left=$status),
            delete_statement(), for_statement(left=$status)
        },
        $arguments <: call_arguments($arguments, stderr_pipe=false),
        $arguments <: some `check=False` => .,
        $status => `call($arguments)`
    }
}

pattern assigned_returncode($bare, $statements) {
    some bubble($bare, $statements) `$result = $run` as $assignment where {
        $result <: identifier(),
        $run <: unchecked_run($bare, $arguments),
        $arguments <: call_arguments($arguments, stderr_pipe=false),
        $arguments <: not contains identifier() as $read where { $read <: $result },
        $statements <: some $use where {
            $use <: after $assignment,
            $use <: or { `$consumer($result.returncode)`, `return $result.returncode` },
            $use <: contains attribute(object=$result, attribute=`returncode`) as $status,
            $use <: not contains identifier() as $read where {
                $read <: $result,
                $read <: not within attribute(object=$read, attribute=`returncode`)
            }
        },
        $statements <: not some $other where {
            $other <: not $assignment,
            $other <: not $use,
            $other <: contains identifier() as $read where { $read <: $result }
        },
        $arguments <: some `check=False` => .,
        $run => `call($arguments)`,
        $status => $result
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

pattern unchecked_piped_call($bare) {
    some bubble($bare) unchecked_run($bare, $arguments) as $call where {
        $arguments <: capture_stdout($arguments),
        $arguments <: maybe some `input=None` => .,
        $arguments <: some `check=False` => .,
        $call => `with suppress(CalledProcessError):
    check_output($arguments)`
    }
}

pattern unchecked_stdout($bare, $arguments, $suffix) {
    or {
        `$call.stdout` where { $suffix = `` },
        `$call.stdout.strip()` where { $suffix = `.strip()` }
    } where {
        $call <: unchecked_run($bare, $arguments),
        $arguments <: capture_stdout($arguments),
        $arguments <: maybe some `input=None` => .,
        $arguments <: some `check=False` => .
    }
}

pattern unchecked_stdout_statement($bare) {
    some bubble($bare) or {
        `return $value` as $statement where {
            $value <: unchecked_stdout($bare, $arguments, $suffix),
            $statement => `try:
    return check_output($arguments)$[suffix]
except CalledProcessError as process_error:
    return process_error.output$[suffix]`
        },
        `$target = $value` as $statement where {
            $target <: identifier(),
            $value <: or {
                unchecked_stdout($bare, $arguments, $suffix) where {
                    $statement => `try:
    $target = check_output($arguments)$[suffix]
except CalledProcessError as process_error:
    $target = process_error.output$[suffix]`
                },
                or { `$fallback or $stdout`, `($fallback or $stdout)` } where {
                    $stdout <: unchecked_stdout($bare, $arguments, $suffix),
                    $arguments <: not contains identifier() as $read where { $read <: $target },
                    $statement => `$target = $fallback
if not $target:
    try:
        $target = check_output($arguments)$[suffix]
    except CalledProcessError as process_error:
        $target = process_error.output$[suffix]`
                }
            }
        }
    }
}

pattern subprocess_import($name) {
    `from subprocess import $names` where {
        $names <: contains $name as $bound where { $bound <: not within aliased_import() }
    }
}

pattern python_import() {
    or { import_statement(), import_from_statement(), future_import_statement() }
}

pattern rebinds_name($name) {
    or {
        assignment(left=$target) where { $target <: contains $name },
        function_definition(name=$name),
        class_definition(name=$name),
        function_definition(parameters=$parameters) where { $parameters <: contains $name }
    }
}

pattern foreign_import($name, $source) {
    import_from_statement(module_name=$module) as $statement where {
        $module <: not $source,
        $statement <: contains $name as $binding where {
            $binding <: not within aliased_import(),
            $binding <: not within dotted_name() as $dotted where { $module <: $dotted }
        }
    }
}

pattern shadows_name($name, $source) {
    or { rebinds_name($name), aliased_import(alias=$name), foreign_import($name, $source) }
}

pattern known_pipe($statements) {
    or {
        `subprocess.PIPE` where {
            $statements <: some `import subprocess`,
            $statements <: not contains shadows_name(name=`subprocess`, source="subprocess")
        },
        identifier() as $name where {
            $statements <: some `from subprocess import $names` where {
                $names <: contains or {
                    aliased_import(name=$original, alias=$name) where { $original <: "PIPE" },
                    `PIPE` as $bound where { $bound <: $name, $bound <: not within aliased_import() }
                }
            },
            $statements <: not contains or {
                rebinds_name($name),
                foreign_import($name, source="subprocess"),
                aliased_import(name=$original, alias=$name) as $alias where {
                    $alias <: not within import_from_statement(module_name=$origin) where {
                        $origin <: "subprocess",
                        $original <: "PIPE"
                    }
                }
            }
        }
    }
}

pattern discard_stderr_pipe($bare, $statements) {
    some bubble($bare, $statements) unchecked_run($bare, $arguments) as $run where {
        $arguments <: call_arguments($arguments, stderr_pipe=true),
        $arguments <: not some `stdout=$value` where { $value <: not `None` },
        $arguments <: some `stderr=$stream` as $stderr where { $stream <: known_pipe($statements) },
        $arguments <: some `check=False` => .,
        if ($arguments <: some `stdout=None`) {
            $stderr => `stderr=DEVNULL`
        } else {
            $stderr => `stdout=None, stderr=DEVNULL`
        },
        $run => `call($arguments)`
    }
}

module($statements) where {
    $bare = false,
    $statements <: or {
        some subprocess_import(name=`run`) where { $bare = true },
        some `import subprocess`
    },
    $plain = false,
    $stderr_pipe = false,
    $piped = false,
    $stdout = false,
    if ($statements <: or {
        unchecked_call($bare),
        contains unchecked_returncode($bare),
        assigned_returncode($bare, $statements),
        contains block(statements=$body) where { $body <: unchecked_call($bare) },
        contains function_definition(body=block(statements=$body)) where {
            $body <: assigned_returncode($bare, $body)
        }
    }) { $plain = true },
    if ($statements <: or {
        discard_stderr_pipe($bare, $statements),
        contains block(statements=$body) where { $body <: discard_stderr_pipe($bare, $statements) }
    }) { $stderr_pipe = true },
    if ($statements <: or {
        unchecked_piped_call($bare),
        contains block(statements=$body) where { $body <: unchecked_piped_call($bare) }
    }) { $piped = true },
    if ($statements <: or {
        unchecked_stdout_statement($bare),
        contains block(statements=$body) where { $body <: unchecked_stdout_statement($bare) }
    }) { $stdout = true },
    if (or { $plain <: true, $stderr_pipe <: true, $piped <: true, $stdout <: true }) {
        $added = [],
        $subprocess_import = ``,
        $contextlib_import = ``,
        if (or { $piped <: true, $stdout <: true }) {
            $statements <: not contains shadows_name(name=`CalledProcessError`, source="subprocess"),
            if ($statements <: not some subprocess_import(name=`CalledProcessError`)) {
                $added += "CalledProcessError"
            }
        },
        if ($piped <: true) {
            $statements <: not contains shadows_name(name=`suppress`, source="contextlib"),
            if ($statements <: not some `from contextlib import $names` where {
                $names <: contains `suppress` as $bound where { $bound <: not within aliased_import() }
            }) {
                $contextlib_import = `from contextlib import suppress
`
            }
        },
        if (or { $plain <: true, $stderr_pipe <: true }) {
            $statements <: not contains shadows_name(name=`call`, source="subprocess"),
            if ($statements <: not some subprocess_import(name=`call`)) { $added += "call" }
        },
        if ($stderr_pipe <: true) {
            $statements <: not contains shadows_name(name=`DEVNULL`, source="subprocess"),
            if ($statements <: not some subprocess_import(name=`DEVNULL`)) { $added += "DEVNULL" }
        },
        if ($stdout <: true) { $statements <: not contains `process_error` },
        if (or { $piped <: true, $stdout <: true }) {
            $statements <: not contains shadows_name(name=`check_output`, source="subprocess"),
            if ($statements <: not some subprocess_import(name=`check_output`)) { $added += "check_output" },
            if ($statements <: contains keyword_argument(name=`capture_output`, value=`True`)) {
                $statements <: not contains shadows_name(name=`PIPE`, source="subprocess"),
                if ($statements <: not some subprocess_import(name=`PIPE`)) { $added += "PIPE" }
            }
        },
        $joined = join(list=$added, separator=", "),
        if ($joined <: not "") {
            $subprocess_import = `from subprocess import $joined
`
        },
        if (or { $contextlib_import <: not "", $subprocess_import <: not "" }) {
            $statements <: some $last_import where {
                $last_import <: python_import(),
                $statements <: not some $later where {
                    $later <: python_import(),
                    $later <: after $last_import
                },
                $last_import => `$last_import
$[contextlib_import]$subprocess_import`
            }
        },
        $statements <: maybe unchecked_call($bare),
        $statements <: maybe discard_stderr_pipe($bare, $statements),
        $statements <: maybe contains bubble($bare, $statements) block(statements=$body) where {
            $body <: discard_stderr_pipe($bare, $statements)
        },
        $statements <: maybe contains bubble($bare) unchecked_returncode($bare),
        $statements <: maybe assigned_returncode($bare, $statements),
        $statements <: maybe contains bubble($bare) function_definition(body=block(statements=$body)) where {
            $body <: assigned_returncode($bare, $body)
        },
        $statements <: maybe unchecked_piped_call($bare),
        $statements <: maybe unchecked_stdout_statement($bare),
        $statements <: maybe contains bubble($bare) block(statements=$body) where {
            $body <: unchecked_call($bare)
        },
        $statements <: maybe contains bubble($bare) block(statements=$body) where {
            $body <: unchecked_piped_call($bare)
        },
        $statements <: maybe contains bubble($bare) block(statements=$body) where {
            $body <: unchecked_stdout_statement($bare)
        }
    }
}
```

## Rewrites a discarded result with call

Synthetic.

```python
import subprocess

subprocess.run(['git', 'fetch'], check=False)
```

```python
import subprocess
from subprocess import call


call(['git', 'fetch'])
```

## Measles TABR keeps stdout on failure

From [measles `tabr`](https://github.com/biobuddies/measles/pull/122).

The result is still provisional. A whole-system evaluation of stdout, stderr, and return codes
should guide the next revision. If standardizing on `check_call` and `check_output` improves
readability, this example shows how to do it while preserving the current behavior.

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
from subprocess import PIPE


def tabr() -> str:
    tabr = getenv('TABR')

    if not tabr:
        try:
            tabr = check_output(['mise', 'tabr'], stderr=PIPE, cwd=workdir, text=True).strip()

        except CalledProcessError as process_error:
            tabr = process_error.output.strip()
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
from subprocess import CalledProcessError, check_output


try:
    head = check_output(['git', 'rev-parse', 'HEAD'])

except CalledProcessError as process_error:
    head = process_error.output
```

## Rewrites a result used only for its exit code

Synthetic.

```python
from subprocess import run

result = run(['git', 'status'], check=False)
print(result.returncode)
```

```python
from subprocess import run
from subprocess import call


result = call(['git', 'status'])
print(result)
```

## Rewrites an inline returncode read

Synthetic.

```python
import subprocess

print(subprocess.run(['git', 'status'], check=False).returncode)
```

```python
import subprocess
from subprocess import call


print(call(['git', 'status']))
```

## Keeps a result whose stdout is also read

Synthetic.

```python
from subprocess import run

result = run(['git', 'status'], check=False, capture_output=True)
print(result.returncode, result.stdout)
```

## Drains unchecked piped statements

Synthetic.

```python
import subprocess

subprocess.run(['git', 'status'], stdout=subprocess.PIPE, check=False)
```

```python
import subprocess
from contextlib import suppress
from subprocess import CalledProcessError, check_output


with suppress(CalledProcessError):
    check_output(['git', 'status'])
```

## Discards a stderr-only pipe and inherits stdout

Synthetic. The caller discards the captured stderr. Redirect it to `DEVNULL`, so the child
writes to a null device instead of a pipe. Stdout still goes to the parent's destination.

```python
from subprocess import PIPE as pipe
from subprocess import run

run(['git', 'status'], stderr=pipe, check=False)
```

```python
from subprocess import PIPE as pipe
from subprocess import run
from subprocess import call, DEVNULL


call(['git', 'status'], stdout=None, stderr=DEVNULL)
```

## Reuses an explicit stdout inheritance redirect

Synthetic.

```python
import subprocess

subprocess.run(['git', 'status'], stdout=None, stderr=subprocess.PIPE, check=False)
```

```python
import subprocess
from subprocess import call, DEVNULL


call(['git', 'status'], stdout=None, stderr=DEVNULL)
```

## Keeps a shadowed stderr alias on run

Synthetic.

```python
from subprocess import PIPE as pipe
from subprocess import run


def status(pipe):
    run(['git', 'status'], stderr=pipe, check=False)
```

## Keeps an unresolved redirect on run

Synthetic. A caller can pass a pipe as `destination`.

```python
from subprocess import run


def status(destination):
    run(['git', 'status'], stderr=destination, check=False)
```
