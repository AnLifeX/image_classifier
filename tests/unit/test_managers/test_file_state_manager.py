"""
FileStateManager 与主窗口状态同步绑定单元测试
"""

import json
import logging
from pathlib import Path
from unittest.mock import patch

import pytest
from PyQt6.QtWidgets import QMainWindow

from core.file_manager import FileOperationManager as CoreFileOperationManager, FileSyncThread
from ui.main_window import ImageClassifier, __version__
from ui.managers.file_state_manager import FileStateManager


def _touch_image(path: Path, content: bytes = b"fake-image-bytes") -> Path:
    """在临时目录中创建测试图片文件。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


class SyncStateHarness(ImageClassifier):
    """仅初始化状态同步与落盘所需的最小主窗口替身。"""

    def __init__(self):
        QMainWindow.__init__(self)
        self.version = __version__
        self.logger = logging.getLogger("file-state-sync-test")
        self.current_dir = None
        self.current_index = -1
        self.saved_last_index = -1
        self.image_files = []
        self.all_image_files = []
        self.total_images = 0
        self.image_loader = None
        self.categories = set()
        self.classified_images = {}
        self.removed_images = set()
        self.file_state_manager = None
        self.file_manager = None
        self.statusBar = None
        self.is_copy_mode = True
        self.is_multi_category = False
        self._pending_reapply_filter = False
        self._active_sync_token = 0
        self._state_loaded_for_session = True
        self._categories_loaded_for_session = False
        self._startup_sync_started_for_session = False
        self._pending_state_file = None
        self._state_save_timer = None
        self._state_save_max_timer = None

    def schedule_ui_update(self, *components):
        pass

    def init_category_counts(self):
        pass

    def _update_status_with_current_image(self):
        pass

    def closeEvent(self, event):
        event.accept()

    def _set_mode_direct(self, is_copy_mode: bool):
        self.is_copy_mode = is_copy_mode

    def _update_category_mode_button_state(self):
        pass

    def _restore_ai_for_current_project(self):
        pass


class TestFileStateManager:
    """FileStateManager 核心同步行为测试。"""

    def test_detect_new_removals_in_copy_mode(self, tmp_path: Path):
        """复制模式：原图留在原目录，手动复制到 remove 的图片应被识别为已移出。"""
        current_dir = tmp_path / "rectangle"
        remove_dir = tmp_path / "remove"
        _touch_image(current_dir / "1.png")
        _touch_image(current_dir / "2.jpg")
        _touch_image(remove_dir / "1.png")
        _touch_image(remove_dir / "2.jpg")

        classified_images = {}
        removed_images = set()
        manager = FileStateManager(
            current_dir=current_dir,
            categories=["cat_a"],
            classified_images=classified_images,
            removed_images=removed_images,
        )

        results = manager.sync_file_states()

        assert removed_images == {
            str(current_dir / "1.png"),
            str(current_dir / "2.jpg"),
        }
        assert {item["file"] for item in results["new_removals"]} == {"1.png", "2.jpg"}
        assert results["changes_detected"] is True

    def test_detect_new_removals_in_move_mode_without_original(self, tmp_path: Path):
        """移动模式：原图已不在 rectangle，仅在 remove 中存在时也应被识别。"""
        current_dir = tmp_path / "rectangle"
        current_dir.mkdir(parents=True, exist_ok=True)
        remove_dir = tmp_path / "remove"
        _touch_image(remove_dir / "moved_only.png")

        classified_images = {}
        removed_images = set()
        manager = FileStateManager(
            current_dir=current_dir,
            categories=["cat_a"],
            classified_images=classified_images,
            removed_images=removed_images,
        )

        results = manager.sync_file_states()

        assert removed_images == {str(current_dir / "moved_only.png")}
        assert results["new_removals"] == [{"file": "moved_only.png"}]
        assert results["changes_detected"] is True

    def test_supported_extensions_match_detect_new_classifications(self, tmp_path: Path):
        """remove 扫描支持的后缀（大小写不敏感）应与 detect_new_classifications 一致。"""
        current_dir = tmp_path / "rectangle"
        current_dir.mkdir(parents=True, exist_ok=True)
        remove_dir = tmp_path / "remove"
        cat_dir = tmp_path / "cat_a"

        filenames = [
            "a.jpg",
            "b.JPEG",
            "c.Png",
            "d.bmp",
            "e.GIF",
            "f.tiff",
            "ignore.txt",
            "ignore.json",
            "ignore.webp",
        ]
        for name in filenames:
            _touch_image(remove_dir / name)
            _touch_image(cat_dir / f"cat_{name}")
        # 同名子目录不应被当作图片文件
        (remove_dir / "subdir.png").mkdir(parents=True, exist_ok=True)

        classified_images = {}
        removed_images = set()
        manager = FileStateManager(
            current_dir=current_dir,
            categories=["cat_a"],
            classified_images=classified_images,
            removed_images=removed_images,
        )

        results = manager.sync_file_states()

        expected_removed_names = {"a.jpg", "b.JPEG", "c.Png", "d.bmp", "e.GIF", "f.tiff"}
        expected_classified_names = {f"cat_{name}" for name in expected_removed_names}

        assert {Path(p).name for p in removed_images} == expected_removed_names
        assert {Path(p).name for p in classified_images} == expected_classified_names
        assert {item["file"] for item in results["new_removals"]} == expected_removed_names

    def test_existing_removals_preserved_without_duplication(self, tmp_path: Path):
        """已有移出记录不丢失、不重复计入 new_removals。"""
        current_dir = tmp_path / "rectangle"
        remove_dir = tmp_path / "remove"
        _touch_image(current_dir / "existing.png")
        _touch_image(current_dir / "fresh.png")
        _touch_image(remove_dir / "existing.png")
        _touch_image(remove_dir / "fresh.png")

        existing_key = str(current_dir / "existing.png")
        fresh_key = str(current_dir / "fresh.png")
        removed_images = {existing_key}
        manager = FileStateManager(
            current_dir=current_dir,
            categories=[],
            classified_images={},
            removed_images=removed_images,
        )

        first_results = manager.sync_file_states()
        assert removed_images == {existing_key, fresh_key}
        assert first_results["new_removals"] == [{"file": "fresh.png"}]
        assert first_results["changes_detected"] is True

        second_results = manager.sync_file_states()
        assert removed_images == {existing_key, fresh_key}
        assert second_results["new_removals"] == []
        assert second_results["changes_detected"] is False

    def test_conflict_file_in_both_category_and_remove_keeps_classification(self, tmp_path: Path):
        """同一文件同时出现在分类目录和 remove 目录时，保留分类记录且不加入 removed_images。"""
        current_dir = tmp_path / "rectangle"
        _touch_image(current_dir / "1.png")
        _touch_image(tmp_path / "cat_a" / "1.png")
        _touch_image(tmp_path / "remove" / "1.png")

        classified_images = {}
        removed_images = set()
        manager = FileStateManager(
            current_dir=current_dir,
            categories=["cat_a"],
            classified_images=classified_images,
            removed_images=removed_images,
        )

        results = manager.sync_file_states()

        img_key = str(current_dir / "1.png")
        assert classified_images == {img_key: "cat_a"}
        assert img_key not in removed_images
        assert results["new_removals"] == []

    def test_conflict_existing_classification_not_overwritten_by_remove(self, tmp_path: Path):
        """已有有效分类记录（含被忽略类别或多分类）时，remove 中出现同名文件不得覆盖分类。"""
        current_dir = tmp_path / "rectangle"
        _touch_image(current_dir / "single.png")
        _touch_image(current_dir / "ignored.png")
        _touch_image(current_dir / "multi.png")

        _touch_image(tmp_path / "cat_a" / "single.png")
        _touch_image(tmp_path / "ignored_cat" / "ignored.png")
        _touch_image(tmp_path / "cat_a" / "multi.png")
        _touch_image(tmp_path / "cat_b" / "multi.png")

        # 三个文件同时在 remove 目录中出现
        _touch_image(tmp_path / "remove" / "single.png")
        _touch_image(tmp_path / "remove" / "ignored.png")
        _touch_image(tmp_path / "remove" / "multi.png")

        single_key = str(current_dir / "single.png")
        ignored_key = str(current_dir / "ignored.png")
        multi_key = str(current_dir / "multi.png")

        classified_images = {
            single_key: "cat_a",
            ignored_key: "ignored_cat",  # 模拟被忽略但目录仍存在的类别
            multi_key: ["cat_a", "cat_b"],
        }
        removed_images = set()
        manager = FileStateManager(
            current_dir=current_dir,
            categories=["cat_a", "cat_b"],
            classified_images=classified_images,
            removed_images=removed_images,
        )

        results = manager.sync_file_states()

        assert classified_images == {
            single_key: "cat_a",
            ignored_key: "ignored_cat",
            multi_key: ["cat_a", "cat_b"],
        }
        assert removed_images == set()
        assert results["new_removals"] == []
        assert results["changes_detected"] is False

    def test_conflict_previously_removed_then_classified_clears_removed_record(self, tmp_path: Path):
        """原先在 removed_images 中，后又被放入分类目录时，应保留分类并清理冲突的移出记录。"""
        current_dir = tmp_path / "rectangle"
        _touch_image(current_dir / "1.png")
        _touch_image(tmp_path / "remove" / "1.png")
        _touch_image(tmp_path / "cat_a" / "1.png")

        img_key = str(current_dir / "1.png")
        classified_images = {}
        removed_images = {img_key}
        manager = FileStateManager(
            current_dir=current_dir,
            categories=["cat_a"],
            classified_images=classified_images,
            removed_images=removed_images,
        )

        results = manager.sync_file_states()

        assert classified_images == {img_key: "cat_a"}
        assert img_key not in removed_images
        assert results["changes_detected"] is True

    def test_changes_detected_true_when_only_new_removals(self, tmp_path: Path):
        """仅存在新移出文件、无任何其他变更时，changes_detected 必须为 True。"""
        current_dir = tmp_path / "rectangle"
        _touch_image(current_dir / "only_remove.png")
        _touch_image(tmp_path / "remove" / "only_remove.png")

        manager = FileStateManager(
            current_dir=current_dir,
            categories=["cat_a"],
            classified_images={},
            removed_images=set(),
        )

        results = manager.sync_file_states()

        assert results["removed_files"] == []
        assert results["moved_files"] == []
        assert results["new_classifications"] == []
        assert results["invalid_classifications"] == []
        assert results["new_removals"] == [{"file": "only_remove.png"}]
        assert results["changes_detected"] is True

    def test_cleanup_when_file_removed_from_remove_dir_original_exists(self, tmp_path: Path):
        """图从 remove 拿走且原目录仍存在该文件时，移出记录应被清理（原有行为）。"""
        current_dir = tmp_path / "rectangle"
        _touch_image(current_dir / "1.png")
        (tmp_path / "remove").mkdir(parents=True, exist_ok=True)

        img_key = str(current_dir / "1.png")
        removed_images = {img_key}
        manager = FileStateManager(
            current_dir=current_dir,
            categories=[],
            classified_images={},
            removed_images=removed_images,
        )

        results = manager.sync_file_states()

        assert removed_images == set()
        assert results["moved_files"] == [
            {"file": "1.png", "from": "remove", "to": "原目录"}
        ]
        assert results["changes_detected"] is True

    def test_cleanup_when_file_deleted_from_remove_dir_in_move_mode(self, tmp_path: Path):
        """移动模式下文件从 remove 被彻底删除（原目录也不存在）时，移出记录也应清理。"""
        current_dir = tmp_path / "rectangle"
        current_dir.mkdir(parents=True, exist_ok=True)
        (tmp_path / "remove").mkdir(parents=True, exist_ok=True)

        img_key = str(current_dir / "1.png")
        removed_images = {img_key}
        manager = FileStateManager(
            current_dir=current_dir,
            categories=[],
            classified_images={},
            removed_images=removed_images,
        )

        results = manager.sync_file_states()

        assert removed_images == set()
        assert results["removed_files"] == [{"file": "1.png", "category": "remove"}]
        assert results["changes_detected"] is True


class TestMainWindowFileStateManagerBinding:
    """验证问题 3：主窗口容器替换与同目录重载后 FileStateManager 引用同步。"""

    def test_reopen_same_directory_sync_updates_current_containers(
        self, qtbot, tmp_path: Path
    ):
        """同目录执行 set_* / load_state 替换字典与集合后，F5 同步应修改新容器并正确落盘。"""
        current_dir = tmp_path / "rectangle"
        _touch_image(current_dir / "1.png")
        _touch_image(current_dir / "2.png")
        (tmp_path / "cat_a").mkdir(parents=True, exist_ok=True)
        (tmp_path / "remove").mkdir(parents=True, exist_ok=True)

        harness = SyncStateHarness()
        qtbot.addWidget(harness)
        harness.current_dir = current_dir
        harness.categories = {"cat_a"}

        # 第一次同步：创建并缓存 FileStateManager 实例
        harness._sync_file_states()
        old_classified_ref = harness.classified_images
        old_removed_ref = harness.removed_images

        # 模拟重新打开同一目录：load_images 重置容器 + load_state 从 JSON 创建新容器
        state_file = tmp_path / "classification_state.json"
        state_file.write_text(
            json.dumps(
                {
                    "classified_images": {},
                    "removed_images": [],
                    "is_copy_mode": True,
                    "is_multi_category": False,
                }
            ),
            encoding="utf-8",
        )
        harness.set_classified_images({})
        harness.set_removed_images(set())
        harness.load_state()

        assert harness.classified_images is not old_classified_ref
        assert harness.removed_images is not old_removed_ref

        # 在分类目录与 remove 目录各放入一张新图，再执行同步
        _touch_image(tmp_path / "cat_a" / "1.png")
        _touch_image(tmp_path / "remove" / "2.png")
        sync_results = harness._sync_file_states()

        key_1 = str(current_dir / "1.png")
        key_2 = str(current_dir / "2.png")
        assert sync_results["changes_detected"] is True
        assert harness.classified_images == {key_1: "cat_a"}
        assert harness.removed_images == {key_2}

        harness._wait_for_state_save()
        saved = json.loads(state_file.read_text(encoding="utf-8"))
        assert saved["classified_images"] == {key_1: "cat_a"}
        assert saved["removed_images"] == [key_2]

    def test_same_directory_new_category_is_synced(self, qtbot, tmp_path: Path):
        """同目录下新增类别后，FileStateManager 应拿到最新的 categories 列表。"""
        current_dir = tmp_path / "rectangle"
        _touch_image(current_dir / "1.png")
        (tmp_path / "cat_a").mkdir(parents=True, exist_ok=True)

        harness = SyncStateHarness()
        qtbot.addWidget(harness)
        harness.current_dir = current_dir
        harness.categories = {"cat_a"}

        # 先初始化 FileStateManager
        harness._sync_file_states()

        # 模拟用户在外部新建 cat_b 并放入图片，随后 F5 先刷新了 harness.categories
        _touch_image(tmp_path / "cat_b" / "1.png")
        harness.categories = {"cat_a", "cat_b"}
        sync_results = harness._sync_file_states()

        assert sync_results["changes_detected"] is True
        assert harness.classified_images == {str(current_dir / "1.png"): "cat_b"}

    def test_sync_fallback_dicts_contain_new_removals(self, qtbot, tmp_path: Path):
        """_sync_file_states 的两处兜底返回字典均应包含 new_removals，且目录置空时清理实例。"""
        current_dir = tmp_path / "rectangle"
        current_dir.mkdir(parents=True, exist_ok=True)

        harness = SyncStateHarness()
        qtbot.addWidget(harness)

        # 先绑定一个有效目录，再置为 None，验证第一处兜底与实例清理
        harness.current_dir = current_dir
        harness._ensure_file_state_manager()
        assert harness.file_state_manager is not None

        harness.current_dir = None
        fallback_uninitialized = harness._sync_file_states()
        assert harness.file_state_manager is None
        assert fallback_uninitialized["new_removals"] == []
        assert fallback_uninitialized["changes_detected"] is False

        # 验证异常分支的第二处兜底
        harness.current_dir = current_dir
        with patch.object(
            FileStateManager, "sync_file_states", side_effect=RuntimeError("boom")
        ):
            fallback_error = harness._sync_file_states()
        assert fallback_error["new_removals"] == []
        assert fallback_error["changes_detected"] is False

    def test_move_mode_sync_and_supplement_populates_image_list_even_when_source_empty(
        self, qtbot, tmp_path: Path
    ):
        """移动模式下原图不在 rectangle（甚至原目录为空）时，同步并补全后图片列表和移出状态均完整。"""
        current_dir = tmp_path / "rectangle"
        current_dir.mkdir(parents=True, exist_ok=True)
        _touch_image(tmp_path / "remove" / "b.png")
        _touch_image(tmp_path / "remove" / "a.png")

        harness = SyncStateHarness()
        qtbot.addWidget(harness)
        harness.current_dir = current_dir
        harness.is_copy_mode = False

        sync_results = harness._sync_file_states()
        harness._supplement_moved_files_to_list()

        expected_a = current_dir / "a.png"
        expected_b = current_dir / "b.png"
        assert sync_results["changes_detected"] is True
        assert harness.removed_images == {str(expected_a), str(expected_b)}
        assert harness.image_files == [expected_a, expected_b]
        assert harness.total_images == 2
        assert harness.current_index == 0

    def test_show_sync_results_notifies_when_only_new_removals(
        self, qtbot, tmp_path: Path
    ):
        """仅有 new_removals 时，_show_sync_results 也应触发同步完成提示。"""
        harness = SyncStateHarness()
        qtbot.addWidget(harness)

        sync_results = {
            "changes_detected": True,
            "removed_files": [],
            "moved_files": [],
            "new_classifications": [],
            "new_removals": [{"file": "1.png"}],
            "invalid_classifications": [],
        }
        with patch("ui.main_window.toast_success") as mock_toast:
            harness._show_sync_results(sync_results)
            mock_toast.assert_called_once()


class TestBackgroundStartupSyncAndMerge:
    """验证问题 2：启动后台自动同步复用 FileStateManager 及主线程 CAS 增量合并。"""

    def test_file_sync_thread_copy_mode_preserves_and_discovers_removals(
        self, qtbot, tmp_path: Path
    ):
        """复制模式下原图留在 rectangle 时，后台线程不得丢失已有移出记录，且能发现新移出并清理失效分类。"""
        current_dir = tmp_path / "rectangle"
        for name in ("1.png", "2.png", "3.png", "4.png"):
            _touch_image(current_dir / name)

        # 1.png: 已有移出记录；2.png: 新增移出；3.png: 有效分类；4.png: 分类副本已被外部删走
        _touch_image(tmp_path / "remove" / "1.png")
        _touch_image(tmp_path / "remove" / "2.png")
        _touch_image(tmp_path / "cat_a" / "3.png")
        (tmp_path / "cat_a").mkdir(parents=True, exist_ok=True)

        key_1 = str(current_dir / "1.png")
        key_2 = str(current_dir / "2.png")
        key_3 = str(current_dir / "3.png")
        key_4 = str(current_dir / "4.png")

        thread = FileSyncThread()
        try:
            with qtbot.waitSignal(thread.sync_completed, timeout=3000) as blocker:
                thread.sync_classification(
                    current_dir=current_dir,
                    categories={"cat_a"},
                    classified_images={key_3: "cat_a", key_4: "cat_a"},
                    removed_images={key_1},
                    quick_mode=True,
                    sync_token=7,
                )

            result = blocker.args[0]
            assert result["sync_token"] == 7
            assert result["changes_detected"] is True
            assert result["removed_images"] == {key_1, key_2}
            assert result["classified_images"] == {key_3: "cat_a"}
        finally:
            thread.stop()

    def test_startup_sync_runs_when_only_remove_dir_exists_without_categories(
        self, qtbot, tmp_path: Path
    ):
        """即使尚无任何分类目录、仅有 remove 目录，启动自动同步也应识别移出图片并落盘。"""
        current_dir = tmp_path / "rectangle"
        _touch_image(current_dir / "1.png")
        _touch_image(tmp_path / "remove" / "1.png")

        harness = SyncStateHarness()
        qtbot.addWidget(harness)
        harness.current_dir = current_dir
        harness.categories = set()
        harness.file_manager = CoreFileOperationManager()

        try:
            with qtbot.waitSignal(
                harness.file_manager.file_sync.sync_completed, timeout=3000
            ):
                harness._delayed_start_sync()

            key_1 = str(current_dir / "1.png")
            assert harness.removed_images == {key_1}

            harness._wait_for_state_save()
            state_file = tmp_path / "classification_state.json"
            assert state_file.is_file()
            saved = json.loads(state_file.read_text(encoding="utf-8"))
            assert saved["removed_images"] == [key_1]
        finally:
            harness.file_manager.stop_sync()

    def test_background_sync_cas_merge_preserves_concurrent_user_operations(
        self, qtbot, tmp_path: Path
    ):
        """后台同步期间用户已修改的图片必须保留用户新状态，未触碰的图片正常应用后台变更。"""
        current_dir = tmp_path / "rectangle"
        current_dir.mkdir(parents=True, exist_ok=True)
        key_1 = str(current_dir / "1.png")
        key_2 = str(current_dir / "2.png")
        key_3 = str(current_dir / "3.png")
        key_4 = str(current_dir / "4.png")

        harness = SyncStateHarness()
        qtbot.addWidget(harness)
        harness.current_dir = current_dir
        harness.categories = {"cat_a", "cat_b"}
        harness._active_sync_token = 3

        # 模拟同步启动时的基准状态：1.png、2.png 未分类，3.png 多分类 ["cat_a"]
        base_classified = {key_3: ["cat_a"]}
        base_removed = set()

        # 当前主线程状态：后台扫描期间用户把 1.png 标为 cat_b、给 3.png 原地追加了 cat_b、并手动移出了 4.png
        harness.classified_images = {
            key_1: "cat_b",
            key_3: ["cat_a", "cat_b"],
        }
        harness.removed_images = {key_4}
        classified_ref = harness.classified_images
        removed_ref = harness.removed_images

        # 模拟后台线程完成：在磁盘快照上发现 1.png 与 2.png 在 remove 目录，3.png 仍为 ["cat_a"]
        bg_result = {
            "sync_token": 3,
            "target_dir": str(current_dir),
            "base_classified_images": base_classified,
            "base_removed_images": base_removed,
            "classified_images": {key_3: ["cat_a"]},
            "removed_images": {key_1, key_2},
            "changes_detected": True,
        }

        harness._on_sync_completed(bg_result)

        # 1.png 保留用户刚标的 cat_b，不得被后台旧快照改写为 removed
        assert harness.classified_images[key_1] == "cat_b"
        assert key_1 not in harness.removed_images
        # 2.png 用户未触碰，正常合入 removed_images
        assert key_2 in harness.removed_images
        # 3.png 原地追加的多分类不被回退，4.png 手动移出不被冲掉
        assert harness.classified_images[key_3] == ["cat_a", "cat_b"]
        assert key_4 in harness.removed_images
        # 原地修改容器，不替换对象引用
        assert harness.classified_images is classified_ref
        assert harness.removed_images is removed_ref

    def test_background_sync_discards_stale_token_and_other_directory(
        self, qtbot, tmp_path: Path
    ):
        """切换目录或会话令牌过期后晚到的后台同步结果必须被丢弃。"""
        dir_a = tmp_path / "dir_a" / "rectangle"
        dir_b = tmp_path / "dir_b" / "rectangle"
        dir_a.mkdir(parents=True, exist_ok=True)
        dir_b.mkdir(parents=True, exist_ok=True)

        harness = SyncStateHarness()
        qtbot.addWidget(harness)
        harness.current_dir = dir_b
        harness._active_sync_token = 5

        stale_dir_result = {
            "sync_token": 5,
            "target_dir": str(dir_a),
            "base_classified_images": {},
            "base_removed_images": set(),
            "classified_images": {},
            "removed_images": {str(dir_a / "1.png")},
            "changes_detected": True,
        }
        stale_token_result = {
            "sync_token": 4,
            "target_dir": str(dir_b),
            "base_classified_images": {},
            "base_removed_images": set(),
            "classified_images": {},
            "removed_images": {str(dir_b / "1.png")},
            "changes_detected": True,
        }

        harness._on_sync_completed(stale_dir_result)
        harness._on_sync_completed(stale_token_result)

        assert harness.removed_images == set()
        assert not (dir_b.parent / "classification_state.json").exists()


