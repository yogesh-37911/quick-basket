-- ============================================================================
-- QuickBasket | 02_constraints_indexes.sql
-- Purpose : Performance indexes + ALTER TABLE demonstrations (Task 1)
-- ============================================================================
SET SERVEROUTPUT ON
SET LINESIZE 220

PROMPT ============================================================
PROMPT A. ALTER TABLE demonstrations (Task 1: DDL)
PROMPT ============================================================
-- 1. ADD a column (then drop it) - demonstrates ALTER ... ADD / DROP COLUMN
ALTER TABLE customer ADD (loyalty_points NUMBER DEFAULT 0);
PROMPT Added column customer.loyalty_points
DESC customer

ALTER TABLE customer DROP COLUMN loyalty_points;
PROMPT Dropped column customer.loyalty_points

-- 2. ADD CONSTRAINT on an existing table
ALTER TABLE review ADD CONSTRAINT ck_rev_len
  CHECK (comments IS NULL OR LENGTH(comments) >= 3);

-- 3. MODIFY column width
ALTER TABLE product MODIFY (description VARCHAR2(1000));
PROMPT Widened product.description to VARCHAR2(1000)

-- 4. DISABLE / ENABLE constraint demonstration
ALTER TABLE review DISABLE CONSTRAINT uq_rev_once;
PROMPT Disabled uq_rev_once (batch load scenario) ...
ALTER TABLE review ENABLE CONSTRAINT uq_rev_once;
PROMPT ... and re-enabled it.

PROMPT ============================================================
PROMPT B. Performance indexes (Task 1 DDL / Module 8 reports)
PROMPT ============================================================
CREATE INDEX idx_orders_cust       ON orders (customer_id);
CREATE INDEX idx_orders_date       ON orders (order_date);
CREATE INDEX idx_orders_status     ON orders (status);
CREATE INDEX idx_order_item_prod   ON order_item (product_id);
CREATE INDEX idx_inventory_prod    ON inventory (product_id);
CREATE INDEX idx_review_prod       ON review (product_id);
CREATE INDEX idx_osh_order         ON order_status_history (order_id, updated_date);
CREATE INDEX idx_product_cat       ON product (category_id);
CREATE INDEX idx_product_name      ON product (product_name);
CREATE INDEX idx_store_city        ON store (city);

-- Function-based index over a JSON attribute (Task 10 support: fast
-- brand searches inside product_specification.specification_json)
CREATE INDEX idx_pspec_brand ON product_specification
  (JSON_VALUE(specification_json, '$.brand'));

PROMPT All indexes created. Verify with:
SELECT index_name, table_name, index_type FROM user_indexes
WHERE table_name IN ('ORDERS','ORDER_ITEM','INVENTORY','REVIEW',
                     'PRODUCT','PRODUCT_SPECIFICATION','STORE')
ORDER BY table_name, index_name;

PROMPT Next: run 03_sample_data.sql
