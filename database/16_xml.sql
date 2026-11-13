-- ============================================================================
-- QuickBasket | 16_xml.sql  (Task 11: XML DB implementation)
--   XMLType storage, DTD, XSD registration + validation, XPath, XQuery,
--   XML modification. (Requires Oracle XML DB - present in all editions.)
-- ============================================================================
SET SERVEROUTPUT ON SIZE UNLIMITED
SET LINESIZE 220

PROMPT ============================================================
PROMPT 11.1 Store an order as XMLType
PROMPT ============================================================
CREATE TABLE order_xml OF XMLTYPE;

INSERT INTO order_xml VALUES (XMLTYPE(
 '<order id="1001">
    <customer id="1"><name>Aarav Sharma</name><email>aarav@example.com</email></customer>
    <store id="1">QuickBasket Koregaon Park</store>
    <date>2026-10-02</date>
    <items>
      <item><product>Organic Apples 1kg</product><qty>1</qty><price>220.00</price></item>
      <item><product>Full Cream Milk 1L</product><qty>2</qty><price>66.00</price></item>
    </items>
    <total>406.60</total><status>DELIVERED</status>
  </order>'));
COMMIT;

PROMPT ============================================================
PROMPT 11.2 DTD (documented for the report; Oracle validates XML against
PROMPT      registered XSD - DTD shown here as the structural contract)
PROMPT ============================================================
PROMPT <?xml version="1.0"?>
PROMPT <!ELEMENT order (customer, store, date, items, total, status)>
PROMPT <!ATTLIST order id CDATA #REQUIRED>
PROMPT <!ELEMENT customer (name, email)>
PROMPT <!ATTLIST customer id CDATA #REQUIRED>
PROMPT <!ELEMENT store (#PCDATA)> <!ATTLIST store id CDATA #REQUIRED>
PROMPT <!ELEMENT date (#PCDATA)>
PROMPT <!ELEMENT items (item+)>
PROMPT <!ELEMENT item (product, qty, price)>
PROMPT <!ELEMENT product (#PCDATA)>
PROMPT <!ELEMENT qty (#PCDATA)>
PROMPT <!ELEMENT price (#PCDATA)>
PROMPT <!ELEMENT total (#PCDATA)>
PROMPT <!ELEMENT status (#PCDATA)>

PROMPT ============================================================
PROMPT 11.3 Register XSD + validate documents against it
PROMPT ============================================================
BEGIN
  DBMS_XMLSCHEMA.registerSchema(
    schemaurl => 'quickbasket-order.xsd',
    schemadoc => '<?xml version="1.0"?>
      <xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">
        <xs:element name="order">
          <xs:complexType>
            <xs:sequence>
              <xs:element name="customer">
                <xs:complexType>
                  <xs:sequence>
                    <xs:element name="name" type="xs:string"/>
                    <xs:element name="email" type="xs:string"/>
                  </xs:sequence>
                  <xs:attribute name="id" type="xs:integer" use="required"/>
                </xs:complexType>
              </xs:element>
              <xs:element name="store" type="xs:string"/>
              <xs:element name="date" type="xs:date"/>
              <xs:element name="items">
                <xs:complexType>
                  <xs:sequence>
                    <xs:element name="item" maxOccurs="unbounded">
                      <xs:complexType>
                        <xs:sequence>
                          <xs:element name="product" type="xs:string"/>
                          <xs:element name="qty" type="xs:positiveInteger"/>
                          <xs:element name="price" type="xs:decimal"/>
                        </xs:sequence>
                      </xs:complexType>
                    </xs:element>
                  </xs:sequence>
                </xs:complexType>
              </xs:element>
              <xs:element name="total" type="xs:decimal"/>
              <xs:element name="status" type="xs:string"/>
            </xs:sequence>
            <xs:attribute name="id" type="xs:integer" use="required"/>
          </xs:complexType>
        </xs:element>
      </xs:schema>',
    local => TRUE, gentypes => FALSE, genbean => FALSE, enablehierarchy => 1);
END;
/

-- schema-validated XMLType column (XSD enforced on insert)
CREATE TABLE order_xml_valid OF XMLTYPE
  XMLSCHEMA "quickbasket-order.xsd" ELEMENT "order";

-- valid insert
INSERT INTO order_xml_valid VALUES (XMLTYPE(
 '<order id="1002" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
         xsi:noNamespaceSchemaLocation="quickbasket-order.xsd">
    <customer id="2"><name>Priya Patel</name><email>priya@example.com</email></customer>
    <store>QuickBasket Adyar</store><date>2026-10-05</date>
    <items><item><product>Paneer 200g</product><qty>1</qty><price>82.00</price></item></items>
    <total>190.00</total><status>DELIVERED</status>
  </order>'));
COMMIT;

-- INVALID insert (qty must be positiveInteger -> rejected)
INSERT INTO order_xml_valid VALUES (XMLTYPE(
 '<order id="9999"><customer id="9"><name>X</name><email>x@x.com</email></customer>
  <store>S</store><date>2026-10-10</date>
  <items><item><product>P</product><qty>-1</qty><price>1.00</price></item></items>
  <total>1.00</total><status>PLACED</status></order>'));
PROMPT Expected: ORA-30937 / schema violation - document NOT stored
ROLLBACK;

PROMPT ============================================================
PROMPT 11.4 XPath retrieval - extract order items + customer details
PROMPT ============================================================
SELECT EXTRACTVALUE(VALUE(x),'/order/customer/name')   customer_name,
       EXTRACTVALUE(VALUE(x),'/order/customer/email')  email,
       EXTRACTVALUE(VALUE(x),'/order/total')           total,
       EXTRACT(VALUE(x),'/order/items/item')           item_nodes
FROM order_xml x;

-- every item line via XPath with * wildcard positions
SELECT EXTRACTVALUE(VALUE(x),'/order/customer/name') cust,
       EXTRACTVALUE(VALUE(i),'/item/product') product,
       EXTRACTVALUE(VALUE(i),'/item/qty')     qty,
       EXTRACTVALUE(VALUE(i),'/item/price')   price
FROM order_xml x,
     TABLE(XMLSEQUENCE(EXTRACT(VALUE(x),'/order/items/item'))) i;

PROMPT ============================================================
PROMPT 11.5 XQuery (XMLQuery with FLOWR)
PROMPT ============================================================
SELECT XMLQUERY(
  'for $i in /order/items/item
   where xs:decimal($i/price) > 50
   return <expensive>{$i/product/text()}</expensive>'
  PASSING VALUE(x) RETURNING CONTENT) expensive_items
FROM order_xml x;

-- aggregate with XQuery
SELECT XMLCAST(XMLQUERY('sum(/order/items/item/(qty * price))'
       PASSING VALUE(x) RETURNING CONTENT) AS NUMBER(10,2)) computed_total
FROM order_xml x;

PROMPT ============================================================
PROMPT 11.6 XML modification (updateXML) + re-retrieval
PROMPT ============================================================
UPDATE order_xml x
SET VALUE(x) = UPDATEXML(VALUE(x), '/order/status/text()', 'ARCHIVED')
WHERE EXTRACTVALUE(VALUE(x),'/order/@id') = '1001';

SELECT EXTRACTVALUE(VALUE(x),'/order/status') status FROM order_xml x;

PROMPT Next: run 17_roles_privileges.sql
