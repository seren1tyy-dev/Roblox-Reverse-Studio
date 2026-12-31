from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(slots=True)
class ScriptFile:
    path: Path
    name: str
    class_name: str
    source: str
    container: str = "Unknown"
    line_count: int = 0


@dataclass(slots=True)
class Finding:
    severity: str
    code: str
    title: str
    detail: str
    path: str
    line: int | None = None


@dataclass(slots=True)
class ProjectReport:
    root: Path
    scripts: list[ScriptFile] = field(default_factory=list)
    dependencies: dict[str, list[str]] = field(default_factory=dict)
    findings: list[Finding] = field(default_factory=list)
    services: list[str] = field(default_factory=list)
    instance_count: int = 0

    @property
    def module_count(self) -> int:
        return sum(item.class_name == "ModuleScript" or item.path.suffix.lower() == ".luau" and "module" in item.name.lower() for item in self.scripts)

    @property
    def total_lines(self) -> int:
        return sum(item.line_count for item in self.scripts)
