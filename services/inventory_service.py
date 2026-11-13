from database import get_db

def get_product_stock(product_id, store_id=None):
    """Returns current stock of a product across all stores or for a specific store"""
    db = get_db()
    with db:
        cur = db.cursor()
        if store_id:
            cur.execute("SELECT quantity FROM inventory WHERE product_id = ? AND store_id = ?", (product_id, store_id))
            row = cur.fetchone()
            return row['quantity'] if row else 0
        else:
            cur.execute("SELECT SUM(quantity) as total_qty FROM inventory WHERE product_id = ?", (product_id,))
            row = cur.fetchone()
            return row['total_qty'] if (row and row['total_qty']) else 0

def get_low_stock_items(store_id=None):
    """Fetches all inventory items that are at or below reorder level"""
    db = get_db()
    with db:
        cur = db.cursor()
        if store_id:
            cur.execute("""
                SELECT i.inventory_id, i.store_id, s.store_name, i.product_id, p.product_name,
                       p.price, i.quantity, i.reorder_level
                FROM inventory i
                JOIN product p ON p.product_id = i.product_id
                JOIN store s ON s.store_id = i.store_id
                WHERE i.quantity <= i.reorder_level AND i.store_id = ?
                ORDER BY i.quantity ASC
            """, (store_id,))
        else:
            cur.execute("""
                SELECT i.inventory_id, i.store_id, s.store_name, i.product_id, p.product_name,
                       p.price, i.quantity, i.reorder_level
                FROM inventory i
                JOIN product p ON p.product_id = i.product_id
                JOIN store s ON s.store_id = i.store_id
                WHERE i.quantity <= i.reorder_level
                ORDER BY i.quantity ASC
            """)
        return cur.fetchall()

def update_inventory_stock(store_id, product_id, new_quantity):
    """Updates inventory quantity and ensures it cannot be negative"""
    new_quantity = int(new_quantity)
    if new_quantity < 0:
        return False, "Stock quantity cannot be negative."
    
    db = get_db()
    with db:
        cur = db.cursor()
        try:
            cur.execute("SELECT inventory_id FROM inventory WHERE store_id = ? AND product_id = ?", (store_id, product_id))
            if cur.fetchone():
                cur.execute("UPDATE inventory SET quantity = ? WHERE store_id = ? AND product_id = ?", (new_quantity, store_id, product_id))
            else:
                cur.execute("INSERT INTO inventory (store_id, product_id, quantity) VALUES (?, ?, ?)", (store_id, product_id, new_quantity))
            db.commit()
            return True, None
        except Exception as e:
            db.rollback()
            return False, str(e)
