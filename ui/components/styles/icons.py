"""统一的高分屏单色线框矢量图标库（Lucide 精细线框风格，2x 抗锯齿绘制）。"""

from __future__ import annotations

import math

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap


def create_vector_pixmap(
    kind: str,
    color: str,
    size: int = 16,
    right_gap: int = 0,
) -> QPixmap:
    """按 16×16 逻辑坐标系绘制高分屏精细单色矢量 QPixmap。

    Args:
        kind: 图标名称
        color: 线条颜色（十六进制或 Qt 颜色名）
        size: 逻辑边长（像素），默认 16
        right_gap: 右侧附加透明光学留白（用于图文并排按钮，避免图标贴文字）
    """
    scale = 2
    width = (size + max(0, right_gap)) * scale
    height = size * scale
    pixmap = QPixmap(width, height)
    pixmap.fill(Qt.GlobalColor.transparent)
    pixmap.setDevicePixelRatio(scale)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    # 统一按 16x16 坐标系缩放，采用 1.25 精细线宽，视觉轻盈不厚重
    unit = size / 16.0
    painter.scale(unit, unit)

    qcolor = QColor(color)
    pen = QPen(qcolor)
    pen.setWidthF(1.25)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    if kind == "folder":
        path = QPainterPath()
        path.moveTo(2.0, 5.2)
        path.lineTo(2.0, 4.0)
        path.quadTo(2.0, 3.0, 3.0, 3.0)
        path.lineTo(6.0, 3.0)
        path.lineTo(7.3, 4.6)
        path.lineTo(13.0, 4.6)
        path.quadTo(14.0, 4.6, 14.0, 5.6)
        path.lineTo(14.0, 12.2)
        path.quadTo(14.0, 13.2, 13.0, 13.2)
        path.lineTo(3.0, 13.2)
        path.quadTo(2.0, 13.2, 2.0, 12.2)
        path.closeSubpath()
        painter.drawPath(path)

    elif kind == "plus":
        painter.drawLine(QPointF(8.0, 3.4), QPointF(8.0, 12.6))
        painter.drawLine(QPointF(3.4, 8.0), QPointF(12.6, 8.0))

    elif kind == "copy":
        back = QPainterPath()
        back.moveTo(5.6, 4.6)
        back.lineTo(5.6, 3.3)
        back.quadTo(5.6, 2.3, 6.6, 2.3)
        back.lineTo(12.6, 2.3)
        back.quadTo(13.6, 2.3, 13.6, 3.3)
        back.lineTo(13.6, 9.3)
        back.quadTo(13.6, 10.3, 12.6, 10.3)
        back.lineTo(11.3, 10.3)
        painter.drawPath(back)
        painter.drawRoundedRect(QRectF(2.4, 5.4, 8.0, 8.3), 1.4, 1.4)

    elif kind == "scissors":
        painter.drawEllipse(QPointF(4.4, 4.6), 1.75, 1.75)
        painter.drawEllipse(QPointF(4.4, 11.4), 1.75, 1.75)
        painter.drawLine(QPointF(5.9, 5.6), QPointF(13.4, 11.6))
        painter.drawLine(QPointF(5.9, 10.4), QPointF(13.4, 4.4))

    elif kind == "single_tag":
        path = QPainterPath()
        path.moveTo(2.5, 4.8)
        path.quadTo(2.5, 3.6, 3.7, 3.6)
        path.lineTo(9.2, 3.6)
        path.lineTo(13.5, 8.0)
        path.lineTo(9.2, 12.4)
        path.lineTo(3.7, 12.4)
        path.quadTo(2.5, 12.4, 2.5, 11.2)
        path.closeSubpath()
        painter.drawPath(path)
        painter.setBrush(QBrush(qcolor))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(5.4, 8.0), 0.95, 0.95)

    elif kind == "multi_tag":
        front = QPainterPath()
        front.moveTo(2.0, 5.0)
        front.quadTo(2.0, 4.0, 3.0, 4.0)
        front.lineTo(7.6, 4.0)
        front.lineTo(11.3, 8.0)
        front.lineTo(7.6, 12.0)
        front.lineTo(3.0, 12.0)
        front.quadTo(2.0, 12.0, 2.0, 11.0)
        front.closeSubpath()
        painter.drawPath(front)
        back = QPainterPath()
        back.moveTo(10.2, 4.0)
        back.lineTo(14.0, 8.0)
        back.lineTo(10.2, 12.0)
        painter.drawPath(back)
        painter.setBrush(QBrush(qcolor))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(4.6, 8.0), 0.85, 0.85)

    elif kind == "sparkles":
        # 四角星芒 + 右上小星，经典 AI 辅助图标
        star = QPainterPath()
        star.moveTo(6.8, 2.2)
        star.quadTo(7.2, 6.8, 11.6, 7.2)
        star.quadTo(7.2, 7.6, 6.8, 12.2)
        star.quadTo(6.4, 7.6, 2.0, 7.2)
        star.quadTo(6.4, 6.8, 6.8, 2.2)
        star.closeSubpath()
        painter.drawPath(star)
        # 右下角小星芒
        painter.drawLine(QPointF(12.2, 10.2), QPointF(12.2, 13.4))
        painter.drawLine(QPointF(10.6, 11.8), QPointF(13.8, 11.8))

    elif kind == "cpu":
        # 芯片与引脚：模型/计算图标
        painter.drawRoundedRect(QRectF(4.2, 4.2, 7.6, 7.6), 1.3, 1.3)
        painter.drawRect(QRectF(6.5, 6.5, 3.0, 3.0))
        for pos in (6.2, 9.8):
            painter.drawLine(QPointF(pos, 2.2), QPointF(pos, 4.2))
            painter.drawLine(QPointF(pos, 11.8), QPointF(pos, 13.8))
            painter.drawLine(QPointF(2.2, pos), QPointF(4.2, pos))
            painter.drawLine(QPointF(11.8, pos), QPointF(13.8, pos))

    elif kind == "tag":
        path = QPainterPath()
        path.moveTo(2.6, 4.0)
        path.quadTo(2.6, 2.6, 4.0, 2.6)
        path.lineTo(7.8, 2.6)
        path.lineTo(13.5, 8.3)
        path.quadTo(14.1, 8.9, 13.5, 9.5)
        path.lineTo(9.5, 13.5)
        path.quadTo(8.9, 14.1, 8.3, 13.5)
        path.lineTo(2.6, 7.8)
        path.closeSubpath()
        painter.drawPath(path)
        painter.setBrush(QBrush(qcolor))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(5.6, 5.6), 0.9, 0.9)

    elif kind == "image":
        painter.drawRoundedRect(QRectF(2.2, 2.6, 11.6, 10.8), 1.6, 1.6)
        painter.drawEllipse(QPointF(5.6, 5.8), 1.0, 1.0)
        mountain = QPainterPath()
        mountain.moveTo(2.8, 12.2)
        mountain.lineTo(6.4, 8.6)
        mountain.lineTo(8.8, 10.8)
        mountain.lineTo(10.8, 8.8)
        mountain.lineTo(13.4, 11.6)
        painter.drawPath(mountain)

    elif kind == "trash":
        painter.drawLine(QPointF(2.8, 4.4), QPointF(13.2, 4.4))
        painter.drawLine(QPointF(6.0, 4.4), QPointF(6.0, 2.8))
        painter.drawLine(QPointF(6.0, 2.8), QPointF(10.0, 2.8))
        painter.drawLine(QPointF(10.0, 2.8), QPointF(10.0, 4.4))
        body = QPainterPath()
        body.moveTo(4.0, 4.4)
        body.lineTo(4.7, 12.6)
        body.quadTo(4.8, 13.4, 5.7, 13.4)
        body.lineTo(10.3, 13.4)
        body.quadTo(11.2, 13.4, 11.3, 12.6)
        body.lineTo(12.0, 4.4)
        painter.drawPath(body)
        painter.drawLine(QPointF(6.7, 7.0), QPointF(6.9, 10.8))
        painter.drawLine(QPointF(9.3, 7.0), QPointF(9.1, 10.8))

    elif kind == "refresh":
        rect = QRectF(2.8, 2.8, 10.4, 10.4)
        painter.drawArc(rect, 35 * 16, 295 * 16)
        arrow = QPainterPath()
        arrow.moveTo(10.6, 3.0)
        arrow.lineTo(13.2, 3.0)
        arrow.lineTo(13.2, 5.6)
        painter.drawPath(arrow)

    elif kind == "moon":
        path = QPainterPath()
        path.moveTo(12.8, 9.6)
        path.cubicTo(11.4, 12.2, 8.2, 13.6, 5.4, 12.4)
        path.cubicTo(2.6, 11.2, 1.8, 7.8, 3.2, 5.0)
        path.cubicTo(4.2, 3.2, 6.0, 2.2, 7.8, 2.2)
        path.cubicTo(6.2, 4.0, 6.2, 6.8, 7.8, 8.6)
        path.cubicTo(9.2, 10.1, 11.2, 10.3, 12.8, 9.6)
        path.closeSubpath()
        painter.drawPath(path)

    elif kind == "sun":
        # 中心小圆 + 明显断开留白的 8 条阳光短射线（绝不与设置齿轮混淆）
        painter.drawEllipse(QPointF(8.0, 8.0), 2.5, 2.5)
        for angle_deg in range(0, 360, 45):
            rad = math.radians(angle_deg)
            p1 = QPointF(8.0 + 4.7 * math.cos(rad), 8.0 + 4.7 * math.sin(rad))
            p2 = QPointF(8.0 + 6.3 * math.cos(rad), 8.0 + 6.3 * math.sin(rad))
            painter.drawLine(p1, p2)

    elif kind == "settings":
        # 经典六角螺母设置轮廓 + 中心孔圆（与太阳射线形态彻底区分）
        hex_path = QPainterPath()
        r = 5.7
        for i in range(6):
            rad = math.radians(i * 60 - 30)
            pt = QPointF(8.0 + r * math.cos(rad), 8.0 + r * math.sin(rad))
            if i == 0:
                hex_path.moveTo(pt)
            else:
                hex_path.lineTo(pt)
        hex_path.closeSubpath()
        painter.drawPath(hex_path)
        painter.drawEllipse(QPointF(8.0, 8.0), 2.1, 2.1)

    elif kind == "sliders":
        # 滑块调节（高级设置）
        for y, knob_x in ((4.2, 6.0), (8.0, 10.4), (11.8, 5.2)):
            painter.drawLine(QPointF(2.4, y), QPointF(knob_x - 1.5, y))
            painter.drawLine(QPointF(knob_x + 1.5, y), QPointF(13.6, y))
            painter.drawEllipse(QPointF(knob_x, y), 1.4, 1.4)

    elif kind == "help":
        painter.drawEllipse(QPointF(8.0, 8.0), 5.8, 5.8)
        q = QPainterPath()
        q.moveTo(6.3, 6.2)
        q.cubicTo(6.3, 4.8, 9.7, 4.8, 9.7, 6.3)
        q.cubicTo(9.7, 7.4, 8.0, 7.6, 8.0, 9.0)
        painter.drawPath(q)
        painter.setBrush(QBrush(qcolor))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(8.0, 11.1), 0.85, 0.85)

    elif kind == "info":
        painter.drawEllipse(QPointF(8.0, 8.0), 5.8, 5.8)
        painter.drawLine(QPointF(8.0, 7.4), QPointF(8.0, 11.2))
        painter.setBrush(QBrush(qcolor))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(8.0, 5.1), 0.9, 0.9)

    elif kind == "sidebar_collapse":
        painter.drawRoundedRect(QRectF(2.2, 2.8, 11.6, 10.4), 1.6, 1.6)
        painter.drawLine(QPointF(9.6, 3.0), QPointF(9.6, 13.0))
        chev = QPainterPath()
        chev.moveTo(5.2, 6.0)
        chev.lineTo(7.2, 8.0)
        chev.lineTo(5.2, 10.0)
        painter.drawPath(chev)

    elif kind == "sidebar_expand":
        painter.drawRoundedRect(QRectF(2.2, 2.8, 11.6, 10.4), 1.6, 1.6)
        painter.drawLine(QPointF(9.6, 3.0), QPointF(9.6, 13.0))
        chev = QPainterPath()
        chev.moveTo(7.2, 6.0)
        chev.lineTo(5.2, 8.0)
        chev.lineTo(7.2, 10.0)
        painter.drawPath(chev)

    elif kind == "chevron_up":
        chev = QPainterPath()
        chev.moveTo(3.8, 10.0)
        chev.lineTo(8.0, 5.8)
        chev.lineTo(12.2, 10.0)
        painter.drawPath(chev)

    elif kind == "chevron_down":
        chev = QPainterPath()
        chev.moveTo(3.8, 6.0)
        chev.lineTo(8.0, 10.2)
        chev.lineTo(12.2, 6.0)
        painter.drawPath(chev)

    elif kind == "filter":
        funnel = QPainterPath()
        funnel.moveTo(2.4, 3.4)
        funnel.lineTo(13.6, 3.4)
        funnel.lineTo(9.4, 8.4)
        funnel.lineTo(9.4, 12.8)
        funnel.lineTo(6.6, 11.4)
        funnel.lineTo(6.6, 8.4)
        funnel.closeSubpath()
        painter.drawPath(funnel)

    elif kind == "search":
        painter.drawEllipse(QPointF(7.1, 7.1), 4.1, 4.1)
        painter.drawLine(QPointF(10.2, 10.2), QPointF(13.5, 13.5))

    elif kind == "sort_asc":
        painter.drawLine(QPointF(8.0, 12.8), QPointF(8.0, 3.4))
        head = QPainterPath()
        head.moveTo(4.8, 6.6)
        head.lineTo(8.0, 3.4)
        head.lineTo(11.2, 6.6)
        painter.drawPath(head)

    elif kind == "sort_desc":
        painter.drawLine(QPointF(8.0, 3.2), QPointF(8.0, 12.6))
        head = QPainterPath()
        head.moveTo(4.8, 9.4)
        head.lineTo(8.0, 12.6)
        head.lineTo(11.2, 9.4)
        painter.drawPath(head)

    elif kind == "sort_lines":
        painter.drawLine(QPointF(2.6, 4.4), QPointF(13.4, 4.4))
        painter.drawLine(QPointF(4.4, 8.0), QPointF(11.6, 8.0))
        painter.drawLine(QPointF(6.4, 11.6), QPointF(9.6, 11.6))

    elif kind == "chart":
        painter.drawLine(QPointF(2.4, 13.2), QPointF(13.6, 13.2))
        painter.drawLine(QPointF(4.4, 13.2), QPointF(4.4, 8.6))
        painter.drawLine(QPointF(8.0, 13.2), QPointF(8.0, 4.0))
        painter.drawLine(QPointF(11.6, 13.2), QPointF(11.6, 6.6))

    elif kind == "check_circle":
        painter.drawEllipse(QPointF(8.0, 8.0), 5.6, 5.6)
        check = QPainterPath()
        check.moveTo(5.3, 8.1)
        check.lineTo(7.2, 10.0)
        check.lineTo(10.8, 6.2)
        painter.drawPath(check)

    elif kind == "clock":
        painter.drawEllipse(QPointF(8.0, 8.0), 5.6, 5.6)
        painter.drawLine(QPointF(8.0, 4.8), QPointF(8.0, 8.2))
        painter.drawLine(QPointF(8.0, 8.2), QPointF(10.4, 9.6))

    elif kind == "contrast":
        painter.drawEllipse(QPointF(8.0, 8.0), 5.6, 5.6)
        half = QPainterPath()
        half.moveTo(8.0, 2.4)
        half.arcTo(QRectF(2.4, 2.4, 11.2, 11.2), 90, -180)
        half.closeSubpath()
        painter.setBrush(QBrush(qcolor))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawPath(half)

    elif kind == "monitor":
        painter.drawRoundedRect(QRectF(2.2, 2.8, 11.6, 8.0), 1.4, 1.4)
        painter.drawLine(QPointF(8.0, 10.8), QPointF(8.0, 13.2))
        painter.drawLine(QPointF(5.2, 13.2), QPointF(10.8, 13.2))

    elif kind == "layout":
        painter.drawRoundedRect(QRectF(2.4, 2.6, 11.2, 10.8), 1.4, 1.4)
        painter.drawLine(QPointF(2.6, 6.0), QPointF(13.4, 6.0))
        painter.drawLine(QPointF(6.8, 6.0), QPointF(6.8, 13.2))

    elif kind == "book":
        path = QPainterPath()
        path.moveTo(3.2, 2.8)
        path.lineTo(12.2, 2.8)
        path.quadTo(13.0, 2.8, 13.0, 3.6)
        path.lineTo(13.0, 12.6)
        path.lineTo(4.2, 12.6)
        path.quadTo(3.2, 12.6, 3.2, 11.6)
        path.closeSubpath()
        painter.drawPath(path)
        painter.drawLine(QPointF(5.6, 3.0), QPointF(5.6, 12.4))

    elif kind == "file_text":
        path = QPainterPath()
        path.moveTo(3.4, 2.4)
        path.lineTo(9.6, 2.4)
        path.lineTo(12.6, 5.4)
        path.lineTo(12.6, 13.6)
        path.lineTo(3.4, 13.6)
        path.closeSubpath()
        painter.drawPath(path)
        painter.drawLine(QPointF(5.4, 7.6), QPointF(10.4, 7.6))
        painter.drawLine(QPointF(5.4, 10.4), QPointF(9.2, 10.4))

    elif kind == "bell":
        bell = QPainterPath()
        bell.moveTo(4.0, 11.0)
        bell.lineTo(12.0, 11.0)
        bell.lineTo(11.2, 9.6)
        bell.lineTo(11.2, 6.8)
        bell.cubicTo(11.2, 4.4, 9.8, 3.0, 8.0, 3.0)
        bell.cubicTo(6.2, 3.0, 4.8, 4.4, 4.8, 6.8)
        bell.lineTo(4.8, 9.6)
        bell.closeSubpath()
        painter.drawPath(bell)
        painter.drawLine(QPointF(6.8, 13.0), QPointF(9.2, 13.0))

    elif kind == "globe":
        painter.drawEllipse(QPointF(8.0, 8.0), 5.6, 5.6)
        painter.drawEllipse(QPointF(8.0, 8.0), 2.5, 5.6)
        painter.drawLine(QPointF(2.6, 8.0), QPointF(13.4, 8.0))

    elif kind == "zap":
        bolt = QPainterPath()
        bolt.moveTo(8.8, 2.2)
        bolt.lineTo(3.8, 8.8)
        bolt.lineTo(7.8, 8.8)
        bolt.lineTo(7.2, 13.8)
        bolt.lineTo(12.2, 7.2)
        bolt.lineTo(8.2, 7.2)
        bolt.closeSubpath()
        painter.drawPath(bolt)

    elif kind == "repeat":
        top = QPainterPath()
        top.moveTo(3.2, 7.2)
        top.lineTo(3.2, 5.6)
        top.quadTo(3.2, 4.4, 4.4, 4.4)
        top.lineTo(12.4, 4.4)
        painter.drawPath(top)
        painter.drawLine(QPointF(10.6, 2.6), QPointF(12.6, 4.4))
        painter.drawLine(QPointF(10.6, 6.2), QPointF(12.6, 4.4))

        bot = QPainterPath()
        bot.moveTo(12.8, 8.8)
        bot.lineTo(12.8, 10.4)
        bot.quadTo(12.8, 11.6, 11.6, 11.6)
        bot.lineTo(3.6, 11.6)
        painter.drawPath(bot)
        painter.drawLine(QPointF(5.4, 9.8), QPointF(3.4, 11.6))
        painter.drawLine(QPointF(5.4, 13.4), QPointF(3.4, 11.6))

    else:
        painter.drawRect(QRectF(3.0, 3.0, 10.0, 10.0))

    painter.end()
    return pixmap


def create_vector_icon(
    kind: str,
    color: str,
    size: int = 16,
    right_gap: int = 0,
) -> QIcon:
    """绘制高分屏精细单色线框矢量 QIcon。"""
    return QIcon(create_vector_pixmap(kind, color, size=size, right_gap=right_gap))
