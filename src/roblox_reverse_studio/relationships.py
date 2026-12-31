from __future__ import annotations

import re
from collections import defaultdict

from .models import ProjectReport, RemoteLink

REMOTE_CLASSES = {"RemoteEvent", "RemoteFunction"}
REMOTE_LITERAL = re.compile(r'(?:(?:WaitForChild|FindFirstChild)\s*\(\s*["\']([^"\']+)["\']\s*\)|\.\s*([A-Za-z_]\w*))')
SERVER_SIGNALS = re.compile(r'\b(OnServerEvent|OnServerInvoke)\b')
CLIENT_SIGNALS = re.compile(r'\b(OnClientEvent|OnClientInvoke)\b')
FIRE_SIGNALS = re.compile(r'\b(FireServer|InvokeServer|FireClient|FireAllClients|InvokeClient)\s*\(')


def _cycles(graph: dict[str, list[str]]) -> list[list[str]]:
    index = 0
    stack: list[str] = []
    on_stack: set[str] = set()
    indices: dict[str, int] = {}
    low: dict[str, int] = {}
    result: list[list[str]] = []

    def visit(node: str) -> None:
        nonlocal index
        indices[node] = low[node] = index
        index += 1
        stack.append(node)
        on_stack.add(node)
        for target in graph.get(node, []):
            if target not in indices:
                visit(target)
                low[node] = min(low[node], low[target])
            elif target in on_stack:
                low[node] = min(low[node], indices[target])
        if low[node] == indices[node]:
            component: list[str] = []
            while True:
                member = stack.pop()
                on_stack.remove(member)
                component.append(member)
                if member == node:
                    break
            if len(component) > 1 or node in graph.get(node, []):
                result.append(component)

    for node in graph:
        if node not in indices:
            visit(node)
    return result


def analyze_relationships(report: ProjectReport) -> ProjectReport:
    report.circular_dependencies = _cycles(report.dependencies)
    used = {target for targets in report.dependencies.values() for target in targets}
    report.unused_modules = [
        script.instance_id for script in report.scripts
        if script.class_name == "ModuleScript" and script.instance_id not in used
    ]

    remotes = {
        node.name: node for node in report.instances.values()
        if node.class_name in REMOTE_CLASSES
    }
    links: dict[str, RemoteLink] = {
        node.id: RemoteLink(node.id, node.name, node.class_name) for node in remotes.values()
    }
    report.client_server_links.clear()

    for script in report.scripts:
        referenced_names = {
            left or right for left, right in REMOTE_LITERAL.findall(script.source)
        }
        for remote_name, node in remotes.items():
            if remote_name not in referenced_names and remote_name not in script.source:
                continue
            link = links[node.id]
            signals = SERVER_SIGNALS.findall(script.source)
            client_signals = CLIENT_SIGNALS.findall(script.source)
            fires = FIRE_SIGNALS.findall(script.source)
            if script.class_name == "Script" and (signals or "InvokeServer" in script.source):
                link.server_scripts.append(script.instance_id)
                link.evidence.extend(signals or ["InvokeServer"])
            if script.class_name == "LocalScript" and (client_signals or any(x in fires for x in ("FireServer", "InvokeServer", "FireClient", "InvokeClient"))):
                link.client_scripts.append(script.instance_id)
                link.evidence.extend(client_signals or fires)
            if script.class_name == "LocalScript" and any(x in fires for x in ("FireServer", "InvokeServer")):
                report.client_server_links.append((script.instance_id, node.id, "client → server"))
            if script.class_name == "Script" and any(x in fires for x in ("FireClient", "FireAllClients", "InvokeClient")):
                report.client_server_links.append((script.instance_id, node.id, "server → client"))

    report.remote_links = [
        RemoteLink(item.remote_id, item.remote_name, item.remote_class,
                   sorted(set(item.client_scripts)), sorted(set(item.server_scripts)),
                   sorted(set(item.evidence)))
        for item in links.values()
        if item.client_scripts or item.server_scripts
    ]
    return report
