
from pathlib import Path

import pandas as pd
import psycopg2
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker


# =========================================================
# 1. CONFIGURATION
# =========================================================

DB_CONFIG = {
    "host": "localhost",
    "port": 5432,
    "database": "ecommerce_db",
    "user": "ecommerce_user",
    "password": "ecommerce123"
}

BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = BASE_DIR / "dashboard" / "analytics"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

plt.style.use("seaborn-v0_8-whitegrid")

COLORS = {
    "blue": "#2563EB",
    "green": "#16A34A",
    "red": "#DC2626",
    "orange": "#EA580C",
    "purple": "#7C3AED",
    "teal": "#0D9488",
    "gray": "#64748B"
}


# =========================================================
# 2. DATABASE AND CHART HELPERS
# =========================================================

def get_connection():
    return psycopg2.connect(**DB_CONFIG)


def read_data(query):
    with get_connection() as connection:
        return pd.read_sql_query(query, connection)


def save_chart(filename):
    plt.tight_layout()
    output_path = OUTPUT_DIR / filename
    plt.savefig(output_path, dpi=300, bbox_inches="tight")
    plt.close()
    print(f"Saved: {output_path}")


def format_currency(axis):
    axis.xaxis.set_major_formatter(
        mticker.StrMethodFormatter("{x:,.0f}")
    )


def print_result(title, df):
    print(f"\n{'=' * 60}")
    print(title)
    print("=" * 60)
    print(df.to_string(index=False))


# =========================================================
# 3. SALES ANALYSIS
# =========================================================

def sales_performance():
    query = """
        SELECT
            COUNT(DISTINCT o.order_id) AS delivered_orders,
            ROUND(SUM(oi.price)::numeric, 2) AS total_revenue,
            ROUND(
                SUM(oi.price)::numeric /
                NULLIF(COUNT(DISTINCT o.order_id), 0),
                2
            ) AS average_order_value
        FROM orders o
        JOIN order_items oi ON o.order_id = oi.order_id
        WHERE o.order_status = 'delivered';
    """

    df = read_data(query)
    print_result("Sales Performance KPIs", df)

    values = [
        df["delivered_orders"].iloc[0],
        df["total_revenue"].iloc[0],
        df["average_order_value"].iloc[0]
    ]

    labels = [
        "Delivered Orders",
        "Total Revenue (BRL)",
        "Average Order Value (BRL)"
    ]

    fig, axes = plt.subplots(1, 3, figsize=(15, 5))

    for ax, label, value in zip(axes, labels, values):
        ax.axis("off")
        ax.text(
            0.5, 0.62, f"{value:,.2f}",
            ha="center", va="center",
            fontsize=22, fontweight="bold",
            color=COLORS["blue"]
        )
        ax.text(
            0.5, 0.35, label,
            ha="center", va="center",
            fontsize=11
        )

    fig.suptitle("E-Commerce Sales Performance", fontsize=17,
                 fontweight="bold")
    save_chart("01_sales_kpis.png")


def monthly_sales():
    query = """
        SELECT
            DATE_TRUNC('month', o.order_purchase_timestamp) AS sales_month,
            COUNT(DISTINCT o.order_id) AS total_orders,
            ROUND(SUM(oi.price)::numeric, 2) AS monthly_revenue
        FROM orders o
        JOIN order_items oi ON o.order_id = oi.order_id
        WHERE o.order_status = 'delivered'
        GROUP BY 1
        ORDER BY 1;
    """

    df = read_data(query)
    print_result("Monthly Sales", df)

    df["sales_month"] = pd.to_datetime(df["sales_month"])

    plt.figure(figsize=(13, 6))
    plt.plot(
        df["sales_month"], df["monthly_revenue"],
        marker="o", linewidth=2.5, color=COLORS["blue"]
    )
    plt.title("Monthly Sales Revenue", fontsize=16, fontweight="bold")
    plt.xlabel("Month")
    plt.ylabel("Revenue (BRL)")
    plt.xticks(rotation=45)
    plt.grid(alpha=0.3)
    save_chart("02_monthly_revenue.png")


def top_categories_by_revenue():
    query = """
        SELECT
            COALESCE(
                ct.product_category_name_english,
                p.product_category_name
            ) AS category,
            ROUND(SUM(oi.price)::numeric, 2) AS total_revenue
        FROM orders o
        JOIN order_items oi ON o.order_id = oi.order_id
        JOIN products p ON oi.product_id = p.product_id
        LEFT JOIN category_translation ct
            ON p.product_category_name = ct.product_category_name
        WHERE o.order_status = 'delivered'
        GROUP BY 1
        ORDER BY total_revenue DESC
        LIMIT 10;
    """

    df = read_data(query)
    print_result("Top 10 Categories by Revenue", df)

    plt.figure(figsize=(12, 7))
    plt.barh(
        df["category"], df["total_revenue"],
        color=COLORS["blue"]
    )
    plt.gca().invert_yaxis()
    plt.title("Top 10 Product Categories by Revenue",
              fontsize=16, fontweight="bold")
    plt.xlabel("Revenue (BRL)")
    format_currency(plt.gca())
    save_chart("03_top_categories.png")


def geographical_sales():
    query = """
        SELECT
            c.customer_state AS state,
            COUNT(DISTINCT o.order_id) AS total_orders,
            ROUND(SUM(oi.price)::numeric, 2) AS total_revenue
        FROM orders o
        JOIN customers c ON o.customer_id = c.customer_id
        JOIN order_items oi ON o.order_id = oi.order_id
        WHERE o.order_status = 'delivered'
        GROUP BY c.customer_state
        ORDER BY total_revenue DESC
        LIMIT 10;
    """

    df = read_data(query)
    print_result("Revenue by State", df)

    plt.figure(figsize=(11, 7))
    plt.barh(
        df["state"], df["total_revenue"],
        color=COLORS["purple"]
    )
    plt.gca().invert_yaxis()
    plt.title("Top 10 States by Revenue",
              fontsize=16, fontweight="bold")
    plt.xlabel("Revenue (BRL)")
    format_currency(plt.gca())
    save_chart("04_revenue_by_state.png")


# =========================================================
# 4. DELIVERY ANALYSIS
# =========================================================

def delivery_performance():
    query = """
        SELECT
            COUNT(*) AS analyzed_deliveries,
            ROUND(
                AVG(EXTRACT(EPOCH FROM (
                    order_delivered_customer_date -
                    order_purchase_timestamp
                )) / 86400)::numeric, 2
            ) AS avg_delivery_days,
            COUNT(*) FILTER (
                WHERE order_delivered_customer_date::date >
                      order_estimated_delivery_date::date
            ) AS late_deliveries,
            COUNT(*) FILTER (
                WHERE order_delivered_customer_date::date <=
                      order_estimated_delivery_date::date
            ) AS on_time_or_early
        FROM orders
        WHERE order_status = 'delivered'
          AND order_delivered_customer_date IS NOT NULL
          AND order_estimated_delivery_date IS NOT NULL;
    """

    df = read_data(query)
    print_result("Delivery Performance", df)

    labels = ["Late Deliveries", "On Time / Early"]
    values = [
        df["late_deliveries"].iloc[0],
        df["on_time_or_early"].iloc[0]
    ]

    plt.figure(figsize=(8, 6))
    bars = plt.bar(
        labels, values,
        color=[COLORS["red"], COLORS["green"]]
    )

    plt.bar_label(bars, fmt="%,d", padding=4)
    plt.title("On-Time vs Late Deliveries",
              fontsize=16, fontweight="bold")
    plt.ylabel("Number of Orders")
    save_chart("05_delivery_performance.png")


def delay_rate_by_state():
    query = """
        SELECT
            c.customer_state AS state,
            COUNT(*) AS analyzed_deliveries,
            COUNT(*) FILTER (
                WHERE o.order_delivered_customer_date::date >
                      o.order_estimated_delivery_date::date
            ) AS late_deliveries,
            ROUND(
                100.0 * COUNT(*) FILTER (
                    WHERE o.order_delivered_customer_date::date >
                          o.order_estimated_delivery_date::date
                ) / NULLIF(COUNT(*), 0),
                2
            ) AS delay_percentage
        FROM orders o
        JOIN customers c ON o.customer_id = c.customer_id
        WHERE o.order_status = 'delivered'
          AND o.order_delivered_customer_date IS NOT NULL
          AND o.order_estimated_delivery_date IS NOT NULL
        GROUP BY c.customer_state
        ORDER BY delay_percentage DESC
        LIMIT 10;
    """

    df = read_data(query)
    print_result("Delay Rate by State", df)

    plt.figure(figsize=(11, 7))
    plt.barh(
        df["state"], df["delay_percentage"],
        color=COLORS["red"]
    )
    plt.gca().invert_yaxis()
    plt.title("Top 10 States by Delivery Delay Rate",
              fontsize=16, fontweight="bold")
    plt.xlabel("Late Deliveries (%)")
    save_chart("06_delay_rate_by_state.png")


def delivery_stages_duration():
    query = """
        SELECT
            ROUND(AVG(EXTRACT(EPOCH FROM (
                order_approved_at - order_purchase_timestamp
            )) / 86400)::numeric, 2) AS purchase_to_approval_days,

            ROUND(AVG(EXTRACT(EPOCH FROM (
                order_delivered_carrier_date - order_approved_at
            )) / 86400)::numeric, 2) AS approval_to_carrier_days,

            ROUND(AVG(EXTRACT(EPOCH FROM (
                order_delivered_customer_date - order_delivered_carrier_date
            )) / 86400)::numeric, 2) AS carrier_to_customer_days
        FROM orders
        WHERE order_status = 'delivered';
    """

    df = read_data(query)
    print_result("Delivery Stages Duration", df)

    labels = [
        "Purchase to Approval",
        "Approval to Carrier",
        "Carrier to Customer"
    ]

    values = [
        df["purchase_to_approval_days"].iloc[0],
        df["approval_to_carrier_days"].iloc[0],
        df["carrier_to_customer_days"].iloc[0]
    ]

    plt.figure(figsize=(10, 6))
    bars = plt.bar(
        labels, values,
        color=[COLORS["blue"], COLORS["orange"], COLORS["teal"]]
    )
    plt.bar_label(bars, fmt="%.2f days", padding=4)
    plt.title("Average Duration of Delivery Stages",
              fontsize=16, fontweight="bold")
    plt.ylabel("Average Days")
    plt.xticks(rotation=10)
    save_chart("07_delivery_stages.png")


def actual_vs_estimated_delivery():
    query = """
        SELECT
            ROUND(AVG(EXTRACT(EPOCH FROM (
                order_delivered_customer_date - order_purchase_timestamp
            )) / 86400)::numeric, 2) AS actual_delivery_days,

            ROUND(AVG(EXTRACT(EPOCH FROM (
                order_estimated_delivery_date - order_purchase_timestamp
            )) / 86400)::numeric, 2) AS estimated_delivery_days
        FROM orders
        WHERE order_status = 'delivered'
          AND order_delivered_customer_date IS NOT NULL
          AND order_estimated_delivery_date IS NOT NULL;
    """

    df = read_data(query)
    print_result("Actual vs Estimated Delivery", df)

    labels = ["Actual Delivery", "Estimated Delivery"]
    values = [
        df["actual_delivery_days"].iloc[0],
        df["estimated_delivery_days"].iloc[0]
    ]

    plt.figure(figsize=(8, 6))
    bars = plt.bar(
        labels, values,
        color=[COLORS["blue"], COLORS["orange"]]
    )
    plt.bar_label(bars, fmt="%.2f days", padding=4)
    plt.title("Actual vs Estimated Delivery Time",
              fontsize=16, fontweight="bold")
    plt.ylabel("Average Days")
    save_chart("08_actual_vs_estimated.png")


def delay_rate_by_order_size():
    query = """
        WITH order_sizes AS (
            SELECT
                o.order_id,
                COUNT(oi.order_item_id) AS item_count,
                o.order_delivered_customer_date,
                o.order_estimated_delivery_date
            FROM orders o
            JOIN order_items oi ON o.order_id = oi.order_id
            WHERE o.order_status = 'delivered'
              AND o.order_delivered_customer_date IS NOT NULL
              AND o.order_estimated_delivery_date IS NOT NULL
            GROUP BY
                o.order_id,
                o.order_delivered_customer_date,
                o.order_estimated_delivery_date
        )
        SELECT
            CASE
                WHEN item_count = 1 THEN '1 item'
                WHEN item_count BETWEEN 2 AND 3 THEN '2-3 items'
                WHEN item_count BETWEEN 4 AND 5 THEN '4-5 items'
                ELSE '6+ items'
            END AS order_size,
            COUNT(*) AS total_orders,
            ROUND(
                100.0 * COUNT(*) FILTER (
                    WHERE order_delivered_customer_date::date >
                          order_estimated_delivery_date::date
                ) / NULLIF(COUNT(*), 0),
                2
            ) AS delay_percentage
        FROM order_sizes
        GROUP BY 1
        ORDER BY
            CASE order_size
                WHEN '1 item' THEN 1
                WHEN '2-3 items' THEN 2
                WHEN '4-5 items' THEN 3
                ELSE 4
            END;
    """

    df = read_data(query)
    print_result("Delay Rate by Order Size", df)

    plt.figure(figsize=(9, 6))
    bars = plt.bar(
        df["order_size"], df["delay_percentage"],
        color=COLORS["orange"]
    )
    plt.bar_label(bars, fmt="%.2f%%", padding=4)
    plt.title("Delivery Delay Rate by Order Size",
              fontsize=16, fontweight="bold")
    plt.xlabel("Number of Items in Order")
    plt.ylabel("Late Deliveries (%)")
    save_chart("09_delay_by_order_size.png")


# =========================================================
# 5. CUSTOMER ANALYSIS
# =========================================================

def top_customers():
    query = """
        SELECT
            c.customer_unique_id,
            COUNT(DISTINCT o.order_id) AS total_orders,
            ROUND(SUM(oi.price)::numeric, 2) AS total_spend
        FROM customers c
        JOIN orders o ON c.customer_id = o.customer_id
        JOIN order_items oi ON o.order_id = oi.order_id
        WHERE o.order_status = 'delivered'
        GROUP BY c.customer_unique_id
        ORDER BY total_spend DESC
        LIMIT 10;
    """

    df = read_data(query)
    print_result("Top 10 Customers", df)

    df["customer_label"] = [
        str(value)[:12] + "..."
        for value in df["customer_unique_id"]
    ]

    plt.figure(figsize=(12, 7))
    plt.barh(
        df["customer_label"], df["total_spend"],
        color=COLORS["teal"]
    )
    plt.gca().invert_yaxis()
    plt.title("Top 10 Customers by Total Spending",
              fontsize=16, fontweight="bold")
    plt.xlabel("Total Spending (BRL)")
    save_chart("10_top_customers.png")


def repeat_customer_analysis():
    query = """
        WITH customer_orders AS (
            SELECT
                c.customer_unique_id,
                COUNT(DISTINCT o.order_id) AS order_count
            FROM customers c
            JOIN orders o ON c.customer_id = o.customer_id
            WHERE o.order_status = 'delivered'
            GROUP BY c.customer_unique_id
        )
        SELECT
            COUNT(*) AS total_customers,
            COUNT(*) FILTER (WHERE order_count > 1) AS repeat_customers,
            COUNT(*) FILTER (WHERE order_count = 1) AS one_time_customers
        FROM customer_orders;
    """

    df = read_data(query)
    print_result("Repeat Customer Analysis", df)

    labels = ["One-Time Customers", "Repeat Customers"]
    values = [
        df["one_time_customers"].iloc[0],
        df["repeat_customers"].iloc[0]
    ]

    plt.figure(figsize=(8, 8))
    plt.pie(
        values,
        labels=labels,
        autopct="%1.1f%%",
        startangle=90,
        colors=[COLORS["blue"], COLORS["orange"]],
        wedgeprops={"edgecolor": "white", "linewidth": 2}
    )
    plt.title("One-Time vs Repeat Customers",
              fontsize=16, fontweight="bold")
    save_chart("11_repeat_customers.png")


def order_frequency():
    query = """
        WITH customer_orders AS (
            SELECT
                c.customer_unique_id,
                COUNT(DISTINCT o.order_id) AS order_count
            FROM customers c
            JOIN orders o ON c.customer_id = o.customer_id
            WHERE o.order_status = 'delivered'
            GROUP BY c.customer_unique_id
        )
        SELECT
            CASE
                WHEN order_count = 1 THEN '1 order'
                WHEN order_count = 2 THEN '2 orders'
                WHEN order_count = 3 THEN '3 orders'
                ELSE '4+ orders'
            END AS frequency,
            COUNT(*) AS total_customers
        FROM customer_orders
        GROUP BY 1
        ORDER BY
            CASE frequency
                WHEN '1 order' THEN 1
                WHEN '2 orders' THEN 2
                WHEN '3 orders' THEN 3
                ELSE 4
            END;
    """

    df = read_data(query)
    print_result("Customer Order Frequency", df)

    plt.figure(figsize=(9, 6))
    bars = plt.bar(
        df["frequency"], df["total_customers"],
        color=COLORS["purple"]
    )
    plt.bar_label(bars, fmt="%,d", padding=4)
    plt.title("Customer Order Frequency",
              fontsize=16, fontweight="bold")
    plt.xlabel("Number of Delivered Orders")
    plt.ylabel("Number of Customers")
    save_chart("12_order_frequency.png")


def spending_comparison():
    query = """
        WITH customer_spending AS (
            SELECT
                c.customer_unique_id,
                COUNT(DISTINCT o.order_id) AS order_count,
                SUM(oi.price) AS total_spending
            FROM customers c
            JOIN orders o ON c.customer_id = o.customer_id
            JOIN order_items oi ON o.order_id = oi.order_id
            WHERE o.order_status = 'delivered'
            GROUP BY c.customer_unique_id
        )
        SELECT
            CASE
                WHEN order_count = 1 THEN 'One-Time Customers'
                ELSE 'Repeat Customers'
            END AS customer_type,
            COUNT(*) AS total_customers,
            ROUND(AVG(total_spending)::numeric, 2) AS avg_total_spending,
            ROUND(AVG(total_spending / order_count)::numeric, 2)
                AS avg_spending_per_order
        FROM customer_spending
        GROUP BY 1
        ORDER BY 1;
    """

    df = read_data(query)
    print_result("Spending Comparison", df)

    x = range(len(df))
    width = 0.35

    fig, ax = plt.subplots(figsize=(10, 6))
    ax.bar(
        [i - width / 2 for i in x],
        df["avg_total_spending"],
        width,
        label="Average Total Spending",
        color=COLORS["blue"]
    )
    ax.bar(
        [i + width / 2 for i in x],
        df["avg_spending_per_order"],
        width,
        label="Average Spending per Order",
        color=COLORS["orange"]
    )

    ax.set_xticks(list(x))
    ax.set_xticklabels(df["customer_type"])
    ax.set_ylabel("Amount (BRL)")
    ax.set_title("Spending Comparison: One-Time vs Repeat Customers",
                 fontsize=15, fontweight="bold")
    ax.legend()
    save_chart("13_spending_comparison.png")


# =========================================================
# 6. ORDER STATUS ANALYSIS
# =========================================================

def order_status_distribution():
    query = """
        SELECT
            order_status,
            COUNT(*) AS total_orders,
            ROUND(
                100.0 * COUNT(*) / SUM(COUNT(*)) OVER (),
                2
            ) AS percentage
        FROM orders
        GROUP BY order_status
        ORDER BY total_orders DESC;
    """

    df = read_data(query)
    print_result("Order Status Distribution", df)

    plt.figure(figsize=(11, 6))
    bars = plt.bar(
        df["order_status"], df["total_orders"],
        color=COLORS["blue"]
    )
    plt.bar_label(bars, fmt="%,d", padding=3)
    plt.title("Order Status Distribution",
              fontsize=16, fontweight="bold")
    plt.xlabel("Order Status")
    plt.ylabel("Number of Orders")
    plt.xticks(rotation=35, ha="right")
    save_chart("14_order_status.png")


# =========================================================
# 7. RUN ALL ANALYSES
# =========================================================

def main():
    analyses = [
        sales_performance,
        monthly_sales,
        top_categories_by_revenue,
        geographical_sales,
        delivery_performance,
        delay_rate_by_state,
        delivery_stages_duration,
        actual_vs_estimated_delivery,
        delay_rate_by_order_size,
        top_customers,
        repeat_customer_analysis,
        order_frequency,
        spending_comparison,
        order_status_distribution
    ]

    print("\n" + "=" * 60)
    print("STARTING E-COMMERCE ANALYTICS")
    print("=" * 60)

    successful = 0
    failed = []

    for analysis in analyses:
        try:
            print(f"\nRunning: {analysis.__name__}")
            analysis()
            successful += 1
        except Exception as error:
            failed.append((analysis.__name__, str(error)))
            print(f"ERROR in {analysis.__name__}: {error}")

    print("\n" + "=" * 60)
    print("ANALYTICS SUMMARY")
    print("=" * 60)
    print(f"Successful analyses: {successful}/{len(analyses)}")
    print(f"Failed analyses: {len(failed)}")
    print(f"Output folder: {OUTPUT_DIR}")

    if failed:
        print("\nFailed analyses:")
        for name, error in failed:
            print(f"- {name}: {error}")


if __name__ == "__main__":
    main()
