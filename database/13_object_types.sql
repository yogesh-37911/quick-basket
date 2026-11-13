-- ============================================================================
-- QuickBasket | 13_object_types.sql  (Task 8: object-relational features)
--   Object types with structured attributes + member methods, object tables,
--   object references (REF), object attribute updates.
-- ============================================================================
SET SERVEROUTPUT ON SIZE UNLIMITED
SET LINESIZE 220

PROMPT ============================================================
PROMPT 8.1 Address_Type - structured attribute (vs flat relational columns)
PROMPT   Relational way : street/city/pincode as 3 separate columns (ADDRESS).
PROMPT   Object way     : one Address_Type attribute with its own methods.
PROMPT ============================================================
CREATE OR REPLACE TYPE address_type AS OBJECT (
  street    VARCHAR2(200),
  city      VARCHAR2(50),
  pincode   VARCHAR2(10),
  MEMBER FUNCTION formatted RETURN VARCHAR2,
  MEMBER FUNCTION is_metro RETURN BOOLEAN
);
/

CREATE OR REPLACE TYPE BODY address_type AS
  MEMBER FUNCTION formatted RETURN VARCHAR2 IS
  BEGIN RETURN street || ', ' || city || ' - ' || pincode; END;
  MEMBER FUNCTION is_metro RETURN BOOLEAN IS
  BEGIN RETURN city IN ('Mumbai','Pune','Bengaluru','Chennai','Kolkata','Delhi'); END;
END;
/

PROMPT === 8.2 Product_Specification_Type ===
CREATE OR REPLACE TYPE product_specification_type AS OBJECT (
  brand      VARCHAR2(80),
  weight     VARCHAR2(20),
  origin     VARCHAR2(50),
  attributes VARCHAR2(200)    -- reserved for XML/JSON compare (script 15/16)
);
/

PROMPT === 8.3 Customer_Type (uses Address_Type as structured attribute) ===
CREATE OR REPLACE TYPE customer_type AS OBJECT (
  customer_id  NUMBER,
  name         VARCHAR2(100),
  email        VARCHAR2(150),
  phone        VARCHAR2(15),
  home_address REF address_type,          -- object reference
  MEMBER FUNCTION display_label RETURN VARCHAR2
);
/

CREATE OR REPLACE TYPE BODY customer_type AS
  MEMBER FUNCTION display_label RETURN VARCHAR2 IS
  BEGIN RETURN name || ' <' || email || '>'; END;
END;
/

PROMPT === 8.4 Product_Type (NOT FINAL -> subtypes in script 14) ===
CREATE OR REPLACE TYPE product_type AS OBJECT (
  product_id   NUMBER,
  product_name VARCHAR2(150),
  price        NUMBER(10,2),
  spec         product_specification_type,
  MAP MEMBER FUNCTION sort_key RETURN NUMBER,
  MEMBER FUNCTION gst_price RETURN NUMBER
) NOT FINAL;
/

CREATE OR REPLACE TYPE BODY product_type AS
  MAP MEMBER FUNCTION sort_key RETURN NUMBER IS BEGIN RETURN product_id; END;
  MEMBER FUNCTION gst_price RETURN NUMBER IS
  BEGIN RETURN ROUND(price * 1.05, 2); END;      -- 5% GST on groceries
END;
/

PROMPT ============================================================
PROMPT 8.5 Object tables + REF wiring
PROMPT ============================================================
CREATE TABLE address_obj OF address_type;
CREATE TABLE customer_obj OF customer_type;
CREATE TABLE product_obj OF product_type;

-- insert structured objects
INSERT INTO address_obj VALUES
 (address_type('221 MG Road, Flat 4B','Pune','411001'));
INSERT INTO address_obj VALUES
 (address_type('88 Anna Nagar','Chennai','600040'));

INSERT INTO customer_obj VALUES (
 customer_type(1,'Aarav Sharma','aarav@example.com','9810010001',
  (SELECT REF(a) FROM address_obj a WHERE a.pincode = '411001')));
INSERT INTO customer_obj VALUES (
 customer_type(2,'Priya Patel','priya@example.com','9810010002',
  (SELECT REF(a) FROM address_obj a WHERE a.pincode = '600040')));

INSERT INTO product_obj VALUES (
 product_type(1,'Organic Apples 1kg',220.00,
  product_specification_type('FarmFresh','1 kg','Kashmir')));
INSERT INTO product_obj VALUES (
 product_type(16,'Basmati Rice 5kg',649.00,
  product_specification_type('India Gate','5 kg','Punjab')));
COMMIT;

PROMPT === 8.6 Retrieval: dereference REF, call object methods ===
SELECT c.name, c.display_label() label,
       DEREF(c.home_address).formatted() address,
       CASE WHEN DEREF(c.home_address).is_metro() THEN 'METRO' ELSE 'NON-METRO' END city_class
FROM customer_obj c;

SELECT p.product_name, p.price, p.spec.brand, p.spec.origin,
       p.gst_price() price_with_gst
FROM product_obj p ORDER BY p;      -- uses MAP member for ordering

PROMPT === 8.7 Update object attributes ===
UPDATE product_obj p SET p.price = 235.00 WHERE p.product_id = 1;
UPDATE product_obj p SET p.spec.origin = 'Himachal' WHERE p.product_id = 1;
SELECT p.product_name, p.price, p.spec.origin FROM product_obj p WHERE p.product_id = 1;

PROMPT ============================================================
PROMPT 8.8 Object views over relational tables (bridge OR + relational)
PROMPT ============================================================
CREATE OR REPLACE VIEW product_ov OF product_type
WITH OBJECT IDENTIFIER (product_id) AS
SELECT product_id, product_name, price,
       product_specification_type(brand, NULL, NULL)
FROM product;

SELECT product_name, price, gst_price() FROM product_ov WHERE ROWNUM <= 5;

PROMPT Next: run 14_inheritance_collections.sql
