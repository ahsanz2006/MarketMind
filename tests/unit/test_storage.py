import pytest


def test_reader_does_not_create_empty_mount(tmp_path):
    from equity.core.errors import EquityError
    from equity.data.storage import SnapshotStore

    path = tmp_path / "read_only_mount_missing_curated"
    store = SnapshotStore(path)
    assert not path.exists()
    with pytest.raises(EquityError, match="unavailable"):
        store.current("bars")
    assert not path.exists()
