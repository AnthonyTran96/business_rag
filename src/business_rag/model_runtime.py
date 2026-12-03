"""Lazy CPU or CUDA inference using pinned Hugging Face snapshots."""

import os
from functools import cached_property
from pathlib import Path

from business_rag.config import ConfigError, ProjectConfig

EMBEDDING_MODEL = "BAAI/bge-m3"
EMBEDDING_PASSAGE_MAX_LENGTH = 1024
RERANKER_MODEL = "BAAI/bge-reranker-v2-m3"
TOKENIZER_FILES = (
    "config.json",
    "sentencepiece.bpe.model",
    "special_tokens_map.json",
    "tokenizer.json",
    "tokenizer_config.json",
)
EMBEDDING_FILES = (*TOKENIZER_FILES, "pytorch_model.bin", "sparse_linear.pt", "colbert_linear.pt")
RERANKER_FILES = (*TOKENIZER_FILES, "model.safetensors")


def configure_model_cache(config: ProjectConfig) -> Path:
    local_app_data = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".cache"))
    default = local_app_data / "business-rag" / "huggingface"
    cache = Path(os.environ.get("HF_HOME", default)).expanduser().resolve()
    configured_cache = Path(os.environ.get("HF_HUB_CACHE", cache / "hub")).expanduser().resolve()
    store = config.storage.qdrant_path
    state = config.storage.sync_state_path
    data_paths = [store, state.parent]
    if store.parent != Path(store.anchor) and state.is_relative_to(store.parent):
        data_paths.append(store.parent)
    for data in data_paths:
        if cache.is_relative_to(data) or configured_cache.is_relative_to(data):
            raise ConfigError("HF_HOME and HF_HUB_CACHE must be outside project data directories")
    os.environ["HF_HOME"] = str(cache)
    return configured_cache


class ModelRuntime:
    def __init__(self, config: ProjectConfig):
        self.config = config.models
        if self.config.device == "cuda":
            import torch

            if not torch.cuda.is_available():
                raise ConfigError("models.device: cuda requires CUDA-enabled PyTorch and an available NVIDIA GPU")
        self.cache = configure_model_cache(config)

    def _snapshot(self, repo: str, revision: str, files: tuple[str, ...]) -> Path:
        from huggingface_hub import snapshot_download

        snapshot = self.cache / f"models--{repo.replace('/', '--')}" / "snapshots" / revision
        if not all((snapshot / name).is_file() for name in files):
            snapshot = Path(
                snapshot_download(
                    repo,
                    revision=revision,
                    cache_dir=self.cache,
                    allow_patterns=list(files),
                    token=False,
                )
            )
        if snapshot.name != revision or not all((snapshot / name).is_file() for name in files):
            raise RuntimeError(f"Incomplete snapshot for {repo} at {revision}")
        return snapshot

    @cached_property
    def embedding_snapshot(self) -> Path:
        return self._snapshot(EMBEDDING_MODEL, self.config.embedding_revision, EMBEDDING_FILES)

    @cached_property
    def embedding_tokenizer(self):
        from transformers import AutoTokenizer

        snapshot = self._snapshot(EMBEDDING_MODEL, self.config.embedding_revision, TOKENIZER_FILES)
        return AutoTokenizer.from_pretrained(str(snapshot), local_files_only=True)

    @cached_property
    def reranker_snapshot(self) -> Path:
        return self._snapshot(RERANKER_MODEL, self.config.reranker_revision, RERANKER_FILES)

    @cached_property
    def embedder(self):
        snapshot = self.embedding_snapshot
        from FlagEmbedding import BGEM3FlagModel

        return BGEM3FlagModel(
            str(snapshot), devices=self.config.device, use_fp16=self.config.device == "cuda",
            batch_size=self.config.batch_size,
        )

    @cached_property
    def reranker(self):
        snapshot = self.reranker_snapshot
        from FlagEmbedding import FlagReranker

        return FlagReranker(
            str(snapshot), devices=self.config.device, use_fp16=self.config.device == "cuda",
            batch_size=self.config.batch_size,
        )

    def embed(self, text: str):
        return self.embedder.encode(text, return_dense=True, return_sparse=True)

    def embed_batch(self, texts: list[str]):
        return self.embedder.encode(
            texts, max_length=EMBEDDING_PASSAGE_MAX_LENGTH, return_dense=True, return_sparse=True,
        )

    def rerank(self, query: str, chunk: str) -> float:
        scores = self.reranker.compute_score([(query, chunk)])
        return float(scores[0])
