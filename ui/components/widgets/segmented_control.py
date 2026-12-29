"""平滑滑动分段选择控件（macOS / Fluent 风格平铺切换）。"""

from __future__ import annotations

from typing import Any, List, Optional, Tuple

from PyQt6.QtCore import (
    QEasingCurve,
    QPointF,
    QPropertyAnimation,
    QRectF,
    Qt,
    pyqtProperty,
    pyqtSignal,
)
from PyQt6.QtGui import QBrush, QColor, QFont, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QSizePolicy, QWidget

from ..styles.icons import create_vector_pixmap
from ..styles.theme import default_theme


class SegmentedControl(QWidget):
    """平铺式分段切换控件，支持图标 + 文字与滑动高亮块动画。"""

    currentIndexChanged = pyqtSignal(int)

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._items: List[Tuple[str, str, Any]] = []  # (icon_kind, label, data)
        self._current_index: int = 0
        self._hover_index: int = -1
        self._indicator_pos: float = 0.0  # 浮点索引位置，用于平滑滑块动画

        self.setFixedHeight(36)
        self.setMinimumWidth(264)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self._anim = QPropertyAnimation(self, b"indicatorPos", self)
        self._anim.setDuration(180)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    @pyqtProperty(float)
    def indicatorPos(self) -> float:
        return self._indicator_pos

    @indicatorPos.setter
    def indicatorPos(self, value: float) -> None:
        self._indicator_pos = float(value)
        self.update()

    def addItem(self, label: str, data: Any = None, icon_kind: str = "") -> None:
        self._items.append((icon_kind, label, data))
        if len(self._items) == 1:
            self._current_index = 0
            self._indicator_pos = 0.0
        self.updateGeometry()
        self.update()

    def count(self) -> int:
        return len(self._items)

    def currentIndex(self) -> int:
        return self._current_index

    def currentData(self) -> Any:
        if 0 <= self._current_index < len(self._items):
            return self._items[self._current_index][2]
        return None

    def itemData(self, index: int) -> Any:
        if 0 <= index < len(self._items):
            return self._items[index][2]
        return None

    def setCurrentIndex(self, index: int, *, animate: bool = True) -> None:
        if not (0 <= index < len(self._items)):
            return
        changed = index != self._current_index
        if not changed:
            if not animate:
                self._anim.stop()
                self._indicator_pos = float(index)
                self.update()
            return
        self._current_index = index

        self._anim.stop()
        if animate and self.isVisible():
            self._anim.setStartValue(self._indicator_pos)
            self._anim.setEndValue(float(index))
            self._anim.start()
        else:
            self._indicator_pos = float(index)
            self.update()

        self.currentIndexChanged.emit(index)

    def refresh_theme(self) -> None:
        self.update()

    def _segment_width(self) -> float:
        if not self._items:
            return float(self.width())
        pad = 3.0
        inner_w = max(1.0, self.width() - pad * 2)
        return inner_w / len(self._items)

    def _index_at(self, x: float) -> int:
        if not self._items:
            return -1
        pad = 3.0
        seg_w = self._segment_width()
        idx = int((x - pad) // seg_w)
        return max(0, min(len(self._items) - 1, idx))

    def mouseMoveEvent(self, event) -> None:
        if self.isEnabled():
            idx = self._index_at(event.position().x())
            if idx != self._hover_index:
                self._hover_index = idx
                self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        if self._hover_index != -1:
            self._hover_index = -1
            self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if self.isEnabled() and event.button() == Qt.MouseButton.LeftButton:
            idx = self._index_at(event.position().x())
            if idx >= 0:
                self.setCurrentIndex(idx, animate=True)
                event.accept()
                return
        super().mousePressEvent(event)

    def keyPressEvent(self, event) -> None:
        if self.isEnabled() and self._items:
            if event.key() == Qt.Key.Key_Left:
                self.setCurrentIndex(max(0, self._current_index - 1), animate=True)
                event.accept()
                return
            if event.key() == Qt.Key.Key_Right:
                self.setCurrentIndex(
                    min(len(self._items) - 1, self._current_index + 1),
                    animate=True,
                )
                event.accept()
                return
        super().keyPressEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        c = default_theme.colors
        enabled = self.isEnabled()
        outer = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        radius = 8.0

        # 1. 轨道背景
        track_bg = QColor(c.BACKGROUND_SECONDARY if not default_theme.is_dark else c.GRAY_100)
        track_border = QColor(c.BORDER_LIGHT)
        if not enabled:
            track_bg.setAlpha(150)
            track_border.setAlpha(130)

        track_path = QPainterPath()
        track_path.addRoundedRect(outer, radius, radius)
        painter.setPen(QPen(track_border, 1.0))
        painter.setBrush(QBrush(track_bg))
        painter.drawPath(track_path)

        if not self._items:
            painter.end()
            return

        pad = 3.0
        seg_w = self._segment_width()
        seg_h = self.height() - pad * 2
        inner_radius = 6.0

        # 2. 悬浮弱反馈（非选中项）
        if enabled and 0 <= self._hover_index < len(self._items) and self._hover_index != self._current_index:
            hover_rect = QRectF(
                pad + self._hover_index * seg_w + 1.0,
                pad + 1.0,
                seg_w - 2.0,
                seg_h - 2.0,
            )
            hover_color = QColor(c.BACKGROUND_HOVER)
            hover_color.setAlpha(140)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(hover_color))
            painter.drawRoundedRect(hover_rect, inner_radius, inner_radius)

        # 3. 滑动高亮指示块
        thumb_x = pad + self._indicator_pos * seg_w
        thumb_rect = QRectF(thumb_x, pad, seg_w, seg_h)
        if enabled:
            thumb_bg = QColor(c.PRIMARY)
            thumb_border = QColor(c.PRIMARY)
        else:
            thumb_bg = QColor(c.GRAY_300)
            thumb_border = QColor(c.GRAY_300)

        painter.setPen(QPen(thumb_border, 1.0))
        painter.setBrush(QBrush(thumb_bg))
        painter.drawRoundedRect(thumb_rect, inner_radius, inner_radius)

        # 4. 绘制各分段的矢量图标与文字
        font = QFont(self.font())
        font.setPointSize(9)
        icon_size = 14
        icon_gap = 5

        for idx, (icon_kind, label, _data) in enumerate(self._items):
            seg_rect = QRectF(pad + idx * seg_w, pad, seg_w, seg_h)
            is_selected = idx == self._current_index
            font.setWeight(QFont.Weight.DemiBold if is_selected else QFont.Weight.Medium)
            painter.setFont(font)

            if not enabled:
                fg_hex = c.TEXT_DISABLED
            elif is_selected:
                fg_hex = c.TEXT_ON_PRIMARY
            else:
                fg_hex = c.TEXT_SECONDARY

            fm = painter.fontMetrics()
            text_w = fm.horizontalAdvance(label)
            total_w = text_w + (icon_size + icon_gap if icon_kind else 0)
            start_x = seg_rect.center().x() - total_w / 2.0

            if icon_kind:
                pm = create_vector_pixmap(icon_kind, fg_hex, icon_size)
                iy = seg_rect.center().y() - icon_size / 2.0
                painter.drawPixmap(QPointF(start_x, iy), pm)
                text_x = start_x + icon_size + icon_gap
            else:
                text_x = start_x

            text_rect = QRectF(text_x, seg_rect.top(), text_w + 2.0, seg_rect.height())
            painter.setPen(QColor(fg_hex))
            painter.drawText(
                text_rect,
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                label,
            )

        painter.end()
