"""
文件管理器模块

提供文件操作、同步和管理功能，包括文件移动、复制、同步等操作。
"""

import copy
import os
import logging
import shutil
import threading
from pathlib import Path
from PyQt6.QtCore import QThread, pyqtSignal
from utils.exceptions import FileOperationError
from utils.file_operations import retry_file_operation, is_network_path
from utils.performance import performance_monitor


class FileSyncThread(QThread):
    """后台文件同步线程，复用 FileStateManager 处理分类与移出状态同步"""
    sync_progress = pyqtSignal(str)  # 同步进度信号
    sync_completed = pyqtSignal(dict)  # 同步完成信号

    def __init__(self):
        super().__init__()
        self.current_dir = None
        self.categories = set()
        self.classified_images = {}
        self.removed_images = set()
        self.running = True
        self.quick_mode = False
        self.logger = logging.getLogger(__name__)
        self._lock = threading.Lock()
        self._pending_request = None

    def sync_classification(
        self,
        current_dir,
        categories,
        classified_images,
        removed_images,
        quick_mode=False,
        sync_token=0,
    ):
        """提交后台分类状态同步请求（在调用线程中先固定基准快照以保证线程安全）"""
        if not current_dir:
            return

        target_dir = Path(current_dir)
        categories_list = list(categories)
        base_classified = copy.deepcopy(classified_images)
        base_removed = set(removed_images)

        with self._lock:
            self.current_dir = target_dir
            self.categories = set(categories_list)
            self.classified_images = base_classified
            self.removed_images = base_removed
            self.quick_mode = quick_mode
            self.running = True
            self._pending_request = (
                target_dir,
                categories_list,
                base_classified,
                base_removed,
                quick_mode,
                sync_token,
            )

        if not self.isRunning():
            self.start()

    @performance_monitor
    def run(self):
        """循环处理最新待执行的同步请求"""
        while True:
            with self._lock:
                if not self.running or self._pending_request is None:
                    return
                request = self._pending_request
                self._pending_request = None

            (
                current_dir,
                categories_list,
                base_classified,
                base_removed,
                _quick_mode,
                sync_token,
            ) = request
            self._execute_single_sync(
                current_dir=current_dir,
                categories_list=categories_list,
                base_classified=base_classified,
                base_removed=base_removed,
                sync_token=sync_token,
            )

    def _execute_single_sync(
        self,
        *,
        current_dir: Path,
        categories_list: list,
        base_classified: dict,
        base_removed: set,
        sync_token: int,
    ) -> None:
        """对单次目录快照调用 FileStateManager 执行磁盘状态同步"""
        # 延迟导入避免 core -> ui 顶层循环导入
        from ui.managers.file_state_manager import FileStateManager

        try:
            self.sync_progress.emit("开始同步文件分类状态...")
            self.logger.info("开始后台文件分类同步...")

            working_classified = copy.deepcopy(base_classified)
            working_removed = set(base_removed)

            state_manager = FileStateManager(
                current_dir=current_dir,
                categories=categories_list,
                classified_images=working_classified,
                removed_images=working_removed,
            )
            details = state_manager.sync_file_states()

            with self._lock:
                if not self.running:
                    return

            self.sync_progress.emit("同步完成，准备结果...")

            invalid_count = len(details["invalid_classifications"]) + len(
                details["removed_files"]
            )
            new_classified_count = len(details["new_classifications"])
            new_removed_count = len(details["new_removals"])
            moved_count = len(details["moved_files"])

            sync_report = []
            if invalid_count:
                sync_report.append(f"清理了 {invalid_count} 条无效记录")
            if moved_count:
                sync_report.append(f"发现 {moved_count} 个文件位置变化")
            if new_classified_count:
                sync_report.append(f"发现 {new_classified_count} 个新分类文件")
            if new_removed_count:
                sync_report.append(f"发现 {new_removed_count} 个新移出文件")

            sync_result = {
                "sync_token": sync_token,
                "target_dir": str(current_dir),
                "base_classified_images": base_classified,
                "base_removed_images": base_removed,
                "classified_images": working_classified,
                "removed_images": working_removed,
                "changes_detected": details["changes_detected"],
                "sync_details": details,
                "invalid_records": invalid_count,
                "new_discoveries": new_classified_count + new_removed_count,
                "duplicates": 0,
                "sync_report": sync_report,
                "has_more": False,
            }

            self.logger.info("后台文件同步完成")
            self.sync_completed.emit(sync_result)

        except Exception as e:
            self.logger.error(f"后台文件同步失败: {str(e)}")
            error_result = {
                "error": str(e),
                "sync_token": sync_token,
                "target_dir": str(current_dir),
                "classified_images": {},
                "removed_images": set(),
                "changes_detected": False,
                "invalid_records": 0,
                "new_discoveries": 0,
                "duplicates": 0,
            }
            self.sync_completed.emit(error_result)

    def stop(self):
        """停止同步并清空排队请求"""
        with self._lock:
            self.running = False
            self._pending_request = None
        self.wait()


class FileOperationManager:
    """文件操作管理器 - 统一管理文件移动、复制、同步等操作"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.file_sync = FileSyncThread()
        self._lock = threading.Lock()
        
    def setup_sync_connections(self, progress_callback, completed_callback):
        """设置文件同步回调连接"""
        try:
            self.file_sync.sync_progress.connect(progress_callback)
            self.file_sync.sync_completed.connect(completed_callback)
        except Exception as e:
            raise FileOperationError(f"设置同步连接失败: {e}")
        
    def start_background_sync(
        self,
        current_dir,
        categories,
        classified_images,
        removed_images,
        quick_mode=False,
        sync_token=0,
    ):
        """启动后台文件同步（支持覆盖排队最新请求，避免切换目录时漏同步）"""
        with self._lock:
            try:
                self.file_sync.sync_classification(
                    current_dir,
                    categories,
                    classified_images,
                    removed_images,
                    quick_mode=quick_mode,
                    sync_token=sync_token,
                )
            except Exception as e:
                raise FileOperationError(f"启动后台同步失败: {e}")
        
    def execute_file_operation(self, operation_func, max_retries=3):
        """执行文件操作（带重试机制）"""
        try:
            return retry_file_operation(operation_func, max_retries)
        except Exception as e:
            raise FileOperationError(f"文件操作执行失败: {e}")
        
    def is_network_path(self, path):
        """检查是否为网络路径"""
        return is_network_path(path)
    
    def move_file(self, src_path, dst_path):
        """移动文件"""
        def move_operation():
            shutil.move(str(src_path), str(dst_path))
            
        return self.execute_file_operation(move_operation)
    
    def copy_file(self, src_path, dst_path):
        """复制文件"""
        def copy_operation():
            shutil.copy2(str(src_path), str(dst_path))
            
        return self.execute_file_operation(copy_operation)
    
    def delete_file(self, file_path):
        """删除文件"""
        def delete_operation():
            os.remove(str(file_path))
            
        return self.execute_file_operation(delete_operation)
    
    def create_directory(self, dir_path):
        """创建目录"""
        def create_operation():
            Path(dir_path).mkdir(parents=True, exist_ok=True)
            
        return self.execute_file_operation(create_operation)
    
    def stop_sync(self):
        """停止文件同步"""
        if self.file_sync.isRunning():
            self.file_sync.stop()
