from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QBrush, QColor, QPen, QPainterPath
from PySide6.QtWidgets import QGraphicsScene, QGraphicsView

from .models import ProjectReport


class DependencyGraph(QGraphicsView):
    """Readable map of module references resolved without executing Luau."""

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
            label = scene.addText("No statically resolved module references yet.")
            label.setDefaultTextColor(QColor("#8c95a6"))
            scene.setSceneRect(0, 0, 520, 160)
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

        for path, (x, y) in positions.items():
            card = QPainterPath()\n            card.addRoundedRect(x, y, 236, 60, 9, 9)\n            scene.addPath(card, QPen(QColor("#344153"), 1), QBrush(QColor("#182231")))
            title = scene.addText(Path(path).name)
            title.setDefaultTextColor(QColor("#c4f06b") if path in sources else QColor("#84b8ff"))
            title.setPos(x + 12, y + 7)
            subtitle = scene.addText("DEPENDENT SCRIPT" if path in sources else "REQUIRED MODULE")
            subtitle.setDefaultTextColor(QColor("#7f8da2"))
            subtitle.setPos(x + 12, y + 33)
        scene.setSceneRect(scene.itemsBoundingRect().adjusted(-16, -16, 16, 16))
