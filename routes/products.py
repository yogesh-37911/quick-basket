import json
from flask import Blueprint, render_template, request, jsonify, session
from database import get_db

products_bp = Blueprint('products', __name__)

@products_bp.route('/')
def home():
    db = get_db()
    with db:
        cur = db.cursor()
        # Top categories
        cur.execute("SELECT category_id, category_name FROM category WHERE parent_category_id IS NULL ORDER BY category_id")
        categories = cur.fetchall()

        # Popular/featured products with average rating
        cur.execute("""
            SELECT p.product_id, p.product_name, p.brand, p.price, p.image_url, c.category_name,
                   ROUND(IFNULL(AVG(r.rating), 4.5), 1) as avg_rating,
                   COUNT(r.review_id) as review_count,
                   IFNULL((SELECT SUM(quantity) FROM inventory WHERE product_id = p.product_id), 0) as total_stock
            FROM product p
            JOIN category c ON c.category_id = p.category_id
            LEFT JOIN review r ON r.product_id = p.product_id
            WHERE p.is_active = 'Y'
            GROUP BY p.product_id, p.product_name, p.brand, p.price, p.image_url, c.category_name
            ORDER BY review_count DESC, p.product_id ASC
            LIMIT 12
        """)
        products = cur.fetchall()

    return render_template('index.html', categories=categories, products=products)


@products_bp.route('/products')
def catalogue():
    q = request.args.get('q', '').strip()
    cat_id = request.args.get('category', '').strip()
    brand = request.args.get('brand', '').strip()
    sort_by = request.args.get('sort', 'popular')
    min_price = request.args.get('min_price', '').strip()
    max_price = request.args.get('max_price', '').strip()

    db = get_db()
    with db:
        cur = db.cursor()
        
        # Categories for filter sidebar
        cur.execute("SELECT category_id, category_name FROM category ORDER BY category_name")
        categories = cur.fetchall()

        # Distinct brands
        cur.execute("SELECT DISTINCT brand FROM product WHERE brand IS NOT NULL AND is_active = 'Y' ORDER BY brand")
        brands = [r['brand'] for r in cur.fetchall()]

        # Build dynamic query
        query = """
            SELECT p.product_id, p.product_name, p.brand, p.price, p.image_url, p.description,
                   c.category_id, c.category_name,
                   ROUND(IFNULL(AVG(r.rating), 0), 1) as avg_rating,
                   COUNT(r.review_id) as review_count,
                   IFNULL((SELECT SUM(quantity) FROM inventory WHERE product_id = p.product_id), 0) as total_stock
            FROM product p
            JOIN category c ON c.category_id = p.category_id
            LEFT JOIN review r ON r.product_id = p.product_id
            WHERE p.is_active = 'Y'
        """
        params = []

        if q:
            query += " AND (LOWER(p.product_name) LIKE ? OR LOWER(p.brand) LIKE ? OR LOWER(p.description) LIKE ?)"
            term = f"%{q.lower()}%"
            params.extend([term, term, term])

        if cat_id and cat_id.isdigit():
            query += " AND (p.category_id = ? OR c.parent_category_id = ?)"
            params.extend([int(cat_id), int(cat_id)])

        if brand:
            query += " AND p.brand = ?"
            params.append(brand)

        if min_price:
            try:
                query += " AND p.price >= ?"
                params.append(float(min_price))
            except ValueError:
                pass

        if max_price:
            try:
                query += " AND p.price <= ?"
                params.append(float(max_price))
            except ValueError:
                pass

        query += " GROUP BY p.product_id, p.product_name, p.brand, p.price, p.image_url, p.description, c.category_id, c.category_name"

        if sort_by == 'price_asc':
            query += " ORDER BY p.price ASC"
        elif sort_by == 'price_desc':
            query += " ORDER BY p.price DESC"
        elif sort_by == 'name_asc':
            query += " ORDER BY p.product_name ASC"
        else:
            query += " ORDER BY review_count DESC, p.product_id ASC"

        cur.execute(query, params)
        products = cur.fetchall()

    current_filters = {
        'q': q,
        'category': cat_id,
        'brand': brand,
        'sort': sort_by,
        'min_price': min_price,
        'max_price': max_price
    }

    return render_template('products/catalogue.html',
                           products=products,
                           categories=categories,
                           brands=brands,
                           current_filters=current_filters)


@products_bp.route('/products/<int:product_id>')
def detail(product_id):
    db = get_db()
    with db:
        cur = db.cursor()
        
        # Product details
        cur.execute("""
            SELECT p.product_id, p.product_name, p.brand, p.price, p.image_url, p.description,
                   c.category_id, c.category_name,
                   IFNULL((SELECT SUM(quantity) FROM inventory WHERE product_id = p.product_id), 0) as total_stock
            FROM product p
            JOIN category c ON c.category_id = p.category_id
            WHERE p.product_id = ?
        """, (product_id,))
        product = cur.fetchone()

        if not product:
            return "Product not found", 404

        # JSON Product Specification (Task 10)
        cur.execute("SELECT specification_json FROM product_specification WHERE product_id = ?", (product_id,))
        spec_row = cur.fetchone()
        specs = {}
        if spec_row and spec_row['specification_json']:
            try:
                specs = json.loads(spec_row['specification_json'])
            except Exception:
                specs = {"raw": spec_row['specification_json']}

        # Reviews
        cur.execute("""
            SELECT r.review_id, r.rating, r.comments, r.review_date, c.name as customer_name
            FROM review r
            JOIN customer c ON c.customer_id = r.customer_id
            WHERE r.product_id = ?
            ORDER BY r.review_date DESC
        """, (product_id,))
        reviews = cur.fetchall()

        # Average rating
        avg_rating = round(sum(r['rating'] for r in reviews) / len(reviews), 1) if reviews else 0

        # Check if logged-in customer bought this product and can review (Trigger 3 requirement)
        can_review = False
        customer_id = session.get('customer_id')
        if customer_id:
            cur.execute("""
                SELECT COUNT(*) as cnt
                FROM order_item oi
                JOIN orders o ON o.order_id = oi.order_id
                WHERE o.customer_id = ? AND oi.product_id = ? AND o.status <> 'CANCELLED'
            """, (customer_id, product_id))
            has_bought = cur.fetchone()
            if has_bought and has_bought['cnt'] > 0:
                # Also check if already reviewed
                cur.execute("SELECT review_id FROM review WHERE customer_id = ? AND product_id = ?", (customer_id, product_id))
                already_reviewed = cur.fetchone()
                if not already_reviewed:
                    can_review = True

    return render_template('products/detail.html',
                           product=product,
                           specs=specs,
                           reviews=reviews,
                           avg_rating=avg_rating,
                           can_review=can_review)


@products_bp.route('/categories')
def categories_page():
    db = get_db()
    with db:
        cur = db.cursor()
        cur.execute("""
            SELECT c.category_id, c.category_name, c.parent_category_id,
                   (SELECT COUNT(*) FROM product WHERE category_id = c.category_id) as product_count
            FROM category c
            ORDER BY c.parent_category_id NULLS FIRST, c.category_name
        """)
        cats = cur.fetchall()

    parent_cats = [c for c in cats if not c['parent_category_id']]
    sub_cats = {c['category_id']: [] for c in parent_cats}
    for c in cats:
        if c['parent_category_id'] and c['parent_category_id'] in sub_cats:
            sub_cats[c['parent_category_id']].append(c)

    return render_template('products/categories.html', parent_categories=parent_cats, sub_categories=sub_cats)


@products_bp.route('/api/products/search')
def api_search():
    q = request.args.get('q', '').strip()
    if not q:
        return jsonify([])
    db = get_db()
    with db:
        cur = db.cursor()
        term = f"%{q.lower()}%"
        cur.execute("""
            SELECT product_id, product_name, brand, price, image_url
            FROM product
            WHERE is_active = 'Y' AND (LOWER(product_name) LIKE ? OR LOWER(brand) LIKE ?)
            LIMIT 8
        """, (term, term))
        items = cur.fetchall()
    return jsonify(items)
