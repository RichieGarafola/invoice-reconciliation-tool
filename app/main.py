"""
Invoice Reconciliation Tool
Match invoices to payments, classify status, surface discrepancies.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.data_loader import load_invoices, load_payments
from src.reconciler  import reconcile, filter_by_status, filter_by_client, STATUS_COLOR
from src.reporter    import (
    portfolio_summary, status_summary, client_summary,
    aging_summary, discrepancy_report,
)

st.set_page_config(
    page_title="Invoice Reconciliation Tool",
    page_icon="$",
    layout="wide",
)

NAVY  = "#1B2A4A"
BLUE  = "#2E5FA3"
FONT  = dict(family="Inter, Segoe UI, sans-serif", color="#333333")


# ── Sidebar ────────────────────────────────────────────────────────────────────
with st.sidebar:
    st.title("Invoice Reconciliation")
    st.caption("Federal contractor AR reconciliation · Prompt Payment Act tracking")
    st.markdown("---")

    use_sample = st.toggle("Use sample data", value=True)
    inv_file = pay_file = None
    if not use_sample:
        inv_file = st.file_uploader("Upload Invoices CSV", type=["csv"], key="inv")
        pay_file = st.file_uploader("Upload Payments CSV", type=["csv"], key="pay")

    st.markdown("---")
    st.subheader("Filters")


# ── Load & reconcile ────────────────────────────────────────────────────────────
@st.cache_data
def get_reconciled(inv_bytes=None, pay_bytes=None):
    import io
    inv = load_invoices(io.BytesIO(inv_bytes) if inv_bytes else None)
    pay = load_payments(io.BytesIO(pay_bytes) if pay_bytes else None)
    return reconcile(inv, pay), inv, pay


try:
    if use_sample:
        recon_df, inv_df, pay_df = get_reconciled()
    elif inv_file and pay_file:
        recon_df, inv_df, pay_df = get_reconciled(inv_file.read(), pay_file.read())
    else:
        st.info("Upload both CSVs or enable sample data to begin.")
        st.stop()
except ValueError as e:
    st.error(str(e))
    st.stop()

# Sidebar filters
all_clients  = sorted(recon_df["client"].unique())
all_statuses = sorted(recon_df["status"].unique())

with st.sidebar:
    sel_statuses = st.multiselect("Status", all_statuses, default=all_statuses)
    sel_clients  = st.multiselect("Client", all_clients)

filtered = filter_by_status(recon_df, sel_statuses)
filtered = filter_by_client(filtered, sel_clients)


# ── Header ─────────────────────────────────────────────────────────────────────
st.header("Invoice Reconciliation Tool")
st.caption(f"{len(inv_df)} invoices  |  {len(pay_df)} payment records  |  {len(recon_df)} matched")

st.markdown("---")

# ── Portfolio KPI tiles ────────────────────────────────────────────────────────
summ = portfolio_summary(recon_df)

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Total Invoiced",    f"${summ['total_invoiced']:,.0f}")
c2.metric("Total Collected",   f"${summ['total_collected']:,.0f}")
c3.metric("Outstanding",       f"${summ['total_outstanding']:,.0f}")
c4.metric("Collection Rate",   f"{summ['collection_rate']:.1%}")
c5.metric("Invoices",
          f"{summ['total_invoices']}",
          f"{summ['count_paid']} paid / {summ['count_unpaid']} unpaid")

st.markdown("---")

# ── Tabs ────────────────────────────────────────────────────────────────────────
tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "Reconciliation Table", "Discrepancies", "Aging Report", "Client Summary", "Charts"
])


# ── Tab 1: Full reconciliation table ───────────────────────────────────────────
with tab1:
    st.subheader(f"All Invoices ({len(filtered)})")

    display_cols = ["invoice_id", "client", "issue_date", "due_date", "amount",
                    "total_paid", "balance", "status", "days_outstanding",
                    "aging_bucket", "payment_count"]
    show = filtered[[c for c in display_cols if c in filtered.columns]].copy()
    show["issue_date"] = show["issue_date"].dt.strftime("%Y-%m-%d")
    show["due_date"]   = show["due_date"].dt.strftime("%Y-%m-%d")

    def color_status(val):
        c = STATUS_COLOR.get(val, "#CCCCCC")
        return f"color: {c}; font-weight: bold"

    styled = show.style.map(color_status, subset=["status"]).format({
        "amount":       "${:,.2f}",
        "total_paid":   "${:,.2f}",
        "balance":      "${:,.2f}",
    })
    st.dataframe(styled, use_container_width=True, height=450)

    csv = filtered.to_csv(index=False)
    st.download_button("Download Reconciliation (.csv)", csv,
                       "reconciliation.csv", "text/csv")


# ── Tab 2: Discrepancies ────────────────────────────────────────────────────────
with tab2:
    disc = discrepancy_report(filtered)
    st.subheader(f"Discrepancies Requiring Attention ({len(disc)})")
    if disc.empty:
        st.success("No discrepancies in the current filter selection.")
    else:
        disc_show = disc.copy()
        for col in ["due_date"]:
            if col in disc_show.columns and pd.api.types.is_datetime64_any_dtype(disc_show[col]):
                disc_show[col] = disc_show[col].dt.strftime("%Y-%m-%d")

        styled_disc = disc_show.style.map(color_status, subset=["status"]).format({
            "amount":           "${:,.2f}",
            "total_paid":       "${:,.2f}",
            "balance":          "${:,.2f}",
        })
        st.dataframe(styled_disc, use_container_width=True)

        st.download_button("Download Discrepancy Report (.csv)",
                           disc.to_csv(index=False),
                           "discrepancies.csv", "text/csv")


# ── Tab 3: Aging ────────────────────────────────────────────────────────────────
with tab3:
    st.subheader("Open Invoice Aging")
    aging = aging_summary(filtered)

    col_a, col_b = st.columns([1, 2])
    with col_a:
        st.dataframe(
            aging.style.format({"outstanding": "${:,.0f}", "invoices": "{:,}"}),
            use_container_width=True,
        )
    with col_b:
        fig_aging = px.bar(
            aging[aging["outstanding"] > 0],
            x="aging_bucket", y="outstanding",
            color="aging_bucket",
            color_discrete_sequence=["#2ECC71", "#F39C12", "#E67E22", "#E74C3C", "#922B21"],
            labels={"aging_bucket": "Bucket", "outstanding": "Outstanding ($)"},
            title="Outstanding Balance by Aging Bucket",
        )
        fig_aging.update_layout(
            showlegend=False, plot_bgcolor="white",
            yaxis=dict(tickformat="$,.0f", gridcolor="#EEEEEE"),
            xaxis=dict(showgrid=False),
            font=FONT, margin=dict(t=45, b=30, l=40, r=20),
        )
        st.plotly_chart(fig_aging, use_container_width=True)


# ── Tab 4: Client Summary ───────────────────────────────────────────────────────
with tab4:
    st.subheader("Receivables by Client")
    cli = client_summary(filtered)
    def color_outstanding(val):
        if not isinstance(val, (int, float)) or val <= 0:
            return ""
        max_val = cli["outstanding"].max() or 1
        intensity = int(255 - (val / max_val) * 180)
        return f"background-color: rgb(255, {intensity}, {intensity})"

    cli_styled = cli.style.format({
        "total_invoiced":  "${:,.0f}",
        "total_paid":      "${:,.0f}",
        "outstanding":     "${:,.0f}",
        "collection_rate": "{:.1%}",
    }).map(color_outstanding, subset=["outstanding"])
    st.dataframe(cli_styled, use_container_width=True)

    st.download_button("Download Client Summary (.csv)",
                       cli.to_csv(index=False),
                       "client_summary.csv", "text/csv")


# ── Tab 5: Charts ───────────────────────────────────────────────────────────────
with tab5:
    row1_l, row1_r = st.columns(2)

    with row1_l:
        # Status donut
        s_summ = status_summary(filtered)
        fig_donut = go.Figure(go.Pie(
            labels=s_summ["status"],
            values=s_summ["total_invoiced"],
            hole=0.55,
            marker=dict(colors=[STATUS_COLOR.get(s, "#CCCCCC") for s in s_summ["status"]]),
            textinfo="label+percent",
        ))
        fig_donut.update_layout(
            title="Invoice Value by Status",
            font=FONT,
            plot_bgcolor="white", paper_bgcolor="white",
            margin=dict(t=45, b=20, l=20, r=20),
            showlegend=False,
        )
        st.plotly_chart(fig_donut, use_container_width=True)

    with row1_r:
        # Top clients by outstanding
        top_cli = client_summary(filtered).head(10)
        fig_cli = px.bar(
            top_cli, x="outstanding", y="client",
            orientation="h",
            color="collection_rate",
            color_continuous_scale=["#E74C3C", "#F39C12", "#2ECC71"],
            range_color=[0, 1],
            labels={"outstanding": "Outstanding ($)", "client": "",
                    "collection_rate": "Collection Rate"},
            title="Top Clients by Outstanding Balance",
        )
        fig_cli.update_layout(
            plot_bgcolor="white",
            xaxis=dict(tickformat="$,.0f", gridcolor="#EEEEEE"),
            yaxis=dict(showgrid=False, autorange="reversed"),
            font=FONT, margin=dict(t=45, b=30, l=10, r=20),
        )
        st.plotly_chart(fig_cli, use_container_width=True)

    # Monthly invoiced vs collected trend
    trend = (
        filtered.assign(month=filtered["issue_date"].dt.to_period("M").astype(str))
        .groupby("month")
        .agg(invoiced=("amount", "sum"), collected=("total_paid", "sum"))
        .reset_index()
    )
    fig_trend = go.Figure()
    fig_trend.add_trace(go.Bar(
        x=trend["month"], y=trend["invoiced"],
        name="Invoiced", marker_color=BLUE, opacity=0.8,
    ))
    fig_trend.add_trace(go.Scatter(
        x=trend["month"], y=trend["collected"],
        name="Collected", mode="lines+markers",
        line=dict(color="#2ECC71", width=2), marker=dict(size=6),
    ))
    fig_trend.update_layout(
        title="Monthly Invoiced vs Collected",
        plot_bgcolor="white",
        yaxis=dict(tickformat="$,.0f", gridcolor="#EEEEEE"),
        xaxis=dict(showgrid=False),
        hovermode="x unified",
        font=FONT, margin=dict(t=45, b=30, l=40, r=20),
        legend=dict(orientation="h", y=-0.2),
    )
    st.plotly_chart(fig_trend, use_container_width=True)
