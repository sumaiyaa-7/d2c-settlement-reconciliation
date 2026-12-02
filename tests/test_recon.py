"""Checks that the reconciliation is complete and balanced. Run: pytest -q"""
from pathlib import Path

import pandas as pd

OUT = Path(__file__).resolve().parents[1] / "data" / "output"
RAW = Path(__file__).resolve().parents[1] / "data" / "raw"


def test_every_order_is_classified():
    recon = pd.read_csv(OUT / "order_recon.csv")
    oms = pd.read_csv(RAW / "oms_orders.csv")
    assert len(recon) == len(oms)
    assert recon.order_id.is_unique
    assert recon.recon_status.notna().all()


def test_tie_out_is_zero():
    tie = pd.read_csv(OUT / "tie_out.csv")
    assert abs(tie.amount.iloc[-1]) < 0.01


def test_matched_orders_really_match():
    r = pd.read_csv(OUT / "order_recon.csv")
    m = r[r.recon_status == "MATCHED"]
    assert (m.gw_net - m.sap_net).abs().max() < 0.01


def test_every_true_exception_has_owner_and_ticket():
    e = pd.read_csv(OUT / "exception_log.csv")
    true_breaks = e[e.recon_status != "TIMING"]
    assert true_breaks.owner.notna().all()
    assert true_breaks.ticket_id.notna().all()


def test_engine_finds_all_planted_issues():
    r = pd.read_csv(OUT / "order_recon.csv")
    key = pd.read_csv(Path(__file__).resolve().parents[1] / "data" / "answer_key" / "answer_key_orders.csv")
    s = r.merge(key, on="order_id")
    assert (s.recon_status == s.planted_issue).mean() == 1.0


def test_payouts_tie_to_gateway_transactions():
    gw = pd.read_csv(RAW / "gateway_transactions.csv")
    p = pd.read_csv(RAW / "gateway_payouts.csv")
    assert abs(gw.net_amount.sum() - p.payout_amount.sum()) < 0.05
