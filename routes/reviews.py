from flask import Blueprint, request, redirect, url_for, session, flash
from database import get_db
from routes import customer_login_required

reviews_bp = Blueprint('reviews', __name__)

@reviews_bp.route('/reviews/add', methods=['POST'])
@customer_login_required
def add_review():
    customer_id = session['customer_id']
    product_id = request.form.get('product_id', type=int)
    rating = request.form.get('rating', type=int)
    comments = request.form.get('comments', '').strip()

    if not product_id or not rating or not (1 <= rating <= 5):
        flash("Invalid rating submitted.", "danger")
        return redirect(url_for('products.detail', product_id=product_id or 1))

    db = get_db()
    with db:
        cur = db.cursor()
        # Verify customer purchased this product in a completed/placed order (Trigger 3)
        cur.execute("""
            SELECT COUNT(*) as bought
            FROM order_item oi
            JOIN orders o ON o.order_id = oi.order_id
            WHERE o.customer_id = ? AND oi.product_id = ? AND o.status <> 'CANCELLED'
        """, (customer_id, product_id))
        check = cur.fetchone()

        if not check or check['bought'] == 0:
            flash("Review not permitted: You can only review products you have purchased.", "danger")
            return redirect(url_for('products.detail', product_id=product_id))

        try:
            cur.execute("""
                INSERT INTO review (customer_id, product_id, rating, comments)
                VALUES (?, ?, ?, ?)
            """, (customer_id, product_id, rating, comments))
            db.commit()
            flash("Thank you! Your verified review has been posted.", "success")
        except Exception as e:
            db.rollback()
            flash(f"Could not submit review: {e}", "danger")

    return redirect(url_for('products.detail', product_id=product_id))
