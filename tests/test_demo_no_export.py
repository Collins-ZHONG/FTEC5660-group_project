"""The offline A demo must validate in memory without exporting results."""

from pathlib import Path

import pytest

from apps.api.app import demo


def test_offline_demo_validates_without_creating_output_files(monkeypatch, capsys):
    def reject_write(*_args, **_kwargs):
        pytest.fail("The offline demo attempted to persist an output file")

    monkeypatch.setattr(Path, "mkdir", reject_write)
    monkeypatch.setattr(Path, "write_text", reject_write)
    monkeypatch.setattr(Path, "write_bytes", reject_write)

    assert demo.run() == 0
    output = capsys.readouterr().out
    assert "106 passed / 0 failed" in output
    assert "50 passed / 0 failed" in output
