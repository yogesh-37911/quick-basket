import pytest
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import create_app
from services.order_service import place_order_transaction, cancel_order_transaction
from services.inventory_service import get_product_stock

def test_order_transaction_and_inventory_deduction():
    # Store 1, Product 1 (Organic Apples)
    stock_before = get_product_stock(product_id=1, store_id=1)
    assert stock_before > 5

    # Place order for 2 apples
    order_id, err = place_order_transaction(
        customer_id=1,
        store_id=1,
        address_id=1,
        product_ids=[1],
        quantities=[2],
        payment_mode='COD'
    )
    assert err is None
    assert order_id is not None

    stock_after = get_product_stock(product_id=1, store_id=1)
    assert stock_after == stock_before - 2

    # Cancel order and verify inventory restoration
    success, cancel_err = cancel_order_transaction(order_id)
    assert success is True

    stock_restored = get_product_stock(product_id=1, store_id=1)
    assert stock_restored == stock_before

def test_insufficient_stock_rollback():
    # Attempt ordering 99999 units (exceeding stock)
    order_id, err = place_order_transaction(
        customer_id=1,
        store_id=1,
        address_id=1,
        product_ids=[1],
        quantities=[99999],
        payment_mode='COD'
    )
    assert order_id is None
    assert "Insufficient stock" in err
