-- ============================================================================
-- QuickBasket | 05_subqueries.sql   (Task 2)
-- ============================================================================
SET LINESIZE 220
SET PAGESIZE 60

PROMPT === 2.1 Products priced ABOVE the average product price ===
SELECT product_id, product_name, price FROM product
WHERE price > (SELECT AVG(price) FROM product)
ORDER BY price DESC;

PROMPT === 2.2 Customers who placed at least one order ===
SELECT customer_id, name FROM customer
WHERE customer_id IN (SELECT DISTINCT customer_id FROM orders);

PROMPT === 2.3 Customers whose total purchase EXCEEDS the average customer purchase ===
SELECT c.customer_id, c.name, SUM(o.total_amount) AS total_spent
FROM customer c JOIN orders o ON o.customer_id = c.customer_id
GROUP BY c.customer_id, c.name
HAVING SUM(o.total_amount) >
       (SELECT AVG(cust_total) FROM
          (SELECT SUM(total_amount) cust_total FROM orders
           GROUP BY customer_id))
ORDER BY total_spent DESC;

PROMPT === 2.4 Products NEVER ordered ===
SELECT product_id, product_name FROM product
WHERE product_id NOT IN (SELECT product_id FROM order_item);

PROMPT === 2.5 Most expensive product in EACH category (correlated) ===
SELECT cat.category_name, p.product_name, p.price
FROM product p JOIN category cat ON cat.category_id = p.category_id
WHERE p.price = (SELECT MAX(p2.price) FROM product p2
                  WHERE p2.category_id = p.category_id)
ORDER BY cat.category_name;

PROMPT === 2.6 LATEST order of EVERY customer (correlated subquery) ===
SELECT c.customer_id, c.name, o.order_id, o.order_date, o.total_amount
FROM customer c JOIN orders o ON o.customer_id = c.customer_id
WHERE o.order_date = (SELECT MAX(o2.order_date) FROM orders o2
                       WHERE o2.customer_id = c.customer_id)
ORDER BY c.customer_id;

PROMPT Next: run 06_joins.sql
