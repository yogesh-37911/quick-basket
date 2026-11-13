-- ============================================================================
-- QuickBasket | 06_joins.sql  (Task 3: joins + set operations)
-- ============================================================================
SET LINESIZE 220
SET PAGESIZE 60

PROMPT === 3.1 INNER JOIN - order line detail ===
SELECT o.order_id, c.name customer, p.product_name, oi.quantity, oi.unit_price,
       oi.quantity * oi.unit_price line_total
FROM orders o
JOIN customer c     ON c.customer_id = o.customer_id
JOIN order_item oi  ON oi.order_id   = o.order_id
JOIN product p      ON p.product_id  = oi.product_id
WHERE o.order_id = 1001;

PROMPT === 3.2 LEFT OUTER JOIN - all products, whether ordered or not ===
SELECT p.product_id, p.product_name, NVL(SUM(oi.quantity),0) times_ordered
FROM product p LEFT JOIN order_item oi ON oi.product_id = p.product_id
GROUP BY p.product_id, p.product_name ORDER BY times_ordered DESC, p.product_id;

PROMPT === 3.3 RIGHT OUTER JOIN - every delivery incl. orders w/o delivery row ===
SELECT o.order_id, o.status, d.delivery_status
FROM delivery d RIGHT JOIN orders o ON o.order_id = d.order_id
ORDER BY o.order_id;

PROMPT === 3.4 FULL OUTER JOIN - inventory coverage vs products ===
SELECT s.store_name, p.product_name, NVL(i.quantity,0) qty
FROM inventory i
FULL JOIN store s   ON s.store_id   = i.store_id
FULL JOIN product p ON p.product_id = i.product_id
WHERE s.store_id = 1 OR s.store_id IS NULL
ORDER BY p.product_name;

PROMPT === 3.5 NATURAL JOIN - orders + payment share column ORDER_ID ===
SELECT order_id, status, payment_mode, payment_status
FROM orders NATURAL JOIN payment
ORDER BY order_id;

PROMPT === 3.6 SELF JOIN - category hierarchy (parent -> child) ===
SELECT child.category_name AS sub_category,
       parent.category_name AS parent_category
FROM category child
JOIN category parent ON parent.category_id = child.parent_category_id;

PROMPT === 3.7 UNION - all registered people (customers + partners) ===
SELECT name, 'CUSTOMER' AS role FROM customer
UNION
SELECT name, 'DELIVERY_PARTNER' FROM delivery_partner
ORDER BY 2, 1;

PROMPT === 3.8 INTERSECT - customers who ALSO appear as delivery partners ===
SELECT name FROM customer
INTERSECT
SELECT name FROM delivery_partner;
PROMPT (Expected: empty set - demonstrates set semantics)

PROMPT === 3.9 MINUS - customers who never ordered ===
SELECT name FROM customer
MINUS
SELECT c.name FROM customer c JOIN orders o ON o.customer_id = c.customer_id;

PROMPT Next: run 07_cte_hierarchical.sql
