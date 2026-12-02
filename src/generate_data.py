"""
Generate synthetic Direct-to-Consumer (D2C) order-to-cash data.

Five source systems, the same ones a D2C cash applications analyst reconciles:
  1. oms_orders            - order management system (what the customer bought)
  2. gateway_transactions  - payment gateway captures and refunds (what was charged)
  3. gateway_payouts       - daily settlement batches paid out by each gateway
  4. bank_deposits         - what actually landed in the bank
  5. sap_postings          - SAP S/4HANA-style billing documents (what hit the ledger)

Known problems are planted on purpose and recorded in answer_key.csv so the
reconciliation engine can be scored. ALL DATA IS SYNTHETIC. Brands and
gateways are fictional.
"""
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 42
N_ORDERS = 12_000
START = date(2026, 10, 1)
END = date(2026, 11, 30)          # period being closed
TAX_RATE = 0.06625                # New Jersey sales tax

OUT = Path(__file__).resolve().parents[1] / "data" / "raw"

BRANDS = ["Lumiere Skin", "Velvet Hue Cosmetics", "Aurelle Hair", "Maison Noor Fragrance"]
CHANNELS = {"Web": 0.55, "App": 0.30, "Marketplace": 0.15}
GATEWAYS = {"CardStream": 0.50, "PayFlow": 0.30, "WalletPay": 0.20}
FEES = {"CardStream": (0.029, 0.30), "PayFlow": (0.026, 0.25), "WalletPay": (0.0349, 0.49)}


def r2(x):
    return float(np.round(x, 2))


def build_catalog(rng):
    rows = []
    for b in BRANDS:
        for i in range(1, 9):
            rows.append({"sku": f"{b[:3].upper()}-{i:03d}", "brand": b,
                         "list_price": r2(rng.choice([12, 18, 24, 29, 35, 42, 55, 68, 85, 95]) - 0.01)})
    return pd.DataFrame(rows)


def main():
    rng = np.random.default_rng(SEED)
    OUT.mkdir(parents=True, exist_ok=True)
    catalog = build_catalog(rng)
    days = (END - START).days + 1

    # Order volume ramps up toward Black Friday (Nov 27, 2026)
    day_weights = np.array([1.0 + (1.8 if (START + timedelta(d)) >= date(2026, 11, 20) else 0)
                            + (1.5 if (START + timedelta(d)) in (date(2026, 11, 27), date(2026, 11, 30)) else 0)
                            for d in range(days)])
    day_weights /= day_weights.sum()

    orders, answer = [], []
    for n in range(N_ORDERS):
        od = START + timedelta(int(rng.choice(days, p=day_weights)))
        item = catalog.iloc[rng.integers(len(catalog))]
        qty = int(rng.choice([1, 1, 1, 2, 2, 3]))
        promo = "NONE"
        p = rng.random()
        if od >= date(2026, 11, 20) and p < 0.35:
            promo = "HOLIDAY20"
        elif p < 0.10:
            promo = "WELCOME10"
        pct = {"NONE": 0, "WELCOME10": 0.10, "HOLIDAY20": 0.20}[promo]
        subtotal = r2(item.list_price * qty)
        discount = r2(subtotal * pct)
        tax = r2((subtotal - discount) * TAX_RATE)
        orders.append({
            "order_id": f"ORD-{100000 + n}",
            "order_date": od,
            "brand": item.brand,
            "channel": rng.choice(list(CHANNELS), p=list(CHANNELS.values())),
            "sku": item.sku, "qty": qty, "list_price": item.list_price,
            "subtotal": subtotal, "promo_code": promo, "discount": discount,
            "tax": tax, "order_total": r2(subtotal - discount + tax),
            "gateway": rng.choice(list(GATEWAYS), p=list(GATEWAYS.values())),
            "order_status": "Shipped",
        })
    oms = pd.DataFrame(orders)

    # ---- decide which orders get which planted issue (one issue per order max) ----
    issue = pd.Series("NONE", index=oms.index)
    u = rng.random(len(oms))

    # Story 1: a WalletPay interface mapping change on Nov 12-14 makes IDocs fail
    wp_window = (oms.gateway == "WalletPay") & oms.order_date.between(date(2026, 11, 12), date(2026, 11, 14))
    issue[wp_window & (u < 0.70)] = "INTERFACE_FAILURE"
    issue[(issue == "NONE") & (u > 0.998)] = "INTERFACE_FAILURE"          # a few random ones elsewhere

    # Story 2: HOLIDAY20 promo was never loaded into SAP pricing for Velvet Hue
    holiday_vh = (oms.promo_code == "HOLIDAY20") & (oms.brand == "Velvet Hue Cosmetics")
    issue[(issue == "NONE") & holiday_vh] = "PRICING_MISMATCH"

    u2 = rng.random(len(oms))
    free = issue == "NONE"
    issue[free & (u2 < 0.004)] = "BILLING_BLOCK"                                   # delivery not confirmed
    issue[free & (oms.gateway == "CardStream") & (u2 >= 0.004) & (u2 < 0.008)] = "DUPLICATE_CAPTURE"

    # Cancellations (normally the authorization is voided, so nothing is captured)
    u3 = rng.random(len(oms))
    free = issue == "NONE"
    cancelled = free & (u3 < 0.03)
    oms.loc[cancelled, "order_status"] = "Cancelled"
    cap_anyway = cancelled & (rng.random(len(oms)) < 0.12)
    issue[cap_anyway] = "CANCELLED_BUT_CAPTURED"

    # Returns (refunded in the gateway, credit memo expected in SAP)
    free = (issue == "NONE") & (oms.order_status == "Shipped")
    u4 = rng.random(len(oms))
    returned = free & (u4 < 0.07) & (oms.order_date <= date(2026, 11, 20))
    oms.loc[returned, "order_status"] = "Returned"
    no_cm = returned & (rng.random(len(oms)) < 0.08)
    issue[no_cm] = "REFUND_NOT_POSTED"

    # ---- gateway transactions ----
    gw = []
    t = 0

    def txn(o, ttype, d, amount):
        nonlocal t
        t += 1
        pct, fixed = FEES[o.gateway]
        fee = r2(amount * pct + fixed) if ttype == "CAPTURE" else 0.0
        gw.append({"txn_id": f"TXN-{500000 + t}", "order_id": o.order_id, "gateway": o.gateway,
                   "txn_type": ttype, "txn_date": d, "gross_amount": amount if ttype == "CAPTURE" else -amount,
                   "fee": fee, "net_amount": r2((amount - fee) if ttype == "CAPTURE" else -amount)})

    refund_dates = {}
    for i, o in oms.iterrows():
        if o.order_status == "Cancelled" and issue[i] != "CANCELLED_BUT_CAPTURED":
            continue
        txn(o, "CAPTURE", o.order_date, o.order_total)
        if issue[i] == "DUPLICATE_CAPTURE":
            txn(o, "CAPTURE", o.order_date, o.order_total)
        if o.order_status == "Returned":
            rd = min(o.order_date + timedelta(int(rng.integers(5, 11))), END)
            refund_dates[o.order_id] = rd
            txn(o, "REFUND", rd, o.order_total)
    gwt = pd.DataFrame(gw)

    # ---- payouts: one batch per gateway per day, paid T+2 ----
    gwt["batch_id"] = gwt.apply(lambda r: f"{r.gateway[:2].upper()}-{r.txn_date:%Y%m%d}", axis=1)
    payouts = (gwt.groupby(["batch_id", "gateway", "txn_date"], as_index=False)
               .agg(gross=("gross_amount", "sum"), fees=("fee", "sum"), payout_amount=("net_amount", "sum")))
    payouts["payout_date"] = payouts.txn_date + timedelta(days=2)
    payouts = payouts.rename(columns={"txn_date": "activity_date"})
    for c in ["gross", "fees", "payout_amount"]:
        payouts[c] = payouts[c].round(2)

    # ---- bank deposits ----
    bank = payouts[["batch_id", "payout_date", "payout_amount"]].copy()
    bank.columns = ["reference", "deposit_date", "amount"]
    bank["reference"] = "ACH " + bank.reference
    batch_issue = {}
    pick = payouts.sample(3, random_state=SEED).batch_id.tolist()
    for b in pick[:2]:                                    # gateway held back a reserve
        hold = r2(float(rng.integers(300, 900)) + 0.00)
        bank.loc[bank.reference == "ACH " + b, "amount"] -= hold
        batch_issue[b] = "RESERVE_HOLD"
    bank.loc[bank.reference == "ACH " + pick[2], "reference"] = "ACH DEPOSIT"   # reference missing
    batch_issue[pick[2]] = "MISSING_REFERENCE"
    bank["amount"] = bank.amount.round(2)
    bank.insert(0, "deposit_id", [f"DEP-{70000 + i}" for i in range(len(bank))])

    # ---- SAP postings ----
    sap = []
    d = 0
    for i, o in oms.iterrows():
        if o.order_status == "Cancelled":
            continue                                     # cancelled orders are never billed
        lag = int(rng.choice([0, 1], p=[0.6, 0.4]))
        post = o.order_date + timedelta(lag)
        amount = o.order_total
        status, block = "POSTED", ""
        if issue[i] == "INTERFACE_FAILURE":
            status = "FAILED"
        if issue[i] == "BILLING_BLOCK":
            status, block = "BLOCKED", "Z2"
        if issue[i] == "PRICING_MISMATCH":
            amount = r2(o.subtotal + r2(o.subtotal * TAX_RATE))   # billed at list price
        d += 1
        sap.append({"billing_doc": f"90{d:08d}", "order_id": o.order_id, "doc_type": "INVOICE",
                    "posting_date": post, "amount": amount, "billing_block": block,
                    "interface_status": status})
        if o.order_status == "Returned" and issue[i] != "REFUND_NOT_POSTED":
            d += 1
            rd = refund_dates[o.order_id] + timedelta(int(rng.choice([0, 1], p=[0.7, 0.3])))
            sap.append({"billing_doc": f"90{d:08d}", "order_id": o.order_id, "doc_type": "CREDIT_MEMO",
                        "posting_date": rd, "amount": -o.order_total, "billing_block": "",
                        "interface_status": "POSTED"})
    sapdf = pd.DataFrame(sap)

    # Timing differences happen naturally: anything posted after Nov 30
    late_orders = set(sapdf.loc[(sapdf.posting_date > END) & (sapdf.interface_status == "POSTED"), "order_id"])
    issue[(issue == "NONE") & oms.order_id.isin(late_orders)] = "TIMING"
    issue[(issue == "NONE")] = "MATCHED"

    # ---- write ----
    oms.to_csv(OUT / "oms_orders.csv", index=False)
    gwt.to_csv(OUT / "gateway_transactions.csv", index=False)
    payouts.to_csv(OUT / "gateway_payouts.csv", index=False)
    bank.to_csv(OUT / "bank_deposits.csv", index=False)
    sapdf.to_csv(OUT / "sap_postings.csv", index=False)
    ak = OUT.parent / "answer_key"
    ak.mkdir(exist_ok=True)
    pd.DataFrame({"order_id": oms.order_id, "planted_issue": issue}).to_csv(ak / "answer_key_orders.csv", index=False)
    pd.DataFrame([{"batch_id": k, "planted_issue": v} for k, v in batch_issue.items()]).to_csv(
        ak / "answer_key_batches.csv", index=False)

    print(f"orders={len(oms):,} gateway_txns={len(gwt):,} payouts={len(payouts):,} "
          f"bank={len(bank):,} sap_docs={len(sapdf):,}")
    print(issue.value_counts().to_string())


if __name__ == "__main__":
    main()
