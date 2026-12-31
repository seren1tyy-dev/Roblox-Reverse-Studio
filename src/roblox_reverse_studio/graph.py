from __future__ import annotations

from PySide6.QtGui import QBrush, QColor, QPen, QPainterPath
from PySide6.QtWidgets import QGraphicsScene, QGraphicsView

from .models import ProjectReport


class DependencyGraph(QGraphicsView):
    """Readable graph of statically resolved ModuleScript references."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self.setStyleSheet("border:0; background:#0e131c;")
        self.setMinimumHeight(220)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)

    def set_report(self, report: ProjectReport) -> None:
        scene = self.scene()
        scene.clear()
        edges = [(source, target) for source, targets in report.dependencies.items() for target in targets]
        if not edges:
            label = scene.addText(
                f"No module links resolved.  {len(report.instances)} instances mapped · "
                f"{len(report.unresolved_references)} unresolved references."
            )
            label.setDefaultTextColor(QColor("#8c95a6"))
            scene.setSceneRect(0, 0, 620, 160)
            return

        sources = list(dict.fromkeys(source for source, _ in edges))
        targets = list(dict.fromkeys(target for _, target in edges))
        left = sources
        right = [path for path in targets if path not in sources] or targets
        positions: dict[str, tuple[float, float]] = {}
        for index, path in enumerate(left):
            positions[path] = (24, 24 + index * 94)
        for index, path in enumerate(right):
            positions.setdefault(path, (340, 24 + index * 94))

        for source, target in edges:
            sx, sy = positions[source]
            tx, ty = positions[target]
            scene.addLine(sx + 236, sy + 30, tx, ty + 30, QPen(QColor("#52647b"), 1.6))

        for node_id, (x, y) in positions.items():
            node = report.instances.get(node_id)
            name = node.name if node else node_id.rsplit("/", 1)[-1]
            class_name = node.class_name if node else "INSTANCE"
            card = QPainterPath()
            card.addRoundedRect(x, y, 236, 60, 9, 9)
            scene.addPath(card, QPen(QColor("#344153"), 1), QBrush(QColor("#182231")))
            title = scene.addText(name)
            title.setDefaultTextColor(QColor("#c4f06b") if node and node.class_name == "Script" else QColor("#84b8ff"))
            title.setPos(x + 12, y + 7)
            subtitle = scene.addText(class_name.upper())
            subtitle.setDefaultTextColor(QColor("#7f8da2"))
            subtitle.setPos(x + 12, y + 33)
        scene.setSceneRect(scene.itemsBoundingRect().adjusted(-16, -16, 16, 16))
