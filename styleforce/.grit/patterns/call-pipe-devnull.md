---
title: DEVNULL instead of PIPE for call and check_call
---

[`call` and `check_call`](https://docs.python.org/3/library/subprocess.html#subprocess.call) only
wait; nothing reads their pipes or closes stdin. A child filling a stdout or stderr pipe, or reading
stdin to EOF, hangs. The piped output was already discarded, so `DEVNULL` keeps the results and
drops the hang. Use `run` or `check_output` to read output. Bare calls change only beside
`from subprocess import call` or `check_call`. Ruff F401 drops a `PIPE` left unused.

```grit
engine marzano(0.1)
language python

// dup popen-pipe-devnull.md unread_pipes
pattern piped_stream($prefix) {
    keyword_argument(name=or { `stdin`, `stdout`, `stderr` }, value=$stream) where {
        $stream <: or {
            `PIPE` where { $prefix <: `` },
            `subprocess.PIPE` where { $prefix <: `subprocess.` }
        },
        $stream => `$[prefix]DEVNULL`
    }
}

pattern waiting_call($bare, $prefix, $arguments) {
    or {
        `$function($arguments)` where {
            $bare <: true,
            $function <: or { `call`, `check_call` },
            $prefix = ``
        },
        `subprocess.$function($arguments)` where {
            $function <: or { `call`, `check_call` },
            $prefix = `subprocess.`
        }
    } where {
        $arguments <: some piped_stream($prefix)
    }
}

module($statements) where {
    $bare = false,
    $statements <: or {
        contains `from subprocess import $names` where {
            $names <: contains or { `call`, `check_call` },
            $bare = true
        },
        contains `import subprocess`
    },
    $statements <: contains waiting_call($bare, $_, $_),
    $statements <: maybe contains `from subprocess import $names` as $import where {
        $names <: contains or { `call`, `check_call` },
        $names <: not contains `DEVNULL`,
        $statements <: contains waiting_call($bare, ``, $_),
        $import => `from subprocess import $names, DEVNULL`
    },
    $statements <: contains bubble($bare) waiting_call($bare, $prefix, $arguments) where {
        $arguments <: contains bubble($prefix) piped_stream($prefix)
    }
}
```

## Piped streams become DEVNULL

Synthetic; no real sample yet.

```python
from subprocess import PIPE, call, check_call

check_call(['git', 'fetch'], stdout=PIPE)
status = call(['git', 'diff', '--quiet'], stderr=PIPE, stdin=PIPE)
```

```python
from subprocess import PIPE, call, check_call, DEVNULL

check_call(['git', 'fetch'], stdout=DEVNULL)
status = call(['git', 'diff', '--quiet'], stderr=DEVNULL, stdin=DEVNULL)
```

## Qualified calls use subprocess.DEVNULL

Synthetic.

```python
import subprocess

subprocess.check_call(['git', 'gc'], stdout=subprocess.PIPE)
```

```python
import subprocess

subprocess.check_call(['git', 'gc'], stdout=subprocess.DEVNULL)
```

## Existing DEVNULL import is reused

Synthetic.

```python
from subprocess import DEVNULL, PIPE, check_call

check_call(['git', 'fetch'], stderr=DEVNULL, stdout=PIPE)
```

```python
from subprocess import DEVNULL, PIPE, check_call

check_call(['git', 'fetch'], stderr=DEVNULL, stdout=DEVNULL)
```

## Draining calls and redirects stay put

Synthetic.

```python
from subprocess import PIPE, STDOUT, check_call, run

check_call(['git', 'fetch'], stderr=STDOUT)
log = run(['git', 'log'], check=True, stdout=PIPE).stdout
```

## Other call functions stay put

Synthetic.

```python
from asyncio.subprocess import PIPE
from tasks import call

call(['git', 'fetch'], stdout=PIPE)
```
