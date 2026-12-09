import json
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from database import get_db
from routes import admin_required
from services.order_service import set_order_status
from services.inventory_service import update_inventory_stock

admin_bp = Blueprint('admin', __name__, url_prefix='/admin')

@admin_bp.route('/dashboard')
@admin_required
def dashboard():
    db = get_db()
    with db:
        cur = db.cursor()
        
        # Dashboard headline stats
        cur.execute("SELECT COUNT(*) as cnt FROM customer")
        total_customers = cur.fetchone()['cnt']

        cur.execute("SELECT COUNT(*) as cnt FROM product WHERE is_active = 'Y'")
        total_products = cur.fetchone()['cnt']

        cur.execute("SELECT COUNT(*) as cnt FROM store WHERE is_active = 'Y'")
        total_stores = cur.fetchone()['cnt']

        cur.execute("SELECT COUNT(*) as cnt FROM orders")
        total_orders = cur.fetchone()['cnt']

        cur.execute("SELECT IFNULL(SUM(total_amount), 0) as rev FROM orders WHERE status <> 'CANCELLED'")
        total_revenue = float(cur.fetchone()['rev'])

        cur.execute("SELECT COUNT(*) as cnt FROM orders WHERE status IN ('PLACED', 'CONFIRMED', 'PACKED')")
        pending_orders = cur.fetchone()['cnt']

        cur.execute("SELECT COUNT(*) as cnt FROM orders WHERE status = 'DELIVERED'")
        delivered_orders = cur.fetchone()['cnt']

        cur.execute("SELECT COUNT(*) as cnt FROM inventory WHERE quantity <= reorder_level")
        low_stock_count = cur.fetchone()['cnt']

        # Recent 8 orders
        cur.execute("""
            SELECT o.order_id, o.order_date, o.total_amount, o.status,
                   c.name as customer_name, s.store_name, p.payment_mode, p.payment_status
            FROM orders o
            JOIN customer c ON c.customer_id = o.customer_id
            JOIN store s ON s.store_id = o.store_id
            LEFT JOIN payment p ON p.order_id = o.order_id
            ORDER BY o.order_id DESC
            LIMIT 8
        """)
        recent_orders = cur.fetchall()

    stats = {
        'total_customers': total_customers,
        'total_products': total_products,
        'total_stores': total_stores,
        'total_orders': total_orders,
        'total_revenue': total_revenue,
        'pending_orders': pending_orders,
        'delivered_orders': delivered_orders,
        'low_stock_count': low_stock_count
    }

    return render_template('admin/dashboard.html', stats=stats, recent_orders=recent_orders)


# ---------------- API Endpoints for Chart.js ---------------- #

@admin_bp.route('/api/chart/daily-sales')
@admin_required
def chart_daily_sales():
    db = get_db()
    with db:
        cur = db.cursor()
        cur.execute("""
            SELECT substr(order_date, 1, 10) as sale_day, COUNT(*) as orders_count, SUM(total_amount) as sales_total
            FROM orders
            WHERE status <> 'CANCELLED'
            GROUP BY sale_day
            ORDER BY sale_day ASC
            LIMIT 14
        """)
        rows = cur.fetchall()
    return jsonify({
        'labels': [r['sale_day'] for r in rows],
        'data': [float(r['sales_total']) for r in rows],
        'counts': [int(r['orders_count']) for r in rows]
    })


@admin_bp.route('/api/chart/monthly-revenue')
@admin_required
def chart_monthly_revenue():
    db = get_db()
    with db:
        cur = db.cursor()
        cur.execute("""
            SELECT substr(order_date, 1, 7) as sale_month, SUM(total_amount) as revenue
            FROM orders
            WHERE status <> 'CANCELLED'
            GROUP BY sale_month
            ORDER BY sale_month ASC
        """)
        rows = cur.fetchall()
    return jsonify({
        'labels': [r['sale_month'] for r in rows],
        'data': [float(r['revenue']) for r in rows]
    })


@admin_bp.route('/api/chart/order-status')
@admin_required
def chart_order_status():
    db = get_db()
    with db:
        cur = db.cursor()
        cur.execute("SELECT status, COUNT(*) as count FROM orders GROUP BY status")
        rows = cur.fetchall()
    return jsonify({
        'labels': [r['status'] for r in rows],
        'data': [int(r['count']) for r in rows]
    })


@admin_bp.route('/api/chart/top-products')
@admin_required
def chart_top_products():
    db = get_db()
    with db:
        cur = db.cursor()
        cur.execute("""
            SELECT p.product_name, SUM(oi.quantity) as total_sold
            FROM order_item oi
            JOIN product p ON p.product_id = oi.product_id
            JOIN orders o ON o.order_id = oi.order_id
            WHERE o.status <> 'CANCELLED'
            GROUP BY p.product_name
            ORDER BY total_sold DESC
            LIMIT 6
        """)
        rows = cur.fetchall()
    return jsonify({
        'labels': [r['product_name'] for r in rows],
        'data': [int(r['total_sold']) for r in rows]
    })


@admin_bp.route('/api/chart/store-revenue')
@admin_required
def chart_store_revenue():
    db = get_db()
    with db:
        cur = db.cursor()
        cur.execute("""
            SELECT s.store_name, IFNULL(SUM(o.total_amount), 0) as store_rev
            FROM store s
            LEFT JOIN orders o ON o.store_id = s.store_id AND o.status <> 'CANCELLED'
            GROUP BY s.store_name
            ORDER BY store_rev DESC
        """)
        rows = cur.fetchall()
    return jsonify({
        'labels': [r['store_name'] for r in rows],
        'data': [float(r['store_rev']) for r in rows]
    })


# ---------------- Management CRUD Routes ---------------- #

@admin_bp.route('/customers')
@admin_required
def customers():
    db = get_db()
    with db:
        cur = db.cursor()
        cur.execute("""
            SELECT c.customer_id, c.name, c.email, c.phone, c.created_date,
                   COUNT(o.order_id) as total_orders,
                   IFNULL(SUM(o.total_amount), 0) as total_spent
            FROM customer c
            LEFT JOIN orders o ON o.customer_id = c.customer_id AND o.status <> 'CANCELLED'
            GROUP BY c.customer_id, c.name, c.email, c.phone, c.created_date
            ORDER BY c.customer_id ASC
        """)
        customer_list = cur.fetchall()
    return render_template('admin/customers.html', customers=customer_list)


@admin_bp.route('/products', methods=['GET', 'POST'])
@admin_required
def products():
    db = get_db()
    if request.method == 'POST':
        name = request.form.get('name')
        category_id = request.form.get('category_id', type=int)
        brand = request.form.get('brand')
        price = request.form.get('price', type=float)
        description = request.form.get('description')
        image_url = request.form.get('image_url') or 'https://images.unsplash.com/photo-1546069901-ba9599a7e63c?w=400'

        with db:
            cur = db.cursor()
            try:
                cur.execute("""
                    INSERT INTO product (category_id, product_name, brand, price, description, image_url, is_active)
                    VALUES (?, ?, ?, ?, ?, ?, 'Y')
                """, (category_id, name, brand, price, description, image_url))
                new_pid = cur.lastrowid
                
                # Default spec
                spec_json = json.dumps({"brand": brand, "attributes": {"fresh": True}})
                cur.execute("INSERT INTO product_specification (product_id, specification_json) VALUES (?, ?)", (new_pid, spec_json))
                
                # Add default inventory at Store 1
                cur.execute("INSERT INTO inventory (store_id, product_id, quantity, reorder_level) VALUES (1, ?, 50, 10)", (new_pid,))
                
                db.commit()
                flash("Product created successfully!", "success")
            except Exception as e:
                db.rollback()
                flash(f"Error adding product: {e}", "danger")

    with db:
        cur = db.cursor()
        cur.execute("""
            SELECT p.product_id, p.product_name, p.brand, p.price, p.is_active, p.image_url,
                   c.category_name,
                   IFNULL((SELECT SUM(quantity) FROM inventory WHERE product_id = p.product_id), 0) as total_stock
            FROM product p
            JOIN category c ON c.category_id = p.category_id
            ORDER BY p.product_id DESC
        """)
        prod_list = cur.fetchall()

        cur.execute("SELECT category_id, category_name FROM category ORDER BY category_name")
        categories = cur.fetchall()

    return render_template('admin/products.html', products=prod_list, categories=categories)


@admin_bp.route('/products/<int:product_id>/edit', methods=['GET', 'POST'])
@admin_required
def edit_product(product_id):
    db = get_db()
    if request.method == 'POST':
        name = request.form.get('name')
        category_id = request.form.get('category_id', type=int)
        brand = request.form.get('brand')
        price = request.form.get('price', type=float)
        description = request.form.get('description')
        image_url = request.form.get('image_url')
        is_active = 'Y' if request.form.get('is_active') else 'N'

        with db:
            cur = db.cursor()
            try:
                cur.execute("""
                    UPDATE product
                    SET category_id = ?, product_name = ?, brand = ?, price = ?, description = ?, image_url = ?, is_active = ?
                    WHERE product_id = ?
                """, (category_id, name, brand, price, description, image_url, is_active, product_id))
                db.commit()
                flash("Product updated successfully!", "success")
                return redirect(url_for('admin.products'))
            except Exception as e:
                db.rollback()
                flash(f"Update failed: {e}", "danger")

    with db:
        cur = db.cursor()
        cur.execute("SELECT * FROM product WHERE product_id = ?", (product_id,))
        prod = cur.fetchone()
        cur.execute("SELECT category_id, category_name FROM category ORDER BY category_name")
        categories = cur.fetchall()

    return render_template('admin/product_edit.html', product=prod, categories=categories)


@admin_bp.route('/products/<int:product_id>/toggle', methods=['POST'])
@admin_required
def toggle_product(product_id):
    db = get_db()
    with db:
        cur = db.cursor()
        cur.execute("SELECT is_active FROM product WHERE product_id = ?", (product_id,))
        p = cur.fetchone()
        if p:
            new_status = 'N' if p['is_active'] == 'Y' else 'Y'
            cur.execute("UPDATE product SET is_active = ? WHERE product_id = ?", (new_status, product_id))
            db.commit()
            flash("Product status updated.", "info")
    return redirect(url_for('admin.products'))


@admin_bp.route('/categories', methods=['GET', 'POST'])
@admin_required
def categories():
    if request.method == 'POST':
        name = request.form.get('name')
        parent_id = request.form.get('parent_category_id', type=int) or None
        db = get_db()
        with db:
            cur = db.cursor()
            try:
                cur.execute("INSERT INTO category (category_name, parent_category_id) VALUES (?, ?)", (name, parent_id))
                db.commit()
                flash("Category added successfully!", "success")
            except Exception as e:
                db.rollback()
                flash(f"Error: {e}", "danger")

    db = get_db()
    with db:
        cur = db.cursor()
        cur.execute("""
            SELECT c.category_id, c.category_name, c.parent_category_id, p.category_name as parent_name,
                   (SELECT COUNT(*) FROM product WHERE category_id = c.category_id) as prod_count
            FROM category c
            LEFT JOIN category p ON p.category_id = c.parent_category_id
            ORDER BY c.category_id ASC
        """)
        cats = cur.fetchall()

    return render_template('admin/categories.html', categories=cats)


@admin_bp.route('/vendors', methods=['GET', 'POST'])
@admin_required
def vendors():
    if request.method == 'POST':
        name = request.form.get('name')
        email = request.form.get('email')
        phone = request.form.get('phone')
        db = get_db()
        with db:
            cur = db.cursor()
            try:
                cur.execute("INSERT INTO vendor (vendor_name, contact_email, contact_phone) VALUES (?, ?, ?)", (name, email, phone))
                db.commit()
                flash("Vendor registered!", "success")
            except Exception as e:
                db.rollback()
                flash(f"Error: {e}", "danger")

    db = get_db()
    with db:
        cur = db.cursor()
        cur.execute("""
            SELECT v.vendor_id, v.vendor_name, v.contact_email, v.contact_phone,
                   (SELECT COUNT(*) FROM store WHERE vendor_id = v.vendor_id) as store_count
            FROM vendor v
            ORDER BY v.vendor_id ASC
        """)
        vendor_list = cur.fetchall()

    return render_template('admin/vendors.html', vendors=vendor_list)


@admin_bp.route('/stores', methods=['GET', 'POST'])
@admin_required
def stores():
    if request.method == 'POST':
        vendor_id = request.form.get('vendor_id', type=int)
        name = request.form.get('name')
        city = request.form.get('city')
        pincode = request.form.get('pincode')
        db = get_db()
        with db:
            cur = db.cursor()
            try:
                cur.execute("INSERT INTO store (vendor_id, store_name, city, pincode, is_active) VALUES (?, ?, ?, ?, 'Y')", (vendor_id, name, city, pincode))
                db.commit()
                flash("Store created!", "success")
            except Exception as e:
                db.rollback()
                flash(f"Error: {e}", "danger")

    db = get_db()
    with db:
        cur = db.cursor()
        cur.execute("""
            SELECT s.store_id, s.store_name, s.city, s.pincode, s.is_active, v.vendor_name,
                   (SELECT COUNT(*) FROM inventory WHERE store_id = s.store_id) as stocked_products
            FROM store s
            JOIN vendor v ON v.vendor_id = s.vendor_id
            ORDER BY s.store_id ASC
        """)
        store_list = cur.fetchall()
        cur.execute("SELECT vendor_id, vendor_name FROM vendor ORDER BY vendor_name")
        vendors_list = cur.fetchall()

    return render_template('admin/stores.html', stores=store_list, vendors=vendors_list)


@admin_bp.route('/inventory', methods=['GET', 'POST'])
@admin_required
def inventory():
    store_id = request.args.get('store_id', type=int)
    if request.method == 'POST':
        inv_id = request.form.get('inventory_id', type=int)
        new_qty = request.form.get('quantity', type=int)
        if not inv_id or new_qty is None or new_qty < 0:
            flash("Enter a valid inventory item and non-negative quantity.", "danger")
            return redirect(url_for('admin.inventory', store_id=store_id))

        db = get_db()
        with db:
            cur = db.cursor()
            try:
                cur.execute("UPDATE inventory SET quantity = ? WHERE inventory_id = ?", (new_qty, inv_id))
                if cur.rowcount == 1:
                    db.commit()
                    flash("Stock updated!", "success")
                else:
                    db.rollback()
                    flash("Inventory item not found.", "danger")
            except Exception as e:
                db.rollback()
                flash(f"Error: {e}", "danger")
        return redirect(url_for('admin.inventory', store_id=store_id))

    db = get_db()
    with db:
        cur = db.cursor()
        query = """
            SELECT i.inventory_id, i.store_id, i.product_id, i.quantity, i.reorder_level,
                   s.store_name, p.product_name, p.brand, p.price
            FROM inventory i
            JOIN store s ON s.store_id = i.store_id
            JOIN product p ON p.product_id = i.product_id
        """
        params = []
        if store_id:
            query += " WHERE i.store_id = ?"
            params.append(store_id)
        query += " ORDER BY i.quantity ASC"
        
        cur.execute(query, params)
        inv_rows = cur.fetchall()

        cur.execute("SELECT store_id, store_name FROM store WHERE is_active = 'Y'")
        stores = cur.fetchall()

    return render_template('admin/inventory.html', inventory=inv_rows, stores=stores, current_store=store_id)


@admin_bp.route('/orders')
@admin_required
def orders():
    status_filter = request.args.get('status', '').strip()
    db = get_db()
    with db:
        cur = db.cursor()
        query = """
            SELECT o.order_id, o.order_date, o.total_amount, o.status,
                   c.name as customer_name, s.store_name,
                   p.payment_mode, p.payment_status
            FROM orders o
            JOIN customer c ON c.customer_id = o.customer_id
            JOIN store s ON s.store_id = o.store_id
            LEFT JOIN payment p ON p.order_id = o.order_id
        """
        params = []
        if status_filter:
            query += " WHERE o.status = ?"
            params.append(status_filter)
        query += " ORDER BY o.order_id DESC"
        cur.execute(query, params)
        order_list = cur.fetchall()

    return render_template('admin/orders.html', orders=order_list, current_status=status_filter)


@admin_bp.route('/orders/<int:order_id>')
@admin_required
def order_detail(order_id):
    db = get_db()
    with db:
        cur = db.cursor()
        cur.execute("""
            SELECT o.order_id, o.order_date, o.subtotal, o.discount, o.delivery_charge,
                   o.total_amount, o.status, o.delivery_instructions_json,
                   c.name as customer_name, c.email as customer_email, c.phone as customer_phone,
                   s.store_name,
                   a.street, a.city, a.pincode
            FROM orders o
            JOIN customer c ON c.customer_id = o.customer_id
            JOIN store s ON s.store_id = o.store_id
            LEFT JOIN address a ON a.address_id = o.address_id
            WHERE o.order_id = ?
        """, (order_id,))
        order = cur.fetchone()

        cur.execute("""
            SELECT oi.product_id, oi.quantity, oi.unit_price, (oi.quantity * oi.unit_price) as line_total,
                   p.product_name, p.brand, p.image_url
            FROM order_item oi
            JOIN product p ON p.product_id = oi.product_id
            WHERE oi.order_id = ?
        """, (order_id,))
        items = cur.fetchall()

        cur.execute("SELECT * FROM payment WHERE order_id = ?", (order_id,))
        payment = cur.fetchone()

        cur.execute("""
            SELECT d.delivery_id, d.delivery_status, dp.name as partner_name, dp.phone as partner_phone
            FROM delivery d
            LEFT JOIN delivery_partner dp ON dp.partner_id = d.partner_id
            WHERE d.order_id = ?
        """, (order_id,))
        delivery = cur.fetchone()

        cur.execute("SELECT * FROM order_status_history WHERE order_id = ? ORDER BY history_id ASC", (order_id,))
        history = cur.fetchall()

        cur.execute("SELECT partner_id, name, phone FROM delivery_partner WHERE availability = 'Y'")
        partners = cur.fetchall()

    return render_template('admin/order_detail.html',
                           order=order,
                           items=items,
                           payment=payment,
                           delivery=delivery,
                           history=history,
                           partners=partners)


@admin_bp.route('/orders/<int:order_id>/status', methods=['POST'])
@admin_required
def update_status(order_id):
    new_status = request.form.get('status')
    success, err = set_order_status(order_id, new_status, updated_by="ADMIN")
    if success:
        flash(f"Order status updated to {new_status}.", "success")
    else:
        flash(f"Status update failed: {err}", "danger")
    return redirect(url_for('admin.order_detail', order_id=order_id))


@admin_bp.route('/payments')
@admin_required
def payments():
    db = get_db()
    with db:
        cur = db.cursor()
        cur.execute("""
            SELECT p.payment_id, p.order_id, p.payment_mode, p.amount, p.payment_status, p.paid_date,
                   c.name as customer_name
            FROM payment p
            JOIN orders o ON o.order_id = p.order_id
            JOIN customer c ON c.customer_id = o.customer_id
            ORDER BY p.payment_id DESC
        """)
        payment_list = cur.fetchall()

    return render_template('admin/payments.html', payments=payment_list)


@admin_bp.route('/delivery-partners', methods=['GET', 'POST'])
@admin_required
def delivery_partners():
    db = get_db()
    if request.method == 'POST':
        name = request.form.get('name')
        phone = request.form.get('phone')
        vehicle_no = request.form.get('vehicle_no')
        with db:
            cur = db.cursor()
            try:
                cur.execute("INSERT INTO delivery_partner (name, phone, availability, vehicle_no) VALUES (?, ?, 'Y', ?)", (name, phone, vehicle_no))
                db.commit()
                flash("Delivery partner added!", "success")
            except Exception as e:
                db.rollback()
                flash(f"Error: {e}", "danger")

    with db:
        cur = db.cursor()
        cur.execute("""
            SELECT dp.partner_id, dp.name, dp.phone, dp.availability, dp.vehicle_no,
                   (SELECT COUNT(*) FROM delivery WHERE partner_id = dp.partner_id AND delivery_status <> 'DELIVERED') as active_deliveries
            FROM delivery_partner dp
            ORDER BY dp.partner_id ASC
        """)
        partners_list = cur.fetchall()

    return render_template('admin/delivery_partners.html', partners=partners_list)


@admin_bp.route('/coupons', methods=['GET', 'POST'])
@admin_required
def coupons():
    db = get_db()
    if request.method == 'POST':
        code = request.form.get('code', '').strip().upper()
        disc_type = request.form.get('discount_type')
        val = request.form.get('value', type=float)
        min_amt = request.form.get('min_order_amt', 0, type=float)
        max_uses = request.form.get('max_uses', 100, type=int)
        start_date = request.form.get('start_date') or '2026-01-01'
        end_date = request.form.get('end_date') or '2026-12-31'

        with db:
            cur = db.cursor()
            try:
                cur.execute("""
                    INSERT INTO coupon (coupon_code, discount_type, discount_value, min_order_amt, validity_start, validity_end, max_uses, used_count)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 0)
                """, (code, disc_type, val, min_amt, start_date, end_date, max_uses))
                db.commit()
                flash("Coupon created!", "success")
            except Exception as e:
                db.rollback()
                flash(f"Error creating coupon: {e}", "danger")

    with db:
        cur = db.cursor()
        cur.execute("SELECT * FROM coupon ORDER BY coupon_id DESC")
        coupons_list = cur.fetchall()

    return render_template('admin/coupons.html', coupons=coupons_list)


@admin_bp.route('/reports')
@admin_required
def reports():
    db = get_db()
    with db:
        cur = db.cursor()
        # Top spending customers
        cur.execute("""
            SELECT c.customer_id, c.name, c.email, COUNT(o.order_id) as order_count, SUM(o.total_amount) as total_spent
            FROM customer c
            JOIN orders o ON o.customer_id = c.customer_id AND o.status <> 'CANCELLED'
            GROUP BY c.customer_id, c.name, c.email
            ORDER BY total_spent DESC
            LIMIT 10
        """)
        top_customers = cur.fetchall()

        # Low stock products across all stores
        cur.execute("""
            SELECT s.store_name, p.product_name, i.quantity, i.reorder_level
            FROM inventory i
            JOIN store s ON s.store_id = i.store_id
            JOIN product p ON p.product_id = i.product_id
            WHERE i.quantity <= i.reorder_level
            ORDER BY i.quantity ASC
        """)
        low_stock_rows = cur.fetchall()

    return render_template('admin/reports.html', top_customers=top_customers, low_stock=low_stock_rows)
