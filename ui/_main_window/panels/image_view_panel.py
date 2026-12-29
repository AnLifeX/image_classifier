"""图片显示面板 - 负责图片显示区域的布局和交互"""
import logging
from pathlib import Path
from typing import List, Optional
from PyQt6.QtCore import QEvent, QSize, QTimer, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ...components.widgets.enhanced_image_label import EnhancedImageLabel
from ...components.styles.icons import create_vector_icon, create_vector_pixmap
from ...components.styles.theme import default_theme
from ...components.dialog_utils import style_button, style_icon_button


class ImageViewPanel(QWidget):
    """图片显示面板 - 管理左侧图片显示区域

    信号：
        remove_requested: 用户点击移除按钮
    """

    # 信号定义
    remove_requested = pyqtSignal()
    open_directory_requested = pyqtSignal()
    reopen_last_directory_requested = pyqtSignal(str)
    remove_recent_directory_requested = pyqtSignal(str)
    folder_dropped = pyqtSignal(str)

    def __init__(self, parent=None):
        """初始化图片显示面板

        Args:
            parent: 父窗口
        """
        super().__init__(parent)
        self.logger = logging.getLogger(__name__)
        self.setAcceptDrops(True)

        # UI组件
        self.image_scroll_area = None
        self.image_label = None
        self.delete_button = None
        self.title_icon_label = None
        self.title_label = None
        self.empty_state_card = None
        self.empty_title_label = None
        self.empty_subtitle_label = None
        self.empty_open_button = None
        self.empty_reopen_button = None
        self.recent_dirs_divider = None
        self.recent_dirs_header = None
        self.recent_dirs_container = None
        self.recent_dirs_layout = None
        self._recent_dir_entries: List[str] = []
        self._recent_row_buttons: List[tuple] = []  # (QPushButton, raw_path, is_missing)
        self._missing_recent_paths: set[str] = set()
        self._last_directory_path: Optional[str] = None

        self._init_ui()
        self.apply_theme()  # 初始化时应用主题

    def _init_ui(self):
        """初始化UI"""
        # 设置面板对象名用于样式
        self.setObjectName("left_panel")

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(6, 6, 6, 6)
        main_layout.setSpacing(0)

        # 创建标题栏
        self._create_header(main_layout)

        # 创建图片显示区域
        self.image_scroll_area = QScrollArea()
        self.image_scroll_area.setObjectName("image_preview_container")
        self.image_scroll_area.setWidgetResizable(True)
        self.image_scroll_area.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.image_label = EnhancedImageLabel()
        self.image_scroll_area.setWidget(self.image_label)
        self._create_empty_state_overlay()

        main_layout.addWidget(self.image_scroll_area, 1)  # 主要拉伸权重

    def _create_empty_state_overlay(self):
        """创建未打开目录时的引导空状态卡片（支持点击打开与拖放目录提示）。"""
        viewport = self.image_scroll_area.viewport()
        viewport.installEventFilter(self)
        self.empty_state_card = QFrame(viewport)
        self.empty_state_card.setObjectName("preview_empty_state")
        card_layout = QVBoxLayout(self.empty_state_card)
        card_layout.setContentsMargins(32, 28, 32, 28)
        card_layout.setSpacing(12)
        card_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.empty_title_label = QLabel("打开图片目录开始分类")
        self.empty_title_label.setObjectName("preview_empty_title")
        self.empty_title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card_layout.addWidget(self.empty_title_label)

        self.empty_subtitle_label = QLabel(
            "将包含图片的文件夹直接拖入窗口，或点击下方按钮选择目录"
        )
        self.empty_subtitle_label.setObjectName("preview_empty_subtitle")
        self.empty_subtitle_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_subtitle_label.setWordWrap(True)
        card_layout.addWidget(self.empty_subtitle_label)

        actions_row = QHBoxLayout()
        actions_row.setSpacing(10)
        actions_row.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.empty_open_button = QPushButton("打开图片目录 (Ctrl+O)")
        self.empty_open_button.setObjectName("preview_empty_open_button")
        self.empty_open_button.setIconSize(QSize(19, 15))
        style_button(self.empty_open_button, "primary", "standard", min_width=184)
        self.empty_open_button.clicked.connect(self.open_directory_requested.emit)
        actions_row.addWidget(self.empty_open_button)

        # 保留快捷引用（兼容旧测试/调用）
        self.empty_reopen_button = QPushButton("继续上次目录")
        self.empty_reopen_button.setObjectName("preview_empty_reopen_button")
        style_button(self.empty_reopen_button, "secondary", "standard", min_width=140)
        self.empty_reopen_button.clicked.connect(self._on_reopen_last_clicked)
        self.empty_reopen_button.hide()

        card_layout.addLayout(actions_row)

        # 最近打开目录列表（最多 5 条，替代启动阻塞模态弹窗）
        self.recent_dirs_divider = QFrame()
        self.recent_dirs_divider.setObjectName("preview_empty_divider")
        self.recent_dirs_divider.setFixedHeight(1)
        self.recent_dirs_divider.hide()
        card_layout.addWidget(self.recent_dirs_divider)

        self.recent_dirs_header = QLabel("最近打开")
        self.recent_dirs_header.setObjectName("preview_recent_header")
        self.recent_dirs_header.hide()
        card_layout.addWidget(self.recent_dirs_header)

        self.recent_dirs_container = QWidget()
        self.recent_dirs_container.setObjectName("preview_recent_container")
        self.recent_dirs_layout = QVBoxLayout(self.recent_dirs_container)
        self.recent_dirs_layout.setContentsMargins(0, 0, 0, 0)
        self.recent_dirs_layout.setSpacing(6)
        self.recent_dirs_container.hide()
        card_layout.addWidget(self.recent_dirs_container)

        self.empty_state_card.show()
        self._position_empty_state_card()
        if self.image_label and hasattr(self.image_label, "info_button") and self.image_label.info_button:
            self.image_label.info_button.hide()

    def _on_reopen_last_clicked(self) -> None:
        if self._last_directory_path:
            self.reopen_last_directory_requested.emit(self._last_directory_path)

    @staticmethod
    def _is_recent_path_missing(raw_path: str, known_missing: set[str]) -> bool:
        """检测最近目录是否失效（本地路径实时检查，网络路径按已知失败标记）。"""
        norm_key = str(raw_path).strip().lower()
        if norm_key in known_missing:
            return True
        is_unc = raw_path.startswith("\\\\") or "://" in raw_path
        if is_unc:
            return False
        try:
            return not Path(raw_path).is_dir()
        except OSError:
            return True

    def mark_recent_directory_missing(self, dir_path: str) -> None:
        """将访问失败的最近目录标记为已失效（保留原路径供重试或手动 × 移除）。"""
        norm_key = str(dir_path or "").strip().lower()
        if not norm_key:
            return
        self._missing_recent_paths.add(norm_key)
        self._rebuild_recent_dir_rows()
        if self.empty_state_card and self.empty_state_card.isVisible():
            self._position_empty_state_card()

    def _rebuild_recent_dir_rows(self) -> None:
        """重建空状态卡片内的最近打开目录列表（最多 5 条，失效路径保留并标注“已失效”）。"""
        if self.recent_dirs_layout is None:
            return
        while self.recent_dirs_layout.count():
            item = self.recent_dirs_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        self._recent_row_buttons.clear()

        if not self._recent_dir_entries:
            self.recent_dirs_divider.hide()
            self.recent_dirs_header.hide()
            self.recent_dirs_container.hide()
            return

        c = default_theme.colors
        for raw_path in self._recent_dir_entries[:5]:
            is_missing = self._is_recent_path_missing(raw_path, self._missing_recent_paths)

            row_widget = QWidget()
            row_layout = QHBoxLayout(row_widget)
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.setSpacing(6)

            p = Path(raw_path)
            folder_name = p.name or raw_path

            open_btn = QPushButton(folder_name)
            open_btn.setObjectName("preview_recent_item_button")
            open_btn.setProperty("missing", is_missing)
            open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            open_btn.setToolTip(
                f"{raw_path}\n目录不存在或无法访问（可重连后重试，或点击右侧 × 移除）"
                if is_missing
                else raw_path
            )
            open_btn.setFixedHeight(34)
            open_btn.setIconSize(QSize(18, 14))
            icon_color = c.TEXT_DISABLED if is_missing else c.TEXT_SECONDARY
            open_btn.setIcon(create_vector_icon("folder", icon_color, 14, right_gap=4))
            open_btn.clicked.connect(
                lambda _checked=False, target=raw_path: self.reopen_last_directory_requested.emit(target)
            )
            row_layout.addWidget(open_btn, 1)
            self._recent_row_buttons.append((open_btn, raw_path, is_missing))

            if is_missing:
                badge = QLabel("已失效")
                badge.setObjectName("preview_recent_missing_badge")
                badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
                badge.setFixedHeight(22)
                badge.setToolTip("当前路径不存在或无法访问")
                row_layout.addWidget(badge, 0)

            remove_btn = QPushButton("×")
            remove_btn.setObjectName("preview_recent_remove_button")
            remove_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            remove_btn.setToolTip("从最近记录中移除")
            remove_btn.setFixedSize(26, 26)
            remove_btn.clicked.connect(
                lambda _checked=False, target=raw_path: self.remove_recent_directory_requested.emit(target)
            )
            row_layout.addWidget(remove_btn, 0)

            self.recent_dirs_layout.addWidget(row_widget)

        self.recent_dirs_divider.show()
        self.recent_dirs_header.show()
        self.recent_dirs_container.show()
        self._apply_recent_dirs_theme()
        self._update_recent_row_elided_texts()

    def _update_recent_row_elided_texts(self, card_width: Optional[int] = None) -> None:
        """按实际像素宽度对每条最近目录的父路径做中间省略，防止中文字宽截断。"""
        if not self._recent_row_buttons:
            return
        effective_card_w = card_width or (
            self.empty_state_card.width() if self.empty_state_card else 520
        )
        for btn, raw_path, is_missing in self._recent_row_buttons:
            # 扣除卡片左右内边距(64)、删除按钮与间距(32)、按钮内边距与图标(46)以及失效标签宽度(58)
            extra_badge = 58 if is_missing else 0
            avail_px = max(140, effective_card_w - 148 - extra_badge)
            p = Path(raw_path)
            folder_name = p.name or raw_path
            parent_str = str(p.parent) if p.parent != p else ""
            fm = btn.fontMetrics()
            folder_px = fm.horizontalAdvance(folder_name)
            gap_str = "  ·  "
            gap_px = fm.horizontalAdvance(gap_str)
            if parent_str and avail_px - folder_px - gap_px >= 60:
                elided_parent = fm.elidedText(
                    parent_str,
                    Qt.TextElideMode.ElideMiddle,
                    avail_px - folder_px - gap_px,
                )
                btn.setText(f"{folder_name}{gap_str}{elided_parent}")
            else:
                btn.setText(
                    fm.elidedText(folder_name, Qt.TextElideMode.ElideRight, avail_px)
                )

    def _apply_recent_dirs_theme(self) -> None:
        c = default_theme.colors
        if self.recent_dirs_divider:
            self.recent_dirs_divider.setStyleSheet(
                f"background-color: {c.BORDER_LIGHT}; border: none;"
            )
        if self.recent_dirs_header:
            self.recent_dirs_header.setStyleSheet(
                f"QLabel {{ color: {c.TEXT_SECONDARY}; font-size: 12px; font-weight: 600; background: transparent; border: none; }}"
            )
        if self.recent_dirs_container:
            self.recent_dirs_container.setStyleSheet(f"""
                QWidget#preview_recent_container {{
                    background: transparent;
                    border: none;
                }}
                QPushButton#preview_recent_item_button {{
                    text-align: left;
                    padding: 0 10px;
                    background-color: {c.BACKGROUND_SECONDARY};
                    color: {c.TEXT_PRIMARY};
                    border: 1px solid {c.BORDER_LIGHT};
                    border-radius: 6px;
                    font-size: 12px;
                }}
                QPushButton#preview_recent_item_button:hover {{
                    background-color: {c.BACKGROUND_HOVER};
                    border-color: {c.PRIMARY};
                }}
                QPushButton#preview_recent_item_button[missing="true"] {{
                    color: {c.TEXT_DISABLED};
                    border: 1px dashed {c.BORDER_MEDIUM};
                }}
                QPushButton#preview_recent_item_button[missing="true"]:hover {{
                    border-color: {c.ERROR};
                }}
                QLabel#preview_recent_missing_badge {{
                    color: {c.ERROR};
                    background-color: {c.ERROR_LIGHT};
                    border: 1px solid {c.ERROR};
                    border-radius: 4px;
                    padding: 0 6px;
                    font-size: 11px;
                    font-weight: 500;
                }}
                QPushButton#preview_recent_remove_button {{
                    background: transparent;
                    color: {c.TEXT_SECONDARY};
                    border: none;
                    border-radius: 4px;
                    font-size: 14px;
                }}
                QPushButton#preview_recent_remove_button:hover {{
                    background-color: {c.BACKGROUND_HOVER};
                    color: {c.ERROR};
                }}
            """)
        for btn, _raw_path, is_missing in self._recent_row_buttons:
            icon_color = c.TEXT_DISABLED if is_missing else c.TEXT_SECONDARY
            btn.setIcon(create_vector_icon("folder", icon_color, 14, right_gap=4))

    def set_empty_state(
        self,
        visible: bool,
        last_dir: Optional[str] = None,
        recent_dirs: Optional[List[str]] = None,
    ) -> None:
        """显示或隐藏预览区空状态引导卡，支持展示最多 5 条最近打开目录（含失效目录标注）。"""
        if self.empty_state_card is None:
            return
        if recent_dirs is not None or last_dir is not None:
            source_list: List[str] = []
            if recent_dirs is not None:
                source_list = [str(p) for p in recent_dirs if p]
            elif last_dir:
                source_list = [str(last_dir)]
            self._recent_dir_entries = source_list[:5]
            self._last_directory_path = self._recent_dir_entries[0] if self._recent_dir_entries else None
            self._rebuild_recent_dir_rows()
        if visible:
            if self.image_label:
                if hasattr(self.image_label, "info_button") and self.image_label.info_button:
                    self.image_label.info_button.hide()
                if hasattr(self.image_label, "info_panel") and self.image_label.info_panel:
                    self.image_label.info_panel.hide()
            self.empty_state_card.show()
            self._position_empty_state_card()
            self.empty_state_card.raise_()
            QTimer.singleShot(0, self._position_empty_state_card)
        else:
            self.empty_state_card.hide()
            if self.image_label and hasattr(self.image_label, "info_button") and self.image_label.info_button:
                self.image_label.info_button.show()
                self.image_label.info_button.raise_()

    @staticmethod
    def _extract_dropped_directory(mime_data) -> Optional[str]:
        if mime_data is None or not mime_data.hasUrls():
            return None
        for url in mime_data.urls():
            if not url.isLocalFile():
                continue
            path = Path(url.toLocalFile())
            if path.is_dir():
                return str(path)
            if path.is_file():
                return str(path.parent)
        return None

    def dragEnterEvent(self, event):
        if self._extract_dropped_directory(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        dropped_dir = self._extract_dropped_directory(event.mimeData())
        if dropped_dir:
            event.acceptProposedAction()
            self.folder_dropped.emit(dropped_dir)
        else:
            event.ignore()

    def _position_empty_state_card(self) -> None:
        if not self.image_scroll_area or not self.empty_state_card:
            return
        viewport = self.image_scroll_area.viewport()
        available_w = max(320, viewport.width() - 48)
        card_w = min(540, available_w)
        self.empty_state_card.setFixedWidth(card_w)
        self._update_recent_row_elided_texts(card_w)
        if self.empty_state_card.layout() is not None:
            self.empty_state_card.layout().invalidate()
            self.empty_state_card.layout().activate()
        card_h = self.empty_state_card.sizeHint().height()
        self.empty_state_card.resize(card_w, card_h)
        ex = max(16, (viewport.width() - card_w) // 2)
        ey = max(16, (viewport.height() - card_h) // 2)
        self.empty_state_card.move(ex, ey)

    def eventFilter(self, watched, event):
        if (
            self.image_scroll_area
            and watched is self.image_scroll_area.viewport()
            and event.type() == QEvent.Type.Resize
        ):
            QTimer.singleShot(0, self._position_empty_state_card)
        return super().eventFilter(watched, event)
    def _create_header(self, layout):
        """创建标题栏"""
        title_container = QWidget()
        title_container.setObjectName("title_container")
        title_container.setFixedHeight(40)
        title_layout = QHBoxLayout(title_container)
        title_layout.setContentsMargins(6, 4, 6, 4)
        title_layout.setSpacing(8)

        # 标题（单色矢量图标 + 文本）
        self.title_icon_label = QLabel()
        self.title_icon_label.setFixedSize(16, 16)
        self.title_icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_layout.addWidget(self.title_icon_label)

        self.title_label = QLabel("图片预览")
        title_layout.addWidget(self.title_label)
        title_layout.addStretch()

        # 移除按钮（单色矢量垃圾桶图标）
        self.delete_button = self._create_toolbar_button(
            '', 'remove_button',
            '移除当前图片到移除目录 (Delete)',
            self._on_remove_clicked,
            size=(32, 32)
        )
        self.delete_button.setIconSize(QSize(16, 16))
        style_icon_button(self.delete_button, "danger")
        title_layout.addWidget(self.delete_button)

        layout.addWidget(title_container, 0)  # 不拉伸

    def _create_toolbar_button(self, text: str, object_name: str, tooltip: str,
                               click_handler=None, size=(40, 40)) -> QPushButton:
        """创建工具栏按钮"""
        btn = QPushButton(text)
        btn.setObjectName(object_name)
        btn.setFixedSize(*size)
        btn.setToolTip(tooltip)
        if click_handler:
            btn.clicked.connect(click_handler)
        return btn

    # ========== Public API ==========

    def get_image_label(self):
        """获取EnhancedImageLabel实例（供主窗口访问）"""
        return self.image_label

    def set_image(self, pixmap):
        """显示图片"""
        if pixmap is not None:
            self.set_empty_state(False)
        if self.image_label:
            self.image_label.set_image(pixmap)


    # ========== Internal Logic ==========

    def _on_remove_clicked(self):
        """处理移除按钮点击"""
        self.remove_requested.emit()

    def apply_theme(self):
        """应用主题到面板"""
        c = default_theme.colors

        # 更新面板背景
        self.setStyleSheet(f"""
            QWidget#left_panel {{
                background-color: {c.BACKGROUND_PRIMARY};
                border: 1px solid {c.BORDER_MEDIUM};
                border-radius: 6px;
            }}
        """)

        # 更新标题容器
        title_container = self.findChild(QWidget, "title_container")
        if title_container:
            title_container.setStyleSheet(f"""
                QWidget#title_container {{
                    border-bottom: 1px solid {c.BORDER_MEDIUM};
                }}
            """)

        # 更新标题标签与矢量图标
        if self.title_icon_label:
            self.title_icon_label.setPixmap(create_vector_pixmap("image", c.PRIMARY, 16))
            self.title_icon_label.setStyleSheet("background: transparent; border: none;")
        if self.title_label:
            self.title_label.setStyleSheet(f"""
                QLabel {{
                    font-size: 14px;
                    font-weight: bold;
                    color: {c.PRIMARY};
                    border: none;
                }}
            """)

        # 更新滚动区域
        if self.image_scroll_area:
            self.image_scroll_area.setStyleSheet(f"""
                QScrollArea {{
                    border: 1px solid {c.BORDER_MEDIUM};
                    border-radius: 4px;
                    background-color: {c.BACKGROUND_SECONDARY};
                }}
            """)

        if self.delete_button:
            style_icon_button(self.delete_button, "danger")
            self.delete_button.setIcon(create_vector_icon("trash", c.TEXT_ON_PRIMARY, 16))

        # 更新EnhancedImageLabel背景
        if self.image_label and hasattr(self.image_label, 'apply_theme'):
            self.image_label.apply_theme()
        if self.empty_state_card:
            self.empty_state_card.setStyleSheet(f"""
                QFrame#preview_empty_state {{
                    background-color: {c.BACKGROUND_CARD};
                    border: 1px solid {c.BORDER_LIGHT};
                    border-radius: 12px;
                }}
            """)
            if self.empty_title_label:
                self.empty_title_label.setStyleSheet(f"""
                    QLabel {{
                        color: {c.TEXT_PRIMARY};
                        background: transparent;
                        border: none;
                        font-size: 16px;
                        font-weight: 600;
                    }}
                """)
            if self.empty_subtitle_label:
                self.empty_subtitle_label.setStyleSheet(f"""
                    QLabel {{
                        color: {c.TEXT_SECONDARY};
                        background: transparent;
                        border: none;
                        font-size: 13px;
                    }}
                """)
            if self.empty_open_button:
                style_button(self.empty_open_button, "primary", "standard", min_width=184)
                self.empty_open_button.setIcon(
                    create_vector_icon("folder", c.TEXT_ON_PRIMARY, 15, right_gap=4)
                )
            if self.empty_reopen_button:
                style_button(self.empty_reopen_button, "secondary", "standard", min_width=140)
            self._apply_recent_dirs_theme()
