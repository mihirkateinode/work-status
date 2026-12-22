import pytest

from work_status import paths
from work_status.output import clipboard


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """Tests never touch the real reports folder, ticket cache, stats file, clipboard or personal
    settings: a personal settings file (the real mechanism) points the folders into tmp_path."""
    personal = tmp_path / "personal.toml"
    personal.write_text(f'save_dir = "{tmp_path / "reports"}"\ncache_dir = "{tmp_path / "cache"}"\n')
    monkeypatch.setenv("WORK_STATUS_USER_CONFIG", str(personal))
    monkeypatch.setattr(paths, "STATS_FILE", tmp_path / "stats" / "benchmarks.csv")

    copied = []
    real_copy = clipboard.copy
    monkeypatch.setattr(clipboard, "copy", lambda text, *a, **k: copied.append(text))
    return {"tmp": tmp_path, "copied": copied, "real_copy": real_copy}
