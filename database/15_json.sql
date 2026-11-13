-- ============================================================================
-- QuickBasket | 15_json.sql  (Task 10: JSON in the database)
--   Works on 19c+ with CLOB + IS JSON (baseline used by 01/02/03).
-- ============================================================================
SET SERVEROUTPUT ON SIZE UNLIMITED
SET LINESIZE 220

PROMPT === 10.1 JSON is already validated at the DDL level ===
SELECT constraint_name, search_condition FROM user_constraints
WHERE table_name = 'PRODUCT_SPECIFICATION' AND constraint_type = 'C';

-- invalid document rejected (IS JSON CHECK fires)
INSERT INTO product_specification (product_id, specification_json)
VALUES (2, '{"brand": broken json');
PROMPT Expected: ORA-02290 CHECK constraint violated (not valid JSON)
ROLLBACK;

-- runtime validation function demo
SELECT CASE WHEN :doc IS JSON THEN 'valid' ELSE 'invalid' END FROM dual;
PROMPT (Bind a doc in SQL Developer, e.g. '{"a":1}')

PROMPT === 10.2 Retrieve JSON attributes (JSON_VALUE / JSON_QUERY) ===
SELECT product_id,
       JSON_VALUE(specification_json,'$.brand')                     brand,
       JSON_VALUE(specification_json,'$.weight')                    weight,
       JSON_VALUE(specification_json,'$.origin')                    origin,
       JSON_VALUE(specification_json,'$.attributes.organic')        is_organic,
       JSON_QUERY (specification_json,'$.tags')                     tags
FROM product_specification;

PROMPT === 10.3 Search products using JSON attributes ===
SELECT product_id, JSON_VALUE(specification_json,'$.brand') brand
FROM product_specification
WHERE JSON_EXISTS(specification_json,'$.attributes.organic');
PROMPT (Organic products only - uses idx_pspec_brand / JSON index)

SELECT product_id FROM product_specification
WHERE JSON_VALUE(specification_json,'$.origin') = 'Kashmir';

PROMPT === 10.4 JSON_TABLE: flatten specs into relational rows ===
SELECT jt.*
FROM product_specification ps,
     JSON_TABLE(ps.specification_json, '$'
       COLUMNS (brand      VARCHAR2(80)  PATH '$.brand',
                weight     VARCHAR2(20)  PATH '$.weight',
                tag        VARCHAR2(30)  FORMAT JSON PATH '$.tags[*]'
                NESTED PATH '$.tags[*]' COLUMNS (tag_name VARCHAR2(30) PATH '$'))) jt;

PROMPT === 10.5 Update individual JSON attributes ===
UPDATE product_specification
SET specification_json = JSON_MERGEPATCH(
      specification_json, '{"attributes":{"fresh":true,"new_launch":true}}')
WHERE product_id = 1;

SELECT JSON_VALUE(specification_json,'$.attributes.new_launch') new_flag
FROM product_specification WHERE product_id = 1;

-- targeted JSON_TRANSFORM (19c+)
UPDATE product_specification
SET specification_json = JSON_TRANSFORM(
      specification_json, SET '$.origin' = 'Kashmir Valley')
WHERE product_id = 1;

PROMPT === 10.6 Customer preferences JSON (MODULE 1 column) ===
UPDATE customer SET preferences_json =
 '{"preferred_category":"Fruits","diet":"vegetarian","allergies":["peanut"]}'
WHERE customer_id = 3;

SELECT name, JSON_VALUE(preferences_json,'$.diet') diet,
       JSON_QUERY(preferences_json,'$.allergies') allergies
FROM customer WHERE customer_id = 3;

PROMPT === 10.7 Delivery instructions JSON (MODULE 4 column) ===
UPDATE orders SET delivery_instructions_json =
 '{"leave_at_door":true,"guard_phone":"9822001100","note":"Ring twice"}'
WHERE order_id = 1012;

SELECT order_id,
       JSON_VALUE(delivery_instructions_json,'$.guard_phone') guard,
       JSON_VALUE(delivery_instructions_json,'$.note') note
FROM orders WHERE order_id = 1012;

PROMPT Next: run 16_xml.sql
