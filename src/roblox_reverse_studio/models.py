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
    instance_id: str = ""


@dataclass(slots=True)
class InstanceNode:
    id: str
    name: str
    class_name: str
    parent_id: str | None = None
    source_path: str | None = None


@dataclass(slots=True)
class Finding:
    severity: str
    code: str
    title: str
    detail: str
    path: str
    line: int | None = None


@dataclass(slots=True)
class RemoteLink:
    remote_id: str
    remote_name: str
    remote_class: str
    client_scripts: list[str] = field(default_factory=list)
    server_scripts: list[str] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)


@dataclass(slots=True)
class ProjectReport:
    root: Path
    scripts: list[ScriptFile] = field(default_factory=list)
    dependencies: dict[str, list[str]] = field(default_factory=dict)
    findings: list[Finding] = field(default_factory=list)
    services: list[str] = field(default_factory=list)
    instance_count: int = 0
    instances: dict[str, InstanceNode] = field(default_factory=dict)
    unresolved_references: list[tuple[str, str, int]] = field(default_factory=list)
    circular_dependencies: list[list[str]] = field(default_factory=list)
    unused_modules: list[str] = field(default_factory=list)
    remote_links: list[RemoteLink] = field(default_factory=list)
    client_server_links: list[tuple[str, str, str]] = field(default_factory=list)

    @property
    def module_count(self) -> int:
        return sum(item.class_name == "ModuleScript" for item in self.scripts)

    @property
    def total_lines(self) -> int:
        return sum(item.line_count for item in self.scripts)
