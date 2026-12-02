"""Explicit initialization and process-scoped access to Qdrant Local."""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from math import isfinite
from operator import index

from filelock import FileLock, Timeout
from qdrant_client import QdrantClient, models

from business_rag.config import RetrievalConfig, StorageConfig
from business_rag.sync_state import SyncError

DENSE_SIZE = 1024


class StorageError(RuntimeError):
    """The configured vector store could not be initialized or opened."""


@contextmanager
def _client(config: StorageConfig) -> Iterator[QdrantClient]:
    # Acquire ownership before Qdrant reads or creates metadata and collections.
    guard = FileLock(config.qdrant_path / ".business-rag.lock")
    try:
        guard.acquire(timeout=0)
    except Timeout as exc:
        raise StorageError(f"Qdrant storage is already in use: {config.qdrant_path}") from exc
    except OSError as exc:
        raise StorageError(f"Cannot lock Qdrant storage: {config.qdrant_path}") from exc
    try:
        try:
            client = QdrantClient(path=str(config.qdrant_path))
        except RuntimeError as exc:
            if "already accessed" in str(exc).lower():
                raise StorageError(f"Qdrant storage is already in use: {config.qdrant_path}") from exc
            raise StorageError(f"Cannot open Qdrant storage: {config.qdrant_path}") from exc
        except (ValueError, OSError) as exc:
            raise StorageError(f"Cannot open Qdrant storage: {config.qdrant_path}") from exc
        try:
            yield client
        finally:
            client.close()
    finally:
        guard.release()


def _check_collection(client: QdrantClient, name: str) -> None:
    params = client.get_collection(name).config.params
    dense = params.vectors
    if (
        not isinstance(dense, dict)
        or set(dense) != {"dense"}
        or dense["dense"].size != DENSE_SIZE
        or dense["dense"].distance != models.Distance.COSINE
        or set(params.sparse_vectors or {}) != {"sparse"}
    ):
        raise StorageError(f"Incompatible Qdrant collection schema: {name}")


@contextmanager
def _initialize_storage(config: StorageConfig, *, allow_create: bool) -> Iterator[QdrantClient]:
    if not allow_create:
        with open_storage(config) as client:
            yield client
        return
    try:
        config.qdrant_path.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise StorageError(f"Cannot create Qdrant storage: {config.qdrant_path}") from exc
    with _client(config) as client:
        if not client.collection_exists(config.collection):
            client.create_collection(
                config.collection,
                vectors_config={
                    "dense": models.VectorParams(size=DENSE_SIZE, distance=models.Distance.COSINE)
                },
                sparse_vectors_config={"sparse": models.SparseVectorParams()},
            )
        _check_collection(client, config.collection)
        yield client


def initialize_storage(config: StorageConfig) -> None:
    with _initialize_storage(config, allow_create=True):
        pass


@contextmanager
def open_storage(config: StorageConfig) -> Iterator[QdrantClient]:
    if not config.qdrant_path.is_dir():
        raise StorageError(f"Qdrant storage needs initialization: {config.qdrant_path}")
    # Qdrant Local writes new metadata when opened on an empty directory.
    if not (config.qdrant_path / "meta.json").is_file():
        raise StorageError(f"Qdrant storage needs initialization: {config.qdrant_path}")
    with _client(config) as client:
        if not client.collection_exists(config.collection):
            raise StorageError(f"Qdrant collection needs initialization: {config.collection}")
        _check_collection(client, config.collection)
        yield client


def embedding_vectors(output: Mapping, count: int) -> list[dict]:
    try:
        dense_vectors, sparse_vectors = output["dense_vecs"], output["lexical_weights"]
        if len(dense_vectors) != count or len(sparse_vectors) != count:
            raise ValueError("Unexpected embedding count")
        vectors = []
        for dense, sparse in zip(dense_vectors, sparse_vectors, strict=True):
            dense = [float(value) for value in dense]
            weights = {
                int(token) if isinstance(token, str) else index(token): float(weight)
                for token, weight in sparse.items()
            }
            if (len(dense) != DENSE_SIZE or not all(map(isfinite, dense))
                    or len(weights) != len(sparse)
                    or any(not 0 <= token < 2**32 or not isfinite(weight)
                           for token, weight in weights.items())):
                raise ValueError("Invalid embedding")
            tokens = sorted(weights)
            vectors.append({"dense": dense, "sparse": models.SparseVector(
                indices=tokens, values=[weights[token] for token in tokens],
            )})
        return vectors
    except (KeyError, AttributeError, TypeError, ValueError, OverflowError):
        raise SyncError("embedding_invalid") from None


def hybrid_search(
    client: QdrantClient,
    collection: str,
    dense: list[float],
    sparse: models.SparseVector,
    settings: RetrievalConfig,
    query_filter: models.Filter,
    *, with_payload: bool | list[str] = True,
) -> list[models.ScoredPoint]:
    return client.query_points(
        collection,
        prefetch=[
            models.Prefetch(
                query=dense, using="dense", filter=query_filter, limit=settings.dense_top_k
            ),
            models.Prefetch(
                query=sparse, using="sparse", filter=query_filter, limit=settings.sparse_top_k
            ),
        ],
        query=models.FusionQuery(fusion=models.Fusion.RRF),
        limit=settings.fusion_top_k,
        with_payload=with_payload,
    ).points
