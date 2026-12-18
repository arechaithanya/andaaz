from abc import ABC, abstractmethod
from pathlib import Path

class StorageProvider(ABC):
    @abstractmethod
    def path(self, key: str) -> Path:
        pass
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
