import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import database
from app import create_app


@pytest.fixture
def admin_client(tmp_path, monkeypatch):
    monkeypatch.setattr(database, 'ORACLE_AVAILABLE', False)
    monkeypatch.setattr(database, '_oracle_pool', None)
    monkeypatch.setattr(database, '_fallback_db_path', str(tmp_path / 'quickbasket_test.db'))

    app = create_app()
    app.config['TESTING'] = True
    client = app.test_client()
    response = client.post('/admin/login', data={
        'username': 'admin',
        'password': 'admin123',
    })
    assert response.status_code == 302
    return client


def test_admin_can_add_category(admin_client):
    response = admin_client.post('/admin/categories', data={
        'name': 'Connection Lifecycle Test Category',
    }, follow_redirects=True)

    assert response.status_code == 200
    assert b'Connection Lifecycle Test Category' in response.data


def test_admin_can_register_vendor(admin_client):
    response = admin_client.post('/admin/vendors', data={
        'name': 'Connection Lifecycle Test Vendor',
        'email': 'lifecycle@example.test',
        'phone': '9000000000',
    }, follow_redirects=True)

    assert response.status_code == 200
    assert b'Connection Lifecycle Test Vendor' in response.data


def test_admin_can_add_micro_store(admin_client):
    response = admin_client.post('/admin/stores', data={
        'vendor_id': '1',
        'name': 'Connection Lifecycle Test Store',
        'city': 'Pune',
        'pincode': '411045',
    }, follow_redirects=True)

    assert response.status_code == 200
    assert b'Connection Lifecycle Test Store' in response.data


def test_admin_can_update_inventory(admin_client):
    db = database.get_db()
    with db:
        cur = db.cursor()
        cur.execute(
            "SELECT inventory_id FROM inventory WHERE store_id = 1 AND product_id = 23"
        )
        inventory_id = cur.fetchone()['inventory_id']

    response = admin_client.post(
        '/admin/inventory?store_id=1',
        data={'inventory_id': inventory_id, 'quantity': '42'},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b'Stock updated!' in response.data
    db = database.get_db()
    with db:
        cur = db.cursor()
        cur.execute("SELECT quantity FROM inventory WHERE inventory_id = ?", (inventory_id,))
        assert cur.fetchone()['quantity'] == 42
