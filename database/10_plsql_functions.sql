-- ============================================================================
-- QuickBasket | 10_plsql_functions.sql  (Task 6F-6H: functions)
-- ============================================================================
SET SERVEROUTPUT ON SIZE UNLIMITED
SET LINESIZE 220

PROMPT === 6F. Function: final payable amount (subtotal - discount + charge) ===
CREATE OR REPLACE FUNCTION fn_final_payable (
  p_subtotal IN NUMBER, p_discount IN NUMBER DEFAULT 0)
RETURN NUMBER
IS
  v_charge NUMBER;
BEGIN
  v_charge := CASE WHEN p_subtotal - NVL(p_discount,0) >= 999 THEN 0
                   WHEN p_subtotal - NVL(p_discount,0) >= 499 THEN 15
                   ELSE 25 END;
  RETURN p_subtotal - NVL(p_discount,0) + v_charge;
END;
/

SELECT order_id, subtotal, discount, delivery_charge, total_amount,
       fn_final_payable(subtotal, discount) computed_total
FROM orders WHERE ROWNUM <= 5;

PROMPT === 6G. Function: current product stock at a store ===
CREATE OR REPLACE FUNCTION fn_get_stock (
  p_product_id IN NUMBER, p_store_id IN NUMBER DEFAULT NULL)
RETURN NUMBER
IS
  v_stock NUMBER;
BEGIN
  IF p_store_id IS NULL THEN
    SELECT SUM(quantity) INTO v_stock FROM inventory
     WHERE product_id = p_product_id;
  ELSE
    SELECT quantity INTO v_stock FROM inventory
     WHERE product_id = p_product_id AND store_id = p_store_id;
  END IF;
  RETURN NVL(v_stock, 0);
EXCEPTION
  WHEN NO_DATA_FOUND THEN RETURN 0;
END;
/

SELECT product_id, product_name,
       fn_get_stock(product_id)      total_stock,
       fn_get_stock(product_id, 1)   stock_at_store_1
FROM product WHERE ROWNUM <= 8;

PROMPT === Extra. Function: average rating per product (used by Module 7) ===
CREATE OR REPLACE FUNCTION fn_avg_rating (p_product_id IN NUMBER)
RETURN NUMBER
IS
  v_avg NUMBER;
BEGIN
  SELECT ROUND(AVG(rating),1) INTO v_avg FROM review
   WHERE product_id = p_product_id;
  RETURN NVL(v_avg, 0);
END;
/

SELECT p.product_name, COUNT(r.review_id) reviews, fn_avg_rating(p.product_id) avg_rating
FROM product p LEFT JOIN review r ON r.product_id = p.product_id
GROUP BY p.product_name, p.product_id
ORDER BY avg_rating DESC;

PROMPT === Extra. Function: validate coupon (Module 7 / Task 7 support) ===
CREATE OR REPLACE FUNCTION fn_coupon_discount (
  p_code IN VARCHAR2, p_order_value IN NUMBER)
RETURN NUMBER
IS
  v_type  coupon.discount_type%TYPE;
  v_value coupon.discount_value%TYPE;
  v_min   coupon.min_order_amt%TYPE;
  v_end   coupon.validity_end%TYPE;
  v_used  coupon.used_count%TYPE;
  v_max   coupon.max_uses%TYPE;
BEGIN
  SELECT discount_type, discount_value, min_order_amt, validity_end,
         used_count, max_uses
    INTO v_type, v_value, v_min, v_end, v_used, v_max
    FROM coupon WHERE coupon_code = p_code;
  IF SYSDATE > v_end OR v_used >= v_max OR p_order_value < v_min THEN
    RETURN 0;                                         -- invalid -> no discount
  END IF;
  RETURN CASE v_type WHEN 'FLAT' THEN LEAST(v_value, p_order_value)
                     ELSE ROUND(p_order_value * v_value / 100, 2) END;
EXCEPTION
  WHEN NO_DATA_FOUND THEN RETURN 0;
END;
/

SELECT fn_coupon_discount('SAVE10', 424) save10_on_424,
       fn_coupon_discount('SAVE10', 100) below_min,
       fn_coupon_discount('NOPE',  500) unknown_code
FROM dual;

PROMPT Next: run 11_triggers.sql
