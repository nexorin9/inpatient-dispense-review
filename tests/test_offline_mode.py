"""T38 脱敏模式测试：外发被拒 / 中断异常不被 except Exception 吞 / 可见原因。"""

from __future__ import annotations

import pytest

from inp_review.egress import EgressBlocked, guard_egress, guard_model_call, guard_writeback, is_offline


def test_offline_switch_from_env():
    assert is_offline(env={"INP_OFFLINE_MODE": "1"}) is True
    assert is_offline(env={"INP_OFFLINE_MODE": "0"}) is False
    assert is_offline(flag=True, env={"INP_OFFLINE_MODE": "0"}) is True


def test_egress_blocked_both_actions():
    for guard in (guard_writeback, guard_model_call):
        with pytest.raises(EgressBlocked) as e:
            guard(env={"INP_OFFLINE_MODE": "1"})
        assert "脱敏模式" in e.value.reason


def test_exception_not_swallowed_by_except_exception():
    """EgressBlocked 继承 BaseException，不能被 except Exception 吞掉。"""

    with pytest.raises(EgressBlocked):
        try:
            guard_writeback(flag=True)
        except Exception:  # noqa: BLE001 - 模拟误吞：应吞不掉
            pytest.fail("EgressBlocked 不应该被 except Exception 捕获")
    assert not issubclass(EgressBlocked, Exception)
    assert issubclass(EgressBlocked, BaseException)


def test_online_mode_allows_egress():
    # 未开启脱敏时不阻断（调用方仍需凭据与端点，此处只测闸门本身）
    guard_writeback(env={"INP_OFFLINE_MODE": "0"})
    guard_model_call(env={"INP_OFFLINE_MODE": "0"})
