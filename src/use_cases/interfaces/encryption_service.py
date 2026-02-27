"""EncryptionService interface for data encryption operations."""
from abc import ABC, abstractmethod


class EncryptionService(ABC):
    @abstractmethod
    async def encrypt(self, plaintext: str) -> bytes: ...
    @abstractmethod
    async def decrypt(self, ciphertext: bytes) -> str: ...
    @abstractmethod
    async def rotate_key(self) -> None: ...
