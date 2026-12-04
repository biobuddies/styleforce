"""Exercise the command-line interface."""

from pathlib import Path

from pytest import CaptureFixture

import styleforce


def test_main_rewrites_and_reports_changed_files(
    capsys: CaptureFixture[str], tmp_path: Path
) -> None:
    first = tmp_path / 'first.py'
    second = tmp_path / 'second.py'
    unchanged = tmp_path / 'unchanged.py'
    original = 'class Example:\n    def name(receiver):\n        return receiver.label\n'
    formatted = 'class Example:\n    def name(self):\n        return self.label\n'
    first.write_text(original)
    second.write_text(original)
    unchanged.write_text(formatted)

    styleforce.main([str(first), str(unchanged), str(second)])

    assert first.read_text() == second.read_text() == unchanged.read_text() == formatted
    assert capsys.readouterr().out == f'Reformatted 2 files:\n{first}\n{second}\n'
