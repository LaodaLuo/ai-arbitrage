"""
测试常量定义
"""
import sys
from pathlib import Path

# 添加 src 到 Python 路径
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from src.config.constants import (
    DEFAULT_DETECTION_INTERVAL,
    DEFAULT_LONG_THRESHOLD,
    DEFAULT_PROMETHEUS_PORT,
    EngineState,
    OpportunityType,
    ReconnectStrategy,
    WSConnectionState,
)


def test_opportunity_type_enum():
    """测试套利机会类型枚举"""
    assert OpportunityType.LONG_MAKER.value == "long_maker"
    assert OpportunityType.SHORT_MAKER.value == "short_maker"


def test_engine_state_enum():
    """测试引擎状态枚举"""
    assert EngineState.INITIALIZING.value == "initializing"
    assert EngineState.MONITORING.value == "monitoring"
    assert EngineState.STOPPED.value == "stopped"


def test_ws_connection_state_enum():
    """测试 WebSocket 连接状态枚举"""
    assert WSConnectionState.DISCONNECTED.value == "disconnected"
    assert WSConnectionState.CONNECTED.value == "connected"
    assert WSConnectionState.RECONNECTING.value == "reconnecting"


def test_reconnect_strategy_enum():
    """测试重连策略枚举"""
    assert ReconnectStrategy.EXPONENTIAL_BACKOFF.value == "exponential_backoff"
    assert ReconnectStrategy.FIXED_DELAY.value == "fixed_delay"
    assert ReconnectStrategy.FIBONACCI.value == "fibonacci"


def test_default_values():
    """测试默认配置值"""
    assert DEFAULT_DETECTION_INTERVAL == 0.05
    assert DEFAULT_LONG_THRESHOLD == 10.0
    assert DEFAULT_PROMETHEUS_PORT == 9090


if __name__ == "__main__":
    test_opportunity_type_enum()
    test_engine_state_enum()
    test_ws_connection_state_enum()
    test_reconnect_strategy_enum()
    test_default_values()
    print("✅ 所有常量测试通过！")
