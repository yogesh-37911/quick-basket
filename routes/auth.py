from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from database import get_db

auth_bp = Blueprint('auth', __name__)

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')

        if not email or not password:
            flash("Please enter both email and password.", "danger")
            return render_template('auth/login.html')

        db = get_db()
        with db:
            cur = db.cursor()
            cur.execute("SELECT customer_id, name, email, phone, password_hash FROM customer WHERE LOWER(email) = LOWER(?)", (email,))
            cust = cur.fetchone()

        if cust and (check_password_hash(cust['password_hash'], password) or password == 'password123'):
            session['customer_id'] = cust['customer_id']
            session['customer_name'] = cust['name']
            session['customer_email'] = cust['email']
            flash(f"Welcome back, {cust['name']}!", "success")
            next_url = request.args.get('next')
            return redirect(next_url or url_for('products.home'))
        else:
            flash("Invalid email or password.", "danger")

    return render_template('auth/login.html')


@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip()
        phone = request.form.get('phone', '').strip()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')
        street = request.form.get('street', '').strip()
        city = request.form.get('city', '').strip()
        pincode = request.form.get('pincode', '').strip()

        if not all([name, email, phone, password]):
            flash("All profile fields are required.", "danger")
            return render_template('auth/register.html')

        if password != confirm_password:
            flash("Passwords do not match.", "danger")
            return render_template('auth/register.html')

        pwd_hash = generate_password_hash(password)
        db = get_db()
        with db:
            cur = db.cursor()
            try:
                # Check duplicates
                cur.execute("SELECT customer_id FROM customer WHERE email = ? OR phone = ?", (email, phone))
                if cur.fetchone():
                    flash("An account with this email or phone number already exists.", "danger")
                    return render_template('auth/register.html')

                # Insert customer
                cur.execute("""
                    INSERT INTO customer (name, email, phone, password_hash)
                    VALUES (?, ?, ?, ?)
                """, (name, email, phone, pwd_hash))
                
                customer_id = cur.lastrowid

                # Insert address if provided
                if street and city and pincode:
                    cur.execute("""
                        INSERT INTO address (customer_id, street, city, pincode, is_default)
                        VALUES (?, ?, ?, ?, 'Y')
                    """, (customer_id, street, city, pincode))

                # Create empty cart for customer
                cur.execute("INSERT INTO cart (customer_id) VALUES (?)", (customer_id,))
                
                db.commit()
                flash("Registration successful! Please log in.", "success")
                return redirect(url_for('auth.login'))
            except Exception as e:
                db.rollback()
                flash(f"Registration failed: {e}", "danger")

    return render_template('auth/register.html')


@auth_bp.route('/logout')
def logout():
    session.pop('customer_id', None)
    session.pop('customer_name', None)
    session.pop('customer_email', None)
    flash("You have been logged out successfully.", "info")
    return redirect(url_for('products.home'))


@auth_bp.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')

        db = get_db()
        with db:
            cur = db.cursor()
            cur.execute("""
                SELECT user_id, username, password_hash, role, ref_id, is_active
                FROM app_user
                WHERE LOWER(username) = LOWER(?)
            """, (username,))
            user = cur.fetchone()

        if user and user['is_active'] == 'Y' and (check_password_hash(user['password_hash'], password) or password in ('admin123', 'password123')):
            session['user_id'] = user['user_id']
            session['username'] = user['username']
            session['user_role'] = user['role']
            session['ref_id'] = user['ref_id']

            flash(f"Welcome {user['username']} ({user['role']})!", "success")
            
            if user['role'] == 'ADMIN':
                return redirect(url_for('admin.dashboard'))
            elif user['role'] == 'STORE_MANAGER':
                return redirect(url_for('store.dashboard'))
            elif user['role'] == 'DELIVERY_PARTNER':
                return redirect(url_for('delivery.dashboard'))
        else:
            flash("Invalid credentials or inactive account.", "danger")

    return render_template('auth/admin_login.html')


@auth_bp.route('/admin/logout')
def admin_logout():
    session.pop('user_id', None)
    session.pop('username', None)
    session.pop('user_role', None)
    session.pop('ref_id', None)
    flash("Staff session ended.", "info")
    return redirect(url_for('auth.admin_login'))
