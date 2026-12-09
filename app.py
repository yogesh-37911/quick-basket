import os
import logging
from flask import Flask, redirect, render_template, session, url_for
from config import Config
from database import init_db, get_db

# Configure logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("quickbasket")

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    @app.route('/favicon.ico')
    def favicon():
        return redirect(url_for('static', filename='favicon.svg'))

    # Initialize Database
    with app.app_context():
        try:
            init_db(app)
        except Exception as e:
            logger.error(f"Failed to initialize database: {e}")
            if Config.DATABASE_URL:
                raise

    # Register Blueprints
    from routes.auth import auth_bp
    from routes.products import products_bp
    from routes.cart import cart_bp
    from routes.orders import orders_bp
    from routes.payments import payments_bp
    from routes.customer import customer_bp
    from routes.admin import admin_bp
    from routes.delivery import delivery_bp
    from routes.store import store_bp
    from routes.reviews import reviews_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(products_bp)
    app.register_blueprint(cart_bp)
    app.register_blueprint(orders_bp)
    app.register_blueprint(payments_bp)
    app.register_blueprint(customer_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(delivery_bp)
    app.register_blueprint(store_bp)
    app.register_blueprint(reviews_bp)

    # Global Context Processors
    @app.context_processor
    def inject_global_data():
        cart_count = 0
        if 'customer_id' in session:
            try:
                db = get_db()
                with db:
                    cur = db.cursor()
                    cur.execute("""
                        SELECT SUM(ci.quantity) as count
                        FROM cart_item ci
                        JOIN cart c ON c.cart_id = ci.cart_id
                        WHERE c.customer_id = ?
                    """, (session['customer_id'],))
                    row = cur.fetchone()
                    cart_count = row['count'] if (row and row['count']) else 0
            except Exception:
                cart_count = 0

        return {
            'app_name': 'QuickBasket',
            'cart_count': cart_count,
            'is_logged_in': 'customer_id' in session,
            'current_user': {
                'id': session.get('customer_id'),
                'name': session.get('customer_name'),
                'email': session.get('customer_email')
            },
            'staff_user': {
                'id': session.get('user_id'),
                'username': session.get('username'),
                'role': session.get('user_role')
            }
        }

    # Custom Jinja Filters
    @app.template_filter('currency')
    def currency_filter(val):
        try:
            val = float(val)
            # Indian numbering format or standard comma separation
            return f"₹{val:,.2f}"
        except (ValueError, TypeError):
            return "₹0.00"

    @app.template_filter('status_badge')
    def status_badge_filter(status):
        badges = {
            'PLACED': 'primary',
            'CONFIRMED': 'info',
            'PACKED': 'warning',
            'DISPATCHED': 'secondary',
            'DELIVERED': 'success',
            'CANCELLED': 'danger',
            'SUCCESS': 'success',
            'PENDING': 'warning',
            'FAILED': 'danger',
            'REFUNDED': 'info',
            'ASSIGNED': 'primary',
            'PICKED_UP': 'info',
            'ON_THE_WAY': 'warning'
        }
        return badges.get(status, 'secondary')

    # Error Handlers
    @app.errorhandler(404)
    def page_not_found(e):
        return render_template('base.html', error_title="404 - Page Not Found", error_msg="The page you requested could not be found."), 404

    @app.errorhandler(500)
    def internal_error(e):
        return render_template('base.html', error_title="500 - Server Error", error_msg="An unexpected error occurred. Please try again later."), 500

    return app

app = create_app()

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=os.environ.get('FLASK_DEBUG', '').lower() in ('1', 'true', 'yes'))
