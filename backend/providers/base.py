from abc import ABC, abstractmethod
from pathlib import Path
from typing import ContextManager

class StorageError(RuntimeError):
    """Safe to display without exposing SDK details."""


class StorageProvider(ABC):
    @abstractmethod
    def save(self, name, stream, content_type) -> str:
        """Return a persistent storage key."""

    @abstractmethod
    def materialize(self, key: str, size: int) -> ContextManager[Path]:
        """Context manager yielding a local path for media tools."""

    def store_artifacts(self, recording_id, files):
        """Local processing outputs already reside in their final directory."""

    @abstractmethod
    def delete(self, key: str):
        pass


class Transcriber(ABC):
    @abstractmethod
    def transcribe(self, path: Path, language: str) -> dict:
        pass

class RecipeProvider(ABC):
    @abstractmethod
    def extract(self, transcript: dict, observations: list[str], metadata: dict):
        pass
