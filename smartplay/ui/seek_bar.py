from PySide6.QtCore import QRect, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

from smartplay.ui.style import get_colors


class ActorSeekBar(QWidget):
    """Playback position bar that also shows where selected actors appear,
    as colored bands along the track -- so the timeline itself communicates
    the thing this app is actually for, not just elapsed/remaining time.
    """

    seek_preview = Signal(int)  # ms, while dragging (no seek yet)
    seek_requested = Signal(int)  # ms, on release/click (actually seek)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.duration_ms = 0
        self.position_ms = 0
        self.segments = []  # [(start_ms, end_ms, color_hex), ...]
        self._dragging = False
        self.setFixedHeight(30)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_duration(self, duration_ms):
        self.duration_ms = max(0, duration_ms)
        self.update()

    def set_position(self, position_ms):
        if not self._dragging:
            self.position_ms = max(0, position_ms)
            self.update()

    def set_segments(self, segments):
        self.segments = segments
        self.update()

    def is_dragging(self):
        return self._dragging

    def _track_rect(self):
        height = 8
        y = (self.height() - height) // 2
        return QRect(6, y, max(0, self.width() - 12), height)

    def _ms_to_x(self, ms):
        rect = self._track_rect()
        if self.duration_ms <= 0:
            return rect.left()
        fraction = max(0.0, min(1.0, ms / self.duration_ms))
        return rect.left() + int(fraction * rect.width())

    def _x_to_ms(self, x):
        rect = self._track_rect()
        if rect.width() <= 0 or self.duration_ms <= 0:
            return 0
        fraction = max(0.0, min(1.0, (x - rect.left()) / rect.width()))
        return int(fraction * self.duration_ms)

    def paintEvent(self, event):
        colors = get_colors()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = self._track_rect()

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(colors["track_bg"]))
        painter.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)

        for start_ms, end_ms, color in self.segments:
            x1 = self._ms_to_x(start_ms)
            x2 = self._ms_to_x(end_ms)
            width = max(3, x2 - x1)
            seg_rect = QRect(x1, rect.top(), width, rect.height())
            painter.setBrush(QColor(color))
            painter.drawRoundedRect(seg_rect, rect.height() / 2, rect.height() / 2)

        played_x = self._ms_to_x(self.position_ms)
        if played_x > rect.left():
            played_rect = QRect(rect.left(), rect.top(), played_x - rect.left(), rect.height())
            overlay = QColor(colors["text"])
            overlay.setAlpha(35)
            painter.setBrush(overlay)
            painter.drawRoundedRect(played_rect, rect.height() / 2, rect.height() / 2)

        handle_radius = 8
        handle_x = played_x
        handle_y = rect.center().y()
        painter.setBrush(QColor(colors["accent"]))
        painter.setPen(QPen(QColor(colors["bg"]), 2))
        painter.drawEllipse(
            handle_x - handle_radius, handle_y - handle_radius, handle_radius * 2, handle_radius * 2
        )

        painter.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self.position_ms = self._x_to_ms(event.position().x())
            self.update()
            self.seek_preview.emit(self.position_ms)

    def mouseMoveEvent(self, event):
        if self._dragging:
            self.position_ms = self._x_to_ms(event.position().x())
            self.update()
            self.seek_preview.emit(self.position_ms)
        else:
            ms = self._x_to_ms(event.position().x())
            seconds = ms // 1000
            self.setToolTip(f"{seconds // 60:02}:{seconds % 60:02}")

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._dragging:
            self._dragging = False
            self.seek_requested.emit(self.position_ms)
