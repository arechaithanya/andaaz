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

    def delete(self, key):
        self.path(key).unlink(missing_ok=True)
