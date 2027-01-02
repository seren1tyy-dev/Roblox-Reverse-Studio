from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

from .models import Finding, InstanceNode, ProjectReport, ScriptFile
from .relationships import analyze_relationships

SCRIPT_CLASSES = {"Script", "LocalScript", "ModuleScript"}
SOURCE_EXTENSIONS = {".lua", ".luau"}
IGNORED_DIRS = {".git", ".venv", "node_modules", "__pycache__", "build", "dist", ".pytest_cache"}
MAX_SOURCE_BYTES = 2 * 1024 * 1024
SERVICE_RE = re.compile(r'GetService\s*\(\s*["\']([^"\']+)["\']\s*\)')
RISK_RULES = [
    ("WARN", "REMOTE_WITHOUT_VALIDATION", r'OnServerEvent\s*:\s*Connect', "Review server-side validation for every client-supplied argument.", "RemoteEvent handler"),
    ("WARN", "REMOTE_FUNCTION_WITHOUT_VALIDATION", r"OnServerInvoke\s*=", "Validate every client-supplied argument and enforce server-side permissions before returning data.", "RemoteFunction handler"),
    ("WARN", "LOADSTRING", r'\bloadstring\s*\(', "Dynamic code execution is difficult to audit. Avoid it unless there is a tightly controlled need.", "loadstring usage"),
    ("WARN", "HTTP_REQUEST", r'\bHttpService\s*:\s*(?:GetAsync|PostAsync|RequestAsync)\s*\(', "Check endpoint trust, response validation, rate limits and error handling.", "HTTP request"),
    ("INFO", "INFINITE_LOOP", r'while\s+true\s+do', "Confirm the loop yields and has a clear stop condition.", "Unbounded loop"),
    ("INFO", "WAIT_LEGACY", r'\bwait\s*\(', "Consider task.wait for clearer scheduling behavior.", "Legacy wait"),
]
CHAIN_TOKEN_RE = re.compile(r'\s*(?:\.\s*([A-Za-z_]\w*)|:\s*(WaitForChild|FindFirstChild)\s*\(\s*["\']([^"\']+)["\']\s*\))')


def _line_of(source: str, offset: int) -> int:
    return source.count("\n", 0, offset) + 1


def _script_type(file: Path) -> str:
    name = file.name.lower()
    if name.endswith((".server.lua", ".server.luau")):
        return "Script"
    if name.endswith((".client.lua", ".client.luau")):
        return "LocalScript"
    return "ModuleScript"


def _script_name(file: Path) -> str:
    name = file.name
    for suffix in (".server.lua", ".client.lua", ".server.luau", ".client.luau", ".lua", ".luau"):
        if name.lower().endswith(suffix):
            return name[:-len(suffix)]
    return file.stem


def _add_node(report: ProjectReport, node_id: str, name: str, class_name: str,
              parent_id: str | None, source_path: str | None = None) -> str:
    report.instances[node_id] = InstanceNode(node_id, name, class_name, parent_id, source_path)
    return node_id


def _xml_scripts(file_path: Path, report: ProjectReport) -> None:
    try:
        if file_path.stat().st_size > MAX_SOURCE_BYTES:
            report.findings.append(Finding("WARN", "SOURCE_TOO_LARGE", "Roblox source file skipped",
                                           f"File exceeds the {MAX_SOURCE_BYTES}-byte analysis limit.",
                                           str(file_path)))
            return
        root = ET.parse(file_path).getroot()
    except (ET.ParseError, OSError) as exc:
        report.findings.append(Finding("WARN", "XML_PARSE_ERROR", "Could not parse Roblox XML", str(exc), str(file_path)))
        return

    def visit(item: ET.Element, parent_id: str, ordinal: int) -> None:
        class_name = item.attrib.get("class", "Instance")
        props = item.find("Properties")
        name_node = props.find("string[@name='Name']") if props is not None else None
        name = name_node.text if name_node is not None and name_node.text else class_name
        node_id = f"{parent_id}/{name}[{ordinal}]"
        source_path = str(file_path)
        _add_node(report, node_id, name, class_name, parent_id, source_path)
        if class_name in SCRIPT_CLASSES and props is not None:
            source_node = props.find("ProtectedString[@name='Source']")
            if source_node is None:
                source_node = props.find("string[@name='Source']")
            source = (source_node.text or "") if source_node is not None else ""
            script = ScriptFile(file_path, name, class_name, source, "Roblox place", len(source.splitlines()), node_id)
            report.scripts.append(script)
        if class_name in {"Workspace", "Players", "ReplicatedStorage", "ServerScriptService", "StarterPlayer", "StarterGui", "Lighting", "SoundService", "Teams", "ReplicatedFirst"}:
            if name not in report.services:
                report.services.append(name)
        child_index = 0
        for child in item.findall("Item"):
            child_index += 1
            visit(child, node_id, child_index)

    file_root = f"root/@{file_path.name}"
    if file_root not in report.instances:
        _add_node(report, file_root, file_path.name, "RobloxFile", "root", str(file_path))
    for index, item in enumerate(root.findall("Item"), start=1):
        visit(item, file_root, index)


def _discover_folder(path: Path, report: ProjectReport) -> None:
    root_id = "root"
    _add_node(report, root_id, path.name or "Project", "DataModel", None)
    for file in sorted(path.rglob("*")):
        relative = file.relative_to(path)
        if any(part in IGNORED_DIRS for part in relative.parts):
            continue
        # Do not follow or read symlinked files. A project may contain a link
        # to source outside its root; scanning it would unexpectedly disclose
        # unrelated local content in the analysis report.
        if file.is_symlink():
            continue
        if not file.is_file():
            continue
        if file.suffix.lower() not in SOURCE_EXTENSIONS:
            if file.suffix.lower() in {".rbxlx", ".rbxmx"}:
                _xml_scripts(file, report)
            continue
        try:
            if file.stat().st_size > MAX_SOURCE_BYTES:
                report.findings.append(Finding("WARN", "SOURCE_TOO_LARGE", "Roblox source file skipped",
                                               f"File exceeds the {MAX_SOURCE_BYTES}-byte analysis limit.",
                                               str(file)))
                continue
            source = file.read_text(encoding="utf-8", errors="replace")
        except OSError:
            report.findings.append(Finding("WARN", "SOURCE_READ_ERROR", "Roblox source file skipped",
                                           "The file could not be read.", str(file)))
            continue
        name = _script_name(file)
        class_name = _script_type(file)
        parent_id = root_id
        for folder in relative.parts[:-1]:
            candidate = f"{parent_id}/{folder}"
            if candidate not in report.instances:
                folder_class = folder if folder in {"Workspace", "Players", "ReplicatedStorage", "ServerScriptService", "StarterPlayer", "StarterGui", "Lighting", "SoundService", "Teams", "ReplicatedFirst"} else "Folder"
                _add_node(report, candidate, folder, folder_class, parent_id)
                if folder_class != "Folder" and folder not in report.services:
                    report.services.append(folder)
            parent_id = candidate
        node_id = f"{parent_id}/{name}<{class_name}>"
        _add_node(report, node_id, name, class_name, parent_id, str(file))
        report.scripts.append(ScriptFile(file, name, class_name, source, str(file.parent.relative_to(path)), len(source.splitlines()), node_id))


def _balanced_require_expressions(source: str):
    pattern = re.compile(r'\brequire\s*\(')
    for match in pattern.finditer(source):
        start = match.end()
        depth = 1
        quote = None
        escaped = False
        for index in range(start, len(source)):
            char = source[index]
            if quote:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == quote:
                    quote = None
                continue
            if char in ("'", '"'):
                quote = char
            elif char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
                if depth == 0:
                    yield source[start:index].strip(), match.start()
                    break


def _resolve_chain(expression: str, script: ScriptFile, report: ProjectReport) -> str | None:
    if not expression.startswith("script"):
        return None
    current = script.instance_id
    remainder = expression[len("script"):]
    position = 0
    while position < len(remainder):
        match = CHAIN_TOKEN_RE.match(remainder, position)
        if not match:
            if remainder[position:].strip():
                return None
            break
        property_name, method_name, argument = match.groups()
        if property_name:
            if property_name == "Parent":
                node = report.instances.get(current)
                if not node or node.parent_id is None:
                    return None
                current = node.parent_id
            else:
                parent = report.instances.get(current)
                if not parent:
                    return None
                candidates = [node for node in report.instances.values()
                              if node.parent_id == current and node.name == property_name]
                if not candidates:
                    return None
                current = candidates[0].id
        else:
            parent = report.instances.get(current)
            if not parent:
                return None
            candidates = [node for node in report.instances.values()
                          if node.parent_id == current and node.name == argument]
            if not candidates:
                return None
            current = candidates[0].id
        position = match.end()
    return current if current in report.instances else None


def analyze_report(report: ProjectReport) -> ProjectReport:
    report.dependencies.clear()
    report.unresolved_references.clear()
    report.findings = [f for f in report.findings if f.code in {"XML_PARSE_ERROR", "SOURCE_TOO_LARGE", "SOURCE_READ_ERROR"}]
    for script in report.scripts:
        source = script.source
        key = script.instance_id or str(script.path)
        dependencies: list[str] = []
        for service in SERVICE_RE.findall(source):
            if service not in report.services:
                report.services.append(service)
        for expression, offset in _balanced_require_expressions(source):
            target = _resolve_chain(expression, script, report)
            if target:
                dependencies.append(target)
            else:
                report.unresolved_references.append((key, expression, _line_of(source, offset)))
        report.dependencies[key] = sorted(set(dependencies))

        for severity, code, pattern, detail, title in RISK_RULES:
            for match in re.finditer(pattern, source):
                report.findings.append(Finding(severity, code, title, detail, str(script.path), _line_of(source, match.start())))
        if script.class_name == "Script" and "Players.LocalPlayer" in source:
            offset = source.index("Players.LocalPlayer")
            report.findings.append(Finding("WARN", "SERVER_LOCAL_PLAYER", "Client-only API in Script", "Players.LocalPlayer is unavailable to server Scripts. Confirm this code runs in a LocalScript.", str(script.path), _line_of(source, offset)))

    report.instance_count = len(report.instances)
    report.findings.sort(key=lambda f: ({"ERROR": 0, "WARN": 1, "INFO": 2}.get(f.severity, 3), f.path, f.line or 0))
    analyze_relationships(report)
    return report


def discover_project(path: str | Path) -> ProjectReport:
    selected = Path(path).expanduser().resolve()
    root = selected if selected.is_dir() else selected.parent
    report = ProjectReport(root=root)
    if selected.is_dir():
        _discover_folder(selected, report)
    elif selected.is_file() and selected.suffix.lower() in {".rbxlx", ".rbxmx"}:
        _add_node(report, "root", selected.stem, "DataModel", None)
        _xml_scripts(selected, report)
    return analyze_report(report)
