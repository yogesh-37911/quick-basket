-- ============================================================================
-- QuickBasket | 17_roles_privileges.sql  (Task 1 DCL + security)
--   Run as a DBA-privileged user (SYSTEM) or as schema owner where noted.
-- ============================================================================
SET SERVEROUTPUT ON SIZE UNLIMITED
SET LINESIZE 220

PROMPT ============================================================
PROMPT Roles mirror the application roles (ADMIN / STORE_MANAGER /
PROMPT DELIVERY_PARTNER / report reader). Create as DBA:
PROMPT ============================================================
-- Connect:  sqlplus system/<password>@//localhost:1521/FREEPDB1
-- CREATE ROLE qb_admin;
-- CREATE ROLE qb_store_manager;
-- CREATE ROLE qb_delivery_partner;
-- CREATE ROLE qb_report_reader;

-- As schema owner (qb_app):
GRANT SELECT, INSERT, UPDATE, DELETE ON customer        TO qb_admin;
GRANT SELECT, INSERT, UPDATE, DELETE ON product         TO qb_admin;
GRANT SELECT, INSERT, UPDATE, DELETE ON category        TO qb_admin;
GRANT SELECT, INSERT, UPDATE, DELETE ON store           TO qb_admin;
GRANT SELECT, INSERT, UPDATE, DELETE ON vendor          TO qb_admin;
GRANT SELECT, INSERT, UPDATE, DELETE ON inventory       TO qb_admin;
GRANT SELECT, INSERT, UPDATE           ON orders        TO qb_admin;
GRANT SELECT                           ON payment       TO qb_admin;
GRANT SELECT, INSERT, UPDATE           ON delivery_partner TO qb_admin;
GRANT SELECT, INSERT, UPDATE, DELETE   ON coupon        TO qb_admin;

-- Store managers: read inventory/orders for ANY store, write only their own
-- (enforced by the Flask layer using app_user.ref_id = store_id)
GRANT SELECT ON store      TO qb_store_manager;
GRANT SELECT, UPDATE (quantity, reorder_level) ON inventory TO qb_store_manager;
GRANT SELECT ON orders     TO qb_store_manager;
GRANT SELECT ON order_item TO qb_store_manager;
GRANT SELECT ON product    TO qb_store_manager;

-- Delivery partners: see their deliveries, update delivery status
GRANT SELECT ON delivery   TO qb_delivery_partner;
GRANT UPDATE (delivery_status, delivered_date) ON delivery TO qb_delivery_partner;
GRANT SELECT ON orders     TO qb_delivery_partner;

-- Report reader: read-only analytics (MINIMUM privilege principle)
GRANT SELECT ON orders     TO qb_report_reader;
GRANT SELECT ON order_item TO qb_report_reader;
GRANT SELECT ON product    TO qb_report_reader;
GRANT SELECT ON customer   TO qb_report_reader;
GRANT SELECT ON store      TO qb_report_reader;

PROMPT === Demonstrate GRANT + REVOKE cycle ===
-- Grant then immediately revoke a sensitive privilege (audit demo)
GRANT DELETE ON orders TO qb_report_reader;
PROMPT Granted DELETE ON orders to qb_report_reader (temporary) ...
REVOKE DELETE ON orders FROM qb_report_reader;
PROMPT ... REVOKE executed. Report reader is SELECT-only again.

-- Inspect effective privileges
SELECT * FROM user_tab_privs WHERE grantee LIKE 'QB_%' ORDER BY grantee, table_name;

PROMPT ============================================================
PROMPT TCL recap (Task 1): each GRANT/REVOKE above auto-commits.
PROMPT Application transactions in 04/09 use explicit COMMIT / ROLLBACK /
PROMPT SAVEPOINT - DCL statements themselves cannot be rolled back.
PROMPT ============================================================

PROMPT Next: run 18_reports.sql
