from pathlib import Path

from roblox_reverse_studio.analyzer import discover_project


def test_discovers_luau_and_reports_static_signals(tmp_path: Path):
    (tmp_path / "Main.server.lua").write_text(
        'local Players = game:GetService("Players")\n'
        'while true do\n task.wait(1)\nend\n'
        'Players.PlayerAdded:Connect(function(player) end)\n',
        encoding="utf-8",
    )
    (tmp_path / "Inventory.lua").write_text("return {}\n", encoding="utf-8")

    report = discover_project(tmp_path)

    assert len(report.scripts) == 2
    assert report.total_lines == 6
    assert "Players" in report.services
    assert any(f.code == "INFINITE_LOOP" for f in report.findings)
    assert any(f.code == "WAIT_LEGACY" for f in report.findings)


def test_reads_xml_script_source_and_preserves_instance_tree(tmp_path: Path):
    place = tmp_path / "place.rbxlx"
    place.write_text(
        '<roblox><Item class="DataModel"><Item class="Workspace"><Properties>'
        '<string name="Name">Workspace</string></Properties>'
        '<Item class="Folder"><Properties><string name="Name">Systems</string></Properties>'
        '<Item class="ModuleScript"><Properties><string name="Name">Inventory</string>'
        '<ProtectedString name="Source">return {}</ProtectedString>'
        '</Properties></Item></Item></Item></Item></roblox>',
        encoding="utf-8",
    )

    report = discover_project(place)

    assert len(report.scripts) == 1
    assert report.scripts[0].name == "Inventory"
    assert report.scripts[0].class_name == "ModuleScript"
    assert "Workspace" in report.services
    assert any(node.name == "Systems" and node.class_name == "Folder" for node in report.instances.values())
    assert any(node.name == "Inventory" and node.parent_id for node in report.instances.values())


def test_detects_remote_function_server_handlers(tmp_path: Path):
    (tmp_path / "Server.server.lua").write_text(
        'local remote = game:GetService("ReplicatedStorage").Lookup\nremote.OnServerInvoke = function(player, query) return query end\n',
        encoding="utf-8",
    )
    report = discover_project(tmp_path)
    assert any(f.code == "REMOTE_FUNCTION_WITHOUT_VALIDATION" for f in report.findings)


def test_empty_folder_is_valid(tmp_path: Path):
    report = discover_project(tmp_path)
    assert report.scripts == []
    assert report.findings == []
    assert report.instances["root"].class_name == "DataModel"


def test_resolves_nested_parent_and_waitforchild_module_references(tmp_path: Path):
    (tmp_path / "ServerScriptService" / "Systems").mkdir(parents=True)
    (tmp_path / "ServerScriptService" / "Systems" / "Inventory.lua").write_text("return {}\n", encoding="utf-8")
    (tmp_path / "ServerScriptService" / "Controllers").mkdir(parents=True)
    (tmp_path / "ServerScriptService" / "Controllers" / "Main.server.lua").write_text(
        'local Inventory = require(script.Parent.Parent.Systems:WaitForChild("Inventory"))\n',
        encoding="utf-8",
    )

    report = discover_project(tmp_path)
    main = next(item for item in report.scripts if item.name == "Main")
    inventory = next(item for item in report.scripts if item.name == "Inventory")

    assert report.dependencies[main.instance_id] == [inventory.instance_id]
    assert report.unresolved_references == []


def test_unresolved_dynamic_require_is_reported(tmp_path: Path):
    (tmp_path / "Main.server.lua").write_text("local module = require(getModule())\n", encoding="utf-8")

    report = discover_project(tmp_path)

    assert len(report.unresolved_references) == 1
    assert report.unresolved_references[0][1] == "getModule()"


def test_detects_circular_dependencies_and_unused_modules(tmp_path: Path):
    (tmp_path / "A.lua").write_text('return require(script.Parent.B)\\n', encoding="utf-8")
    (tmp_path / "B.lua").write_text('return require(script.Parent.A)\\n', encoding="utf-8")
    (tmp_path / "Unused.lua").write_text('return {}\\n', encoding="utf-8")
    report = discover_project(tmp_path)
    assert len(report.circular_dependencies) == 1
    assert len(report.unused_modules) == 1


def test_maps_remote_event_client_server_usage(tmp_path: Path):
    import xml.sax.saxutils as xml_escape
    (tmp_path / "place.rbxlx").write_text(
        '<roblox><Item class="DataModel"><Item class="ReplicatedStorage"><Properties><string name="Name">ReplicatedStorage</string></Properties>'
        '<Item class="RemoteEvent"><Properties><string name="Name">PurchaseEvent</string></Properties></Item>'
        '</Item></Item></roblox>', encoding="utf-8")
    (tmp_path / "Client.client.lua").write_text(
        'local remote = game:GetService("ReplicatedStorage"):WaitForChild("PurchaseEvent")\\nremote:FireServer()\\n', encoding="utf-8")
    (tmp_path / "Server.server.lua").write_text(
        'local remote = game:GetService("ReplicatedStorage"):WaitForChild("PurchaseEvent")\\nremote.OnServerEvent:Connect(function() end)\\n', encoding="utf-8")
    report = discover_project(tmp_path)
    assert report.remote_links
    assert report.remote_links[0].client_scripts
    assert report.remote_links[0].server_scripts

def test_cycle_detection_handles_large_dependency_chains_without_recursion():
    from roblox_reverse_studio.relationships import _cycles

    graph = {f"node-{index}": [f"node-{index + 1}"] for index in range(2500)}
    graph["node-2500"] = ["node-0"]

    cycles = _cycles(graph)

    assert len(cycles) == 1
    assert len(cycles[0]) == 2501


def test_remote_analysis_keeps_same_named_instances_in_different_services(tmp_path: Path):
    place = tmp_path / "place.rbxlx"
    place.write_text(
        '<roblox><Item class="DataModel">'
        '<Item class="ReplicatedStorage"><Properties><string name="Name">ReplicatedStorage</string></Properties>'
        '<Item class="RemoteEvent"><Properties><string name="Name">Update</string></Properties></Item></Item>'
        '<Item class="Workspace"><Properties><string name="Name">Workspace</string></Properties>'
        '<Item class="RemoteEvent"><Properties><string name="Name">Update</string></Properties></Item></Item>'
        '</Item></roblox>', encoding="utf-8")
    (tmp_path / "Client.client.lua").write_text(
        'local remote = game:GetService("ReplicatedStorage"):WaitForChild("Update")\nremote:FireServer()\n',
        encoding="utf-8")
    report = discover_project(tmp_path)

    matching = [link for link in report.remote_links if link.remote_name == "Update"]
    assert len(matching) == 2
    assert all(link.client_scripts for link in matching)


def test_skips_oversized_luau_sources_with_finding(tmp_path: Path):
    source = tmp_path / "Large.server.luau"
    source.write_text("--" + ("x" * (2 * 1024 * 1024)), encoding="utf-8")

    report = discover_project(tmp_path)

    assert report.scripts == []
    assert any(f.code == "SOURCE_TOO_LARGE" for f in report.findings)


def test_skips_oversized_roblox_xml_place_with_finding(tmp_path: Path):
    place = tmp_path / "Large.rbxlx"
    place.write_text("<roblox>" + (" " * (2 * 1024 * 1024)) + "</roblox>", encoding="utf-8")

    report = discover_project(place)

    assert report.scripts == []
    assert any(f.code == "SOURCE_TOO_LARGE" for f in report.findings)
