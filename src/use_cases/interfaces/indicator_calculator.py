"""IndicatorCalculator interface for technical indicator computation."""
from abc import ABC, abstractmethod

from src.domain.entities.market_data import OHLCV
from src.domain.entities.strategy import IndicatorResult
from src.domain.value_objects.indicator_type import IndicatorType


class IndicatorCalculator(ABC):
    @abstractmethod
    async def calculate(self, indicator_type: IndicatorType, data: list[OHLCV], params: dict) -> IndicatorResult: ...
    @abstractmethod
    async def calculate_batch(self, indicators: list[dict], data: list[OHLCV]) -> list[IndicatorResult]: ...
