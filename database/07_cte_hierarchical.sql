-- ============================================================================
-- QuickBasket | 07_cte_hierarchical.sql  (Task 4)
-- ============================================================================
SET LINESIZE 220
SET PAGESIZE 60

PROMPT === 4.1 EXISTS - customers who placed orders ===
SELECT c.customer_id, c.name FROM customer c
WHERE EXISTS (SELECT 1 FROM orders o WHERE o.customer_id = c.customer_id);

PROMPT === 4.2 NOT EXISTS - products never ordered ===
SELECT p.product_id, p.product_name FROM product p
WHERE NOT EXISTS (SELECT 1 FROM order_item oi WHERE oi.product_id = p.product_id);

PROMPT === 4.3 WITH clause - store-wise total sales ===
WITH store_sales AS (
  SELECT o.store_id, s.store_name, SUM(o.total_amount) total_sales
  FROM orders o JOIN store s ON s.store_id = o.store_id
  WHERE o.status <> 'CANCELLED'
  GROUP BY o.store_id, s.store_name)
SELECT * FROM store_sales ORDER BY total_sales DESC;

PROMPT === 4.4 CTE - TOP 5 customers by spend ===
WITH ranked AS (
  SELECT c.name, SUM(o.total_amount) spent,
         DENSE_RANK() OVER (ORDER BY SUM(o.total_amount) DESC) rnk
  FROM customer c JOIN orders o ON o.customer_id = c.customer_id
  WHERE o.status <> 'CANCELLED'
  GROUP BY c.name)
SELECT * FROM ranked WHERE rnk <= 5;

PROMPT === 4.5 Recursive hierarchy - CONNECT BY PRIOR (Oracle classic) ===
SELECT LEVEL lvl, LPAD(' ', 2*(LEVEL-1)) || category_name tree
FROM category
START WITH parent_category_id IS NULL
CONNECT BY PRIOR category_id = parent_category_id;

PROMPT === 4.6 Same hierarchy, 21c+ recursive WITH alternative ===
WITH cat_tree (category_id, category_name, parent_category_id, lvl) AS (
  SELECT category_id, category_name, parent_category_id, 1 FROM category
  WHERE parent_category_id IS NULL
  UNION ALL
  SELECT c.category_id, c.category_name, c.parent_category_id, t.lvl + 1
  FROM category c JOIN cat_tree t ON c.parent_category_id = t.category_id)
SELECT lvl, LPAD(' ', 2*(lvl-1)) || category_name tree FROM cat_tree;

PROMPT Next: run 08_views.sql
