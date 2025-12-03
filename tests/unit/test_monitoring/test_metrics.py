"""MetricsCollector unit tests"""
import time
from decimal import Decimal

import pytest

from src.config.constants import EngineState, OpportunityType
from src.core.opportunity_detector import ArbitrageOpportunity
from src.exchanges.base.models import OrderBook, OrderBookLevel
from src.monitoring.metrics import MetricsCollector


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


class TestMetricsCollector:
    """Test MetricsCollector"""

    def test_initialization_enabled(self):
        """Test initialization when enabled"""
        collector = MetricsCollector(port=9091, enabled=True)
        assert collector.enabled
        assert collector.port == 9091
        assert not collector._server_started

    def test_initialization_disabled(self):
        """Test initialization when disabled"""
        collector = MetricsCollector(enabled=False)
        assert not collector.enabled

    def test_record_opportunity(self, sample_opportunity):
        """Test record opportunity"""
        # Use disabled collector to avoid prometheus registry conflicts
        collector = MetricsCollector(port=9092, enabled=False)
        # Should not raise exception even when disabled
        collector.record_opportunity(sample_opportunity)

    def test_get_stats(self):
        """Test get stats"""
        collector = MetricsCollector(port=9100, enabled=False)
        stats = collector.get_stats()
        assert not stats["enabled"]
        assert stats["port"] == 9100
        assert not stats["server_started"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
