"""CSV Storage unit tests"""
import asyncio
import tempfile
import time
from decimal import Decimal
from pathlib import Path

import pytest

from src.config.constants import OpportunityType
from src.core.opportunity_detector import ArbitrageOpportunity
from src.data.storage import CSVStorage
from src.exchanges.base.models import OrderBook, OrderBookLevel


@pytest.fixture
def temp_data_dir():
    """Create temporary data directory"""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def sample_opportunity():
    """Create sample arbitrage opportunity"""
    orderbook1 = OrderBook(
        exchange="exchange1",
        symbol="BTC",
        bids=[OrderBookLevel(price=Decimal("95000"), size=Decimal("1.0"))],
        asks=[OrderBookLevel(price=Decimal("95010"), size=Decimal("1.5"))],
        timestamp=time.time(),
    )

    orderbook2 = OrderBook(
        exchange="exchange2",
        symbol="BTC",
        bids=[OrderBookLevel(price=Decimal("95100"), size=Decimal("1.2"))],
        asks=[OrderBookLevel(price=Decimal("95110"), size=Decimal("1.0"))],
        timestamp=time.time(),
    )

    return ArbitrageOpportunity(
        opportunity_id="test-opp-001",
        timestamp=time.time(),
        opportunity_type=OpportunityType.LONG_MAKER,
        maker_exchange="exchange1",
        taker_exchange="exchange2",
        symbol="BTC",
        maker_price=Decimal("95010"),
        taker_price=Decimal("95100"),
        spread=Decimal("90"),
        spread_pct=0.095,
        maker_size=Decimal("1.5"),
        taker_size=Decimal("1.2"),
        tradable_size=Decimal("1.0"),
        estimated_profit=Decimal("0.089"),
        estimated_profit_pct=0.094,
        maker_orderbook=orderbook1,
        taker_orderbook=orderbook2,
    )


class TestCSVStorage:
    """Test CSVStorage"""

    def test_initialization(self, temp_data_dir):
        """Test initialization"""
        storage = CSVStorage(data_dir=str(temp_data_dir), buffer_size=10)

        assert storage.buffer_size == 10
        assert storage.data_dir == temp_data_dir
        assert temp_data_dir.exists()

    @pytest.mark.asyncio
    async def test_close_flushes_buffer(self, temp_data_dir, sample_opportunity):
        """Test close flushes buffer"""
        storage = CSVStorage(data_dir=str(temp_data_dir), buffer_size=100)

        await storage.start()

        # Save 2 records
        for _ in range(2):
            await storage.save_opportunity(sample_opportunity)

        assert len(storage._buffer) == 2

        # Close storage
        await storage.close()

        # Check buffer is empty
        assert len(storage._buffer) == 0

        # Check file
        csv_files = list(temp_data_dir.glob("opportunities_*.csv"))
        assert len(csv_files) == 1

        with open(csv_files[0], "r") as f:
            lines = f.readlines()
            assert len(lines) == 3  # 1 header + 2 records

    def test_get_stats(self, temp_data_dir):
        """Test get stats"""
        storage = CSVStorage(data_dir=str(temp_data_dir), buffer_size=50)

        stats = storage.get_stats()

        assert stats["buffer_size"] == 0
        assert stats["buffer_capacity"] == 50
        assert stats["data_dir"] == str(temp_data_dir)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
