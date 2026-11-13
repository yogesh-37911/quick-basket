from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from database import get_db
from routes import delivery_partner_required
from services.order_service import set_order_status

delivery_bp = Blueprint('delivery', __name__, url_prefix='/delivery')

@delivery_bp.route('/dashboard')
@delivery_partner_required
def dashboard():
    partner_id = session.get('ref_id') or 1
    db = get_db()
    with db:
        cur = db.cursor()
        # Active assignments
        cur.execute("""
            SELECT d.delivery_id, d.order_id, d.delivery_status, d.assigned_date,
                   o.total_amount, o.status as order_status,
                   c.name as customer_name, c.phone as customer_phone,
                   a.street, a.city, a.pincode,
                   s.store_name
            FROM delivery d
            JOIN orders o ON o.order_id = d.order_id
            JOIN customer c ON c.customer_id = o.customer_id
            JOIN store s ON s.store_id = o.store_id
            LEFT JOIN address a ON a.address_id = o.address_id
            WHERE d.partner_id = ? AND d.delivery_status <> 'DELIVERED'
            ORDER BY d.delivery_id DESC
        """, (partner_id,))
        active_deliveries = cur.fetchall()

        # Stats
        cur.execute("SELECT COUNT(*) as completed_today FROM delivery WHERE partner_id = ? AND delivery_status = 'DELIVERED'", (partner_id,))
        stats = cur.fetchone()

    return render_template('delivery/dashboard.html', deliveries=active_deliveries, stats=stats)


@delivery_bp.route('/<int:delivery_id>')
@delivery_partner_required
def detail(delivery_id):
    db = get_db()
    with db:
        cur = db.cursor()
        cur.execute("""
            SELECT d.delivery_id, d.order_id, d.delivery_status, d.assigned_date, d.delivered_date,
                   o.total_amount, o.status as order_status, o.delivery_instructions_json,
                   c.name as customer_name, c.phone as customer_phone,
                   a.street, a.city, a.pincode,
                   s.store_name, s.city as store_city
            FROM delivery d
            JOIN orders o ON o.order_id = d.order_id
            JOIN customer c ON c.customer_id = o.customer_id
            JOIN store s ON s.store_id = o.store_id
            LEFT JOIN address a ON a.address_id = o.address_id
            WHERE d.delivery_id = ?
        """, (delivery_id,))
        delivery = cur.fetchone()

        if not delivery:
            flash("Delivery not found.", "danger")
            return redirect(url_for('delivery.dashboard'))

        cur.execute("""
            SELECT oi.quantity, oi.unit_price, p.product_name, p.brand
            FROM order_item oi
            JOIN product p ON p.product_id = oi.product_id
            WHERE oi.order_id = ?
        """, (delivery['order_id'],))
        items = cur.fetchall()

    return render_template('delivery/detail.html', delivery=delivery, items=items)


@delivery_bp.route('/<int:delivery_id>/update-status', methods=['POST'])
@delivery_partner_required
def update_status(delivery_id):
    new_status = request.form.get('status')
    db = get_db()
    with db:
        cur = db.cursor()
        cur.execute("SELECT order_id FROM delivery WHERE delivery_id = ?", (delivery_id,))
        row = cur.fetchone()
        if not row:
            flash("Delivery not found.", "danger")
            return redirect(url_for('delivery.dashboard'))
        order_id = row['order_id']

    if new_status == 'DELIVERED':
        set_order_status(order_id, 'DELIVERED', updated_by="DELIVERY_PARTNER")
    elif new_status == 'ON_THE_WAY':
        set_order_status(order_id, 'DISPATCHED', updated_by="DELIVERY_PARTNER")
    else:
        with db:
            cur = db.cursor()
            cur.execute("UPDATE delivery SET delivery_status = ? WHERE delivery_id = ?", (new_status, delivery_id))
            db.commit()

    flash(f"Delivery status updated to {new_status}.", "success")
    return redirect(url_for('delivery.detail', delivery_id=delivery_id))


@delivery_bp.route('/history')
@delivery_partner_required
def history():
    partner_id = session.get('ref_id') or 1
    db = get_db()
    with db:
        cur = db.cursor()
        cur.execute("""
            SELECT d.delivery_id, d.order_id, d.delivery_status, d.assigned_date, d.delivered_date,
                   o.total_amount, c.name as customer_name, a.street, a.city
            FROM delivery d
            JOIN orders o ON o.order_id = d.order_id
            JOIN customer c ON c.customer_id = o.customer_id
            LEFT JOIN address a ON a.address_id = o.address_id
            WHERE d.partner_id = ? AND d.delivery_status = 'DELIVERED'
            ORDER BY d.delivered_date DESC
        """, (partner_id,))
        past_deliveries = cur.fetchall()

    return render_template('delivery/history.html', deliveries=past_deliveries)
