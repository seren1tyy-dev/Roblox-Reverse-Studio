# Roblox Reverse Studio

A local-first Roblox project inspection tool. Analyze Rojo-style folders and Roblox XML place/model files without executing game code or modifying source assets.

## Goals

- Build a reliable project inventory (scripts, modules, services and instances).
- Resolve common Luau module references and visualize the dependency graph.
- Flag suspicious or fragile patterns with explainable rules and source locations.
- Keep analysis offline and read-only by default.

## Status

Early development. The first release focuses on Rojo project folders and XML-based `.rbxlx` / `.rbxmx` files. Binary `.rbxl` parsing is not claimed until a dedicated parser is implemented and tested.

## Requirements

- Python 3.11+
- PySide6 for the desktop interface

## Run

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
python -m roblox_reverse_studio
```

## Test

```bash
pytest
```

## Safety and scope

The analyzer performs static inspection only. It never executes Luau, injects into Roblox, hooks a live client, bypasses platform protections, or uploads project files. Findings are heuristics, not proof of exploitability or runtime behavior.
