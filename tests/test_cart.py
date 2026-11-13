import pytest
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import create_app

@pytest.fixture
def client():
    app = create_app()
    app.config['TESTING'] = True
    with app.test_client() as client:
        # Log in customer 1
        with client.session_transaction() as sess:
            sess['customer_id'] = 1
            sess['customer_name'] = 'Aarav Sharma'
        yield client

def test_view_cart(client):
    response = client.get('/cart')
    assert response.status_code == 200
    assert b"My Shopping Basket" in response.data

def test_add_and_update_cart(client):
    # Add product 1
    res = client.post('/cart/add', data={'product_id': 1, 'quantity': 2}, follow_redirects=True)
    assert res.status_code == 200
    assert b"Organic Apples" in res.data

    # Update quantity
    res2 = client.post('/cart/update', data={'product_id': 1, 'action': 'increase'}, follow_redirects=True)
    assert res2.status_code == 200

def test_apply_coupon(client):
    # Apply valid coupon
    res = client.post('/cart/apply-coupon', data={'coupon_code': 'SAVE10'}, follow_redirects=True)
    assert res.status_code == 200
