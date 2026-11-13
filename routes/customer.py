from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from database import get_db
from routes import customer_login_required

customer_bp = Blueprint('customer', __name__)

@customer_bp.route('/profile')
@customer_login_required
def profile():
    customer_id = session['customer_id']
    db = get_db()
    with db:
        cur = db.cursor()
        cur.execute("SELECT customer_id, name, email, phone, created_date FROM customer WHERE customer_id = ?", (customer_id,))
        cust = cur.fetchone()

        # Customer statistics
        cur.execute("""
            SELECT COUNT(*) as total_orders,
                   IFNULL(SUM(total_amount), 0) as total_spent
            FROM orders
            WHERE customer_id = ? AND status <> 'CANCELLED'
        """, (customer_id,))
        stats = cur.fetchone()

        cur.execute("SELECT address_id, street, city, pincode, is_default FROM address WHERE customer_id = ?", (customer_id,))
        addresses = cur.fetchall()

    return render_template('customer/profile.html', customer=cust, stats=stats, addresses=addresses)


@customer_bp.route('/profile/update', methods=['POST'])
@customer_login_required
def update_profile():
    customer_id = session['customer_id']
    name = request.form.get('name', '').strip()
    email = request.form.get('email', '').strip()
    phone = request.form.get('phone', '').strip()

    if not all([name, email, phone]):
        flash("All fields are required.", "danger")
        return redirect(url_for('customer.profile'))

    db = get_db()
    with db:
        cur = db.cursor()
        try:
            cur.execute("""
                UPDATE customer SET name = ?, email = ?, phone = ?
                WHERE customer_id = ?
            """, (name, email, phone, customer_id))
            db.commit()
            session['customer_name'] = name
            session['customer_email'] = email
            flash("Profile updated successfully!", "success")
        except Exception as e:
            db.rollback()
            flash(f"Update failed: {e}", "danger")

    return redirect(url_for('customer.profile'))


@customer_bp.route('/addresses')
@customer_login_required
def addresses():
    customer_id = session['customer_id']
    db = get_db()
    with db:
        cur = db.cursor()
        cur.execute("SELECT address_id, street, city, pincode, is_default FROM address WHERE customer_id = ? ORDER BY is_default DESC, address_id DESC", (customer_id,))
        address_list = cur.fetchall()

    return render_template('customer/addresses.html', addresses=address_list)


@customer_bp.route('/addresses/add', methods=['POST'])
@customer_login_required
def add_address():
    customer_id = session['customer_id']
    street = request.form.get('street', '').strip()
    city = request.form.get('city', '').strip()
    pincode = request.form.get('pincode', '').strip()
    is_default = 'Y' if request.form.get('is_default') else 'N'

    if not all([street, city, pincode]):
        flash("Street, City and Pincode are required.", "danger")
        return redirect(url_for('customer.addresses'))

    db = get_db()
    with db:
        cur = db.cursor()
        try:
            if is_default == 'Y':
                cur.execute("UPDATE address SET is_default = 'N' WHERE customer_id = ?", (customer_id,))
            cur.execute("""
                INSERT INTO address (customer_id, street, city, pincode, is_default)
                VALUES (?, ?, ?, ?, ?)
            """, (customer_id, street, city, pincode, is_default))
            db.commit()
            flash("Address saved successfully!", "success")
        except Exception as e:
            db.rollback()
            flash(f"Could not add address: {e}", "danger")

    return redirect(url_for('customer.addresses'))


@customer_bp.route('/addresses/<int:address_id>/set-default', methods=['POST'])
@customer_login_required
def set_default_address(address_id):
    customer_id = session['customer_id']
    db = get_db()
    with db:
        cur = db.cursor()
        try:
            cur.execute("UPDATE address SET is_default = 'N' WHERE customer_id = ?", (customer_id,))
            cur.execute("UPDATE address SET is_default = 'Y' WHERE address_id = ? AND customer_id = ?", (address_id, customer_id))
            db.commit()
            flash("Default delivery address updated.", "success")
        except Exception as e:
            db.rollback()
            flash(f"Error: {e}", "danger")

    return redirect(url_for('customer.addresses'))


@customer_bp.route('/addresses/<int:address_id>/delete', methods=['POST'])
@customer_login_required
def delete_address(address_id):
    customer_id = session['customer_id']
    db = get_db()
    with db:
        cur = db.cursor()
        try:
            cur.execute("DELETE FROM address WHERE address_id = ? AND customer_id = ?", (address_id, customer_id))
            db.commit()
            flash("Address deleted.", "info")
        except Exception as e:
            db.rollback()
            flash(f"Could not delete address: {e}", "danger")

    return redirect(url_for('customer.addresses'))
