"""
统计面板组件

显示图像分类统计信息的面板组件，包括进度条和各种状态计数。
"""

import logging
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QProgressBar, QSizePolicy
from PyQt6.QtGui import QPainter, QPainterPath, QColor, QPen, QBrush, QLinearGradient
from PyQt6.QtCore import Qt, QRectF
from ..styles.icons import create_vector_pixmap
from ..styles.theme import default_theme


class RoundedProgressBar(QProgressBar):
    """自定义绘制的进度条，解决低进度显示问题

    特点：
    - 所有进度（0-100%）都显示圆角
    - 完全填充容器，无间隙
    - 动态圆角半径，低进度时自动缩小
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setTextVisible(True)
        self.setContentsMargins(0, 0, 0, 0)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(24)
        # 颜色配置（根据进度百分比变化）
        self._chunk_colors = (
            default_theme.colors.SUCCESS,
            default_theme.colors.SUCCESS_DARK,
        )
        # 清空默认样式，完全由自绘控制
        self.setStyleSheet("""
            QProgressBar { border: 0; background: transparent; padding: 0; margin: 0; }
            QProgressBar::chunk { background: transparent; margin: 0; padding: 0; }
        """)

    def setChunkColors(self, start_color: str, end_color: str):
        """设置进度块的主题化渐变色。"""
        self._chunk_colors = (start_color, end_color)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # 获取主题颜色
        c = default_theme.colors

        # 绘制区域（留出0.5px避免边界裁剪）
        rect = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        radius = rect.height() / 2  # 半圆形圆角

        # 1. 创建容器路径（用于背景和裁剪）
        container_path = QPainterPath()
        container_path.addRoundedRect(rect, radius, radius)

        # 2. 绘制背景
        pen = QPen(QColor(c.BORDER_MEDIUM))
        pen.setWidthF(1.0)
        painter.setPen(pen)
        painter.setBrush(QBrush(QColor(c.BACKGROUND_SECONDARY)))
        painter.drawPath(container_path)

        # 3. 绘制进度块（使用 ClipPath 确保不超出边界）
        total = self.maximum() - self.minimum()
        progress = 0 if total <= 0 else (self.value() - self.minimum()) / total
        if progress > 0:
            # 设置裁剪区域为容器形状（关键！防止超出边界）
            painter.setClipPath(container_path)

            chunk_width = rect.width() * progress

            gradient = QLinearGradient(rect.left(), 0, rect.right(), 0)
            gradient.setColorAt(0, QColor(self._chunk_colors[0]))
            gradient.setColorAt(1, QColor(self._chunk_colors[1]))

            # 直接绘制矩形，ClipPath 会自动裁剪成圆角
            chunk_rect = QRectF(rect.left(), rect.top(), chunk_width, rect.height())
            painter.setPen(Qt.PenStyle.NoPen)
            painter.fillRect(chunk_rect, gradient)

            # 取消裁剪
            painter.setClipping(False)

        # 4. 重新绘制边框（确保边框在最上层）
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(container_path)

        # 5. 绘制文本（进度填充覆盖居中文字区域时切换为反色白字，保证高对比度）
        if self.isTextVisible():
            percentage = int(progress * 100) if total > 0 else 0
            text = f"{percentage}%"
            text_color = c.TEXT_ON_PRIMARY if progress >= 0.52 else c.TEXT_PRIMARY
            painter.setPen(QColor(text_color))
            font = self.font()
            font.setBold(True)
            font.setPointSize(9)
            painter.setFont(font)
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)


class StatisticsPanel(QWidget):
    """分类统计面板"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.logger = logging.getLogger(__name__)
        self.initUI()

        # 立即调用一次统计更新，确保进度条初始样式正确
        self.update_statistics(0, 0, 0)
        self.apply_theme()

    def _create_stat_cell(self, icon_kind: str, initial_text: str):
        """创建带单色矢量图标的紧凑统计单元格，返回 (容器, 图标标签, 文本标签)。"""
        cell = QWidget()
        cell.setObjectName("stat_cell")
        row = QHBoxLayout(cell)
        row.setContentsMargins(6, 4, 6, 4)
        row.setSpacing(6)

        icon_label = QLabel()
        icon_label.setFixedSize(13, 13)
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(icon_label, 0)

        text_label = QLabel(initial_text)
        row.addWidget(text_label, 1)
        return cell, icon_label, text_label

    def initUI(self):
        """初始化简洁的UI - 2x2网格布局"""
        try:
            layout = QVBoxLayout(self)
            layout.setContentsMargins(8, 6, 8, 6)
            layout.setSpacing(4)

            # 简化的标题（单色矢量图标 + 文本）
            self.title_container = QWidget()
            self.title_container.setObjectName("statistics_title_container")
            title_row = QHBoxLayout(self.title_container)
            title_row.setContentsMargins(6, 4, 6, 4)
            title_row.setSpacing(6)

            self.title_icon_label = QLabel()
            self.title_icon_label.setFixedSize(15, 15)
            self.title_icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            title_row.addWidget(self.title_icon_label, 0)

            self.title_label = QLabel("统计")
            title_row.addWidget(self.title_label, 1)
            layout.addWidget(self.title_container)

            # 创建2x2网格布局的统计信息
            stats_grid = QGridLayout()
            stats_grid.setContentsMargins(0, 0, 0, 0)
            stats_grid.setSpacing(4)

            total_cell, self.total_icon_label, self.total_label = self._create_stat_cell("folder", "总计: 0")
            classified_cell, self.classified_icon_label, self.classified_label = self._create_stat_cell("check_circle", "已分类: 0")
            removed_cell, self.removed_icon_label, self.removed_label = self._create_stat_cell("trash", "已移出: 0")
            remaining_cell, self.remaining_icon_label, self.remaining_label = self._create_stat_cell("clock", "待处理: 0")

            self._stat_cells = [total_cell, classified_cell, removed_cell, remaining_cell]

            # 按2x2网格排列统计信息
            stats_grid.addWidget(total_cell, 0, 0)
            stats_grid.addWidget(classified_cell, 0, 1)
            stats_grid.addWidget(removed_cell, 1, 0)
            stats_grid.addWidget(remaining_cell, 1, 1)

            layout.addLayout(stats_grid)

            # 单一进度条（使用自定义绘制的圆角进度条）
            self.progress_bar = RoundedProgressBar()
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)
            layout.addWidget(self.progress_bar)

        except Exception as e:
            self.logger.error(f"初始化统计面板UI失败: {e}")

    def update_statistics(self, total, classified, removed, display_count=None):
        """更新统计信息和进度条"""
        try:
            remaining = total - classified - removed
            processed = classified + removed

            # 更新统计标签
            self.total_label.setText(f"总计: {total}")
            self.classified_label.setText(f"已分类: {classified}")
            self.removed_label.setText(f"已移出: {removed}")
            self.remaining_label.setText(f"待处理: {remaining}")

            if display_count is not None:
                self.total_label.setText(f"总计: {total} (显示: {display_count})")

            # 更新进度条
            if total > 0:
                progress_percentage = int((processed / total) * 100)
                self.progress_bar.setValue(progress_percentage)
                self.progress_bar.setFormat(f"{progress_percentage}%")

                # 根据进度调整颜色（自定义进度条使用 setChunkColors）
                self.progress_bar.setChunkColors(
                    *self._progress_colors(progress_percentage)
                )
            else:
                self.progress_bar.setValue(0)
                self.progress_bar.setChunkColors(*self._progress_colors(0))

        except Exception as e:
            self.logger.error(f"更新统计信息失败: {e}")

    @staticmethod
    def _progress_colors(value: int):
        """按进度返回设计系统中的语义色：进行中使用品牌蓝，完成后使用成功绿，0% 使用中性灰。"""
        c = default_theme.colors
        if value >= 100:
            return c.SUCCESS, c.SUCCESS_DARK
        if value > 0:
            return c.PRIMARY, c.PRIMARY_DARK
        return c.GRAY_300, c.GRAY_400

    def apply_theme(self):
        """应用主题到统计面板"""
        try:
            c = default_theme.colors

            # 设置面板背景
            self.setStyleSheet(f"""
                QWidget {{
                    background-color: {c.BACKGROUND_PRIMARY};
                }}
            """)

            # 更新标题容器与矢量图标
            if hasattr(self, 'title_container'):
                self.title_container.setStyleSheet(f"""
                    QWidget#statistics_title_container {{
                        border-bottom: 1px solid {c.BORDER_MEDIUM};
                        background: transparent;
                    }}
                """)
            if hasattr(self, 'title_icon_label'):
                self.title_icon_label.setPixmap(create_vector_pixmap("chart", c.PRIMARY, 15))
                self.title_icon_label.setStyleSheet("background: transparent; border: none;")

            self.title_label.setStyleSheet(f"""
                QLabel {{
                    font-size: 13px;
                    font-weight: bold;
                    color: {c.PRIMARY};
                    border: none;
                    background: transparent;
                }}
            """)

            # 更新统计单元格容器与文本样式
            cell_style = f"""
                QWidget#stat_cell {{
                    border-radius: 4px;
                    background-color: {c.BACKGROUND_SECONDARY};
                }}
            """
            for cell in getattr(self, '_stat_cells', []):
                cell.setStyleSheet(cell_style)

            label_style = f"""
                QLabel {{
                    font-size: 11px;
                    background: transparent;
                    color: {c.TEXT_PRIMARY};
                }}
            """
            for label in [self.total_label, self.classified_label, self.removed_label, self.remaining_label]:
                label.setStyleSheet(label_style)

            icon_specs = (
                ('total_icon_label', 'folder', c.TEXT_SECONDARY),
                ('classified_icon_label', 'check_circle', c.SUCCESS),
                ('removed_icon_label', 'trash', c.ERROR),
                ('remaining_icon_label', 'clock', c.WARNING),
            )
            for attr, kind, color in icon_specs:
                icon_lbl = getattr(self, attr, None)
                if icon_lbl is not None:
                    icon_lbl.setPixmap(create_vector_pixmap(kind, color, 13))
                    icon_lbl.setStyleSheet("background: transparent; border: none;")

            # 更新进度条颜色（自定义进度条使用 setChunkColors）
            if hasattr(self, 'progress_bar'):
                current_value = self.progress_bar.value()
                self.progress_bar.setChunkColors(
                    *self._progress_colors(current_value)
                )
                self.progress_bar.update()  # 触发重绘

        except Exception as e:
            self.logger.error(f"应用主题到统计面板失败: {e}")
