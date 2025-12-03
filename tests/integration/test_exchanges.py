"""
交易所集成测试

测试 EdgeX、Lighter 和 Mock 交易所的集成功能
"""
import asyncio
import time
from decimal import Decimal
from typing import List

import pytest

from src.config.constants import ExchangeState
from src.exchanges.base.models import OrderBook, OrderBookLevel
from tests.mocks.mock_exchange import MockExchange


class TestMockExchange:
    """测试 Mock 交易所"""

    @pytest.mark.asyncio
    async def test_connect_disconnect(self):
        """测试连接和断开"""
        exchange = MockExchange(name="test_mock")

        # 初始状态应该是 DISCONNECTED
        assert exchange.state == ExchangeState.DISCONNECTED
        assert not exchange.is_connected()

        # 连接
        await exchange.connect()
        assert exchange.state == ExchangeState.CONNECTED
        assert exchange.is_connected()

        # 断开
        await exchange.disconnect()
        assert exchange.state == ExchangeState.DISCONNECTED
        assert not exchange.is_connected()

    @pytest.mark.asyncio
    async def test_subscribe_orderbook(self):
        """测试订阅订单簿"""
        exchange = MockExchange(name="test_mock")
        symbol = "BTC"

        # 未连接时订阅应该失败
        with pytest.raises(ConnectionError, match="未连接"):
            await exchange.subscribe_orderbook(symbol)

        # 连接后订阅
        await exchange.connect()
        await exchange.subscribe_orderbook(symbol)

        assert exchange.is_subscribed(symbol)
        assert exchange.state == ExchangeState.READY

        # 取消订阅
        await exchange.unsubscribe_orderbook(symbol)
        assert not exchange.is_subscribed(symbol)

        await exchange.disconnect()

    @pytest.mark.asyncio
    async def test_orderbook_injection(self):
        """测试订单簿注入"""
        exchange = MockExchange(name="test_mock")
        symbol = "BTC"

        # 创建回调来接收订单簿更新
        received_orderbooks: List[OrderBook] = []

        def on_orderbook_update(orderbook: OrderBook):
            received_orderbooks.append(orderbook)

        exchange.register_callback("orderbook_update", on_orderbook_update)

        # 连接并订阅
        await exchange.connect()
        await exchange.subscribe_orderbook(symbol)

        # 创建样本订单簿
        sample_orderbook = exchange.create_sample_orderbook(
            symbol=symbol, best_bid=95000.0, best_ask=95010.0, depth=5
        )

        # 注入订单簿
        exchange.inject_orderbook(sample_orderbook)

        # 等待回调触发
        await asyncio.sleep(0.1)

        # 验证回调被触发
        assert len(received_orderbooks) >= 1
        received = received_orderbooks[-1]

        assert received.symbol == symbol
        assert received.exchange == "test_mock"
        assert len(received.bids) == 5
        assert len(received.asks) == 5
        assert received.best_bid == Decimal("95000.0")
        assert received.best_ask == Decimal("95010.0")

        await exchange.disconnect()

    @pytest.mark.asyncio
    async def test_get_ticker_info(self):
        """测试获取交易对信息"""
        exchange = MockExchange(name="test_mock")
        symbol = "BTC"

        await exchange.connect()

        ticker_info = await exchange.get_ticker_info(symbol)

        assert ticker_info.exchange == "test_mock"
        assert ticker_info.symbol == symbol
        assert ticker_info.tick_size == Decimal("0.5")
        assert ticker_info.min_size == Decimal("0.001")
        assert ticker_info.base_currency == symbol
        assert ticker_info.quote_currency == "USD"

        await exchange.disconnect()

    @pytest.mark.asyncio
    async def test_sample_orderbook_creation(self):
        """测试样本订单簿创建"""
        exchange = MockExchange(name="test_mock")

        orderbook = exchange.create_sample_orderbook(
            symbol="BTC", best_bid=100000.0, best_ask=100020.0, depth=10
        )

        # 验证订单簿结构
        assert orderbook.symbol == "BTC"
        assert orderbook.exchange == "test_mock"
        assert len(orderbook.bids) == 10
        assert len(orderbook.asks) == 10

        # 验证买单价格递减
        for i in range(len(orderbook.bids) - 1):
            assert orderbook.bids[i].price > orderbook.bids[i + 1].price

        # 验证卖单价格递增
        for i in range(len(orderbook.asks) - 1):
            assert orderbook.asks[i].price < orderbook.asks[i + 1].price

        # 验证最佳买卖价
        assert orderbook.best_bid == Decimal("100000.0")
        assert orderbook.best_ask == Decimal("100020.0")

        # 验证价差
        assert orderbook.spread == Decimal("20.0")

    @pytest.mark.asyncio
    async def test_connection_delay_simulation(self):
        """测试连接延迟模拟"""
        exchange = MockExchange(name="test_mock")
        exchange.set_connection_delay(0.2)

        start_time = time.time()
        await exchange.connect()
        elapsed = time.time() - start_time

        # 延迟应该至少为设置的时间
        assert elapsed >= 0.2

        await exchange.disconnect()

    @pytest.mark.asyncio
    async def test_api_delay_simulation(self):
        """测试 API 延迟模拟"""
        exchange = MockExchange(name="test_mock")
        exchange.set_api_delay(0.1)

        await exchange.connect()

        start_time = time.time()
        await exchange.subscribe_orderbook("BTC")
        elapsed = time.time() - start_time

        # 延迟应该至少为设置的时间
        assert elapsed >= 0.1

        await exchange.disconnect()

    @pytest.mark.asyncio
    async def test_simulate_disconnect_reconnect(self):
        """测试模拟断开和重连"""
        exchange = MockExchange(name="test_mock")

        await exchange.connect()
        assert exchange.is_connected()

        # 模拟断开
        exchange.simulate_disconnect()
        assert not exchange.is_connected()
        assert exchange.state == ExchangeState.ERROR

        # 模拟重连
        exchange.simulate_reconnect()
        assert exchange.is_connected()
        assert exchange.state == ExchangeState.CONNECTED

        await exchange.disconnect()

    @pytest.mark.asyncio
    async def test_multiple_subscriptions(self):
        """测试多个交易对订阅"""
        exchange = MockExchange(name="test_mock")
        symbols = ["BTC", "ETH", "SOL"]

        await exchange.connect()

        # 订阅多个交易对
        for symbol in symbols:
            await exchange.subscribe_orderbook(symbol)

        # 验证都已订阅
        subscribed = exchange.get_subscribed_symbols()
        assert len(subscribed) == 3
        for symbol in symbols:
            assert symbol in subscribed

        await exchange.disconnect()

    @pytest.mark.asyncio
    async def test_orderbook_cache(self):
        """测试订单簿缓存"""
        exchange = MockExchange(name="test_mock")
        symbol = "BTC"

        await exchange.connect()
        await exchange.subscribe_orderbook(symbol)

        # 注入订单簿
        orderbook1 = exchange.create_sample_orderbook(
            symbol=symbol, best_bid=95000.0, best_ask=95010.0
        )
        exchange.inject_orderbook(orderbook1)

        await asyncio.sleep(0.1)

        # 获取缓存的订单簿
        cached = exchange.get_orderbook(symbol)
        assert cached is not None
        assert cached.best_bid == Decimal("95000.0")

        # 注入新的订单簿
        orderbook2 = exchange.create_sample_orderbook(
            symbol=symbol, best_bid=95100.0, best_ask=95110.0
        )
        exchange.inject_orderbook(orderbook2)

        await asyncio.sleep(0.1)

        # 验证缓存已更新
        cached = exchange.get_orderbook(symbol)
        assert cached.best_bid == Decimal("95100.0")

        await exchange.disconnect()


class TestExchangeInterface:
    """测试交易所接口通用功能"""

    @pytest.mark.asyncio
    async def test_state_transitions(self):
        """测试状态转换"""
        exchange = MockExchange(name="test_state")

        # DISCONNECTED -> CONNECTING -> CONNECTED
        assert exchange.state == ExchangeState.DISCONNECTED
        await exchange.connect()
        assert exchange.state in [ExchangeState.CONNECTED, ExchangeState.READY]

        # CONNECTED -> DISCONNECTED
        await exchange.disconnect()
        assert exchange.state == ExchangeState.DISCONNECTED

    @pytest.mark.asyncio
    async def test_event_callbacks(self):
        """测试事件回调系统"""
        exchange = MockExchange(name="test_events")

        # 记录回调触发
        callback_data = {"orderbook": None, "state": None}

        def on_orderbook(orderbook: OrderBook):
            callback_data["orderbook"] = orderbook

        def on_state_change(state_data: dict):
            callback_data["state"] = state_data["new_state"]

        # 注册回调
        exchange.register_callback("orderbook_update", on_orderbook)
        exchange.register_callback("state_changed", on_state_change)

        await exchange.connect()
        await exchange.subscribe_orderbook("BTC")

        # 触发订单簿更新
        orderbook = exchange.create_sample_orderbook("BTC")
        exchange.inject_orderbook(orderbook)

        await asyncio.sleep(0.1)

        # 验证回调被触发
        assert callback_data["orderbook"] is not None
        assert callback_data["state"] is not None

        await exchange.disconnect()

    @pytest.mark.asyncio
    async def test_ticker_info_cache(self):
        """测试交易对信息缓存"""
        exchange = MockExchange(name="test_cache")
        symbol = "BTC"

        await exchange.connect()

        # 第一次获取（应该创建缓存）
        ticker1 = await exchange.get_ticker_info(symbol)
        assert ticker1.symbol == symbol

        # 第二次获取（应该使用缓存）
        ticker2 = await exchange.get_ticker_info(symbol)
        assert ticker2.symbol == symbol

        # 验证缓存的交易对信息存在
        cached = exchange.get_cached_ticker_info()
        assert cached is not None
        assert cached.symbol == symbol

        await exchange.disconnect()


@pytest.mark.skip(reason="需要真实的 EdgeX 配置和网络连接")
class TestEdgeXClient:
    """测试 EdgeX 客户端（需要真实配置）"""

    @pytest.mark.asyncio
    async def test_edgex_connection(self):
        """测试 EdgeX 连接"""
        from src.exchanges.edgex.client import EdgeXClient

        config = {
            "account_id": "your_account_id",
            "stark_private_key": "your_stark_private_key",
            "api_url": "https://pro.edgex.exchange",
            "ws_url": "wss://quote.edgex.exchange",
        }

        client = EdgeXClient(config)
        await client.connect()

        assert client.is_connected()

        await client.disconnect()

    @pytest.mark.asyncio
    async def test_edgex_orderbook_subscription(self):
        """测试 EdgeX 订单簿订阅"""
        from src.exchanges.edgex.client import EdgeXClient

        config = {
            "account_id": "your_account_id",
            "stark_private_key": "your_stark_private_key",
        }

        client = EdgeXClient(config)

        received_orderbooks: List[OrderBook] = []

        def on_orderbook(orderbook: OrderBook):
            received_orderbooks.append(orderbook)

        client.register_callback("orderbook_update", on_orderbook)

        await client.connect()
        await client.subscribe_orderbook("BTC")

        # 等待接收订单簿数据
        await asyncio.sleep(5)

        assert len(received_orderbooks) > 0

        await client.disconnect()


@pytest.mark.skip(reason="需要真实的 Lighter 配置和网络连接")
class TestLighterClient:
    """测试 Lighter 客户端（需要真实配置）"""

    @pytest.mark.asyncio
    async def test_lighter_connection(self):
        """测试 Lighter 连接"""
        from src.exchanges.lighter.client import LighterClient

        config = {
            "api_key_private_key": "your_api_key_private_key",
            "account_index": 0,
            "api_key_index": 0,
            "api_url": "https://mainnet.zklighter.elliot.ai",
            "ws_url": "wss://mainnet.zklighter.elliot.ai/stream",
        }

        client = LighterClient(config)
        await client.connect()

        assert client.is_connected()

        await client.disconnect()

    @pytest.mark.asyncio
    async def test_lighter_orderbook_subscription(self):
        """测试 Lighter 订单簿订阅"""
        from src.exchanges.lighter.client import LighterClient

        config = {
            "api_key_private_key": "your_api_key_private_key",
        }

        client = LighterClient(config)

        received_orderbooks: List[OrderBook] = []

        def on_orderbook(orderbook: OrderBook):
            received_orderbooks.append(orderbook)

        client.register_callback("orderbook_update", on_orderbook)

        await client.connect()
        await client.subscribe_orderbook("BTC")

        # 等待接收订单簿数据
        await asyncio.sleep(5)

        assert len(received_orderbooks) > 0

        await client.disconnect()


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
