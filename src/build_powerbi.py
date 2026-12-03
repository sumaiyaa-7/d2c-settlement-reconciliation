"""
1. Export a star-schema data model for Power BI (powerbi/data/*.csv)
2. Render dashboard preview images for the README (images/*.png)
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "output"
PBI = ROOT / "powerbi" / "data"
IMG = ROOT / "images"
PBI.mkdir(parents=True, exist_ok=True)
IMG.mkdir(exist_ok=True)

INK, INK2, GRID, AXIS, SURF, PAGE = "#191919", "#666666", "#e7e7e7", "#c2c2c2", "#ffffff", "#f4f6f9"
BLUE, ORANGE = "#257de0", "#f47230"
SEQ = ["#b6d5f8", "#519ced", "#1757ac"]          # aging: light -> dark (older = darker)
GOOD, CRIT = "#0aac23", "#dc3c3d"
NAVY = "#1F3864"

LABELS = {"INTERFACE_FAILURE": "Interface failure (IDoc)", "PRICING_MISMATCH": "Pricing mismatch",
          "BILLING_BLOCK": "Billing block", "DUPLICATE_CAPTURE": "Duplicate capture",
          "REFUND_NOT_POSTED": "Refund not posted", "CANCELLED_BUT_CAPTURED": "Cancelled but captured",
          "TIMING": "Timing (next period)"}


def export_model(recon, exc, batch, tickets):
    """Star schema for Power BI. fact_exceptions holds TRUE breaks only (timing items live in fact_order_recon)."""
    fo = recon[["order_id", "order_date", "brand", "channel", "gateway", "promo_code", "order_status",
                "oms_expected", "gw_net", "sap_net", "gw_minus_sap", "recon_status"]]
    fo.to_csv(PBI / "fact_order_recon.csv", index=False)
    fe = exc[exc.recon_status != "TIMING"]
    fe[["exception_id", "order_id", "order_date", "brand", "gateway", "promo_code", "recon_status",
        "amount_at_risk", "owner", "days_open", "aging_bucket", "ticket_id", "status"]].to_csv(
        PBI / "fact_exceptions.csv", index=False)
    batch[["batch_id", "gateway", "activity_date", "payout_date", "gross", "fees", "payout_amount",
           "deposit_id", "bank_amount", "variance", "match_rule", "recon_status"]].to_csv(
        PBI / "fact_batch_recon.csv", index=False)
    tickets.rename(columns={"exception_type": "recon_status"})[["ticket_id", "recon_status", "assigned_to", "exceptions_linked", "amount_at_risk",
             "pattern_found", "root_cause", "requested_fix", "priority", "status"]].to_csv(
        PBI / "fact_incident_tickets.csv", index=False)

    d = pd.DataFrame({"date": pd.date_range("2026-10-01", "2026-11-30")})
    d["week_start"] = d.date - pd.to_timedelta(d.date.dt.weekday, unit="D")      # Monday
    d["month_start"] = d.date.dt.to_period("M").dt.start_time
    d["day_name"] = d.date.dt.strftime("%a")
    # a week counts as complete only if all 7 days are inside Oct 1 - Nov 30
    d["is_complete_week"] = d.groupby("week_start").date.transform("count") == 7
    d.to_csv(PBI / "dim_date.csv", index=False, date_format="%Y-%m-%d")

    cat = {"Lumiere Skin": "Skincare", "Velvet Hue Cosmetics": "Makeup", "Aurelle Hair": "Haircare",
           "Maison Noor Fragrance": "Fragrance"}
    db = pd.DataFrame({"brand": sorted(recon.brand.unique())})
    db["category"] = db.brand.map(cat)
    db.to_csv(PBI / "dim_brand.csv", index=False)
    pd.DataFrame({"gateway": ["CardStream", "PayFlow", "WalletPay"],
                  "fee_pct": [0.029, 0.026, 0.0349], "fee_fixed": [0.30, 0.25, 0.49]}).to_csv(
        PBI / "dim_gateway.csv", index=False)
    from reconcile import PLAYBOOK
    rows = []
    for i, (k, (owner, rc, act)) in enumerate(PLAYBOOK.items(), 1):
        if k in ("UNEXPLAINED", "TIMING"):
            continue
        rows.append({"recon_status": k, "exception_type": LABELS[k], "owner": owner, "root_cause": rc,
                     "next_action": act})
    pd.DataFrame(rows).to_csv(PBI / "dim_exception_type.csv", index=False)


def style(ax, title):
    ax.set_title(title, loc="left", fontsize=12, fontweight="bold", color=INK, pad=10)
    ax.set_facecolor(SURF)
    for s in ["top", "right", "left"]:
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(AXIS)
    ax.tick_params(colors=INK2, labelsize=9, length=0)


def card(fig, rect, label, value, note=None, color=INK):
    ax = fig.add_axes(rect)
    ax.set_xticks([]); ax.set_yticks([])
    ax.set_facecolor(SURF)
    for s in ax.spines.values():
        s.set_color("#dde3ea")
    ax.text(0.06, 0.70, label, fontsize=10, color=INK2, transform=ax.transAxes)
    ax.text(0.06, 0.28, value, fontsize=22, fontweight="bold", color=color, transform=ax.transAxes)
    if note:
        ax.text(0.06, 0.08, note, fontsize=8.5, color=INK2, transform=ax.transAxes)


def page_header(fig, title, sub):
    fig.patch.set_facecolor(PAGE)
    hdr = fig.add_axes([0, 0.92, 1, 0.08])
    hdr.set_facecolor(NAVY); hdr.set_xticks([]); hdr.set_yticks([])
    for s in hdr.spines.values():
        s.set_visible(False)
    hdr.text(0.02, 0.55, title, color="white", fontsize=16, fontweight="bold", va="center")
    hdr.text(0.02, 0.15, sub, color="#cfd8e6", fontsize=9.5, va="center")


def page1(recon, exc, batch, tie_unexplained):
    fig = plt.figure(figsize=(16, 9), dpi=110)
    page_header(fig, "D2C Settlement Health  |  Oct-Nov 2026",
                "OMS  →  Payment gateway  →  Bank  →  SAP S/4HANA   ·   synthetic data, fictional brands")
    n = len(recon)
    matched = (recon.recon_status == "MATCHED").sum()
    true_exc = exc[exc.recon_status != "TIMING"]
    var_batches = (batch.recon_status == "AMOUNT_VARIANCE").sum()
    cards = [("Orders reconciled", f"{n:,}", "3-way: OMS / gateway / SAP", INK),
             ("Auto-match rate", f"{matched / n:.1%}", f"{matched:,} orders matched", INK),
             ("True exceptions", f"{len(true_exc):,}", f"${true_exc.amount_at_risk.sum():,.0f} at risk", CRIT),
             ("Timing items", f"{(recon.recon_status == 'TIMING').sum():,}", "posted after Nov 30, clears in Dec", INK),
             ("Bank variances", f"{var_batches} of {len(batch)}", f"${batch.variance.sum():,.0f} short-paid", CRIT),
             ("Tie-out unexplained", f"${abs(tie_unexplained):,.2f}", "every $ explained", GOOD)]
    w = 0.148
    for i, c in enumerate(cards):
        card(fig, [0.02 + i * (w + 0.013), 0.74, w, 0.14], *c)

    # daily true exceptions, split into the two stories vs everything else
    ax = fig.add_axes([0.05, 0.08, 0.52, 0.56])
    style(ax, "Daily exceptions found  (by order date)")
    t = true_exc.copy()
    t["day"] = t.order_date.dt.normalize()
    days = pd.date_range("2026-10-01", "2026-11-30")
    groups = [("Pricing mismatch", t.recon_status == "PRICING_MISMATCH", ORANGE),
              ("Interface failure", t.recon_status == "INTERFACE_FAILURE", BLUE),
              ("All other breaks", ~t.recon_status.isin(["PRICING_MISMATCH", "INTERFACE_FAILURE"]), "#9c9c9c")]
    bottom = pd.Series(0, index=days)
    for lab, mask, col in groups:
        s = t[mask].groupby("day").size().reindex(days, fill_value=0)
        ax.bar(days, s, bottom=bottom, color=col, width=0.8, label=lab, edgecolor=SURF, linewidth=0.6)
        bottom += s
    ax.yaxis.grid(True, color=GRID, linewidth=0.8); ax.set_axisbelow(True)
    ax.legend(frameon=False, fontsize=9, loc="upper left", labelcolor=INK2)
    ax.annotate("WalletPay interface\nmapping change\nNov 12-14", xy=(pd.Timestamp("2026-11-13"), 30),
                xytext=(pd.Timestamp("2026-10-22"), 40), fontsize=9, color=INK,
                arrowprops=dict(arrowstyle="-", color=INK2, lw=0.8))
    ax.annotate("HOLIDAY20 promo not\nloaded in SAP pricing\n(Velvet Hue only)", xy=(pd.Timestamp("2026-11-24"), 50),
                xytext=(pd.Timestamp("2026-11-01"), 62), fontsize=9, color=INK,
                arrowprops=dict(arrowstyle="-", color=INK2, lw=0.8))
    ax.set_ylabel("Exceptions", color=INK2, fontsize=9)
    import matplotlib.dates as mdates
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))

    # $ at risk by type
    ax2 = fig.add_axes([0.72, 0.08, 0.25, 0.56])
    style(ax2, "$ at risk by exception type")
    r = true_exc.groupby("recon_status").amount_at_risk.agg(["sum", "count"]).sort_values("sum")
    y = [LABELS[k] for k in r.index]
    ax2.barh(y, r["sum"], color=BLUE, height=0.6)
    for i, (v, c) in enumerate(zip(r["sum"], r["count"])):
        ax2.text(v + 120, i, f"${v:,.0f}  ({c})", va="center", fontsize=9, color=INK)
    ax2.set_xlim(0, r["sum"].max() * 1.45)
    ax2.set_xticks([])
    ax2.spines["bottom"].set_visible(False)
    ax2.tick_params(axis="y", labelsize=9.5, colors=INK)
    fig.savefig(IMG / "dashboard_settlement_health.png", facecolor=PAGE)
    plt.close(fig)


def page2(exc, batch, tickets):
    fig = plt.figure(figsize=(16, 9), dpi=110)
    page_header(fig, "Exceptions, Aging & Escalations  |  as of Nov 30, 2026",
                "Root causes clustered into incident tickets for IT, Pricing, Supply Chain and AR")

    ax = fig.add_axes([0.17, 0.50, 0.33, 0.36])
    style(ax, "Aging of open exceptions ($)")
    a = exc.pivot_table(index="recon_status", columns="aging_bucket", values="amount_at_risk",
                        aggfunc="sum", fill_value=0).reindex(columns=["0-15", "16-30", "31+"], fill_value=0)
    a = a.loc[a.sum(axis=1).sort_values().index]
    left = pd.Series(0.0, index=a.index)
    for b, col in zip(a.columns, SEQ):
        ax.barh([LABELS[k] for k in a.index], a[b], left=left, color=col, height=0.6,
                label=f"{b} days", edgecolor=SURF, linewidth=1.5)
        left += a[b]
    ax.legend(frameon=False, fontsize=9, ncol=3, loc="lower right", labelcolor=INK2)
    ax.xaxis.grid(True, color=GRID); ax.set_axisbelow(True)
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"${v / 1000:.0f}K"))
    ax.tick_params(axis="y", colors=INK, labelsize=9.5)

    ax2 = fig.add_axes([0.60, 0.50, 0.37, 0.36])
    style(ax2, "Gateway payout vs bank deposit (183 batches)")
    bv = batch.sort_values("payout_date")
    ok = bv.recon_status.str.startswith("MATCHED")
    ax2.scatter(pd.to_datetime(bv.payout_date[ok]), bv.payout_amount[ok], s=14, color="#9c9c9c", label="Matched")
    ax2.scatter(pd.to_datetime(bv.payout_date[~ok]), bv.payout_amount[~ok], s=70, color=CRIT,
                edgecolor="white", linewidth=1.5, label="Short-paid (reserve hold)", zorder=3)
    for _, rw in bv[~ok].iterrows():
        ax2.annotate(f"{rw.batch_id}\n-${rw.variance:,.0f}", (pd.to_datetime(rw.payout_date), rw.payout_amount),
                     xytext=(8, 8), textcoords="offset points", fontsize=8.5, color=INK)
    nr = bv[bv.recon_status == "MATCHED_NO_REFERENCE"]
    ax2.scatter(pd.to_datetime(nr.payout_date), nr.payout_amount, s=70, facecolor="none", edgecolor=ORANGE,
                linewidth=2, label="Matched on amount (no reference)", zorder=3)
    ax2.legend(frameon=False, fontsize=8.5, loc="upper left", labelcolor=INK2)
    ax2.yaxis.grid(True, color=GRID); ax2.set_axisbelow(True)
    ax2.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"${v / 1000:.0f}K"))
    import matplotlib.dates as mdates
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))

    # ticket table
    ax3 = fig.add_axes([0.03, 0.04, 0.94, 0.34])
    ax3.axis("off")
    ax3.set_title("Incident tickets raised (one per root cause)", loc="left", fontsize=12,
                  fontweight="bold", color=INK)
    t = tickets.sort_values("amount_at_risk", ascending=False)
    cells = [[r.ticket_id, LABELS[r.exception_type], r.assigned_to, f"{r.exceptions_linked}",
              f"${r.amount_at_risk:,.0f}", r.pattern_found, r.requested_fix, r.priority] for r in t.itertuples()]
    tb = ax3.table(cellText=cells, colLabels=["Ticket", "Exception", "Owner", "Orders", "$ at risk",
                                              "Pattern found", "Requested fix", "Priority"],
                   colWidths=[0.06, 0.15, 0.1, 0.05, 0.07, 0.24, 0.27, 0.06], loc="upper left", cellLoc="left")
    tb.auto_set_font_size(False); tb.set_fontsize(9); tb.scale(1, 1.7)
    for (r, c), cell in tb.get_celld().items():
        cell.set_edgecolor("#dde3ea")
        if r == 0:
            cell.set_facecolor(NAVY); cell.get_text().set_color("white"); cell.get_text().set_weight("bold")
        else:
            cell.set_facecolor(SURF if r % 2 else "#f7f9fc")
    fig.savefig(IMG / "dashboard_exceptions_aging.png", facecolor=PAGE)
    plt.close(fig)


def main():
    recon = pd.read_csv(OUT / "order_recon.csv", parse_dates=["order_date"])
    exc = pd.read_csv(OUT / "exception_log.csv", parse_dates=["order_date"])
    batch = pd.read_csv(OUT / "batch_recon.csv")
    tickets = pd.read_csv(OUT / "incident_tickets.csv")
    tie = pd.read_csv(OUT / "tie_out.csv")
    export_model(recon, exc, batch, tickets)
    page1(recon, exc, batch, tie.amount.iloc[-1])
    page2(exc, batch, tickets)
    print("Power BI model + previews written")


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    main()
