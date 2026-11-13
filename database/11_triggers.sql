-- ============================================================================
-- QuickBasket | 11_triggers.sql  (Task 6/7: triggers)
-- ============================================================================
SET SERVEROUTPUT ON SIZE UNLIMITED
SET LINESIZE 220

PROMPT === T1. Audit trigger: every status change lands in ORDER_STATUS_HISTORY ===
CREATE OR REPLACE TRIGGER trg_osh_after_status_change
AFTER UPDATE OF status ON orders
FOR EACH ROW
WHEN (OLD.status <> NEW.status)
BEGIN
  INSERT INTO order_status_history (order_id, status, updated_by)
  VALUES (:NEW.order_id, :NEW.status,
          COALESCE(SYS_CONTEXT('USERENV','CLIENT_IDENTIFIER'),
                   SYS_CONTEXT('USERENV','OS_USER'),'DB_USER'));
END;
/

PROMPT === T2. Guard trigger: inventory can NEVER go below zero ===
CREATE OR REPLACE TRIGGER trg_inventory_no_negative
BEFORE INSERT OR UPDATE OF quantity ON inventory
FOR EACH ROW
BEGIN
  IF :NEW.quantity < 0 THEN
    RAISE_APPLICATION_ERROR(-20040,'INVENTORY_CANNOT_BE_NEGATIVE');
  END IF;
END;
/

-- negative-quantity demo (must fail, base table unchanged)
UPDATE inventory SET quantity = -5 WHERE inventory_id = 1;
PROMPT Expected: ORA-20040 INVENTORY_CANNOT_BE_NEGATIVE

PROMPT === T3. Review rule: only customers who PURCHASED may review ===
CREATE OR REPLACE TRIGGER trg_review_purchase_only
BEFORE INSERT ON review
FOR EACH ROW
DECLARE
  v_bought NUMBER;
BEGIN
  SELECT COUNT(*) INTO v_bought
    FROM order_item oi JOIN orders o ON o.order_id = oi.order_id
   WHERE o.customer_id = :NEW.customer_id
     AND oi.product_id = :NEW.product_id
     AND o.status <> 'CANCELLED';
  IF v_bought = 0 THEN
    RAISE_APPLICATION_ERROR(-20041,'REVIEW_NOT_ALLOWED: PRODUCT_NOT_PURCHASED');
  END IF;
END;
/

-- valid review (customer 1 bought product 26 in order 1015)
INSERT INTO review (customer_id, product_id, rating, comments)
VALUES (1, 26, 5, 'Pomegranates were juicy and fresh');
PROMPT Valid review inserted.

-- invalid review (customer 15 never bought product 1)
INSERT INTO review (customer_id, product_id, rating, comments)
VALUES (15, 1, 1, 'Fake review attempt');
PROMPT Expected: ORA-20041 REVIEW_NOT_ALLOWED

PROMPT === T4. Keep coupon.used_count honest when orders are cancelled ===
CREATE OR REPLACE TRIGGER trg_coupon_restore_on_cancel
AFTER UPDATE OF status ON orders
FOR EACH ROW
WHEN (OLD.status <> 'CANCELLED' AND NEW.status = 'CANCELLED')
BEGIN
  UPDATE coupon SET used_count = GREATEST(used_count - 1, 0)
   WHERE coupon_id IN (SELECT coupon_id FROM order_coupon
                        WHERE order_id = :NEW.order_id);
END;
/

PROMPT === T5. Timestamp trigger: payment paid_date auto-set on SUCCESS ===
CREATE OR REPLACE TRIGGER trg_payment_paid_date
BEFORE UPDATE OF payment_status ON payment
FOR EACH ROW
WHEN (NEW.payment_status = 'SUCCESS' AND (OLD.payment_status IS NULL OR OLD.payment_status <> 'SUCCESS'))
BEGIN
  :NEW.paid_date := SYSDATE;
END;
/

-- Verify triggers are enabled
SELECT trigger_name, status FROM user_triggers
WHERE trigger_name LIKE 'TRG_%' ORDER BY trigger_name;

PROMPT Next: run 12_exceptions.sql
