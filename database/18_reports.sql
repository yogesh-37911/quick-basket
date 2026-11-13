-- ============================================================================
-- QuickBasket | 18_reports.sql  (Module 8: administration & analytics)
--   Every query below feeds a Chart.js widget on the admin dashboard.
-- ============================================================================
SET LINESIZE 220
SET PAGESIZE 80

PROMPT === R1. Dashboard headline stats ===
SELECT (SELECT COUNT(*) FROM customer)         total_customers,
       (SELECT COUNT(*) FROM product)          total_products,
       (SELECT COUNT(*) FROM store)            total_stores,
       (SELECT COUNT(*) FROM vendor)           total_vendors,
       (SELECT COUNT(*) FROM orders)           total_orders,
       (SELECT ROUND(SUM(total_amount),2) FROM orders
         WHERE status <> 'CANCELLED')          total_revenue,
       (SELECT COUNT(*) FROM orders
         WHERE status IN ('PLACED','CONFIRMED','PACKED','DISPATCHED')) pending_orders,
       (SELECT COUNT(*) FROM orders WHERE status = 'DELIVERED') completed_orders,
       (SELECT COUNT(*) FROM inventory
         WHERE quantity <= reorder_level)      low_stock_lines
FROM dual;

PROMPT === R2. Daily sales (Chart.js line chart) ===
SELECT TRUNC(order_date) day, COUNT(*) orders, SUM(total_amount) revenue
FROM orders WHERE status <> 'CANCELLED'
GROUP BY TRUNC(order_date) ORDER BY 1;

PROMPT === R3. Monthly / Yearly revenue (bar charts) ===
SELECT TO_CHAR(order_date,'YYYY-MM') month, SUM(total_amount) revenue
FROM orders WHERE status <> 'CANCELLED' GROUP BY TO_CHAR(order_date,'YYYY-MM')
ORDER BY 1;

SELECT TO_CHAR(order_date,'YYYY') year, SUM(total_amount) revenue
FROM orders WHERE status <> 'CANCELLED' GROUP BY TO_CHAR(order_date,'YYYY')
ORDER BY 1;

PROMPT === R4. Top selling products (doughnut / table) ===
SELECT p.product_name, SUM(oi.quantity) units_sold,
       SUM(oi.quantity * oi.unit_price) revenue
FROM order_item oi JOIN orders o ON o.order_id = oi.order_id
JOIN product p ON p.product_id = oi.product_id
WHERE o.status <> 'CANCELLED'
GROUP BY p.product_name ORDER BY units_sold DESC FETCH FIRST 10 ROWS ONLY;

PROMPT === R5. Top customers ===
SELECT c.name, COUNT(o.order_id) orders, SUM(o.total_amount) spent
FROM customer c JOIN orders o ON o.customer_id = c.customer_id
WHERE o.status <> 'CANCELLED'
GROUP BY c.name ORDER BY spent DESC FETCH FIRST 5 ROWS ONLY;

PROMPT === R6. Store-wise revenue ===
SELECT s.store_name, SUM(o.total_amount) revenue, COUNT(o.order_id) orders
FROM store s JOIN orders o ON o.store_id = s.store_id
WHERE o.status <> 'CANCELLED'
GROUP BY s.store_name ORDER BY revenue DESC;

PROMPT === R7. Order status distribution (pie chart) ===
SELECT status, COUNT(*) count FROM orders GROUP BY status ORDER BY 2 DESC;

PROMPT === R8. Low-stock / out-of-stock report (restock list) ===
SELECT s.store_name, p.product_name, i.quantity, i.reorder_level,
       (i.reorder_level * 3 - i.quantity) suggested_restock
FROM inventory i JOIN store s ON s.store_id = i.store_id
JOIN product p ON p.product_id = i.product_id
WHERE i.quantity <= i.reorder_level
ORDER BY s.store_name, i.quantity;

PROMPT === R9. Vendor-wise product report ===
SELECT v.vendor_name, COUNT(DISTINCT i.product_id) products_supplied,
       SUM(i.quantity) total_units_in_stock
FROM vendor v JOIN store s ON s.vendor_id = v.vendor_id
JOIN inventory i ON i.store_id = s.store_id
GROUP BY v.vendor_name ORDER BY 2 DESC;

PROMPT ============================================================
PROMPT All 18 database scripts complete.
PROMPT ============================================================
