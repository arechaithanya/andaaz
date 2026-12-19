import shutil
from contextlib import contextmanager

from .base import StorageProvider
from ..config import DATA

class LocalStorage(StorageProvider):
    def __init__(self):
        self.root = DATA / "recordings"
        self.root.mkdir(parents=True, exist_ok=True)

    def path(self, key):
        target = (self.root / key).resolve()
        if not target.is_relative_to(self.root.resolve()):
            raise ValueError("Invalid storage key")
        return target

    def save(self, name, stream, content_type):
        with self.path(name).open("xb") as output:
            try:
                shutil.copyfileobj(stream, output, 1024 * 1024)
                output.flush()
            except OSError:
                output.close()
                self.delete(name)
                raise
        return name

    @contextmanager
    def materialize(self, key, size):
        yield self.path(key)

    def delete(self, key):
        self.path(key).unlink(missing_ok=True)
