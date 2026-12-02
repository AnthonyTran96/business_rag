from pathlib import Path

import pytest


@pytest.fixture
def config_path(tmp_path: Path) -> Path:
    folder = tmp_path / "Dữ liệu mẫu"
    folder.mkdir()
    example = Path(__file__).resolve().parents[1] / "config.example.yaml"
    config = folder / "cấu hình.yaml"
    config.write_bytes(example.read_bytes())
    return config
