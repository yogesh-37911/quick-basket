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

def test_login_page_renders(client):
    response = client.get('/login')
    assert response.status_code == 200
    assert b"Welcome Back" in response.data

def test_successful_customer_login(client):
    response = client.post('/login', data={
        'email': 'aarav@example.com',
        'password': 'password123'
    }, follow_redirects=True)
    assert response.status_code == 200
    assert b"Aarav" in response.data

def test_invalid_login(client):
    response = client.post('/login', data={
        'email': 'aarav@example.com',
        'password': 'wrongpassword'
    }, follow_redirects=True)
    assert b"Invalid email or password" in response.data

def test_admin_login(client):
    response = client.post('/admin/login', data={
        'username': 'admin',
        'password': 'admin123'
    }, follow_redirects=True)
    assert response.status_code == 200
    assert b"Executive Administration Dashboard" in response.data
