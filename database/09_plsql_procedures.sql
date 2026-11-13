-- ============================================================================
-- QuickBasket | 09_plsql_procedures.sql  (Task 6: PL/SQL programming)
-- ============================================================================
SET SERVEROUTPUT ON SIZE UNLIMITED
SET LINESIZE 220

PROMPT ============================================================
PROMPT 6A. Variables, constants, IF-ELSE: total bill + discount
PROMPT ============================================================
DECLARE
  c_discount_threshold CONSTANT NUMBER := 500;   -- Rs 500+
  c_discount_rate      CONSTANT NUMBER := 0.10;  -- 10 percent
  v_subtotal           NUMBER := 424.00;
  v_discount           NUMBER;
  v_bill               NUMBER;
BEGIN
  IF v_subtotal >= c_discount_threshold THEN
    v_discount := v_subtotal * c_discount_rate;
  ELSE
    v_discount := 0;
  END IF;
  v_bill := v_subtotal - v_discount + 25;  -- Rs 25 flat delivery
  DBMS_OUTPUT.PUT_LINE('Subtotal: ' || v_subtotal);
  DBMS_OUTPUT.PUT_LINE('Discount: ' || v_discount);
  DBMS_OUTPUT.PUT_LINE('Final bill incl delivery: ' || v_bill);
END;
/

PROMPT ============================================================
PROMPT 6B. CASE statement: delivery charge by order value
PROMPT ============================================================
DECLARE
  v_order_value NUMBER := 750;
  v_charge      NUMBER;
BEGIN
  v_charge := CASE
                 WHEN v_order_value >= 999 THEN 0
                 WHEN v_order_value >= 499 THEN 15
                 ELSE 25
               END;
  DBMS_OUTPUT.PUT_LINE('Order value ' || v_order_value ||
                       ' -> delivery charge Rs ' || v_charge);
END;
/

PROMPT ============================================================
PROMPT 6C. LOOP + cursor: list low stock across all stores
PROMPT ============================================================
DECLARE
  CURSOR c_low IS
    SELECT s.store_name, p.product_name, i.quantity, i.reorder_level
    FROM inventory i JOIN store s ON s.store_id = i.store_id
    JOIN product p ON p.product_id = i.product_id
    WHERE i.quantity <= i.reorder_level
    ORDER BY s.store_name;
  v_count NUMBER := 0;
BEGIN
  FOR rec IN c_low LOOP
    v_count := v_count + 1;
    DBMS_OUTPUT.PUT_LINE(rec.store_name || ' | ' || rec.product_name ||
                         ' | qty=' || rec.quantity || ' (reorder at ' ||
                         rec.reorder_level || ')');
  END LOOP;
  DBMS_OUTPUT.PUT_LINE('Total low-stock lines: ' || v_count);
END;
/

PROMPT ============================================================
PROMPT 6D. STORED PROCEDURE: place_order (transactional, Task 6 core)
PROMPT   Validates customer -> validates stock -> creates order + items
PROMPT   -> deducts inventory -> records payment -> status history.
PROMPT   Uses 12c+ array-bind input: p_product_ids / p_quantities.
PROMPT ============================================================
CREATE OR REPLACE PROCEDURE place_order (
  p_customer_id   IN  NUMBER,
  p_store_id      IN  NUMBER,
  p_address_id    IN  NUMBER,
  p_product_ids   IN  SYS.ODCINUMBERLIST,   -- parallel collections
  p_quantities    IN  SYS.ODCINUMBERLIST,
  p_payment_mode  IN  VARCHAR2,
  p_coupon_code   IN  VARCHAR2 DEFAULT NULL,
  p_order_id      OUT NUMBER)
IS
  TYPE t_prices IS TABLE OF product.price%TYPE INDEX BY PLS_INTEGER;
  e_invalid_cust   EXCEPTION;  PRAGMA EXCEPTION_INIT(e_invalid_cust  , -20010);
  e_invalid_prod   EXCEPTION;  PRAGMA EXCEPTION_INIT(e_invalid_prod  , -20011);
  e_bad_qty        EXCEPTION;  PRAGMA EXCEPTION_INIT(e_bad_qty       , -20012);
  e_insufficient   EXCEPTION;  PRAGMA EXCEPTION_INIT(e_insufficient  , -20013);
  e_bad_coupon     EXCEPTION;  PRAGMA EXCEPTION_INIT(e_bad_coupon    , -20014);
  e_bad_mode       EXCEPTION;  PRAGMA EXCEPTION_INIT(e_bad_mode      , -20015);
  e_invalid_store  EXCEPTION;  PRAGMA EXCEPTION_INIT(e_invalid_store , -20016);
  e_invalid_address EXCEPTION; PRAGMA EXCEPTION_INIT(e_invalid_address, -20017);
  v_subtotal  NUMBER := 0;
  v_prices    t_prices;
  v_qty       NUMBER;
  v_stock     NUMBER;
  v_exists    NUMBER;
  v_discount  NUMBER := 0;
  v_charge    NUMBER;
  v_total     NUMBER;
  v_coupon_id NUMBER;
  v_coupon_type coupon.discount_type%TYPE;
  v_coupon_value coupon.discount_value%TYPE;
  v_payment_mode VARCHAR2(15);
  v_coupon_code VARCHAR2(30);
BEGIN
  p_order_id := NULL;

  -- 1. validate customer
  SELECT COUNT(*) INTO v_exists
    FROM customer WHERE customer_id = p_customer_id;
  IF p_customer_id IS NULL OR v_exists = 0 THEN
    RAISE e_invalid_cust;
  END IF;

  -- 2. validate store and (when supplied) customer-owned address
  SELECT COUNT(*) INTO v_exists
    FROM store WHERE store_id = p_store_id AND is_active = 'Y';
  IF v_exists = 0 THEN
    RAISE e_invalid_store;
  END IF;
  IF p_address_id IS NOT NULL THEN
    SELECT COUNT(*) INTO v_exists
      FROM address
     WHERE address_id = p_address_id AND customer_id = p_customer_id;
    IF v_exists = 0 THEN
      RAISE e_invalid_address;
    END IF;
  END IF;

  -- 3. validate payment mode
  v_payment_mode := UPPER(TRIM(p_payment_mode));
  IF v_payment_mode IS NULL OR v_payment_mode NOT IN ('UPI','CARD','COD') THEN
    RAISE e_bad_mode;
  END IF;

  -- 4. validate collections before reading their elements
  IF p_product_ids IS NULL OR p_quantities IS NULL THEN
    RAISE e_bad_qty;
  END IF;
  IF p_product_ids.COUNT = 0 OR p_product_ids.COUNT <> p_quantities.COUNT THEN
    RAISE e_bad_qty;
  END IF;

  -- 5. validate products and quantities, then lock and check inventory
  FOR i IN 1 .. p_product_ids.COUNT LOOP
    v_qty := p_quantities(i);
    IF v_qty IS NULL OR v_qty <= 0 OR v_qty <> TRUNC(v_qty) THEN
      RAISE e_bad_qty;
    END IF;
    IF p_product_ids(i) IS NULL OR p_product_ids(i) <> TRUNC(p_product_ids(i)) THEN
      RAISE e_invalid_prod;
    END IF;
    IF i > 1 THEN
      FOR j IN 1 .. i - 1 LOOP
        IF p_product_ids(j) = p_product_ids(i) THEN
          RAISE e_bad_qty;
        END IF;
      END LOOP;
    END IF;
    BEGIN
      SELECT price INTO v_prices(i) FROM product
       WHERE product_id = p_product_ids(i) AND is_active = 'Y';
    EXCEPTION WHEN NO_DATA_FOUND THEN RAISE e_invalid_prod; END;
    BEGIN
      SELECT quantity INTO v_stock FROM inventory
       WHERE store_id = p_store_id AND product_id = p_product_ids(i)
       FOR UPDATE;
    EXCEPTION WHEN NO_DATA_FOUND THEN RAISE e_insufficient; END;
    IF v_stock < v_qty THEN RAISE e_insufficient; END IF;
    v_subtotal := v_subtotal + v_prices(i) * v_qty;
  END LOOP;

  -- 6. coupon validation + discount
  v_coupon_code := NULLIF(UPPER(TRIM(p_coupon_code)), '');
  IF v_coupon_code IS NOT NULL THEN
    BEGIN
      SELECT coupon_id, discount_type, discount_value
        INTO v_coupon_id, v_coupon_type, v_coupon_value
        FROM coupon
       WHERE UPPER(TRIM(coupon_code)) = v_coupon_code
       AND TRUNC(SYSDATE) BETWEEN TRUNC(validity_start) AND TRUNC(validity_end)
       AND used_count < max_uses
       AND v_subtotal >= min_order_amt
       FOR UPDATE;
    EXCEPTION WHEN NO_DATA_FOUND THEN RAISE e_bad_coupon;
    END;
    v_discount := CASE v_coupon_type
                    WHEN 'FLAT' THEN LEAST(v_coupon_value, v_subtotal)
                    WHEN 'PCT'  THEN LEAST(v_subtotal,
                                           ROUND(v_subtotal * v_coupon_value / 100, 2))
                  END;
    UPDATE coupon SET used_count = used_count + 1
     WHERE coupon_id = v_coupon_id AND used_count < max_uses;
    IF SQL%ROWCOUNT = 0 THEN RAISE e_bad_coupon; END IF;
  END IF;

  -- 7. delivery charge rule (CASE)
  v_charge := CASE WHEN v_subtotal - v_discount >= 999 THEN 0
                   WHEN v_subtotal - v_discount >= 499 THEN 15
                   ELSE 25 END;
  v_total := v_subtotal - v_discount + v_charge;

  -- 8. create order header
  INSERT INTO orders (customer_id, store_id, address_id, subtotal, discount,
                      delivery_charge, total_amount, status)
  VALUES (p_customer_id, p_store_id, p_address_id, v_subtotal, v_discount,
          v_charge, v_total, 'PLACED')
  RETURNING order_id INTO p_order_id;

  -- 9. order items use the prices captured during validation
  FOR i IN 1 .. p_product_ids.COUNT LOOP
    INSERT INTO order_item (order_id, product_id, quantity, unit_price)
    VALUES (p_order_id, p_product_ids(i), p_quantities(i), v_prices(i));
  END LOOP;

  -- 10. deduct inventory (guarded by the >= 0 CHECK constraint too)
  FOR i IN 1 .. p_product_ids.COUNT LOOP
    UPDATE inventory SET quantity = quantity - p_quantities(i)
     WHERE store_id = p_store_id AND product_id = p_product_ids(i)
       AND quantity >= p_quantities(i);
    IF SQL%ROWCOUNT = 0 THEN RAISE e_insufficient; END IF;
  END LOOP;

  -- 11. payment + status history + coupon link
  INSERT INTO payment (order_id, payment_mode, amount, payment_status, paid_date)
  VALUES (p_order_id, v_payment_mode, v_total, 'PENDING', NULL);

  INSERT INTO order_status_history (order_id, status, updated_by)
  VALUES (p_order_id, 'PLACED', 'CUSTOMER');

  IF v_coupon_id IS NOT NULL THEN
    INSERT INTO order_coupon (order_id, coupon_id, discount_applied)
    VALUES (p_order_id, v_coupon_id, v_discount);
  END IF;

  COMMIT;                                          -- single all-or-nothing commit
  DBMS_OUTPUT.PUT_LINE('Order ' || p_order_id || ' placed. Total Rs ' || v_total);
EXCEPTION
  WHEN e_invalid_cust THEN ROLLBACK; RAISE_APPLICATION_ERROR(-20010,'INVALID_CUSTOMER_ID');
  WHEN e_invalid_prod THEN ROLLBACK; RAISE_APPLICATION_ERROR(-20011,'INVALID_OR_INACTIVE_PRODUCT');
  WHEN e_bad_qty      THEN ROLLBACK; RAISE_APPLICATION_ERROR(-20012,'INVALID_ORDER_QUANTITY');
  WHEN e_insufficient THEN ROLLBACK; RAISE_APPLICATION_ERROR(-20013,'INSUFFICIENT_STOCK');
  WHEN e_bad_coupon   THEN ROLLBACK; RAISE_APPLICATION_ERROR(-20014,'INVALID_OR_EXPIRED_COUPON');
  WHEN e_bad_mode     THEN ROLLBACK; RAISE_APPLICATION_ERROR(-20015,'INVALID_PAYMENT_MODE');
  WHEN e_invalid_store THEN ROLLBACK; RAISE_APPLICATION_ERROR(-20016,'INVALID_OR_INACTIVE_STORE');
  WHEN e_invalid_address THEN ROLLBACK; RAISE_APPLICATION_ERROR(-20017,'INVALID_CUSTOMER_ADDRESS');
  WHEN OTHERS         THEN ROLLBACK; RAISE;
END;
/

-- Demo call: customer 2, store 2, milk + curd, 10% coupon SAVE10
DECLARE v_oid NUMBER;
BEGIN
  place_order(p_customer_id => 2, p_store_id => 2, p_address_id => 3,
              p_product_ids => SYS.ODCINUMBERLIST(11,13),
              p_quantities  => SYS.ODCINUMBERLIST(3,1),
              p_payment_mode=> 'UPI', p_coupon_code => 'SAVE10',
              p_order_id    => v_oid);
END;
/

-- Failure demo: quantity exceeds stock -> whole transaction rolls back
DECLARE v_oid NUMBER;
BEGIN
  place_order(p_customer_id => 2, p_store_id => 2, p_address_id => 3,
              p_product_ids => SYS.ODCINUMBERLIST(11),
              p_quantities  => SYS.ODCINUMBERLIST(99999),
              p_payment_mode=> 'UPI', p_order_id => v_oid);
EXCEPTION WHEN OTHERS THEN
  DBMS_OUTPUT.PUT_LINE('Expected failure: ' || SQLERRM);
END;
/

PROMPT ============================================================
PROMPT 6E. STORED PROCEDURE: cancel_order (restores inventory)
PROMPT   Only PLACED / CONFIRMED orders may be cancelled (business rule).
PROMPT ============================================================
CREATE OR REPLACE PROCEDURE cancel_order (
  p_order_id IN NUMBER, p_reason IN VARCHAR2 DEFAULT NULL)
IS
  e_invalid_order  EXCEPTION; PRAGMA EXCEPTION_INIT(e_invalid_order , -20020);
  e_bad_state      EXCEPTION; PRAGMA EXCEPTION_INIT(e_bad_state     , -20021);
  v_status  orders.status%TYPE;
  v_store   orders.store_id%TYPE;
  v_previous_client_id VARCHAR2(64);
  v_identifier_changed BOOLEAN := FALSE;
BEGIN
  SELECT status, store_id INTO v_status, v_store FROM orders
   WHERE order_id = p_order_id FOR UPDATE;
  IF v_status NOT IN ('PLACED','CONFIRMED') THEN
    RAISE e_bad_state;
  END IF;

  -- restore inventory for every item (never creates negative stock)
  FOR it IN (SELECT product_id, quantity FROM order_item
              WHERE order_id = p_order_id) LOOP
    UPDATE inventory SET quantity = quantity + it.quantity
     WHERE store_id = v_store AND product_id = it.product_id;
    IF SQL%ROWCOUNT = 0 THEN
      RAISE_APPLICATION_ERROR(-20022,'INVENTORY_ROW_NOT_FOUND_FOR_ORDER_ITEM');
    END IF;
  END LOOP;

  v_previous_client_id := SYS_CONTEXT('USERENV','CLIENT_IDENTIFIER');
  DBMS_SESSION.SET_IDENTIFIER(
    SUBSTR(NVL(NULLIF(TRIM(p_reason),''),'CUSTOMER'),1,50));
  v_identifier_changed := TRUE;
  UPDATE orders SET status = 'CANCELLED' WHERE order_id = p_order_id;
  INSERT INTO refund (payment_id, amount, refund_status, refund_date)
    SELECT payment_id, amount, 'PROCESSED', SYSDATE FROM payment
     WHERE order_id = p_order_id AND payment_status = 'SUCCESS' AND amount > 0;
  UPDATE payment SET payment_status = 'REFUNDED'
   WHERE order_id = p_order_id AND payment_status = 'SUCCESS';
  UPDATE payment SET payment_status = 'FAILED'
   WHERE order_id = p_order_id AND payment_status = 'PENDING';
  DBMS_SESSION.SET_IDENTIFIER(v_previous_client_id);
  v_identifier_changed := FALSE;

  COMMIT;
  DBMS_OUTPUT.PUT_LINE('Order ' || p_order_id || ' cancelled, inventory restored.');
EXCEPTION
  WHEN NO_DATA_FOUND THEN
    IF v_identifier_changed THEN
      DBMS_SESSION.SET_IDENTIFIER(v_previous_client_id);
    END IF;
    ROLLBACK;
    RAISE_APPLICATION_ERROR(-20020,'INVALID_ORDER_ID');
  WHEN e_bad_state THEN
    IF v_identifier_changed THEN
      DBMS_SESSION.SET_IDENTIFIER(v_previous_client_id);
    END IF;
    ROLLBACK;
    RAISE_APPLICATION_ERROR(-20021,'ORDER_NOT_CANCELLABLE');
  WHEN OTHERS THEN
    IF v_identifier_changed THEN
      DBMS_SESSION.SET_IDENTIFIER(v_previous_client_id);
    END IF;
    ROLLBACK;
    RAISE;
END;
/

-- Demo: place then cancel -> inventory returns to original value
DECLARE
  v_oid NUMBER;
  v_before NUMBER; v_after NUMBER;
BEGIN
  SELECT quantity INTO v_before FROM inventory
   WHERE store_id = 1 AND product_id = 8;
  place_order(p_customer_id => 3, p_store_id => 1, p_address_id => 4,
              p_product_ids => SYS.ODCINUMBERLIST(8),
              p_quantities  => SYS.ODCINUMBERLIST(2),
              p_payment_mode=> 'CARD', p_order_id => v_oid);
  cancel_order(v_oid, 'DEMO_CANCEL');
  SELECT quantity INTO v_after FROM inventory
   WHERE store_id = 1 AND product_id = 8;
  DBMS_OUTPUT.PUT_LINE('Stock before=' || v_before || ' after=' || v_after ||
                       ' (must be equal)');
END;
/

PROMPT ============================================================
PROMPT 6F. Menu-driven order status management (CASE)
PROMPT ============================================================
CREATE OR REPLACE PROCEDURE set_order_status (
  p_order_id IN NUMBER, p_new_status IN VARCHAR2)
IS
  v_cur orders.status%TYPE;
  v_new_status orders.status%TYPE;
  v_next_status orders.status%TYPE;
  v_previous_client_id VARCHAR2(64);
  v_identifier_changed BOOLEAN := FALSE;
BEGIN
  SELECT status INTO v_cur FROM orders WHERE order_id = p_order_id FOR UPDATE;
  v_new_status := UPPER(TRIM(p_new_status));
  IF v_new_status IS NULL OR v_new_status NOT IN
     ('PLACED','CONFIRMED','PACKED','DISPATCHED','DELIVERED','CANCELLED') THEN
    RAISE_APPLICATION_ERROR(-20030,'UNKNOWN_STATUS');
  END IF;
  IF v_new_status = v_cur THEN
    COMMIT;
    RETURN;
  END IF;
  IF v_new_status = 'CANCELLED' THEN
    RAISE_APPLICATION_ERROR(-20032,'USE_CANCEL_ORDER_TO_CANCEL');
  END IF;
  IF v_cur = 'CANCELLED' OR v_cur = 'DELIVERED' THEN
    RAISE_APPLICATION_ERROR(-20031,'ORDER_ALREADY_' || v_cur);
  END IF;

  CASE v_cur
    WHEN 'PLACED' THEN v_next_status := 'CONFIRMED';
    WHEN 'CONFIRMED' THEN v_next_status := 'PACKED';
    WHEN 'PACKED' THEN v_next_status := 'DISPATCHED';
    WHEN 'DISPATCHED' THEN v_next_status := 'DELIVERED';
    ELSE v_next_status := NULL;
  END CASE;
  IF v_new_status <> v_next_status THEN
    RAISE_APPLICATION_ERROR(-20033,'INVALID_STATUS_TRANSITION');
  END IF;

  v_previous_client_id := SYS_CONTEXT('USERENV','CLIENT_IDENTIFIER');
  DBMS_SESSION.SET_IDENTIFIER('STORE_MANAGER');
  v_identifier_changed := TRUE;
  UPDATE orders SET status = v_new_status WHERE order_id = p_order_id;
  DBMS_SESSION.SET_IDENTIFIER(v_previous_client_id);
  v_identifier_changed := FALSE;
  COMMIT;
EXCEPTION
  WHEN NO_DATA_FOUND THEN
    IF v_identifier_changed THEN
      DBMS_SESSION.SET_IDENTIFIER(v_previous_client_id);
    END IF;
    ROLLBACK;
    RAISE_APPLICATION_ERROR(-20020,'INVALID_ORDER_ID');
  WHEN OTHERS THEN
    IF v_identifier_changed THEN
      DBMS_SESSION.SET_IDENTIFIER(v_previous_client_id);
    END IF;
    ROLLBACK;
    RAISE;
END;
/

-- Demo walk-through of the full status pipeline for a fresh order
DECLARE v_oid NUMBER;
BEGIN
  place_order(p_customer_id => 4, p_store_id => 3, p_address_id => 5,
              p_product_ids => SYS.ODCINUMBERLIST(27),
              p_quantities  => SYS.ODCINUMBERLIST(1),
              p_payment_mode=> 'UPI', p_order_id => v_oid);
  set_order_status(v_oid,'CONFIRMED');
  set_order_status(v_oid,'PACKED');
  set_order_status(v_oid,'DISPATCHED');
  DBMS_OUTPUT.PUT_LINE('Pipeline demo order = ' || v_oid);
END;
/

PROMPT Next: run 10_plsql_functions.sql
