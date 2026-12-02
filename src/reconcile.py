"""
Run the daily/period-end reconciliation.

1. Load the five source extracts into a SQLite database
2. Run the SQL matching rules (sql/01_order_recon.sql, sql/02_batch_recon.sql)
3. Build the exception log, aging, incident tickets and tie-out
4. Score the engine against the planted answer key
Outputs go to data/output/.
"""
import sqlite3
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW, OUT, SQL = ROOT / "data" / "raw", ROOT / "data" / "output", ROOT / "sql"
PERIOD_END = "2026-11-30"

# What each exception means, who owns it, and what fixes it
PLAYBOOK = {
    "INTERFACE_FAILURE": ("IT", "Order data failed to post to SAP (IDoc error)",
                          "Fix interface mapping, reprocess failed IDocs"),
    "PRICING_MISMATCH": ("Pricing / IT", "Promo discount missing from SAP pricing conditions",
                         "Load promo condition in SAP, re-price and re-bill"),
    "BILLING_BLOCK": ("Supply Chain", "Billing blocked: delivery not confirmed (Z2)",
                      "Confirm delivery, release billing block"),
    "DUPLICATE_CAPTURE": ("IT / Payments", "Customer charged twice by gateway retry",
                          "Refund duplicate charge, fix retry logic"),
    "REFUND_NOT_POSTED": ("AR", "Refund paid to customer but no SAP credit memo",
                          "Create credit memo in SAP"),
    "CANCELLED_BUT_CAPTURED": ("AR / Customer Care", "Order cancelled but payment still captured",
                               "Refund customer, void capture"),
    "TIMING": ("None (monitor)", "Posted in SAP after period close",
               "No action; confirm it clears next period"),
    "UNEXPLAINED": ("AR", "No rule matched", "Manual investigation"),
}


def load(con):
    for name in ["oms_orders", "gateway_transactions", "gateway_payouts", "bank_deposits", "sap_postings"]:
        pd.read_csv(RAW / f"{name}.csv", dtype={"billing_doc": str}).to_sql(name, con, index=False, if_exists="replace")


def run_sql(con, file):
    script = (SQL / file).read_text().replace(":period_end", f"'{PERIOD_END}'")
    con.executescript(script)


def aging_bucket(days):
    if days <= 15:
        return "0-15"
    if days <= 30:
        return "16-30"
    return "31+"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(OUT / "recon.db")
    load(con)
    run_sql(con, "01_order_recon.sql")
    run_sql(con, "02_batch_recon.sql")

    recon = pd.read_sql("SELECT * FROM order_recon", con, parse_dates=["order_date"])
    batch = pd.read_sql("SELECT * FROM batch_recon", con)

    # ---------- Exception log ----------
    exc = recon[recon.recon_status != "MATCHED"].copy()
    # $ at risk: for pricing it's the overbilled amount, otherwise the gateway-vs-SAP gap
    exc["amount_at_risk"] = exc.gw_minus_sap.abs()
    is_price = exc.recon_status == "PRICING_MISMATCH"
    exc.loc[is_price, "amount_at_risk"] = (exc.sap_invoice_amount - exc.order_total)[is_price]
    exc["amount_at_risk"] = exc.amount_at_risk.round(2)
    exc["owner"] = exc.recon_status.map(lambda s: PLAYBOOK[s][0])
    exc["root_cause"] = exc.recon_status.map(lambda s: PLAYBOOK[s][1])
    exc["next_action"] = exc.recon_status.map(lambda s: PLAYBOOK[s][2])
    exc["days_open"] = (pd.Timestamp(PERIOD_END) - exc.order_date).dt.days
    exc["aging_bucket"] = exc.days_open.map(aging_bucket)
    exc["status"] = "Open"
    exc = exc.sort_values(["recon_status", "order_date"]).reset_index(drop=True)
    exc.insert(0, "exception_id", [f"EXC-{i + 1:05d}" for i in range(len(exc))])

    # ---------- Root-cause clustering -> incident tickets ----------
    tickets = []
    n = 0
    for status, g in exc[exc.recon_status != "TIMING"].groupby("recon_status"):
        n += 1
        top_gw = g.gateway.value_counts()
        top_brand = g.brand.value_counts()
        top_promo = g.promo_code.value_counts()
        pattern = []
        if top_gw.iloc[0] / len(g) >= 0.8:
            pattern.append(f"{top_gw.index[0]} only ({top_gw.iloc[0] / len(g):.0%})")
        if top_brand.iloc[0] / len(g) >= 0.8:
            pattern.append(f"{top_brand.index[0]} only")
        if top_promo.index[0] != "NONE" and top_promo.iloc[0] / len(g) >= 0.8:
            pattern.append(f"promo {top_promo.index[0]}")
        # date concentration: share of exceptions inside the busiest 3-day window
        daily = g.groupby(g.order_date.dt.date).size().sort_index()
        roll = daily.rolling(3, min_periods=1).sum()
        end_day = roll.idxmax()
        if roll.max() / len(g) >= 0.5:
            start_day = (pd.Timestamp(end_day) - pd.Timedelta(days=2)).date()
            pattern.append(f"{roll.max() / len(g):.0%} between {start_day:%b %d}-{end_day:%b %d}")
        tickets.append({
            "ticket_id": f"INC-{1000 + n}",
            "exception_type": status,
            "assigned_to": PLAYBOOK[status][0],
            "exceptions_linked": len(g),
            "amount_at_risk": round(g.amount_at_risk.sum(), 2),
            "pattern_found": "; ".join(pattern) if pattern else "No single pattern (random)",
            "root_cause": PLAYBOOK[status][1],
            "requested_fix": PLAYBOOK[status][2],
            "priority": "High" if g.amount_at_risk.sum() > 5000 else "Medium",
            "opened": PERIOD_END,
            "status": "Open",
        })
    tickets = pd.DataFrame(tickets).sort_values("amount_at_risk", ascending=False).reset_index(drop=True)
    tickets["ticket_id"] = [f"INC-{1001 + i}" for i in range(len(tickets))]   # biggest $ first
    exc = exc.merge(tickets[["exception_type", "ticket_id"]], left_on="recon_status",
                    right_on="exception_type", how="left").drop(columns="exception_type")

    # ---------- Tie-out (proves nothing is lost) ----------
    gw_total = round(recon.gw_net.sum(), 2)
    sap_total = round(recon.sap_net.sum(), 2)
    by_cat = recon.groupby("recon_status").gw_minus_sap.sum().round(2)
    tie = [{"line": "Gateway net charged (captures - refunds)", "amount": gw_total},
           {"line": "SAP net posted in period", "amount": sap_total},
           {"line": "Difference to explain", "amount": round(gw_total - sap_total, 2)}]
    tie += [{"line": f"  explained by {k}", "amount": v} for k, v in by_cat.items() if k != "MATCHED"]
    unexplained = round(gw_total - sap_total - by_cat.drop("MATCHED", errors="ignore").sum(), 2) + 0.0
    tie.append({"line": "Unexplained difference (must be 0.00)", "amount": unexplained})
    tie = pd.DataFrame(tie)

    # ---------- Summary ----------
    summary = (recon.groupby("recon_status")
               .agg(orders=("order_id", "count"), gw_minus_sap=("gw_minus_sap", "sum"))
               .reset_index())
    summary["gw_minus_sap"] = summary.gw_minus_sap.round(2)
    risk = exc.groupby("recon_status").amount_at_risk.sum()
    summary["amount_at_risk"] = summary.recon_status.map(risk).fillna(0).round(2)
    summary["share_of_orders"] = (summary.orders / len(recon)).round(4)

    # ---------- Score against the answer key ----------
    key = pd.read_csv(ROOT / "data" / "answer_key" / "answer_key_orders.csv")
    scored = recon[["order_id", "recon_status"]].merge(key, on="order_id")
    order_accuracy = (scored.recon_status == scored.planted_issue).mean()
    bkey = pd.read_csv(ROOT / "data" / "answer_key" / "answer_key_batches.csv")
    flagged_batches = set(batch.loc[batch.recon_status != "MATCHED", "batch_id"])
    batch_found = bkey.batch_id.isin(flagged_batches).mean()
    confusion = pd.crosstab(scored.planted_issue, scored.recon_status)

    # ---------- Write outputs ----------
    recon.to_csv(OUT / "order_recon.csv", index=False)
    batch.to_csv(OUT / "batch_recon.csv", index=False)
    exc.to_csv(OUT / "exception_log.csv", index=False)
    tickets.to_csv(OUT / "incident_tickets.csv", index=False)
    tie.to_csv(OUT / "tie_out.csv", index=False)
    summary.to_csv(OUT / "recon_summary.csv", index=False)
    confusion.to_csv(OUT / "engine_vs_answer_key.csv")

    matched = (recon.recon_status == "MATCHED").sum()
    true_breaks = exc[exc.recon_status != "TIMING"]
    print(f"Orders reconciled:        {len(recon):,}")
    print(f"Auto-matched:             {matched:,} ({matched / len(recon):.1%})")
    print(f"Timing items:             {(recon.recon_status == 'TIMING').sum():,}")
    print(f"True exceptions:          {len(true_breaks):,}  ${true_breaks.amount_at_risk.sum():,.2f} at risk")
    print(f"Unexplained (manual):     {(recon.recon_status == 'UNEXPLAINED').sum():,}")
    print(f"Tie-out unexplained:      ${unexplained:,.2f}")
    print(f"Batches: {len(batch)}, flagged: {len(flagged_batches)}")
    print(f"Engine accuracy vs key:   orders {order_accuracy:.2%}, planted batch issues found {batch_found:.0%}")
    print("\nTickets:\n" + tickets[["ticket_id", "exception_type", "exceptions_linked",
                                     "amount_at_risk", "pattern_found"]].to_string(index=False))
    print("\nBatch exceptions:\n" + batch[batch.recon_status != "MATCHED"][
        ["batch_id", "payout_amount", "bank_amount", "variance", "recon_status"]].to_string(index=False))
    con.close()


if __name__ == "__main__":
    main()
