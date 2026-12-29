"""Toast 动态跟随父组件缩放与工具栏模式按钮静默初始化测试。"""

import logging
from unittest.mock import Mock, patch

from PyQt6.QtWidgets import QMainWindow, QToolBar, QWidget

from ui.components.toast import Toast, ToastPosition, toast_info
from ui.main_window import ImageClassifier


class ModeButtonHarness(ImageClassifier):
    """仅初始化模式按钮测试所需的最小主窗口替身。"""

    def __init__(self, is_copy_mode: bool = True):
        QMainWindow.__init__(self)
        self.logger = logging.getLogger("mode-button-test")
        self.is_copy_mode = is_copy_mode
        self.is_multi_category = False
        self.classified_images = {}
        self.removed_images = set()
        self._save_state_sync = Mock()

    def closeEvent(self, event):
        event.accept()


def test_create_mode_button_initializes_silently_and_toasts_on_click(qtbot):
    """启动构建工具栏时不应弹出模式切换 Toast，仅在用户点击切换时弹出。"""
    window = ModeButtonHarness(is_copy_mode=True)
    qtbot.addWidget(window)
    toolbar = QToolBar(window)

    with patch("ui.main_window.toast_info") as mock_toast:
        ImageClassifier.create_mode_button(window, toolbar)
        mock_toast.assert_not_called()

    window._save_state_sync.assert_not_called()
    assert window.mode_button.text() == "复制"
    assert not window.mode_button.icon().isNull()
    assert window.mode_button.property("uiRole") == "secondary"
    assert "复制模式" in window.mode_button.toolTip()

    with patch("ui.main_window.toast_info") as mock_toast:
        window.mode_button.click()
        mock_toast.assert_called_once_with(window, "已切换到移动模式")

    assert window.is_copy_mode is False
    assert window.mode_button.text() == "移动"
    assert not window.mode_button.icon().isNull()
    assert window.mode_button.property("uiRole") == "danger"


def test_toast_repositions_when_parent_resizes_or_maximizes(qtbot):
    """Toast 在初始小窗口创建后，父窗口放大/最大化时应自动重算并保持水平居中。"""
    parent = QWidget()
    qtbot.addWidget(parent)
    parent.resize(1024, 600)
    parent.show()

    with patch.object(Toast, "_should_show_toast", return_value=True):
        toast = toast_info(
            parent,
            "已切换到复制模式",
            duration=5000,
            position=ToastPosition.TOP_CENTER,
        )

    assert toast is not None
    initial_x = toast.x()
    assert abs(initial_x - (1024 - toast.width()) // 2) <= 1
    assert toast.y() == 20

    # 模拟窗口随后最大化扩展至 2560x1440
    parent.resize(2560, 1440)

    assert toast.x() > initial_x
    assert abs(toast.x() - (2560 - toast.width()) // 2) <= 1
    assert toast.y() == 20
