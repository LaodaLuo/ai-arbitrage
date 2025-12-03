"""
Data storage module

Provides persistent storage for arbitrage opportunities using CSV format with daily rotation
"""
import asyncio
import csv
import os
import time
from abc import ABC, abstractmethod
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from src.core.opportunity_detector import ArbitrageOpportunity
from src.utils.logger import get_logger

logger = get_logger(__name__)


class OpportunityStorage(ABC):
    """Abstract base class for opportunity storage"""

    @abstractmethod
    async def save_opportunity(self, opportunity: ArbitrageOpportunity) -> None:
        """Save arbitrage opportunity"""
        pass

    @abstractmethod
    async def close(self) -> None:
        """Close storage and flush buffers"""
        pass

    @abstractmethod
    def get_opportunities(
        self, date: Optional[str] = None, limit: Optional[int] = None
    ) -> List[ArbitrageOpportunity]:
        """Get historical opportunities"""
        pass


class CSVStorage(OpportunityStorage):
    """
    CSV format storage implementation

    Features:
    - Daily file rotation
    - Hybrid buffering (by count or time)
    - Graceful shutdown with auto-flush
    - fsync for data persistence
    """

    CSV_HEADERS = [
        "opportunity_id",
        "timestamp",
        "datetime",
        "opportunity_type",
        "maker_exchange",
        "taker_exchange",
        "symbol",
        "maker_price",
        "taker_price",
        "spread",
        "spread_pct",
        "tradable_size",
        "estimated_profit",
        "estimated_profit_pct",
        "maker_bid",
        "maker_ask",
        "taker_bid",
        "taker_ask",
    ]

    def __init__(
        self,
        data_dir: str = "data",
        buffer_size: int = 50,
        auto_flush_interval: float = 5.0,
    ):
        """Initialize CSV storage"""
        self.data_dir = Path(data_dir)
        self.buffer_size = buffer_size
        self.auto_flush_interval = auto_flush_interval

        self.data_dir.mkdir(parents=True, exist_ok=True)

        self._buffer: List[ArbitrageOpportunity] = []
        self._last_flush_time = time.time()

        self._current_file: Optional[Path] = None
        self._current_date: Optional[str] = None

        self._flush_task: Optional[asyncio.Task] = None
        self._stop_event = asyncio.Event()

        logger.info(
            "Initialize CSV storage",
            data_dir=str(self.data_dir),
            buffer_size=buffer_size,
            auto_flush_interval=auto_flush_interval,
        )

    async def start(self) -> None:
        """Start auto-flush task"""
        self._flush_task = asyncio.create_task(self._auto_flush_loop())
        logger.info("Start auto-flush task")

    async def _auto_flush_loop(self) -> None:
        """Auto-flush loop"""
        while not self._stop_event.is_set():
            try:
                await asyncio.sleep(self.auto_flush_interval)
                if self._buffer:
                    await self._flush_buffer()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("Auto-flush failed", error=str(e), exc_info=e)

    async def save_opportunity(self, opportunity: ArbitrageOpportunity) -> None:
        """Save arbitrage opportunity"""
        self._buffer.append(opportunity)

        if len(self._buffer) >= self.buffer_size:
            await self._flush_buffer()
            logger.debug("Buffer full, triggered flush", buffer_size=len(self._buffer))
        elif time.time() - self._last_flush_time >= self.auto_flush_interval:
            await self._flush_buffer()
            logger.debug("Flush interval reached", interval=self.auto_flush_interval)

    async def _flush_buffer(self) -> None:
        """Flush buffer to disk"""
        if not self._buffer:
            return

        try:
            file_path = self._get_current_file_path()
            file_exists = file_path.exists()

            with open(file_path, "a", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)

                if not file_exists:
                    writer.writerow(self.CSV_HEADERS)
                    logger.info("Create new CSV file", file=str(file_path))

                for opp in self._buffer:
                    writer.writerow(self._opportunity_to_row(opp))

                f.flush()
                os.fsync(f.fileno())

            logger.info(
                "Flush buffer success",
                count=len(self._buffer),
                file=file_path.name,
            )

            self._buffer.clear()
            self._last_flush_time = time.time()

        except Exception as e:
            logger.error("Flush buffer failed", error=str(e), exc_info=e)
            raise

    def _get_current_file_path(self) -> Path:
        """Get current date CSV file path"""
        current_date = datetime.now().strftime("%Y%m%d")

        if current_date != self._current_date:
            self._current_date = current_date
            self._current_file = self.data_dir / f"opportunities_{current_date}.csv"

        return self._current_file

    def _opportunity_to_row(self, opp: ArbitrageOpportunity) -> List:
        """Convert opportunity to CSV row"""
        dt = datetime.fromtimestamp(opp.timestamp)
        datetime_str = dt.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]

        return [
            opp.opportunity_id,
            opp.timestamp,
            datetime_str,
            opp.opportunity_type.value,
            opp.maker_exchange,
            opp.taker_exchange,
            opp.symbol,
            str(opp.maker_price),
            str(opp.taker_price),
            str(opp.spread),
            f"{opp.spread_pct:.4f}",
            str(opp.tradable_size),
            f"{opp.estimated_profit:.8f}",
            f"{opp.estimated_profit_pct:.4f}",
            str(opp.maker_orderbook.best_bid) if opp.maker_orderbook else "",
            str(opp.maker_orderbook.best_ask) if opp.maker_orderbook else "",
            str(opp.taker_orderbook.best_bid) if opp.taker_orderbook else "",
            str(opp.taker_orderbook.best_ask) if opp.taker_orderbook else "",
        ]

    def get_opportunities(
        self, date: Optional[str] = None, limit: Optional[int] = None
    ) -> List[ArbitrageOpportunity]:
        """Get historical opportunities"""
        logger.warning("get_opportunities method not fully implemented")
        return []

    async def close(self) -> None:
        """Close storage and flush buffer"""
        logger.info("Close CSV storage")

        self._stop_event.set()
        if self._flush_task:
            self._flush_task.cancel()
            try:
                await self._flush_task
            except asyncio.CancelledError:
                pass

        await self._flush_buffer()
        logger.info("CSV storage closed", remaining_buffer=len(self._buffer))

    def get_stats(self) -> dict:
        """Get storage statistics"""
        return {
            "buffer_size": len(self._buffer),
            "buffer_capacity": self.buffer_size,
            "last_flush_time": self._last_flush_time,
            "time_since_last_flush": time.time() - self._last_flush_time,
            "current_file": str(self._current_file) if self._current_file else None,
            "data_dir": str(self.data_dir),
        }

    def __repr__(self) -> str:
        """String representation"""
        return (
            f"<CSVStorage(data_dir={self.data_dir}, "
            f"buffer={len(self._buffer)}/{self.buffer_size})>"
        )
