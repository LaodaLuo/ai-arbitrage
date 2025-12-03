"""
pytest 配置文件

定义全局 fixtures 和测试配置
"""
import asyncio
from pathlib import Path
from typing import Generator

import pytest


@pytest.fixture(scope="session")
def event_loop():
    """创建事件循环"""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
def test_data_dir(tmp_path: Path) -> Path:
    """测试数据目录"""
    data_dir = tmp_path / "test_data"
    data_dir.mkdir(exist_ok=True)
    return data_dir


@pytest.fixture
def test_log_dir(tmp_path: Path) -> Path:
    """测试日志目录"""
    log_dir = tmp_path / "test_logs"
    log_dir.mkdir(exist_ok=True)
    return log_dir


@pytest.fixture
def mock_config():
    """Mock 配置"""
    from src.config.settings import (
        AppConfig,
        EdgeXConfig,
        LighterConfig,
        LoggingConfig,
        MonitoringConfig,
        StorageConfig,
        TradingConfig,
    )

    class MockSettings:
        def __init__(self):
            self.app = AppConfig(environment="test")
            self.trading = TradingConfig(
                symbol="BTC",
                maker_exchange="edgex",
                taker_exchange="lighter",
                long_threshold=10.0,
                short_threshold=10.0,
            )
            self.exchanges = {
                "edgex": EdgeXConfig(
                    account_id="test_account",
                    stark_private_key="test_key",
                ),
                "lighter": LighterConfig(
                    api_key_private_key="test_key",
                ),
            }
            self.storage = StorageConfig(
                type="csv",
                data_dir="./test_data/opportunities",
            )
            self.monitoring = MonitoringConfig(
                enabled=False,  # 测试时禁用监控
            )
            self.logging = LoggingConfig(
                level="DEBUG",
                format="text",
                file="./test_logs/test.log",
            )

    return MockSettings()


@pytest.fixture
async def async_test():
    """异步测试标记"""
    yield
