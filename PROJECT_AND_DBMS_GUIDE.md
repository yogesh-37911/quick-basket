# QuickBasket Project and DBMS Guide

This guide explains how the application is organized, how data moves through it, and how the database coursework is demonstrated. The live web application uses Flask and can use SQLite for local development or Oracle when a reachable Oracle database is configured; the numbered SQL scripts are written for Oracle.

## 1. Project at a glance

QuickBasket is a grocery ordering and delivery demo. Customers browse products, manage a basket, place orders, and follow delivery status. Staff use administrator, store-manager, and delivery-partner screens to manage catalogue data, inventory, orders, and deliveries.

| Area | Implementation |
|---|---|
| Web server | Python 3 and Flask |
| Page rendering | Jinja2 templates rendered by Flask |
| Browser UI | HTML, Bootstrap, Font Awesome, Chart.js, custom CSS, and vanilla JavaScript |
| Application database access | Direct SQL through wrappers in `database.py`; there is no ORM |
| Local database | SQLite file named `quickbasket_dev.db`, initialized and seeded by Python |
| Coursework database | Oracle 19c or newer, using the numbered scripts in `database/` |
| Demo payments | Simulated UPI, card, and COD state changes; no real payment gateway |
| Tests | pytest, run with `python -m pytest -q` |

## 2. Start and test the application

From PowerShell:

```powershell
Set-Location .\quickbasket
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
python app.py
```

Open `http://127.0.0.1:5000`. Run the test suite from the same directory with:

```powershell
python -m pytest -q
```

`pytest` is a test dependency but is not listed in the runtime `requirements.txt`; install it separately if needed.

The SQLite demo accounts are documented in [README.md](./README.md). Their demo passwords apply to the generated SQLite database. The Oracle sample-data script uses placeholder password hashes, so those passwords do not work in Oracle without replacing the placeholders with valid Werkzeug hashes.

## 3. How a request reaches the database

1. `app.py` creates the Flask app, loads settings, initializes the selected database, and registers the route blueprints.
2. A route in `routes/` receives the HTTP request and checks the user's session/role when required.
3. The route calls `get_db()` from `database.py`. The returned wrapper provides a common cursor interface and returns fetched rows as dictionaries.
4. Simple feature rules live in the route; reusable order and inventory operations live in `services/`.
5. Writes explicitly call `commit()`. Error paths generally call `rollback()`. The connection context closes/releases the connection on exit.
6. The route passes results to a Jinja template in `templates/`, or returns JSON for a small browser-side request.

For example, checkout gathers cart rows, calls `place_order_transaction`, and clears the cart after a successful transaction. The fallback implementation checks active products and stock, calculates totals, inserts the order and line items, deducts inventory, records a pending payment, writes order history, and commits. If the operation fails, it rolls back. The Oracle path calls the `PLACE_ORDER` stored procedure.

## 4. File and folder map

### Top-level files

| File | What it is for |
|---|---|
| [app.py](./app.py) | Flask application factory, blueprint registration, global template context, currency/status filters, error pages, and the local development server entry point. |
| [config.py](./config.py) | Reads `.env` settings for the Flask secret, Oracle connection, and whether development fallback is allowed. |
| [database.py](./database.py) | Selects Oracle or SQLite; wraps connections/cursors; creates the SQLite schema and demo seed data. |
| [requirements.txt](./requirements.txt) | Runtime packages: Flask, python-oracledb, python-dotenv, Werkzeug, and qrcode. |
| `.env` | Private local configuration. It is intentionally ignored by Git; do not commit it. |
| [.env.example](./.env.example) | Template for local environment settings. Its example values are not production credentials. |
| [.gitignore](./.gitignore) | Excludes `.env`, local databases, Python/test caches, virtual environments, and Vercel metadata from Git. |
| [README.md](./README.md) | Short project introduction, setup/run instructions, demo accounts, and Oracle script setup. |
| [PROJECT_AND_DBMS_GUIDE.md](./PROJECT_AND_DBMS_GUIDE.md) | This expanded project and database study guide. |

### Python application packages

| Path | Responsibility |
|---|---|
| `routes/__init__.py` | Session-based decorators for customers, administrators, store managers, and delivery partners. |
| `routes/auth.py` | Customer registration/login/logout and staff login/logout. Password hashes use Werkzeug. |
| `routes/customer.py` | Customer profile and delivery-address operations. |
| `routes/products.py` | Home page, catalogue filters/sorting, product details, JSON specifications, reviews display, and search JSON. |
| `routes/cart.py` | Cart creation, item add/update/remove, coupon application, and cart-count JSON. |
| `routes/orders.py` | Checkout, order placement, order history/details, cancellation, confirmation, and tracking. |
| `routes/payments.py` | Demo payment page and simulated payment processing. The generated UPI QR is non-payable; card fields are not saved. |
| `routes/admin.py` | Admin dashboard/analytics and management screens for customers, products, categories, vendors, stores, inventory, orders, payments, partners, coupons, and reports. |
| `routes/store.py` | Store-manager dashboard, store inventory/products, order details, and order-status updates. |
| `routes/delivery.py` | Delivery-partner dashboard, delivery details/history, and delivery-status updates. |
| `routes/reviews.py` | Accepts a review only after checking that the signed-in customer has a non-cancelled order containing that product. |
| `services/order_service.py` | Delivery-fee and coupon rules; SQLite order/cancel implementations; Oracle stored-procedure calls; order status transitions. |
| `services/inventory_service.py` | Stock lookup, low-stock lookup, and quantity updates with a non-negative guard. |
| `services/payment_service.py` | Demo payment status/paid-date update; it does not connect to a payment provider. |

### Browser files and templates

- `templates/base.html` supplies the shared navigation, flash messages, footer, and CDN references for Bootstrap 5, Font Awesome, and Chart.js.
- `templates/index.html` renders the storefront home page.
- `templates/auth/` contains customer and staff login/registration pages.
- `templates/customer/` contains the profile and address pages.
- `templates/products/` contains the catalogue, category list, and product detail/review pages.
- `templates/cart/` contains the basket and checkout pages.
- `templates/orders/` contains order history, confirmation, tracking, detail, and demo-payment pages.
- `templates/admin/` contains the admin base layout and the dashboard/management pages.
- `templates/store/` and `templates/delivery/` contain the store-manager and delivery-partner portals.
- `static/css/style.css` provides the custom responsive styling.
- `static/js/main.js` handles AJAX add-to-cart, cart badge refresh, toast notifications, and navbar search suggestions.

### Tests

`tests/test_auth.py`, `test_products.py`, `test_cart.py`, `test_orders.py`, and `test_inventory.py` cover the main existing flows. `test_admin_management.py` covers adding categories, vendors, and stores. `test_checkout_payment.py` covers payment-method display, the random demo QR, card simulation without storing card details, and COD. The recent route tests use a temporary SQLite database.

## 5. Database configuration and behavior

`config.py` loads environment variables through `python-dotenv`. `database.py` first tries to connect to Oracle when `python-oracledb` is installed and the configured DSN is reachable. If that does not work and fallback is enabled, it uses SQLite. If fallback is disabled, an Oracle connection failure is raised instead of silently choosing SQLite.

The Oracle wrapper uses a session pool (configured for 2 to 10 connections). The SQLite fallback opens `quickbasket_dev.db` beside `database.py`, turns on SQLite foreign-key enforcement, creates the schema, and inserts sample rows. The seed initializer skips reinitialization when the database file already exists and is larger than 10 KB; changing seed code is therefore not a migration mechanism for an existing local database.

The fallback cursor performs only a small set of Oracle-to-SQLite query substitutions (for example `NVL`, `SYSDATE`, `DUAL`, and a basic `ROWNUM` limit). It is not a general Oracle SQL translator. The advanced Oracle coursework scripts are not executed by the SQLite-only application.

### Local database versus Vercel

The local SQLite file is useful for development, but it is not durable storage for a serverless deployment. Vercel does not guarantee persistence of application-local file writes between function invocations or deployments. For persistent hosted data, configure an external database and point the application at it. This repository does not currently include Vercel deployment configuration.

## 6. The relational model

The base Oracle DDL in `01_create_tables.sql` defines 21 relational tables. The SQLite schema in `database.py` mirrors the main application tables. The model separates people, catalogue, stock, carts, orders, payments, and delivery data rather than storing an entire purchase in one row.

### Main entities and why they are separate

| Domain | Tables | Purpose |
|---|---|---|
| Customers and staff | `customer`, `address`, `app_user` | Customer identity and multiple addresses; separate staff login/role records. `app_user.ref_id` is a role-dependent reference to a store or delivery partner, not a declared foreign key. |
| Supply and catalogue | `vendor`, `store`, `category`, `product`, `product_specification` | Vendors supply stores; products are categorized; one optional JSON specification row can hold flexible product attributes. Categories can refer to a parent category. |
| Stock | `inventory` | Resolves the many-to-many relation between stores and products and stores quantity/reorder level per store-product pair. `(store_id, product_id)` is unique. |
| Shopping | `cart`, `cart_item`, `coupon` | One cart per customer, multiple product lines per cart, and coupon definitions. `cart_item` uses `(cart_id, product_id)` as its primary key. |
| Order history | `orders`, `order_item`, `order_status_history`, `order_coupon` | `orders` is the header; `order_item` contains the products/quantities and a price snapshot; history records status changes; `order_coupon` records the applied discount. |
| Payments and refunds | `payment`, `refund` | One payment record per order, with mode/status/amount; refunds refer to a payment. Card number/CVV fields are not part of the schema. |
| Fulfillment and feedback | `delivery_partner`, `delivery`, `review` | Delivery assignment/status and customer product reviews. A review is unique per customer-product pair. |

### Relationship diagram

<!-- mermaid-checked: every attribute is `<type> <name> [<key>] ["<description>"]` with at most one of PK/FK/UK, no \n in descriptions, no {} in descriptions, every relationship label is double-quoted -->
```mermaid
erDiagram
    CUSTOMER ||--o{ ADDRESS : "has"
    VENDOR ||--o{ STORE : "supplies"
    ADDRESS o|--o{ STORE : "optional location"
    CATEGORY o|--o{ CATEGORY : "parent of"
    CATEGORY ||--o{ PRODUCT : "classifies"
    PRODUCT ||--o| PRODUCT_SPECIFICATION : "has optional specification"
    STORE ||--o{ INVENTORY : "stocks"
    PRODUCT ||--o{ INVENTORY : "stocked as"
    CUSTOMER ||--o| CART : "owns"
    CART ||--o{ CART_ITEM : "contains"
    PRODUCT ||--o{ CART_ITEM : "selected as"
    CUSTOMER ||--o{ ORDERS : "places"
    STORE ||--o{ ORDERS : "fulfills"
    ADDRESS o|--o{ ORDERS : "optional destination"
    ORDERS ||--o{ ORDER_ITEM : "contains"
    PRODUCT ||--o{ ORDER_ITEM : "ordered as"
    ORDERS ||--o| PAYMENT : "has"
    PAYMENT ||--o{ REFUND : "may have"
    ORDERS ||--o| DELIVERY : "ships as"
    DELIVERY_PARTNER o|--o{ DELIVERY : "may handle"
    CUSTOMER ||--o{ REVIEW : "writes"
    PRODUCT ||--o{ REVIEW : "receives"
    ORDERS ||--o{ ORDER_STATUS_HISTORY : "records"
    ORDERS ||--o{ ORDER_COUPON : "uses"
    COUPON ||--o{ ORDER_COUPON : "applied through"

    CUSTOMER {
        int customer_id PK
        string name
        string email UK
        string phone UK
        string password_hash
        json preferences_json
    }
    ADDRESS {
        int address_id PK
        int customer_id FK
        string street
        string city
        string pincode
    }
    VENDOR {
        int vendor_id PK
        string vendor_name UK
    }
    STORE {
        int store_id PK
        int vendor_id FK
        int address_id FK
        string city
    }
    CATEGORY {
        int category_id PK
        int parent_category_id FK
        string category_name
    }
    PRODUCT {
        int product_id PK
        int category_id FK
        string product_name
        decimal price
    }
    PRODUCT_SPECIFICATION {
        int specification_id PK
        int product_id FK "unique; one optional row per product"
        json specification_json
    }
    INVENTORY {
        int inventory_id PK
        int store_id FK
        int product_id FK
        int quantity
        int reorder_level
    }
    CART {
        int cart_id PK
        int customer_id FK "unique; one cart per customer"
    }
    CART_ITEM {
        int cart_id PK "composite PK; also FK to CART"
        int product_id PK "composite PK; also FK to PRODUCT"
        int quantity
    }
    ORDERS {
        int order_id PK
        int customer_id FK
        int store_id FK
        int address_id FK
        decimal total_amount
        string status
    }
    ORDER_ITEM {
        int order_id PK "composite PK; also FK to ORDERS"
        int product_id PK "composite PK; also FK to PRODUCT"
        int quantity
        decimal unit_price
    }
    PAYMENT {
        int payment_id PK
        int order_id FK "unique; at most one payment per order"
        string payment_mode
        string payment_status
    }
    REFUND {
        int refund_id PK
        int payment_id FK
        decimal amount
        string refund_status
    }
    DELIVERY_PARTNER {
        int partner_id PK
        string name
        string phone UK
    }
    DELIVERY {
        int delivery_id PK
        int order_id FK "unique; at most one delivery per order"
        int partner_id FK
        string delivery_status
    }
    REVIEW {
        int review_id PK
        int customer_id FK "unique with product_id"
        int product_id FK "unique with customer_id"
        int rating
    }
    COUPON {
        int coupon_id PK
        string coupon_code UK
        string discount_type
        decimal discount_value
    }
    ORDER_COUPON {
        int order_id PK "composite PK; also FK to ORDERS"
        int coupon_id PK "composite PK; also FK to COUPON"
        decimal discount_applied
    }
    ORDER_STATUS_HISTORY {
        int history_id PK
        int order_id FK
        string status
        string updated_by
    }
    APP_USER {
        int user_id PK
        string username UK
        string role
        int ref_id "role-dependent reference; no FK constraint"
    }
```

The diagram shows the declared relational links. `APP_USER.ref_id` is intentionally not drawn as a relationship because it can refer to different tables depending on the staff role and has no database foreign-key constraint.

### Important relational design ideas

- **Primary keys** identify rows; generated identity columns simplify inserts.
- **Foreign keys** keep references valid, such as a product's category or an order's customer.
- **Unique constraints** prevent duplicate identities and duplicate line pairs, such as two copies of the same product row in one cart.
- **Check constraints** encode allowed values/ranges: positive prices, non-negative quantity, known statuses, and review ratings from 1 to 5.
- **Bridge tables** model many-to-many data: `inventory` joins stores/products, `cart_item` joins carts/products, `order_item` joins orders/products, and `order_coupon` joins orders/coupons.
- **Snapshots** matter: `order_item.unit_price` preserves the purchase-time price even if `product.price` changes later.
- **Flexible documents** are limited to metadata: product/customer preferences and delivery instructions use JSON; the main entities remain relational.
- **Audit/history rows** in `order_status_history` preserve the sequence and actor for order-state changes.

## 7. Concepts covered by the database project

| Topic | What it means in this project |
|---|---|
| Relational modeling | Tables, primary/foreign keys, unique/check constraints, bridge tables, and one-to-many relationships. |
| DDL | Creating/dropping tables, altering columns, constraints, indexes, views, types, and triggers. |
| DML | Inserting, querying, updating, and deleting customers, stock, orders, and sample rows. |
| DCL | Database roles and `GRANT`/`REVOKE` permissions. |
| TCL and ACID | Explicit `COMMIT`, `ROLLBACK`, and `SAVEPOINT`; the order transaction groups related stock/order/payment changes. |
| Joins and set operators | Inner/outer/self/natural joins and `UNION`, `INTERSECT`, `MINUS`. |
| Subqueries | Scalar, `IN`, `NOT IN`, correlated, and aggregate subqueries. |
| CTEs and hierarchy | `WITH`, `DENSE_RANK`, `EXISTS`, Oracle `CONNECT BY PRIOR`, and recursive `WITH`. |
| Indexes and views | Indexing common filters/joins and presenting reusable query results through views. |
| PL/SQL | Variables, branches, `CASE`, cursors, procedures, functions, collections, and exception handling. |
| Triggers | Automatic audit history, inventory protection, purchase-verified reviews, coupon restoration, and payment timestamps. |
| Oracle object-relational features | Object types/tables, member methods, `REF`/`DEREF`, type inheritance, `TREAT`, and VARRAYs. |
| JSON and XML | Structured metadata stored in database columns and queried/validated in Oracle. |
| Reporting | Aggregated sales, order, stock, product, customer, and vendor metrics for admin analytics. |

## 8. Explanation of all 18 SQL files

Run these scripts **in numerical order** in a dedicated Oracle PDB/schema. They are Oracle coursework scripts, not a SQLite migration sequence. `01_create_tables.sql` drops the listed application tables before recreating them; do not run it against data you need to keep. Several later scripts intentionally issue statements that should fail to demonstrate constraints or non-updatable views, so read each script's expected-error comments.

| File | Topics and implementation |
|---|---|
| [01_create_tables.sql](./database/01_create_tables.sql) | The schema foundation. Drops the existing 21 listed tables, then creates customer/address, vendor/store, category/product/specification, inventory/cart, order/payment/refund, delivery, review/coupon, history, and staff-user tables. Demonstrates identity keys, PK/FK/unique/check constraints, cascades, JSON checks, and the self-referencing category hierarchy. |
| [02_constraints_indexes.sql](./database/02_constraints_indexes.sql) | Demonstrates `ALTER TABLE` add/drop/modify and disabling/re-enabling a constraint. Creates indexes for order/customer/date/status, product/category/name, inventory, review, store city, and a function-based JSON brand lookup. The temporary `loyalty_points` column is added and then removed. |
| [03_sample_data.sql](./database/03_sample_data.sql) | Loads realistic grocery examples: 15 customers, 20 addresses, vendors, stores, categories, 30 products, JSON specifications, per-store stock, staff, coupons, orders, order items, payments, refunds, deliveries, reviews, and coupon links. Uses explicit IDs to make relationships readable. Oracle password hashes are placeholders. |
| [04_basic_queries.sql](./database/04_basic_queries.sql) | Demonstrates DDL/DML/DCL/TCL. Creates and drops a demonstration `promo_banner`; inserts/updates/deletes rows; then uses a savepoint and `SELECT ... FOR UPDATE` to show a successful order/stock deduction and an insufficient-stock rollback. It is an executable data-changing lesson, not a read-only query file. |
| [05_subqueries.sql](./database/05_subqueries.sql) | Scalar, `IN`, `NOT IN`, aggregate, and correlated subqueries: products above average price, customers with orders, above-average customer spend, never-ordered products, most expensive product per category, and each customer's latest order. |
| [06_joins.sql](./database/06_joins.sql) | `INNER`, `LEFT`, `RIGHT`, `FULL OUTER`, `NATURAL`, and self joins; also `UNION`, `INTERSECT`, and Oracle `MINUS`. The `INTERSECT` example is expected to return no rows for the sample names. |
| [07_cte_hierarchical.sql](./database/07_cte_hierarchical.sql) | `EXISTS`/`NOT EXISTS`, store-sales CTE, top-five customer ranking with `DENSE_RANK`, classic `CONNECT BY PRIOR` category traversal, and a recursive `WITH` alternative. |
| [08_views.sql](./database/08_views.sql) | Creates customer/order, product/inventory, monthly-sales, and store/product views. Demonstrates an updatable low-stock view and expected failures for a non-key-preserved join view and an aggregate view. The comment's `store 3 / product 4` low-stock example conflicts with its seeded values: quantity 12 is greater than reorder level 5, so that update will not change a row unless a genuinely low-stock row is selected. |
| [09_plsql_procedures.sql](./database/09_plsql_procedures.sql) | PL/SQL variables, constants, `IF`, `CASE`, loops/cursors, and three core procedures: `place_order`, `cancel_order`, and `set_order_status`. `place_order` validates inputs, locks/checks stock, applies a coupon, calculates fees, creates order/item/payment/history rows, and commits atomically. `cancel_order` restores stock and updates refund/payment/coupon state. `set_order_status` enforces sequential state changes. |
| [10_plsql_functions.sql](./database/10_plsql_functions.sql) | Defines `fn_final_payable`, `fn_get_stock`, `fn_avg_rating`, and `fn_coupon_discount`. These return calculated totals, store-specific/combined stock, rating averages, and coupon discounts for use in queries. |
| [11_triggers.sql](./database/11_triggers.sql) | Defines triggers that write status history, reject negative inventory, require a purchase before a review, restore coupon use on cancellation, and set `paid_date` when payment becomes successful. Includes deliberate invalid-update/invalid-review demonstrations. |
| [12_exceptions.sql](./database/12_exceptions.sql) | Declares a `qb_exceptions` package and demonstrates predefined/custom exceptions such as `NO_DATA_FOUND`, `TOO_MANY_ROWS`, duplicate-key errors, and insufficient stock. `print_invoice` uses a cursor and handles missing order/payment rows. |
| [13_object_types.sql](./database/13_object_types.sql) | Demonstrates Oracle object-relational modeling: `address_type`, `product_specification_type`, `customer_type`, and `product_type`; member and map methods; object tables; object references with `REF`/`DEREF`; updating object attributes; and an object view over relational product data. |
| [14_inheritance_collections.sql](./database/14_inheritance_collections.sql) | Defines a VARRAY of tags and `perishable_product_type`/`nonperishable_product_type` subtypes using Oracle `UNDER` inheritance. Overrides a member method, stores mixed parent/subtype values in an object table, and demonstrates `VALUE`, `TREAT`, `IS OF`, `ONLY`, and `MEMBER OF`. The sample GST rates are teaching examples, not tax advice. |
| [15_json.sql](./database/15_json.sql) | Demonstrates JSON validity checks and Oracle JSON query operations: `JSON_VALUE`, `JSON_QUERY`, `JSON_EXISTS`, `JSON_TABLE`, `JSON_MERGEPATCH`, and `JSON_TRANSFORM`. Examples cover product specs, customer preferences, and delivery instructions. |
| [16_xml.sql](./database/16_xml.sql) | Stores orders as `XMLType`, documents a DTD structure, registers an XSD and validates XML inserts, extracts values with XPath functions, uses `XMLQuery`/XQuery, and updates XML content. |
| [17_roles_privileges.sql](./database/17_roles_privileges.sql) | Demonstrates DCL role-based access and least privilege for admin, store manager, delivery partner, and report reader roles. Roles must be created by a DBA before grants are run. These Oracle database roles are distinct from the application's `app_user` login rows; the store-level ownership check is primarily in the Flask layer. |
| [18_reports.sql](./database/18_reports.sql) | Nine analytics queries: headline counts/revenue, daily/monthly/yearly sales, top products/customers, store revenue, order-state distribution, low-stock suggestions, and vendor stock/product totals. These are SQL/reporting examples related to the admin analytics screens. |

## 9. Order, inventory, and payment rules

- Delivery fee is based on the net order amount after discount: free at 999 or more, 15 at 499 or more, otherwise 25. The rules appear in both Python and Oracle examples.
- `orders` stores the header and totals; `order_item` stores each product, quantity, and purchase-time unit price.
- Inventory is per store. The order operation checks availability and subtracts stock as part of the order transaction; cancellation restores it.
- Coupon data is split between the reusable `coupon` definition and the `order_coupon` record of use/discount.
- The order status path is represented in `orders.status`, with an audit trail in `order_status_history`.
- Payments are **demo-only**. The UPI QR is random and cannot be used to pay; card fields are format-checked and discarded; COD stays pending until delivery. Do not enter real card details.

## 10. Oracle versus SQLite: what to say in a DBMS presentation

1. The application is written to use one database wrapper, but the implementations are not identical database engines.
2. Oracle is the target for the advanced SQL/PLSQL coursework: stored procedures, triggers, user-defined types, roles, JSON/XML operators, and Oracle-specific hierarchy queries.
3. SQLite makes local Flask development easier. Its schema and sample data are initialized in Python, and Python service code implements the main order/cancel behavior instead of running the PL/SQL scripts.
4. The fallback wrapper translates only a few syntax differences. Do not claim every Oracle statement or every advanced feature runs on SQLite.
5. The development server runs with Flask debug mode and the database file is local. For a real deployment, use production-grade configuration and a persistent external database rather than relying on a serverless local SQLite file.

## 11. Suggested study order

1. Read the tables and constraints in `01_create_tables.sql`, then sketch the key relationships from Section 6.
2. Use `03_sample_data.sql` to understand actual foreign-key examples.
3. Practice DML/transactions with `04_basic_queries.sql`, then queries in `05_subqueries.sql` through `08_views.sql`.
4. Trace `place_order` and `cancel_order` in `09_plsql_procedures.sql`; connect them to Python's `services/order_service.py`.
5. Study reusable functions, triggers, and exception paths in scripts 10-12.
6. Finish with object-relational types, inheritance/collections, JSON, XML, roles, and reports in scripts 13-18.
7. When presenting, distinguish the Oracle coursework layer from the SQLite-backed local web demo and clearly identify payment as simulated.
