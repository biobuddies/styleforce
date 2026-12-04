---
title: DEVNULL instead of unread Popen pipes
---

The `Popen` twin of the `call` and `check_call` rule. A pipe nothing reads or closes hangs the child
once it fills, or while it waits for stdin's EOF; see
[`Popen.wait`](https://docs.python.org/3/library/subprocess.html#subprocess.Popen.wait). A stream
becomes `DEVNULL` when the call's result is discarded, or when its handle is bound in the same
function or module, never reads that stream's attribute, never calls `communicate`, and never
escapes, such as by return or argument. Bare `Popen` changes only beside `from subprocess import
Popen`. Ruff F401 drops a `PIPE` left unused.

```grit
engine marzano(0.1)
language python

pattern popen_call($bare, $prefix, $arguments) {
    or {
        `Popen($arguments)` where { $bare <: true, $prefix = `` },
        `subprocess.Popen($arguments)` where { $prefix = `subprocess.` }
    } where {
        $arguments <: not some or { list_splat(), dictionary_splat() }
    }
}

// dup call-pipe-devnull.md piped_stream, plus the unread attribute guard
pattern unread_pipes($prefix, $process, $scope) {
    some bubble($prefix, $process, $scope) keyword_argument(
        name=$name, value=$stream
    ) where {
        $name <: or { `stdin`, `stdout`, `stderr` },
        $stream <: or {
            `PIPE` where { $prefix <: `` },
            `subprocess.PIPE` where { $prefix <: `subprocess.` }
        },
        $scope <: not contains attribute(object=$process, attribute=$name),
        $stream => `$[prefix]DEVNULL`
    }
}

pattern contained_handle($process) {
    not contains identifier() as $reference where {
        $reference <: $process,
        $reference <: not within assignment(left=$process),
        $reference <: not within as_pattern(),
        $reference <: not within attribute(object=$process, attribute=$attribute) where {
            $attribute <: not `communicate`
        }
    }
}

pattern piped_popen($bare, $prefix) {
    or {
        popen_call($bare, $prefix, $arguments) as $call where {
            $call <: within or { block(statements=$siblings), module(statements=$siblings) },
            $siblings <: some $call,
            $arguments <: some bubble($prefix) keyword_argument(
                name=or { `stdin`, `stdout`, `stderr` }, value=$stream
            ) where {
                $stream <: or {
                    `PIPE` where { $prefix <: `` },
                    `subprocess.PIPE` where { $prefix <: `subprocess.` }
                },
                $stream => `$[prefix]DEVNULL`
            }
        },
        or {
            assignment(left=$process, right=$call) as $binding where { $process <: identifier() },
            with_statement() as $binding where {
                $binding <: contains as_pattern(expression=$call, alias=$alias) where {
                    $alias <: contains identifier() as $process
                }
            }
        } where {
            $call <: popen_call($bare, $prefix, $arguments),
            $binding <: within or {
                function_definition(body=block(statements=$scope)),
                module(statements=$scope)
            },
            $scope <: contained_handle($process),
            $arguments <: unread_pipes($prefix, $process, $scope)
        }
    }
}

module($statements) where {
    $bare = false,
    $statements <: or {
        contains `from subprocess import $names` where {
            $names <: contains `Popen`,
            $bare = true
        },
        contains `import subprocess`
    },
    $statements <: maybe contains `from subprocess import $names` as $import where {
        $names <: contains `Popen`,
        $names <: not contains `DEVNULL`,
        $statements <: contains piped_popen($bare, ``),
        $import => `from subprocess import $names, DEVNULL`
    },
    $statements <: contains bubble($bare) piped_popen($bare, $_)
}
```

## Discarded and contained handles become DEVNULL

Synthetic; no real unread `Popen` pipe yet.

```python
from subprocess import PIPE, Popen

Popen(['notify-send', 'done'], stdout=PIPE, stderr=PIPE)


def serve():
    process = Popen(['server'], stdin=PIPE, stdout=PIPE)
    process.terminate()
    return process.wait(timeout=5)


with Popen(['server'], stderr=PIPE) as process:
    process.wait()
```

```python
from subprocess import PIPE, Popen, DEVNULL

Popen(['notify-send', 'done'], stdout=DEVNULL, stderr=DEVNULL)


def serve():
    process = Popen(['server'], stdin=DEVNULL, stdout=DEVNULL)
    process.terminate()
    return process.wait(timeout=5)


with Popen(['server'], stderr=DEVNULL) as process:
    process.wait()
```

## Only unread streams change

Synthetic. Reading stdout alone still hangs on a full stderr pipe.

```python
import subprocess

process = subprocess.Popen(['server'], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
print(process.stdout.read())
```

```python
import subprocess

process = subprocess.Popen(['server'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
print(process.stdout.read())
```

## Wriggle reads stdout on failure

From wriggle `test_run_server_returns_select_one`.

```python
from subprocess import PIPE, STDOUT, Popen


def test_run_server_returns_select_one() -> None:
    port = 8791
    process = Popen(
        ['mise', 'run', 'run-server', '--port', str(port)],
        cwd=Path(__file__).resolve().parents[1],
        stderr=STDOUT,
        stdout=PIPE,
        text=True,
    )
    try:
        deadline = monotonic() + 30
        url = f'http://127.0.0.1:{port}'
        while True:
            if process.poll() is not None:
                fail(process.stdout.read() if process.stdout else 'run-server exited early')
            sleep(0.1)
    finally:
        process.terminate()
```

## Communicating and escaping handles stay put

Synthetic.

```python
from subprocess import PIPE, Popen


def communicates():
    process = Popen(['server'], stdout=PIPE)
    return process.communicate()


def escapes():
    process = Popen(['server'], stdout=PIPE)
    return process
```
