import base64
import io
import re
import secrets
from datetime import date

import qrcode
from qrcode.image.svg import SvgPathImage
from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from database import get_db
from routes import customer_login_required
from services.payment_service import process_simulated_payment

payments_bp = Blueprint('payments', __name__)


def _demo_qr_data_uri(order_id):
    payload = f"QUICKBASKET-DEMO|ORDER={order_id}|TOKEN={secrets.token_urlsafe(12)}"
    qr = qrcode.QRCode(box_size=8, border=4)
    qr.add_data(payload)
    qr.make(fit=True)
    image = qr.make_image(image_factory=SvgPathImage)
    image_buffer = io.BytesIO()
    image.save(image_buffer)
    encoded_image = base64.b64encode(image_buffer.getvalue()).decode('ascii')
    return f"data:image/svg+xml;base64,{encoded_image}"


def _valid_demo_card_details(form):
    cardholder_name = form.get('cardholder_name', '').strip()
    card_number = re.sub(r'[\s-]', '', form.get('card_number', ''))
    expiry = re.fullmatch(r'(0[1-9]|1[0-2])/(\d{2})', form.get('card_expiry', '').strip())
    cvv = form.get('card_cvv', '').strip()

    if not cardholder_name or not re.fullmatch(r'\d{12,19}', card_number):
        return False
    if not expiry or not re.fullmatch(r'\d{3,4}', cvv):
        return False

    month = int(expiry.group(1))
    year = 2000 + int(expiry.group(2))
    today = date.today()
    return (year, month) >= (today.year, today.month)


@payments_bp.route('/payment/<int:order_id>')
@customer_login_required
def payment_page(order_id):
    customer_id = session['customer_id']
    db = get_db()
    with db:
        cur = db.cursor()
        cur.execute("""
            SELECT o.order_id, o.total_amount, o.status, p.payment_mode, p.payment_status
            FROM orders o
            LEFT JOIN payment p ON p.order_id = o.order_id
            WHERE o.order_id = ? AND o.customer_id = ?
        """, (order_id, customer_id))
        order = cur.fetchone()

    if not order:
        flash("Order not found.", "danger")
        return redirect(url_for('orders.my_orders'))

    if order['payment_status'] == 'SUCCESS':
        flash("Order is already paid.", "info")
        return redirect(url_for('orders.confirmation', order_id=order_id))

    if order['payment_mode'] == 'COD':
        return redirect(url_for('orders.confirmation', order_id=order_id))

    if order['payment_mode'] not in ('UPI', 'CARD'):
        flash("This order has an unsupported payment method.", "danger")
        return redirect(url_for('orders.my_orders'))

    demo_qr = _demo_qr_data_uri(order_id) if order['payment_mode'] == 'UPI' else None
    return render_template('orders/payment.html', order=order, demo_qr=demo_qr)


@payments_bp.route('/payment/<int:order_id>/process', methods=['POST'])
@customer_login_required
def process_payment(order_id):
    customer_id = session['customer_id']
    payment_mode = request.form.get('payment_mode', '').strip().upper()
    if payment_mode not in ('UPI', 'CARD'):
        flash("Please select a supported online payment method.", "danger")
        return redirect(url_for('payments.payment_page', order_id=order_id))

    db = get_db()
    with db:
        cur = db.cursor()
        cur.execute("""
            SELECT o.order_id, p.payment_mode, p.payment_status
            FROM orders o
            JOIN payment p ON p.order_id = o.order_id
            WHERE o.order_id = ? AND o.customer_id = ?
        """, (order_id, customer_id))
        order = cur.fetchone()
        if not order:
            flash("Unauthorized order.", "danger")
            return redirect(url_for('orders.my_orders'))
        if order['payment_mode'] != payment_mode:
            flash("The selected payment method does not match this order.", "danger")
            return redirect(url_for('payments.payment_page', order_id=order_id))
        if order['payment_status'] == 'SUCCESS':
            return redirect(url_for('orders.confirmation', order_id=order_id))

    if payment_mode == 'CARD' and not _valid_demo_card_details(request.form):
        flash("Enter valid demo card details. Card information is not stored.", "danger")
        return redirect(url_for('payments.payment_page', order_id=order_id))

    success, err = process_simulated_payment(order_id, payment_mode)
    if success:
        flash("Demo payment successful. No real payment was processed.", "success")
        return redirect(url_for('orders.confirmation', order_id=order_id))
    else:
        flash(f"Payment simulation failed: {err}", "danger")
        return redirect(url_for('payments.payment_page', order_id=order_id))
