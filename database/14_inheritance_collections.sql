-- ============================================================================
-- QuickBasket | 14_inheritance_collections.sql  (Task 9)
--   Oracle OBJECT-TYPE inheritance (NOT PostgreSQL-style table inheritance)
--   + VARRAY collection type + tag searches.
-- ============================================================================
SET SERVEROUTPUT ON SIZE UNLIMITED
SET LINESIZE 220

PROMPT ============================================================
PROMPT 9.1 Collection type first (needed by the subtypes)
PROMPT ============================================================
CREATE OR REPLACE TYPE string_varray AS VARRAY(10) OF VARCHAR2(30);
/

PROMPT ============================================================
PROMPT 9.2 Subtype: Perishable_Product_Type UNDER Product_Type
PROMPT   NOTE: Oracle implements inheritance at the OBJECT TYPE level via
PROMPT   UNDER (single inheritance). PostgreSQL-style table inheritance does
PROMPT   NOT exist in Oracle - this script demonstrates the real Oracle way.
PROMPT ============================================================
CREATE OR REPLACE TYPE perishable_product_type UNDER product_type (
  shelf_life_days NUMBER,
  storage_temp_c  NUMBER(4,1),
  tags            string_varray,
  OVERRIDING MEMBER FUNCTION gst_price RETURN NUMBER
);
/

CREATE OR REPLACE TYPE BODY perishable_product_type AS
  OVERRIDING MEMBER FUNCTION gst_price RETURN NUMBER IS
  BEGIN RETURN ROUND(price * 1.00, 2); END;   -- fresh produce: 0% GST
END;
/

CREATE OR REPLACE TYPE nonperishable_product_type UNDER product_type (
  mfg_date      DATE,
  warranty_days NUMBER,
  tags          string_varray,
  OVERRIDING MEMBER FUNCTION gst_price RETURN NUMBER
);
/

CREATE OR REPLACE TYPE BODY nonperishable_product_type AS
  OVERRIDING MEMBER FUNCTION gst_price RETURN NUMBER IS
  BEGIN RETURN ROUND(price * 1.18, 2); END;   -- packaged goods: 18% GST
END;
/

PROMPT ============================================================
PROMPT 9.3 Object table stores parent + both subtypes
PROMPT ============================================================
CREATE TABLE product_hierarchy OF product_type;

INSERT INTO product_hierarchy VALUES (
 product_type(6,'Tomatoes Hybrid 1kg',32.00,
              product_specification_type('DesiFarm','1 kg','Nashik')));
INSERT INTO product_hierarchy VALUES (
 perishable_product_type(11,'Full Cream Milk 1L',66.00,
              product_specification_type('Amul','1 L','Anand'),
              7, 4.0, string_varray('fresh','local')));
INSERT INTO product_hierarchy VALUES (
 perishable_product_type(24,'Whole Wheat Bread 400g',48.00,
              product_specification_type('Modern','400 g','Mumbai'),
              4, 25.0, string_varray('fresh','best_seller')));
INSERT INTO product_hierarchy VALUES (
 nonperishable_product_type(16,'Basmati Rice 5kg',649.00,
              product_specification_type('India Gate','5 kg','Punjab'),
              DATE '2026-08-01', 365, string_varray('local','best_seller')));
INSERT INTO product_hierarchy VALUES (
 nonperishable_product_type(29,'Shampoo 340ml',210.00,
              product_specification_type('Organic','340 ml','Haryana'),
              DATE '2026-09-15', 720, string_varray('local')));
COMMIT;

PROMPT === 9.4 Polymorphic retrieval: parent row + subtype rows together ===
SELECT TREAT(VALUE(p) AS product_type).product_name name,
       TREAT(VALUE(p) AS product_type).gst_price() gst_incl
FROM product_hierarchy p;

PROMPT === 9.5 VALUE() + TREAT to reach subtype-only attributes ===
SELECT TREAT(VALUE(p) AS perishable_product_type).product_name,
       TREAT(VALUE(p) AS perishable_product_type).shelf_life_days,
       TREAT(VALUE(p) AS perishable_product_type).storage_temp_c
FROM product_hierarchy p
WHERE VALUE(p) IS OF (perishable_product_type);

PROMPT === 9.6 ONLY queries: parent rows EXCLUDING all subtypes ===
SELECT VALUE(p).product_name FROM product_hierarchy p
WHERE VALUE(p) IS OF (ONLY product_type);
PROMPT (Expected: just Tomatoes - the plain product_type row)

PROMPT === 9.7 IS OF: everything EXCEPT perishables ===
SELECT TREAT(VALUE(p) AS product_type).product_name
FROM product_hierarchy p
WHERE VALUE(p) IS OF (nonperishable_product_type);

PROMPT ============================================================
PROMPT 9.8 Search products by collection element (tags VARRAY)
PROMPT ============================================================
SELECT TREAT(VALUE(p) AS product_type).product_name,
       TREAT(VALUE(p) AS product_type).price
FROM product_hierarchy p
WHERE 'best_seller' MEMBER OF TREAT(VALUE(p) AS product_type).tags;
PROMPT Note: tags lives on the subtypes; cast via TREAT when needed:

SELECT p.product_name, p.tags
FROM product_hierarchy p
WHERE 'fresh' MEMBER OF TREAT(VALUE(p) AS perishable_product_type).tags;

PROMPT Next: run 15_json.sql
