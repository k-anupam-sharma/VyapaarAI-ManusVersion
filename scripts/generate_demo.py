#!/usr/bin/env python3
"""Create the public, fictional Vyapaar AI demo dataset (no external inputs)."""
from __future__ import annotations
import json
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "public" / "data" / "dashboard.demo.json"

weekly = [
    {"label": "Nov 1–7", "date": "2026-11-07", "revenue": 72000, "grossProfit": 21000, "orders": 62},
    {"label": "Nov 8–14", "date": "2026-11-14", "revenue": 88000, "grossProfit": 25000, "orders": 76},
    {"label": "Nov 15–21", "date": "2026-11-21", "revenue": 104000, "grossProfit": 31000, "orders": 84},
    {"label": "Nov 22–25", "date": "2026-11-25", "revenue": 116000, "grossProfit": 35000, "orders": 98},
]
product_specs = [
    ("Sample Product 01", "General merchandise", 70000, 700, 42, 24),
    ("Sample Product 02", "Packaged foods", 58000, 290, 65, 35),
    ("Sample Product 03", "Household goods", 51000, 850, 28, 20),
    ("Sample Product 04", "Apparel", 47000, 940, 32, 18),
    ("Sample Product 05", "Electronics", 42000, 2100, 14, 10),
    ("Sample Product 06", "Personal care", 39000, 390, 52, 25),
    ("Sample Product 07", "Packaged foods", 38000, 380, 72, 40),
    ("Sample Product 08", "Household goods", 35000, 700, 36, 20),
]
products = []
for i, (name, category, revenue, price, stock, reorder) in enumerate(product_specs, 1):
    products.append({
        "id": f"DEMO-SKU-{i:03d}", "name": name, "skuCount": 1,
        "category": category, "revenue": revenue, "units": revenue // price,
        "price": price, "markup": 35 + i * 2, "stock": stock, "reorder": reorder,
    })

extra_products = [
    ("Sample Product 09", "General merchandise"), ("Sample Product 10", "Apparel"),
    ("Sample Product 11", "Personal care"), ("Sample Product 12", "Electronics"),
    ("Sample Product 13", "Household goods"), ("Sample Product 14", "Packaged foods"),
    ("Sample Product 15", "General merchandise"), ("Sample Product 16", "Apparel"),
]
inventory = products.copy()
for j, (name, category) in enumerate(extra_products, 9):
    inventory.append({
        "id": f"DEMO-SKU-{j:03d}", "name": name, "category": category,
        "stock": [6, 22, 0, 14, 31, 4, 18, 9][j - 9],
        "reorder": [12, 15, 8, 16, 20, 10, 18, 12][j - 9],
        "price": 250 + j * 75,
    })

category_totals = {}
for p in products:
    category_totals[p["category"]] = category_totals.get(p["category"], 0) + p["revenue"]
categories = [{"name": k, "revenue": v} for k, v in category_totals.items()]

suppliers = []
for i in range(1, 9):
    suppliers.append({
        "id": f"DEMO-SUP-{i:03d}", "name": f"Sample Supplier {i:02d}",
        "category": ["General merchandise", "Packaged foods", "Household goods", "Apparel"][((i - 1) % 4)],
        "reliability": [8, 7, 9, 5, 4, 8, 6, 9][i - 1],
        "email": "", "phone": "", "contact": "",
        "spend": 18000 + i * 2750, "orders": 4 + (i % 5),
    })

amounts = [8500, 12000, 4600, 22000, 15750, 9200, 13200, 17800, 5400, 11000, 7600, 14900]
receivables = []
for i, amount in enumerate(amounts, 1):
    overdue = [0, 12, 4, 28, 0, 6, 19, 35, 0, 8, 22, 3][i - 1]
    receivables.append({
        "invoice": f"DEMO-INV-{i:04d}", "customerId": f"DEMO-CUST-{i:03d}",
        "name": f"Sample Customer {i:02d}", "phone": "", "email": "",
        "amount": amount, "daysOverdue": overdue,
        "dueDate": f"2026-11-{max(1, 28 - overdue):02d}",
        "status": "Overdue" if overdue else "Due soon",
    })

recent_sales = []
for i in range(1, 21):
    p = products[(i - 1) % len(products)]
    quantity = 1 + (i % 5)
    recent_sales.append({
        "id": f"DEMO-SALE-{i:04d}",
        "date": f"2026-11-{max(1, 25 - (i % 20)):02d}",
        "customer": f"Sample Customer {((i - 1) % 40) + 1:02d}",
        "product": p["name"], "quantity": quantity, "total": p["price"] * quantity,
    })

price_history = []
for i, p in enumerate(products[:8], 1):
    old = p["price"]
    new = old + (25 if i % 2 else -15)
    change = round((new - old) / old * 100, 1)
    price_history.append({
        "id": f"DEMO-PRICE-{i:03d}", "productId": p["id"], "name": p["name"],
        "date": f"2026-11-{max(1, 25 - i):02d}", "oldPrice": old, "newPrice": new,
        "changePercent": change, "volumeImpactPercent": [-2.1, 1.4, -0.8, 2.2][i % 4],
        "marginChangePercent": [1.2, -0.5, 0.8, 1.7][i % 4],
        "notes": "Fictional example for interface demonstration only.",
    })

pending = sum(r["amount"] for r in receivables)
revenue = sum(r["revenue"] for r in weekly)
gross_profit = sum(r["grossProfit"] for r in weekly)
orders = sum(r["orders"] for r in weekly)
collected = 62000
collection_rate = round(collected / (collected + pending) * 100, 1)
snapshot = {
    "totalRevenue": revenue, "totalRevenueFmt": "₹3.80L",
    "netProfit": 87000, "netProfitFmt": "₹87.00K", "netProfitMargin": 22.9,
    "cashInHand": 132000, "cashInHandFmt": "₹1.32L",
    "pendingReceivables": pending, "pendingReceivablesFmt": f"₹{pending:,}",
    "overdueCount": sum(r["daysOverdue"] > 0 for r in receivables),
    "overdueAmount": sum(r["amount"] for r in receivables if r["daysOverdue"] > 0),
    "overdueAmountRaw": sum(r["amount"] for r in receivables if r["daysOverdue"] > 0),
    "totalExpenses": 92000, "totalExpensesFmt": "₹92.00K",
    "totalCOGS": revenue - gross_profit, "totalCOGSFmt": "₹2.68L",
    "totalOrders": orders, "avgOrderValue": revenue / orders,
    "avgOrderValueFmt": f"₹{revenue / orders:,.0f}",
    "activeCustomers": 26, "totalCustomers": 40,
    "collectionRate": collection_rate, "totalInvoiced": collected + pending,
    "totalCollected": collected, "totalInvoices": len(receivables),
    "totalInventoryValue": 186000, "totalInventoryValueFmt": "₹1.86L",
    "lowStockCount": sum(p["stock"] < p["reorder"] for p in inventory),
    "outOfStockCount": sum(p["stock"] == 0 for p in inventory),
    "lowStockItems": [], "totalProducts": len(inventory),
    "totalEmployees": 4, "totalSuppliers": len(suppliers),
    "healthScore": 78, "healthLabel": "Demo score", "healthColor": "#72b9a0",
    "revenueSparkline": [], "profitSparkline": [],
    "chartLabels": [x["label"] for x in weekly],
    "chartRevData": [x["revenue"] for x in weekly],
    "salesCatLabels": [x["name"] for x in categories],
    "salesCatData": [x["revenue"] for x in categories],
    "catChartLabels": [x["name"] for x in categories],
    "catChartData": [x["revenue"] for x in categories],
    "topProducts": [p["name"] for p in products[:5]],
    "topByQty": [p["name"] for p in products[:5]],
    "topCategories": [x["name"] for x in categories],
    "topCustomers": [], "topSuppliers": [s["name"] for s in suppliers[:5]],
    "topPendingPayments": [], "expByCode": [], "totalPOCount": 44,
    "totalPOSpend": sum(s["spend"] for s in suppliers),
    "forecastNextMonth": 410000, "forecastNextMonthFmt": "₹4.10L",
    "forecastGrowthPct": 7.9, "empRoles": [],
}

data = {
    "snapshot": snapshot,
    "provenance": {
        "isDemo": True,
        "salesStart": "2026-11-01", "salesEnd": "2026-11-25",
        "salesRows": orders, "sourceLabel": "Illustrative synthetic demo data",
        "notes": "All values, names, dates, and transaction examples in this public fixture are fictional and generated for interface demonstration only.",
    },
    "salesSeries": weekly,
    "purchaseSeries": [
        {"label": "Nov 1–7", "date": "2026-11-07", "purchased": 44000, "sold": 72000},
        {"label": "Nov 8–14", "date": "2026-11-14", "purchased": 51000, "sold": 88000},
        {"label": "Nov 15–21", "date": "2026-11-21", "purchased": 60000, "sold": 104000},
        {"label": "Nov 22–25", "date": "2026-11-25", "purchased": 65000, "sold": 116000},
    ],
    "topProducts": products,
    "categories": categories,
    "suppliers": suppliers,
    "receivables": receivables,
    "priceHistory": price_history,
    "recentSales": recent_sales,
    "inventory": inventory,
    "customers": [
        {"id": f"DEMO-CUST-{i:03d}", "name": f"Sample Customer {i:02d}", "email": "", "phone": ""}
        for i in range(1, 41)
    ],
}
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"Wrote {OUT} ({len(data['customers'])} synthetic customers, {len(data['suppliers'])} suppliers)")
