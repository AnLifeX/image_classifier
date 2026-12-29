"""
图片导航管理器

负责图片浏览、翻页、跳转、预加载等导航相关功能。
通过依赖注入接收状态接口和 UI 回调，避免直接访问主窗口（消除 Parent Reaching 反模式）。

设计理念（Task 2.2，2025-12-04）：
- 从 main_window.py 提取导航相关方法（load_images, prev_image, next_image 等）
- 使用 StateView/StateMutator/UIHooks/ImageLoader 接口访问状态和触发 UI 更新
- Manager 内部维护临时状态（防重入标志、翻页方向历史）
- 通过回调处理跨 Manager 调用（如 category_selection_callback）

Codex Review 修复（2025-12-04）：
- 修复状态加载逻辑（通过注入的 load_state_callback）
- 保留 sync_image_list_selection 的索引映射和滚动逻辑
- 修复循环翻页配置（区分本地/网络路径）
- 发射 image_changed 信号
- 补充 _show_current_image_internal 的完整逻辑
"""

from pathlib import Path
from typing import List, Optional, Callable, Dict, TYPE_CHECKING
from PyQt6.QtCore import QObject, pyqtSignal, QTimer
import logging

from .._main_window.state.interfaces import StateView, StateMutator, UIHooks, ImageLoader

if TYPE_CHECKING:
    from PyQt6.QtWidgets import QListView
    from PyQt6.QtCore import QAbstractItemModel


class ImageNavigationManager(QObject):
    """
    图片导航管理器

    职责：
    - 加载目录下的图片文件（通过 FileScanner）
    - 显示当前图片、翻页（上一张/下一张）、跳转到指定索引
    - 智能预加载相邻图片
    - 同步图片列表的选中状态
    - 支持过滤列表导航和循环翻页
    """

    # 信号：图片索引变化
    image_changed = pyqtSignal(int)
    # 信号：文件列表和扫描状态（Manager统一管理scanner）
    list_updated = pyqtSignal(list)          # 文件列表更新（首批或增量）
    scan_progress = pyqtSignal(str)          # 扫描进度消息
    scan_completed = pyqtSignal(int)         # 扫描完成，参数：总数

    def __init__(
        self,
        state: StateView,
        mutator: StateMutator,
        ui: UIHooks,
        loader: ImageLoader,
        scanner,  # FileScanner 类型（避免循环导入）
        image_list: "QListView",  # 图片列表控件
        image_list_model: "QAbstractItemModel",  # 列表模型
        get_visible_indices: Callable[[], Optional[List[int]]],  # 获取过滤后的可见索引（None表示未过滤）
        get_original_to_filtered_index: Callable[[], Optional[Dict[int, int]]],  # 获取原始索引到过滤索引的映射
        update_category_selection_callback: Optional[Callable[[str], None]] = None,  # 更新类别选中状态（传入字符串路径）
        load_state_callback: Optional[Callable[[], None]] = None,  # 加载状态文件的回调
        log_image_info_callback: Optional[Callable[[str], None]] = None,  # 记录图片信息的回调
        log_performance_info_callback: Optional[Callable[[str, ...], None]] = None,  # 记录性能信息的回调
        is_network_path_callback: Optional[Callable[[str], bool]] = None,  # 判断是否为网络路径
        show_loading_placeholder_callback: Optional[Callable[[str], None]] = None,  # 显示加载占位符（传入路径）
        logger: Optional[logging.Logger] = None
    ):
        """
        初始化图片导航管理器

        Args:
            state: 状态只读接口
            mutator: 状态修改接口
            ui: UI 回调接口
            loader: 图片加载器接口
            scanner: 文件扫描器
            image_list: 图片列表控件
            image_list_model: 列表模型
            get_visible_indices: 获取过滤后的可见索引（None表示未过滤）
            get_original_to_filtered_index: 获取原始索引到过滤索引的映射
            update_category_selection_callback: 更新类别选中状态
            load_state_callback: 加载状态文件的回调
            log_image_info_callback: 记录图片信息的回调
            log_performance_info_callback: 记录性能信息的回调
            is_network_path_callback: 判断是否为网络路径
            show_loading_placeholder_callback: 显示加载占位符
            logger: 日志记录器
        """
        super().__init__()

        # 依赖注入
        self._state = state
        self._mutator = mutator
        self._ui = ui
        self._loader = loader
        self._scanner = scanner
        self._image_list = image_list
        self._image_list_model = image_list_model
        self._get_visible_indices = get_visible_indices
        self._get_original_to_filtered_index = get_original_to_filtered_index
        self._update_category_selection = update_category_selection_callback
        self._load_state = load_state_callback
        self._log_image_info = log_image_info_callback
        self._log_performance_info = log_performance_info_callback
        self._is_network_path = is_network_path_callback
        self._show_loading_placeholder = show_loading_placeholder_callback
        self._logger = logger or logging.getLogger(__name__)

        # 内部状态
        self._showing_image = False  # 防重入标志
        self._user_behavior: Dict = {}  # 用户行为记录（翻页方向历史等）

        # 临时状态（用于加载过程）
        self._loading_in_progress = False
        self._initial_batch_loaded = False
        self._background_loading = False
        self._seen_paths: set = set()
        self._current_requested_image: Optional[str] = None  # 当前请求加载的图片路径（用于异步加载验证）

        # 列表选择立即同步，单一定时器在布局变化后再校准一次。
        # 重复 start() 会重启计时，避免快速翻页时堆积大量 singleShot 回调。
        self._selection_sync_timer = QTimer(self)
        self._selection_sync_timer.setSingleShot(True)
        self._selection_sync_timer.setInterval(50)
        self._selection_sync_timer.timeout.connect(self.sync_image_list_selection)

        # 相邻图片预加载也必须合并。快速分类时每次翻页都创建 singleShot
        # 会叠加多轮相同预加载，抢占磁盘和解码线程，造成主界面像网络卡顿。
        self._preload_timer = QTimer(self)
        self._preload_timer.setSingleShot(True)
        self._preload_timer.timeout.connect(self.preload_adjacent_images)
        self._selection_sync_model = None
        self._selection_sync_scrollbar = None
        self.set_ui_components(image_list, image_list_model)

        # 连接文件扫描器信号（Manager统一管理scanner）
        self._scanner.initial_batch_ready.connect(self.on_initial_batch_ready)
        self._scanner.files_found.connect(self.on_files_found)
        self._scanner.scan_progress.connect(self._on_scan_progress)
        self._scanner.scan_finished.connect(self.on_scan_finished)

    def set_ui_components(self, image_list, image_list_model):
        """设置UI组件引用（在UI初始化后调用）

        Args:
            image_list: QListView 图片列表控件
            image_list_model: ImageListModel 图片列表数据模型
        """
        # UI 重建或测试替换组件时，先解除旧连接，避免重复回调。
        if self._selection_sync_model is not None:
            try:
                self._selection_sync_model.modelReset.disconnect(
                    self._schedule_selection_sync
                )
            except (TypeError, RuntimeError):
                pass
        if self._selection_sync_scrollbar is not None:
            try:
                self._selection_sync_scrollbar.rangeChanged.disconnect(
                    self._schedule_selection_sync
                )
            except (TypeError, RuntimeError):
                pass

        self._image_list = image_list
        self._image_list_model = image_list_model
        self._selection_sync_model = image_list_model
        self._selection_sync_scrollbar = (
            image_list.verticalScrollBar() if image_list is not None else None
        )

        # 模型重置和 Batched 布局扩展滚动范围时都重启同一个定时器。
        # 快速连续分类只保留布局稳定后的最后一次校准。
        if self._selection_sync_model is not None:
            self._selection_sync_model.modelReset.connect(
                self._schedule_selection_sync
            )
        if self._selection_sync_scrollbar is not None:
            self._selection_sync_scrollbar.rangeChanged.connect(
                self._schedule_selection_sync
            )

    def _schedule_selection_sync(self, *_args) -> None:
        """合并模型重置和列表布局变化引起的选中项校准。"""
        model = self._image_list_model
        current_index = self._state.current_index
        if current_index < 0:
            return
        if model is not None and model.rowCount() == 0:
            return
        self._selection_sync_timer.start()

    # ========== 图片加载 ==========

    def load_images(self):
        """开始智能加载目录下的图片"""
        current_dir = self._state.current_dir
        if not current_dir:
            return

        self._logger.info(f"开始加载图片目录: {current_dir}")

        # 清理图片缓存
        self._loader.clear_cache()

        # 清空分类状态缓存（关键修复：重新加载目录时清除内存中的旧状态）
        self._mutator.set_classified_images({})
        self._mutator.set_removed_images(set())

        # 重置状态
        self._seen_paths.clear()
        self._mutator.set_all_image_files([])
        self._mutator.set_image_files([])
        self._mutator.set_current_index(-1)

        self._loading_in_progress = True
        self._initial_batch_loaded = False
        self._background_loading = False

        # 显示加载提示
        self._ui.update_status_bar("🔍 正在后台扫描图片文件...")

        # 启动智能文件扫描
        self._scanner.scan_directory(current_dir)

    def on_initial_batch_ready(self, initial_files: List[Path]):
        """处理初始批次文件"""
        if not self._loading_in_progress:
            return

        self._logger.info(f"接收到初始批次: {len(initial_files)} 个文件")

        # 设置初始显示文件
        initial_copy = initial_files.copy()
        self._seen_paths = {str(f) for f in initial_copy}
        self._mutator.set_image_files(initial_copy)
        self._mutator.set_all_image_files(initial_files.copy())
        self._mutator.set_current_index(0 if initial_files else -1)

        self._initial_batch_loaded = True

        # 设置图片加载器的文件列表引用
        self._loader.set_image_files_reference(initial_files)

        # 立即完全启用UI
        self._loading_in_progress = False

        # 异步加载状态文件，避免阻塞UI
        if self._load_state:
            QTimer.singleShot(50, self._delayed_load_state)

        # 立即更新UI组件（不包括current_image，避免重复刷新）
        self._ui.schedule_ui_update('image_list', 'statistics', 'ui_state')

        # 立即显示成功信息
        is_network_path = self._state.is_network_path
        location_type = "网络路径" if is_network_path else "本地路径"

        self._ui.update_status_bar(f"✅ {location_type}已就绪 {len(initial_files)} 张图片，后台继续扫描...")

        # 后台标记：程序已可用，全量扫描在后台继续
        self._background_loading = True

        self._logger.info("🚀 程序UI已完全启用，用户可立即使用")

        # 通知上层：列表已更新（首批）
        self.list_updated.emit(self._state.image_files)

    def _delayed_load_state(self):
        """延迟加载状态文件，避免阻塞UI"""
        try:
            if self._load_state:
                self._load_state()
                self._logger.debug("状态文件异步加载完成")
        except Exception as e:
            self._logger.error(f"延迟加载状态文件失败: {e}")

    def _on_scan_progress(self, message: str):
        """处理扫描进度（更新状态栏）"""
        self._ui.update_status_bar(message)
        # 转发进度给主窗口
        self.scan_progress.emit(message)

    def on_files_found(self, file_batch: List[Path]):
        """处理后续发现的文件批次（O(batch) 增量去重与节流刷新）"""
        if not self._background_loading:
            return

        current_files = self._state.image_files
        # 兼容外部直接替换 image_files（含单元测试）时同步去重集合
        if len(self._seen_paths) != len(current_files):
            self._seen_paths = {str(f) for f in current_files}

        # O(batch) 增量去重，避免每批 O(N) 重建集合
        new_files = []
        for f in file_batch:
            path_str = str(f)
            if path_str not in self._seen_paths:
                self._seen_paths.add(path_str)
                new_files.append(f)

        if new_files:
            prev_total = len(self._state.all_image_files)
            # 原地扩展避免每次批次 O(N) 拷贝整表
            if isinstance(current_files, list):
                current_files.extend(new_files)
            else:
                current_files = list(current_files) + new_files
            self._mutator.set_image_files(current_files)

            all_files = self._state.all_image_files
            if isinstance(all_files, list):
                if all_files is not current_files:
                    all_files.extend(new_files)
            else:
                all_files = list(all_files) + new_files
            self._mutator.set_all_image_files(all_files)

            # 更新图片加载器的文件列表引用
            self._loader.set_image_files_reference(current_files)

            current_total = len(all_files)

            # 节流：小目录直接发射，大目录按每 1000 文件里程碑发射避免重复重建模型
            crossed_milestone = (current_total // 1000) > (prev_total // 1000)
            if current_total < 500 or crossed_milestone:
                if crossed_milestone:
                    self._ui.schedule_ui_update('image_list')
                    self._ui.update_status_bar(f"🧐 后台发现 {current_total} 个文件...")
                    self._logger.info(f"[后台扫描] 增量更新，累计 {current_total} 个文件")
                self.list_updated.emit(current_files)

    def on_scan_finished(self, total_count: int):
        """扫描完成处理"""
        self._background_loading = False
        self._initial_batch_loaded = True

        # 最终去重
        unique_files = []
        seen_paths = set()
        for file_path in self._state.image_files:
            path_str = str(file_path)
            if path_str not in seen_paths:
                unique_files.append(file_path)
                seen_paths.add(path_str)

        # 更新文件列表
        self._mutator.set_image_files(unique_files)
        self._mutator.set_all_image_files(unique_files.copy())

        actual_count = len(unique_files)
        self._mutator.set_total_images(actual_count)

        # 更新图片加载器的文件列表引用
        self._loader.set_image_files_reference(unique_files)

        # 移动模式下，补全已移动的文件到列表
        if hasattr(self._ui, 'supplement_moved_files_to_list'):
            self._ui.supplement_moved_files_to_list()

        # 发射完成信号
        self.scan_completed.emit(actual_count)
        self._logger.info(f"[扫描完成] 最终保留 {actual_count} 个文件")

    # ========== 图片显示 ==========

    def show_current_image(self):
        """显示当前图片 - 防止多图刷新"""
        # 防重入检查，避免多次触发
        if self._showing_image:
            return

        self._showing_image = True
        try:
            # 直接调用内部方法，避免额外的事件处理
            self._show_current_image_internal()

            # 仅异步更新UI状态，避免阻塞
            QTimer.singleShot(10, lambda: self._ui.schedule_ui_update('ui_state'))
        finally:
            self._showing_image = False

    def _show_current_image_internal(self):
        """内部显示当前图片方法 - 保持与原 main_window 逻辑一致"""
        image_files = self._state.image_files
        current_index = self._state.current_index

        if 0 <= current_index < len(image_files):
            img_path = str(image_files[current_index])

            # 计算文件的实际路径（根据操作模式和分类状态）
            real_path = str(self._state.get_real_file_path(Path(img_path)))

            # 记录图片文件信息（使用真实路径）
            if self._log_image_info:
                self._log_image_info(real_path)

            # 立即更新窗口标题（传入路径参数）
            self._ui.update_window_title(Path(img_path))

            # 设置当前图片索引用于智能缓存
            self._loader.set_current_image_index(current_index)

            # 检查缓存命中情况（使用真实路径）
            is_cached = self._loader.is_cached(Path(real_path))

            # 记录性能信息
            if self._log_performance_info:
                self._log_performance_info(
                    "显示图片_开始",
                    f"文件={Path(img_path).name}",
                    f"索引={current_index + 1}/{len(image_files)}",
                    f"缓存命中={is_cached}"
                )

            # 检查当前图片的分类状态并更新类别选择
            if self._update_category_selection:
                self._update_category_selection(img_path)

            # 记录当前请求的图片路径（用于回调时判断）
            resolved_path = str(Path(real_path).resolve())
            self._current_requested_image = resolved_path
            # 同时通过接口设置主窗口的_current_requested_image，确保on_image_loaded回调能正确判断
            self._mutator.set_current_requested_image(resolved_path)

            # 如果缓存命中，直接显示；否则显示占位符
            if is_cached:
                # 直接从缓存加载，避免闪烁
                cached_data = self._loader.get_from_cache(Path(real_path))
                if cached_data is not None:
                    # 通过 UIHooks 显示（支持 numpy 数组或 QPixmap）
                    self._ui.display_image(cached_data, Path(real_path))
                    self._ui.update_status_bar(f"📷 {Path(img_path).name}")
                else:
                    # 缓存失效，显示占位符并异步加载
                    if self._show_loading_placeholder:
                        self._show_loading_placeholder(img_path)
                    else:
                        self._ui.show_loading_placeholder()
            else:
                # 显示占位符，异步加载图片
                if self._show_loading_placeholder:
                    self._show_loading_placeholder(img_path)
                else:
                    self._ui.show_loading_placeholder()

            # 异步加载完整图片（使用真实路径）
            self._loader.load_image(Path(real_path), priority=True)

            # 快速连续分类需要极短的前瞻缓存；只提交主方向3张，避免等待
            # 250ms 防抖期间下一张反复缓存未命中。加载器会自动跳过已缓存
            # 或正在加载的路径，因此不会重复解码。
            self.preload_immediate_images()

            # 防抖预加载：快速连续操作只为最终停留位置执行一轮。
            is_network_current = self._is_network_path(img_path) if self._is_network_path else False
            delay_time = 500 if is_network_current else 250
            self._preload_timer.setInterval(delay_time)
            self._preload_timer.start()

            # 立即同步业务索引与列表当前项，防止快捷键连续翻页时状态分叉。
            # 50ms 后使用可合并的单次定时器校准 Batched 布局滚动位置。
            self.sync_image_list_selection()
            self._schedule_selection_sync()

            # 调度UI状态更新
            self._ui.schedule_ui_update('ui_state')
        else:
            # 无效索引，显示占位符
            self._ui.show_loading_placeholder()

    # ========== 图片翻页 ==========

    def prev_image(self):
        """上一张图片（支持循环翻页、过滤列表导航）"""
        image_files = self._state.image_files
        current_index = self._state.current_index

        # Codex最终Review修复：区分"未过滤"和"过滤结果为空"
        visible_indices = self._get_visible_indices()

        if visible_indices is not None:
            # 过滤已激活
            if not visible_indices:
                # 过滤结果为空，不允许导航
                self._ui.show_toast('info', "当前过滤条件下没有图片")
                return

            # 有可见图片：在可见列表中导航
            try:
                current_pos = visible_indices.index(current_index)
                if current_pos > 0:
                    # 移动到上一张可见图片
                    self._mutator.set_current_index(visible_indices[current_pos - 1])
                    self._record_direction(-1)
                    self.image_changed.emit(visible_indices[current_pos - 1])
                    self.show_current_image()
                else:
                    # 已经是第一张可见图片
                    loop_enabled = self._should_enable_loop()
                    if loop_enabled:
                        # 循环到最后一张可见图片
                        self._mutator.set_current_index(visible_indices[-1])
                        self._logger.debug(f"[循环翻页-过滤] 第1张可见 -> 第{len(visible_indices)}张可见")
                        self.image_changed.emit(visible_indices[-1])
                        self.show_current_image()
                    else:
                        self._ui.show_toast('info', "已经是第一张图片了！")
            except ValueError:
                # 当前图片不在可见列表中（被过滤掉了）
                # 找到当前索引之前的最后一张可见图片（而不是跳到第一张）
                prev_visible = None
                for idx in reversed(visible_indices):
                    if idx < current_index:
                        prev_visible = idx
                        break

                if prev_visible is not None:
                    # 找到了上一张可见图片
                    self._mutator.set_current_index(prev_visible)
                    self.image_changed.emit(prev_visible)
                    self.show_current_image()
                else:
                    # 当前索引之前没有可见图片了
                    loop_enabled = self._should_enable_loop()
                    if loop_enabled:
                        # 循环到最后一张可见图片
                        self._mutator.set_current_index(visible_indices[-1])
                        self.image_changed.emit(visible_indices[-1])
                        self.show_current_image()
                    else:
                        self._ui.show_toast('info', "已经是第一张图片了！")
        else:
            # 没有过滤：原始逻辑
            if current_index > 0:
                self._mutator.set_current_index(current_index - 1)
                self._record_direction(-1)
                self.image_changed.emit(current_index - 1)
                self.show_current_image()
            else:
                loop_enabled = self._should_enable_loop()
                if loop_enabled:
                    new_index = len(image_files) - 1
                    self._mutator.set_current_index(new_index)
                    self._logger.debug(f"[循环翻页] 第1张 -> 第{new_index + 1}张（最后一张）")
                    self.image_changed.emit(new_index)
                    self.show_current_image()
                else:
                    self._ui.show_toast('info', "已经是第一张图片了！")

    def next_image(self):
        """下一张图片（支持循环翻页、过滤列表导航）"""
        image_files = self._state.image_files
        current_index = self._state.current_index

        # Codex最终Review修复：区分"未过滤"和"过滤结果为空"
        visible_indices = self._get_visible_indices()

        if visible_indices is not None:
            # 过滤已激活
            if not visible_indices:
                # 过滤结果为空，不允许导航
                self._ui.show_toast('info', "当前过滤条件下没有图片")
                return

            # 有可见图片：在可见列表中导航
            try:
                current_pos = visible_indices.index(current_index)

                if current_pos < len(visible_indices) - 1:
                    # 移动到下一张可见图片
                    next_idx = visible_indices[current_pos + 1]
                    self._mutator.set_current_index(next_idx)
                    self._record_direction(1)
                    self.image_changed.emit(next_idx)
                    self.show_current_image()
                else:
                    # 已经是最后一张可见图片
                    loop_enabled = self._should_enable_loop()
                    if loop_enabled:
                        # 循环到第一张可见图片
                        self._mutator.set_current_index(visible_indices[0])
                        self._logger.debug(f"[循环翻页-过滤] 第{len(visible_indices)}张可见 -> 第1张可见")
                        self.image_changed.emit(visible_indices[0])
                        self.show_current_image()
                    else:
                        self._ui.show_toast('info', "已经是最后一张图片了！")
            except ValueError:
                # 当前图片不在可见列表中（被过滤掉了）
                # 找到当前索引之后的第一张可见图片（而不是跳到第一张）
                next_visible = None
                for idx in visible_indices:
                    if idx > current_index:
                        next_visible = idx
                        break

                if next_visible is not None:
                    # 找到了下一张可见图片
                    self._mutator.set_current_index(next_visible)
                    self.image_changed.emit(next_visible)
                    self.show_current_image()
                else:
                    # 当前索引之后没有可见图片了
                    loop_enabled = self._should_enable_loop()
                    if loop_enabled:
                        # 循环到第一张可见图片
                        self._mutator.set_current_index(visible_indices[0])
                        self.image_changed.emit(visible_indices[0])
                        self.show_current_image()
                    else:
                        self._ui.show_toast('info', "已经是最后一张图片了！")
        else:
            # 没有过滤：原始逻辑
            if current_index < len(image_files) - 1:
                next_idx = current_index + 1
                self._mutator.set_current_index(next_idx)
                self._record_direction(1)
                self.image_changed.emit(next_idx)
                self.show_current_image()
            else:
                loop_enabled = self._should_enable_loop()
                if loop_enabled:
                    self._mutator.set_current_index(0)
                    self._logger.debug(f"[循环翻页] 第{len(image_files)}张（最后一张） -> 第1张")
                    self.image_changed.emit(0)
                    self.show_current_image()
                else:
                    self._ui.show_toast('info', "已经是最后一张图片了！")

    def _record_direction(self, direction: int):
        """记录翻页方向（优化3：智能预加载）

        Args:
            direction: 1=向前（下一张），-1=向后（上一张）
        """
        if 'direction_history' not in self._user_behavior:
            self._user_behavior['direction_history'] = []

        self._user_behavior['direction_history'].append(direction)

        # 只保留最近10次
        if len(self._user_behavior['direction_history']) > 10:
            self._user_behavior['direction_history'] = self._user_behavior['direction_history'][-10:]

    def _should_enable_loop(self) -> bool:
        """判断当前是否应该启用循环翻页（保持与原逻辑一致）"""
        try:
            # 动态刷新配置，确保开关即时生效（避免重启才能应用）
            app_config = self._state.app_config
            if hasattr(app_config, 'reload_config'):
                app_config.reload_config()
        except Exception as e:
            self._logger.debug(f"[循环翻页] 刷新配置失败: {e}")

        # 检查是否为网络路径
        is_network = self._state.is_network_path

        app_config = self._state.app_config
        if is_network:
            # 网络路径：使用网络循环开关
            loop_enabled = getattr(app_config, 'network_loop_enabled', True) if app_config else True
            self._logger.debug(f"[循环翻页] 网络路径，循环开关：{'开启' if loop_enabled else '关闭'}")
            return loop_enabled
        else:
            # 本地路径：使用本地循环开关
            loop_enabled = getattr(app_config, 'local_loop_enabled', True) if app_config else True
            self._logger.debug(f"[循环翻页] 本地路径，循环开关：{'开启' if loop_enabled else '关闭'}")
            return loop_enabled

    # ========== 图片跳转 ==========

    def jump_to_image(self, index: int):
        """跳转到指定索引的图片

        Args:
            index: 目标图片的索引（0-based）
        """
        try:
            image_files = self._state.image_files

            if not image_files or index < 0 or index >= len(image_files):
                self._logger.warning(f"无效的图片索引: {index}, 总图片数: {len(image_files) if image_files else 0}")
                return

            # 设置当前索引
            self._mutator.set_current_index(index)
            self._logger.info(f"跳转到图片索引: {index} / {len(image_files)}")

            # 发射信号
            self.image_changed.emit(index)

            # 显示图片
            self.show_current_image()

            # 同步图片列表选中状态
            self.sync_image_list_selection()

        except Exception as e:
            self._logger.error(f"跳转到图片索引 {index} 失败: {e}")

    # ========== 列表同步 ==========

    def sync_image_list_selection(self):
        """同步图片列表的选中状态（保留原有的索引映射和滚动逻辑）"""
        try:
            from PyQt6.QtCore import QItemSelectionModel
            from PyQt6.QtWidgets import QAbstractItemView

            model = self._image_list_model
            if not model:
                return

            current_index = self._state.current_index

            # Codex Review修复：过滤后需要将original_index转换为filtered_row
            original_to_filtered = self._get_original_to_filtered_index()
            if original_to_filtered is not None:
                # 有过滤：查找当前图片在过滤列表中的行号
                filtered_row = original_to_filtered.get(current_index)
                if filtered_row is not None:
                    # 当前图片在过滤列表中
                    idx = model.index(filtered_row, 0)
                    if idx.isValid():
                        self._image_list.selectionModel().setCurrentIndex(
                            idx,
                            QItemSelectionModel.SelectionFlag.ClearAndSelect
                        )
                        self._image_list.scrollTo(idx, QAbstractItemView.ScrollHint.EnsureVisible)
                else:
                    # 当前图片被过滤掉了，清除选中
                    self._image_list.selectionModel().clearSelection()
            else:
                # 没有过滤：直接使用current_index作为行号
                if 0 <= current_index < model.rowCount():
                    idx = model.index(current_index, 0)
                    if idx.isValid():
                        self._image_list.selectionModel().setCurrentIndex(
                            idx,
                            QItemSelectionModel.SelectionFlag.ClearAndSelect
                        )
                        self._image_list.scrollTo(idx, QAbstractItemView.ScrollHint.EnsureVisible)

        except Exception as e:
            self._logger.debug(f"同步图片列表选中状态失败: {e}")

    # ========== 删除后导航 ==========

    def select_after_removal(self, original_index: int) -> None:
        """
        删除图片后智能选择下一张可见图片

        在过滤模式下删除图片后，根据原始索引智能选择最近的可见图片：
        1. 优先选择原始索引之后的第一张可见图片
        2. 如果后面没有了，选择原始索引之前的最后一张可见图片
        3. 如果都没有，显示toast提示

        Args:
            original_index: 删除前的图片索引
        """
        try:
            visible_indices = self._get_visible_indices()

            if visible_indices is not None:
                # 筛选模式：移除当前索引后再找最近可见项
                # Codex修复：排除被移除的索引，确保跳到其他图片
                candidates = [i for i in visible_indices if i != original_index]
                if not candidates:
                    self._mutator.set_current_index(-1)
                    self._ui.show_toast('info', "当前没有可显示的图片")
                    self.sync_image_list_selection()
                    return

                # 先找原始索引之后的第一张可见图片
                next_visible = next((i for i in candidates if i > original_index), None)
                if next_visible is None:
                    # 如果后面没有，找原始索引之前的最后一张可见图片
                    next_visible = next((i for i in reversed(candidates) if i < original_index), None)

                if next_visible is None:
                    # 没有可见图片了
                    self._mutator.set_current_index(-1)
                    self._ui.show_toast('info', "当前没有可显示的图片")
                    self.sync_image_list_selection()
                    return

                target_index = next_visible
            else:
                # 无筛选模式：直接跳到下一张（如果有）
                image_files = self._state.image_files
                if not image_files:
                    self._mutator.set_current_index(-1)
                    self._ui.show_toast('info', "当前没有可显示的图片")
                    self.sync_image_list_selection()
                    return

                # 修复：删除/分类后应该跳到下一张，而不是停留在原索引
                # 如果原索引后还有图片，跳到下一张；否则跳到前一张
                if original_index < len(image_files) - 1:
                    target_index = original_index + 1  # 下一张
                elif original_index > 0:
                    target_index = original_index - 1  # 前一张
                else:
                    target_index = 0  # 只剩一张或第一张

            # 更新索引并发射信号
            self._mutator.set_current_index(target_index)
            if target_index >= 0:
                self.image_changed.emit(target_index)

            # 同步列表选中并刷新当前图片
            self.sync_image_list_selection()
            self.show_current_image()

        except Exception as e:
            self._logger.debug(f"删除后导航失败: {e}")

    # ========== 预加载 ==========

    def preload_immediate_images(self):
        """立即预取主导航方向的3张图片，保证快速分类的下一屏命中。"""
        image_files = self._state.image_files
        current_index = self._state.current_index
        if not image_files or current_index < 0:
            return

        direction_history = self._user_behavior.get('direction_history', [])
        primary_direction = -1 if direction_history and direction_history[-1] < 0 else 1
        visible_indices = self._get_visible_indices()

        candidate_indices = []
        if visible_indices is not None and current_index in visible_indices:
            current_position = visible_indices.index(current_index)
            if primary_direction > 0:
                candidate_indices = visible_indices[
                    current_position + 1:current_position + 4
                ]
            else:
                candidate_indices = list(reversed(
                    visible_indices[max(0, current_position - 3):current_position]
                ))
        elif primary_direction > 0:
            candidate_indices = list(range(
                current_index + 1,
                min(len(image_files), current_index + 4),
            ))
        else:
            candidate_indices = list(range(
                current_index - 1,
                max(-1, current_index - 4),
                -1,
            ))

        preload_paths = []
        for index in candidate_indices:
            if 0 <= index < len(image_files):
                preload_paths.append(
                    self._state.get_real_file_path(image_files[index])
                )

        if preload_paths:
            self._loader.preload_images(preload_paths)

    def preload_adjacent_images(self):
        """预加载相邻图片（优化3：智能预加载范围）"""
        image_files = self._state.image_files
        current_index = self._state.current_index

        if not image_files or current_index < 0:
            return

        # 优化3：判断翻页方向（基于最近10次翻页的众数）
        direction_history = self._user_behavior.get('direction_history', [])
        if len(direction_history) >= 3:
            # 计算众数方向：1=向前（下一张），-1=向后（上一张）
            from collections import Counter
            direction_counts = Counter(direction_history[-10:])  # 最近10次
            primary_direction = direction_counts.most_common(1)[0][0]
        else:
            # 历史不足，默认向前
            primary_direction = 1

        # 优化3：根据网络/本地环境调整预加载范围
        is_network = self._state.is_network_path

        if is_network:
            # 网络路径：保守策略
            forward_range = 8   # 主方向8张
            backward_range = 2  # 反方向2张
        else:
            # 缓存默认仅30项，预加载窗口必须小于容量，否则每次都会
            # 淘汰下一轮仍需要的图片并反复解码。
            forward_range = 20  # 主方向20张
            backward_range = 5  # 反方向5张

        # 根据主方向调整范围
        if primary_direction == 1:  # 向前翻页
            start_idx = max(0, current_index - backward_range)
            end_idx = min(len(image_files), current_index + forward_range + 1)
        else:  # 向后翻页
            start_idx = max(0, current_index - forward_range)
            end_idx = min(len(image_files), current_index + backward_range + 1)

        # 预加载指定范围内的图片
        preload_paths = []
        for i in range(start_idx, end_idx):
            if i != current_index:  # 跳过当前图片
                img_path = image_files[i]
                # 计算文件的实际路径（根据操作模式和分类状态）
                real_path = self._state.get_real_file_path(img_path)
                preload_paths.append(real_path)

        # 批量预加载
        if preload_paths:
            self._loader.preload_images(preload_paths)
