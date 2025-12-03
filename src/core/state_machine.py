"""
引擎状态机

管理套利引擎的状态转换
"""
import time
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

from src.config.constants import EngineState
from src.utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class StateTransition:
    """状态转换记录"""

    timestamp: float
    from_state: EngineState
    to_state: EngineState
    reason: str


class EngineStateMachine:
    """
    引擎状态机

    管理引擎状态的转换和历史记录
    """

    # 允许的状态转换映射
    ALLOWED_TRANSITIONS: Dict[EngineState, List[EngineState]] = {
        EngineState.INITIALIZING: [
            EngineState.CONNECTING,
            EngineState.STOPPED,
            EngineState.ERROR,
        ],
        EngineState.CONNECTING: [
            EngineState.READY,
            EngineState.ERROR,
            EngineState.STOPPED,
        ],
        EngineState.READY: [
            EngineState.MONITORING,
            EngineState.ERROR,
            EngineState.STOPPED,
        ],
        EngineState.MONITORING: [
            EngineState.ERROR,
            EngineState.STOPPED,
        ],
        EngineState.ERROR: [
            EngineState.CONNECTING,
            EngineState.STOPPED,
        ],
        EngineState.STOPPED: [
            EngineState.INITIALIZING,
        ],
    }

    def __init__(self, initial_state: EngineState = EngineState.INITIALIZING):
        """
        初始化状态机

        Args:
            initial_state: 初始状态
        """
        self._current_state = initial_state
        self._previous_state: Optional[EngineState] = None

        # 状态转换历史
        self._history: List[StateTransition] = []

        # 状态变化回调
        self._callbacks: List[Callable] = []

        logger.info("初始化状态机", initial_state=initial_state.value)

    @property
    def current_state(self) -> EngineState:
        """获取当前状态"""
        return self._current_state

    @property
    def previous_state(self) -> Optional[EngineState]:
        """获取前一个状态"""
        return self._previous_state

    def transition_to(self, new_state: EngineState, reason: str = "") -> bool:
        """
        转换到新状态

        Args:
            new_state: 新状态
            reason: 转换原因

        Returns:
            是否成功转换
        """
        # 检查是否是相同状态
        if new_state == self._current_state:
            logger.debug(
                "状态转换被忽略（相同状态）",
                state=new_state.value,
            )
            return False

        # 检查转换是否允许
        if not self._is_transition_allowed(self._current_state, new_state):
            logger.error(
                "非法状态转换",
                from_state=self._current_state.value,
                to_state=new_state.value,
                reason=reason,
            )
            return False

        # 记录转换
        transition = StateTransition(
            timestamp=time.time(),
            from_state=self._current_state,
            to_state=new_state,
            reason=reason,
        )
        self._history.append(transition)

        # 更新状态
        self._previous_state = self._current_state
        self._current_state = new_state

        logger.info(
            "状态转换",
            from_state=self._previous_state.value,
            to_state=self._current_state.value,
            reason=reason,
        )

        # 触发回调
        self._trigger_callbacks(transition)

        return True

    def _is_transition_allowed(
        self, from_state: EngineState, to_state: EngineState
    ) -> bool:
        """
        检查状态转换是否允许

        Args:
            from_state: 源状态
            to_state: 目标状态

        Returns:
            是否允许
        """
        if from_state not in self.ALLOWED_TRANSITIONS:
            return False

        return to_state in self.ALLOWED_TRANSITIONS[from_state]

    def is_in_state(self, state: EngineState) -> bool:
        """
        检查是否处于指定状态

        Args:
            state: 要检查的状态

        Returns:
            是否处于指定状态
        """
        return self._current_state == state

    def is_operational(self) -> bool:
        """
        检查是否处于可操作状态

        Returns:
            是否可操作（READY 或 MONITORING）
        """
        return self._current_state in [EngineState.READY, EngineState.MONITORING]

    def can_transition_to(self, state: EngineState) -> bool:
        """
        检查是否可以转换到指定状态

        Args:
            state: 目标状态

        Returns:
            是否可以转换
        """
        return self._is_transition_allowed(self._current_state, state)

    def register_callback(self, callback: Callable[[StateTransition], None]) -> None:
        """
        注册状态变化回调

        Args:
            callback: 回调函数，接收 StateTransition 对象
        """
        self._callbacks.append(callback)
        logger.debug("注册状态变化回调", callback=callback.__name__)

    def _trigger_callbacks(self, transition: StateTransition) -> None:
        """
        触发状态变化回调

        Args:
            transition: 状态转换记录
        """
        for callback in self._callbacks:
            try:
                callback(transition)
            except Exception as e:
                logger.error(
                    "状态变化回调执行失败",
                    callback=callback.__name__,
                    error=str(e),
                    exc_info=e,
                )

    def get_history(self, limit: Optional[int] = None) -> List[StateTransition]:
        """
        获取状态转换历史

        Args:
            limit: 限制返回数量（最近的 N 条）

        Returns:
            状态转换历史列表
        """
        if limit:
            return self._history[-limit:]
        return self._history.copy()

    def get_state_duration(self) -> float:
        """
        获取当前状态持续时间

        Returns:
            持续时间（秒）
        """
        if not self._history:
            return 0.0

        last_transition = self._history[-1]
        return time.time() - last_transition.timestamp

    def get_total_time_in_state(self, state: EngineState) -> float:
        """
        获取在指定状态的总时间

        Args:
            state: 状态

        Returns:
            总时间（秒）
        """
        total_time = 0.0
        current_time = time.time()

        for i, transition in enumerate(self._history):
            # 如果转换到了指定状态
            if transition.to_state == state:
                # 计算该状态的持续时间
                if i < len(self._history) - 1:
                    # 如果不是最后一次转换，使用下一次转换的时间
                    next_transition = self._history[i + 1]
                    duration = next_transition.timestamp - transition.timestamp
                else:
                    # 如果是最后一次转换且当前状态匹配，使用当前时间
                    if self._current_state == state:
                        duration = current_time - transition.timestamp
                    else:
                        duration = 0.0

                total_time += duration

        return total_time

    def get_statistics(self) -> Dict:
        """
        获取状态统计信息

        Returns:
            统计字典
        """
        stats = {
            "current_state": self._current_state.value,
            "previous_state": (
                self._previous_state.value if self._previous_state else None
            ),
            "current_state_duration": self.get_state_duration(),
            "total_transitions": len(self._history),
            "time_in_states": {},
        }

        # 计算每个状态的总时间
        for state in EngineState:
            total_time = self.get_total_time_in_state(state)
            if total_time > 0:
                stats["time_in_states"][state.value] = total_time

        return stats

    def reset(self, initial_state: EngineState = EngineState.INITIALIZING) -> None:
        """
        重置状态机

        Args:
            initial_state: 初始状态
        """
        logger.info("重置状态机", initial_state=initial_state.value)

        self._current_state = initial_state
        self._previous_state = None
        self._history.clear()

    def __repr__(self) -> str:
        """字符串表示"""
        return (
            f"<EngineStateMachine(current={self._current_state.value}, "
            f"transitions={len(self._history)})>"
        )
