import json
from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from database import get_db
from routes import customer_login_required
from services.order_service import calculate_delivery_charge, validate_coupon, place_order_transaction, cancel_order_transaction

orders_bp = Blueprint('orders', __name__)

@orders_bp.route('/checkout')
@customer_login_required
def checkout():
    customer_id = session['customer_id']
    db = get_db()
    with db:
        cur = db.cursor()
        
        # Get addresses
        cur.execute("SELECT address_id, street, city, pincode, is_default FROM address WHERE customer_id = ? ORDER BY is_default DESC, address_id DESC", (customer_id,))
        addresses = cur.fetchall()

        # Get stores
        cur.execute("SELECT store_id, store_name, city FROM store WHERE is_active = 'Y' ORDER BY store_id")
        stores = cur.fetchall()

        # Get cart items
        cur.execute("""
            SELECT ci.product_id, ci.quantity, p.product_name, p.price, (ci.quantity * p.price) as line_total
            FROM cart_item ci
            JOIN cart c ON c.cart_id = ci.cart_id
            JOIN product p ON p.product_id = ci.product_id
            WHERE c.customer_id = ?
        """, (customer_id,))
        items = cur.fetchall()

        if not items:
            flash("Your basket is empty. Add products before checking out.", "warning")
            return redirect(url_for('products.catalogue'))

        cur.execute("SELECT coupon_code FROM cart WHERE customer_id = ?", (customer_id,))
        cart_row = cur.fetchone()
        coupon_code = cart_row.get('coupon_code') if cart_row else None

    subtotal = sum(float(it['line_total']) for it in items)
    discount = 0.0
    if coupon_code:
        discount, _ = validate_coupon(coupon_code, subtotal)
    delivery_charge = calculate_delivery_charge(subtotal, discount)
    total = max(0.0, subtotal - discount + delivery_charge)

    return render_template('cart/checkout.html',
                           addresses=addresses,
                           stores=stores,
                           cart_items=items,
                           subtotal=subtotal,
                           discount=discount,
                           delivery_charge=delivery_charge,
                           total=total,
                           coupon_code=coupon_code)


@orders_bp.route('/checkout/place', methods=['POST'])
@customer_login_required
def place_order():
    customer_id = session['customer_id']
    address_id = request.form.get('address_id', type=int)
    store_id = request.form.get('store_id', 1, type=int)
    payment_mode = request.form.get('payment_mode', 'UPI').strip().upper()
    delivery_notes = request.form.get('delivery_notes', '').strip()

    if payment_mode not in ('UPI', 'CARD', 'COD'):
        flash("Please select a valid payment method.", "danger")
        return redirect(url_for('orders.checkout'))

    if not address_id:
        flash("Please select a delivery address.", "danger")
        return redirect(url_for('orders.checkout'))

    notes_json = json.dumps({"note": delivery_notes}) if delivery_notes else None

    db = get_db()
    with db:
        cur = db.cursor()
        # Fetch cart items
        cur.execute("""
            SELECT ci.product_id, ci.quantity, c.cart_id, c.coupon_code
            FROM cart_item ci
            JOIN cart c ON c.cart_id = ci.cart_id
            WHERE c.customer_id = ?
        """, (customer_id,))
        cart_rows = cur.fetchall()

        if not cart_rows:
            flash("Your cart is empty.", "danger")
            return redirect(url_for('products.catalogue'))

        cart_id = cart_rows[0]['cart_id']
        coupon_code = cart_rows[0]['coupon_code']
        product_ids = [r['product_id'] for r in cart_rows]
        quantities = [r['quantity'] for r in cart_rows]

    # Execute transactional order placement
    order_id, err = place_order_transaction(
        customer_id=customer_id,
        store_id=store_id,
        address_id=address_id,
        product_ids=product_ids,
        quantities=quantities,
        payment_mode=payment_mode,
        coupon_code=coupon_code,
        delivery_notes=notes_json
    )

    if err:
        flash(f"Order placement failed: {err}", "danger")
        return redirect(url_for('orders.checkout'))

    # Clear cart on successful order
    db = get_db()
    with db:
        cur = db.cursor()
        cur.execute("DELETE FROM cart_item WHERE cart_id = ?", (cart_id,))
        cur.execute("UPDATE cart SET coupon_code = NULL WHERE cart_id = ?", (cart_id,))
        db.commit()

    if payment_mode in ('UPI', 'CARD'):
        return redirect(url_for('payments.payment_page', order_id=order_id))
    else:
        return redirect(url_for('orders.confirmation', order_id=order_id))


@orders_bp.route('/orders')
@customer_login_required
def my_orders():
    customer_id = session['customer_id']
    db = get_db()
    with db:
        cur = db.cursor()
        cur.execute("""
            SELECT o.order_id, o.order_date, o.total_amount, o.status, o.subtotal, o.discount,
                   p.payment_mode, p.payment_status,
                   s.store_name,
                   (SELECT COUNT(*) FROM order_item WHERE order_id = o.order_id) as item_count
            FROM orders o
            JOIN store s ON s.store_id = o.store_id
            LEFT JOIN payment p ON p.order_id = o.order_id
            WHERE o.customer_id = ?
            ORDER BY o.order_id DESC
        """, (customer_id,))
        orders = cur.fetchall()

    return render_template('orders/my_orders.html', orders=orders)


@orders_bp.route('/orders/<int:order_id>')
@customer_login_required
def order_detail(order_id):
    customer_id = session['customer_id']
    db = get_db()
    with db:
        cur = db.cursor()
        
        # Order header
        cur.execute("""
            SELECT o.order_id, o.order_date, o.subtotal, o.discount, o.delivery_charge,
                   o.total_amount, o.status, o.delivery_instructions_json,
                   s.store_name, s.city as store_city,
                   a.street, a.city as delivery_city, a.pincode
            FROM orders o
            JOIN store s ON s.store_id = o.store_id
            LEFT JOIN address a ON a.address_id = o.address_id
            WHERE o.order_id = ? AND o.customer_id = ?
        """, (order_id, customer_id))
        order = cur.fetchone()

        if not order:
            flash("Order not found.", "danger")
            return redirect(url_for('orders.my_orders'))

        # Items
        cur.execute("""
            SELECT oi.product_id, oi.quantity, oi.unit_price, (oi.quantity * oi.unit_price) as line_total,
                   p.product_name, p.brand, p.image_url
            FROM order_item oi
            JOIN product p ON p.product_id = oi.product_id
            WHERE oi.order_id = ?
        """, (order_id,))
        items = cur.fetchall()

        # Payment
        cur.execute("SELECT payment_id, payment_mode, amount, payment_status, paid_date FROM payment WHERE order_id = ?", (order_id,))
        payment = cur.fetchone()

        # Delivery & Partner
        cur.execute("""
            SELECT d.delivery_id, d.delivery_status, d.assigned_date, d.delivered_date,
                   dp.name as partner_name, dp.phone as partner_phone, dp.vehicle_no
            FROM delivery d
            LEFT JOIN delivery_partner dp ON dp.partner_id = d.partner_id
            WHERE d.order_id = ?
        """, (order_id,))
        delivery = cur.fetchone()

        # Status History
        cur.execute("""
            SELECT history_id, status, updated_date, updated_by
            FROM order_status_history
            WHERE order_id = ?
            ORDER BY history_id ASC
        """, (order_id,))
        history = cur.fetchall()

    return render_template('orders/order_detail.html',
                           order=order,
                           items=items,
                           payment=payment,
                           delivery=delivery,
                           history=history)


@orders_bp.route('/orders/<int:order_id>/cancel', methods=['POST'])
@customer_login_required
def cancel_order(order_id):
    customer_id = session['customer_id']
    reason = request.form.get('reason', 'Customer requested cancellation')

    db = get_db()
    with db:
        cur = db.cursor()
        cur.execute("SELECT customer_id FROM orders WHERE order_id = ?", (order_id,))
        ord_row = cur.fetchone()
        if not ord_row or ord_row['customer_id'] != customer_id:
            flash("Unauthorized or order not found.", "danger")
            return redirect(url_for('orders.my_orders'))

    success, err = cancel_order_transaction(order_id, reason=reason)
    if success:
        flash("Order successfully cancelled and inventory restored.", "success")
    else:
        flash(f"Could not cancel order: {err}", "danger")

    return redirect(url_for('orders.order_detail', order_id=order_id))


@orders_bp.route('/orders/<int:order_id>/track')
@customer_login_required
def track(order_id):
    customer_id = session['customer_id']
    db = get_db()
    with db:
        cur = db.cursor()
        cur.execute("""
            SELECT o.order_id, o.order_date, o.status, o.total_amount,
                   a.street, a.city, a.pincode,
                   d.delivery_status, dp.name as partner_name, dp.phone as partner_phone
            FROM orders o
            LEFT JOIN address a ON a.address_id = o.address_id
            LEFT JOIN delivery d ON d.order_id = o.order_id
            LEFT JOIN delivery_partner dp ON dp.partner_id = d.partner_id
            WHERE o.order_id = ? AND o.customer_id = ?
        """, (order_id, customer_id))
        order = cur.fetchone()

        if not order:
            flash("Order not found.", "danger")
            return redirect(url_for('orders.my_orders'))

        cur.execute("SELECT status, updated_date, updated_by FROM order_status_history WHERE order_id = ? ORDER BY history_id ASC", (order_id,))
        history = cur.fetchall()

    return render_template('orders/track.html', order=order, history=history)


@orders_bp.route('/orders/<int:order_id>/confirmation')
@customer_login_required
def confirmation(order_id):
    customer_id = session['customer_id']
    db = get_db()
    with db:
        cur = db.cursor()
        cur.execute("""
            SELECT o.order_id, o.order_date, o.total_amount, o.status,
                   p.payment_mode, p.payment_status,
                   a.street, a.city, a.pincode
            FROM orders o
            LEFT JOIN payment p ON p.order_id = o.order_id
            LEFT JOIN address a ON a.address_id = o.address_id
            WHERE o.order_id = ? AND o.customer_id = ?
        """, (order_id, customer_id))
        order = cur.fetchone()

    if not order:
        return redirect(url_for('orders.my_orders'))

    return render_template('orders/confirmation.html', order=order)
