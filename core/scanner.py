"""
文件扫描器模块

提供目录文件的智能扫描功能，支持分批加载和网络路径优化。
"""

import os
import logging
import time
from pathlib import Path
from PyQt6.QtCore import QThread, pyqtSignal
from utils.exceptions import DirectoryScanError
from utils.file_operations import is_network_path
from utils.performance import performance_monitor


class FileScannerThread(QThread):
    """文件扫描线程 - 智能分批扫描策略"""
    initial_batch_ready = pyqtSignal(list)  # 初始批次准备就绪
    files_found = pyqtSignal(list)  # 发现新的文件批次
    scan_progress = pyqtSignal(str)  # 扫描进度
    scan_finished = pyqtSignal(int)  # 扫描完成，传递总文件数
    
    def __init__(self):
        super().__init__()
        self.current_dir = None
        self.cancelled = False
        self.image_extensions = {'.jpg', '.jpeg', '.png', '.bmp', '.gif', '.tiff', '.webp'}
        self.logger = logging.getLogger(__name__)
        
    def scan_directory(self, directory):
        """开始扫描目录"""
        try:
            # 修复：如果线程已在运行，先等待完成
            if self.isRunning():
                self.logger.warning("扫描线程已在运行，取消当前扫描并等待完成")
                self.cancel_scan()
                self.wait(2000)  # 等待最多2秒
                if self.isRunning():
                    self.logger.error("无法终止正在运行的扫描线程")
                    raise DirectoryScanError("扫描线程已在运行，无法启动新扫描")

            self.current_dir = Path(directory)
            self.cancelled = False
            self.start()
        except Exception as e:
            raise DirectoryScanError(f"开始扫描目录失败: {e}")
        
    def cancel_scan(self):
        """取消扫描"""
        self.cancelled = True
        
    def _is_network_path(self, path):
        """检查是否为网络路径（兼容 UNC 路径与映射网络盘符）"""
        return is_network_path(path)
        
    @performance_monitor
    def _quick_scan_for_initial_batch(self, directory, target_count=100):
        """快速扫描获取初始批次文件（使用 os.scandir 避免逐文件额外 stat RPC）"""
        files = []
        # 针对网络路径大幅减少初始批次，提高响应速度
        is_network = self._is_network_path(directory)
        if is_network:
            actual_target = min(10, target_count)  # 网络路径只取10张，极速响应
        else:
            actual_target = min(30, target_count)  # 本地路径取30张，平衡响应性和展示效果
        
        try:
            # 优先使用 os.scandir 扫描根目录（复用目录项文件属性，零额外 stat）
            with os.scandir(str(directory)) as entries:
                for entry in entries:
                    if self.cancelled:
                        break
                    ext = os.path.splitext(entry.name)[1].lower()
                    if ext in self.image_extensions and entry.is_file(follow_symlinks=False):
                        files.append(Path(entry.path))
                        if len(files) >= actual_target:
                            break
            
            # 网络路径优化：如果已有文件就立即返回，不继续扫描子目录
            if is_network and len(files) > 0:
                self.logger.info(f"[快速扫描] 网络路径获得{len(files)}张图片，立即返回避免延迟")
                return self._smart_sort_files(files)[:actual_target]
            
            # 如果根目录文件不够，使用 os.walk 有限度扫描子目录
            if len(files) < actual_target and not self.cancelled:
                scan_dirs = 0
                max_scan_dirs = 5 if is_network else 20
                existing = {str(f) for f in files}
                for root, _dirs, filenames in os.walk(str(directory)):
                    if self.cancelled:
                        break
                    if root == str(directory):
                        continue
                    scan_dirs += 1
                    if scan_dirs > max_scan_dirs:
                        break
                    for filename in filenames:
                        if self.cancelled:
                            break
                        ext = os.path.splitext(filename)[1].lower()
                        if ext in self.image_extensions:
                            full_path = os.path.join(root, filename)
                            if full_path not in existing:
                                existing.add(full_path)
                                files.append(Path(full_path))
                                if len(files) >= actual_target:
                                    break
                    if len(files) >= actual_target:
                        break
                            
            # 智能排序：优先显示可能的图片
            sorted_files = self._smart_sort_files(files)
            return sorted_files[:actual_target]
            
        except Exception as e:
            self.logger.error(f"快速扫描失败: {e}")
            raise DirectoryScanError(f"快速扫描失败: {e}")
            
    def _smart_sort_files(self, files):
        """智能排序文件：优先显示重要文件"""
        def sort_key(file_path):
            name = file_path.name.lower()
            # 优先级：jpg > png > 其他，按文件名排序
            ext_priority = {'jpg': 1, 'jpeg': 1, 'png': 2, 'bmp': 3}
            ext = file_path.suffix.lower().lstrip('.')
            priority = ext_priority.get(ext, 9)
            return (priority, name)
            
        return sorted(files, key=sort_key)
        
    @performance_monitor
    def run(self):
        """执行智能扫描"""
        if not self.current_dir or not self.current_dir.exists():
            self.scan_finished.emit(0)
            return
            
        try:
            is_network = self._is_network_path(self.current_dir)
            self.logger.info(f"开始智能扫描目录: {self.current_dir}")
            
            if is_network:
                self.logger.info("检测到网络路径，使用保守扫描策略")
            
            # 第一阶段：跳过无谓的全目录预计数遍历，直接开始快速扫描首批文件
            if is_network:
                self.logger.info("检测到网络路径，跳过目录统计直接开始扫描")
                self.scan_progress.emit("网络路径快速扫描中...")
            else:
                self.scan_progress.emit("正在准备初始批次文件...")
                
            # 第二阶段：快速准备初始批次
            initial_batch = self._quick_scan_for_initial_batch(self.current_dir, 100)
            
            if initial_batch and not self.cancelled:
                self.logger.info(f"初始批次准备完成: {len(initial_batch)} 个文件")
                self.initial_batch_ready.emit(initial_batch)
                
            # 第三阶段：全面扫描剩余文件
            if is_network:
                self.scan_progress.emit("网络路径后台扫描中...")
                self.logger.info("开始网络路径优化扫描...")
            else:
                self.scan_progress.emit("开始全面扫描...")
                self.logger.info("开始全面扫描...")
            
            all_files_count = 0
            # 使用较大批次（500）减少跨线程信号与主线程唤醒开销
            batch_size = 500
            current_batch = []
            initial_paths = {str(f) for f in initial_batch}  # 避免重复
            
            # 使用os.walk进行更快的文件扫描
            try:
                for root, dirs, files in os.walk(str(self.current_dir)):
                    if self.cancelled:
                        break
                    
                    # 过滤并处理图片文件
                    for filename in files:
                        if self.cancelled:
                            break
                            
                        # 快速检查扩展名
                        ext = os.path.splitext(filename)[1].lower()
                        if ext in self.image_extensions:
                            full_path = os.path.join(root, filename)
                            
                            if full_path not in initial_paths:  # 避免重复
                                all_files_count += 1
                                current_batch.append(Path(full_path))
                                
                                # 批次发送
                                if len(current_batch) >= batch_size:
                                    self.files_found.emit(current_batch)
                                    current_batch = []
                    
                    # 每处理一个目录，让出CPU时间，避免阻塞
                    if len(dirs) > 0:
                        if is_network:
                            if all_files_count % 200 == 0:
                                self.msleep(2)
                        else:
                            self.msleep(1)
                        
            except Exception as e:
                self.logger.error(f"扫描过程出错: {e}")
                raise DirectoryScanError(f"扫描过程出错: {e}")
            
            # 发送最后一批
            if current_batch and not self.cancelled:
                self.files_found.emit(current_batch)
            
            # 计算总数（包括初始批次）
            total_count = len(initial_batch) + all_files_count
            
            if not self.cancelled:
                self.logger.info(f"文件扫描完成，总计 {total_count} 个图片文件")
                self.scan_finished.emit(total_count)
                
        except DirectoryScanError:
            raise
        except Exception as e:
            self.logger.error(f"文件扫描异常: {e}")
            raise DirectoryScanError(f"文件扫描异常: {e}")
