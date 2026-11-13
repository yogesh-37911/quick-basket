from database import get_db

def calculate_delivery_charge(subtotal, discount=0):
    """Business rule: orders >= 999 free (0), >= 499 is Rs 15, else Rs 25"""
    net = max(0, subtotal - discount)
    if net >= 999:
        return 0.0
    elif net >= 499:
        return 15.0
    else:
        return 25.0

def validate_coupon(coupon_code, subtotal):
    """Validate coupon code and return discount amount"""
    if not coupon_code:
        return 0.0, None
    db = get_db()
    with db:
        cur = db.cursor()
        cur.execute("""
            SELECT coupon_id, discount_type, discount_value, min_order_amt,
                   validity_end, max_uses, used_count
            FROM coupon WHERE coupon_code = ?
        """, (coupon_code.upper().strip(),))
        c = cur.fetchone()
        if not c:
            return 0.0, "Invalid coupon code"
        if c.get('used_count', 0) >= c.get('max_uses', 100):
            return 0.0, "Coupon usage limit reached"
        if subtotal < c.get('min_order_amt', 0):
            return 0.0, f"Minimum order amount of ₹{c['min_order_amt']} required"
        
        # Calculate discount
        if c['discount_type'] == 'FLAT':
            disc = min(float(c['discount_value']), float(subtotal))
        else: # PCT
            disc = round(float(subtotal) * float(c['discount_value']) / 100.0, 2)
        return disc, None

def place_order_transaction(customer_id, store_id, address_id, product_ids, quantities, payment_mode, coupon_code=None, delivery_notes=None):
    """
    Executes complete transactional order placement.
    If on Oracle, calls stored procedure PLACE_ORDER.
    If on Fallback, implements the identical atomic transaction:
      1. Lock/validate inventory
      2. Deduct stock
      3. Create order header + order items
      4. Insert payment
      5. Insert order status history
      6. Commit or Rollback
    """
    db = get_db()
    with db:
        cur = db.cursor()
        
        if getattr(db, 'is_oracle', False):
            # Real Oracle Stored Procedure execution
            try:
                raw_conn = db.raw_conn
                # Create SYS.ODCINUMBERLIST collections
                p_ids_col = raw_conn.gettype("SYS.ODCINUMBERLIST").newobject()
                p_ids_col.extend(product_ids)
                qties_col = raw_conn.gettype("SYS.ODCINUMBERLIST").newobject()
                qties_col.extend(quantities)
                
                out_order_id = cur.raw_cursor.var(int)
                cur.callproc("PLACE_ORDER", [
                    customer_id,
                    store_id,
                    address_id,
                    p_ids_col,
                    qties_col,
                    payment_mode,
                    coupon_code,
                    out_order_id
                ])
                db.commit()
                return int(out_order_id.getvalue()), None
            except Exception as e:
                db.rollback()
                return None, str(e)
        else:
            # Fallback atomic transaction
            try:
                # 1. Validate Customer
                cur.execute("SELECT customer_id FROM customer WHERE customer_id = ?", (customer_id,))
                if not cur.fetchone():
                    return None, "Customer not found."

                # 2. Check stock and compute subtotal
                subtotal = 0.0
                items_to_insert = []
                for pid, qty in zip(product_ids, quantities):
                    qty = int(qty)
                    if qty <= 0:
                        return None, "Quantity must be greater than zero."
                    
                    cur.execute("SELECT price, is_active FROM product WHERE product_id = ?", (pid,))
                    prod = cur.fetchone()
                    if not prod or prod['is_active'] != 'Y':
                        return None, f"Product ID {pid} is inactive or not found."
                    
                    price = float(prod['price'])
                    
                    cur.execute("SELECT quantity FROM inventory WHERE store_id = ? AND product_id = ?", (store_id, pid))
                    inv = cur.fetchone()
                    stock = inv['quantity'] if inv else 0
                    if stock < qty:
                        return None, f"Insufficient stock for Product ID {pid} (available: {stock})."
                    
                    subtotal += price * qty
                    items_to_insert.append((pid, qty, price))

                # 3. Apply coupon
                discount = 0.0
                coupon_id = None
                if coupon_code:
                    cur.execute("SELECT coupon_id, discount_type, discount_value, min_order_amt, max_uses, used_count FROM coupon WHERE coupon_code = ?", (coupon_code.upper().strip(),))
                    cpn = cur.fetchone()
                    if cpn and subtotal >= cpn['min_order_amt'] and cpn['used_count'] < cpn['max_uses']:
                        coupon_id = cpn['coupon_id']
                        if cpn['discount_type'] == 'FLAT':
                            discount = min(float(cpn['discount_value']), subtotal)
                        else:
                            discount = round(subtotal * float(cpn['discount_value']) / 100.0, 2)
                        cur.execute("UPDATE coupon SET used_count = used_count + 1 WHERE coupon_id = ?", (coupon_id,))

                delivery_charge = calculate_delivery_charge(subtotal, discount)
                total_amount = max(0.0, subtotal - discount + delivery_charge)

                # 4. Create Order Header
                cur.execute("""
                    INSERT INTO orders (customer_id, store_id, address_id, subtotal, discount, delivery_charge, total_amount, status, delivery_instructions_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 'PLACED', ?)
                """, (customer_id, store_id, address_id, subtotal, discount, delivery_charge, total_amount, delivery_notes))
                order_id = cur.lastrowid

                # 5. Insert Items and Deduct Inventory
                for pid, qty, price in items_to_insert:
                    cur.execute("""
                        INSERT INTO order_item (order_id, product_id, quantity, unit_price)
                        VALUES (?, ?, ?, ?)
                    """, (order_id, pid, qty, price))
                    
                    cur.execute("""
                        UPDATE inventory SET quantity = quantity - ?
                        WHERE store_id = ? AND product_id = ? AND quantity >= ?
                    """, (qty, store_id, pid, qty))
                    if cur.rowcount == 0:
                        raise Exception("Concurrent inventory deduction failed. Order aborted.")

                # 6. Payment record
                cur.execute("""
                    INSERT INTO payment (order_id, payment_mode, amount, payment_status, paid_date)
                    VALUES (?, ?, ?, 'PENDING', NULL)
                """, (order_id, payment_mode, total_amount))

                # 7. Audit History
                cur.execute("""
                    INSERT INTO order_status_history (order_id, status, updated_by)
                    VALUES (?, 'PLACED', 'CUSTOMER')
                """, (order_id,))

                # 8. Order Coupon link
                if coupon_id:
                    cur.execute("""
                        INSERT INTO order_coupon (order_id, coupon_id, discount_applied)
                        VALUES (?, ?, ?)
                    """, (order_id, coupon_id, discount))

                # 9. Assign Delivery Partner automatically if available
                cur.execute("""
                    SELECT partner_id FROM delivery_partner WHERE availability = 'Y' LIMIT 1
                """)
                partner = cur.fetchone()
                if partner:
                    cur.execute("""
                        INSERT INTO delivery (order_id, partner_id, delivery_status)
                        VALUES (?, ?, 'ASSIGNED')
                    """, (order_id, partner['partner_id']))

                db.commit()
                return order_id, None
            except Exception as e:
                db.rollback()
                return None, str(e)


def cancel_order_transaction(order_id, reason="Customer cancelled"):
    """
    Cancels an order and restores inventory (exact equivalent of cancel_order procedure).
    """
    db = get_db()
    with db:
        cur = db.cursor()
        try:
            cur.execute("SELECT status, store_id FROM orders WHERE order_id = ?", (order_id,))
            ord_row = cur.fetchone()
            if not ord_row:
                return False, "Order not found."
            
            if ord_row['status'] not in ('PLACED', 'CONFIRMED'):
                return False, f"Order cannot be cancelled in state '{ord_row['status']}'."

            # Restore inventory
            cur.execute("SELECT product_id, quantity FROM order_item WHERE order_id = ?", (order_id,))
            items = cur.fetchall()
            for it in items:
                cur.execute("""
                    UPDATE inventory SET quantity = quantity + ?
                    WHERE store_id = ? AND product_id = ?
                """, (it['quantity'], ord_row['store_id'], it['product_id']))

            # Update Order status
            cur.execute("UPDATE orders SET status = 'CANCELLED' WHERE order_id = ?", (order_id,))

            # Refund payment if already paid
            cur.execute("SELECT payment_id, amount, payment_status FROM payment WHERE order_id = ?", (order_id,))
            pay = cur.fetchone()
            if pay and pay['payment_status'] == 'SUCCESS':
                cur.execute("UPDATE payment SET payment_status = 'REFUNDED' WHERE payment_id = ?", (pay['payment_id'],))
                cur.execute("""
                    INSERT INTO refund (payment_id, amount, refund_status, refund_date)
                    VALUES (?, ?, 'PROCESSED', CURRENT_TIMESTAMP)
                """, (pay['payment_id'], pay['amount']))

            # Audit history
            cur.execute("""
                INSERT INTO order_status_history (order_id, status, updated_by)
                VALUES (?, 'CANCELLED', ?)
            """, (order_id, reason))

            # Restore coupon use count if any
            cur.execute("SELECT coupon_id FROM order_coupon WHERE order_id = ?", (order_id,))
            oc = cur.fetchone()
            if oc:
                cur.execute("UPDATE coupon SET used_count = MAX(0, used_count - 1) WHERE coupon_id = ?", (oc['coupon_id'],))

            db.commit()
            return True, None
        except Exception as e:
            db.rollback()
            return False, str(e)


def set_order_status(order_id, new_status, updated_by="STORE_MANAGER"):
    """Updates order status along with audit trail and delivery progression"""
    valid_statuses = ('PLACED', 'CONFIRMED', 'PACKED', 'DISPATCHED', 'DELIVERED', 'CANCELLED')
    if new_status not in valid_statuses:
        return False, f"Invalid status: {new_status}"

    db = get_db()
    with db:
        cur = db.cursor()
        try:
            cur.execute("SELECT status FROM orders WHERE order_id = ?", (order_id,))
            ord_row = cur.fetchone()
            if not ord_row:
                return False, "Order not found."
            
            cur_status = ord_row['status']
            if cur_status in ('DELIVERED', 'CANCELLED'):
                return False, f"Order is already {cur_status}."

            cur.execute("UPDATE orders SET status = ? WHERE order_id = ?", (new_status, order_id))
            cur.execute("""
                INSERT INTO order_status_history (order_id, status, updated_by)
                VALUES (?, ?, ?)
            """, (order_id, new_status, updated_by))

            # Sync delivery status
            if new_status == 'DISPATCHED':
                cur.execute("UPDATE delivery SET delivery_status = 'ON_THE_WAY' WHERE order_id = ?", (order_id,))
            elif new_status == 'DELIVERED':
                cur.execute("UPDATE delivery SET delivery_status = 'DELIVERED', delivered_date = CURRENT_TIMESTAMP WHERE order_id = ?", (order_id,))
                cur.execute("UPDATE payment SET payment_status = 'SUCCESS', paid_date = CURRENT_TIMESTAMP WHERE order_id = ? AND payment_status = 'PENDING'", (order_id,))

            db.commit()
            return True, None
        except Exception as e:
            db.rollback()
            return False, str(e)
