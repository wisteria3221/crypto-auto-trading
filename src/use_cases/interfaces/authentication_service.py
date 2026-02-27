"""AuthenticationService interface for authentication operations."""
from abc import ABC, abstractmethod
from typing import Any


class AuthenticationService(ABC):
    @abstractmethod
    async def authenticate(self, credentials: dict[str, str]) -> Any: ...
    @abstractmethod
    async def validate_token(self, token: str) -> bool: ...
    @abstractmethod
    async def revoke_token(self, token: str) -> None: ...
