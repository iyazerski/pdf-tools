from pathlib import Path

import pytest

from pdf_tools.domain.documents import MissingUpload
from pdf_tools.integrations.uploads import Uploads, workspace


def test_workspace_only_cleans_stale_jobs_after_acquiring_lock(tmp_path: Path) -> None:
    upload = tmp_path / "upload-active"
    merge = tmp_path / "merge-active"
    with workspace(tmp_path):
        upload.mkdir()
        merge.mkdir()

        # A second lock attempt must not clean up the active workspace.
        with pytest.raises(BlockingIOError), workspace(tmp_path):
            pass

        assert upload.exists()
        assert merge.exists()

    with workspace(tmp_path):
        assert not upload.exists()
        assert not merge.exists()


def store(uploads: Uploads) -> str:
    with uploads.staging() as path:
        path.touch()
        return uploads.put(path, 1)


def test_eviction_and_delete_preserve_active_downloads(tmp_path: Path) -> None:
    uploads = Uploads(tmp_path, ttl=60, capacity=2)
    first, second = store(uploads), store(uploads)

    with uploads.hold(first) as active:
        # Holding the first upload makes the second the eviction target.
        store(uploads)
        with pytest.raises(MissingUpload), uploads.hold(second):
            pass

        with uploads.hold(first):
            uploads.remove(first)
        assert active.path.exists()

    assert not active.path.parent.exists()


def test_expired_upload_is_cleaned_up(tmp_path: Path) -> None:
    uploads = Uploads(tmp_path, ttl=0)
    key = store(uploads)

    with pytest.raises(MissingUpload), uploads.hold(key):
        pass

    assert not list(tmp_path.iterdir())
