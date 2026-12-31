# Roblox Reverse Studio

A local-first static analyzer for Roblox and Rojo projects. It maps instance hierarchies, script containers and statically resolvable ModuleScript references without executing game code or modifying source assets.

## Current analysis capabilities

- Discovers \`.lua\` and \`.luau\` files in Rojo-style source folders.
- Classifies \`.server.lua\` / \`.server.luau\` as Scripts and \`.client.lua\` / \`.client.luau\` as LocalScripts; other Luau files are treated as ModuleScripts.
- Builds a navigable instance tree from source-folder paths and nested Roblox XML \`.rbxlx\` / \`.rbxmx\` Item hierarchies.
- Resolves common static require chains, including \`script.Parent.Module\`, multi-level \`Parent\`, \`WaitForChild("Name")\` and \`FindFirstChild("Name")\`.
- Records unresolved require expressions rather than silently dropping them.
- Detects selected review signals (remote event handlers, dynamic code loading, HTTP requests, legacy wait calls and unbounded loops).
- Exports a Markdown analysis summary.

## Requirements

- Python 3.11+
- PySide6 for the desktop interface

## Run

\`\`\`bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
python -m roblox_reverse_studio
\`\`\`

## Windows desktop build

GitHub Actions builds a Windows x64 desktop package on every push to `main`. Download the `RobloxReverseStudio-Windows-x64` artifact from the [Desktop build workflow](https://github.com/seren1tyy-dev/Roblox-Reverse-Studio/actions/workflows/desktop.yml), extract it, and launch `RobloxReverseStudio.exe`. The graph supports mouse-wheel zoom, drag-to-pan, node selection, and `F` or `0` to fit the complete graph. Selecting a graph node shows its script preview and incoming/outgoing module dependencies.

## Test

\`\`\`bash
pytest
\`\`\`

## Important limitations

- Binary \`.rbxl\` files are not supported yet.
- Rojo project configuration files are not yet interpreted; folder names are used to construct the source hierarchy.
- Static resolution cannot evaluate dynamically constructed paths, aliases stored in variables, runtime-created instances or arbitrary Luau expressions.
- Findings are heuristics, not proof of a vulnerability or runtime behavior.

## Safety and privacy

The analyzer performs static inspection only. It never executes Luau, injects into Roblox, hooks a live client, bypasses platform protections, or uploads project files.
