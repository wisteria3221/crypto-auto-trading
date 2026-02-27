"""RateLimiter interface for API rate limiting."""
from abc import ABC, abstractmethod


class RateLimiter(ABC):
    @abstractmethod
    async def acquire(self) -> None: ...
    @abstractmethod
    async def is_limited(self) -> bool: ...
