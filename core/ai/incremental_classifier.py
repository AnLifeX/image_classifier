"""Incremental class-balanced KNN over fixed image embeddings."""

import logging
import math
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

from .contracts import AI_REMOVAL_LABEL, PredictionResult, PredictionSuggestion
from .feature_extractor import (
    OnnxEmbeddingExtractor,
    decode_rgb_images_parallel,
    read_rgb_image,
    read_rgb_image_fast,
)

_DEFAULT_READ_RGB_IMAGE = read_rgb_image


TrainingSample = Tuple[str, str, str]
ProgressCallback = Callable[[int, int], None]


def inspect_feature_store(cache_path: Path) -> Dict[str, object]:
    """Validate a reusable feature store without loading its source images."""
    cache_path = Path(cache_path)
    try:
        with np.load(cache_path, allow_pickle=False) as stored:
            required = {"store_version", "model_id", "paths", "labels", "deep", "colors"}
            missing = required.difference(stored.files)
            if missing:
                raise ValueError(f"缺少字段：{', '.join(sorted(missing))}")
            store_version = int(stored["store_version"][0])
            model_id = str(stored["model_id"][0])
            paths = stored["paths"].astype(str)
            labels = stored["labels"].astype(str)
            deep = stored["deep"]
            colors = stored["colors"]
    except ValueError:
        raise
    except Exception as error:
        raise ValueError(f"无法读取 AI 特征库：{error}") from error

    if store_version != IncrementalEmbeddingClassifier.STORE_VERSION:
        raise ValueError(
            f"特征库版本不兼容（文件版本 {store_version}，"
            f"当前版本 {IncrementalEmbeddingClassifier.STORE_VERSION}）"
        )
    sample_count = len(paths)
    if len(labels) != sample_count:
        raise ValueError("图片标识与类别标签数量不一致")
    if deep.ndim != 2 or deep.shape[0] != sample_count:
        raise ValueError("视觉特征数量或维度不正确")
    if colors.ndim != 2 or colors.shape[0] != sample_count:
        raise ValueError("颜色特征数量或维度不正确")
    class_counts: Dict[str, int] = {}
    for label in labels.tolist():
        class_counts[label] = class_counts.get(label, 0) + 1
    return {
        "store_version": store_version,
        "model_id": model_id,
        "sample_count": sample_count,
        "class_counts": class_counts,
    }


class IncrementalEmbeddingClassifier:
    """A reusable engine whose public result is independent of model internals."""

    STORE_VERSION = 1
    RECENT_FEATURE_LIMIT = 64

    def __init__(
        self,
        model_dir: Path,
        cache_path: Path,
        preferred_provider: str = "auto",
        logger: Optional[logging.Logger] = None,
    ) -> None:
        self.logger = logger or logging.getLogger(__name__)
        self.extractor = OnnxEmbeddingExtractor(
            model_dir=model_dir,
            preferred_provider=preferred_provider,
            logger=self.logger,
        )
        classifier_config = self.extractor.manifest.get("classifier", {})
        self.neighbors_per_class = int(classifier_config.get("neighbors_per_class", 5))
        self.color_weight = float(classifier_config.get("spatial_color_weight", 0.6))
        self.uncertain_margin = float(classifier_config.get("uncertain_margin", 0.03))
        self.removal_uncertain_margin = float(
            classifier_config.get("removal_uncertain_margin", 0.05)
        )
        self.removal_min_similarity = float(
            classifier_config.get("removal_min_similarity", 0.65)
        )
        self.embedding_dimensions = int(self.extractor.manifest["output"]["dimensions"])
        self.color_dimensions = 512
        self.cache_path = Path(cache_path)
        self.paths: List[str] = []
        self.labels: List[str] = []
        self._path_to_index: Dict[str, int] = {}
        self._label_row_indices: Dict[str, np.ndarray] = {}
        self._label_index_dirty = True
        self._pending_index_updates = 0
        self._deep_buf = np.empty((0, self.embedding_dimensions), dtype=np.float32)
        self._color_buf = np.empty((0, self.color_dimensions), dtype=np.float32)
        self._combined_buf = np.empty(
            (0, self.embedding_dimensions + self.color_dimensions),
            dtype=np.float32,
        )
        self.deep_features = self._deep_buf[:0]
        self.color_features = self._color_buf[:0]
        self.combined_features = self._combined_buf[:0]
        self.color_mean = np.zeros((1, self.color_dimensions), dtype=np.float32)
        self.color_std = np.ones((1, self.color_dimensions), dtype=np.float32)
        self._recent_features: OrderedDict[str, Tuple[np.ndarray, np.ndarray]] = (
            OrderedDict()
        )
        self._lock = threading.RLock()
        self._extractor_lock = threading.Lock()
        self._save_lock = threading.Lock()
        self._load_store()

    @property
    def provider_label(self) -> str:
        return self.extractor.provider_label

    @property
    def uses_gpu(self) -> bool:
        return bool(
            getattr(
                self.extractor,
                "uses_gpu",
                self.provider_label.startswith("NVIDIA GPU"),
            )
        )

    @property
    def model_id(self) -> str:
        return self.extractor.model_id

    @property
    def sample_count(self) -> int:
        return len(self.paths)

    @property
    def class_counts(self) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for label in self.labels:
            counts[label] = counts.get(label, 0) + 1
        return counts

    def rekey_samples(self, namespace: str) -> None:
        """Detach imported exemplars from source paths that may no longer exist."""
        with self._lock:
            self.paths = [
                f"__imported_ai_sample__/{namespace}/{index}"
                for index in range(len(self.paths))
            ]
            self._rebuild_path_index()

    def _rebuild_path_index(self) -> None:
        self._path_to_index = {path: index for index, path in enumerate(self.paths)}
        self._label_index_dirty = True

    def _ensure_label_row_indices(self) -> Dict[str, np.ndarray]:
        if not self._label_index_dirty and len(self.paths) == sum(
            len(idx) for idx in self._label_row_indices.values()
        ):
            return self._label_row_indices
        grouped: Dict[str, List[int]] = {}
        for index, label in enumerate(self.labels):
            grouped.setdefault(label, []).append(index)
        self._label_row_indices = {
            label: np.asarray(indices, dtype=np.intp)
            for label, indices in grouped.items()
        }
        self._label_index_dirty = False
        return self._label_row_indices

    def _reset_feature_buffers(
        self, deep: np.ndarray, color: np.ndarray
    ) -> None:
        n = len(deep)
        self._deep_buf = np.ascontiguousarray(deep, dtype=np.float32)
        self._color_buf = np.ascontiguousarray(color, dtype=np.float32)
        self.deep_features = self._deep_buf[:n]
        self.color_features = self._color_buf[:n]

    def _ensure_buffer_capacity(self, required: int) -> None:
        n = len(self.deep_features)
        if self._deep_buf.shape[0] < n or self._deep_buf[:n].base is not self.deep_features.base and self._deep_buf is not self.deep_features:
            # 兼容外部/测试直接替换 self.deep_features / self.color_features 属性的场景
            self._deep_buf = np.ascontiguousarray(self.deep_features, dtype=np.float32)
            self._color_buf = np.ascontiguousarray(self.color_features, dtype=np.float32)
            self._combined_buf = np.ascontiguousarray(
                self.combined_features, dtype=np.float32
            )
        if required <= self._deep_buf.shape[0]:
            return
        new_cap = max(required, max(64, self._deep_buf.shape[0] * 2))
        new_deep = np.empty((new_cap, self.embedding_dimensions), dtype=np.float32)
        new_color = np.empty((new_cap, self.color_dimensions), dtype=np.float32)
        if n > 0:
            new_deep[:n] = self.deep_features
            new_color[:n] = self.color_features
        self._deep_buf = new_deep
        self._color_buf = new_color
        self.deep_features = self._deep_buf[:n]
        self.color_features = self._color_buf[:n]

        comb_dim = self.embedding_dimensions + self.color_dimensions
        if self._combined_buf.shape[0] < new_cap:
            new_comb = np.empty((new_cap, comb_dim), dtype=np.float32)
            cn = len(self.combined_features)
            if cn > 0:
                new_comb[:cn] = self.combined_features
            self._combined_buf = new_comb
            self.combined_features = self._combined_buf[:cn]

    def _load_store(self) -> None:
        if not self.cache_path.exists():
            return
        try:
            with np.load(self.cache_path, allow_pickle=False) as stored:
                if int(stored["store_version"][0]) != self.STORE_VERSION:
                    return
                if str(stored["model_id"][0]) != self.extractor.model_id:
                    return
                self.paths = stored["paths"].astype(str).tolist()
                self.labels = stored["labels"].astype(str).tolist()
                self.deep_features = stored["deep"].astype(np.float32)
                self.color_features = stored["colors"].astype(np.float32)
            if self.deep_features.shape != (
                len(self.paths),
                self.embedding_dimensions,
            ):
                raise ValueError("深度特征缓存维度不匹配")
            if self.color_features.shape != (
                len(self.paths),
                self.color_dimensions,
            ):
                raise ValueError("颜色特征缓存维度不匹配")
            if len(self.labels) != len(self.paths):
                raise ValueError("特征缓存标签数量不匹配")
            self._reset_feature_buffers(self.deep_features, self.color_features)
            self._rebuild_path_index()
            self._rebuild_index()
        except Exception as error:
            self.logger.warning("AI 特征缓存读取失败，将重新建立: %s", error)
            self.paths = []
            self.labels = []
            self._reset_feature_buffers(
                np.empty((0, self.embedding_dimensions), dtype=np.float32),
                np.empty((0, self.color_dimensions), dtype=np.float32),
            )
            self._rebuild_path_index()

    def save(self) -> None:
        with self._lock:
            cache_path = self.cache_path
            model_id = self.extractor.model_id
            paths = np.asarray(self.paths)
            labels = np.asarray(self.labels)
            deep_features = self.deep_features.astype(np.float16)
            color_features = self.color_features.astype(np.float16)
        with self._save_lock:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            temporary_path = cache_path.with_suffix(".tmp")
            with open(temporary_path, "wb") as cache_file:
                np.savez_compressed(
                    cache_file,
                    store_version=np.asarray([self.STORE_VERSION]),
                    model_id=np.asarray([model_id]),
                    paths=paths,
                    labels=labels,
                    deep=deep_features,
                    colors=color_features,
                )
            temporary_path.replace(cache_path)

    def synchronize(
        self,
        samples: Sequence[TrainingSample],
        progress_callback: Optional[ProgressCallback] = None,
    ) -> Tuple[int, int]:
        """Align the local feature store with current human-confirmed labels."""
        sample_by_path = {
            logical_path: (actual_path, label)
            for logical_path, actual_path, label in samples
        }
        with self._lock:
            old_indices = {path: index for index, path in enumerate(self.paths)}
            retained_paths = []
            retained_labels = []
            retained_deep = []
            retained_colors = []
            missing = []
            for logical_path, (actual_path, label) in sample_by_path.items():
                old_index = old_indices.get(logical_path)
                if old_index is None:
                    missing.append((logical_path, actual_path, label))
                    continue
                retained_paths.append(logical_path)
                retained_labels.append(label)
                retained_deep.append(self.deep_features[old_index])
                retained_colors.append(self.color_features[old_index])

            self.paths = retained_paths
            self.labels = retained_labels
            self._reset_feature_buffers(
                self._stack_or_empty(retained_deep, self.embedding_dimensions),
                self._stack_or_empty(retained_colors, self.color_dimensions),
            )
            self._rebuild_path_index()

        extracted = self._extract_and_append_batches(missing, progress_callback)

        with self._lock:
            self._rebuild_index()
            self.save()
        return extracted, len(missing) - extracted

    def merge(
        self,
        samples: Sequence[TrainingSample],
        progress_callback: Optional[ProgressCallback] = None,
    ) -> Tuple[int, int]:
        """Add or relabel samples without discarding the existing feature store."""
        sample_by_path = {
            logical_path: (actual_path, label)
            for logical_path, actual_path, label in samples
        }
        missing = []
        with self._lock:
            old_indices = {path: index for index, path in enumerate(self.paths)}
            for logical_path, (actual_path, label) in sample_by_path.items():
                old_index = old_indices.get(logical_path)
                if old_index is None:
                    missing.append((logical_path, actual_path, label))
                else:
                    self.labels[old_index] = label
            self._label_index_dirty = True

        extracted = self._extract_and_append_batches(missing, progress_callback)

        with self._lock:
            self._rebuild_index()
            self.save()
        return extracted, len(missing) - extracted

    def _input_min_side(self) -> int:
        return max(
            int(getattr(self.extractor, "input_width", 224)),
            int(getattr(self.extractor, "input_height", 224)),
        )

    def _decode_path(self, path_str: str, min_side: int) -> np.ndarray:
        if read_rgb_image is not _DEFAULT_READ_RGB_IMAGE:
            return read_rgb_image(path_str)
        return read_rgb_image_fast(path_str, min_side=min_side)

    def _decode_paths_batch(
        self,
        actual_paths: Sequence[str],
        min_side: int,
        executor: Optional[ThreadPoolExecutor] = None,
    ) -> List[Tuple[Optional[np.ndarray], Optional[Exception]]]:
        if read_rgb_image is not _DEFAULT_READ_RGB_IMAGE:
            results = []
            for p in actual_paths:
                try:
                    results.append((read_rgb_image(p), None))
                except Exception as error:
                    results.append((None, error))
            return results
        return decode_rgb_images_parallel(
            actual_paths,
            min_side=min_side,
            max_workers=4,
            executor=executor,
        )

    def _extract_and_append_batches(
        self,
        missing: Sequence[TrainingSample],
        progress_callback: Optional[ProgressCallback] = None,
    ) -> int:
        """并行解码 + 批量提取特征，按批次一次性写入缓冲区消除逐样本 np.vstack。"""
        extracted = 0
        total = len(missing)
        if total == 0:
            return 0

        batch_size = 32 if self.uses_gpu else 16
        min_side = self._input_min_side()
        worker_count = max(1, min(4, total))

        with ThreadPoolExecutor(
            max_workers=worker_count, thread_name_prefix="ai-index-decode"
        ) as decode_pool:
            for start in range(0, total, batch_size):
                batch_samples = missing[start : start + batch_size]
                actual_paths = [actual_path for _lp, actual_path, _lb in batch_samples]
                decoded_results = self._decode_paths_batch(
                    actual_paths,
                    min_side=min_side,
                    executor=decode_pool,
                )
                decoded_samples = []
                rgb_images = []
                for (logical_path, actual_path, label), (rgb, error) in zip(
                    batch_samples, decoded_results
                ):
                    if error is not None or rgb is None:
                        self.logger.warning(
                            "跳过无法提取特征的图片 %s: %s", actual_path, error
                        )
                        continue
                    rgb_images.append(rgb)
                    decoded_samples.append((logical_path, label))

                if rgb_images:
                    with self._extractor_lock:
                        deep_batch, color_batch = self.extractor.extract_batch(
                            rgb_images
                        )
                    with self._lock:
                        self._append_feature_batch(
                            [lp for lp, _ in decoded_samples],
                            [lb for _, lb in decoded_samples],
                            deep_batch,
                            color_batch,
                        )
                        extracted += len(decoded_samples)

                processed = min(start + batch_size, total)
                if progress_callback is not None:
                    progress_callback(processed, total)
        return extracted

    @staticmethod
    def _stack_or_empty(features: Iterable[np.ndarray], width: int) -> np.ndarray:
        feature_list = list(features)
        if not feature_list:
            return np.empty((0, width), dtype=np.float32)
        return np.stack(feature_list).astype(np.float32)

    def _append_feature_batch(
        self,
        paths: Sequence[str],
        labels: Sequence[str],
        deep_batch: np.ndarray,
        color_batch: np.ndarray,
    ) -> None:
        count = len(paths)
        if count == 0:
            return
        start_idx = len(self.paths)
        new_end = start_idx + count
        self._ensure_buffer_capacity(new_end)
        self._deep_buf[start_idx:new_end] = np.asarray(deep_batch, dtype=np.float32)
        self._color_buf[start_idx:new_end] = np.asarray(color_batch, dtype=np.float32)
        self.deep_features = self._deep_buf[:new_end]
        self.color_features = self._color_buf[:new_end]
        for offset, (path, label) in enumerate(zip(paths, labels)):
            self.paths.append(path)
            self.labels.append(label)
            self._path_to_index[path] = start_idx + offset
        self._label_index_dirty = True

    def _append_feature(
        self,
        path: str,
        label: str,
        deep: np.ndarray,
        color: np.ndarray,
    ) -> None:
        self._append_feature_batch(
            (path,),
            (label,),
            np.asarray(deep, dtype=np.float32).reshape(1, -1),
            np.asarray(color, dtype=np.float32).reshape(1, -1),
        )

    def _append_combined_row(self, deep: np.ndarray, color: np.ndarray) -> None:
        """增量追加单条归一化组合特征到缓存矩阵，避免每次交互学习全表重算。"""
        n_after = len(self.paths)
        comb_dim = self.embedding_dimensions + self.color_dimensions
        if self._combined_buf.shape[0] < n_after:
            new_cap = max(n_after, max(64, self._combined_buf.shape[0] * 2))
            new_comb = np.empty((new_cap, comb_dim), dtype=np.float32)
            old_n = len(self.combined_features)
            if old_n > 0:
                new_comb[:old_n] = self.combined_features
            self._combined_buf = new_comb
        normalized_color = (color.reshape(1, -1) - self.color_mean) / np.maximum(
            self.color_std, 1e-3
        )
        normalized_color /= max(float(np.linalg.norm(normalized_color)), 1e-8)
        row = np.concatenate(
            [deep.reshape(1, -1), normalized_color * self.color_weight], axis=1
        )
        row /= max(float(np.linalg.norm(row)), 1e-8)
        self._combined_buf[n_after - 1] = row[0]
        self.combined_features = self._combined_buf[:n_after]

    def _rebuild_index(self) -> None:
        self._pending_index_updates = 0
        self._label_index_dirty = True
        if not self.paths:
            self._combined_buf = np.empty(
                (0, self.embedding_dimensions + self.color_dimensions),
                dtype=np.float32,
            )
            self.combined_features = self._combined_buf[:0]
            return
        self.color_mean = self.color_features.mean(axis=0, keepdims=True)
        self.color_std = self.color_features.std(axis=0, keepdims=True)
        normalized_colors = (self.color_features - self.color_mean) / np.maximum(
            self.color_std, 1e-3
        )
        normalized_colors /= np.maximum(
            np.linalg.norm(normalized_colors, axis=1, keepdims=True), 1e-8
        )
        combined = np.concatenate(
            [self.deep_features, normalized_colors * self.color_weight], axis=1
        )
        combined /= np.maximum(np.linalg.norm(combined, axis=1, keepdims=True), 1e-8)
        self._combined_buf = np.ascontiguousarray(combined, dtype=np.float32)
        self.combined_features = self._combined_buf[: len(self.paths)]

    def _remember_feature(self, path: str, deep: np.ndarray, color: np.ndarray) -> None:
        self._recent_features[path] = (deep.copy(), color.copy())
        self._recent_features.move_to_end(path)
        while len(self._recent_features) > self.RECENT_FEATURE_LIMIT:
            self._recent_features.popitem(last=False)

    def _score_similarities_locked(
        self,
        request_id: int,
        image_path: str,
        similarities: np.ndarray,
        allowed_categories: Sequence[str],
        label_row_indices: Dict[str, np.ndarray],
        latency_ms: float,
    ) -> PredictionResult:
        class_scores = []
        for category in allowed_categories:
            category_similarities = similarities[label_row_indices[category]]
            take = min(self.neighbors_per_class, len(category_similarities))
            best = np.partition(category_similarities, -take)[-take:]
            class_scores.append((category, float(best.mean())))
        class_scores.sort(key=lambda item: item[1], reverse=True)

        suggestions = tuple(
            PredictionSuggestion(
                category=category,
                similarity=similarity,
            )
            for category, similarity in class_scores[:3]
        )
        margin = (
            class_scores[0][1] - class_scores[1][1]
            if len(class_scores) > 1
            else math.inf
        )
        minimum_margin = self.uncertain_margin
        minimum_similarity = 0.60
        if class_scores[0][0] == AI_REMOVAL_LABEL:
            minimum_margin = max(minimum_margin, self.removal_uncertain_margin)
            minimum_similarity = max(
                minimum_similarity, self.removal_min_similarity
            )
        uncertain = (
            margin < minimum_margin
            or class_scores[0][1] < minimum_similarity
        )
        return PredictionResult(
            request_id=request_id,
            image_path=image_path,
            suggestions=suggestions,
            uncertain=uncertain,
            provider=self.provider_label,
            latency_ms=latency_ms,
        )

    def predict(
        self,
        request_id: int,
        image_path: str,
        rgb: np.ndarray,
        categories: Sequence[str],
    ) -> PredictionResult:
        started_at = time.perf_counter()
        with self._extractor_lock:
            deep, color = self.extractor.extract(rgb)
        with self._lock:
            self._remember_feature(image_path, deep, color)
            label_row_indices = self._ensure_label_row_indices()
            allowed_categories = [
                category
                for category in categories
                if category in label_row_indices and len(label_row_indices[category]) > 0
            ]
            if len(allowed_categories) < 2:
                elapsed = (time.perf_counter() - started_at) * 1000
                return PredictionResult(
                    request_id=request_id,
                    image_path=image_path,
                    suggestions=(),
                    uncertain=True,
                    provider=self.provider_label,
                    latency_ms=elapsed,
                    reason="至少需要两个各有 1 张有效人工样本的类别；零样本类别不参与预测",
                )

            normalized_color = (color.reshape(1, -1) - self.color_mean) / np.maximum(
                self.color_std, 1e-3
            )
            normalized_color /= max(float(np.linalg.norm(normalized_color)), 1e-8)
            combined = np.concatenate(
                [deep.reshape(1, -1), normalized_color * self.color_weight], axis=1
            )
            combined /= max(float(np.linalg.norm(combined)), 1e-8)
            similarities = (combined @ self.combined_features.T)[0]
            elapsed = (time.perf_counter() - started_at) * 1000
            return self._score_similarities_locked(
                request_id=request_id,
                image_path=image_path,
                similarities=similarities,
                allowed_categories=allowed_categories,
                label_row_indices=label_row_indices,
                latency_ms=elapsed,
            )

    def predict_batch_paths(
        self,
        request_id_start: int,
        image_paths: Sequence[str],
        categories: Sequence[str],
    ) -> List[PredictionResult]:
        """批量并行解码 + 一次矩阵批推理（供全自动分类高吞吐流水线使用）。"""
        if not image_paths:
            return []

        started_at = time.perf_counter()
        min_side = self._input_min_side()
        decoded = self._decode_paths_batch(
            image_paths,
            min_side=min_side,
        )

        valid_entries: List[Tuple[int, str, np.ndarray]] = []
        results: List[Optional[PredictionResult]] = [None] * len(image_paths)
        for idx, (path_str, (rgb, error)) in enumerate(zip(image_paths, decoded)):
            if error is not None or rgb is None:
                results[idx] = PredictionResult(
                    request_id=request_id_start + idx,
                    image_path=path_str,
                    suggestions=(),
                    uncertain=True,
                    provider=self.provider_label,
                    latency_ms=0.0,
                    reason=f"无法读取图片: {error}",
                )
            else:
                valid_entries.append((idx, path_str, rgb))

        if not valid_entries:
            return [res for res in results if res is not None]

        rgb_batch = [item[2] for item in valid_entries]
        with self._extractor_lock:
            deep_batch, color_batch = self.extractor.extract_batch(rgb_batch)

        with self._lock:
            label_row_indices = self._ensure_label_row_indices()
            allowed_categories = [
                category
                for category in categories
                if category in label_row_indices and len(label_row_indices[category]) > 0
            ]
            elapsed_per_item = (
                (time.perf_counter() - started_at) * 1000 / max(1, len(valid_entries))
            )
            if len(allowed_categories) < 2:
                for idx, path_str, _rgb in valid_entries:
                    results[idx] = PredictionResult(
                        request_id=request_id_start + idx,
                        image_path=path_str,
                        suggestions=(),
                        uncertain=True,
                        provider=self.provider_label,
                        latency_ms=elapsed_per_item,
                        reason="至少需要两个各有 1 张有效人工样本的类别；零样本类别不参与预测",
                    )
                return [res for res in results if res is not None]

            norm_colors = (color_batch - self.color_mean) / np.maximum(
                self.color_std, 1e-3
            )
            norm_colors /= np.maximum(
                np.linalg.norm(norm_colors, axis=1, keepdims=True), 1e-8
            )
            combined_batch = np.concatenate(
                [deep_batch, norm_colors * self.color_weight], axis=1
            )
            combined_batch /= np.maximum(
                np.linalg.norm(combined_batch, axis=1, keepdims=True), 1e-8
            )
            # 单次 BLAS GEMM 计算整个批次与样本库的余弦相似度矩阵 (B, N)
            sim_matrix = combined_batch @ self.combined_features.T

            for batch_pos, (orig_idx, path_str, _rgb) in enumerate(valid_entries):
                self._remember_feature(
                    path_str, deep_batch[batch_pos], color_batch[batch_pos]
                )
                results[orig_idx] = self._score_similarities_locked(
                    request_id=request_id_start + orig_idx,
                    image_path=path_str,
                    similarities=sim_matrix[batch_pos],
                    allowed_categories=allowed_categories,
                    label_row_indices=label_row_indices,
                    latency_ms=elapsed_per_item,
                )

        return [res for res in results if res is not None]

    def learn(
        self, image_path: str, label: str, actual_path: Optional[str] = None
    ) -> bool:
        """Apply immediate feedback using the most recently extracted feature."""
        recent = None
        with self._lock:
            if len(self._path_to_index) != len(self.paths):
                self._rebuild_path_index()
            recent = self._recent_features.get(image_path)
            existing_index = self._path_to_index.get(image_path)
            if existing_index is not None:
                if self.labels[existing_index] != label:
                    self.labels[existing_index] = label
                    self._label_index_dirty = True
                return True
        if recent is None and actual_path:
            min_side = self._input_min_side()
            rgb = self._decode_path(actual_path, min_side=min_side)
            with self._extractor_lock:
                recent = self.extractor.extract(rgb)
        if recent is None:
            return False
        with self._lock:
            if len(self._path_to_index) != len(self.paths):
                self._rebuild_path_index()
            existing_index = self._path_to_index.get(image_path)
            if existing_index is not None:
                if self.labels[existing_index] != label:
                    self.labels[existing_index] = label
                    self._label_index_dirty = True
                return True
            self._append_feature(image_path, label, recent[0], recent[1])
            n_samples = len(self.paths)
            # 小样本库实时重算归一化均值/方差；大样本库增量追加行并按周期重校准，避免每次按键 O(N) 全表重算
            rebuild_interval = max(32, n_samples // 50)
            self._pending_index_updates += 1
            if (
                n_samples < 100
                or len(self.combined_features) != n_samples - 1
                or self._pending_index_updates >= rebuild_interval
            ):
                self._rebuild_index()
            else:
                self._append_combined_row(recent[0], recent[1])
                self._label_index_dirty = True
            return True

    def forget(self, image_path: str) -> bool:
        with self._lock:
            if len(self._path_to_index) != len(self.paths):
                self._rebuild_path_index()
            index = self._path_to_index.get(image_path)
            if index is None:
                return False
            self.paths.pop(index)
            self.labels.pop(index)
            self._reset_feature_buffers(
                np.delete(self.deep_features, index, axis=0),
                np.delete(self.color_features, index, axis=0),
            )
            self._rebuild_path_index()
            self._rebuild_index()
            return True

    def forget_label(self, label: str) -> int:
        """Remove every learned sample for one opt-in label."""
        with self._lock:
            keep_indices = [
                index
                for index, stored_label in enumerate(self.labels)
                if stored_label != label
            ]
            removed_count = len(self.labels) - len(keep_indices)
            if removed_count == 0:
                return 0
            self.paths = [self.paths[index] for index in keep_indices]
            self.labels = [self.labels[index] for index in keep_indices]
            self._reset_feature_buffers(
                self.deep_features[keep_indices],
                self.color_features[keep_indices],
            )
            self._rebuild_path_index()
            self._rebuild_index()
            return removed_count
