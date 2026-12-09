import base64
import os
import re
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import database
from app import create_app


@pytest.fixture
def customer_client(tmp_path, monkeypatch):
    monkeypatch.setattr(database, 'ORACLE_AVAILABLE', False)
    monkeypatch.setattr(database, '_oracle_pool', None)
    monkeypatch.setattr(database, '_fallback_db_path', str(tmp_path / 'quickbasket_test.db'))

    app = create_app()
    app.config['TESTING'] = True
    client = app.test_client()
    with client.session_transaction() as session:
        session['customer_id'] = 1
        session['customer_name'] = 'Aarav Sharma'

    response = client.post('/cart/add', data={'product_id': 1, 'quantity': 1})
    assert response.status_code == 302
    return client


def _place_order(client, payment_mode):
    return client.post('/checkout/place', data={
        'address_id': '1',
        'store_id': '1',
        'payment_mode': payment_mode,
    }, follow_redirects=True)


def test_checkout_shows_all_demo_payment_methods(customer_client):
    response = customer_client.get('/checkout')

    assert response.status_code == 200
    assert b'UPI / Demo QR' in response.data
    assert b'Credit / Debit Card (Demo)' in response.data
    assert b'Cash on Delivery (COD)' in response.data


def test_checkout_can_order_product_stocked_at_selected_store(customer_client):
    response = customer_client.post('/cart/add', data={'product_id': 23, 'quantity': 1})
    assert response.status_code == 302

    response = _place_order(customer_client, 'COD')

    assert response.status_code == 200
    assert b'Order Confirmed' in response.data


def test_upi_order_displays_demo_qr(customer_client):
    response = _place_order(customer_client, 'UPI')

    assert response.status_code == 200
    assert b'Demo-only QR' in response.data
    assert b'not connected to a payment network' in response.data
    qr_match = re.search(rb'src="data:image/svg\+xml;base64,([^"]+)"', response.data)
    order_match = re.search(rb'/payment/(\d+)/process', response.data)
    assert qr_match is not None
    assert order_match is not None
    assert b'<svg' in base64.b64decode(qr_match.group(1))

    second_response = customer_client.get(
        f"/payment/{order_match.group(1).decode('ascii')}"
    )
    second_qr_match = re.search(
        rb'src="data:image/svg\+xml;base64,([^"]+)"',
        second_response.data,
    )
    assert second_qr_match is not None
    assert second_qr_match.group(1) != qr_match.group(1)


def test_card_order_accepts_demo_details_without_persisting_them(customer_client):
    response = _place_order(customer_client, 'CARD')
    assert response.status_code == 200
    assert b'name="card_number"' in response.data

    match = re.search(rb'/payment/(\d+)/process', response.data)
    assert match is not None
    order_id = match.group(1).decode('ascii')
    response = customer_client.post(
        f'/payment/{order_id}/process',
        data={
            'payment_mode': 'CARD',
            'cardholder_name': 'Demo Customer',
            'card_number': '0000000000000000',
            'card_expiry': '12/99',
            'card_cvv': '000',
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b'Order Confirmed' in response.data
    assert b'Demo payment successful' in response.data

    db = database.get_db()
    with db:
        cur = db.cursor()
        cur.execute(
            "SELECT payment_mode, payment_status, amount FROM payment WHERE order_id = ?",
            (int(order_id),),
        )
        payment = cur.fetchone()
    assert payment['payment_status'] == 'SUCCESS'
    assert '0000000000000000' not in repr(payment)


def test_cash_on_delivery_skips_online_payment(customer_client):
    response = _place_order(customer_client, 'COD')

    assert response.status_code == 200
    assert b'Order Confirmed' in response.data
    assert b'COD' in response.data
    assert b'Payment Simulation' not in response.data
