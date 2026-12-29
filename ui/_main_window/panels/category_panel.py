"""类别面板 - 负责类别按钮的显示和交互"""
import functools
import logging
from typing import List, Dict, Optional

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QScrollArea,
    QLabel, QPushButton, QButtonGroup, QMenu
)
from PyQt6.QtCore import pyqtSignal, Qt, QPoint, QSize
from PyQt6.QtGui import QIcon, QPixmap, QPainter, QAction

from ...components.widgets.category_button import CategoryButton
from ...components.styles import WidgetStyles
from ...components.styles.icons import create_vector_icon, create_vector_pixmap
from ...components.styles.theme import default_theme
from ...components.dialog_utils import style_icon_button


class CategoryPanel(QWidget):
    """类别面板 - 管理类别按钮的显示和交互

    信号：
        category_selected: 用户选中类别（单击）
        category_confirmed: 用户确认分类（通过按钮点击分类）
        operation_requested: 业务请求（添加/删除/重命名类别等）
        sort_mode_changed: 排序模式改变
        sort_direction_toggled: 排序方向切换
    """

    # 信号定义
    category_selected = pyqtSignal(str)  # 类别名称
    category_confirmed = pyqtSignal(str)  # 类别名称（用于执行分类）
    operation_requested = pyqtSignal(str, dict)  # 操作类型, 数据字典
    sort_mode_changed = pyqtSignal(str)  # 排序模式: 'name', 'shortcut', 'count'
    sort_direction_toggled = pyqtSignal()  # 排序方向切换

    def __init__(self, config, parent=None):
        """初始化类别面板

        Args:
            config: 配置对象
            parent: 父窗口
        """
        super().__init__(parent)
        self.config = config
        self.logger = logging.getLogger(__name__)

        # 状态
        self._ordered_categories = []
        self._category_counts = {}
        self._current_category_index = 0
        self._is_multi_category = False
        self._category_buttons = []
        self._categories_dict = {}  # 用于AddCategoriesDialog

        # UI组件
        self.category_scroll = None
        self.category_widget = None
        self.button_layout = None
        self.sort_button = None
        self.sort_direction_button = None
        self.add_button = None
        self.category_title_icon_label = None
        self.category_title_label = None
        self.ai_suggestion_label = None

        self._init_ui()
        self.apply_theme()  # 初始化时应用主题

    def _init_ui(self):
        """初始化UI"""
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # 创建标题栏和工具栏
        self._create_header(main_layout)

        self.ai_suggestion_label = QLabel("AI 辅助：等待打开图片目录")
        self.ai_suggestion_label.setObjectName("ai_suggestion_label")
        self.ai_suggestion_label.setWordWrap(True)
        self.ai_suggestion_label.setMinimumHeight(32)
        self.ai_suggestion_label.setMaximumHeight(52)
        self.ai_suggestion_label.setContentsMargins(8, 5, 8, 5)
        main_layout.addWidget(self.ai_suggestion_label, 0)

        # 创建类别按钮滚动区域
        self.category_scroll = QScrollArea()
        self.category_scroll.setObjectName("category_list")
        self.category_scroll.setWidgetResizable(True)
        self.category_scroll.setMinimumHeight(80)

        self.category_widget = QWidget()
        self.button_layout = QVBoxLayout(self.category_widget)
        self.button_layout.setSpacing(3)
        self.button_layout.setContentsMargins(4, 4, 4, 4)

        self.category_scroll.setWidget(self.category_widget)
        main_layout.addWidget(self.category_scroll, 1)

    def _create_header(self, layout):
        """创建标题栏和工具栏"""
        # 标题容器
        category_title_container = QWidget()
        category_title_container.setObjectName("category_title_container")
        category_title_container.setFixedHeight(40)
        category_title_layout = QHBoxLayout(category_title_container)
        category_title_layout.setContentsMargins(6, 4, 6, 4)
        category_title_layout.setSpacing(8)
        category_title_layout.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        # 标题（单色矢量标签图标 + 文本）
        self.category_title_icon_label = QLabel()
        self.category_title_icon_label.setFixedSize(16, 16)
        self.category_title_icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        category_title_layout.addWidget(self.category_title_icon_label)

        self.category_title_label = QLabel("分类类别")
        category_title_layout.addWidget(self.category_title_label)
        category_title_layout.addStretch()

        # 排序方向按钮
        self.sort_direction_button = self._create_toolbar_button(
            '',
            'sort_direction_button',
            '',
            self._on_sort_direction_clicked,
            size=(32, 32)
        )
        self.sort_direction_button.setIconSize(QSize(15, 15))
        style_icon_button(self.sort_direction_button)
        category_title_layout.addWidget(self.sort_direction_button)
        self._update_direction_button_tooltip()

        # 排序按钮
        self.sort_button = self._create_toolbar_button(
            '', 'sort_button',
            '类别排序方式',
            self._show_sort_menu,
            size=(32, 32)
        )
        self.sort_button.setIconSize(QSize(15, 15))
        style_icon_button(self.sort_button)
        category_title_layout.addWidget(self.sort_button)

        # 添加类别按钮
        self.add_button = self._create_toolbar_button(
            '', 'add_category_button',
            '批量添加分类类别 (Ctrl+N)',
            self._on_add_clicked,
            size=(32, 32)
        )
        self.add_button.setIconSize(QSize(15, 15))
        style_icon_button(self.add_button)
        category_title_layout.addWidget(self.add_button)

        layout.addWidget(category_title_container, 0)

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

    def set_ai_status(self, text: str, tone: str = "working") -> None:
        """更新 AI 辅助状态，不影响人工类别选择。"""
        if not self.ai_suggestion_label:
            return
        self.ai_suggestion_label.setText(text)
        self.ai_suggestion_label.setToolTip(text)
        self.ai_suggestion_label.setProperty("tone", tone)
        self.ai_suggestion_label.style().unpolish(self.ai_suggestion_label)
        self.ai_suggestion_label.style().polish(self.ai_suggestion_label)

    def show_ai_prediction(
        self,
        category: str,
        similarity: float,
        uncertain: bool,
        latency_ms: float,
        provider: str,
        alternatives: List[str],
        is_removal: bool = False,
    ) -> None:
        """显示预测结果；相似度用于判断预测可靠性。"""
        similarity_text = f"{similarity * 100:.0f}%"
        if is_removal and uncertain:
            text = (
                f"AI可能建议移除 · 相似度 {similarity_text} · "
                "请人工判断"
            )
            tone = "warning"
        elif is_removal:
            text = (
                f"AI建议移除 · 相似度 {similarity_text} · "
                "Delete确认"
            )
            tone = "warning"
        elif uncertain:
            text = (
                f"AI不确定：{category} · 相似度 {similarity_text} · "
                "请人工判断"
            )
            tone = "warning"
        else:
            text = (
                f"AI建议：{category} · 相似度 {similarity_text} · "
                "Enter确认"
            )
            tone = "ready"
        self.set_ai_status(text, tone)
        details = "\n".join(alternatives)
        self.ai_suggestion_label.setToolTip(
            f"{details}\n推理：{provider}，{latency_ms:.1f} ms"
        )

    def update_data(self, categories: List[str], counts: Dict[str, int],
                   current_index: int, categories_dict: Dict = None,
                   current_category: Optional[str] = None):
        """更新面板数据并重建按钮

        Args:
            categories: 排序后的类别名称列表
            counts: 各类别的分类数量
            current_index: 当前选中的类别索引
            categories_dict: 类别字典（用于AddCategoriesDialog）
            current_category: 当前图片的分类状态（单分类模式为str，多分类模式为list）
        """
        self._ordered_categories = categories
        self._category_counts = counts
        self._current_category_index = current_index
        if categories_dict is not None:
            self._categories_dict = categories_dict

        self._rebuild_buttons(current_category)
        self.update_selection(current_index)

    def update_selection(self, index: int):
        """仅更新选中状态"""
        self._current_category_index = index
        if 0 <= index < len(self._category_buttons):
            # 清除所有按钮的选中状态
            for btn in self._category_buttons:
                btn.setChecked(False)
            # 设置当前按钮为选中状态
            self._category_buttons[index].setChecked(True)
            # 确保按钮可见
            self.category_scroll.ensureWidgetVisible(self._category_buttons[index])

    def set_multi_category_mode(self, is_multi: bool):
        """设置多分类模式"""
        self._is_multi_category = is_multi

    def prev_category(self):
        """选择上一个类别"""
        if not self._category_buttons:
            return

        # 取消当前选中
        if 0 <= self._current_category_index < len(self._category_buttons):
            self._category_buttons[self._current_category_index].setChecked(False)

        # 循环选择上一个
        if self._current_category_index <= 0:
            self._current_category_index = len(self._category_buttons) - 1
        else:
            self._current_category_index -= 1

        # 设置新的选中状态
        self._category_buttons[self._current_category_index].setChecked(True)
        self.category_scroll.ensureWidgetVisible(self._category_buttons[self._current_category_index])

        # 发射信号
        category_name = self._ordered_categories[self._current_category_index]
        self.category_selected.emit(category_name)
        self.logger.info(f"选择类别: {category_name}")

    def next_category(self):
        """选择下一个类别"""
        if not self._category_buttons:
            return

        # 取消当前选中
        if 0 <= self._current_category_index < len(self._category_buttons):
            self._category_buttons[self._current_category_index].setChecked(False)

        # 循环选择下一个
        if self._current_category_index >= len(self._category_buttons) - 1:
            self._current_category_index = 0
        else:
            self._current_category_index += 1

        # 设置新的选中状态
        self._category_buttons[self._current_category_index].setChecked(True)
        self.category_scroll.ensureWidgetVisible(self._category_buttons[self._current_category_index])

        # 发射信号
        category_name = self._ordered_categories[self._current_category_index]
        self.category_selected.emit(category_name)
        self.logger.info(f"选择类别: {category_name}")

    def confirm_category(self):
        """确认当前选中的类别（用于快捷键Enter分类）"""
        if 0 <= self._current_category_index < len(self._ordered_categories):
            category_name = self._ordered_categories[self._current_category_index]
            self.category_confirmed.emit(category_name)

    def refresh_buttons_style(self):
        """刷新所有按钮样式"""
        for btn in self._category_buttons:
            if hasattr(btn, 'update_style'):
                btn.update_style()
            # 强制重绘
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def update_classification_state(self, current_category, last_operation_category: str = None):
        """更新按钮的分类状态显示（不重建按钮）

        Args:
            current_category: 当前图片的分类状态（str 或 list 或 None）
            last_operation_category: 上次操作的类别名（用于保持选中状态）
        """
        if not self._category_buttons:
            return

        # 处理多分类模式
        if isinstance(current_category, list) and current_category:
            for i, btn in enumerate(self._category_buttons):
                is_classified = btn.category_name in current_category
                is_multi = len(current_category) > 1 and is_classified
                btn.set_classified(is_classified)
                btn.set_multi_classified(is_multi)

                # 选中逻辑：优先上次操作的类别，其次第一个已分类类别
                if last_operation_category and last_operation_category == btn.category_name:
                    btn.setChecked(True)
                    self._current_category_index = i
                elif not last_operation_category and btn.category_name == current_category[0]:
                    btn.setChecked(True)
                    self._current_category_index = i
                else:
                    btn.setChecked(i == self._current_category_index)
            return

        # 单分类模式或未分类
        for i, btn in enumerate(self._category_buttons):
            is_classified = (btn.category_name == current_category) if current_category else False
            btn.set_classified(is_classified)
            btn.set_multi_classified(False)

            # 选中逻辑
            if last_operation_category and last_operation_category == btn.category_name:
                btn.setChecked(True)
                self._current_category_index = i
            elif current_category and btn.category_name == current_category:
                btn.setChecked(True)
                self._current_category_index = i
            else:
                btn.setChecked(i == self._current_category_index)

    def update_counts(self, category_counts: dict) -> None:
        """更新按钮上的类别计数（不重建按钮）

        Args:
            category_counts: 各类别的分类数量字典
        """
        self._category_counts = category_counts
        for btn in self._category_buttons:
            btn.set_count(category_counts.get(btn.category_name, 0))

    def update_sort_direction_button(self, ascending: bool):
        """更新排序方向按钮"""
        c = default_theme.colors
        icon_name = "sort_asc" if ascending else "sort_desc"
        self.sort_direction_button.setText("")
        self.sort_direction_button.setIcon(create_vector_icon(icon_name, c.TEXT_PRIMARY, 15))
        self._update_direction_button_tooltip()

    # ========== Internal Logic ==========

    def _rebuild_buttons(self, current_category=None):
        """重建按钮网格"""
        # 清除现有按钮
        for i in reversed(range(self.button_layout.count())):
            widget = self.button_layout.itemAt(i).widget()
            if widget:
                widget.setParent(None)
        self._category_buttons.clear()

        if not self._ordered_categories:
            return

        # 创建按钮容器
        container = QWidget()
        container.setLayout(QVBoxLayout())
        container.layout().setSpacing(2)
        container.layout().setContentsMargins(0, 0, 0, 0)

        # 创建按钮组
        button_group = QButtonGroup(self)
        button_group.setExclusive(True)

        # 按排序后的顺序添加按钮
        for category_name in self._ordered_categories:
            try:
                btn = CategoryButton(category_name, self.config)
                btn.setCheckable(True)

                # 连接点击信号
                btn.clicked.connect(functools.partial(self._on_button_clicked, category_name))

                # Phase 2.5: 连接 CategoryButton 的业务信号
                btn.focus_requested.connect(self._on_focus_requested)
                btn.rename_requested.connect(self._on_rename_requested)
                btn.shortcut_change_requested.connect(self._on_shortcut_change_requested)
                btn.ignore_requested.connect(self._on_ignore_requested)
                btn.delete_requested.connect(self._on_delete_requested)
                btn.manage_ignored_requested.connect(self._on_manage_ignored_requested)
                btn.classify_requested.connect(self._on_classify_requested)

                # 设置分类状态
                if current_category is not None:
                    if isinstance(current_category, list):
                        # 多分类模式
                        is_classified = category_name in current_category
                        is_multi = len(current_category) > 1 and is_classified
                        btn.set_classified(is_classified)
                        btn.set_multi_classified(is_multi)
                    else:
                        # 单分类模式
                        btn.set_classified(category_name == current_category)
                        btn.set_multi_classified(False)
                else:
                    btn.set_classified(False)
                    btn.set_multi_classified(False)

                # 确保按钮的UI样式更新
                btn.style().unpolish(btn)
                btn.style().polish(btn)

                # 设置类别计数
                btn.set_count(self._category_counts.get(category_name, 0))

                container.layout().addWidget(btn)
                self._category_buttons.append(btn)
                button_group.addButton(btn)

                # 如果是当前选中的类别，设置为选中状态
                if (self._current_category_index < len(self._ordered_categories) and
                    category_name == self._ordered_categories[self._current_category_index]):
                    btn.setChecked(True)

            except Exception as e:
                self.logger.error(f"创建类别按钮失败: {category_name}, 错误: {str(e)}")
                continue

        # 添加弹性空间
        container.layout().addStretch()

        # 将容器添加到滚动区域
        self.button_layout.addWidget(container)

        # 确保初始状态正确
        if (self._category_buttons and self._current_category_index >= 0 and
            self._current_category_index < len(self._category_buttons)):
            self._category_buttons[self._current_category_index].setChecked(True)
        elif self._category_buttons and not any(btn.isChecked() for btn in self._category_buttons):
            # 如果没有任何按钮被选中，默认选中第一个
            self._current_category_index = 0
            self._category_buttons[0].setChecked(True)

    def _on_button_clicked(self, category_name: str):
        """处理按钮点击"""
        # 更新选中的索引
        if category_name in self._ordered_categories:
            self._current_category_index = self._ordered_categories.index(category_name)

            # 清除所有按钮的选中状态
            for btn in self._category_buttons:
                btn.setChecked(False)

            # 设置当前按钮为选中状态
            if 0 <= self._current_category_index < len(self._category_buttons):
                self._category_buttons[self._current_category_index].setChecked(True)
                self.category_scroll.ensureWidgetVisible(self._category_buttons[self._current_category_index])

            # 发射信号
            self.category_selected.emit(category_name)
            self.logger.info(f"鼠标选择类别: {category_name}")

    def _on_add_clicked(self):
        """处理添加按钮点击"""
        # 发射操作请求信号，让主窗口处理
        # 主窗口需要提供current_dir信息
        self.operation_requested.emit('add_category', {})

    def _show_sort_menu(self):
        """显示排序方式菜单"""
        menu = QMenu(self)
        menu.setStyleSheet(WidgetStyles.get_context_menu_style())

        # 获取当前排序模式
        current_mode = getattr(self.config, 'category_sort_mode', 'name')

        # 三个单选菜单项
        action_name = QAction(self._create_checkbox_icon(current_mode == 'name'), "按名称排序", self)
        action_name.triggered.connect(lambda: self.sort_mode_changed.emit('name'))
        menu.addAction(action_name)

        action_shortcut = QAction(self._create_checkbox_icon(current_mode == 'shortcut'), "按快捷键排序", self)
        action_shortcut.triggered.connect(lambda: self.sort_mode_changed.emit('shortcut'))
        menu.addAction(action_shortcut)

        action_count = QAction(self._create_checkbox_icon(current_mode == 'count'), "按分类数量排序", self)
        action_count.triggered.connect(lambda: self.sort_mode_changed.emit('count'))
        menu.addAction(action_count)

        # 智能定位菜单
        menu.adjustSize()
        button_global_rect = self.sort_button.mapToGlobal(self.sort_button.rect().bottomRight())
        menu_size = menu.sizeHint()

        # 获取窗口边界
        window = self.window()
        window_rect = window.rect()
        window_global_pos = window.mapToGlobal(window_rect.topLeft())
        window_bottom = window_global_pos.y() + window_rect.height()

        # 初始位置：按钮右下角，菜单右对齐
        x = button_global_rect.x() - menu_size.width()
        y = button_global_rect.y()

        # 确保菜单不超出窗口左边界
        if x < window_global_pos.x():
            x = window_global_pos.x() + 5

        # 如果菜单超出窗口底部，显示在按钮上方
        if y + menu_size.height() > window_bottom - 10:
            y = self.sort_button.mapToGlobal(self.sort_button.rect().topRight()).y() - menu_size.height()

        menu.exec(QPoint(x, y))

    def _on_sort_direction_clicked(self):
        """处理排序方向按钮点击"""
        self.sort_direction_toggled.emit()

    def _update_direction_button_tooltip(self):
        """更新排序方向按钮的tooltip"""
        if self.config.sort_ascending:
            self.sort_direction_button.setToolTip("当前升序，点击切换为降序")
        else:
            self.sort_direction_button.setToolTip("当前降序，点击切换为升序")

    def _create_checkbox_icon(self, is_checked: bool) -> QIcon:
        """创建复选框图标"""
        pixmap = QPixmap(16, 16)
        pixmap.fill(Qt.GlobalColor.transparent)

        painter = QPainter(pixmap)
        if is_checked:
            painter.setPen(Qt.GlobalColor.black)
            painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "✓")
        painter.end()

        return QIcon(pixmap)

    # ========== Phase 2.5: CategoryButton 信号处理 ==========

    def _on_focus_requested(self, category_name: str):
        """转发仅查看指定类别的请求。"""
        self.operation_requested.emit('focus_category', {
            'category_name': category_name
        })

    def _on_rename_requested(self, old_name: str, new_name: str):
        """处理重命名请求 - 转发到 operation_requested"""
        self.operation_requested.emit('rename_category', {
            'old_name': old_name,
            'new_name': new_name
        })

    def _on_shortcut_change_requested(self, category_name: str):
        """处理修改快捷键请求 - 转发到 operation_requested"""
        self.operation_requested.emit('change_shortcut', {
            'category_name': category_name
        })

    def _on_ignore_requested(self, category_name: str):
        """处理忽略类别请求 - 转发到 operation_requested"""
        self.operation_requested.emit('ignore_category', {
            'category_name': category_name
        })

    def _on_delete_requested(self, category_name: str):
        """处理删除类别请求 - 转发到 operation_requested"""
        self.operation_requested.emit('delete_category', {
            'category_name': category_name
        })

    def _on_manage_ignored_requested(self):
        """处理管理忽略类别请求 - 转发到 operation_requested"""
        self.operation_requested.emit('manage_ignored', {})

    def _on_classify_requested(self, category_name: str):
        """处理分类请求（双击）- 使用 category_confirmed 信号"""
        self.category_confirmed.emit(category_name)

    # ========== 主题应用 ==========

    def apply_theme(self):
        """应用主题到面板"""
        c = default_theme.colors

        # 标题栏和工具按钮统一使用主色与 32px 紧凑尺寸。
        category_title_container = self.findChild(QWidget, "category_title_container")
        if category_title_container:
            category_title_container.setStyleSheet(f"""
                QWidget#category_title_container {{
                    border-bottom: 1px solid {c.BORDER_MEDIUM};
                }}
            """)

        if self.category_title_icon_label:
            self.category_title_icon_label.setPixmap(create_vector_pixmap("tag", c.PRIMARY, 16))
            self.category_title_icon_label.setStyleSheet("background: transparent; border: none;")

        if self.category_title_label:
            self.category_title_label.setStyleSheet(f"""
                QLabel {{
                    color: {c.PRIMARY};
                    font-size: 13px;
                    font-weight: bold;
                    border: none;
                    background: transparent;
                }}
            """)

        if self.ai_suggestion_label:
            self.ai_suggestion_label.setStyleSheet(f"""
                QLabel#ai_suggestion_label {{
                    color: {c.TEXT_SECONDARY};
                    background-color: {c.BACKGROUND_SECONDARY};
                    border: 1px solid {c.BORDER_LIGHT};
                    border-radius: 4px;
                    font-size: 12px;
                }}
                QLabel#ai_suggestion_label[tone="ready"] {{
                    color: {c.SUCCESS_DARK};
                    background-color: {c.SUCCESS_LIGHT};
                    border-color: {c.SUCCESS};
                }}
                QLabel#ai_suggestion_label[tone="warning"] {{
                    color: {c.WARNING_DARK};
                    background-color: {c.WARNING_LIGHT};
                    border-color: {c.WARNING};
                }}
                QLabel#ai_suggestion_label[tone="error"] {{
                    color: {c.ERROR_DARK};
                    background-color: {c.ERROR_LIGHT};
                    border-color: {c.ERROR};
                }}
            """)

        for button in (
            self.sort_direction_button,
            self.sort_button,
            self.add_button,
        ):
            if button:
                style_icon_button(button)

        if self.sort_direction_button:
            icon_name = "sort_asc" if getattr(self.config, "sort_ascending", True) else "sort_desc"
            self.sort_direction_button.setIcon(create_vector_icon(icon_name, c.TEXT_PRIMARY, 15))
        if self.sort_button:
            self.sort_button.setIcon(create_vector_icon("sort_lines", c.TEXT_PRIMARY, 15))
        if self.add_button:
            self.add_button.setIcon(create_vector_icon("plus", c.TEXT_PRIMARY, 15))

        # 列表使用中性边框，交互强调色统一为主色。
        if self.category_scroll:
            self.category_scroll.setStyleSheet(f"""
                QScrollArea {{
                    border: 1px solid {c.BORDER_MEDIUM};
                    border-radius: 4px;
                    background-color: {c.BACKGROUND_SECONDARY};
                }}
                QScrollBar:vertical {{
                    border: none;
                    background: {c.BACKGROUND_SECONDARY};
                    width: 10px;
                    border-radius: 3px;
                }}
                QScrollBar::handle:vertical {{
                    background: {c.PRIMARY};
                    border-radius: 3px;
                    min-height: 15px;
                }}
                QScrollBar::handle:vertical:hover {{
                    background: {c.PRIMARY_DARK};
                }}
                QScrollBar::handle:vertical:pressed {{
                    background: {c.PRIMARY_DARK};
                }}
                QScrollBar:horizontal {{
                    border: none;
                    background: {c.BACKGROUND_SECONDARY};
                    height: 10px;
                    border-radius: 3px;
                }}
                QScrollBar::handle:horizontal {{
                    background: {c.PRIMARY};
                    border-radius: 3px;
                    min-width: 15px;
                }}
                QScrollBar::handle:horizontal:hover {{
                    background: {c.PRIMARY_DARK};
                }}
                QScrollBar::handle:horizontal:pressed {{
                    background: {c.PRIMARY_DARK};
                }}
                QScrollBar::add-line:vertical,
                QScrollBar::sub-line:vertical,
                QScrollBar::add-line:horizontal,
                QScrollBar::sub-line:horizontal {{
                    border: none;
                    background: none;
                }}
            """)

        # 更新类别按钮容器背景
        if self.category_widget:
            self.category_widget.setStyleSheet(f"""
                QWidget {{
                    background-color: {c.BACKGROUND_SECONDARY};
                }}
            """)

        # 刷新所有按钮样式
        self.refresh_buttons_style()
