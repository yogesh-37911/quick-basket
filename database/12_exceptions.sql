-- ============================================================================
-- QuickBasket | 12_exceptions.sql  (Task 7: exception handling)
--   User-defined exceptions, successful + failed scenarios, invoice printing.
-- ============================================================================
SET SERVEROUTPUT ON SIZE UNLIMITED
SET LINESIZE 220

PROMPT ============================================================
PROMPT 7.1 User-defined exceptions package (shared by app + demos)
PROMPT ============================================================
CREATE OR REPLACE PACKAGE qb_exceptions IS
  e_invalid_customer  EXCEPTION;  -- -20010
  e_invalid_product   EXCEPTION;  -- -20011
  e_invalid_quantity  EXCEPTION;  -- -20012
  e_insufficient_stock EXCEPTION; -- -20013
  e_invalid_coupon    EXCEPTION;  -- -20014
  e_invalid_payment   EXCEPTION;  -- -20015
  e_invalid_order     EXCEPTION;  -- -20020
  e_order_locked      EXCEPTION;  -- -20021
  e_negative_inventory EXCEPTION; -- -20040
  e_review_denied     EXCEPTION;  -- -20041
END qb_exceptions;
/

PROMPT ============================================================
PROMPT 7.2 Predefined + user-defined exception scenarios
PROMPT ============================================================
-- (a) NO_DATA_FOUND - invalid customer id
DECLARE
  v_name customer.name%TYPE;
BEGIN
  SELECT name INTO v_name FROM customer WHERE customer_id = 9999;
EXCEPTION
  WHEN NO_DATA_FOUND THEN
    DBMS_OUTPUT.PUT_LINE('Caught NO_DATA_FOUND for customer 9999.');
END;
/

-- (b) TOO_MANY_ROWS - ambiguous query handled safely
DECLARE
  v_price product.price%TYPE;
BEGIN
  SELECT price INTO v_price FROM product WHERE brand = 'Amul';  -- many rows
EXCEPTION
  WHEN TOO_MANY_ROWS THEN
    DBMS_OUTPUT.PUT_LINE('Caught TOO_MANY_ROWS (Amul has several products).');
END;
/

-- (c) DUP_VAL_ON_INDEX - duplicate email registration
BEGIN
  INSERT INTO customer (name, email, phone, password_hash)
  VALUES ('Duplicate Test','aarav@example.com','9999999999','x');
EXCEPTION
  WHEN DUP_VAL_ON_INDEX THEN
    DBMS_OUTPUT.PUT_LINE('Caught DUP_VAL_ON_INDEX: email already registered.');
    ROLLBACK;
END;
/

-- (d) Custom insufficient-stock check
DECLARE
  v_stock NUMBER; v_want CONSTANT NUMBER := 10;
BEGIN
  SELECT quantity INTO v_stock FROM inventory
   WHERE store_id = 3 AND product_id = 15;          -- only 8 in stock
  IF v_stock < v_want THEN
    RAISE_APPLICATION_ERROR(-20013,
      'INSUFFICIENT_STOCK: want ' || v_want || ', have ' || v_stock);
  END IF;
EXCEPTION
  WHEN OTHERS THEN
    DBMS_OUTPUT.PUT_LINE('Handled: ' || SQLERRM);
END;
/

PROMPT ============================================================
PROMPT 7.3 Invoice generator (procedure with exceptions + success path)
PROMPT ============================================================
CREATE OR REPLACE PROCEDURE print_invoice (p_order_id IN NUMBER)
IS
  CURSOR c_items IS
    SELECT p.product_name, oi.quantity, oi.unit_price,
           oi.quantity * oi.unit_price line_total
    FROM order_item oi JOIN product p ON p.product_id = oi.product_id
    WHERE oi.order_id = p_order_id;
  r_order orders%ROWTYPE;
  v_pay   payment%ROWTYPE;
BEGIN
  SELECT * INTO r_order FROM orders WHERE order_id = p_order_id;  -- may raise NO_DATA_FOUND
  SELECT * INTO v_pay    FROM payment WHERE order_id = p_order_id;

  DBMS_OUTPUT.PUT_LINE('======== QUICKBASKET INVOICE ========');
  DBMS_OUTPUT.PUT_LINE('Order ID : ' || r_order.order_id);
  DBMS_OUTPUT.PUT_LINE('Date     : ' || TO_CHAR(r_order.order_date,'DD-MON-YYYY'));
  DBMS_OUTPUT.PUT_LINE('-------------------------------------');
  FOR it IN c_items LOOP
    DBMS_OUTPUT.PUT_LINE(RPAD(it.product_name,28) ||
                         LPAD(it.quantity,3) || ' x ' ||
                         LPAD(it.unit_price,8) || ' = ' ||
                         LPAD(it.line_total,9));
  END LOOP;
  DBMS_OUTPUT.PUT_LINE('-------------------------------------');
  DBMS_OUTPUT.PUT_LINE('Subtotal : ' || r_order.subtotal);
  DBMS_OUTPUT.PUT_LINE('Discount : ' || r_order.discount);
  DBMS_OUTPUT.PUT_LINE('Delivery : ' || r_order.delivery_charge);
  DBMS_OUTPUT.PUT_LINE('TOTAL    : ' || r_order.total_amount ||
                       '  [' || v_pay.payment_mode || ' / ' ||
                       v_pay.payment_status || ']');
  DBMS_OUTPUT.PUT_LINE('=====================================');
EXCEPTION
  WHEN NO_DATA_FOUND THEN
    DBMS_OUTPUT.PUT_LINE('INVOICE ERROR: order ' || p_order_id ||
                         ' (or its payment) does not exist.');
  WHEN OTHERS THEN
    DBMS_OUTPUT.PUT_LINE('INVOICE ERROR: ' || SQLERRM);
END;
/

-- SUCCESS scenario
EXEC print_invoice(1001);

-- FAILURE scenario (order 9999 does not exist)
EXEC print_invoice(9999);

PROMPT Next: run 13_object_types.sql
