from datetime import datetime
from database import get_db

def process_simulated_payment(order_id, payment_mode):
    """Simulates instant payment success or pending for COD"""
    db = get_db()
    with db:
        cur = db.cursor()
        try:
            cur.execute("SELECT order_id, total_amount FROM orders WHERE order_id = ?", (order_id,))
            ord_row = cur.fetchone()
            if not ord_row:
                return False, "Order not found."
            
            amount = ord_row['total_amount']
            status = 'PENDING' if payment_mode == 'COD' else 'SUCCESS'
            paid_date = None if payment_mode == 'COD' else datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            cur.execute("SELECT payment_id FROM payment WHERE order_id = ?", (order_id,))
            pay = cur.fetchone()
            if pay:
                cur.execute("""
                    UPDATE payment SET payment_mode = ?, amount = ?, payment_status = ?, paid_date = ?
                    WHERE order_id = ?
                """, (payment_mode, amount, status, paid_date, order_id))
            else:
                cur.execute("""
                    INSERT INTO payment (order_id, payment_mode, amount, payment_status, paid_date)
                    VALUES (?, ?, ?, ?, ?)
                """, (order_id, payment_mode, amount, status, paid_date))

            # If paid online successfully, advance order to CONFIRMED
            if status == 'SUCCESS':
                cur.execute("UPDATE orders SET status = 'CONFIRMED' WHERE order_id = ? AND status = 'PLACED'", (order_id,))
                cur.execute("""
                    INSERT INTO order_status_history (order_id, status, updated_by)
                    VALUES (?, 'CONFIRMED', 'PAYMENT_GATEWAY')
                """, (order_id,))

            db.commit()
            return True, None
        except Exception as e:
            db.rollback()
            return False, str(e)
