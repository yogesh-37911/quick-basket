from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from database import get_db
from routes import store_manager_required
from services.order_service import set_order_status
from services.inventory_service import update_inventory_stock

store_bp = Blueprint('store', __name__, url_prefix='/store')

@store_bp.route('/dashboard')
@store_manager_required
def dashboard():
    store_id = session.get('ref_id') or 1
    db = get_db()
    with db:
        cur = db.cursor()
        cur.execute("SELECT store_name, city FROM store WHERE store_id = ?", (store_id,))
        store_info = cur.fetchone()

        # Stats
        cur.execute("SELECT COUNT(*) as prod_count FROM inventory WHERE store_id = ?", (store_id,))
        total_prods = cur.fetchone()['prod_count']

        cur.execute("SELECT COUNT(*) as low_stock FROM inventory WHERE store_id = ? AND quantity <= reorder_level", (store_id,))
        low_stock = cur.fetchone()['low_stock']

        cur.execute("SELECT COUNT(*) as pending_orders FROM orders WHERE store_id = ? AND status IN ('PLACED', 'CONFIRMED', 'PACKED')", (store_id,))
        pending_orders = cur.fetchone()['pending_orders']

        # Recent incoming orders
        cur.execute("""
            SELECT o.order_id, o.order_date, o.total_amount, o.status,
                   c.name as customer_name, p.payment_mode, p.payment_status
            FROM orders o
            JOIN customer c ON c.customer_id = o.customer_id
            LEFT JOIN payment p ON p.order_id = o.order_id
            WHERE o.store_id = ?
            ORDER BY o.order_id DESC
            LIMIT 10
        """, (store_id,))
        recent_orders = cur.fetchall()

    stats = {
        'total_products': total_prods,
        'low_stock': low_stock,
        'pending_orders': pending_orders,
        'store_name': store_info['store_name'] if store_info else 'QuickBasket Store'
    }

    return render_template('store/dashboard.html', stats=stats, recent_orders=recent_orders)


@store_bp.route('/products')
@store_manager_required
def products():
    store_id = session.get('ref_id') or 1
    db = get_db()
    with db:
        cur = db.cursor()
        cur.execute("""
            SELECT p.product_id, p.product_name, p.brand, p.price, c.category_name,
                   i.quantity, i.reorder_level
            FROM inventory i
            JOIN product p ON p.product_id = i.product_id
            JOIN category c ON c.category_id = p.category_id
            WHERE i.store_id = ?
            ORDER BY p.product_name ASC
        """, (store_id,))
        prod_list = cur.fetchall()

    return render_template('store/products.html', products=prod_list)


@store_bp.route('/inventory', methods=['GET', 'POST'])
@store_manager_required
def inventory():
    store_id = session.get('ref_id') or 1
    db = get_db()
    if request.method == 'POST':
        product_id = request.form.get('product_id', type=int)
        quantity = request.form.get('quantity', type=int)
        success, err = update_inventory_stock(store_id, product_id, quantity)
        if success:
            flash("Stock quantity updated successfully!", "success")
        else:
            flash(f"Error: {err}", "danger")

    with db:
        cur = db.cursor()
        cur.execute("""
            SELECT i.inventory_id, i.product_id, p.product_name, p.brand, p.price,
                   i.quantity, i.reorder_level
            FROM inventory i
            JOIN product p ON p.product_id = i.product_id
            WHERE i.store_id = ?
            ORDER BY i.quantity ASC
        """, (store_id,))
        inv_list = cur.fetchall()

    return render_template('store/inventory.html', inventory=inv_list)


@store_bp.route('/orders')
@store_manager_required
def orders():
    store_id = session.get('ref_id') or 1
    db = get_db()
    with db:
        cur = db.cursor()
        cur.execute("""
            SELECT o.order_id, o.order_date, o.total_amount, o.status,
                   c.name as customer_name, c.phone as customer_phone,
                   p.payment_mode, p.payment_status
            FROM orders o
            JOIN customer c ON c.customer_id = o.customer_id
            LEFT JOIN payment p ON p.order_id = o.order_id
            WHERE o.store_id = ?
            ORDER BY o.order_id DESC
        """, (store_id,))
        order_list = cur.fetchall()

    return render_template('store/orders.html', orders=order_list)


@store_bp.route('/orders/<int:order_id>')
@store_manager_required
def order_detail(order_id):
    store_id = session.get('ref_id') or 1
    db = get_db()
    with db:
        cur = db.cursor()
        cur.execute("""
            SELECT o.order_id, o.order_date, o.total_amount, o.status, o.subtotal, o.discount,
                   c.name as customer_name, c.phone as customer_phone,
                   a.street, a.city, a.pincode
            FROM orders o
            JOIN customer c ON c.customer_id = o.customer_id
            LEFT JOIN address a ON a.address_id = o.address_id
            WHERE o.order_id = ? AND o.store_id = ?
        """, (order_id, store_id))
        order = cur.fetchone()

        if not order:
            flash("Order not found.", "danger")
            return redirect(url_for('store.orders'))

        cur.execute("""
            SELECT oi.quantity, oi.unit_price, p.product_name, p.brand
            FROM order_item oi
            JOIN product p ON p.product_id = oi.product_id
            WHERE oi.order_id = ?
        """, (order_id,))
        items = cur.fetchall()

    return render_template('store/order_detail.html', order=order, items=items)


@store_bp.route('/orders/<int:order_id>/status', methods=['POST'])
@store_manager_required
def update_status(order_id):
    new_status = request.form.get('status')
    success, err = set_order_status(order_id, new_status, updated_by="STORE_MANAGER")
    if success:
        flash(f"Order status updated to {new_status}.", "success")
    else:
        flash(f"Update failed: {err}", "danger")
    return redirect(url_for('store.order_detail', order_id=order_id))
