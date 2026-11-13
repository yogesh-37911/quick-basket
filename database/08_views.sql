-- ============================================================================
-- QuickBasket | 08_views.sql  (Task 5: views and view operations)
-- ============================================================================
SET LINESIZE 220
SET PAGESIZE 60

PROMPT === 5.1 CREATE VIEW - Customer_Order_View (join view) ===
CREATE OR REPLACE VIEW customer_order_view AS
SELECT o.order_id, c.customer_id, c.name customer_name, o.order_date,
       o.status, o.total_amount, p.payment_mode, p.payment_status
FROM orders o
JOIN customer c ON c.customer_id = o.customer_id
LEFT JOIN payment p ON p.order_id = o.order_id;

SELECT * FROM customer_order_view ORDER BY order_id;

PROMPT === 5.2 CREATE VIEW - Product_Inventory_View ===
CREATE OR REPLACE VIEW product_inventory_view AS
SELECT p.product_id, p.product_name, c.category_name,
       s.store_name, NVL(i.quantity,0) stock, i.reorder_level,
       CASE WHEN NVL(i.quantity,0) = 0 THEN 'OUT_OF_STOCK'
            WHEN NVL(i.quantity,0) <= i.reorder_level THEN 'LOW_STOCK'
            ELSE 'IN_STOCK' END stock_flag
FROM product p
JOIN category c ON c.category_id = p.category_id
CROSS JOIN store s
LEFT JOIN inventory i ON i.product_id = p.product_id AND i.store_id = s.store_id;

SELECT * FROM product_inventory_view WHERE stock_flag <> 'IN_STOCK' ORDER BY store_name;

PROMPT === 5.3 CREATE VIEW - Monthly_Sales_View (aggregate) ===
CREATE OR REPLACE VIEW monthly_sales_view AS
SELECT TRUNC(order_date,'MM') sales_month, COUNT(*) orders_count,
       SUM(total_amount) revenue
FROM orders WHERE status <> 'CANCELLED'
GROUP BY TRUNC(order_date,'MM');

SELECT * FROM monthly_sales_view ORDER BY sales_month;

PROMPT === 5.4 CREATE VIEW - Store_Product_View ===
CREATE OR REPLACE VIEW store_product_view AS
SELECT s.store_id, s.store_name, p.product_id, p.product_name, i.quantity
FROM store s
JOIN inventory i ON i.store_id = s.store_id
JOIN product p   ON p.product_id = i.product_id;

PROMPT === 5.5 SELECT from views ===
SELECT store_name, COUNT(*) products_stocked FROM store_product_view
GROUP BY store_name ORDER BY 2 DESC;

PROMPT === 5.6 UPDATE through an UPDATABLE view ===
CREATE OR REPLACE VIEW low_stock_view AS
SELECT inventory_id, store_id, product_id, quantity, reorder_level
FROM inventory WHERE quantity <= reorder_level WITH CHECK OPTION CONSTRAINT ck_low_stock;

-- store 3 / product 4 currently 12 qty <= reorder 5? FALSE -> pick a low row:
SELECT * FROM low_stock_view;
UPDATE low_stock_view SET quantity = quantity + 20
WHERE store_id = 3 AND product_id = 4;   -- replenishment through the view
SELECT * FROM inventory WHERE store_id = 3 AND product_id = 4;

PROMPT === 5.7 Complex (join) view is NOT key-preserved -> DML fails ===
UPDATE customer_order_view SET status = 'PACKED' WHERE order_id = 1001;
PROMPT Expected: ORA-01779 - cannot modify a column which maps to a non-key-preserved table

PROMPT === 5.8 Aggregate view is NOT updatable ===
UPDATE monthly_sales_view SET revenue = 0 WHERE sales_month = DATE '2026-10-01';
PROMPT Expected: ORA-01732 - data manipulation operation not legal on this view

PROMPT === 5.9 DROP VIEW ===
DROP VIEW low_stock_view;
PROMPT low_stock_view dropped (base INVENTORY table data is untouched).

PROMPT Next: run 09_plsql_procedures.sql
