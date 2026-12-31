from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

from .models import Finding, ProjectReport, ScriptFile

SCRIPT_CLASSES = {"Script", "LocalScript", "ModuleScript"}
SOURCE_EXTENSIONS = {".lua", ".luau"}
IGNORED_DIRS = {".git", ".venv", "node_modules", "__pycache__", "build", "dist"}
SERVICE_RE = re.compile(r'GetService\s*\(\s*["\']([^"\']+)["\']\s*\)')
REQUIRE_RE = re.compile(r'require\s*\(\s*(?:script(?:\s*\.\s*Parent)?(?:\s*\.\s*[A-Za-z_]\w*|\s*:\s*WaitForChild\s*\(\s*["\'][^"\']+["\']\s*\))*)')
DYNAMIC_REQUIRE_RE = re.compile(r'require\s*\(\s*[^s\d]')
RISK_RULES = [
    ("WARN", "REMOTE_WITHOUT_VALIDATION", r'OnServerEvent\s*:\s*Connect', "Review server-side validation for every client-supplied argument.", "RemoteEvent handler"),
    ("WARN", "LOADSTRING", r'\bloadstring\s*\(', "Dynamic code execution is difficult to audit. Avoid it unless there is a tightly controlled need.", "loadstring usage"),
    ("WARN", "HTTP_REQUEST", r'\bHttpService\s*:\s*(?:GetAsync|PostAsync|RequestAsync)\s*\(', "Check endpoint trust, response validation, rate limits and error handling.", "HTTP request"),
    ("INFO", "INFINITE_LOOP", r'while\s+true\s+do', "Confirm the loop yields and has a clear stop condition.", "Unbounded loop"),
    ("INFO", "WAIT_LEGACY", r'\bwait\s*\(', "Consider task.wait for clearer scheduling behavior.", "Legacy wait"),
]


def _line_of(source: str, offset: int) -> int:
    return source.count("\n", 0, offset) + 1


def _xml_scripts(file_path: Path) -> tuple[list[ScriptFile], list[str], int]:
    scripts: list[ScriptFile] = []
    services: set[str] = set()
    count = 0
    try:
        root = ET.parse(file_path).getroot()
    except (ET.ParseError, OSError):
        return scripts, [], 0

    for item in root.iter("Item"):
        count += 1
        class_name = item.attrib.get("class", "Instance")
        props = item.find("Properties")
        if class_name == "DataModel":
            continue
        if class_name in {"Workspace", "Players", "ReplicatedStorage", "ServerScriptService", "StarterPlayer", "StarterGui", "Lighting", "SoundService", "Teams", "ReplicatedFirst"}:
            services.add(class_name)
        if class_name not in SCRIPT_CLASSES or props is None:
            continue
        name_node = props.find("string[@name='Name']")
        name = name_node.text if name_node is not None and name_node.text else class_name
        source_node = props.find("ProtectedString[@name='Source']")
        if source_node is None:
            source_node = props.find("string[@name='Source']")
        source = source_node.text or "" if source_node is not None else ""
        scripts.append(ScriptFile(file_path, name, class_name, source, "Roblox place", len(source.splitlines())))
    return scripts, sorted(services), count


def discover_project(path: str | Path) -> ProjectReport:
    selected = Path(path).expanduser().resolve()
    root = selected if selected.is_dir() else selected.parent
    report = ProjectReport(root=root)

    if selected.is_file() and selected.suffix.lower() in {".rbxlx", ".rbxmx"}:
        found, services, count = _xml_scripts(selected)
        report.scripts.extend(found)
        report.services.extend(services)
        report.instance_count = count
    elif selected.is_dir():
        for file in sorted(selected.rglob("*")):
            if not file.is_file() or any(part in IGNORED_DIRS for part in file.parts):
                continue
            if file.suffix.lower() in SOURCE_EXTENSIONS:
                source = file.read_text(encoding="utf-8", errors="replace")
                lower_name = file.name.lower()
                if lower_name.endswith((".server.lua", ".server.luau")):
                    class_name = "Script"
                elif lower_name.endswith((".client.lua", ".client.luau")):
                    class_name = "LocalScript"
                else:
                    class_name = "ModuleScript"
                script_name = file.name
                for suffix in (".server.lua", ".client.lua", ".server.luau", ".client.luau", ".lua", ".luau"):
                    if lower_name.endswith(suffix):
                        script_name = file.name[:-len(suffix)]
                        break
                report.scripts.append(ScriptFile(file, script_name, class_name, source, str(file.parent.relative_to(root)), len(source.splitlines())))
            elif file.suffix.lower() in {".rbxlx", ".rbxmx"}:
                found, services, count = _xml_scripts(file)
                report.scripts.extend(found)
                report.services.extend(service for service in services if service not in report.services)
                report.instance_count += count
    elif selected.suffix.lower() in {".rbxlx", ".rbxmx"}:
        found, services, count = _xml_scripts(selected)
        report.scripts.extend(found)
        report.services.extend(services)
        report.instance_count = count

    return analyze_report(report)


def _script_key(script: ScriptFile) -> str:
    if script.container == "Roblox place":
        return f"{script.path}::{script.name}"
    return str(script.path)


def analyze_report(report: ProjectReport) -> ProjectReport:
    by_name: dict[str, list[str]] = {}
    for script in report.scripts:
        by_name.setdefault(script.name.lower(), []).append(_script_key(script))
    for script in report.scripts:
        source = script.source
        dependencies: list[str] = []
        for service in SERVICE_RE.findall(source):
            if service not in report.services:
                report.services.append(service)
        for match in REQUIRE_RE.finditer(source):
            expression = match.group(0)
            names = re.findall(r'["\']([^"\']+)["\']', expression)
            if names:
                dependencies.extend(by_name.get(names[-1].lower(), [])[:1])
            else:
                tail = re.findall(r'\.\s*([A-Za-z_]\w*)', expression)
                if tail:
                    dependencies.extend(by_name.get(tail[-1].lower(), [])[:1])
        report.dependencies[_script_key(script)] = sorted(set(dependencies))

        for severity, code, pattern, detail, title in RISK_RULES:
            for match in re.finditer(pattern, source):
                report.findings.append(Finding(severity, code, title, detail, str(script.path), _line_of(source, match.start())))
        if DYNAMIC_REQUIRE_RE.search(source) and not re.search(r'require\s*\(\s*script', source):
            match = DYNAMIC_REQUIRE_RE.search(source)
            report.findings.append(Finding("WARN", "DYNAMIC_REQUIRE", "Dynamic module reference", "This require expression cannot be resolved statically; inspect its input and trust boundary.", str(script.path), _line_of(source, match.start())))
        if script.class_name == "Script" and "Players.LocalPlayer" in source:
            report.findings.append(Finding("WARN", "SERVER_LOCAL_PLAYER", "Client-only API in Script", "Players.LocalPlayer is unavailable to server Scripts. Confirm this code runs in a LocalScript.", str(script.path), _line_of(source, source.index("Players.LocalPlayer"))))

    report.findings.sort(key=lambda f: ({"ERROR": 0, "WARN": 1, "INFO": 2}.get(f.severity, 3), f.path, f.line or 0))
    return report
