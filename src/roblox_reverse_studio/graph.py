from __future__ import annotations

import math

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QGraphicsItem, QGraphicsPathItem, QGraphicsRectItem, QGraphicsScene, QGraphicsTextItem, QGraphicsView

from .models import ProjectReport


COLORS = {
    "Script": "#c4f06b",
    "LocalScript": "#7bb7ff",
    "ModuleScript": "#b99aff",
    "RemoteEvent": "#ffbd69",
    "RemoteFunction": "#ff8c9b",
}


class DependencyGraph(QGraphicsView):
    """Interactive overview of script, module and remote relationships."""

    node_selected = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self.setStyleSheet("border:0; background:#0e131c;")
        self.setMinimumHeight(260)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setBackgroundBrush(QBrush(QColor("#0e131c")))
        self._node_items: dict[str, QGraphicsRectItem] = {}
        self._scene.selectionChanged.connect(self._selection_changed)

    def wheelEvent(self, event):
        factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
        current = self.transform().m11()
        if 0.25 <= current * factor <= 3.5:
            self.scale(factor, factor)
        event.accept()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_0, Qt.Key.Key_F):
            self.fit_graph()
        else:
            super().keyPressEvent(event)

    def fit_graph(self) -> None:
        rect = self._scene.itemsBoundingRect().adjusted(-48, -48, 48, 48)
        if not rect.isNull():
            self.fitInView(rect, Qt.AspectRatioMode.KeepAspectRatio)

    def _selection_changed(self) -> None:
        selected = self._scene.selectedItems()
        if selected:
            node_id = selected[0].data(0)
            if node_id:
                self.node_selected.emit(str(node_id))

    def _add_node(self, node_id: str, name: str, class_name: str,
                  x: float, y: float, path: str = "") -> None:
        accent = QColor(COLORS.get(class_name, "#8290a5"))
        card = QGraphicsRectItem(0, 0, 224, 72)
        card.setPos(x, y)
        card.setBrush(QBrush(QColor("#17202d")))
        card.setPen(QPen(accent, 1.8))
        card.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, True)
        card.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsFocusable, True)
        card.setData(0, node_id)
        card.setToolTip(f"{name} · {class_name}\n{path}")
        self._scene.addItem(card)
        title = QGraphicsTextItem(name, card)
        title.setDefaultTextColor(QColor("#f1f4fa"))
        title.setFont(QFont("Segoe UI", 10, QFont.Weight.DemiBold))
        title.setPos(12, 9)
        title.setTextWidth(198)
        subtitle = QGraphicsTextItem(class_name.upper(), card)
        subtitle.setDefaultTextColor(accent)
        subtitle.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        subtitle.setPos(12, 43)
        self._node_items[node_id] = card

    def _add_edge(self, source: str, target: str, label: str,
                  color: str, positions: dict[str, tuple[float, float]]) -> None:
        if source not in positions or target not in positions:
            return
        sx, sy = positions[source]
        tx, ty = positions[target]
        start_x = sx + 224 if tx >= sx else sx
        end_x = tx if tx >= sx else tx + 224
        start_y, end_y = sy + 36, ty + 36
        bend = (start_x + end_x) / 2
        path = QPainterPath()
        path.moveTo(start_x, start_y)
        path.cubicTo(bend, start_y, bend, end_y, end_x, end_y)
        edge = QGraphicsPathItem(path)
        edge.setPen(QPen(QColor(color), 1.8, Qt.PenStyle.SolidLine,
                         Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        edge.setZValue(-2)
        edge.setToolTip(label)
        self._scene.addItem(edge)
        angle = math.atan2(end_y - start_y, end_x - start_x)
        size = 7
        arrow = QPainterPath()
        arrow.moveTo(end_x, end_y)
        arrow.lineTo(end_x - size * math.cos(angle - 0.45), end_y - size * math.sin(angle - 0.45))
        arrow.lineTo(end_x - size * math.cos(angle + 0.45), end_y - size * math.sin(angle + 0.45))
        arrow.closeSubpath()
        arrow_item = self._scene.addPath(arrow, QPen(QColor(color)), QBrush(QColor(color)))
        arrow_item.setZValue(-1)

    def set_report(self, report: ProjectReport) -> None:
        self._scene.clear()
        self._node_items.clear()
        script_ids = {script.instance_id for script in report.scripts}
        remote_ids = {link.remote_id for link in report.remote_links}
        visible_ids = script_ids | remote_ids
        nodes = [report.instances[node_id] for node_id in visible_ids if node_id in report.instances]
        if not nodes:
            label = self._scene.addText("No scripts or remote relationships to display.")
            label.setDefaultTextColor(QColor("#8c95a6"))
            self._scene.setSceneRect(0, 0, 620, 180)
            return

        groups = {"Script": [], "LocalScript": [], "ModuleScript": [], "RemoteEvent": [], "RemoteFunction": []}
        for node in nodes:
            groups.setdefault(node.class_name, []).append(node)
        columns = ["LocalScript", "ModuleScript", "RemoteEvent", "RemoteFunction", "Script"]
        positions: dict[str, tuple[float, float]] = {}
        for col, class_name in enumerate(columns):
            group = groups.get(class_name, [])
            if group:
                heading = self._scene.addText(class_name.upper() + f"  ·  {len(group)}")
                heading.setDefaultTextColor(QColor(COLORS[class_name]))
                heading.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
                heading.setPos(28 + col * 286, 20)
            for row, node in enumerate(sorted(group, key=lambda n: n.name.lower())):
                positions[node.id] = (28 + col * 286, 58 + row * 104)

        for node in nodes:
            x, y = positions[node.id]
            self._add_node(node.id, node.name, node.class_name, x, y, node.source_path or "")

        for source, targets in report.dependencies.items():
            for target in targets:
                self._add_edge(source, target, "require() dependency", "#a98bff", positions)
        for link in report.remote_links:
            for client in link.client_scripts:
                self._add_edge(client, link.remote_id, "Client uses remote", "#65b9ff", positions)
            for server in link.server_scripts:
                self._add_edge(link.remote_id, server, "Remote handled by server", "#f0ae65", positions)

        legend = self._scene.addText("PURPLE  require dependency     BLUE  client → remote     AMBER  remote → server")
        legend.setDefaultTextColor(QColor("#8c95a6"))
        legend.setFont(QFont("Segoe UI", 8))
        legend.setPos(28, max((y for _, y in positions.values()), default=58) + 112)
        self._scene.setSceneRect(self._scene.itemsBoundingRect().adjusted(-24, -20, 32, 30))
        self.fit_graph()
