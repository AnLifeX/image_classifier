"""
通用组件样式管理模块

集中管理所有通用UI组件的样式定义，包括类别按钮、图像标签、
列表项、进度条等组件样式。
"""

from .theme import default_theme
from .dialog_styles import DialogStyles
from .button_styles import ButtonStyles


class WidgetStyles:
    """通用组件样式管理类"""

    @staticmethod
    def get_category_button_style() -> str:
        """类别按钮样式 - 使用主题颜色"""
        # 根据主题选择合适的文字颜色
        # 对于有彩色背景的状态，使用白色或深色以确保对比度
        if default_theme.is_dark:
            # 深色主题：彩色背景上使用白色文字
            colored_bg_text = "#FFFFFF"
        else:
            # 浅色主题：彩色背景上使用深色文字
            colored_bg_text = default_theme.colors.GRAY_800

        return f"""
            QPushButton {{
                font-size: 13px;
                padding: 6px 8px;
                border: 1px solid {default_theme.colors.BORDER_LIGHT};
                border-radius: 4px;
                background-color: {default_theme.colors.BACKGROUND_CARD};
                color: {default_theme.colors.TEXT_PRIMARY};
                text-align: left;
                margin: 1px 0;
                font-weight: 500;
                min-height: 20px;
            }}
            QPushButton:hover {{
                border-color: {default_theme.colors.BORDER_MEDIUM};
                background-color: {default_theme.colors.BACKGROUND_HOVER};
                color: {default_theme.colors.TEXT_PRIMARY};
            }}
            /* 键盘导航或鼠标选中状态 - 蓝色边框 */
            QPushButton:checked {{
                border: 2px solid {default_theme.colors.PRIMARY};
                background-color: {default_theme.colors.PRIMARY_LIGHT};
                color: {colored_bg_text};
                font-weight: bold;
            }}
            /* 已分类状态 - 绿色背景（多分类模式下已选中的类别）*/
            QPushButton[classified="true"] {{
                border: 1px solid {default_theme.colors.SUCCESS};
                background-color: {default_theme.colors.SUCCESS_LIGHT};
                color: {colored_bg_text};
                font-weight: bold;
            }}
            /* 已分类且当前选中状态 - 蓝色边框，绿色背景 */
            QPushButton[classified="true"]:checked {{
                border: 2px solid {default_theme.colors.PRIMARY};
                background-color: {default_theme.colors.SUCCESS_LIGHT};
                color: {colored_bg_text};
                font-weight: bold;
            }}
            /* 多分类状态 - 绿色背景（用于多分类模式下已分类的类别）*/
            QPushButton[multi_classified="true"] {{
                border: 1px solid {default_theme.colors.SUCCESS};
                background-color: {default_theme.colors.SUCCESS_LIGHT};
                color: {colored_bg_text};
                font-weight: bold;
            }}
            /* 多分类且当前选中状态 - 蓝色边框，绿色背景 */
            QPushButton[multi_classified="true"]:checked {{
                border: 2px solid {default_theme.colors.PRIMARY};
                background-color: {default_theme.colors.SUCCESS_LIGHT};
                color: {colored_bg_text};
                font-weight: bold;
            }}
            /* 已移除状态 - 红色背景 */
            QPushButton[removed="true"] {{
                border: 1px solid {default_theme.colors.ERROR};
                background-color: {default_theme.colors.ERROR_LIGHT};
                color: {colored_bg_text};
                font-weight: bold;
            }}
            /* 已移除且选中状态 */
            QPushButton[removed="true"]:checked {{
                border: 2px solid {default_theme.colors.PRIMARY};
                background-color: {default_theme.colors.ERROR_LIGHT};
                color: {colored_bg_text};
                font-weight: bold;
            }}
            QLabel {{
                background: transparent;
                border: none;
                font-size: 13px;
                font-weight: inherit;
                color: inherit;
            }}
        """

    @staticmethod
    def get_image_label_style() -> str:
        """图像标签样式"""
        return f"""
            QLabel {{
                border: {default_theme.sizes.BORDER_THIN} solid {default_theme.colors.BORDER_LIGHT};
                background-color: {default_theme.colors.BACKGROUND_SECONDARY};
                border-radius: {default_theme.sizes.RADIUS_SMALL};
            }}
        """

    @staticmethod
    def get_info_button_style() -> str:
        """信息按钮样式"""
        return f"""
            QPushButton {{
                background-color: {default_theme.get_rgba_color(default_theme.colors.BLACK, 0.7)};
                color: {default_theme.colors.TEXT_ON_DARK};
                border: none;
                border-radius: 15px;
                font-size: {default_theme.sizes.FONT_LG};
                font-weight: {default_theme.fonts.WEIGHT_BOLD};
            }}
            QPushButton:hover {{
                background-color: {default_theme.get_rgba_color(default_theme.colors.BLACK, 0.8)};
            }}
            QPushButton:pressed {{
                background-color: {default_theme.get_rgba_color(default_theme.colors.BLACK, 0.9)};
            }}
        """

    @staticmethod
    def get_info_panel_style() -> str:
        """信息面板样式（限定外框选择器，避免子 QFrame/QLabel 继承多余边框与内边距）"""
        return f"""
            QFrame#image_info_panel {{
                background-color: {default_theme.get_rgba_color(default_theme.colors.BLACK, 0.84)};
                border-radius: {default_theme.sizes.RADIUS_MEDIUM};
                border: {default_theme.sizes.BORDER_THIN} solid {default_theme.get_rgba_color(default_theme.colors.WHITE, 0.18)};
            }}
            QFrame#image_info_panel QFrame {{
                background: transparent;
                border: none;
            }}
            QFrame#image_info_panel QFrame#info_title_row {{
                border-bottom: {default_theme.sizes.BORDER_THIN} solid {default_theme.get_rgba_color(default_theme.colors.WHITE, 0.22)};
                margin-bottom: 4px;
            }}
            QFrame#image_info_panel QLabel {{
                color: {default_theme.colors.TEXT_ON_DARK};
                background: transparent;
                border: none;
                font-size: {default_theme.sizes.FONT_SM};
                padding: 2px 4px;
            }}
            QFrame#image_info_panel QLabel#info_title_icon {{
                padding: 0px;
                margin: 0px;
                border: none;
                background: transparent;
            }}
            QFrame#image_info_panel QLabel#info_title {{
                font-size: {default_theme.sizes.FONT_LG};
                font-weight: {default_theme.fonts.WEIGHT_BOLD};
                color: {default_theme.colors.SUCCESS};
                padding: 0px;
                border: none;
            }}
            QFrame#image_info_panel QLabel#info_section_title {{
                color: {default_theme.colors.SUCCESS};
                font-weight: {default_theme.fonts.WEIGHT_BOLD};
                padding: 2px 0px;
            }}
            QFrame#image_info_panel QPushButton {{
                background-color: {default_theme.get_rgba_color(default_theme.colors.SUCCESS, 0.85)};
                color: {default_theme.colors.TEXT_ON_DARK};
                border: none;
                border-radius: {default_theme.sizes.RADIUS_SMALL};
                padding: 5px 10px;
                font-size: {default_theme.sizes.FONT_SM};
                margin: 2px 0px;
            }}
            QFrame#image_info_panel QPushButton:hover {{
                background-color: {default_theme.get_rgba_color(default_theme.colors.SUCCESS, 0.96)};
            }}
            QFrame#image_info_panel QTextEdit {{
                background-color: {default_theme.get_rgba_color(default_theme.colors.WHITE, 0.08)};
                border: 1px solid {default_theme.get_rgba_color(default_theme.colors.WHITE, 0.2)};
                border-radius: {default_theme.sizes.RADIUS_SMALL};
                padding: 4px 6px;
                font-size: {default_theme.sizes.FONT_XS};
                color: {default_theme.colors.TEXT_ON_DARK};
            }}
            QFrame#image_info_panel QTextEdit:focus {{
                border-color: {default_theme.get_rgba_color(default_theme.colors.SUCCESS, 0.7)};
            }}
        """

    @staticmethod
    def get_enhanced_progress_bar_style() -> str:
        """增强进度条样式"""
        return f"""
            QProgressBar {{
                background-color: {default_theme.colors.GRAY_200};
                border: {default_theme.sizes.BORDER_THIN} solid {default_theme.colors.BORDER_LIGHT};
                border-radius: {default_theme.sizes.RADIUS_SMALL};
                text-align: center;
                font-size: {default_theme.sizes.FONT_SM};
                font-weight: {default_theme.fonts.WEIGHT_MEDIUM};
                color: {default_theme.colors.TEXT_PRIMARY};
                min-height: 20px;
                max-height: 20px;
            }}
            QProgressBar::chunk {{
                background: {default_theme.create_gradient(default_theme.colors.PRIMARY, default_theme.colors.PRIMARY_DARK)};
                border-radius: {default_theme.sizes.RADIUS_SMALL};
                margin: 1px;
            }}
            QProgressBar[status="success"]::chunk {{
                background: {default_theme.create_gradient(default_theme.colors.SUCCESS, default_theme.colors.SUCCESS_DARK)};
            }}
            QProgressBar[status="warning"]::chunk {{
                background: {default_theme.create_gradient(default_theme.colors.WARNING, default_theme.colors.WARNING_DARK)};
            }}
            QProgressBar[status="error"]::chunk {{
                background: {default_theme.create_gradient(default_theme.colors.ERROR, default_theme.colors.ERROR_DARK)};
            }}
        """

    @staticmethod
    def get_scroll_area_style() -> str:
        """滚动区域样式"""
        return f"""
            QScrollArea {{
                background-color: {default_theme.colors.BACKGROUND_CARD};
                border: {default_theme.sizes.BORDER_THIN} solid {default_theme.colors.BORDER_LIGHT};
                border-radius: {default_theme.sizes.RADIUS_SMALL};
            }}
            QScrollBar:vertical {{
                background-color: {default_theme.colors.GRAY_100};
                width: 12px;
                border-radius: 6px;
                margin: 0px;
            }}
            QScrollBar::handle:vertical {{
                background-color: {default_theme.colors.GRAY_400};
                border-radius: 6px;
                min-height: 20px;
                margin: 2px;
            }}
            QScrollBar::handle:vertical:hover {{
                background-color: {default_theme.colors.GRAY_500};
            }}
            QScrollBar::handle:vertical:pressed {{
                background-color: {default_theme.colors.GRAY_600};
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                border: none;
                background: none;
                height: 0px;
            }}
            QScrollBar:horizontal {{
                background-color: {default_theme.colors.GRAY_100};
                height: 12px;
                border-radius: 6px;
                margin: 0px;
            }}
            QScrollBar::handle:horizontal {{
                background-color: {default_theme.colors.GRAY_400};
                border-radius: 6px;
                min-width: 20px;
                margin: 2px;
            }}
            QScrollBar::handle:horizontal:hover {{
                background-color: {default_theme.colors.GRAY_500};
            }}
            QScrollBar::handle:horizontal:pressed {{
                background-color: {default_theme.colors.GRAY_600};
            }}
            QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
                border: none;
                background: none;
                width: 0px;
            }}
        """

    @staticmethod
    def get_list_widget_style() -> str:
        """列表组件样式"""
        return f"""
            QListWidget {{
                background-color: {default_theme.colors.BACKGROUND_CARD};
                color: {default_theme.colors.TEXT_PRIMARY};
                border: {default_theme.sizes.BORDER_THIN} solid {default_theme.colors.BORDER_LIGHT};
                border-radius: {default_theme.sizes.RADIUS_SMALL};
                padding: {default_theme.sizes.SPACING_XS};
                font-size: {default_theme.sizes.FONT_MD};
                selection-background-color: {default_theme.colors.PRIMARY_LIGHT};
                selection-color: {default_theme.colors.TEXT_PRIMARY};
                outline: none;
            }}
            QListWidget::item {{
                background-color: transparent;
                border: none;
                border-radius: {default_theme.sizes.RADIUS_SMALL};
                padding: {default_theme.sizes.SPACING_XS} {default_theme.sizes.SPACING_SM};
                margin: 1px;
                min-height: 24px;
            }}
            QListWidget::item:hover {{
                background-color: {default_theme.colors.BACKGROUND_HOVER};
            }}
            QListWidget::item:selected {{
                background-color: {default_theme.colors.PRIMARY_LIGHT};
                color: {default_theme.colors.TEXT_PRIMARY};
            }}
            QListWidget::item:selected:active {{
                background-color: {default_theme.colors.PRIMARY};
                color: {default_theme.colors.TEXT_ON_PRIMARY};
            }}
        """

    @staticmethod
    def get_status_label_style() -> str:
        """状态标签样式"""
        return f"""
            QLabel {{
                background-color: {default_theme.colors.GRAY_100};
                color: {default_theme.colors.TEXT_SECONDARY};
                border: {default_theme.sizes.BORDER_THIN} solid {default_theme.colors.BORDER_LIGHT};
                border-radius: {default_theme.sizes.RADIUS_SMALL};
                padding: {default_theme.sizes.SPACING_XS} {default_theme.sizes.SPACING_SM};
                font-size: {default_theme.sizes.FONT_SM};
                font-weight: {default_theme.fonts.WEIGHT_MEDIUM};
            }}
            QLabel[status="success"] {{
                background-color: {default_theme.colors.SUCCESS_LIGHT};
                color: {default_theme.colors.SUCCESS_DARK};
                border-color: {default_theme.colors.SUCCESS};
            }}
            QLabel[status="warning"] {{
                background-color: {default_theme.colors.WARNING_LIGHT};
                color: {default_theme.colors.WARNING_DARK};
                border-color: {default_theme.colors.WARNING};
            }}
            QLabel[status="error"] {{
                background-color: {default_theme.colors.ERROR_LIGHT};
                color: {default_theme.colors.ERROR_DARK};
                border-color: {default_theme.colors.ERROR};
            }}
            QLabel[status="info"] {{
                background-color: {default_theme.colors.PRIMARY_LIGHT};
                color: {default_theme.colors.PRIMARY_DARK};
                border-color: {default_theme.colors.PRIMARY};
            }}
        """

    @staticmethod
    def get_separator_style() -> str:
        """分隔线样式"""
        return f"""
            QFrame[frameShape="4"] {{  /* HLine */
                color: {default_theme.colors.BORDER_LIGHT};
                background-color: {default_theme.colors.BORDER_LIGHT};
                height: 1px;
                border: none;
                margin: {default_theme.sizes.SPACING_SM} 0;
            }}
            QFrame[frameShape="5"] {{  /* VLine */
                color: {default_theme.colors.BORDER_LIGHT};
                background-color: {default_theme.colors.BORDER_LIGHT};
                width: 1px;
                border: none;
                margin: 0 {default_theme.sizes.SPACING_SM};
            }}
        """

    @staticmethod
    def get_custom_rename_dialog_style() -> str:
        """自定义重命名对话框样式"""
        return f"""
            {DialogStyles.get_base_dialog_style()}
            {DialogStyles.get_form_dialog_style()}
            {ButtonStyles.get_primary_button_style()}
            {ButtonStyles.get_secondary_button_style("cancelButton")}
        """

    @staticmethod
    def get_context_menu_style() -> str:
        """右键菜单样式"""
        return f"""
            QMenu {{
                background-color: {default_theme.colors.BACKGROUND_CARD};
                color: {default_theme.colors.TEXT_PRIMARY};
                border: {default_theme.sizes.BORDER_THIN} solid {default_theme.colors.BORDER_MEDIUM};
                border-radius: {default_theme.sizes.RADIUS_MEDIUM};
                padding: {default_theme.sizes.SPACING_XS};
            }}
            QMenu::item {{
                background-color: transparent;
                padding: {default_theme.sizes.SPACING_SM} {default_theme.sizes.SPACING_LG};
                border-radius: {default_theme.sizes.RADIUS_SMALL};
                margin: 1px;
            }}
            QMenu::item:selected {{
                background-color: {default_theme.colors.PRIMARY_LIGHT};
                color: {default_theme.colors.PRIMARY_DARK};
            }}
            QMenu::item:disabled {{
                color: {default_theme.colors.TEXT_DISABLED};
            }}
            QMenu::separator {{
                height: 1px;
                background-color: {default_theme.colors.BORDER_LIGHT};
                margin: {default_theme.sizes.SPACING_XS} {default_theme.sizes.SPACING_SM};
            }}
            QMenu {{
                icon-size: 20px 20px;
            }}
            QMenu::icon {{
                width: 20px;
                height: 20px;
                padding-left: 4px;
            }}
            QMenu::indicator {{
                width: 16px;
                height: 16px;
                border: 2px solid {default_theme.colors.BORDER_MEDIUM};
                border-radius: 3px;
                background-color: {default_theme.colors.BACKGROUND_CARD};
                margin-left: 6px;
                margin-right: 10px;
            }}
            QMenu::indicator:non-exclusive:checked {{
                background-color: {default_theme.colors.PRIMARY};
                border-color: {default_theme.colors.PRIMARY_DARK};
                image: none;
            }}
            QMenu::indicator:non-exclusive:unchecked {{
                background-color: {default_theme.colors.BACKGROUND_CARD};
                border-color: {default_theme.colors.BORDER_MEDIUM};
            }}
        """


# 组件样式快捷方法
def apply_category_button_style(button):
    """为类别按钮应用样式"""
    button.setStyleSheet(WidgetStyles.get_category_button_style())


def apply_enhanced_image_label_style(label):
    """为增强图像标签应用样式"""
    label.setStyleSheet(WidgetStyles.get_image_label_style())


def apply_info_panel_style(panel):
    """为信息面板应用样式"""
    panel.setStyleSheet(WidgetStyles.get_info_panel_style())


def apply_progress_bar_style(progress_bar, status="normal"):
    """为进度条应用样式"""
    if status != "normal":
        progress_bar.setProperty("status", status)
    progress_bar.setStyleSheet(WidgetStyles.get_enhanced_progress_bar_style())


def apply_status_label_style(label, status="normal"):
    """为状态标签应用样式"""
    if status != "normal":
        label.setProperty("status", status)
    label.setStyleSheet(WidgetStyles.get_status_label_style())


def apply_list_widget_style(list_widget):
    """为列表组件应用样式"""
    combined_style = f"""
        {WidgetStyles.get_list_widget_style()}
        {WidgetStyles.get_scroll_area_style()}
    """
    list_widget.setStyleSheet(combined_style)


def apply_scroll_area_style(scroll_area):
    """为滚动区域应用样式"""
    scroll_area.setStyleSheet(WidgetStyles.get_scroll_area_style())
