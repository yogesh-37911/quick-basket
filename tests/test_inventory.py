import pytest
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from services.inventory_service import update_inventory_stock, get_product_stock

def test_inventory_update():
    success, err = update_inventory_stock(store_id=1, product_id=6, new_quantity=75)
    assert success is True
    assert get_product_stock(product_id=6, store_id=1) == 75

def test_prevent_negative_inventory():
    success, err = update_inventory_stock(store_id=1, product_id=6, new_quantity=-10)
    assert success is False
    assert "cannot be negative" in err
