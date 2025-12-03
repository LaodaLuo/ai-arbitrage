"""
StateMachine 单元测试
"""
import pytest

from src.config.constants import EngineState
from src.core.state_machine import EngineStateMachine


class TestEngineStateMachine:
    """测试 EngineStateMachine"""

    def test_initialization(self):
        """测试初始化"""
        sm = EngineStateMachine()
        assert sm.current_state == EngineState.INITIALIZING
        assert sm.previous_state is None

    def test_valid_transition(self):
        """测试有效状态转换"""
        sm = EngineStateMachine()

        # INITIALIZING -> CONNECTING
        success = sm.transition_to(EngineState.CONNECTING, "开始连接")
        assert success
        assert sm.current_state == EngineState.CONNECTING
        assert sm.previous_state == EngineState.INITIALIZING

    def test_invalid_transition(self):
        """测试无效状态转换"""
        sm = EngineStateMachine()

        # INITIALIZING -> MONITORING 是非法转换
        success = sm.transition_to(EngineState.MONITORING, "尝试非法转换")
        assert not success
        assert sm.current_state == EngineState.INITIALIZING  # 状态未改变

    def test_same_state_transition(self):
        """测试相同状态转换"""
        sm = EngineStateMachine()

        success = sm.transition_to(EngineState.INITIALIZING, "相同状态")
        assert not success
        assert sm.current_state == EngineState.INITIALIZING

    def test_is_in_state(self):
        """测试状态检查"""
        sm = EngineStateMachine()

        assert sm.is_in_state(EngineState.INITIALIZING)
        assert not sm.is_in_state(EngineState.MONITORING)

    def test_is_operational(self):
        """测试可操作状态检查"""
        sm = EngineStateMachine()

        # INITIALIZING 不可操作
        assert not sm.is_operational()

        # READY 可操作
        sm.transition_to(EngineState.CONNECTING)
        sm.transition_to(EngineState.READY)
        assert sm.is_operational()

        # MONITORING 可操作
        sm.transition_to(EngineState.MONITORING)
        assert sm.is_operational()

    def test_can_transition_to(self):
        """测试转换可能性检查"""
        sm = EngineStateMachine()

        assert sm.can_transition_to(EngineState.CONNECTING)
        assert not sm.can_transition_to(EngineState.MONITORING)

    def test_transition_history(self):
        """测试状态转换历史"""
        sm = EngineStateMachine()

        sm.transition_to(EngineState.CONNECTING)
        sm.transition_to(EngineState.READY)
        sm.transition_to(EngineState.MONITORING)

        history = sm.get_history()
        assert len(history) == 3
        assert history[0].to_state == EngineState.CONNECTING
        assert history[1].to_state == EngineState.READY
        assert history[2].to_state == EngineState.MONITORING

    def test_state_duration(self):
        """测试状态持续时间"""
        sm = EngineStateMachine()
        sm.transition_to(EngineState.CONNECTING)

        import time
        time.sleep(0.1)

        duration = sm.get_state_duration()
        assert duration >= 0.1

    def test_state_callback(self):
        """测试状态变化回调"""
        sm = EngineStateMachine()

        callback_data = {"called": False, "transition": None}

        def on_state_change(transition):
            callback_data["called"] = True
            callback_data["transition"] = transition

        sm.register_callback(on_state_change)
        sm.transition_to(EngineState.CONNECTING, "测试回调")

        assert callback_data["called"]
        assert callback_data["transition"].to_state == EngineState.CONNECTING

    def test_statistics(self):
        """测试统计信息"""
        sm = EngineStateMachine()
        sm.transition_to(EngineState.CONNECTING)
        sm.transition_to(EngineState.READY)

        stats = sm.get_statistics()

        assert stats["current_state"] == EngineState.READY.value
        assert stats["previous_state"] == EngineState.CONNECTING.value
        assert stats["total_transitions"] == 2
        assert "time_in_states" in stats

    def test_reset(self):
        """测试重置"""
        sm = EngineStateMachine()
        sm.transition_to(EngineState.CONNECTING)
        sm.transition_to(EngineState.READY)

        sm.reset()

        assert sm.current_state == EngineState.INITIALIZING
        assert sm.previous_state is None
        assert len(sm.get_history()) == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
