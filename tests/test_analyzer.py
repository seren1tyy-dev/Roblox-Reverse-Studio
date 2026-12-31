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


def test_reads_xml_script_source(tmp_path: Path):
    place = tmp_path / "place.rbxlx"
    place.write_text(
        '<roblox><Item class="DataModel"><Item class="Workspace"><Properties>'
        '<string name="Name">Workspace</string></Properties></Item>'
        '<Item class="Script"><Properties><string name="Name">Hello</string>'
        '<ProtectedString name="Source">print("hello")</ProtectedString>'
        '</Properties></Item></Item></roblox>',
        encoding="utf-8",
    )

    report = discover_project(place)

    assert len(report.scripts) == 1
    assert report.scripts[0].name == "Hello"
    assert 'print("hello")' in report.scripts[0].source
    assert "Workspace" in report.services


def test_empty_folder_is_valid(tmp_path: Path):
    report = discover_project(tmp_path)
    assert report.scripts == []
    assert report.findings == []


def test_resolves_module_reference_and_rojo_suffixes(tmp_path: Path):
    (tmp_path / "Main.server.lua").write_text(
        'local Inventory = require(script.Parent.Inventory)\n',
        encoding="utf-8",
    )
    (tmp_path / "Inventory.lua").write_text("return {}\n", encoding="utf-8")
    (tmp_path / "Client.client.luau").write_text("print('client')\n", encoding="utf-8")

    report = discover_project(tmp_path)
    classes = {item.name: item.class_name for item in report.scripts}
    main_path = str(tmp_path / "Main.server.lua")

    assert classes == {"Main": "Script", "Inventory": "ModuleScript", "Client": "LocalScript"}
    assert report.module_count == 1
    assert report.dependencies[main_path] == [str(tmp_path / "Inventory.lua")]
