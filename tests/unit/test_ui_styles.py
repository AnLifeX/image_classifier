"""统一 UI 设计系统的尺寸、角色和弹窗入口测试。"""

import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog,
    QLineEdit,
    QMainWindow,
    QVBoxLayout,
    QMessageBox,
    QPushButton,
    QLabel,
    QTabWidget,
    QTextBrowser,
    QToolButton,
    QSizePolicy,
    QWidget,
)

from ui.components.dialog_utils import (
    ThemedMessageBox,
    configure_dialog,
    style_button,
    style_icon_button,
)
from ui.components.styles import ToolbarStyles, default_theme


@pytest.mark.parametrize(
    ("size", "expected_height"),
    [
        ("compact", 32),
        ("standard", 36),
        ("large", 40),
    ],
)
def test_button_sizes_are_deterministic(qapp, size, expected_height):
    """所有普通页面按钮只能使用统一的三档高度。"""
    button = QPushButton("测试")
    style_button(button, "primary", size)

    assert button.height() == expected_height
    assert button.minimumWidth() == default_theme.sizes.BUTTON_MIN_WIDTH_PX
    assert button.property("uiRole") == "primary"
    assert button.property("uiSize") == size


@pytest.mark.parametrize(
    "variant",
    ["primary", "secondary", "danger", "success", "ghost"],
)
def test_button_semantic_variants_share_one_style_system(qapp, variant):
    button = QPushButton("测试")
    style_button(button, variant)

    assert button.property("uiRole") == variant
    assert "QPushButton[uiRole=" in button.styleSheet()
    assert button.height() == 36


def test_icon_button_uses_compact_square_variant(qapp):
    button = QPushButton("+")

    style_icon_button(button)

    assert (button.width(), button.height()) == (32, 32)
    assert button.minimumWidth() == 32
    assert button.property("uiKind") == "icon"
    assert button.property("uiRole") == "ghost"


def test_main_toolbar_uses_theme_tokens_without_legacy_gradient():
    style = ToolbarStyles.get_main_toolbar_style()

    assert default_theme.colors.PRIMARY in style
    assert default_theme.colors.BORDER_LIGHT in style
    # Qt 的 QSS 高度不包含 1px 上下边框，30px 内容盒最终为 32px。
    assert "min-height: 30px" in style
    assert "qlineargradient" not in style


def test_dialog_layout_uses_shared_spacing(qapp):
    dialog = QDialog()
    layout = QVBoxLayout(dialog)

    configure_dialog(dialog, layout)

    margins = layout.contentsMargins()
    assert (margins.left(), margins.top(), margins.right(), margins.bottom()) == (
        24,
        24,
        24,
        24,
    )
    assert layout.spacing() == 16
    assert default_theme.colors.BACKGROUND_PRIMARY in dialog.styleSheet()


def test_themed_message_box_assigns_button_roles(qtbot):
    box = ThemedMessageBox()
    qtbot.addWidget(box)
    confirm = box.addButton("继续", QMessageBox.ButtonRole.AcceptRole)
    cancel = box.addButton("删除", QMessageBox.ButtonRole.DestructiveRole)

    box.show()
    qtbot.waitUntil(lambda: box.isVisible(), timeout=1000)

    assert confirm.property("uiRole") == "primary"
    assert cancel.property("uiRole") == "danger"
    assert confirm.height() == 36
    assert cancel.height() == 36
    box.close()


def test_themed_message_box_does_not_expand_icon_column(qtbot):
    """消息框图标不能继承正文最小宽度而制造大块左侧空白。"""
    box = ThemedMessageBox()
    qtbot.addWidget(box)
    box.setIcon(QMessageBox.Icon.Question)
    box.setText("确定要清除SMB/NAS网络路径的图片缓存吗？")
    box.setInformativeText("这将删除本地缓存目录中的所有文件。")
    box.addButton("是", QMessageBox.ButtonRole.YesRole)
    box.addButton("否", QMessageBox.ButtonRole.NoRole)

    box.show()
    qtbot.waitUntil(lambda: box.isVisible(), timeout=1000)

    icon_label = box.findChild(QLabel, "qt_msgboxex_icon_label")
    text_label = box.findChild(QLabel, "qt_msgbox_label")
    assert icon_label is not None
    assert text_label is not None
    assert icon_label.minimumWidth() < 100
    assert icon_label.width() < text_label.width()
    assert icon_label.pixmap() is not None
    assert icon_label.width() >= icon_label.pixmap().deviceIndependentSize().width()
    assert text_label.x() - icon_label.geometry().right() < 40
    box.close()


def test_themed_message_box_wraps_long_text(qtbot):
    box = ThemedMessageBox()
    qtbot.addWidget(box)
    box.setIcon(QMessageBox.Icon.Question)
    box.setText(
        "精度优先模型在当前 CPU 版本中首次处理大量旧标注时可能明显较慢，"
        "完成初始化后可以直接复用项目模型。"
    )

    box.show()
    qtbot.waitUntil(lambda: box.isVisible(), timeout=1000)

    text_label = box.findChild(QLabel, "qt_msgbox_label")
    assert text_label is not None
    assert text_label.wordWrap()
    assert box.minimumWidth() >= 560
    assert text_label.maximumWidth() == 560
    box.close()


def test_themed_message_box_reserves_space_for_long_file_name(qtbot):
    box = ThemedMessageBox()
    qtbot.addWidget(box)
    box.setIcon(QMessageBox.Icon.Question)
    box.setText(
        "085326ac-c47a-4764-846a-839edddb4982_340200000000000001.jpg\n\n"
        "已存在且内容相同，是否覆盖？"
    )

    box.show()
    qtbot.waitUntil(lambda: box.isVisible(), timeout=1000)

    text_label = box.findChild(QLabel, "qt_msgbox_label")
    assert text_label is not None
    file_name_width = text_label.fontMetrics().horizontalAdvance(
        text_label.text().splitlines()[0]
    )
    assert text_label.width() >= min(file_name_width, 560)
    assert text_label.height() >= text_label.sizeHint().height()
    box.close()


def test_themed_message_box_can_style_standard_yes_as_danger(qtbot):
    box = ThemedMessageBox()
    qtbot.addWidget(box)
    box.setText("确认永久删除这个类别目录吗？")
    box.setStandardButtons(
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
    )
    box.set_destructive()

    box.show()
    qtbot.waitUntil(lambda: box.isVisible(), timeout=1000)

    assert box.button(QMessageBox.StandardButton.Yes).property("uiRole") == "danger"
    assert box.button(QMessageBox.StandardButton.No).property("uiRole") == "secondary"
    assert box.button(QMessageBox.StandardButton.Yes).height() == 36
    assert box.button(QMessageBox.StandardButton.No).height() == 36
    box.close()


def test_category_delete_confirmation_uses_top_level_parent(qtbot):
    """类别按钮的局部 QSS 不应级联污染删除确认框。"""
    from ui.components.widgets.category_button import CategoryButton

    window = QMainWindow()
    container = QWidget(window)
    window.setCentralWidget(container)
    button = CategoryButton(
        "测试类别",
        SimpleNamespace(category_shortcuts={}),
        parent=container,
    )
    qtbot.addWidget(window)
    captured = []

    def create_box(parent):
        box = ThemedMessageBox(parent)
        captured.append(box)
        return box

    with patch(
        "ui.components.widgets.category_button.ThemedMessageBox",
        side_effect=create_box,
    ), patch.object(
        ThemedMessageBox,
        "exec",
        return_value=QMessageBox.StandardButton.No,
    ):
        button.delete_category()

    assert len(captured) == 1
    assert captured[0].parentWidget() is window


def test_panel_header_buttons_share_compact_size(qtbot):
    from ui._main_window.panels.category_panel import CategoryPanel
    from ui._main_window.panels.image_view_panel import ImageViewPanel

    category_panel = CategoryPanel(SimpleNamespace(sort_ascending=True))
    image_panel = ImageViewPanel()
    qtbot.addWidget(category_panel)
    qtbot.addWidget(image_panel)

    buttons = [
        category_panel.sort_direction_button,
        category_panel.sort_button,
        category_panel.add_button,
        image_panel.delete_button,
    ]
    assert all((button.width(), button.height()) == (32, 32) for button in buttons)
    assert all(button.property("uiKind") == "icon" for button in buttons)
    assert image_panel.delete_button.property("uiRole") == "danger"


def test_ai_removal_suggestion_requires_delete_confirmation(qtbot):
    from ui._main_window.panels.category_panel import CategoryPanel

    category_panel = CategoryPanel(SimpleNamespace(sort_ascending=True))
    qtbot.addWidget(category_panel)

    category_panel.show_ai_prediction(
        category="建议移除",
        similarity=0.73,
        uncertain=False,
        latency_ms=25.0,
        provider="CPU",
        alternatives=["1. 建议移除（相似度 73%）"],
        is_removal=True,
    )

    assert "Delete确认" in category_panel.ai_suggestion_label.text()
    assert "相似度 73%" in category_panel.ai_suggestion_label.text()
    assert "Enter确认" not in category_panel.ai_suggestion_label.text()
    assert category_panel.ai_suggestion_label.property("tone") == "warning"


def test_image_preview_prediction_overlay_animates_and_renders_result(qtbot):
    from ui._main_window.panels.image_view_panel import ImageViewPanel

    panel = ImageViewPanel()
    qtbot.addWidget(panel)
    panel.resize(800, 600)
    panel.show()

    panel.show_prediction_loading("自动预测中，请稍候…")
    qtbot.waitUntil(lambda: panel.prediction_loading, timeout=1000)
    first_frame = panel.prediction_loading_icon.text()
    qtbot.waitUntil(
        lambda: panel.prediction_loading_icon.text() != first_frame,
        timeout=1000,
    )

    panel.show_prediction_result(
        "AI 建议 · 白色车位内",
        "相似度 72% · CPU 35ms · Enter 确认",
        ["1. 白色车位内（相似度 72%）"],
        "ready",
    )

    assert not panel.prediction_loading
    assert panel.prediction_result_card.isVisible()
    assert "白色车位内" in panel.prediction_result_title.text()
    assert "Enter 确认" in panel.prediction_result_detail.text()

    panel.clear_prediction_overlay()
    assert not panel.prediction_result_card.isVisible()


def test_ai_prediction_toast_is_centered_in_image_preview(qtbot):
    from ui._main_window.panels.image_view_panel import ImageViewPanel
    from ui.components.toast import Toast

    panel = ImageViewPanel()
    qtbot.addWidget(panel)
    panel.resize(800, 600)
    panel.show()
    qtbot.wait(20)

    with patch.object(Toast, "_should_show_toast", return_value=True):
        panel.show_prediction_toast("AI 建议：站立", duration=5000)

    viewport = panel.image_scroll_area.viewport()
    toast = viewport._toast
    assert toast.parent() is viewport
    assert toast.y() == 20
    assert abs(toast.x() - (viewport.width() - toast.width()) // 2) <= 1


def test_settings_only_styles_business_buttons(qtbot):
    from ui.dialogs.settings.settings_dialog import SettingsDialog

    dialog = SettingsDialog()
    qtbot.addWidget(dialog)

    for button in dialog.findChildren(QPushButton):
        if button.property("uiControlPart"):
            assert button.property("uiRole") is None
            assert button.height() < 32
            continue
        expected_height = 32 if button.objectName() == "iconButton" else 36
        assert button.height() == expected_height
        assert button.property("uiRole") in {
            "primary",
            "secondary",
            "danger",
            "success",
            "ghost",
        }


def test_settings_zoom_spinboxes_do_not_clip_numbers(qtbot):
    from ui.dialogs.settings.settings_dialog import SettingsDialog

    dialog = SettingsDialog()
    dialog.resize(900, 760)
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitUntil(lambda: dialog.isVisible(), timeout=1000)

    for spinbox in (dialog.zoom_max_spinbox, dialog.zoom_min_spinbox):
        line_edit = spinbox.findChild(QLineEdit)
        assert (spinbox.height(), spinbox.minimumHeight(), spinbox.maximumHeight()) == (
            32,
            32,
            32,
        )
        assert line_edit.height() >= line_edit.fontMetrics().height()
        assert "QDoubleSpinBox QLineEdit" in spinbox.styleSheet()


def test_settings_only_exposes_update_proxy(qtbot):
    from ui.dialogs.settings.settings_dialog import SettingsDialog

    dialog = SettingsDialog()
    qtbot.addWidget(dialog)

    assert hasattr(dialog, "update_proxy_input")
    assert not hasattr(dialog, "check_update_btn")
    assert not hasattr(dialog, "auto_update_switch")
    assert not hasattr(dialog, "endpoint_input")
    assert not hasattr(dialog, "token_input")
    button_texts = {button.text() for button in dialog.findChildren(QPushButton)}
    assert "检查更新" not in button_texts


def test_settings_uses_compact_info_buttons_for_feature_help(qtbot):
    from ui.dialogs.settings.settings_dialog import SettingsDialog

    dialog = SettingsDialog()
    qtbot.addWidget(dialog)

    info_buttons = dialog.findChildren(QToolButton, "infoButton")
    assert len(info_buttons) == 6
    assert all(button.toolTip() for button in info_buttons)
    assert all(len(button.toolTip()) <= 50 for button in info_buttons)
    assert all((button.width(), button.height()) == (18, 18) for button in info_buttons)

    with patch(
        "ui.dialogs.settings.settings_dialog.QToolTip.showText"
    ) as show_tooltip:
        info_buttons[0].click()

    show_tooltip.assert_called_once()


def test_settings_hides_inline_descriptions_and_proxy_placeholder(qtbot):
    from ui.dialogs.settings.settings_dialog import SettingsDialog

    dialog = SettingsDialog()
    qtbot.addWidget(dialog)

    visible_text = "\n".join(label.text() for label in dialog.findChildren(QLabel))
    assert dialog.update_proxy_input.placeholderText() == ""
    assert "留空时直接连接 GitHub" not in visible_text
    assert "预热功能会在打开网络目录时" not in visible_text
    assert "建议开启循环翻页" not in visible_text
    assert "约增加预热时间" not in visible_text
    assert "关闭程序时保存窗口位置和大小" not in visible_text


def test_settings_normalizes_and_saves_clash_proxy(qtbot):
    from ui.dialogs.settings.settings_dialog import SettingsDialog

    dialog = SettingsDialog()
    qtbot.addWidget(dialog)
    fake_config = SimpleNamespace(update_proxy="")
    dialog.app_config = fake_config
    dialog.update_proxy_input.setText("127.0.0.1:7890")

    with patch("ui.dialogs.settings.settings_dialog.toast_success") as toast:
        dialog.save_update_proxy()

    assert fake_config.update_proxy == "http://127.0.0.1:7890"
    assert dialog.update_proxy_input.text() == "http://127.0.0.1:7890"
    toast.assert_called_once_with(dialog, "更新代理已保存")


def test_ui_code_does_not_bypass_themed_message_box():
    """业务 UI 不得重新引入系统原生消息框入口。"""
    ui_root = Path(__file__).resolve().parents[2] / "ui"
    violations = []
    direct_constructor = re.compile(r"(?<!Themed)QMessageBox\s*\(")
    static_call = re.compile(
        r"QMessageBox\.(information|warning|critical|question)\s*\("
    )
    for path in ui_root.rglob("*.py"):
        if path.name == "dialog_utils.py":
            continue
        source = path.read_text(encoding="utf-8")
        if direct_constructor.search(source) or static_call.search(source):
            violations.append(str(path.relative_to(ui_root)))

    assert violations == []


def test_help_contact_metadata_uses_current_brand():
    from _version_ import CONTACT_INFO

    assert CONTACT_INFO == {
        "support_email": "admin@anlife.top",
        "company": "anlife",
        "copyright_year": "2024",
    }


def test_help_dialog_has_compact_about_page_without_version_history(qtbot):
    from _version_ import __version__
    from ui.dialogs.help_dialog import TabbedHelpDialog

    dialog = TabbedHelpDialog(__version__)
    qtbot.addWidget(dialog)

    tab_widget = dialog.findChild(QTabWidget)
    about_tab = tab_widget.widget(3)
    about_text = about_tab.findChild(QTextBrowser).toPlainText()
    hero = about_tab.findChild(QWidget, "aboutHero")
    logo = about_tab.findChild(QLabel, "aboutLogo")
    app_name = about_tab.findChild(QLabel, "aboutAppName")

    assert dialog.layout().count() == 1
    assert hero.height() == 164
    assert hero.sizePolicy().verticalPolicy() == QSizePolicy.Policy.Fixed
    assert app_name.text() == "图片分类工具"
    assert app_name.alignment() == Qt.AlignmentFlag.AlignCenter
    assert logo.pixmap() is not None
    assert logo.pixmap().width() == 52
    assert "主要功能" in about_text
    assert "版本发展历程" not in about_text
    assert "更新日志" not in about_text


def test_help_templates_use_current_feature_names():
    html_root = Path(__file__).resolve().parents[2] / "assets" / "html"
    rendered_help = "\n".join(
        (html_root / name).read_text(encoding="utf-8")
        for name in ("quick_start.html", "user_guide.html", "faq.html", "about.html")
    )

    assert "新增类别" not in rendered_help
    assert "点击右下角版本号可打开更新中心" in rendered_help
    assert "版本发展历程" not in rendered_help


def test_statistics_progress_colors_use_brand_blue_and_success_green(qtbot):
    from ui.components.widgets.statistics_panel import StatisticsPanel
    from ui.components.styles.theme import default_theme

    panel = StatisticsPanel()
    qtbot.addWidget(panel)
    c = default_theme.colors

    assert StatisticsPanel._progress_colors(0) == (c.GRAY_300, c.GRAY_400)
    assert StatisticsPanel._progress_colors(15) == (c.PRIMARY, c.PRIMARY_DARK)
    assert StatisticsPanel._progress_colors(60) == (c.PRIMARY, c.PRIMARY_DARK)
    assert StatisticsPanel._progress_colors(99) == (c.PRIMARY, c.PRIMARY_DARK)
    assert StatisticsPanel._progress_colors(100) == (c.SUCCESS, c.SUCCESS_DARK)


def test_image_view_panel_empty_state_and_folder_drop_extraction(qtbot, tmp_path):
    from PyQt6.QtCore import QMimeData, QUrl
    from PyQt6.QtGui import QPixmap
    from ui._main_window.panels.image_view_panel import ImageViewPanel

    panel = ImageViewPanel()
    qtbot.addWidget(panel)
    panel.resize(900, 620)
    panel.show()

    assert panel.empty_state_card.isVisible()
    assert not panel.image_label.info_button.isVisible()
    assert not panel.recent_dirs_container.isVisible()

    # 配置多个最近目录后在空状态卡片内展示“最近打开”列表（最多 5 条）
    dirs = []
    for i in range(6):
        d = tmp_path / f"dataset_batch_{i + 1}"
        d.mkdir()
        dirs.append(str(d))
    panel.set_empty_state(True, recent_dirs=dirs)
    assert panel.recent_dirs_container.isVisible()
    assert len(panel._recent_row_buttons) == 5
    first_btn, _, first_missing = panel._recent_row_buttons[0]
    assert "dataset_batch_1" in first_btn.text()
    assert first_missing is False

    last_dir = Path(dirs[0])
    # 点击最近目录项应发射打开信号
    opened = []
    panel.reopen_last_directory_requested.connect(opened.append)
    first_btn.click()
    assert opened == [str(last_dir)]

    # 失效目录应保留原路径、标注“已失效”徽章，并允许点击右侧 × 手动移除
    missing_dir = str(tmp_path / "removed_folder_xyz")
    panel.set_empty_state(True, recent_dirs=[missing_dir, str(last_dir)])
    missing_btn, missing_raw, is_missing = panel._recent_row_buttons[0]
    assert missing_raw == missing_dir
    assert is_missing is True
    assert missing_btn.property("missing") is True
    assert "removed_folder_xyz" in missing_btn.text()
    badges = panel.recent_dirs_container.findChildren(QLabel, "preview_recent_missing_badge")
    assert len(badges) == 1
    assert badges[0].text() == "已失效"

    removed = []
    panel.remove_recent_directory_requested.connect(removed.append)
    remove_btns = panel.recent_dirs_container.findChildren(QPushButton, "preview_recent_remove_button")
    assert len(remove_btns) == 2
    remove_btns[0].click()
    assert removed == [missing_dir]

    # 拖放目录或目录内文件均能解析到目标文件夹
    mime_dir = QMimeData()
    mime_dir.setUrls([QUrl.fromLocalFile(str(last_dir))])
    assert ImageViewPanel._extract_dropped_directory(mime_dir) == str(last_dir)

    sample_file = last_dir / "pic.png"
    sample_file.write_bytes(b"png")
    mime_file = QMimeData()
    mime_file.setUrls([QUrl.fromLocalFile(str(sample_file))])
    assert ImageViewPanel._extract_dropped_directory(mime_file) == str(last_dir)

    # 加载图片后自动隐藏空状态卡片并显示信息按钮
    pm = QPixmap(64, 64)
    panel.set_image(pm)
    assert not panel.empty_state_card.isVisible()
    assert panel.image_label.info_button.isVisible()


def test_info_panel_labels_survive_repeated_theme_toggles(qtbot):
    """明暗主题来回切换时，图片信息浮层子标签不应被主窗口 apply_theme 覆写为深黑字。"""
    import logging
    from PyQt6.QtWidgets import QMainWindow
    from ui._main_window.panels.image_view_panel import ImageViewPanel
    from ui.components.styles.theme import default_theme
    from ui.main_window import ImageClassifier

    class _ThemeHarness(ImageClassifier):
        def __init__(self):
            QMainWindow.__init__(self)
            self.logger = logging.getLogger("info-panel-theme-test")
            self.image_view_panel = ImageViewPanel(self)
            self.image_label = self.image_view_panel.get_image_label()
            self.setCentralWidget(self.image_view_panel)

        def closeEvent(self, event):
            event.accept()

    win = _ThemeHarness()
    qtbot.addWidget(win)
    win.image_label.create_info_panel()
    assert win.image_label.info_panel.objectName() == "image_info_panel"

    original_theme = default_theme.get_current_theme()
    try:
        for theme_name in ("light", "dark", "light", "dark"):
            default_theme.set_theme(theme_name)
            ImageClassifier.apply_theme(win)

        for lbl in win.image_label.info_panel.findChildren(QLabel):
            assert lbl.styleSheet() == ""
            assert not lbl.property("uiAutoThemeColor")
    finally:
        default_theme.set_theme(original_theme)


def test_app_config_recent_directories_cap_dedup_and_prune(tmp_path):
    import logging
    from utils.app_config import AppConfig

    cfg = object.__new__(AppConfig)
    cfg.logger = logging.getLogger("recent-dirs-test")
    cfg._config_file = tmp_path / "app_config.json"
    cfg._config = cfg._get_default_config()

    existing_dirs = []
    for i in range(6):
        d = tmp_path / f"dir_{i}"
        d.mkdir()
        existing_dirs.append(str(d))
        cfg.add_recent_directory(str(d))

    # 最多保留 5 条，且最新的在前
    assert len(cfg.recent_directories) == 5
    assert cfg.recent_directories[0] == existing_dirs[-1]
    assert existing_dirs[0] not in cfg.recent_directories

    # 重复添加已有目录应置顶而不重复
    cfg.add_recent_directory(existing_dirs[2])
    assert cfg.recent_directories[0] == existing_dirs[2]
    assert len(cfg.recent_directories) == 5

    # 删除某个本地目录后，prune 应自动将其移除并保留其余有效目录与网络 UNC 路径
    deleted = Path(existing_dirs[2])
    deleted.rmdir()
    cfg.add_recent_directory(r"\\nas\share\dataset")
    pruned = cfg.prune_missing_local_directories()
    assert str(deleted) not in pruned
    assert r"\\nas\share\dataset" in pruned
    assert cfg.last_opened_directory == r"\\nas\share\dataset"


def test_clamp_dialog_to_screen_fits_short_secondary_screen(qtbot):
    from PyQt6.QtCore import QRect
    from PyQt6.QtWidgets import QDialog, QVBoxLayout
    from ui.components.dialog_utils import clamp_dialog_to_screen, configure_dialog

    dialog = QDialog()
    layout = QVBoxLayout(dialog)
    configure_dialog(dialog, layout)
    qtbot.addWidget(dialog)

    assert hasattr(dialog, "_screen_clamp_filter")

    dialog.resize(1400, 960)
    dialog.move(2200, 900)
    short_screen = QRect(1920, 0, 1280, 680)
    clamp_dialog_to_screen(dialog, short_screen)

    assert dialog.width() <= short_screen.width() - 48
    assert dialog.height() <= short_screen.height() - 48
    assert dialog.x() >= short_screen.left()
    assert dialog.y() >= short_screen.top()
    assert dialog.x() + dialog.width() <= short_screen.right() + 1
    assert dialog.y() + dialog.height() <= short_screen.bottom() + 1


def test_toolbar_mode_buttons_render_icon_text_pills_with_semantic_roles(qtbot):
    import logging
    from unittest.mock import Mock
    from PyQt6.QtWidgets import QMainWindow, QToolBar
    from ui.main_window import ImageClassifier

    class _Harness(ImageClassifier):
        def __init__(self):
            QMainWindow.__init__(self)
            self.logger = logging.getLogger("pill-btn-test")
            self.is_copy_mode = True
            self.is_multi_category = False
            self.classified_images = {}
            self.removed_images = set()
            self._save_state_sync = Mock()

        def closeEvent(self, event):
            event.accept()

    win = _Harness()
    qtbot.addWidget(win)
    tb = QToolBar(win)

    ImageClassifier.create_mode_button(win, tb)
    ImageClassifier.create_category_mode_button(win, tb)

    assert win.mode_button.text() == "复制"
    assert not win.mode_button.icon().isNull()
    assert win.mode_button.property("uiRole") == "secondary"
    assert win.category_mode_button.text() == "单类"
    assert not win.category_mode_button.icon().isNull()
    assert win.category_mode_button.property("uiRole") == "secondary"

    win.is_multi_category = True
    ImageClassifier.update_category_mode_button(win)
    assert win.category_mode_button.text() == "多类"
    assert not win.category_mode_button.icon().isNull()
    assert win.category_mode_button.property("uiRole") == "primary"


def test_add_categories_dialog_supports_ctrl_enter_and_ctrl_shift_enter_shortcuts(
    qtbot, tmp_path
):
    from PyQt6.QtGui import QKeySequence
    from PyQt6.QtWidgets import QWidget
    from ui.dialogs.add_categories_dialog import AddCategoriesDialog

    class _ParentStub(QWidget):
        def __init__(self, img_dir: Path):
            super().__init__()
            self.current_dir = img_dir
            self.config = None

        def load_categories(self):
            pass

        def update_category_buttons(self):
            pass

    img_dir = tmp_path / "images"
    img_dir.mkdir()
    parent = _ParentStub(img_dir)
    qtbot.addWidget(parent)

    dialog = AddCategoriesDialog(set(), parent)
    qtbot.addWidget(dialog)

    assert "Ctrl+Enter" in dialog.add_btn.text()
    assert "Ctrl+Shift+Enter" in dialog.continue_btn.text()
    assert "Esc" in dialog.cancel_btn.text()

    registered = {sc.key().toString() for sc in dialog._shortcuts}
    assert QKeySequence("Ctrl+Return").toString() in registered
    assert QKeySequence("Ctrl+Shift+Return").toString() in registered

    # 验证添加并继续快捷键触发后创建目录并清空输入框
    dialog.edit.setPlainText("猫")
    sc_continue = next(
        sc for sc in dialog._shortcuts
        if sc.key() == QKeySequence("Ctrl+Shift+Return")
    )
    sc_continue.activated.emit()
    assert (tmp_path / "猫").is_dir()
    assert dialog.edit.toPlainText() == ""

    # 验证添加快捷键触发后创建目录并接受对话框
    dialog.edit.setPlainText("狗")
    sc_add = next(
        sc for sc in dialog._shortcuts
        if sc.key() == QKeySequence("Ctrl+Return")
    )
    sc_add.activated.emit()
    assert (tmp_path / "狗").is_dir()
    assert dialog.result() == QDialog.DialogCode.Accepted


def test_help_templates_document_new_shortcuts():
    html_root = Path(__file__).resolve().parents[2] / "assets" / "html"
    quick = (html_root / "quick_start.html").read_text(encoding="utf-8")
    guide = (html_root / "user_guide.html").read_text(encoding="utf-8")
    faq = (html_root / "faq.html").read_text(encoding="utf-8")

    for key in ("Ctrl+O", "Ctrl+Z", "Ctrl+N", "Ctrl+Enter", "Ctrl+Shift+Enter", "Ctrl+K", "F1"):
        assert key in quick
        assert key in guide
        assert key in faq


def test_settings_theme_uses_sliding_segmented_control(qtbot):
    from ui.components.widgets.segmented_control import SegmentedControl
    from ui.dialogs.settings.settings_dialog import SettingsDialog

    dialog = SettingsDialog()
    qtbot.addWidget(dialog)

    assert isinstance(dialog.theme_combo, SegmentedControl)
    assert dialog.theme_combo.count() == 3
    assert isinstance(dialog.log_level_combo, SegmentedControl)
    assert dialog.log_level_combo.count() == 4
    assert isinstance(dialog.toast_level_combo, SegmentedControl)
    assert dialog.toast_level_combo.count() == 3

    received = []
    dialog.theme_combo.currentIndexChanged.connect(received.append)
    target = 1 if dialog.theme_combo.currentIndex() != 1 else 0
    dialog.theme_combo.setCurrentIndex(target, animate=False)
    assert dialog.theme_combo.currentIndex() == target
    assert received == [target]



