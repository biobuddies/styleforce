"""Apply each GritQL Markdown sample through the bundled native engine."""

from __future__ import annotations

from re import escape
from subprocess import check_output

from pytest import raises

import styleforce


def ruff(source: str) -> str:
    return check_output(['ruff', 'format', '-'], input=source, text=True)


def test_sample(sample: tuple[str, str, str, str]) -> None:
    pattern, before, after, filename = sample
    if after.startswith('RuntimeError: '):
        with raises(RuntimeError, match=escape(after.removeprefix('RuntimeError: ').strip())):
            styleforce.apply(pattern, before, filename)
    else:
        actual = styleforce.apply(pattern, before, filename)
        assert ruff(actual) == ruff(after), actual
