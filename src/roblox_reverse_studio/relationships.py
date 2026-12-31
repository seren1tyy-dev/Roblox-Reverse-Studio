from __future__ import annotations

import re

from .models import ProjectReport, RemoteLink

REMOTE_CLASSES = {"RemoteEvent", "RemoteFunction"}
REMOTE_LITERAL = re.compile(r'(?:(?:WaitForChild|FindFirstChild)\s*\(\s*["\']([^"\']+)["\']\s*\)|\.\s*([A-Za-z_]\w*))')
SERVER_SIGNALS = re.compile(r'\b(OnServerEvent|OnServerInvoke)\b')
CLIENT_SIGNALS = re.compile(r'\b(OnClientEvent|OnClientInvoke)\b')
FIRE_SIGNALS = re.compile(r'\b(FireServer|InvokeServer|FireClient|FireAllClients|InvokeClient)\s*\(')


def _cycles(graph: dict[str, list[str]]) -> list[list[str]]:
    """Return strongly connected dependency groups without recursive DFS.

    Iterative Kosaraju avoids Python's recursion limit on large generated projects.
    """
    nodes = set(graph)
    reverse: dict[str, list[str]] = {node: [] for node in nodes}
    for source, targets in graph.items():
        for target in targets:
            nodes.add(target)
            reverse.setdefault(target, []).append(source)
            reverse.setdefault(source, [])

    visited: set[str] = set()
    order: list[str] = []
    for start in nodes:
        if start in visited:
            continue
        visited.add(start)
        stack: list[tuple[str, object]] = [(start, iter(graph.get(start, [])))]
        while stack:
            node, children = stack[-1]
            try:
                target = next(children)
            except StopIteration:
                order.append(node)
                stack.pop()
                continue
            if target not in visited:
                visited.add(target)
                stack.append((target, iter(graph.get(target, []))))

    assigned: set[str] = set()
    result: list[list[str]] = []
    for start in reversed(order):
        if start in assigned:
            continue
        component: list[str] = []
        pending = [start]
        assigned.add(start)
        while pending:
            node = pending.pop()
            component.append(node)
            for target in reverse.get(node, []):
                if target not in assigned:
                    assigned.add(target)
                    pending.append(target)
        if len(component) > 1 or start in graph.get(start, []):
            result.append(sorted(component))
    return result


def analyze_relationships(report: ProjectReport) -> ProjectReport:
    report.circular_dependencies = _cycles(report.dependencies)
    used = {target for targets in report.dependencies.values() for target in targets}
    report.unused_modules = [
        script.instance_id for script in report.scripts
        if script.class_name == "ModuleScript" and script.instance_id not in used
    ]

    # Keep every instance: Roblox projects can contain same-named remotes in
    # different folders/services, so a name-keyed dict silently lost valid nodes.
    remotes = [
        node for node in report.instances.values()
        if node.class_name in REMOTE_CLASSES
    ]
    links: dict[str, RemoteLink] = {
        node.id: RemoteLink(node.id, node.name, node.class_name) for node in remotes
    }
    report.client_server_links.clear()

    for script in report.scripts:
        referenced_names = {
            left or right for left, right in REMOTE_LITERAL.findall(script.source)
        }
        for node in remotes:
            if node.name not in referenced_names and node.name not in script.source:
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
