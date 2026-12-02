import subprocess
import sys
from contextlib import closing

import pytest
from qdrant_client import QdrantClient, models

from business_rag.config import load_config
from business_rag.storage import DENSE_SIZE, StorageError, hybrid_search, initialize_storage, open_storage


def test_storage_requires_explicit_initialization(config_path):
    config = load_config(config_path).storage
    with pytest.raises(StorageError, match="needs initialization"):
        with open_storage(config):
            pytest.fail("Uninitialized storage opened")
    assert not config.qdrant_path.exists()

    config.qdrant_path.mkdir(parents=True)
    with pytest.raises(StorageError, match="needs initialization"):
        with open_storage(config):
            pytest.fail("Empty directory opened as storage")
    assert not list(config.qdrant_path.iterdir())


def test_schema_mismatch_releases_client(config_path):
    config = load_config(config_path).storage
    with closing(QdrantClient(path=str(config.qdrant_path))) as client:
        client.create_collection(
            config.collection, vectors_config={"dense": models.VectorParams(size=3, distance="Cosine")}
        )

    with pytest.raises(StorageError, match="Incompatible"):
        with open_storage(config):
            pytest.fail("Incompatible storage opened")
    with closing(QdrantClient(path=str(config.qdrant_path))) as client:
        assert client.collection_exists(config.collection)


def test_persisted_hybrid_fusion_applies_filter(config_path):
    config = load_config(config_path)
    store = config.storage
    initialize_storage(store)
    initialize_storage(store)
    zeros = [0.0] * (DENSE_SIZE - 2)
    points = [
        models.PointStruct(
            id=point_id,
            vector={
                "dense": [x, y] + zeros,
                "sparse": models.SparseVector(indices=[42], values=[sparse]),
            },
            payload={"project_id": project_id},
        )
        for point_id, x, y, sparse, project_id in [
            (1, 0.8, 0.6, 1.1, config.project_id),
            (2, 1.0, 0.0, 0.1, config.project_id),
            (3, 0.0, 1.0, 2.0, config.project_id),
            (4, 1.0, 0.0, 10.0, "other-project"),
        ]
    ]
    with open_storage(store) as client:
        result = client.upsert(store.collection, points, wait=True)
        assert result.status == models.UpdateStatus.COMPLETED

    query_filter = models.Filter(must=[models.FieldCondition(
        key="project_id", match=models.MatchValue(value=config.project_id)
    )])
    retrieval = config.retrieval.model_copy(update={"dense_top_k": 2, "sparse_top_k": 2})
    with open_storage(store) as client:
        results = hybrid_search(
            client, store.collection, [1.0, 0.0] + zeros,
            models.SparseVector(indices=[42], values=[1.0]), retrieval, query_filter,
        )
    assert results[0].id == 1
    assert {point.id for point in results} == {1, 2, 3}
    assert all(point.payload["project_id"] == config.project_id for point in results)


def test_storage_lock_between_processes(config_path):
    config = load_config(config_path).storage
    initialize_storage(config)
    command = [sys.executable, "-m", "business_rag.init_storage", "--config", str(config_path)]
    with open_storage(config):
        busy = subprocess.run(command, capture_output=True, text=True, timeout=30)
        assert busy.returncode == 1
        assert "storage is already in use" in busy.stderr
    reopened = subprocess.run(command, capture_output=True, text=True, timeout=30)
    assert reopened.returncode == 0, reopened.stderr
