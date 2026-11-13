# QuickBasket – Smart Grocery Delivery System

A complete, full-stack, database-driven grocery delivery web application developed as an **academic MCA DBMS case study**. Inspired by hyperlocal instant-commerce platforms like Zepto and Blinkit, QuickBasket demonstrates real database principles: ACID transactions, stored procedures, triggers, views, JSON/XML handling, and full-stack integration using **Python Flask** and **Oracle Database 23ai / 19c / 21c**.

---

## 1. Project Architecture & Structure

```
quickbasket/
│
├── app.py                     # Flask application factory, error handlers & context
├── config.py                  # Environment-driven configuration (Oracle DSN, keys)
├── database.py                # Oracle connection pool wrapper & dev fallback engine
├── requirements.txt           # Python dependencies (Flask, oracledb, etc.)
├── .env                       # Local configuration (do not commit)
├── .env.example               # Environment variables template
│
├── routes/
│   ├── __init__.py            # Role-based decorators (Admin, Manager, Partner, Customer)
│   ├── auth.py                # Authentication (Customer & Staff portals)
│   ├── customer.py            # Customer profile & address management
│   ├── products.py            # Catalogue, search, filtering, JSON specs
│   ├── cart.py                # Shopping basket & coupon validation
│   ├── orders.py              # Atomic checkout, cancel order, live tracking
│   ├── payments.py            # Simulated payment gateway (UPI, Card, COD)
│   ├── admin.py               # Admin dashboard, Chart.js analytics & full CRUD
│   ├── delivery.py            # Delivery partner dispatch workflow
│   ├── store.py               # Store manager fulfillment & restocking
│   └── reviews.py             # Purchase-verified product reviews (Trigger 3)
│
├── services/
│   ├── order_service.py       # Transactional place_order & cancel_order execution
│   ├── inventory_service.py   # Real-time stock checks & reorder level alerts
│   └── payment_service.py     # Payment settlement & refund simulation
│
├── templates/                 # Professional Jinja2 responsive templates
│   ├── base.html              # Master layout (Deep Green #1B5E20 theme)
│   ├── index.html             # Home page with category pills & popular products
│   ├── auth/                  # Customer & Staff login/registration
│   ├── customer/              # Profile & address manager
│   ├── products/              # Catalogue, detail with JSON specs & reviews
│   ├── cart/                  # Basket & multi-step checkout
│   ├── orders/                # History, invoice breakdown & visual tracker
│   ├── admin/                 # Executive dashboard with Chart.js & CRUD
│   ├── delivery/              # Rider portal & status progression
│   └── store/                 # Store hub picking & packing
│
├── static/
│   ├── css/style.css          # Modern Blinkit/Zepto-inspired responsive CSS
│   └── js/main.js             # AJAX add-to-cart, toast alerts, autocomplete search
│
├── tests/                     # Automated test suite (15 passed tests)
│   ├── test_auth.py
│   ├── test_products.py
│   ├── test_cart.py
│   ├── test_orders.py
│   └── test_inventory.py
│
└── database/                  # All 18 mandatory Oracle SQL scripts
    ├── 01_create_tables.sql
    ├── 02_constraints_indexes.sql
    ├── 03_sample_data.sql
    ├── 04_basic_queries.sql
    ├── 05_subqueries.sql
    ├── 06_joins.sql
    ├── 07_cte_hierarchical.sql
    ├── 08_views.sql
    ├── 09_plsql_procedures.sql
    ├── 10_plsql_functions.sql
    ├── 11_triggers.sql
    ├── 12_exceptions.sql
    ├── 13_object_types.sql
    ├── 14_inheritance_collections.sql
    ├── 15_json.sql
    ├── 16_xml.sql
    ├── 17_roles_privileges.sql
    └── 18_reports.sql
```

---

## 2. Mandatory DBMS Implementation Mapping (Tasks 1 to 12)

| Task | DBMS Concept | Implementation in QuickBasket |
|---|---|---|
| **Task 1** | Basic SQL, DDL, DML, DCL, TCL | 21 relational tables with sequences, identity columns, `GRANT`/`REVOKE`, `COMMIT`/`ROLLBACK` |
| **Task 2** | Subqueries & Correlated Subqueries | Above-average pricing, purchase-frequency analysis, and latest customer orders |
| **Task 3** | Joins & Set Operations | `INNER`, `LEFT`, `RIGHT`, `FULL OUTER`, `SELF JOIN`, `UNION`, `INTERSECT`, `MINUS` |
| **Task 4** | CTE & Hierarchical Queries | Category taxonomy via `CONNECT BY PRIOR`, Top 5 Customers via Common Table Expressions |
| **Task 5** | Views & View Operations | `CUSTOMER_ORDER_VIEW`, `PRODUCT_INVENTORY_VIEW`, `MONTHLY_SALES_VIEW`, `STORE_PRODUCT_VIEW` |
| **Task 6** | PL/SQL Stored Procedures & Functions | `PLACE_ORDER` (array binds), `CANCEL_ORDER`, `SET_ORDER_STATUS`, `FN_FINAL_PAYABLE`, `FN_GET_STOCK` |
| **Task 7** | Exception Handling | User-defined exceptions: `-20010` (Cust), `-20013` (Stock), `-20014` (Coupon), `-20040` (Negative Qty) |
| **Task 8** | Object-Relational Features | `ADDRESS_TYPE`, `PRODUCT_TYPE`, `CUSTOMER_TYPE` with member methods |
| **Task 9** | Inheritance & Collections | `PERISHABLE_PRODUCT_TYPE`, `SYS.ODCINUMBERLIST`, VARRAY for product tags |
| **Task 10** | JSON in Relational Database | `PRODUCT_SPECIFICATION.specification_json` (`CHECK IS JSON`), delivery notes JSON |
| **Task 11** | XML DB Implementation | `XMLType` order documents, XML Schema (XSD), DTD, XPath & XQuery extraction |
| **Task 12** | Full-Stack Python Integration | Complete Flask application connecting to Oracle via `python-oracledb` |

---

## 3. Demo User Accounts (SQLite development database)

| Role | Username / Email | Password | Access Portal |
|---|---|---|---|
| **Customer** | `aarav@example.com` | `password123` | `/login` (Storefront, Basket, Tracking) |
| **Customer** | `priya@example.com` | `password123` | `/login` |
| **Administrator** | `admin` | `admin123` | `/admin/login` &rarr; `/admin/dashboard` |
| **Store Manager** | `manager_pune` | `password123` | `/admin/login` &rarr; `/store/dashboard` |
| **Delivery Partner** | `partner_ravi` | `password123` | `/admin/login` &rarr; `/delivery/dashboard` |

These are for the SQLite development fallback. The Oracle sample script contains placeholder password hashes; Oracle users need valid hashes before these logins can be used.

Checkout payments are demo-only: UPI displays a random, non-payable QR, card details are format-checked but never stored, and Cash on Delivery remains pending until delivery. No bank, UPI app, or payment gateway is connected. Use dummy card details only.

---

## 4. Requirements

- Python 3.10 or newer (Python 3.13 is also supported by the current dependencies).
- Windows, macOS, or Linux.
- SQLite is used automatically as the local development fallback; no separate database server is required for the default development workflow.
- Oracle Database 19c, 21c, or 23ai Free is optional. Use Oracle only if you want to run the SQL/PLSQL scripts or connect the Flask app to Oracle.
- Oracle SQL Developer or SQL*Plus is required to run the Oracle scripts.

## 5. Set Up and Run Locally (SQLite fallback)

From PowerShell in the repository root:

```powershell
Set-Location .\quickbasket
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Edit `.env` if needed. Set a new random `SECRET_KEY`; leave `DB_FALLBACK_DEV=True` to permit SQLite fallback when Oracle is not available. The app attempts Oracle first if `python-oracledb` is installed and the configured Oracle connection works; otherwise it initializes/uses `quickbasket_dev.db` beside `database.py`.

Run the app:

```powershell
python app.py
```

Open **http://127.0.0.1:5000**. Use **Ctrl+C** to stop the development server. `app.py` starts Flask in debug mode; do not expose this development server to the internet or use it for production.

The demo logins below are seeded with usable password hashes in the SQLite development database only. The Oracle `03_sample_data.sql` currently contains placeholder password hashes, so those passwords do not work against Oracle until you replace the placeholders with valid Werkzeug password hashes.

| Role | Username / Email | Password |
|---|---|---|
| Customer | `aarav@example.com` or `priya@example.com` | `password123` |
| Administrator | `admin` | `admin123` |
| Store Manager | `manager_pune` | `password123` |
| Delivery Partner | `partner_ravi` | `password123` |

## 6. Run with Oracle (optional)

Use an Oracle 19c/21c/23ai PDB and a dedicated schema. **`01_create_tables.sql` drops the project tables before recreating them; do not run it against data you need to keep.** The app's SQL scripts are under `quickbasket\database\`.

1. As a DBA connected to the target PDB, create the application schema and the roles referenced by script 17. Choose your own password:

   ```sql
   CREATE USER qb_app IDENTIFIED BY "choose-a-strong-password"
     DEFAULT TABLESPACE users QUOTA UNLIMITED ON users;
   GRANT CREATE SESSION, CREATE TABLE, CREATE VIEW, CREATE PROCEDURE,
         CREATE TRIGGER, CREATE TYPE TO qb_app;
   CREATE ROLE qb_admin;
   CREATE ROLE qb_store_manager;
   CREATE ROLE qb_delivery_partner;
   CREATE ROLE qb_report_reader;
   ```

2. Connect as `qb_app` and run the numbered scripts in order from the `database` folder. This order matters because later scripts use tables and objects created earlier:

   ```sql
   @01_create_tables.sql
   @02_constraints_indexes.sql
   @03_sample_data.sql
   @04_basic_queries.sql
   @05_subqueries.sql
   @06_joins.sql
   @07_cte_hierarchical.sql
   @08_views.sql
   @09_plsql_procedures.sql
   @10_plsql_functions.sql
   @11_triggers.sql
   @12_exceptions.sql
   @13_object_types.sql
   @14_inheritance_collections.sql
   @15_json.sql
   @16_xml.sql
   @17_roles_privileges.sql
   @18_reports.sql
   ```

   For SQL*Plus, start it from the script folder (or open each file with **Run Script / F5** in SQL Developer):

   ```powershell
   Set-Location .\quickbasket\database
   sqlplus qb_app@//localhost:1521/FREEPDB1
   ```

   Enter the schema password when prompted, then execute the `@...sql` commands above. Script 17 grants privileges to the four roles; create those roles as the DBA step shows before running it. The numbered SQL scripts are Oracle scripts and are not needed for the SQLite-only app workflow.

3. Configure the root `.env` with the same schema credentials and disable fallback so Oracle connection errors are visible:

   ```env
   SECRET_KEY=replace-with-a-long-random-value
   ORACLE_USER=qb_app
   ORACLE_PASSWORD=your-schema-password
   ORACLE_HOST=localhost
   ORACLE_PORT=1521
   ORACLE_SERVICE=FREEPDB1
   ORACLE_DSN=localhost:1521/FREEPDB1
   DB_FALLBACK_DEV=False
   ```

4. Start the Flask app from `quickbasket`:

   ```powershell
   python app.py
   ```

## 7. Run Tests

Install the test runner if it is not already available:

```powershell
python -m pip install pytest
python -m pytest -q
```

The suite covers authentication, product search, cart/coupon behavior, order transactions and inventory restoration, and inventory validation.
