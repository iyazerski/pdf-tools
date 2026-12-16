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
    root.mkdir(mode=0o700, exist_ok=True)
    if root.is_symlink() or root.stat().st_uid != os.getuid():
        raise PermissionError(root)

    with (root / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for stale in root.iterdir():
            if stale.name.startswith(("upload-", "merge-")):
                shutil.rmtree(stale)
        yield


@dataclass(slots=True)
class Upload:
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
        directory = Path(tempfile.mkdtemp(dir=self.root, prefix="upload-"))
        try:
            yield directory / "in.pdf"
        except BaseException:
            shutil.rmtree(directory)
            raise

    def put(self, path: Path, pages: int) -> str:
        if len(self.entries) >= self.capacity:
            self.remove(next(iter(self.entries)))
        key = str(uuid4())
        self.entries[key] = Upload(path, pages)
        return key

    @contextmanager
    def hold(self, key: str) -> Generator[Upload]:
        self.expire()
        upload = self.entries.get(key)
        if not upload:
            raise MissingUpload(key)
        self.entries.move_to_end(key)
        upload.accessed = time.monotonic()
        upload.readers += 1
        try:
            yield upload
        finally:
            upload.readers -= 1
            if not upload.readers and key not in self.entries:
                shutil.rmtree(upload.path.parent)

    def remove(self, key: str) -> None:
        upload = self.entries.pop(key, None)
        if upload and not upload.readers:
            shutil.rmtree(upload.path.parent)

    def expire(self) -> None:
        cutoff = time.monotonic() - self.ttl
        while self.entries:
            key = next(iter(self.entries))
            if self.entries[key].accessed > cutoff:
                break
            self.remove(key)

    async def sweep(self) -> None:
        try:
            while True:
                await asyncio.sleep(60)
                self.expire()
        finally:
            for key in list(self.entries):
                self.remove(key)
