"""Wallet/Equity/C_ext separation, independent leverages, deposit-neutrality, no leverage PnL multiplier.

CYCLE-1 HARNESS REPAIR (every original assertion and numeric value preserved):
  H-04  session-scoped `kernel` fixture instead of four Kernel() loads;
  H-03  None returns; the informational line is printed, not returned;
  removed the unused `from dataclasses import replace` import.
test_wallet_derivation_mode needs no engine and therefore takes no fixture.
"""
import _ctx  # noqa: F401
import math

from adapter import Kernel, account_diagnostics
from input_models import AccountConfig, ExchangeConfig, ScenarioConfig


def base():
    return ScenarioConfig(module="M2", dD0=0.0, P1=90.0, P2=100.0, T_k=50.0,
        account=AccountConfig(P0=50.0, E_base=1000.0, R_hist=0.0, C_ext=500.0, L_max=500.0,
                              q_L=3.0, q_S=2.0, Pbar_L=100.0, Pbar_S=100.0, ell_L=10.0, ell_S=25.0),
        exchange=ExchangeConfig())


def test_wallet_equity_separation(kernel):
    cfg = base(); d = account_diagnostics(kernel, cfg)
    assert d["wallet"] == 1000.0
    assert d["u_pnl_L"] == -150.0 and d["u_pnl_S"] == 100.0 and d["u_pnl_combined"] == -50.0
    assert d["equity"] == 950.0
    assert d["required_im"] == 19.0                      # GROSS, mark 50, 10x/25x
    assert d["free_margin"] == d["equity"] - d["required_im"]
    assert d["wallet"] != d["equity"]                    # never equate them
    assert d["C_ext_uncommitted"] == 500.0 and d["dD0_injected"] == 0.0
    st = kernel.build_state(cfg)
    assert st.required_im(P=100.0) == 38.0
    print("test_accounting: wallet=1000, uPnL=-50, equity=950, IM@50=19, IM@100=38, free!=wallet")


def test_independent_leverage_changes_im_not_pnl(kernel):
    cfg = base()
    a = account_diagnostics(kernel, cfg)
    cfg2 = base(); cfg2.account.ell_L, cfg2.account.ell_S = 25.0, 10.0
    b = account_diagnostics(kernel, cfg2)
    assert b["required_im"] == 16.0 and kernel.build_state(cfg2).required_im(P=100.0) == 32.0
    assert a["equity"] == b["equity"] == 950.0
    assert a["u_pnl_combined"] == b["u_pnl_combined"] == -50.0   # NO 25x multiplier on price PnL
    print("test_accounting: 10x/25x vs 25x/10x changes IM (19/38 -> 16/32), price PnL unchanged")


def test_deposit_is_not_profit(kernel):
    cfg = base()
    st = kernel.build_state(cfg)
    assert st.equity(dD0=40.0) == 990.0
    assert st.net_trading_profit(dD0=40.0) == st.net_trading_profit(dD0=0.0)
    cfg40 = base(); cfg40.dD0 = 40.0
    d0 = account_diagnostics(kernel, base()); d40 = account_diagnostics(kernel, cfg40)
    assert d40["equity_with_injection"] - d0["equity"] == 40.0
    assert d40["net_trading_profit_with_injection"] == d0["net_trading_profit"]
    print("test_accounting: +40 deposit raises equity by 40, trading profit unchanged")


def test_wallet_derivation_mode():
    cfg = base(); cfg.account.capital_input_mode = "WALLET"
    cfg.account.wallet_input = 950.0; cfg.account.R_hist = -50.0
    cfg.validated()
    assert math.isclose(cfg.account.E_base, 1000.0)
    assert "E_base = Wallet - R_hist" in cfg.account.wallet_derivation
    print("test_accounting: WALLET mode derives E_base=1000 from Wallet=950, R_hist=-50 (shown)")


if __name__ == "__main__":
    _k = Kernel()
    test_wallet_equity_separation(_k)
    test_independent_leverage_changes_im_not_pnl(_k)
    test_deposit_is_not_profit(_k)
    test_wallet_derivation_mode()
