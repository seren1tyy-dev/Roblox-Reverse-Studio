from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QFileDialog, QFrame, QHBoxLayout, QLabel,
    QMainWindow, QMessageBox, QPushButton, QSplitter, QTableWidget,
    QTableWidgetItem, QTextEdit, QVBoxLayout, QWidget, QHeaderView, QTabWidget,
    QTreeWidget, QTreeWidgetItem
)

from .analyzer import discover_project
from .models import ProjectReport
from .graph import DependencyGraph


STYLESHEET = """
QMainWindow, QWidget { background: #0b0d12; color: #e8ebf2; font-family: 'Segoe UI'; font-size: 13px; }
QFrame#Sidebar { background: #0e1118; border-right: 1px solid #202532; }
QFrame#Topbar { background: #0e1118; border-bottom: 1px solid #202532; }
QLabel#Brand { color: #f5f7fb; font-size: 17px; font-weight: 700; }
QLabel#Eyebrow { color: #828b9d; font-size: 10px; font-weight: 700; letter-spacing: 1px; }
QLabel#PageTitle { color: #f6f7fb; font-size: 24px; font-weight: 700; }
QLabel#Muted { color: #8c95a6; }
QLabel#Metric { color: #f6f7fb; font-size: 27px; font-weight: 700; }
QFrame#MetricCard, QFrame#Panel { background: #111620; border: 1px solid #222b3a; border-radius: 12px; }
QPushButton { background: #171e2b; color: #dce3ef; border: 1px solid #2a3547; border-radius: 8px; padding: 9px 13px; font-weight: 600; }
QPushButton:hover { background: #202b3d; border-color: #43536c; }
QPushButton#Primary { background: #c4f06b; color: #10150a; border: none; }
QPushButton#Primary:hover { background: #d2fa82; }
QPushButton#Nav { text-align: left; background: transparent; border: none; color: #9aa4b6; padding: 11px 12px; }
QPushButton#Nav:checked { background: #1b2533; color: #e7f4ce; border-left: 2px solid #c4f06b; }
QTableWidget { background: #111620; alternate-background-color: #141b27; border: none; gridline-color: #222b3a; selection-background-color: #263548; selection-color: #ffffff; }
QHeaderView::section { background: #151c28; color: #8792a5; border: none; padding: 10px; font-size: 10px; font-weight: 700; }
QTextEdit { background: #0e131c; border: 1px solid #222b3a; border-radius: 8px; color: #cbd4e2; padding: 9px; }
QScrollBar:vertical { background: #0e1118; width: 8px; }
QScrollBar::handle:vertical { background: #303b4d; border-radius: 4px; min-height: 24px; }
"""


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.report: ProjectReport | None = None
        self.setWindowTitle("Roblox Reverse Studio")
        self.resize(1240, 800)
        self.setMinimumSize(980, 650)
        self.setStyleSheet(STYLESHEET)
        self._build_ui()

    def _build_ui(self) -> None:
        shell = QWidget()
        outer = QHBoxLayout(shell)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(214)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(16, 22, 16, 18)
        side.setSpacing(8)
        brand = QLabel("◈  REVERSE STUDIO")
        brand.setObjectName("Brand")
        side.addWidget(brand)
        side.addSpacing(28)
        eyebrow = QLabel("WORKSPACE")
        eyebrow.setObjectName("Eyebrow")
        side.addWidget(eyebrow)
        self.nav_buttons = {}
        for label in ("Overview", "Explorer", "Scripts", "Dependencies", "Findings"):
            button = QPushButton("   " + label)
            button.setObjectName("Nav")
            button.setCheckable(True)
            button.setChecked(label == "Overview")
            button.clicked.connect(lambda checked=False, name=label: self.navigate(name))
            self.nav_buttons[label] = button
            side.addWidget(button)
        side.addStretch()
        local = QLabel("LOCAL ANALYSIS")
        local.setObjectName("Eyebrow")
        side.addWidget(local)
        privacy = QLabel("⌁  Files stay on this device\n    Nothing is uploaded.")
        privacy.setObjectName("Muted")
        side.addWidget(privacy)

        main = QWidget()
        layout = QVBoxLayout(main)
        layout.setContentsMargins(26, 22, 26, 22)
        layout.setSpacing(18)

        top = QFrame()
        top.setObjectName("Topbar")
        top_layout = QHBoxLayout(top)
        top_layout.setContentsMargins(0, 0, 0, 14)
        path_label = QLabel("PROJECT  /  <span style='color:#e8ebf2'>No project opened</span>")
        path_label.setObjectName("Muted")
        self.path_label = path_label
        top_layout.addWidget(path_label)
        top_layout.addStretch()
        scan = QPushButton("＋  Open project")
        scan.setObjectName("Primary")
        scan.clicked.connect(self.open_project)
        top_layout.addWidget(scan)
        layout.addWidget(top)

        heading = QHBoxLayout()
        titles = QVBoxLayout()
        eyebrow = QLabel("PROJECT INTELLIGENCE")
        eyebrow.setObjectName("Eyebrow")
        title = QLabel("Project overview")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Map the structure. Understand the code. Find issues early.")
        subtitle.setObjectName("Muted")
        titles.addWidget(eyebrow)
        titles.addWidget(title)
        titles.addWidget(subtitle)
        heading.addLayout(titles)
        heading.addStretch()
        self.status = QLabel("●  Waiting for a project")
        self.status.setStyleSheet("color:#8994a6; padding:8px 12px; background:#141b27; border-radius:8px;")
        heading.addWidget(self.status, alignment=Qt.AlignmentFlag.AlignTop)
        layout.addLayout(heading)

        metrics = QHBoxLayout()
        self.metric_labels: dict[str, QLabel] = {}
        for key, label in (("scripts", "SCRIPTS"), ("modules", "MODULES"), ("lines", "LINES OF CODE"), ("findings", "FINDINGS")):
            card = QFrame()
            card.setObjectName("MetricCard")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(16, 13, 16, 13)
            small = QLabel(label)
            small.setObjectName("Eyebrow")
            number = QLabel("—")
            number.setObjectName("Metric")
            self.metric_labels[key] = number
            card_layout.addWidget(small)
            card_layout.addWidget(number)
            metrics.addWidget(card)
        layout.addLayout(metrics)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        left = QFrame()
        left.setObjectName("Panel")
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(15, 14, 15, 15)
        header = QHBoxLayout()
        header.addWidget(QLabel("Script inventory"))
        self.script_count = QLabel("0 files")
        self.script_count.setObjectName("Muted")
        header.addStretch()
        header.addWidget(self.script_count)
        left_layout.addLayout(header)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["NAME", "TYPE", "LOCATION", "LINES"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.itemSelectionChanged.connect(self.show_selected_script)

        self.explorer = QTreeWidget()
        self.explorer.setHeaderLabels(["INSTANCE", "CLASS"])
        self.explorer.setAlternatingRowColors(True)
        self.explorer.itemSelectionChanged.connect(self.show_selected_instance)

        self.left_tabs = QTabWidget()
        self.left_tabs.addTab(self.table, "Scripts")
        self.left_tabs.addTab(self.explorer, "Hierarchy")
        left_layout.addWidget(self.left_tabs)

        right = QFrame()
        right.setObjectName("Panel")
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(15, 14, 15, 15)
        right_layout.addWidget(QLabel("Analysis details"))
        self.tabs = QTabWidget()
        self.details = QTextEdit()
        self.details.setReadOnly(True)
        self.details.setPlaceholderText("Open a project to inspect scripts, dependencies and findings.")
        self.graph = DependencyGraph()
        self.graph.node_selected.connect(self.show_graph_node)
        self.tabs.addTab(self.details, "Details")
        self.tabs.addTab(self.graph, "Dependency map")
        right_layout.addWidget(self.tabs)
        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setSizes([720, 390])
        layout.addWidget(splitter, 1)

        footer = QHBoxLayout()
        self.footer_label = QLabel("Supports Rojo folders and XML place/model files (.rbxlx, .rbxmx).")
        self.footer_label.setObjectName("Muted")
        footer.addWidget(self.footer_label)
        footer.addStretch()
        self.export_button = QPushButton("Export report")
        self.export_button.setEnabled(False)
        self.export_button.clicked.connect(self.export_report)
        footer.addWidget(self.export_button)
        layout.addLayout(footer)

        outer.addWidget(sidebar)
        outer.addWidget(main, 1)
        self.setCentralWidget(shell)

    def navigate(self, section: str) -> None:
        for name, button in self.nav_buttons.items():
            button.setChecked(name == section)
        if section == "Dependencies":
            self.tabs.setCurrentWidget(self.graph)
            return
        self.tabs.setCurrentWidget(self.details)
        if not self.report:
            return
        if section == "Scripts":
            if self.report.scripts:
                self.table.selectRow(0)
                self.show_selected_script()
            return
        if section == "Findings":
            lines = ["FINDINGS", ""]
            if self.report.findings:
                lines.extend(f"[{item.severity}] {item.title} — {Path(item.path).name}:{item.line or '?'}\n{item.detail}" for item in self.report.findings)
            else:
                lines.append("No findings from the current rule set.")
            self.details.setPlainText("\n".join(lines))
        else:
            self.details.setPlainText(self._summary_text(self.report))

    def open_project(self) -> None:
        choice = QMessageBox(self)
        choice.setWindowTitle("Open project")
        choice.setText("Choose what you want to analyze.")
        folder = choice.addButton("Rojo / source folder", QMessageBox.ButtonRole.AcceptRole)
        file_button = choice.addButton("Roblox XML file", QMessageBox.ButtonRole.AcceptRole)
        choice.addButton(QMessageBox.StandardButton.Cancel)
        choice.exec()
        clicked = choice.clickedButton()
        if clicked == folder:
            path = QFileDialog.getExistingDirectory(self, "Select project folder")
        elif clicked == file_button:
            path, _ = QFileDialog.getOpenFileName(self, "Open Roblox XML file", "", "Roblox XML (*.rbxlx *.rbxmx)")
        else:
            return
        if not path:
            return
        try:
            self.load_report(discover_project(path))
        except Exception as exc:
            QMessageBox.critical(self, "Analysis failed", f"The project could not be analyzed.\n\n{exc}")

    def load_report(self, report: ProjectReport) -> None:
        self.report = report
        self.graph.set_report(report)
        self._populate_explorer(report)
        self.path_label.setText(f"PROJECT  /  <span style='color:#e8ebf2'>{report.root.name}</span>")
        self.status.setText("●  Analysis complete")
        self.status.setStyleSheet("color:#c4f06b; padding:8px 12px; background:#1b2818; border-radius:8px;")
        self.metric_labels["scripts"].setText(str(len(report.scripts)))
        self.metric_labels["modules"].setText(str(report.module_count))
        self.metric_labels["lines"].setText(f"{report.total_lines:,}")
        self.metric_labels["findings"].setText(str(len(report.findings)))
        self.script_count.setText(f"{len(report.scripts)} files")
        self.table.setRowCount(len(report.scripts))
        for row, script in enumerate(report.scripts):
            values = [script.name, script.class_name, script.container, str(script.line_count)]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                if col == 3:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(row, col, item)
        self.details.setPlainText(self._summary_text(report))
        self.export_button.setEnabled(True)
        self.footer_label.setText(f"{len(report.services)} services detected  ·  {len(report.instances):,} instances mapped  ·  {len(report.unresolved_references)} unresolved references")

    def _summary_text(self, report: ProjectReport) -> str:
        lines = [
            "PROJECT SUMMARY",
            f"Root: {report.root}",
            f"Scripts: {len(report.scripts)}",
            f"Instances mapped: {len(report.instances)}",
            f"Unresolved require references: {len(report.unresolved_references)}",
            f"Lines: {report.total_lines:,}",
            f"Services: {', '.join(report.services) if report.services else 'Not detected'}",
            "",
            "DEPENDENCIES",
        ]
        edges = [(source, target) for source, targets in report.dependencies.items() for target in targets]
        if edges:
            lines.extend(f"• {Path(source).name}  →  {Path(target).name}" for source, target in edges[:80])
        else:
            lines.append("No statically resolved module references yet.")
        lines.extend(["", "CIRCULAR MODULE DEPENDENCIES"])
        if report.circular_dependencies:
            for cycle in report.circular_dependencies:
                lines.append(" ↻ " + " → ".join(report.instances[n].name if n in report.instances else n for n in cycle))
        else:
            lines.append("No circular dependency detected.")
        lines.extend(["", "UNUSED MODULES"])
        if report.unused_modules:
            lines.extend(" • " + report.instances[n].name for n in report.unused_modules)
        else:
            lines.append("No unreferenced ModuleScript detected.")
        lines.extend(["", "REMOTE CONNECTIONS"])
        if report.remote_links:
            for link in report.remote_links:
                clients = ", ".join(report.instances[n].name for n in link.client_scripts if n in report.instances) or "—"
                servers = ", ".join(report.instances[n].name for n in link.server_scripts if n in report.instances) or "—"
                lines.append(f" • {link.remote_class} {link.remote_name}: client [{clients}] / server [{servers}]")
        else:
            lines.append("No statically identifiable RemoteEvent/RemoteFunction connection.")
        lines.extend(["", "FINDINGS"])
        if report.findings:
            lines.extend(f"[{f.severity}] {f.title} — {Path(f.path).name}:{f.line or '?'}\n  {f.detail}" for f in report.findings[:40])
        else:
            lines.append("No findings from the current rule set.")
        lines.extend(["", "Note: findings are heuristic signals. Review the source before taking action."])
        return "\n".join(lines)

    def _populate_explorer(self, report: ProjectReport) -> None:
        self.explorer.clear()
        items: dict[str, QTreeWidgetItem] = {}
        roots = [node for node in report.instances.values() if node.parent_id is None]
        for root in roots:
            item = QTreeWidgetItem([root.name, root.class_name])
            item.setData(0, Qt.ItemDataRole.UserRole, root.id)
            self.explorer.addTopLevelItem(item)
            items[root.id] = item
        pending = [node for node in report.instances.values() if node.parent_id is not None]
        while pending:
            remaining = []
            progressed = False
            for node in pending:
                parent = items.get(node.parent_id or "")
                if parent is None:
                    remaining.append(node)
                    continue
                item = QTreeWidgetItem([node.name, node.class_name])
                item.setData(0, Qt.ItemDataRole.UserRole, node.id)
                parent.addChild(item)
                items[node.id] = item
                progressed = True
            if not progressed:
                break
            pending = remaining
        self.explorer.expandToDepth(1)

    def show_selected_instance(self) -> None:
        if not self.report:
            return
        selected = self.explorer.selectedItems()
        if not selected:
            return
        node_id = selected[0].data(0, Qt.ItemDataRole.UserRole)
        node = self.report.instances.get(node_id)
        if not node:
            return
        script = next((s for s in self.report.scripts if s.instance_id == node_id), None)
        if script:
            self.details.setPlainText(f"{script.name}  ·  {script.class_name}\\n{script.path}\\n\\n{script.source[:12000]}")
            self.tabs.setCurrentWidget(self.details)
        else:
            children = [n.name for n in self.report.instances.values() if n.parent_id == node_id]
            self.details.setPlainText(f"{node.name}\\n{node.class_name}\\n{node.source_path or ''}\\n\\nChildren: {', '.join(children) or 'None'}")
            self.tabs.setCurrentWidget(self.details)

    def show_selected_script(self) -> None:
        if not self.report or not self.table.selectedItems():
            return
        row = self.table.currentRow()
        if not 0 <= row < len(self.report.scripts):
            return
        script = self.report.scripts[row]
        self.details.setPlainText(f"{script.name}\n{'─' * 42}\n{script.path}\n\n{script.source[:12000]}")

    def show_graph_node(self, node_id: str) -> None:
        if not self.report:
            return
        node = self.report.instances.get(node_id)
        if node is None:
            return
        script = next((item for item in self.report.scripts if item.instance_id == node_id), None)
        outgoing = [
            self.report.instances[target].name
            for target in self.report.dependencies.get(node_id, [])
            if target in self.report.instances
        ]
        incoming = [
            self.report.instances[source].name
            for source, targets in self.report.dependencies.items()
            if node_id in targets and source in self.report.instances
        ]
        lines = [
            node.name,
            "─" * 42,
            f"Class: {node.class_name}",
            f"Path: {node.source_path or 'Not available'}",
            "",
            f"Requires ({len(outgoing)}): {', '.join(outgoing) or 'None'}",
            f"Required by ({len(incoming)}): {', '.join(incoming) or 'None'}",
        ]
        if script:
            lines.extend(["", "SOURCE PREVIEW", script.source[:12000]])
        self.details.setPlainText("\n".join(lines))
        self.tabs.setCurrentWidget(self.details)

    def export_report(self) -> None:
        if not self.report:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export analysis report", "reverse-studio-report.md", "Markdown (*.md)")
        if not path:
            return
        report = self._summary_text(self.report)
        Path(path).write_text("# Roblox Reverse Studio report\n\n" + report, encoding="utf-8")
        self.status.setText("●  Report exported")
