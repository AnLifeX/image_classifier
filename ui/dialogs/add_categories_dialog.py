"""批量添加类别对话框模块"""

import logging
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextEdit,
    QListWidget,
    QListWidgetItem,
    QWidget,
)

from utils.file_operations import normalize_folder_name, retry_file_operation
from ..components.styles.theme import default_theme
from ..components.dialog_utils import configure_dialog, style_button
from ..components.toast import toast_warning, toast_error


class AddCategoriesDialog(QDialog):
    """批量添加类别对话框"""

    def __init__(self, existing_categories, parent=None):
        super().__init__(parent)
        self.existing_categories = existing_categories
        self.added_categories = set()
        self.skipped_categories = []  # 记录跳过的类别（已存在或已忽略）
        self.logger = logging.getLogger(__name__)
        self._centered = False  # 标记是否已居中
        self.initUI()

    def initUI(self):
        """初始化UI"""
        try:
            # 应用主题样式
            c = default_theme.colors
            self.setWindowTitle('批量添加类别')
            self.setMinimumWidth(540)
            layout = QVBoxLayout(self)
            configure_dialog(self, layout)

            # 添加说明标签
            tip_label = QLabel('请输入类别名称，多个类别用逗号或换行分隔\n已存在和已忽略的类别会被自动跳过')
            tip_label.setStyleSheet(f'QLabel {{ color: {c.TEXT_SECONDARY}; }}')
            layout.addWidget(tip_label)

            # 添加文本编辑框
            self.edit = QTextEdit()
            self.edit.setPlaceholderText('例如: 类别1, 类别2\n类别3\n类别4')
            self.edit.setMinimumHeight(100)
            self.edit.setStyleSheet(f"""
                QTextEdit {{
                    background-color: {c.BACKGROUND_SECONDARY};
                    color: {c.TEXT_PRIMARY};
                    border: 1px solid {c.BORDER_MEDIUM};
                    border-radius: 4px;
                    padding: 8px;
                    font-size: 13px;
                }}
            """)
            layout.addWidget(self.edit)

            # 添加预览区域
            preview_group = QWidget()
            preview_layout = QVBoxLayout(preview_group)
            preview_label = QLabel('预览:')
            preview_label.setStyleSheet(f'QLabel {{ color: {c.TEXT_PRIMARY}; font-weight: bold; }}')
            preview_layout.addWidget(preview_label)
            self.preview_list = QListWidget()
            self.preview_list.setMaximumHeight(150)
            self.preview_list.setStyleSheet(f"""
                QListWidget {{
                    background-color: {c.BACKGROUND_SECONDARY};
                    color: {c.TEXT_PRIMARY};
                    border: 1px solid {c.BORDER_MEDIUM};
                    border-radius: 4px;
                    padding: 4px;
                }}
                QListWidget::item {{
                    padding: 4px 8px;
                    border-radius: 3px;
                }}
                QListWidget::item:hover {{
                    background-color: {c.BACKGROUND_HOVER};
                }}
                QListWidget::item:selected {{
                    background-color: {c.PRIMARY};
                    color: white;
                }}
                QListWidget::item:selected:hover {{
                    background-color: {c.PRIMARY_DARK};
                }}
            """)
            preview_layout.addWidget(self.preview_list)
            layout.addWidget(preview_group)

            # 添加按钮
            btn_layout = QHBoxLayout()
            btn_layout.addStretch()  # 左侧弹性空间，让按钮靠右

            self.add_btn = QPushButton('添加 (Ctrl+Enter)')
            self.add_btn.setToolTip('添加类别并关闭对话框')
            self.add_btn.clicked.connect(self.add_categories)
            style_button(self.add_btn, "primary", min_width=148)

            self.continue_btn = QPushButton('添加并继续 (Ctrl+Shift+Enter)')
            self.continue_btn.setToolTip('添加类别并清空输入框继续录入')
            self.continue_btn.clicked.connect(self.add_and_continue)
            style_button(self.continue_btn, "success", min_width=216)

            self.cancel_btn = QPushButton('取消 (Esc)')
            self.cancel_btn.setToolTip('取消并关闭对话框')
            self.cancel_btn.clicked.connect(self.reject)
            style_button(self.cancel_btn, "secondary", min_width=96)

            btn_layout.addWidget(self.cancel_btn)
            btn_layout.addWidget(self.add_btn)
            btn_layout.addWidget(self.continue_btn)
            layout.addLayout(btn_layout)

            # 弹窗快捷键：多行文本框内回车用于换行，组合键触发提交与连续录入
            self._shortcuts = []
            for seq, handler in (
                ("Ctrl+Return", self.add_categories),
                ("Ctrl+Enter", self.add_categories),
                ("Ctrl+Shift+Return", self.add_and_continue),
                ("Ctrl+Shift+Enter", self.add_and_continue),
            ):
                sc = QShortcut(QKeySequence(seq), self)
                sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
                sc.activated.connect(handler)
                self._shortcuts.append(sc)

            # 连接文本变化信号
            self.edit.textChanged.connect(self.update_preview)
            self.edit.setFocus()

        except Exception as e:
            self.logger.error(f"初始化添加类别对话框UI失败: {e}")

    def _is_category_ignored(self, category_name: str) -> bool:
        """检查类别是否在忽略列表中"""
        parent = self.parent()
        if parent and hasattr(parent, 'config') and parent.config:
            return parent.config.is_category_ignored(category_name)
        return False

    def update_preview(self):
        """更新预览列表"""
        try:
            self.preview_list.clear()
            text = self.edit.toPlainText()
            if not text.strip():
                return

            # 分割文本并处理
            categories = set()
            ignored_categories = []  # 记录被忽略的类别
            existing_categories = []  # 记录已存在的类别
            for line in text.split('\n'):
                # 同时支持中英文逗号
                parts = []
                for part in line.replace('，', ',').split(','):
                    parts.append(part)
                for cat in parts:
                    cat = normalize_folder_name(cat.strip())  # 添加规范化处理
                    if not cat:
                        continue
                    # 检查是否在忽略列表中
                    if self._is_category_ignored(cat):
                        if cat not in ignored_categories:
                            ignored_categories.append(cat)
                        continue
                    # 检查是否已存在
                    if cat in self.existing_categories:
                        if cat not in existing_categories:
                            existing_categories.append(cat)
                        continue
                    if cat not in categories:
                        categories.add(cat)
                        item = QListWidgetItem(cat)
                        self.preview_list.addItem(item)

            # 在预览列表顶部显示警告提示
            c = default_theme.colors
            warning_position = 0

            # 显示已存在的类别警告
            if existing_categories:
                existing_text = ', '.join(existing_categories[:3])
                if len(existing_categories) > 3:
                    existing_text += f' 等{len(existing_categories)}个'
                hint_item = QListWidgetItem(f'⚠️ 已存在: {existing_text}')
                hint_item.setForeground(QColor(c.WARNING))
                hint_item.setFlags(hint_item.flags() & ~Qt.ItemFlag.ItemIsSelectable)
                self.preview_list.insertItem(warning_position, hint_item)
                warning_position += 1

            # 显示被忽略的类别警告
            if ignored_categories:
                ignored_text = ', '.join(ignored_categories[:3])
                if len(ignored_categories) > 3:
                    ignored_text += f' 等{len(ignored_categories)}个'
                hint_item = QListWidgetItem(f'⚠️ 已忽略: {ignored_text}')
                hint_item.setForeground(QColor(c.WARNING))
                hint_item.setFlags(hint_item.flags() & ~Qt.ItemFlag.ItemIsSelectable)
                self.preview_list.insertItem(warning_position, hint_item)
        except Exception as e:
            self.logger.error(f"更新预览失败: {e}")

    def add_categories(self):
        """添加类别并关闭对话框"""
        if self._add_categories():
            self.accept()

    def _add_categories(self):
        """实际添加类别的逻辑"""
        try:
            text = self.edit.toPlainText()
            if not text.strip():
                return False

            # 分割文本并处理
            added = False
            errors = []  # 记录错误信息
            self.skipped_categories = []  # 重置跳过的类别列表

            for line in text.split('\n'):
                # 同时支持中英文逗号
                parts = []
                for part in line.replace('，', ',').split(','):
                    parts.append(part)
                for cat in parts:
                    chinese_name = normalize_folder_name(cat.strip())  # 规范化类别名称
                    if not chinese_name:  # 跳过空类别名
                        continue

                    # 检查类别名称长度
                    if len(chinese_name) > 50:
                        errors.append(f'类别名称 "{chinese_name}" 超过50个字符')
                        continue

                    # 检查是否已存在
                    if chinese_name in self.existing_categories:
                        if chinese_name not in self.skipped_categories:
                            self.skipped_categories.append(chinese_name)
                        continue

                    # 检查是否在忽略列表中
                    if self._is_category_ignored(chinese_name):
                        if chinese_name not in self.skipped_categories:
                            self.skipped_categories.append(chinese_name)
                        continue

                    try:
                        # 创建目录(直接使用类别名)
                        parent = self.parent()
                        if parent and hasattr(parent, 'current_dir'):
                            category_dir = Path(parent.current_dir).parent / chinese_name
                            def create_dir():
                                category_dir.mkdir(exist_ok=True)
                            retry_file_operation(create_dir)
                            self.added_categories.add(chinese_name)
                            self.existing_categories.add(chinese_name)
                            added = True
                            self.logger.info(f"成功创建类别目录: {category_dir}")
                        else:
                            errors.append('无法获取父目录信息')
                    except Exception as e:
                        errors.append(f'创建类别 "{chinese_name}" 失败: {str(e)}')
                        continue

            # 跳过的类别信息存储在 self.skipped_categories，由主窗口统一显示 toast

            # 如果有错误但也有成功添加的类别
            if errors and added:
                error_msg = '\n'.join(errors)
                toast_warning(self, f'部分类别添加失败: {error_msg}')
            # 如果只有错误没有成功添加的类别
            elif errors and not added:
                error_msg = '\n'.join(errors)
                toast_error(self, f'添加类别失败: {error_msg}')
                return False

            if added:
                # 强制刷新父窗口的类别列表
                parent = self.parent()
                if parent and hasattr(parent, 'load_categories'):
                    QApplication.processEvents()  # 处理挂起的事件
                    parent.load_categories()
                if parent and hasattr(parent, 'update_category_buttons'):
                    parent.update_category_buttons()

            return added

        except Exception as e:
            self.logger.error(f"添加类别失败: {e}")
            toast_error(self, f'添加类别失败: {str(e)}')
            return False

    def add_and_continue(self):
        """添加类别并清空输入框"""
        try:
            if self._add_categories():
                # 强制刷新父窗口类别按钮
                parent = self.parent()
                if parent and hasattr(parent, 'load_categories'):
                    QApplication.processEvents()  # 处理挂起的事件
                    parent.load_categories()
                if parent and hasattr(parent, 'update_category_buttons'):
                    parent.update_category_buttons()

                # 清空输入框并更新预览
                self.edit.clear()
                self.preview_list.clear()
                self.edit.setFocus()

                # 重置已添加类别集合
                self.added_categories = set()

                # 强制更新UI
                self.update()
                QApplication.processEvents()
        except Exception as e:
            self.logger.error(f"添加并继续失败: {e}")

    def showEvent(self, event):
        """对话框显示时居中"""
        super().showEvent(event)
        if not self._centered:
            self._center_on_parent()
            self._centered = True

    def _center_on_parent(self):
        """将对话框居中显示在父窗口上"""
        try:
            parent = self.parent()
            if parent:
                # 获取父窗口的几何信息
                parent_geometry = parent.geometry()
                # 计算对话框应该显示的位置（父窗口中心）
                x = parent_geometry.x() + (parent_geometry.width() - self.width()) // 2
                y = parent_geometry.y() + (parent_geometry.height() - self.height()) // 2
                # 移动对话框到计算出的位置
                self.move(x, y)
                self.logger.debug(f"对话框已居中: x={x}, y={y}")
        except Exception as e:
            self.logger.error(f"居中对话框失败: {e}")
