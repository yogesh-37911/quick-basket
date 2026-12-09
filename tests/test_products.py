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
        yield client

def test_home_page(client):
    response = client.get('/')
    assert response.status_code == 200
    assert b"QuickBasket" in response.data
    assert b"Shop by Category" in response.data

def test_favicon(client):
    response = client.get('/favicon.ico', follow_redirects=True)
    assert response.status_code == 200
    assert response.mimetype == 'image/svg+xml'

def test_product_catalogue(client):
    response = client.get('/products')
    assert response.status_code == 200
    assert b"Organic Apples" in response.data
    assert b"units in stock" in response.data

def test_product_search(client):
    response = client.get('/products?q=Milk')
    assert response.status_code == 200
    assert b"Full Cream Milk" in response.data

def test_product_detail(client):
    response = client.get('/products/1')
    assert response.status_code == 200
    assert b"Organic Apples 1kg" in response.data
    assert b"Product Specifications" in response.data
