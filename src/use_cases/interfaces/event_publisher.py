"""EventPublisher interface for domain event pub/sub."""
from abc import ABC, abstractmethod
from typing import Callable, Type

from src.domain.events.domain_events import DomainEvent


class EventPublisher(ABC):
    @abstractmethod
    async def publish(self, event: DomainEvent) -> None: ...
    @abstractmethod
    async def subscribe(self, event_type: Type[DomainEvent], handler: Callable) -> None: ...
