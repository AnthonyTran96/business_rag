"""Run one pinned CPU model in a fresh process and emit reproducible measurements."""

import argparse
import json
import math
import platform
from importlib.metadata import version
from pathlib import Path
from time import perf_counter

from business_rag.config import load_config
from business_rag.model_runtime import (
    EMBEDDING_FILES,
    EMBEDDING_MODEL,
    RERANKER_FILES,
    RERANKER_MODEL,
    ModelRuntime,
)

QUERY = "Điều kiện tất toán tiền gửi trước hạn là gì?"
CHUNK = "Khoản tiền gửi có thể được tất toán trước hạn nếu đáp ứng điều kiện sản phẩm."


def check_embedding(output):
    dense = output["dense_vecs"]
    sparse = output["lexical_weights"]
    if len(dense) != 1024 or not all(math.isfinite(value) for value in dense):
        raise RuntimeError("Expected 1024 finite dense values")
    if not sparse or not all(int(key) >= 0 and math.isfinite(value) for key, value in sparse.items()):
        raise RuntimeError("Expected valid sparse token IDs and weights")
    return {"dense_size": len(dense), "sparse_tokens": len(sparse)}


def check_score(score):
    if not math.isfinite(score):
        raise RuntimeError("Expected finite reranker score")
    return {"score": score}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--model", choices=("embedding", "reranker"), required=True)
    args = parser.parse_args()
    runtime = ModelRuntime(load_config(args.config))

    if args.model == "embedding":
        repo, revision, files = EMBEDDING_MODEL, runtime.config.embedding_revision, EMBEDDING_FILES
    else:
        repo, revision, files = RERANKER_MODEL, runtime.config.reranker_revision, RERANKER_FILES
    expected = runtime.cache / f"models--{repo.replace('/', '--')}" / "snapshots" / revision
    cache_hit = all((expected / name).is_file() for name in files)

    start = perf_counter()
    if args.model == "embedding":
        snapshot = runtime.embedding_snapshot
    else:
        snapshot = runtime.reranker_snapshot
    snapshot_seconds = perf_counter() - start

    start = perf_counter()
    if args.model == "embedding":
        cold_output = check_embedding(runtime.embed(QUERY))
        model = runtime.embedder
    else:
        cold_output = check_score(runtime.rerank(QUERY, CHUNK))
        model = runtime.reranker
    cold_seconds = perf_counter() - start

    start = perf_counter()
    if args.model == "embedding":
        warm_output = check_embedding(runtime.embed(QUERY))
        reused = model is runtime.embedder
    else:
        warm_output = check_score(runtime.rerank(QUERY, CHUNK))
        reused = model is runtime.reranker
    warm_seconds = perf_counter() - start
    if not reused:
        raise RuntimeError("Warm inference did not reuse the loaded model")

    import psutil
    import torch

    memory = psutil.Process().memory_info()
    print(json.dumps({
        "model": args.model,
        "revision": snapshot.name,
        "model_cache": str(runtime.cache),
        "snapshot_cache_hit": cache_hit,
        "device": runtime.config.device,
        "python": platform.python_version(),
        "cpu": platform.processor(),
        "host_ram_gib": round(psutil.virtual_memory().total / 2**30, 2),
        "process_peak_rss_mib": round(memory.peak_wset / 2**20, 2),
        "torch_threads": torch.get_num_threads(),
        "torch": version("torch"),
        "flagembedding": version("FlagEmbedding"),
        "snapshot_seconds": round(snapshot_seconds, 3),
        "cold_seconds": round(cold_seconds, 3),
        "warm_seconds": round(warm_seconds, 3),
        "cold_output": cold_output,
        "warm_output": warm_output,
        "reused_model": reused,
    }, ensure_ascii=True))


if __name__ == "__main__":
    main()
