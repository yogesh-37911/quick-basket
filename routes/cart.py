from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify
from database import get_db
from routes import customer_login_required
from services.order_service import calculate_delivery_charge, validate_coupon

cart_bp = Blueprint('cart', __name__)

def _get_or_create_cart(cur, customer_id):
    cur.execute("SELECT cart_id, coupon_code FROM cart WHERE customer_id = ?", (customer_id,))
    cart = cur.fetchone()
    if not cart:
        cur.execute("INSERT INTO cart (customer_id) VALUES (?)", (customer_id,))
        cart_id = cur.lastrowid
        return {'cart_id': cart_id, 'coupon_code': None}
    return cart

@cart_bp.route('/cart')
@customer_login_required
def view_cart():
    customer_id = session['customer_id']
    db = get_db()
    with db:
        cur = db.cursor()
        cart = _get_or_create_cart(cur, customer_id)
        cart_id = cart['cart_id']
        coupon_code = cart.get('coupon_code')

        cur.execute("""
            SELECT ci.product_id, ci.quantity, p.product_name, p.brand, p.price, p.image_url,
                   (ci.quantity * p.price) as line_total,
                   IFNULL((SELECT SUM(quantity) FROM inventory WHERE product_id = p.product_id), 0) as total_stock
            FROM cart_item ci
            JOIN product p ON p.product_id = ci.product_id
            WHERE ci.cart_id = ?
            ORDER BY p.product_name
        """, (cart_id,))
        items = cur.fetchall()

    subtotal = sum(float(item['line_total']) for item in items)
    discount = 0.0
    coupon_error = None
    if coupon_code:
        discount, coupon_error = validate_coupon(coupon_code, subtotal)
        if coupon_error:
            # Auto-remove invalid coupon
            with db:
                cur = db.cursor()
                cur.execute("UPDATE cart SET coupon_code = NULL WHERE cart_id = ?", (cart_id,))
                db.commit()
            coupon_code = None

    delivery_charge = calculate_delivery_charge(subtotal, discount) if items else 0.0
    total = max(0.0, subtotal - discount + delivery_charge) if items else 0.0

    return render_template('cart/cart.html',
                           cart_items=items,
                           subtotal=subtotal,
                           discount=discount,
                           coupon_code=coupon_code,
                           delivery_charge=delivery_charge,
                           total=total)


@cart_bp.route('/cart/add', methods=['POST'])
@customer_login_required
def add_to_cart():
    customer_id = session['customer_id']
    product_id = request.form.get('product_id', type=int)
    quantity = request.form.get('quantity', 1, type=int)

    if not product_id or quantity <= 0:
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return jsonify({'success': False, 'message': 'Invalid product or quantity'}), 400
        flash("Invalid product or quantity.", "danger")
        return redirect(request.referrer or url_for('products.catalogue'))

    db = get_db()
    with db:
        cur = db.cursor()
        cart = _get_or_create_cart(cur, customer_id)
        cart_id = cart['cart_id']

        # Check existing item
        cur.execute("SELECT quantity FROM cart_item WHERE cart_id = ? AND product_id = ?", (cart_id, product_id))
        existing = cur.fetchone()

        if existing:
            new_qty = existing['quantity'] + quantity
            cur.execute("UPDATE cart_item SET quantity = ? WHERE cart_id = ? AND product_id = ?", (new_qty, cart_id, product_id))
        else:
            cur.execute("INSERT INTO cart_item (cart_id, product_id, quantity) VALUES (?, ?, ?)", (cart_id, product_id, quantity))

        db.commit()

        # Get total cart count
        cur.execute("SELECT SUM(quantity) as count FROM cart_item WHERE cart_id = ?", (cart_id,))
        count_row = cur.fetchone()
        cart_count = count_row['count'] if (count_row and count_row['count']) else 0

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return jsonify({'success': True, 'message': 'Item added to cart!', 'cart_count': cart_count})

    flash("Item added to your basket!", "success")
    return redirect(request.referrer or url_for('cart.view_cart'))


@cart_bp.route('/cart/update', methods=['POST'])
@customer_login_required
def update_quantity():
    customer_id = session['customer_id']
    product_id = request.form.get('product_id', type=int)
    action = request.form.get('action') # 'increase', 'decrease', or direct 'quantity'
    qty = request.form.get('quantity', type=int)

    db = get_db()
    with db:
        cur = db.cursor()
        cart = _get_or_create_cart(cur, customer_id)
        cart_id = cart['cart_id']

        cur.execute("SELECT quantity FROM cart_item WHERE cart_id = ? AND product_id = ?", (cart_id, product_id))
        item = cur.fetchone()
        if item:
            if action == 'increase':
                new_qty = item['quantity'] + 1
            elif action == 'decrease':
                new_qty = item['quantity'] - 1
            elif qty is not None:
                new_qty = qty
            else:
                new_qty = item['quantity']

            if new_qty <= 0:
                cur.execute("DELETE FROM cart_item WHERE cart_id = ? AND product_id = ?", (cart_id, product_id))
            else:
                cur.execute("UPDATE cart_item SET quantity = ? WHERE cart_id = ? AND product_id = ?", (new_qty, cart_id, product_id))
            db.commit()

    return redirect(url_for('cart.view_cart'))


@cart_bp.route('/cart/remove', methods=['POST'])
@customer_login_required
def remove_from_cart():
    customer_id = session['customer_id']
    product_id = request.form.get('product_id', type=int)

    db = get_db()
    with db:
        cur = db.cursor()
        cart = _get_or_create_cart(cur, customer_id)
        cur.execute("DELETE FROM cart_item WHERE cart_id = ? AND product_id = ?", (cart['cart_id'], product_id))
        db.commit()

    flash("Item removed from your basket.", "info")
    return redirect(url_for('cart.view_cart'))


@cart_bp.route('/cart/apply-coupon', methods=['POST'])
@customer_login_required
def apply_coupon():
    customer_id = session['customer_id']
    coupon_code = request.form.get('coupon_code', '').strip().upper()

    if not coupon_code:
        flash("Please enter a coupon code.", "warning")
        return redirect(url_for('cart.view_cart'))

    db = get_db()
    with db:
        cur = db.cursor()
        cart = _get_or_create_cart(cur, customer_id)
        
        # Calculate subtotal
        cur.execute("""
            SELECT SUM(ci.quantity * p.price) as subtotal
            FROM cart_item ci JOIN product p ON p.product_id = ci.product_id
            WHERE ci.cart_id = ?
        """, (cart['cart_id'],))
        row = cur.fetchone()
        subtotal = float(row['subtotal']) if (row and row['subtotal']) else 0.0

        discount, err = validate_coupon(coupon_code, subtotal)
        if err:
            flash(err, "danger")
        else:
            cur.execute("UPDATE cart SET coupon_code = ? WHERE cart_id = ?", (coupon_code, cart['cart_id']))
            db.commit()
            flash(f"Coupon '{coupon_code}' applied! You saved ₹{discount:,.2f}", "success")

    return redirect(url_for('cart.view_cart'))


@cart_bp.route('/cart/remove-coupon', methods=['POST'])
@customer_login_required
def remove_coupon():
    customer_id = session['customer_id']
    db = get_db()
    with db:
        cur = db.cursor()
        cur.execute("UPDATE cart SET coupon_code = NULL WHERE customer_id = ?", (customer_id,))
        db.commit()
    flash("Coupon removed.", "info")
    return redirect(url_for('cart.view_cart'))


@cart_bp.route('/api/cart/count')
def cart_count():
    if 'customer_id' not in session:
        return jsonify({'count': 0})
    customer_id = session['customer_id']
    db = get_db()
    with db:
        cur = db.cursor()
        cur.execute("""
            SELECT SUM(ci.quantity) as count
            FROM cart_item ci
            JOIN cart c ON c.cart_id = ci.cart_id
            WHERE c.customer_id = ?
        """, (customer_id,))
        row = cur.fetchone()
        count = row['count'] if (row and row['count']) else 0
    return jsonify({'count': count})
