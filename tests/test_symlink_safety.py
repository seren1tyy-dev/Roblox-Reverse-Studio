from pathlib import Path

import pytest

from roblox_reverse_studio.analyzer import discover_project


def test_discovery_skips_symlinked_source_outside_project(tmp_path: Path):
    project = tmp_path / "project"
    project.mkdir()
    external = tmp_path / "outside.lua"
    external.write_text("while true do task.wait(1) end\n", encoding="utf-8")
    (project / "Linked.server.lua").symlink_to(external)

    report = discover_project(project)

    assert report.scripts == []
    assert not any(f.code == "INFINITE_LOOP" for f in report.findings)
