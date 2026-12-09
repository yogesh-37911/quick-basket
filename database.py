import os
import sys
import json
import logging
from datetime import datetime, date
import sqlite3
import re
import tempfile
from contextlib import closing
from config import Config

logger = logging.getLogger("quickbasket.database")

# Try importing oracledb
try:
    import oracledb
    ORACLE_AVAILABLE = True
except ImportError:
    ORACLE_AVAILABLE = False
    logger.warning("oracledb module not available.")

_oracle_pool = None
_postgres = False
_use_fallback = False
_fallback_db_path = os.path.join(os.path.dirname(__file__), "quickbasket_dev.db")


def init_db(app=None):
    """Initialize DB connection (try Oracle first, fallback to SQLite if needed)"""
    global _oracle_pool, _use_fallback, _postgres

    if Config.DATABASE_URL:
        _init_postgres_schema()
        _postgres = True
        _use_fallback = False
        logger.info("Connected to Neon PostgreSQL.")
        return True

    if ORACLE_AVAILABLE:
        try:
            logger.info(f"Attempting connection to Oracle DB at {Config.ORACLE_DSN} as {Config.ORACLE_USER}...")
            # Test direct connection
            conn = oracledb.connect(
                user=Config.ORACLE_USER,
                password=Config.ORACLE_PASSWORD,
                dsn=Config.ORACLE_DSN
            )
            conn.close()
            
            # Create session pool
            _oracle_pool = oracledb.create_pool(
                user=Config.ORACLE_USER,
                password=Config.ORACLE_PASSWORD,
                dsn=Config.ORACLE_DSN,
                min=2,
                max=10,
                increment=1
            )
            _use_fallback = False
            logger.info("Successfully connected to Oracle Database pool.")
            return True
        except Exception as e:
            logger.warning(f"Could not connect to Oracle Database: {e}")
            if not Config.DB_FALLBACK_DEV:
                raise e
            _use_fallback = True
    else:
        _use_fallback = True

    if _use_fallback:
        logger.info("Using SQLite fallback development database.")
        _init_fallback_schema()
        return True


def get_db():
    """Returns a DB wrapper object with cursor/execute/commit/rollback methods"""
    global _oracle_pool, _use_fallback
    if _postgres:
        return PostgresConnectionWrapper(_open_postgres_connection())
    if not _use_fallback and _oracle_pool:
        return OracleConnectionWrapper(_oracle_pool.acquire())
    else:
        return FallbackConnectionWrapper(_get_fallback_conn())


def _open_postgres_connection():
    import psycopg
    from psycopg.rows import dict_row
    return psycopg.connect(Config.DATABASE_URL, row_factory=dict_row, connect_timeout=10)


class PostgresConnectionWrapper:
    def __init__(self, connection):
        self.raw_conn = connection
        self.is_oracle = False

    def cursor(self):
        return PostgresCursorWrapper(self.raw_conn.cursor())

    def commit(self):
        self.raw_conn.commit()

    def rollback(self):
        self.raw_conn.rollback()

    def close(self):
        self.raw_conn.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type:
            self.rollback()
        self.close()


class _PostgresRow(dict):
    """Mapping row that also supports the positional indexing used by legacy code."""
    def __init__(self, row):
        super().__init__((key.lower(), value) for key, value in row.items())
        self._values = tuple(row.values())

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        return super().__getitem__(key.lower())


class PostgresCursorWrapper:
    _identity_columns = {
        "customer": "customer_id", "address": "address_id", "vendor": "vendor_id",
        "store": "store_id", "category": "category_id", "product": "product_id",
        "product_specification": "specification_id", "inventory": "inventory_id",
        "cart": "cart_id", "orders": "order_id", "payment": "payment_id",
        "refund": "refund_id", "delivery_partner": "partner_id", "delivery": "delivery_id",
        "review": "review_id", "coupon": "coupon_id", "order_status_history": "history_id",
        "app_user": "user_id",
    }

    def __init__(self, raw_cursor):
        self.raw_cursor = raw_cursor
        self._lastrowid = None

    @staticmethod
    def _convert_query(query):
        q = query.replace("?", "%s")
        q = re.sub(r"\bSYSDATE\b", "CURRENT_TIMESTAMP", q, flags=re.IGNORECASE)
        q = re.sub(r"\bNVL\s*\(", "COALESCE(", q, flags=re.IGNORECASE)
        q = re.sub(r"\bIFNULL\s*\(", "COALESCE(", q, flags=re.IGNORECASE)
        q = re.sub(r"\s+FROM\s+dual\b", "", q, flags=re.IGNORECASE)
        return q

    def execute(self, query, params=None):
        self._lastrowid = None
        q = self._convert_query(query)
        ignored = bool(re.match(r"\s*INSERT\s+OR\s+IGNORE\s+INTO\b", q, re.IGNORECASE))
        if ignored:
            q = re.sub(r"\bINSERT\s+OR\s+IGNORE\s+INTO\b", "INSERT INTO", q, count=1, flags=re.IGNORECASE)
            q = q.rstrip().rstrip(";") + " ON CONFLICT DO NOTHING"
        match = re.match(r"\s*INSERT\s+INTO\s+(\w+)\s*\(([^)]*)\)", q, re.IGNORECASE)
        if match and not ignored:
            table, columns = match.group(1).lower(), {c.strip().lower() for c in match.group(2).split(",")}
            identity = self._identity_columns.get(table)
            if identity and identity not in columns and "returning" not in q.lower():
                q = q.rstrip().rstrip(";") + f" RETURNING {identity}"
        result = self.raw_cursor.execute(q, params)
        if match and "RETURNING" in q.upper():
            row = self.raw_cursor.fetchone()
            if row:
                self._lastrowid = next(iter(row.values()))
        return result

    def executemany(self, query, seq_of_params):
        q = self._convert_query(query)
        if re.match(r"\s*INSERT\s+OR\s+IGNORE\s+INTO\b", q, re.IGNORECASE):
            q = re.sub(r"\bINSERT\s+OR\s+IGNORE\s+INTO\b", "INSERT INTO", q, count=1, flags=re.IGNORECASE)
            q = q.rstrip().rstrip(";") + " ON CONFLICT DO NOTHING"
        return self.raw_cursor.executemany(q, seq_of_params)

    def fetchone(self):
        row = self.raw_cursor.fetchone()
        return _PostgresRow(row) if row is not None else None

    def fetchall(self):
        return [_PostgresRow(row) for row in self.raw_cursor.fetchall()]

    @property
    def rowcount(self):
        return self.raw_cursor.rowcount

    @property
    def lastrowid(self):
        return self._lastrowid

    def callproc(self, procname, params):
        raise NotImplementedError("Oracle PL/SQL procedures are not available on Neon PostgreSQL.")

    def close(self):
        self.raw_cursor.close()


def _init_postgres_schema():
    """Create the app's PostgreSQL tables and seed an empty database with demo data."""
    global _fallback_db_path
    with tempfile.TemporaryDirectory(prefix="quickbasket-seed-") as seed_dir:
        original_path = _fallback_db_path
        _fallback_db_path = os.path.join(seed_dir, "seed.db")
        try:
            _init_fallback_schema()
            sqlite_conn = _get_fallback_conn()
            with closing(sqlite_conn):
                with _open_postgres_connection() as pg_conn:
                    pg_cur = pg_conn.cursor()
                    for (ddl,) in sqlite_conn.execute(
                        "SELECT sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY rowid"
                    ):
                        pg_ddl = ddl.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY")
                        pg_ddl = re.sub(r"^CREATE TABLE\s+", "CREATE TABLE IF NOT EXISTS ", pg_ddl, count=1, flags=re.IGNORECASE)
                        pg_cur.execute(pg_ddl)
                    pg_cur.execute("SELECT COUNT(*) AS count FROM product")
                    if pg_cur.fetchone()["count"] == 0:
                        tables = [row[0] for row in sqlite_conn.execute(
                            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY rowid"
                        )]
                        for table in tables:
                            cols = [row[1] for row in sqlite_conn.execute(f'PRAGMA table_info("{table}")')]
                            if not cols:
                                continue
                            values = sqlite_conn.execute(f'SELECT * FROM "{table}"').fetchall()
                            placeholders = ", ".join(["%s"] * len(cols))
                            colnames = ", ".join(f'"{col}"' for col in cols)
                            pg_cur.executemany(
                                f'INSERT INTO "{table}" ({colnames}) VALUES ({placeholders}) ON CONFLICT DO NOTHING',
                                [tuple(row) for row in values],
                            )
                    for table, column in PostgresCursorWrapper._identity_columns.items():
                        pg_cur.execute(
                            "SELECT setval(pg_get_serial_sequence(%s, %s), COALESCE(MAX(" + column + "), 1), MAX(" + column + ") IS NOT NULL) FROM " + table,
                            (table, column),
                        )
                    pg_conn.commit()
        finally:
            _fallback_db_path = original_path


class OracleConnectionWrapper:
    """Wrapper around oracledb connection for uniform dict-row results and helpers"""
    def __init__(self, raw_conn):
        self.raw_conn = raw_conn
        self.is_oracle = True

    def cursor(self):
        return OracleCursorWrapper(self.raw_conn.cursor())

    def commit(self):
        self.raw_conn.commit()

    def rollback(self):
        self.raw_conn.rollback()

    def close(self):
        if _oracle_pool:
            _oracle_pool.release(self.raw_conn)
        else:
            self.raw_conn.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type:
            self.rollback()
        self.close()


class OracleCursorWrapper:
    def __init__(self, raw_cursor):
        self.raw_cursor = raw_cursor

    def execute(self, query, params=None):
        if params is None:
            return self.raw_cursor.execute(query)
        # Adapt params to Oracle :name bind syntax
        return self.raw_cursor.execute(query, params)

    def executemany(self, query, seq_of_params):
        return self.raw_cursor.executemany(query, seq_of_params)

    def callproc(self, procname, params):
        return self.raw_cursor.callproc(procname, params)

    def fetchone(self):
        row = self.raw_cursor.fetchone()
        if row is None:
            return None
        cols = [c[0].lower() for c in self.raw_cursor.description]
        return dict(zip(cols, row))

    def fetchall(self):
        rows = self.raw_cursor.fetchall()
        if not rows:
            return []
        cols = [c[0].lower() for c in self.raw_cursor.description]
        return [dict(zip(cols, r)) for r in rows]

    @property
    def rowcount(self):
        return self.raw_cursor.rowcount

    def close(self):
        self.raw_cursor.close()


class FallbackConnectionWrapper:
    """Wrapper around sqlite3 connection matching Oracle syntax for development"""
    def __init__(self, raw_conn):
        self.raw_conn = raw_conn
        self.is_oracle = False

    def cursor(self):
        return FallbackCursorWrapper(self.raw_conn.cursor(), self.raw_conn)

    def commit(self):
        self.raw_conn.commit()

    def rollback(self):
        self.raw_conn.rollback()

    def close(self):
        self.raw_conn.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type:
            self.rollback()
        self.close()


class FallbackCursorWrapper:
    def __init__(self, raw_cursor, conn):
        self.raw_cursor = raw_cursor
        self.conn = conn

    def _convert_query(self, query):
        """Translates basic Oracle-isms to SQLite syntax if running fallback"""
        q = query
        # SYSDATE -> CURRENT_TIMESTAMP
        q = q.replace("SYSDATE", "CURRENT_TIMESTAMP")
        q = q.replace("sysdate", "CURRENT_TIMESTAMP")
        # NVL -> IFNULL
        q = q.replace("NVL(", "IFNULL(").replace("nvl(", "ifnull(")
        # Dual table elimination
        q = q.replace(" FROM dual", "").replace(" FROM DUAL", "")
        # ROWNUM <= N -> LIMIT N
        import re
        m = re.search(r"WHERE\s+ROWNUM\s*<=\s*(\d+)", q, re.IGNORECASE)
        if m:
            limit_val = m.group(1)
            q = re.sub(r"WHERE\s+ROWNUM\s*<=\s*\d+", "", q, flags=re.IGNORECASE)
            q = q.rstrip(" ;") + f" LIMIT {limit_val}"
        m2 = re.search(r"AND\s+ROWNUM\s*<=\s*(\d+)", q, re.IGNORECASE)
        if m2:
            limit_val = m2.group(1)
            q = re.sub(r"AND\s+ROWNUM\s*<=\s*\d+", "", q, flags=re.IGNORECASE)
            q = q.rstrip(" ;") + f" LIMIT {limit_val}"
        return q

    def execute(self, query, params=None):
        q = self._convert_query(query)
        if params is None:
            return self.raw_cursor.execute(q)
        return self.raw_cursor.execute(q, params)

    def executemany(self, query, seq_of_params):
        q = self._convert_query(query)
        return self.raw_cursor.executemany(q, seq_of_params)

    def fetchone(self):
        row = self.raw_cursor.fetchone()
        if row is None:
            return None
        cols = [c[0].lower() for c in self.raw_cursor.description]
        return dict(zip(cols, row))

    def fetchall(self):
        rows = self.raw_cursor.fetchall()
        if not rows:
            return []
        cols = [c[0].lower() for c in self.raw_cursor.description]
        return [dict(zip(cols, r)) for r in rows]

    @property
    def rowcount(self):
        return self.raw_cursor.rowcount

    @property
    def lastrowid(self):
        return self.raw_cursor.lastrowid

    def close(self):
        self.raw_cursor.close()


def _get_fallback_conn():
    conn = sqlite3.connect(_fallback_db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _init_fallback_schema():
    """Initializes the complete 21 tables & sample data in fallback database"""
    if os.path.exists(_fallback_db_path) and os.path.getsize(_fallback_db_path) > 10000:
        return

    conn = _get_fallback_conn()
    cur = conn.cursor()

    cur.executescript("""
    CREATE TABLE IF NOT EXISTS customer (
        customer_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT NOT NULL UNIQUE,
        phone TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,
        preferences_json TEXT,
        created_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL
    );

    CREATE TABLE IF NOT EXISTS address (
        address_id INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_id INTEGER NOT NULL REFERENCES customer(customer_id) ON DELETE CASCADE,
        street TEXT NOT NULL,
        city TEXT NOT NULL,
        pincode TEXT NOT NULL,
        is_default TEXT DEFAULT 'N' NOT NULL CHECK(is_default IN ('Y','N'))
    );

    CREATE TABLE IF NOT EXISTS vendor (
        vendor_id INTEGER PRIMARY KEY AUTOINCREMENT,
        vendor_name TEXT NOT NULL UNIQUE,
        contact_email TEXT,
        contact_phone TEXT
    );

    CREATE TABLE IF NOT EXISTS store (
        store_id INTEGER PRIMARY KEY AUTOINCREMENT,
        vendor_id INTEGER NOT NULL REFERENCES vendor(vendor_id),
        store_name TEXT NOT NULL,
        address_id INTEGER,
        city TEXT NOT NULL,
        pincode TEXT NOT NULL,
        is_active TEXT DEFAULT 'Y' NOT NULL CHECK(is_active IN ('Y','N'))
    );

    CREATE TABLE IF NOT EXISTS category (
        category_id INTEGER PRIMARY KEY AUTOINCREMENT,
        category_name TEXT NOT NULL,
        parent_category_id INTEGER REFERENCES category(category_id)
    );

    CREATE TABLE IF NOT EXISTS product (
        product_id INTEGER PRIMARY KEY AUTOINCREMENT,
        category_id INTEGER NOT NULL REFERENCES category(category_id),
        product_name TEXT NOT NULL,
        brand TEXT,
        price REAL NOT NULL CHECK(price > 0),
        description TEXT,
        image_url TEXT,
        is_active TEXT DEFAULT 'Y' NOT NULL CHECK(is_active IN ('Y','N'))
    );

    CREATE TABLE IF NOT EXISTS product_specification (
        specification_id INTEGER PRIMARY KEY AUTOINCREMENT,
        product_id INTEGER NOT NULL UNIQUE REFERENCES product(product_id) ON DELETE CASCADE,
        specification_json TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS inventory (
        inventory_id INTEGER PRIMARY KEY AUTOINCREMENT,
        store_id INTEGER NOT NULL REFERENCES store(store_id),
        product_id INTEGER NOT NULL REFERENCES product(product_id),
        quantity INTEGER DEFAULT 0 NOT NULL CHECK(quantity >= 0),
        reorder_level INTEGER DEFAULT 10 NOT NULL,
        UNIQUE(store_id, product_id)
    );

    CREATE TABLE IF NOT EXISTS cart (
        cart_id INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_id INTEGER NOT NULL UNIQUE REFERENCES customer(customer_id) ON DELETE CASCADE,
        created_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL,
        coupon_code TEXT
    );

    CREATE TABLE IF NOT EXISTS cart_item (
        cart_id INTEGER NOT NULL REFERENCES cart(cart_id) ON DELETE CASCADE,
        product_id INTEGER NOT NULL REFERENCES product(product_id),
        quantity INTEGER NOT NULL CHECK(quantity > 0),
        PRIMARY KEY (cart_id, product_id)
    );

    CREATE TABLE IF NOT EXISTS orders (
        order_id INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_id INTEGER NOT NULL REFERENCES customer(customer_id),
        store_id INTEGER NOT NULL REFERENCES store(store_id),
        address_id INTEGER REFERENCES address(address_id),
        order_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL,
        subtotal REAL NOT NULL,
        discount REAL DEFAULT 0 NOT NULL,
        delivery_charge REAL DEFAULT 0 NOT NULL,
        total_amount REAL NOT NULL CHECK(total_amount >= 0),
        status TEXT DEFAULT 'PLACED' NOT NULL CHECK(status IN ('PLACED','CONFIRMED','PACKED','DISPATCHED','DELIVERED','CANCELLED')),
        delivery_instructions_json TEXT
    );

    CREATE TABLE IF NOT EXISTS order_item (
        order_id INTEGER NOT NULL REFERENCES orders(order_id) ON DELETE CASCADE,
        product_id INTEGER NOT NULL REFERENCES product(product_id),
        quantity INTEGER NOT NULL CHECK(quantity > 0),
        unit_price REAL NOT NULL CHECK(unit_price >= 0),
        PRIMARY KEY (order_id, product_id)
    );

    CREATE TABLE IF NOT EXISTS payment (
        payment_id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id INTEGER NOT NULL UNIQUE REFERENCES orders(order_id) ON DELETE CASCADE,
        payment_mode TEXT NOT NULL CHECK(payment_mode IN ('UPI','CARD','COD')),
        amount REAL NOT NULL CHECK(amount >= 0),
        payment_status TEXT DEFAULT 'PENDING' NOT NULL CHECK(payment_status IN ('SUCCESS','FAILED','PENDING','REFUNDED')),
        paid_date TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS refund (
        refund_id INTEGER PRIMARY KEY AUTOINCREMENT,
        payment_id INTEGER NOT NULL REFERENCES payment(payment_id),
        amount REAL NOT NULL CHECK(amount > 0),
        refund_status TEXT DEFAULT 'INITIATED' NOT NULL CHECK(refund_status IN ('INITIATED','PROCESSED','REJECTED')),
        refund_date TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS delivery_partner (
        partner_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        phone TEXT NOT NULL UNIQUE,
        availability TEXT DEFAULT 'Y' NOT NULL CHECK(availability IN ('Y','N')),
        vehicle_no TEXT
    );

    CREATE TABLE IF NOT EXISTS delivery (
        delivery_id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id INTEGER NOT NULL UNIQUE REFERENCES orders(order_id) ON DELETE CASCADE,
        partner_id INTEGER REFERENCES delivery_partner(partner_id),
        delivery_status TEXT DEFAULT 'ASSIGNED' NOT NULL CHECK(delivery_status IN ('ASSIGNED','PICKED_UP','ON_THE_WAY','DELIVERED','FAILED')),
        assigned_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL,
        delivered_date TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS review (
        review_id INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_id INTEGER NOT NULL REFERENCES customer(customer_id),
        product_id INTEGER NOT NULL REFERENCES product(product_id),
        rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
        comments TEXT,
        review_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL,
        UNIQUE(customer_id, product_id)
    );

    CREATE TABLE IF NOT EXISTS coupon (
        coupon_id INTEGER PRIMARY KEY AUTOINCREMENT,
        coupon_code TEXT NOT NULL UNIQUE,
        discount_type TEXT NOT NULL CHECK(discount_type IN ('FLAT','PCT')),
        discount_value REAL NOT NULL CHECK(discount_value > 0),
        min_order_amt REAL DEFAULT 0 NOT NULL,
        validity_start TIMESTAMP,
        validity_end TIMESTAMP,
        max_uses INTEGER DEFAULT 100 NOT NULL,
        used_count INTEGER DEFAULT 0 NOT NULL
    );

    CREATE TABLE IF NOT EXISTS order_coupon (
        order_id INTEGER NOT NULL REFERENCES orders(order_id) ON DELETE CASCADE,
        coupon_id INTEGER NOT NULL REFERENCES coupon(coupon_id),
        discount_applied REAL DEFAULT 0 NOT NULL,
        PRIMARY KEY (order_id, coupon_id)
    );

    CREATE TABLE IF NOT EXISTS order_status_history (
        history_id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id INTEGER NOT NULL REFERENCES orders(order_id) ON DELETE CASCADE,
        status TEXT NOT NULL,
        updated_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL,
        updated_by TEXT DEFAULT 'SYSTEM' NOT NULL
    );

    CREATE TABLE IF NOT EXISTS app_user (
        user_id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL CHECK(role IN ('ADMIN','STORE_MANAGER','DELIVERY_PARTNER')),
        ref_id INTEGER,
        is_active TEXT DEFAULT 'Y' NOT NULL CHECK(is_active IN ('Y','N'))
    );
    """)

    # Populate with sample data from 03_sample_data.sql using standard password hashes
    from werkzeug.security import generate_password_hash
    def_hash = generate_password_hash("password123")
    admin_hash = generate_password_hash("admin123")

    # Insert Customers
    customers = [
        (1, 'Aarav Sharma', 'aarav@example.com', '9810010001', def_hash, '{"preferred_category":"Fruits","diet":"vegetarian"}'),
        (2, 'Priya Patel', 'priya@example.com', '9810010002', def_hash, '{"preferred_category":"Dairy"}'),
        (3, 'Rohan Verma', 'rohan@example.com', '9810010003', def_hash, None),
        (4, 'Sneha Iyer', 'sneha@example.com', '9810010004', def_hash, '{"preferred_category":"Snacks"}'),
        (5, 'Vikram Singh', 'vikram@example.com', '9810010005', def_hash, None),
        (6, 'Ananya Reddy', 'ananya@example.com', '9810010006', def_hash, '{"diet":"vegan"}'),
        (7, 'Karan Mehta', 'karan@example.com', '9810010007', def_hash, None),
        (8, 'Divya Nair', 'divya@example.com', '9810010008', def_hash, '{"preferred_category":"Beverages"}'),
        (9, 'Arjun Kulkarni', 'arjun@example.com', '9810010009', def_hash, None),
        (10, 'Meera Joshi', 'meera@example.com', '9810010010', def_hash, None),
        (11, 'Nikhil Rao', 'nikhil@example.com', '9810010011', def_hash, '{"preferred_category":"Rice and Grains"}'),
        (12, 'Pooja Bhatt', 'pooja@example.com', '9810010012', def_hash, None),
        (13, 'Suresh Kumar', 'suresh@example.com', '9810010013', def_hash, None),
        (14, 'Ritu Agarwal', 'ritu@example.com', '9810010014', def_hash, '{"preferred_category":"Personal Care"}'),
        (15, 'Amit Deshmukh', 'amit@example.com', '9810010015', def_hash, None)
    ]
    cur.executemany("INSERT OR IGNORE INTO customer (customer_id, name, email, phone, password_hash, preferences_json) VALUES (?,?,?,?,?,?)", customers)

    # Insert Addresses
    addresses = [
        (1, 1, '221 MG Road, Flat 4B', 'Pune', '411001', 'Y'),
        (2, 1, '14 FC Road', 'Pune', '411004', 'N'),
        (3, 2, '88 Anna Nagar', 'Chennai', '600040', 'Y'),
        (4, 3, '5 Park Street', 'Kolkata', '700016', 'Y'),
        (5, 4, '67 Indiranagar 100ft Rd', 'Bengaluru', '560038', 'Y'),
        (6, 5, '12 Civil Lines', 'Jaipur', '302006', 'Y'),
        (7, 6, '43 Jubilee Hills', 'Hyderabad', '500033', 'Y'),
        (8, 7, '9 Andheri West Link Rd', 'Mumbai', '400053', 'Y'),
        (9, 8, '310 Mylapore', 'Chennai', '600004', 'Y'),
        (10, 9, '18 FC Road', 'Pune', '411005', 'Y'),
        (11, 10, '77 Salt Lake Sector V', 'Kolkata', '700091', 'Y'),
        (12, 11, '2 HSR Layout 27th Main', 'Bengaluru', '560102', 'Y'),
        (13, 12, '56 C-Scheme', 'Jaipur', '302001', 'Y'),
        (14, 13, '8 Powai Hiranandani', 'Mumbai', '400076', 'Y'),
        (15, 14, '101 Adyar', 'Chennai', '600020', 'Y'),
        (16, 15, '33 Baner Road', 'Pune', '411045', 'Y'),
        (17, 1, '201 Koregaon Park', 'Pune', '411001', 'N'),
        (18, 3, '7 Ballygunge Circular Rd', 'Kolkata', '700019', 'N'),
        (19, 5, '44 Malviya Nagar', 'Jaipur', '302017', 'N'),
        (20, 8, '22 Nungambakkam', 'Chennai', '600034', 'N')
    ]
    cur.executemany("INSERT OR IGNORE INTO address (address_id, customer_id, street, city, pincode, is_default) VALUES (?,?,?,?,?,?)", addresses)

    # Insert Vendors
    vendors = [
        (1, 'FarmFresh Foods Pvt Ltd', 'orders@farmfresh.example', '9822010001'),
        (2, 'DailyDairy Cooperative', 'help@dailydairy.example', '9822010002'),
        (3, 'SnackHouse Distributors', 'sales@snackhouse.example', '9822010003'),
        (4, 'GreenLeaf Organics', 'care@greenleaf.example', '9822010004'),
        (5, 'HomeEssentials Trading', 'support@homeess.example', '9822010005')
    ]
    cur.executemany("INSERT OR IGNORE INTO vendor (vendor_id, vendor_name, contact_email, contact_phone) VALUES (?,?,?,?)", vendors)

    # Insert Categories
    categories = [
        (1, 'Fruits', None),
        (2, 'Vegetables', None),
        (3, 'Dairy', None),
        (4, 'Snacks', None),
        (5, 'Beverages', None),
        (6, 'Rice and Grains', None),
        (7, 'Personal Care', None),
        (8, 'Household Essentials', None),
        (9, 'Bakery', 4),
        (10, 'Exotic Fruits', 1)
    ]
    cur.executemany("INSERT OR IGNORE INTO category (category_id, category_name, parent_category_id) VALUES (?,?,?)", categories)

    # Insert Stores
    stores = [
        (1, 1, 'QuickBasket Koregaon Park', 1, 'Pune', '411001', 'Y'),
        (2, 2, 'QuickBasket Adyar', 15, 'Chennai', '600020', 'Y'),
        (3, 3, 'QuickBasket Indiranagar', 5, 'Bengaluru', '560038', 'Y'),
        (4, 4, 'QuickBasket Powai', 14, 'Mumbai', '400076', 'Y'),
        (5, 5, 'QuickBasket Salt Lake', 11, 'Kolkata', '700091', 'Y')
    ]
    cur.executemany("INSERT OR IGNORE INTO store (store_id, vendor_id, store_name, address_id, city, pincode, is_active) VALUES (?,?,?,?,?,?,?)", stores)

    # Insert Products
    products = [
        (1, 1, 'Organic Apples 1kg', 'FarmFresh', 220.00, 'Crisp organic apples from Kashmir orchards', 'https://images.unsplash.com/photo-1560806887-1e4cd0b6cbd6?w=400', 'Y'),
        (2, 1, 'Bananas Robusta 1 Dozen', 'FreshKart', 45.00, 'Naturally ripened robusta bananas', 'https://images.unsplash.com/photo-1571771894821-ce9b6c11b08e?w=400', 'Y'),
        (3, 1, 'Shimla Apples 1kg', 'Himachal Best', 180.00, 'Sweet juicy Shimla apples', 'https://images.unsplash.com/photo-1568702846914-96b305d2aaeb?w=400', 'Y'),
        (4, 10, 'Blueberries 125g', 'BerryFresh', 250.00, 'Imported premium blueberries', 'https://images.unsplash.com/photo-1498557850523-fd3d118b962e?w=400', 'Y'),
        (5, 10, 'Avocado Imported', 'TropicalGold', 95.00, 'Hass avocado, ready to eat', 'https://images.unsplash.com/photo-1523049673857-eb18f1d7b578?w=400', 'Y'),
        (6, 2, 'Tomatoes Hybrid 1kg', 'DesiFarm', 32.00, 'Fresh hybrid tomatoes', 'https://images.unsplash.com/photo-1546470427-0d4db154ceb7?w=400', 'Y'),
        (7, 2, 'Onions 1kg', 'DesiFarm', 38.00, 'Nashik red onions', 'https://images.unsplash.com/photo-1508747703725-719777637510?w=400', 'Y'),
        (8, 2, 'Potatoes 1kg', 'DesiFarm', 28.00, 'Premium table potatoes', 'https://images.unsplash.com/photo-1518977676601-b53f82aba655?w=400', 'Y'),
        (9, 2, 'Spinach 250g', 'GreenLeaf', 22.00, 'Fresh palak leaves, washed', 'https://images.unsplash.com/photo-1576045057995-568f588f82fb?w=400', 'Y'),
        (10, 2, 'Carrots Orange 500g', 'GreenLeaf', 26.00, 'Crunchy orange carrots', 'https://images.unsplash.com/photo-1598170845058-32b9d6a5c317?w=400', 'Y'),
        (11, 3, 'Full Cream Milk 1L', 'Amul', 66.00, 'Pasteurized full cream milk', 'https://images.unsplash.com/photo-1563636619-e9143da7973b?w=400', 'Y'),
        (12, 3, 'Paneer 200g', 'Amul', 82.00, 'Fresh cottage cheese', 'https://images.unsplash.com/photo-1631452180519-c014fe946bc7?w=400', 'Y'),
        (13, 3, 'Curd 400g', 'Mother Dairy', 35.00, 'Thick set curd', 'https://images.unsplash.com/photo-1488477181946-6428a0291777?w=400', 'Y'),
        (14, 3, 'Butter 100g', 'Amul', 58.00, 'Salted butter', 'https://images.unsplash.com/photo-1589985270826-4b7bb135bc9d?w=400', 'Y'),
        (15, 3, 'Idli Batter', 'MTR', 620.00, 'Idli Batter', 'https://images.unsplash.com/photo-1589301760014-d929f3979dbc?w=400', 'Y'),
        (16, 6, 'Basmati Rice 5kg', 'India Gate', 649.00, 'Aged basmati rice', 'https://images.unsplash.com/photo-1586201375761-83865001e31c?w=400', 'Y'),
        (17, 6, 'Whole Wheat Flour 5kg', 'Aashirvaad', 265.00, 'Chakki fresh atta', 'https://images.unsplash.com/photo-1509440159596-0249088772ff?w=400', 'Y'),
        (18, 6, 'Quinoa 500g', 'Natures Best', 210.00, 'Protein rich quinoa', 'https://images.unsplash.com/photo-1586201375761-83865001e31c?w=400', 'Y'),
        (19, 5, 'Orange Juice 1L', 'Tropicana', 135.00, '100 percent orange juice, no added sugar', 'https://images.unsplash.com/photo-1613478223719-2ab802602423?w=400', 'Y'),
        (20, 5, 'Cold Coffee 200ml', 'Continental', 60.00, 'Ready to drink cold coffee', 'https://images.unsplash.com/photo-1517701550927-30cf4ba1dba5?w=400', 'Y'),
        (21, 5, 'Green Tea 25 Bags', 'Taj Mahal', 140.00, 'Anti-oxidant green tea', 'https://images.unsplash.com/photo-1627435601361-ec25f5b1d0e5?w=400', 'Y'),
        (22, 4, 'Potato Chips Salted 150g', 'Lays', 40.00, 'Classic salted potato chips', 'https://images.unsplash.com/photo-1566478989037-eec170784d0b?w=400', 'Y'),
        (23, 4, 'Chocolate Cookies 300g', 'Britannia', 55.00, 'Choco-chip cookies', 'https://images.unsplash.com/photo-1499636136210-6f4ee915583e?w=400', 'Y'),
        (24, 9, 'Whole Wheat Bread 400g', 'Modern', 48.00, 'Soft whole wheat bread', 'https://images.unsplash.com/photo-1509440159596-0249088772ff?w=400', 'Y'),
        (25, 9, 'Croissant Pack of 2', 'Bonvita', 90.00, 'Butter croissants, baked fresh', 'https://images.unsplash.com/photo-1555507036-ab1f4038808a?w=400', 'Y'),
        (26, 1, 'Pomegranate 1kg', 'FarmFresh', 190.00, 'Kandhari pomegranates', 'https://images.unsplash.com/photo-1615485290382-441e4d049cb5?w=400', 'Y'),
        (27, 2, 'Capsicum Green 500g', 'GreenLeaf', 34.00, 'Fresh green bell peppers', 'https://images.unsplash.com/photo-1563565375-f3fdfdbefa83?w=400', 'Y'),
        (28, 3, 'Cheese Slices 200g', 'Amul', 145.00, 'Processed cheese slices', 'https://images.unsplash.com/photo-1624806992066-5ffcf7ca186b?w=400', 'Y'),
        (29, 7, 'Shampoo 340ml', 'Organic', 210.00, 'Daily shine shampoo', 'https://images.unsplash.com/photo-1775126454577-4846f3e55cc5?w=400', 'Y'),
        (30, 8, 'Dishwash Bar 200g x3', 'Vim', 54.00, 'Lemon dishwash bars pack of 3', 'https://images.unsplash.com/photo-1583947215259-38e31be8751f?w=400', 'Y')
    ]
    cur.executemany("INSERT OR IGNORE INTO product (product_id, category_id, product_name, brand, price, description, image_url, is_active) VALUES (?,?,?,?,?,?,?,?)", products)

    # Insert Product Specifications
    specs = [
        (1, 1, '{"brand":"FarmFresh","weight":"1 kg","origin":"Kashmir","attributes":{"organic":true,"fresh":true},"tags":["organic","fresh","best_seller"]}'),
        (2, 4, '{"brand":"BerryFresh","weight":"125 g","origin":"Peru","attributes":{"organic":true},"tags":["organic","best_seller"]}'),
        (3, 11, '{"brand":"Amul","weight":"1 L","fat_percent":6,"attributes":{"fresh":true},"tags":["fresh","local"]}'),
        (4, 16, '{"brand":"India Gate","weight":"5 kg","grain_type":"Basmati","aged_months":24,"tags":["best_seller","local"]}'),
        (5, 17, '{"brand":"Aashirvaad","weight":"5 kg","flour_type":"Whole Wheat","tags":["local","best_seller"]}'),
        (6, 22, '{"brand":"Lays","weight":"150 g","flavour":"Salted","attributes":{"veg":true},"tags":["best_seller"]}'),
        (7, 24, '{"brand":"Modern","weight":"400 g","shelf_life_days":4,"attributes":{"fresh":true},"tags":["fresh"]}'),
        (8, 29, '{"brand":"Organic","volume":"340 ml","hair_type":"All","tags":["local"]}'),
        (9, 15, '{"brand":"MTR","volume":"1 L","purity":"100%","tags":["organic","local"]}'),
        (10, 5, '{"brand":"TropicalGold","weight":"1 pc","ripeness":"ready","tags":["organic","fresh"]}')
    ]
    cur.executemany("INSERT OR IGNORE INTO product_specification (specification_id, product_id, specification_json) VALUES (?,?,?)", specs)

    # Insert Inventory
    inventory = [
        (1,1,1,40,10),(2,1,2,60,15),(3,1,6,80,20),(4,1,7,100,25),(5,1,8,90,25),
        (6,1,11,35,12),(7,1,12,25,8),(8,1,16,15,5),(9,1,17,20,6),(10,1,19,30,10),
        (11,2,2,50,15),(12,2,9,35,10),(13,2,10,45,12),(14,2,11,40,12),(15,2,13,30,10),
        (16,2,14,20,6),(17,2,20,25,8),(18,2,22,60,20),(19,2,23,40,12),(20,2,24,22,8),
        (21,3,3,30,10),(22,3,4,12,5),(23,3,5,18,6),(24,3,15,8,3),(25,3,18,15,5),
        (26,3,21,20,8),(27,3,26,25,8),(28,3,27,35,10),(29,3,28,16,6),(30,3,29,12,4),
        (31,4,6,70,20),(32,4,8,85,25),(33,4,16,10,4),(34,4,17,18,6),(35,4,19,28,9),
        (36,4,22,55,18),(37,4,24,20,7),(38,4,30,40,12),(39,4,1,22,7),(40,4,11,28,10),
        (41,5,2,65,18),(42,5,7,95,25),(43,5,9,30,10),(44,5,12,22,7),(45,5,14,18,6),
        (46,5,20,30,10),(47,5,23,35,10),(48,5,24,18,6),(49,5,26,20,6),(50,5,28,14,5)
    ]
    cur.executemany("INSERT OR IGNORE INTO inventory (inventory_id, store_id, product_id, quantity, reorder_level) VALUES (?,?,?,?,?)", inventory)
    for product in cur.execute("SELECT product_id FROM product").fetchall():
        cur.execute(
            "SELECT inventory_id FROM inventory WHERE product_id = ? ORDER BY store_id LIMIT 1",
            (product[0],)
        )
        inventory_row = cur.fetchone()
        if inventory_row:
            cur.execute(
                "UPDATE inventory SET quantity = quantity + 25 WHERE inventory_id = ?",
                (inventory_row[0],)
            )
        else:
            cur.execute(
                "INSERT INTO inventory (store_id, product_id, quantity, reorder_level) VALUES (1, ?, 25, 10)",
                (product[0],)
            )
    active_stores = [
        row[0] for row in cur.execute(
            "SELECT store_id FROM store WHERE is_active = 'Y'"
        ).fetchall()
    ]
    product_ids = [row[0] for row in cur.execute("SELECT product_id FROM product").fetchall()]
    for store_id in active_stores:
        for product_id in product_ids:
            cur.execute(
                "SELECT inventory_id, quantity FROM inventory WHERE store_id = ? AND product_id = ?",
                (store_id, product_id)
            )
            inventory_row = cur.fetchone()
            if inventory_row:
                if inventory_row[1] < 25:
                    cur.execute(
                        "UPDATE inventory SET quantity = 25 WHERE inventory_id = ?",
                        (inventory_row[0],)
                    )
            else:
                cur.execute(
                    "INSERT INTO inventory (store_id, product_id, quantity, reorder_level) VALUES (?, ?, 25, 10)",
                    (store_id, product_id)
                )

    # Insert Delivery Partners
    partners = [
        (1, 'Ravi Teja', '9890010001', 'Y', 'MH12 AB 1234'),
        (2, 'Manoj Yadav', '9890010002', 'Y', 'MH12 CD 5678'),
        (3, 'Imran Khan', '9890010003', 'N', 'TN09 EF 9012'),
        (4, 'Santosh Patil', '9890010004', 'Y', 'KA05 GH 3456'),
        (5, 'Deepak Das', '9890010005', 'Y', 'WB02 IJ 7890')
    ]
    cur.executemany("INSERT OR IGNORE INTO delivery_partner (partner_id, name, phone, availability, vehicle_no) VALUES (?,?,?,?,?)", partners)

    # Insert App Users (Staff)
    app_users = [
        (1, 'admin', admin_hash, 'ADMIN', None, 'Y'),
        (2, 'manager_pune', def_hash, 'STORE_MANAGER', 1, 'Y'),
        (3, 'manager_chennai', def_hash, 'STORE_MANAGER', 2, 'Y'),
        (4, 'manager_blr', def_hash, 'STORE_MANAGER', 3, 'Y'),
        (5, 'partner_ravi', def_hash, 'DELIVERY_PARTNER', 1, 'Y'),
        (6, 'partner_manoj', def_hash, 'DELIVERY_PARTNER', 2, 'Y'),
        (7, 'partner_santosh', def_hash, 'DELIVERY_PARTNER', 4, 'Y')
    ]
    cur.executemany("INSERT OR IGNORE INTO app_user (user_id, username, password_hash, role, ref_id, is_active) VALUES (?,?,?,?,?,?)", app_users)

    # Insert Coupons
    coupons = [
        (1, 'SAVE10', 'PCT', 10, 199, '2026-01-01', '2026-12-31', 500, 7),
        (2, 'FRESH50', 'FLAT', 50, 499, '2026-01-01', '2026-11-30', 200, 3),
        (3, 'FLAT100', 'FLAT', 100, 999, '2026-02-01', '2026-12-31', 100, 1),
        (4, 'WELCOME15', 'PCT', 15, 0, '2026-01-01', '2026-06-30', 1000, 2)
    ]
    cur.executemany("INSERT OR IGNORE INTO coupon (coupon_id, coupon_code, discount_type, discount_value, min_order_amt, validity_start, validity_end, max_uses, used_count) VALUES (?,?,?,?,?,?,?,?,?)", coupons)

    # Insert Orders
    orders = [
        (1001, 1, 1, 1, '2026-10-02 10:00:00', 424.00, 42.40, 25.00, 406.60, 'DELIVERED', '{"leave_at_door":true,"note":"Call on arrival"}'),
        (1002, 2, 2, 3, '2026-10-05 11:30:00', 165.00, 0.00, 25.00, 190.00, 'DELIVERED', None),
        (1003, 3, 4, 4, '2026-10-05 14:15:00', 713.00, 71.30, 25.00, 666.70, 'DELIVERED', None),
        (1004, 4, 3, 5, '2026-10-08 09:20:00', 250.00, 25.00, 25.00, 250.00, 'DELIVERED', '{"note":"Ring bell twice"}'),
        (1005, 5, 1, 6, '2026-10-10 16:45:00', 66.00, 0.00, 25.00, 91.00, 'DELIVERED', None),
        (1006, 6, 3, 7, '2026-10-12 18:10:00', 892.00, 89.20, 25.00, 827.80, 'DELIVERED', None),
        (1007, 7, 4, 8, '2026-10-14 12:00:00', 460.00, 46.00, 25.00, 439.00, 'DELIVERED', None),
        (1008, 8, 2, 9, '2026-10-15 13:30:00', 355.00, 35.50, 25.00, 344.50, 'CANCELLED', None),
        (1009, 9, 1, 10, '2026-10-16 15:00:00', 340.00, 34.00, 25.00, 331.00, 'DELIVERED', None),
        (1010, 10, 5, 11, '2026-10-18 17:20:00', 277.00, 0.00, 25.00, 302.00, 'DELIVERED', None),
        (1011, 11, 3, 12, '2026-10-20 19:15:00', 859.00, 85.90, 25.00, 798.10, 'DISPATCHED', None),
        (1012, 12, 1, 13, '2026-10-21 10:45:00', 90.00, 9.00, 25.00, 106.00, 'PACKED', None),
        (1013, 13, 4, 14, '2026-10-22 14:00:00', 580.00, 58.00, 25.00, 547.00, 'CONFIRMED', None),
        (1014, 14, 2, 15, '2026-10-23 11:10:00', 250.00, 25.00, 25.00, 250.00, 'PLACED', '{"note":"Deliver after 6pm"}'),
        (1015, 1, 1, 17, '2026-10-24 16:30:00', 428.00, 42.80, 25.00, 410.20, 'PLACED', None)
    ]
    cur.executemany("INSERT OR IGNORE INTO orders (order_id, customer_id, store_id, address_id, order_date, subtotal, discount, delivery_charge, total_amount, status, delivery_instructions_json) VALUES (?,?,?,?,?,?,?,?,?,?,?)", orders)

    # Insert Order Items
    order_items = [
        (1001, 1, 1, 220.00), (1001, 11, 2, 66.00), (1001, 24, 1, 48.00), (1001, 2, 2, 45.00),
        (1002, 11, 1, 66.00), (1002, 12, 1, 82.00), (1002, 13, 1, 35.00), (1002, 9, 1, 22.00), (1002, 10, 1, 26.00),
        (1003, 16, 1, 649.00), (1003, 22, 1, 40.00), (1003, 30, 1, 54.00),
        (1004, 4, 1, 250.00),
        (1005, 11, 1, 66.00),
        (1006, 15, 1, 620.00), (1006, 18, 1, 210.00), (1006, 27, 1, 34.00), (1006, 28, 1, 145.00),
        (1007, 29, 1, 210.00), (1007, 19, 1, 135.00), (1007, 20, 2, 60.00), (1007, 21, 1, 140.00),
        (1008, 21, 1, 140.00), (1008, 19, 1, 135.00), (1008, 5, 1, 95.00),
        (1009, 3, 1, 180.00), (1009, 6, 2, 32.00), (1009, 17, 1, 265.00), (1009, 13, 1, 35.00),
        (1010, 2, 1, 45.00), (1010, 22, 1, 40.00), (1010, 23, 1, 55.00), (1010, 24, 1, 48.00), (1010, 13, 1, 35.00), (1010, 27, 1, 34.00), (1010, 14, 1, 58.00),
        (1011, 16, 1, 649.00), (1011, 17, 1, 265.00), (1011, 12, 1, 82.00),
        (1012, 24, 1, 48.00), (1012, 22, 1, 40.00), (1012, 23, 1, 55.00),
        (1013, 14, 1, 58.00), (1013, 15, 1, 620.00), (1013, 19, 1, 135.00),
        (1014, 4, 1, 250.00),
        (1015, 1, 1, 220.00), (1015, 11, 2, 66.00), (1015, 26, 1, 190.00), (1015, 24, 1, 48.00)
    ]
    cur.executemany("INSERT OR IGNORE INTO order_item (order_id, product_id, quantity, unit_price) VALUES (?,?,?,?)", order_items)

    # Insert Order Status History
    cur.execute("""
    INSERT OR IGNORE INTO order_status_history (order_id, status, updated_date, updated_by)
    SELECT order_id, 'PLACED', order_date, 'CUSTOMER' FROM orders
    """)
    cur.execute("""
    INSERT OR IGNORE INTO order_status_history (order_id, status, updated_date, updated_by)
    SELECT order_id, status, datetime(order_date, '+1 hour'), 'ADMIN' FROM orders WHERE status <> 'PLACED'
    """)

    # Insert Payments
    payments = [
        (1, 1001, 'UPI', 406.60, 'SUCCESS', '2026-10-02 10:05:00'),
        (2, 1002, 'CARD', 190.00, 'SUCCESS', '2026-10-05 11:35:00'),
        (3, 1003, 'UPI', 666.70, 'SUCCESS', '2026-10-05 14:20:00'),
        (4, 1004, 'CARD', 250.00, 'SUCCESS', '2026-10-08 09:25:00'),
        (5, 1005, 'COD', 91.00, 'SUCCESS', '2026-10-10 17:15:00'),
        (6, 1006, 'UPI', 827.80, 'SUCCESS', '2026-10-12 18:15:00'),
        (7, 1007, 'CARD', 439.00, 'SUCCESS', '2026-10-14 12:05:00'),
        (8, 1008, 'UPI', 344.50, 'REFUNDED', '2026-10-15 13:35:00'),
        (9, 1009, 'COD', 331.00, 'SUCCESS', '2026-10-16 15:45:00'),
        (10, 1010, 'CARD', 302.00, 'SUCCESS', '2026-10-18 17:25:00'),
        (11, 1011, 'UPI', 798.10, 'SUCCESS', '2026-10-20 19:20:00'),
        (12, 1012, 'CARD', 106.00, 'PENDING', None),
        (13, 1013, 'UPI', 547.00, 'PENDING', None),
        (14, 1014, 'CARD', 250.00, 'FAILED', '2026-10-23 11:15:00'),
        (15, 1015, 'COD', 410.20, 'PENDING', None)
    ]
    cur.executemany("INSERT OR IGNORE INTO payment (payment_id, order_id, payment_mode, amount, payment_status, paid_date) VALUES (?,?,?,?,?,?)", payments)

    # Insert Refund
    cur.execute("INSERT OR IGNORE INTO refund (refund_id, payment_id, amount, refund_status, refund_date) VALUES (1, 8, 344.50, 'PROCESSED', '2026-10-16 10:00:00')")

    # Insert Deliveries
    deliveries = [
        (1, 1001, 1, 'DELIVERED', '2026-10-02 10:10:00', '2026-10-02 10:45:00'),
        (2, 1002, 2, 'DELIVERED', '2026-10-05 11:40:00', '2026-10-05 12:15:00'),
        (3, 1003, 4, 'DELIVERED', '2026-10-05 14:25:00', '2026-10-06 10:30:00'),
        (4, 1004, 1, 'DELIVERED', '2026-10-08 09:30:00', '2026-10-08 10:00:00'),
        (5, 1005, 5, 'DELIVERED', '2026-10-10 16:50:00', '2026-10-10 17:30:00'),
        (6, 1006, 2, 'DELIVERED', '2026-10-12 18:20:00', '2026-10-12 19:00:00'),
        (7, 1007, 4, 'DELIVERED', '2026-10-14 12:10:00', '2026-10-15 11:00:00'),
        (8, 1009, 5, 'DELIVERED', '2026-10-16 15:10:00', '2026-10-16 15:50:00'),
        (9, 1010, 1, 'DELIVERED', '2026-10-18 17:30:00', '2026-10-18 18:05:00'),
        (10, 1011, 2, 'ON_THE_WAY', '2026-10-20 19:25:00', None),
        (11, 1013, 4, 'ASSIGNED', '2026-10-22 14:10:00', None)
    ]
    cur.executemany("INSERT OR IGNORE INTO delivery (delivery_id, order_id, partner_id, delivery_status, assigned_date, delivered_date) VALUES (?,?,?,?,?,?)", deliveries)

    # Insert Reviews
    reviews = [
        (1, 1, 1, 5, 'Excellent quality apples, very fresh', '2026-10-03'),
        (2, 1, 11, 5, 'Amul milk always fresh and on time', '2026-10-03'),
        (3, 2, 11, 4, 'Good milk, packaging could be better', '2026-10-06'),
        (4, 3, 16, 5, 'Best basmati rice, great aroma', '2026-10-07'),
        (5, 4, 4, 4, 'Blueberries were good but pricey', '2026-10-09'),
        (6, 6, 15, 5, 'Pure ghee, authentic taste', '2026-10-13'),
        (7, 7, 29, 4, 'Shampoo delivered quickly', '2026-10-15'),
        (8, 8, 21, 3, 'Green tea is average', '2026-10-16'),
        (9, 9, 3, 5, 'Shimla apples were crisp and sweet', '2026-10-17'),
        (10, 10, 24, 4, 'Bread fresh but delivered slightly squashed', '2026-10-19'),
        (11, 11, 17, 5, 'Aashirvaad atta, always reliable', '2026-10-21'),
        (12, 1, 24, 4, 'Good bread', '2026-10-25')
    ]
    cur.executemany("INSERT OR IGNORE INTO review (review_id, customer_id, product_id, rating, comments, review_date) VALUES (?,?,?,?,?,?)", reviews)

    # Insert Order Coupons
    order_coupons = [
        (1001, 1, 42.40), (1002, 4, 24.75), (1003, 1, 71.30), (1004, 2, 50.00),
        (1006, 1, 89.20), (1007, 1, 46.00), (1008, 4, 53.25), (1009, 1, 34.00),
        (1011, 3, 100.00), (1013, 2, 58.00), (1014, 2, 37.50), (1015, 1, 42.80)
    ]
    cur.executemany("INSERT OR IGNORE INTO order_coupon (order_id, coupon_id, discount_applied) VALUES (?,?,?)", order_coupons)

    conn.commit()
    conn.close()
    logger.info("Fallback database schema & realistic Indian grocery sample data initialized.")
