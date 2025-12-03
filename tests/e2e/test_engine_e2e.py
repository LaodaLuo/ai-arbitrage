"""End-to-end tests for ArbitrageEngine"""
import asyncio
import tempfile
import time
from decimal import Decimal
from pathlib import Path
from typing import Dict

import pytest

from src.config.constants import EngineState, OpportunityType
from src.core.opportunity_detector import ArbitrageOpportunity
from src.data.storage import CSVStorage
from src.exchanges.base.models import OrderBook, OrderBookLevel
from src.monitoring.health_check import HealthChecker, HealthStatus
from src.monitoring.metrics import MetricsCollector


@pytest.fixture
def temp_data_dir():
    """Create temporary data directory"""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def test_components(temp_data_dir):
    """Create test components"""
    storage = CSVStorage(data_dir=str(temp_data_dir), buffer_size=10)
    metrics = MetricsCollector(port=9093, enabled=False)
    health = HealthChecker(port=8081, enabled=False)
    return storage, metrics, health


class TestEngineE2E:
    """End-to-end tests for ArbitrageEngine"""

    @pytest.mark.asyncio
    async def test_storage_saves_opportunities(self, temp_data_dir, test_components):
        """Test storage can save and flush opportunities"""
        storage, metrics, health = test_components

        await storage.start()

        # Create multiple opportunities (less than buffer size)
        opportunities = []
        for i in range(5):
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

            opportunity = ArbitrageOpportunity(
                opportunity_id=f"test-opp-{i:03d}",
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
            opportunities.append(opportunity)

        # Save all opportunities
        for opp in opportunities:
            await storage.save_opportunity(opp)

        # Check buffer (should have 5 records since buffer size is 10)
        assert len(storage._buffer) == 5

        # Close storage to flush
        await storage.close()

        # Check CSV file
        csv_files = list(temp_data_dir.glob("opportunities_*.csv"))
        assert len(csv_files) == 1

        with open(csv_files[0], "r") as f:
            lines = f.readlines()
            assert len(lines) == 6  # 1 header + 5 records

    @pytest.mark.asyncio
    async def test_storage_auto_flush_on_buffer_full(self, temp_data_dir):
        """Test storage auto-flushes when buffer is full"""
        # Create storage with small buffer
        storage = CSVStorage(data_dir=str(temp_data_dir), buffer_size=5)
        await storage.start()

        # Create and save opportunities
        for i in range(7):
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

            opportunity = ArbitrageOpportunity(
                opportunity_id=f"test-opp-{i:03d}",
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
            await storage.save_opportunity(opportunity)

        # Buffer should have 2 records (5 flushed, 2 remaining)
        assert len(storage._buffer) == 2

        await storage.close()

    @pytest.mark.asyncio
    async def test_health_checker_status(self):
        """Test health checker reports status correctly"""
        health = HealthChecker(port=8083, enabled=False)

        # Register components
        health.register_component("exchange1")
        health.register_component("exchange2")

        # Check initial status
        status = health.check_health()
        assert "status" in status
        assert "components" in status
        assert len(status["components"]) == 2

        # Update component status
        health.update_component_status("exchange1", HealthStatus.HEALTHY, "Connected")
        health.update_component_status("exchange2", HealthStatus.HEALTHY, "Connected")

        # Check updated status
        status = health.check_health()
        assert status["components"]["exchange1"]["status"] == HealthStatus.HEALTHY.value

    @pytest.mark.asyncio
    async def test_metrics_collector_records(self):
        """Test metrics collector can record opportunities"""
        metrics = MetricsCollector(port=9094, enabled=False)

        # Create opportunity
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

        opportunity = ArbitrageOpportunity(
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

        # Should not raise exception even when disabled
        metrics.record_opportunity(opportunity)
        metrics.record_detection_latency(10.5)

        # Check stats
        stats = metrics.get_stats()
        assert not stats["enabled"]


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--no-cov"])
