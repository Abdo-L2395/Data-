import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import psycopg2
from decimal import Decimal

# ============================================================
# E-COMMERCE ORDER & DELIVERY ANALYTICS DASHBOARD
# Reads from the cleaned public tables. No INSERT/UPDATE/DELETE.
# ============================================================

st.set_page_config(
    page_title="E-Commerce Analytics Dashboard",
    page_icon="🛒",
    layout="wide"
)

# Keep the same local connection settings used by the existing project.
DB_CONFIG = {
    "host": "localhost",
    "port": 5432,
    "database": "ecommerce_db",
    "user": "ecommerce_user",
    "password": "ecommerce123"
}

COLORS = {
    "blue": "#3977E8",
    "cyan": "#22B8C5",
    "teal": "#159A8C",
    "green": "#2EAD75",
    "orange": "#E9A23B",
    "red": "#D9534F",
    "purple": "#8871D9"
}

st.markdown("""
<style>
    .block-container {
        padding-top: 1.6rem;
        padding-bottom: 2rem;
    }

    [data-testid="stMetric"] {
        background: rgba(120, 140, 170, 0.08);
        border: 1px solid rgba(120, 140, 170, 0.18);
        padding: 14px 12px;
        border-radius: 12px;
        min-width: 0;
    }

    [data-testid="stMetricValue"] {
        font-size: clamp(1rem, 1.5vw, 1.65rem) !important;
        white-space: normal !important;
        overflow-wrap: anywhere !important;
        word-break: normal !important;
    }

    [data-testid="stMetricLabel"] {
        font-size: 0.85rem !important;
        white-space: normal !important;
    }

    div[data-testid="stTabs"] button {
        font-weight: 600;
    }
</style>
""", unsafe_allow_html=True)


def get_connection():
    return psycopg2.connect(**DB_CONFIG)


def fetch_df(query, params=None):
    """Run a read-only SELECT query and return its result as a DataFrame."""
    with get_connection() as connection:
        df = pd.read_sql_query(query, connection, params=params)

    for column in df.columns:
        if not df.empty and isinstance(df[column].iloc[0], Decimal):
            df[column] = df[column].astype(float)
    return df


def money(value):
    return f"R$ {float(value or 0):,.2f}"


def show_empty(message):
    st.info(message)


# --------------------------- Header ---------------------------

st.title("🛒 E-Commerce Order & Delivery Analytics")
st.markdown("### Business Intelligence Dashboard")
st.caption(
    "Sales performance • Product categories • Delivery performance • "
    "Customer behavior • Data quality"
)
st.divider()


# ----------------------- Database & filters --------------------

try:
    date_info = fetch_df("""
        SELECT
            MIN(order_purchase_timestamp)::date AS min_date,
            MAX(order_purchase_timestamp)::date AS max_date
        FROM public.orders
    """)
    states_df = fetch_df("""
        SELECT DISTINCT customer_state
        FROM public.customers
        ORDER BY customer_state
    """)
    statuses_df = fetch_df("""
        SELECT DISTINCT order_status
        FROM public.orders
        ORDER BY order_status
    """)
except Exception as error:
    st.error(f"Could not connect to the project database: {error}")
    st.stop()

min_date = date_info.loc[0, "min_date"]
max_date = date_info.loc[0, "max_date"]
if pd.isna(min_date) or pd.isna(max_date):
    st.error("The public.orders table does not contain purchase dates.")
    st.stop()

all_states = states_df["customer_state"].dropna().tolist()
all_statuses = statuses_df["order_status"].dropna().tolist()

st.sidebar.title("🔎 Dashboard Filters")
selected_dates = st.sidebar.date_input(
    "Purchase date range",
    value=(min_date, max_date),
    min_value=min_date,
    max_value=max_date
)

if not isinstance(selected_dates, (tuple, list)) or len(selected_dates) != 2:
    st.warning("Please select both a start date and an end date.")
    st.stop()

start_date, end_date = selected_dates
if start_date > end_date:
    st.warning("The start date must be earlier than or equal to the end date.")
    st.stop()

selected_states = st.sidebar.multiselect(
    "Customer state",
    options=all_states,
    default=all_states
)
selected_statuses = st.sidebar.multiselect(
    "Order status",
    options=all_statuses,
    default=all_statuses
)

if not selected_states or not selected_statuses:
    st.warning("Select at least one state and one order status.")
    st.stop()

st.sidebar.divider()
st.sidebar.caption("Source: Olist Brazilian E-Commerce Public Dataset")
st.sidebar.caption("Analysis tables: PostgreSQL public schema")
st.sidebar.caption("Dashboard mode: Read-only")


# Shared filtered order set. The upper date bound is exclusive of the next day,
# so all timestamps on the selected end date are included.
FILTER_CTE = """
WITH filtered_orders AS (
    SELECT
        o.order_id,
        o.customer_id,
        o.order_status,
        o.order_purchase_timestamp,
        o.order_approved_at,
        o.order_delivered_carrier_date,
        o.order_delivered_customer_date,
        o.order_estimated_delivery_date,
        c.customer_unique_id,
        c.customer_state
    FROM public.orders o
    JOIN public.customers c
      ON o.customer_id = c.customer_id
    WHERE o.order_purchase_timestamp >= %s
      AND o.order_purchase_timestamp < (%s::date + INTERVAL '1 day')
      AND c.customer_state = ANY(%s)
      AND o.order_status = ANY(%s)
)
"""

params = (start_date, end_date, selected_states, selected_statuses)


# -------------------------- KPI cards --------------------------

kpi_query = FILTER_CTE + """
, delivered_order_revenue AS (
    SELECT
        f.order_id,
        SUM(oi.price) AS order_revenue
    FROM filtered_orders f
    JOIN public.order_items oi ON oi.order_id = f.order_id
    WHERE f.order_status = 'delivered'
    GROUP BY f.order_id
),
delivery_base AS (
    SELECT *
    FROM filtered_orders
    WHERE order_status = 'delivered'
      AND order_delivered_customer_date IS NOT NULL
      AND order_estimated_delivery_date IS NOT NULL
)
SELECT
    (SELECT COUNT(*) FROM filtered_orders) AS total_orders,
    (SELECT COALESCE(SUM(order_revenue), 0) FROM delivered_order_revenue) AS delivered_revenue,
    (SELECT COALESCE(AVG(order_revenue), 0) FROM delivered_order_revenue) AS average_order_value,
    (SELECT COUNT(*) FROM delivered_order_revenue) AS delivered_orders_with_items,
    (SELECT COUNT(*) FROM delivery_base) AS deliveries_with_dates,
    (SELECT COUNT(*) FILTER (
        WHERE order_delivered_customer_date::date > order_estimated_delivery_date::date
     ) FROM delivery_base) AS late_deliveries,
    (SELECT COUNT(*) FILTER (
        WHERE order_delivered_customer_date::date <= order_estimated_delivery_date::date
     ) FROM delivery_base) AS on_time_or_early
"""
try:
    kpi = fetch_df(kpi_query, params).iloc[0]
except Exception as error:
    st.error(f"Could not calculate dashboard KPIs: {error}")
    st.stop()

late_rate = (
    100 * int(kpi["late_deliveries"]) / int(kpi["deliveries_with_dates"])
    if int(kpi["deliveries_with_dates"]) else 0
)

st.subheader("📊 Key Performance Indicators")

c1, c2, c3, c4, c5 = st.columns(
    [1, 1.8, 1.5, 1.2, 1.2],
    gap="small"
)

c1.metric(
    "Filtered Orders",
    f'{int(kpi["total_orders"]):,}'
)

c2.metric(
    "Delivered Item Revenue",
    money(kpi["delivered_revenue"])
)

c3.metric(
    "Average Order Value",
    money(kpi["average_order_value"])
)

c4.metric(
    "Late Delivery Rate",
    f"{late_rate:.2f}%"
)

c5.metric(
    "Delivered Orders",
    f'{int(kpi["delivered_orders_with_items"]):,}'
)

st.caption(
    "Revenue and average order value use delivered order-item price (oi.price) only; "
    "freight is not included. Delivery rate uses delivered orders with both actual "
    "and estimated delivery dates."
)

st.divider()


# ------------------------------- Tabs --------------------------

tab_sales, tab_delivery, tab_customers, tab_quality = st.tabs([
    "💰 Sales & Products",
    "🚚 Delivery",
    "👥 Customers",
    "🧹 Data Quality"
])


# ================================================================
# TAB 1: SALES & PRODUCTS
# ================================================================
with tab_sales:
    st.subheader("📈 Monthly Sales Revenue")
    monthly_query = FILTER_CTE + """
    SELECT
        DATE_TRUNC('month', f.order_purchase_timestamp)::date AS month,
        COUNT(DISTINCT f.order_id) AS delivered_orders,
        SUM(oi.price) AS revenue
    FROM filtered_orders f
    JOIN public.order_items oi ON oi.order_id = f.order_id
    WHERE f.order_status = 'delivered'
    GROUP BY 1
    ORDER BY 1
    """
    monthly = fetch_df(monthly_query, params)
    if not monthly.empty:
        monthly["month"] = pd.to_datetime(monthly["month"])
        fig = px.line(
            monthly, x="month", y="revenue", markers=True,
            title="Monthly Delivered Item Revenue",
            labels={"month": "Purchase month", "revenue": "Revenue (BRL)"}
        )
        fig.update_traces(line=dict(color=COLORS["blue"], width=3))
        fig.update_layout(hovermode="x unified")
        st.plotly_chart(fig, use_container_width=True)
    else:
        show_empty("No monthly sales data for the selected filters.")

    left, right = st.columns(2)

    with left:
        st.subheader("🏆 Top 10 Product Categories")
        category_query = FILTER_CTE + """
        SELECT
            COALESCE(ct.product_category_name_english,
                     p.product_category_name, 'Unknown') AS category,
            SUM(oi.price) AS revenue,
            COUNT(DISTINCT f.order_id) AS total_orders
        FROM filtered_orders f
        JOIN public.order_items oi ON oi.order_id = f.order_id
        JOIN public.products p ON p.product_id = oi.product_id
        LEFT JOIN public.category_translation ct
          ON ct.product_category_name = p.product_category_name
        WHERE f.order_status = 'delivered'
        GROUP BY 1
        ORDER BY revenue DESC
        LIMIT 10
        """
        categories = fetch_df(category_query, params)
        if not categories.empty:
            fig = px.bar(
                categories.sort_values("revenue"),
                x="revenue", y="category", orientation="h",
                title="Top Categories by Revenue",
                labels={"revenue": "Revenue (BRL)", "category": "Category"},
                hover_data=["total_orders"],
                color_discrete_sequence=[COLORS["teal"]]
            )
            st.plotly_chart(fig, use_container_width=True)
        else:
            show_empty("No category data for the selected filters.")

    with right:
        st.subheader("🌎 Revenue by Customer State")
        state_query = FILTER_CTE + """
        SELECT
            f.customer_state,
            COUNT(DISTINCT f.order_id) AS total_orders,
            SUM(oi.price) AS revenue
        FROM filtered_orders f
        JOIN public.order_items oi ON oi.order_id = f.order_id
        WHERE f.order_status = 'delivered'
        GROUP BY f.customer_state
        ORDER BY revenue DESC
        """
        state_sales = fetch_df(state_query, params)
        if not state_sales.empty:
            fig = px.bar(
                state_sales, x="customer_state", y="revenue",
                title="Delivered Item Revenue by State",
                labels={"customer_state": "State", "revenue": "Revenue (BRL)"},
                hover_data=["total_orders"],
                color_discrete_sequence=[COLORS["blue"]]
            )
            st.plotly_chart(fig, use_container_width=True)
        else:
            show_empty("No state sales data for the selected filters.")

    st.subheader("💳 Average Order Value by State")
    aov_query = FILTER_CTE + """
    , order_revenue AS (
        SELECT f.order_id, f.customer_state, SUM(oi.price) AS revenue
        FROM filtered_orders f
        JOIN public.order_items oi ON oi.order_id = f.order_id
        WHERE f.order_status = 'delivered'
        GROUP BY f.order_id, f.customer_state
    )
    SELECT
        customer_state,
        COUNT(*) AS total_orders,
        SUM(revenue) AS total_revenue,
        AVG(revenue) AS average_order_value
    FROM order_revenue
    GROUP BY customer_state
    ORDER BY average_order_value DESC
    """
    aov = fetch_df(aov_query, params)
    if not aov.empty:
        fig = px.bar(
            aov, x="customer_state", y="average_order_value",
            title="Average Delivered Order Value by State",
            labels={"customer_state": "State", "average_order_value": "AOV (BRL)"},
            hover_data=["total_orders", "total_revenue"],
            color_discrete_sequence=[COLORS["purple"]]
        )
        st.plotly_chart(fig, use_container_width=True)
    else:
        show_empty("No average-order-value data for the selected filters.")


# ================================================================
# TAB 2: DELIVERY
# ================================================================
with tab_delivery:
    st.subheader("🚚 Delivery Outcome")
    delivery_query = FILTER_CTE + """
    SELECT
        COUNT(*) FILTER (
            WHERE order_delivered_customer_date::date > order_estimated_delivery_date::date
        ) AS late_deliveries,
        COUNT(*) FILTER (
            WHERE order_delivered_customer_date::date <= order_estimated_delivery_date::date
        ) AS on_time_or_early,
        AVG(EXTRACT(EPOCH FROM (
            order_delivered_customer_date - order_purchase_timestamp
        )) / 86400.0) AS average_delivery_days,
        AVG(EXTRACT(EPOCH FROM (
            order_delivered_customer_date - order_estimated_delivery_date
        )) / 86400.0) FILTER (
            WHERE order_delivered_customer_date::date > order_estimated_delivery_date::date
        ) AS average_late_days
    FROM filtered_orders
    WHERE order_status = 'delivered'
      AND order_delivered_customer_date IS NOT NULL
      AND order_estimated_delivery_date IS NOT NULL
    """
    delivery = fetch_df(delivery_query, params).iloc[0]
    d1, d2, d3, d4 = st.columns(4)
    d1.metric("Analyzed Deliveries", f"{int(delivery['late_deliveries'] or 0) + int(delivery['on_time_or_early'] or 0):,}")
    d2.metric("On Time / Early", f"{int(delivery['on_time_or_early'] or 0):,}")
    d3.metric("Late Deliveries", f"{int(delivery['late_deliveries'] or 0):,}")
    d4.metric("Average Delivery Time", f"{float(delivery['average_delivery_days'] or 0):.2f} days")

    delivery_chart = pd.DataFrame({
        "Delivery result": ["On time / Early", "Late"],
        "Orders": [
            int(delivery["on_time_or_early"] or 0),
            int(delivery["late_deliveries"] or 0)
        ]
    })
    if delivery_chart["Orders"].sum():
        fig = px.pie(
            delivery_chart, names="Delivery result", values="Orders",
            hole=.5, title="On-Time vs Late Deliveries",
            color="Delivery result",
            color_discrete_map={
                "On time / Early": COLORS["green"],
                "Late": COLORS["red"]
            }
        )
        st.plotly_chart(fig, use_container_width=True)
    else:
        show_empty("No completed deliveries with both date fields in this selection.")

    if delivery["average_late_days"] is not None:
        st.caption(f"Average delay among late orders: {float(delivery['average_late_days']):.2f} days.")

    st.divider()
    left, right = st.columns(2)

    with left:
        st.subheader("📍 Delay Rate by State")
        delay_state_query = FILTER_CTE + """
        , delivery_rows AS (
            SELECT customer_state,
                   (order_delivered_customer_date::date >
                    order_estimated_delivery_date::date) AS is_late
            FROM filtered_orders
            WHERE order_status = 'delivered'
              AND order_delivered_customer_date IS NOT NULL
              AND order_estimated_delivery_date IS NOT NULL
        )
        SELECT
            customer_state,
            COUNT(*) AS analyzed_deliveries,
            COUNT(*) FILTER (WHERE is_late) AS late_deliveries,
            100.0 * COUNT(*) FILTER (WHERE is_late) / NULLIF(COUNT(*), 0) AS late_rate
        FROM delivery_rows
        GROUP BY customer_state
        ORDER BY late_rate DESC
        """
        delay_state = fetch_df(delay_state_query, params)
        if not delay_state.empty:
            fig = px.bar(
                delay_state.sort_values("late_rate"),
                x="late_rate", y="customer_state", orientation="h",
                title="Late Delivery Rate by State",
                labels={"late_rate": "Late deliveries (%)", "customer_state": "State"},
                hover_data=["analyzed_deliveries", "late_deliveries"],
                color_discrete_sequence=[COLORS["orange"]]
            )
            st.plotly_chart(fig, use_container_width=True)
        else:
            show_empty("No state-level delivery data for this selection.")

    with right:
        st.subheader("📦 Delay Rate by Order Size")
        order_size_query = FILTER_CTE + """
        , order_sizes AS (
            SELECT
                f.order_id,
                f.order_delivered_customer_date,
                f.order_estimated_delivery_date,
                COUNT(oi.order_item_id) AS item_count
            FROM filtered_orders f
            JOIN public.order_items oi ON oi.order_id = f.order_id
            WHERE f.order_status = 'delivered'
              AND f.order_delivered_customer_date IS NOT NULL
              AND f.order_estimated_delivery_date IS NOT NULL
            GROUP BY f.order_id, f.order_delivered_customer_date,
                     f.order_estimated_delivery_date
        ),
        grouped AS (
            SELECT
                CASE
                    WHEN item_count = 1 THEN '1 item'
                    WHEN item_count BETWEEN 2 AND 3 THEN '2–3 items'
                    WHEN item_count BETWEEN 4 AND 6 THEN '4–6 items'
                    ELSE '7+ items'
                END AS order_size,
                CASE WHEN order_delivered_customer_date::date >
                               order_estimated_delivery_date::date
                     THEN 1 ELSE 0 END AS is_late
            FROM order_sizes
        )
        SELECT
            order_size,
            COUNT(*) AS analyzed_orders,
            100.0 * SUM(is_late) / NULLIF(COUNT(*), 0) AS late_rate
        FROM grouped
        GROUP BY order_size
        ORDER BY MIN(CASE order_size
            WHEN '1 item' THEN 1 WHEN '2–3 items' THEN 2
            WHEN '4–6 items' THEN 3 ELSE 4 END)
        """
        order_size = fetch_df(order_size_query, params)
        if not order_size.empty:
            fig = px.bar(
                order_size, x="order_size", y="late_rate",
                title="Late Delivery Rate by Number of Items",
                labels={"order_size": "Items per order", "late_rate": "Late rate (%)"},
                hover_data=["analyzed_orders"],
                color_discrete_sequence=[COLORS["purple"]]
            )
            st.plotly_chart(fig, use_container_width=True)
        else:
            show_empty("No order-size delivery data for this selection.")

    st.subheader("⏱️ Average Delivery Stages")
    stages_query = FILTER_CTE + """
    SELECT
        AVG(EXTRACT(EPOCH FROM (order_approved_at - order_purchase_timestamp))/86400.0)
            FILTER (WHERE order_approved_at IS NOT NULL) AS purchase_to_approval,
        AVG(EXTRACT(EPOCH FROM (order_delivered_carrier_date - order_approved_at))/86400.0)
            FILTER (WHERE order_approved_at IS NOT NULL AND order_delivered_carrier_date IS NOT NULL)
            AS approval_to_carrier,
        AVG(EXTRACT(EPOCH FROM (order_delivered_customer_date - order_delivered_carrier_date))/86400.0)
            FILTER (WHERE order_delivered_carrier_date IS NOT NULL AND order_delivered_customer_date IS NOT NULL)
            AS carrier_to_customer
    FROM filtered_orders
    WHERE order_status = 'delivered'
    """
    stages = fetch_df(stages_query, params).iloc[0]
    stage_df = pd.DataFrame({
        "Delivery stage": [
            "Purchase → Approval",
            "Approval → Carrier",
            "Carrier → Customer"
        ],
        "Average days": [
            stages["purchase_to_approval"],
            stages["approval_to_carrier"],
            stages["carrier_to_customer"]
        ]
    }).dropna()
    if not stage_df.empty:
        fig = px.bar(
            stage_df, x="Delivery stage", y="Average days",
            title="Average Time Spent in Each Delivery Stage",
            labels={"Average days": "Average days"},
            color_discrete_sequence=[COLORS["cyan"]]
        )
        st.plotly_chart(fig, use_container_width=True)
    else:
        show_empty("Not enough lifecycle timestamps to calculate delivery stages.")

    st.subheader("📅 Actual vs Estimated Delivery")
    actual_estimated_query = FILTER_CTE + """
    SELECT
        DATE_TRUNC('month', order_purchase_timestamp)::date AS month,
        AVG(EXTRACT(EPOCH FROM (
            order_delivered_customer_date - order_purchase_timestamp
        )) / 86400.0) AS actual_days,
        AVG(EXTRACT(EPOCH FROM (
            order_estimated_delivery_date - order_purchase_timestamp
        )) / 86400.0) AS estimated_days
    FROM filtered_orders
    WHERE order_status = 'delivered'
      AND order_delivered_customer_date IS NOT NULL
      AND order_estimated_delivery_date IS NOT NULL
    GROUP BY 1
    ORDER BY 1
    """
    actual_estimated = fetch_df(actual_estimated_query, params)
    if not actual_estimated.empty:
        actual_estimated["month"] = pd.to_datetime(actual_estimated["month"])
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=actual_estimated["month"], y=actual_estimated["actual_days"],
            mode="lines+markers", name="Actual delivery days",
            line=dict(color=COLORS["blue"], width=3)
        ))
        fig.add_trace(go.Scatter(
            x=actual_estimated["month"], y=actual_estimated["estimated_days"],
            mode="lines+markers", name="Estimated delivery days",
            line=dict(color=COLORS["orange"], width=3)
        ))
        fig.update_layout(
            title="Monthly Average: Actual vs Estimated Delivery Time",
            xaxis_title="Purchase month", yaxis_title="Days",
            hovermode="x unified"
        )
        st.plotly_chart(fig, use_container_width=True)
    else:
        show_empty("No actual-versus-estimated delivery data for this selection.")


# ================================================================
# TAB 3: CUSTOMER BEHAVIOR
# ================================================================
with tab_customers:
    st.subheader("👥 One-Time vs Repeat Customers")
    repeat_query = FILTER_CTE + """
    , customer_orders AS (
        SELECT customer_unique_id, COUNT(DISTINCT order_id) AS order_count
        FROM filtered_orders
        WHERE order_status = 'delivered'
        GROUP BY customer_unique_id
    )
    SELECT
        COUNT(*) FILTER (WHERE order_count = 1) AS one_time_customers,
        COUNT(*) FILTER (WHERE order_count > 1) AS repeat_customers,
        COUNT(*) AS total_customers,
        100.0 * COUNT(*) FILTER (WHERE order_count > 1) /
            NULLIF(COUNT(*), 0) AS repeat_percentage
    FROM customer_orders
    """
    repeat = fetch_df(repeat_query, params).iloc[0]
    r1, r2, r3 = st.columns(3)
    r1.metric("Delivered Customers", f'{int(repeat["total_customers"] or 0):,}')
    r2.metric("Repeat Customers", f'{int(repeat["repeat_customers"] or 0):,}')
    r3.metric("Repeat Customer Rate", f'{float(repeat["repeat_percentage"] or 0):.2f}%')

    repeat_chart = pd.DataFrame({
        "Customer type": ["One-time", "Repeat"],
        "Customers": [
            int(repeat["one_time_customers"] or 0),
            int(repeat["repeat_customers"] or 0)
        ]
    })
    if repeat_chart["Customers"].sum():
        fig = px.pie(
            repeat_chart, names="Customer type", values="Customers",
            hole=.5, title="Customer Purchase Type",
            color_discrete_sequence=[COLORS["blue"], COLORS["cyan"]]
        )
        st.plotly_chart(fig, use_container_width=True)
    else:
        show_empty("No delivered-customer data for this selection.")

    st.divider()
    left, right = st.columns(2)

    with left:
        st.subheader("🔁 Order Frequency")
        frequency_query = FILTER_CTE + """
        , customer_orders AS (
            SELECT customer_unique_id, COUNT(DISTINCT order_id) AS order_count
            FROM filtered_orders
            WHERE order_status = 'delivered'
            GROUP BY customer_unique_id
        )
        SELECT
            CASE
                WHEN order_count = 1 THEN '1 order'
                WHEN order_count = 2 THEN '2 orders'
                WHEN order_count = 3 THEN '3 orders'
                ELSE '4+ orders'
            END AS frequency,
            COUNT(*) AS customers
        FROM customer_orders
        GROUP BY frequency
        ORDER BY MIN(CASE
            WHEN order_count = 1 THEN 1
            WHEN order_count = 2 THEN 2
            WHEN order_count = 3 THEN 3 ELSE 4 END)
        """
        frequency = fetch_df(frequency_query, params)
        if not frequency.empty:
            fig = px.bar(
                frequency, x="frequency", y="customers",
                title="Customers by Number of Delivered Orders",
                labels={"frequency": "Purchase frequency", "customers": "Customers"},
                color_discrete_sequence=[COLORS["teal"]]
            )
            st.plotly_chart(fig, use_container_width=True)
        else:
            show_empty("No customer frequency data for this selection.")

    with right:
        st.subheader("💰 Spending: One-Time vs Repeat")
        spending_query = FILTER_CTE + """
        , customer_spending AS (
            SELECT
                f.customer_unique_id,
                COUNT(DISTINCT f.order_id) AS order_count,
                SUM(oi.price) AS total_spending
            FROM filtered_orders f
            JOIN public.order_items oi ON oi.order_id = f.order_id
            WHERE f.order_status = 'delivered'
            GROUP BY f.customer_unique_id
        )
        SELECT
            CASE WHEN order_count > 1 THEN 'Repeat customers'
                 ELSE 'One-time customers' END AS customer_type,
            AVG(total_spending) AS average_spending,
            SUM(total_spending) AS total_spending
        FROM customer_spending
        GROUP BY customer_type
        """
        spending = fetch_df(spending_query, params)
        if not spending.empty:
            fig = px.bar(
                spending, x="customer_type", y="average_spending",
                title="Average Delivered Spending per Customer",
                labels={"customer_type": "Customer type", "average_spending": "Average spend (BRL)"},
                color_discrete_sequence=[COLORS["purple"]]
            )
            st.plotly_chart(fig, use_container_width=True)
        else:
            show_empty("No customer spending data for this selection.")

    st.subheader("⭐ Top 10 Customers by Delivered Spending")
    top_customers_query = FILTER_CTE + """
    SELECT
        f.customer_unique_id,
        COUNT(DISTINCT f.order_id) AS total_orders,
        SUM(oi.price) AS total_spending
    FROM filtered_orders f
    JOIN public.order_items oi ON oi.order_id = f.order_id
    WHERE f.order_status = 'delivered'
    GROUP BY f.customer_unique_id
    ORDER BY total_spending DESC
    LIMIT 10
    """
    top_customers = fetch_df(top_customers_query, params)
    if not top_customers.empty:
        top_customers["customer_label"] = top_customers["customer_unique_id"].astype(str).str[:12]
        fig = px.bar(
            top_customers.sort_values("total_spending"),
            x="total_spending", y="customer_label", orientation="h",
            title="Top 10 Customers by Delivered Item Spending",
            labels={"total_spending": "Spending (BRL)", "customer_label": "Customer ID"},
            hover_data=["total_orders"],
            color_discrete_sequence=[COLORS["blue"]]
        )
        st.plotly_chart(fig, use_container_width=True)
        st.dataframe(
            top_customers[["customer_unique_id", "total_orders", "total_spending"]],
            use_container_width=True,
            hide_index=True
        )
    else:
        show_empty("No top-customer data for this selection.")


# ================================================================
# TAB 4: DATA QUALITY & CLEANING SUMMARY
# ================================================================
with tab_quality:
    st.subheader("🧹 Data Preparation: Raw vs Clean")
    st.write(
        "The original Raw layer was preserved. Cleaning produced a separate set "
        "of validated records in the public analysis tables."
    )

    clean_counts_query = """
    SELECT 'customers' AS table_name, COUNT(*) AS row_count FROM public.customers
    UNION ALL SELECT 'orders', COUNT(*) FROM public.orders
    UNION ALL SELECT 'order_items', COUNT(*) FROM public.order_items
    UNION ALL SELECT 'products', COUNT(*) FROM public.products
    UNION ALL SELECT 'category_translation', COUNT(*) FROM public.category_translation
    """
    clean_counts = fetch_df(clean_counts_query)

    expected = {
        "customers": 99441,
        "orders": 98059,
        "order_items": 109448,
        "products": 32336,
        "category_translation": 71
    }
    raw_expected = {
        "customers": 99441,
        "orders": 99441,
        "order_items": 112650,
        "products": 32951,
        "category_translation": 71
    }
    quality_rows = []
    for _, row in clean_counts.iterrows():
        name = row["table_name"]
        clean_n = int(row["row_count"])
        raw_n = raw_expected.get(name)
        quality_rows.append({
            "Table": name,
            "Raw rows (recorded)": raw_n,
            "Clean rows (current DB)": clean_n,
            "Removed": (raw_n - clean_n) if raw_n is not None else None,
            "Matches recorded clean count": clean_n == expected.get(name)
        })
    quality_df = pd.DataFrame(quality_rows)
    st.dataframe(quality_df, use_container_width=True, hide_index=True)

    total_raw = sum(raw_expected.values())
    total_clean = int(clean_counts["row_count"].sum())
    removed = total_raw - total_clean
    q1, q2, q3 = st.columns(3)
    q1.metric("Raw rows (before cleaning)", f"{total_raw:,}")
    q2.metric("Clean rows (current database)", f"{total_clean:,}")
    q3.metric("Rows removed", f"{removed:,}", delta=f"{(removed/total_raw*100):.2f}% of raw rows", delta_color="off")

    st.subheader("Cleaning decisions")
    cleaning_details = pd.DataFrame([
        ["Orders", "1,382 orders with contradictory timestamps removed"],
        ["Related order items", "Items linked to removed orders/products were removed"],
        ["Products", "615 products with missing/invalid required metadata or zero weight removed"],
        ["Lifecycle timestamps", "Legitimate NULL timestamps were retained"],
        ["Freight", "Zero freight values were retained as potentially valid"],
        ["Categories", "13 untranslated category values were retained"],
    ], columns=["Area", "Decision"])
    st.dataframe(cleaning_details, use_container_width=True, hide_index=True)

    st.subheader("Validation results")
    validation_items = pd.DataFrame([
        ["Primary keys", "No NULL or duplicate primary keys"],
        ["Foreign keys", "0 orphan rows in the checked relationships"],
        ["Order chronology", "0 remaining chronology contradictions"],
        ["Prices", "No invalid order-item prices in the validated clean data"],
        ["Freight", "No negative freight values"],
        ["Product weights", "No negative or zero weights in the cleaned products"],
    ], columns=["Check", "Recorded result"])
    st.dataframe(validation_items, use_container_width=True, hide_index=True)

    st.info(
        "The raw/clean figures above are the recorded project baseline. "
        "The clean counts are read live from PostgreSQL. If the live counts differ "
        "from the recorded baseline, investigate before presenting the figures."
    )


# ------------------------------- Footer -------------------------

st.divider()
st.caption(
    "E-Commerce Order & Delivery Analytics | "
    "PostgreSQL • Python • Streamlit • Plotly | Read-only dashboard"
)
