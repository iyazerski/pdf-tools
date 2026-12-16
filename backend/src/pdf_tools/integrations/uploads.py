import asyncio
import fcntl
import os
import shutil
import tempfile
import time
from collections import OrderedDict
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from uuid import uuid4

from pdf_tools.domain.documents import MissingUpload, Preview


@contextmanager
def workspace(root: Path) -> Generator[None]:
    """Lock the workspace for exclusive use and clear jobs left by previous runs."""
    root.mkdir(mode=0o700, exist_ok=True)
    if root.is_symlink() or root.stat().st_uid != os.getuid():
        raise PermissionError(root)

    with (root / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)

        # Only the lock owner can treat existing job directories as abandoned.
        for stale in root.iterdir():
            if stale.name.startswith(("upload-", "merge-")):
                shutil.rmtree(stale)

        yield


@dataclass(slots=True)
class Upload:
    """A cached PDF whose files must survive until the last reader releases it."""

    path: Path
    pages: int
    accessed: float = field(default_factory=time.monotonic)
    readers: int = 0
    renders: dict[Preview, asyncio.Lock] = field(default_factory=dict)


class Uploads:
    """Owned by one event loop. Lookup and pinning never yield to the sweeper."""

    def __init__(self, root: Path, ttl: int, capacity: int = 15) -> None:
        self.root = root
        self.ttl = ttl
        self.capacity = capacity
        self.entries: OrderedDict[str, Upload] = OrderedDict()

    @contextmanager
    def staging(self) -> Generator[Path]:
        """Yield a new upload path and discard its directory if processing fails."""
        directory = Path(tempfile.mkdtemp(dir=self.root, prefix="upload-"))
        try:
            yield directory / "in.pdf"
        except BaseException:
            shutil.rmtree(directory)
            raise

    def put(self, path: Path, pages: int) -> str:
        """Register a staged PDF and return its ID, evicting the least recently used entry if needed."""
        if len(self.entries) >= self.capacity:
            self.remove(next(iter(self.entries)))

        key = str(uuid4())
        self.entries[key] = Upload(path, pages)
        return key

    @contextmanager
    def hold(self, key: str) -> Generator[Upload]:
        """Refresh the upload's expiry and keep its files available until the caller exits."""
        self.expire()
        upload = self.entries.get(key)
        if not upload:
            raise MissingUpload(key)

        # Keep entries ordered by last access for eviction and expiry.
        self.entries.move_to_end(key)
        upload.accessed = time.monotonic()
        upload.readers += 1

        try:
            yield upload
        finally:
            upload.readers -= 1

            # A download can outlive its cache entry.
            if not upload.readers and key not in self.entries:
                shutil.rmtree(upload.path.parent)

    def remove(self, key: str) -> None:
        """Forget an upload immediately but defer cleanup while readers are active."""
        upload = self.entries.pop(key, None)
        if upload and not upload.readers:
            shutil.rmtree(upload.path.parent)

    def expire(self) -> None:
        """Remove uploads that have been idle for at least the configured lifetime."""
        cutoff = time.monotonic() - self.ttl

        # Stop at the first fresh entry because all remaining entries are newer.
        while self.entries:
            key = next(iter(self.entries))
            if self.entries[key].accessed > cutoff:
                break
            self.remove(key)

    async def sweep(self) -> None:
        """Expire idle uploads every minute and clear the cache on shutdown."""
        try:
            while True:
                await asyncio.sleep(60)
                self.expire()
        finally:
            for key in list(self.entries):
                self.remove(key)
