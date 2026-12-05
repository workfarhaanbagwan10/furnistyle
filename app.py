from flask import Flask, render_template, request, redirect, url_for
import sqlite3
from flask import session, jsonify, abort
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = 'change-this-secret-key'

# ---------- DATABASE SETUP ----------
def init_db():
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT,
                    email TEXT,
                    message TEXT
                )''')
    c.execute('''CREATE TABLE IF NOT EXISTS auth_users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE,
                    password_hash TEXT
                )''')
    c.execute('''CREATE TABLE IF NOT EXISTS products (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    price REAL NOT NULL,
                    image_url TEXT,
                    category TEXT,
                    is_featured INTEGER DEFAULT 0,
                    created_at TEXT DEFAULT (datetime('now'))
                )''')
    # Orders and items
    c.execute('''CREATE TABLE IF NOT EXISTS orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    customer_name TEXT,
                    customer_email TEXT,
                    customer_phone TEXT,
                    customer_address TEXT,
                    total REAL NOT NULL DEFAULT 0,
                    created_at TEXT DEFAULT (datetime('now'))
                )''')
    c.execute('''CREATE TABLE IF NOT EXISTS order_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    order_id INTEGER NOT NULL,
                    product_name TEXT NOT NULL,
                    price REAL NOT NULL,
                    quantity INTEGER NOT NULL DEFAULT 1,
                    image_url TEXT,
                    FOREIGN KEY(order_id) REFERENCES orders(id) ON DELETE CASCADE
                )''')
    # Payments
    c.execute('''CREATE TABLE IF NOT EXISTS payments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    order_id INTEGER NOT NULL,
                    method TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    details TEXT,
                    created_at TEXT DEFAULT (datetime('now')),
                    FOREIGN KEY(order_id) REFERENCES orders(id) ON DELETE CASCADE
                )''')
    conn.commit()

    # --- lightweight migrations for existing DBs ---
    def ensure_column(table_name, column_name, column_def):
        c.execute(f"PRAGMA table_info({table_name})")
        cols = [row[1] for row in c.fetchall()]
        if column_name not in cols:
            c.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_def}")
            conn.commit()

    # Ensure created_at exists where we rely on it
    try:
        ensure_column('products', 'created_at', "TEXT DEFAULT (datetime('now'))")
    except Exception:
        pass
    try:
        ensure_column('orders', 'created_at', "TEXT DEFAULT (datetime('now'))")
    except Exception:
        pass
    try:
        ensure_column('payments', 'created_at', "TEXT DEFAULT (datetime('now'))")
    except Exception:
        pass

    # Seed minimal data
    # Seed a default user if none exists
    c.execute('SELECT COUNT(*) FROM auth_users')
    if c.fetchone()[0] == 0:
        c.execute('INSERT INTO auth_users (username, password_hash) VALUES (?, ?)',
                  ('admin', generate_password_hash('admin123')))

    # Seed products if empty
    c.execute('SELECT COUNT(*) FROM products')
    if c.fetchone()[0] == 0:
        seed_products = [
            ("Chair", 12000, "https://i.pinimg.com/originals/06/17/a2/0617a2296b5d1befb4d968fa84c4c2a4.jpg", "chairs", 1, "-60 day"),
            ("Bed", 15000, "https://th.bing.com/th/id/OIP.SdPE5WFbR2qYrqaPMGedsAHaF7?w=192&h=180&c=7&r=0&o=5&dpr=1.3&pid=1.7", "beds", 1, "-50 day"),
            ("Sofa Set", 23000, "https://th.bing.com/th/id/OIP.2TYPlIP-9nzzs10khNnHUQHaFj?w=243&h=182&c=7&r=0&o=5&dpr=1.3&pid=1.7", "sofas", 1, "-40 day"),
            ("Sofa Set", 27000, "https://th.bing.com/th/id/OIP.P-cOuAiqp3eq_Nhd714SAgHaFj?w=480&h=360&rs=1&pid=ImgDetMain", "sofas", 0, "-30 day"),
            ("Sofa Set", 30000, "https://th.bing.com/th/id/OIP.FLLimWf4i7kKGqs5QY1tSwAAAA?rs=1&pid=ImgDetMain", "sofas", 0, "-20 day"),
            ("Sofa Set", 32000, "https://i5.walmartimages.com/asr/d5fea1bd-e027-4c71-8e9d-59f18e00f0fa_3.d43f873f2bac018371a7499211cf6ff9.jpeg", "sofas", 0, "-10 day"),
            ("Dining Table", 39000, "https://th.bing.com/th/id/OIP.gP3e1RMcEKOlnL6XdtdrKwAAAA?w=168&h=180&c=7&r=0&o=5&dpr=1.3&pid=1.7", "dining", 1, "-5 day"),
        ]
        for name, price, image_url, category, is_featured, offset in seed_products:
            c.execute(
                "INSERT INTO products (name, price, image_url, category, is_featured, created_at) VALUES (?, ?, ?, ?, ?, datetime('now', ?))",
                (name, price, image_url, category, is_featured, offset)
            )
    # Ensure a few additional products exist (idempotent inserts)
    def ensure_product(name, price, image_url, category, is_featured=0, offset='-1 day'):
        c.execute('SELECT COUNT(*) FROM products WHERE name = ?', (name,))
        if (c.fetchone() or [0])[0] == 0:
            # Check if created_at column exists to avoid OperationalError on older DBs
            c.execute("PRAGMA table_info(products)")
            has_created = 'created_at' in [row[1] for row in c.fetchall()]
            if has_created:
                c.execute(
                    "INSERT INTO products (name, price, image_url, category, is_featured, created_at) VALUES (?, ?, ?, ?, ?, datetime('now', ?))",
                    (name, float(price), image_url, category, int(is_featured), offset)
                )
            else:
                c.execute(
                    "INSERT INTO products (name, price, image_url, category, is_featured) VALUES (?, ?, ?, ?, ?)",
                    (name, float(price), image_url, category, int(is_featured))
                )
    ensure_product("Bookshelf", 18000, "https://images.unsplash.com/photo-1519681393784-d120267933ba?w=800&q=80", "storage", 1, "-15 day")
    ensure_product("Coffee Table", 9000, "https://images.unsplash.com/photo-1540574163026-643ea20ade25?w=800&q=80", "tables", 0, "-12 day")
    ensure_product("Office Chair", 14000, "https://images.unsplash.com/photo-1582582621959-48d2a2d1f2b4?w=800&q=80", "chairs", 0, "-9 day")
    ensure_product("TV Unit", 22000, "https://images.unsplash.com/photo-1600607687920-4ce8c559d8df?w=800&q=80", "storage", 0, "-8 day")
    ensure_product("Wardrobe", 45000, "https://images.unsplash.com/photo-1505692794403-34d4982f88aa?w=800&q=80", "storage", 1, "-7 day")
    ensure_product("Side Table", 7000, "https://images.unsplash.com/photo-1540574163026-643ea20ade25?w=800&q=80", "tables", 0, "-6 day")
    ensure_product("Recliner", 35000, "https://images.unsplash.com/photo-1519710164239-da123dc03ef4?w=800&q=80", "sofas", 0, "-4 day")
    ensure_product("Kids Bed", 20000, "https://images.unsplash.com/photo-1600585154526-990dced4db0d?w=800&q=80", "beds", 0, "-3 day")
    # Ensure image URLs are reliable for certain products (update if empty or from unsplash)
    def ensure_image(name, new_url):
        c.execute("SELECT image_url FROM products WHERE name = ? ORDER BY id DESC LIMIT 1", (name,))
        row = c.fetchone()
        current = (row[0] if row else '') or ''
        if (not current) or current.startswith('https://images.unsplash.com/'):
            c.execute("UPDATE products SET image_url = ? WHERE name = ?", (new_url, name))

    ensure_image("Office Chair", "https://picsum.photos/seed/office-chair/800/600")
    ensure_image("TV Unit", "https://picsum.photos/seed/tv-unit/800/600")
    ensure_image("Wardrobe", "https://picsum.photos/seed/wardrobe/800/600")
    # Fix specific product IDs with irrelevant images by mapping by name to themed placeholders
    def fix_product_images_by_ids(ids):
        placeholders = {
            'wardrobe': 'https://picsum.photos/seed/wardrobe/800/600',
            'tv': 'https://picsum.photos/seed/tv-unit/800/600',
            'office chair': 'https://picsum.photos/seed/office-chair/800/600',
            'chair': 'https://picsum.photos/seed/chair/800/600',
            'kids bed': 'https://picsum.photos/seed/kids-bed/800/600',
            'bed': 'https://picsum.photos/seed/bed/800/600',
            'sofa': 'https://picsum.photos/seed/sofa/800/600',
            'table': 'https://picsum.photos/seed/table/800/600',
            'storage': 'https://picsum.photos/seed/storage/800/600',
        }
        for pid in ids:
            c.execute("SELECT name, COALESCE(category,'') FROM products WHERE id = ?", (pid,))
            row = c.fetchone()
            if not row:
                continue
            name, category = (row[0] or '').lower(), (row[1] or '').lower()
            url = None
            if 'wardrobe' in name or 'wardrobe' in category:
                url = placeholders['wardrobe']
            elif 'tv' in name:
                url = placeholders['tv']
            elif 'office chair' in name:
                url = placeholders['office chair']
            elif 'chair' in name or 'chairs' in category:
                url = placeholders['chair']
            elif 'kids bed' in name:
                url = placeholders['kids bed']
            elif 'bed' in name or 'beds' in category:
                url = placeholders['bed']
            elif 'sofa' in name or 'sofas' in category:
                url = placeholders['sofa']
            elif 'table' in name or 'dining' in category:
                url = placeholders['table']
            elif 'storage' in category:
                url = placeholders['storage']
            if url:
                c.execute("UPDATE products SET image_url = ? WHERE id = ?", (url, pid))

    # Apply fixes for the user-specified product IDs
    fix_product_images_by_ids([10, 11, 12, 15])
    # Seed example orders if none exist
    c.execute('SELECT COUNT(*) FROM orders')
    if c.fetchone()[0] == 0:
        sample_orders = [
            {
                'user': { 'name': 'Rahul Sharma', 'email': 'rahul@example.com', 'phone': '+91 9876543210', 'address': 'Pune, MH' },
                'items': [
                    { 'product_name': 'Chair', 'price': 12000, 'quantity': 1, 'image_url': '' },
                    { 'product_name': 'Dining Table', 'price': 39000, 'quantity': 1, 'image_url': '' }
                ],
                'payment': { 'method': 'COD', 'status': 'paid' },
                'offset': '-3 day'
            },
            {
                'user': { 'name': 'Aisha Khan', 'email': 'aisha@example.com', 'phone': '+91 9123456780', 'address': 'Mumbai, MH' },
                'items': [
                    { 'product_name': 'Sofa Set', 'price': 27000, 'quantity': 1, 'image_url': '' },
                    { 'product_name': 'Chair', 'price': 12000, 'quantity': 2, 'image_url': '' }
                ],
                'payment': { 'method': 'UPI', 'status': 'pending', 'details': 'aisha@bank' },
                'offset': '-2 day'
            },
            {
                'user': { 'name': 'Vikram Patel', 'email': 'vikram@example.com', 'phone': '+91 9000011111', 'address': 'Bengaluru, KA' },
                'items': [
                    { 'product_name': 'Bed', 'price': 15000, 'quantity': 1, 'image_url': '' }
                ],
                'payment': { 'method': 'CARD', 'status': 'pending', 'details': '**** **** **** 4242' },
                'offset': '-1 day'
            }
        ]
        for so in sample_orders:
            total = sum(float(it['price']) * int(it.get('quantity', 1)) for it in so['items'])
            c.execute("""
                INSERT INTO orders (customer_name, customer_email, customer_phone, customer_address, total, created_at)
                VALUES (?, ?, ?, ?, ?, datetime('now', ?))
            """, (so['user']['name'], so['user']['email'], so['user']['phone'], so['user']['address'], total, so['offset']))
            oid = c.lastrowid
            for it in so['items']:
                c.execute("""
                    INSERT INTO order_items (order_id, product_name, price, quantity, image_url)
                    VALUES (?, ?, ?, ?, ?)
                """, (oid, it['product_name'], float(it['price']), int(it.get('quantity', 1)), it.get('image_url', '')))
            pay = so.get('payment', {})
            c.execute("""
                INSERT INTO payments (order_id, method, status, details, created_at)
                VALUES (?, ?, ?, ?, datetime('now', ?))
            """, (oid, (pay.get('method') or 'COD').upper(), pay.get('status') or 'pending', pay.get('details', ''), so['offset']))
    conn.commit()
    conn.close()

_DB_INIT_DONE = False

@app.before_request
def _ensure_db():
    # Run DB init/migrations once per process
    global _DB_INIT_DONE
    if not _DB_INIT_DONE:
        try:
            init_db()
        finally:
            _DB_INIT_DONE = True

# ---------- ROUTES ----------
@app.route('/')
def home():
    return render_template('index.html')

@app.route('/shop')
def shop():
    # For now, render static shop page; API below can serve dynamic data
    return render_template('shop.html')

@app.route('/about')
def about():
    return render_template('about.html')

@app.route('/furniture')
def furniture():
    return render_template('furniture.html')

@app.route('/contact', methods=['GET', 'POST'])
def contact():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip()
        message = request.form.get('message', '').strip()

        if name and email and message:
            conn = sqlite3.connect('database.db')
            c = conn.cursor()
            c.execute("INSERT INTO users (name, email, message) VALUES (?, ?, ?)", (name, email, message))
            conn.commit()
            conn.close()
        else:
            return redirect(url_for('contact'))
        return redirect(url_for('thank_you'))

    return render_template('contact.html')

@app.route('/thank_you')
def thank_you():
    return "<h2>Thank you for contacting us! We’ll get back to you soon.</h2>"

# ---------- AUTH ----------
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        conn = sqlite3.connect('database.db')
        c = conn.cursor()
        c.execute('SELECT id, password_hash FROM auth_users WHERE username = ?', (username,))
        row = c.fetchone()
        conn.close()
        if row and check_password_hash(row[1], password):
            session['user_id'] = row[0]
            session['username'] = username
            return redirect(url_for('home'))
        return render_template('login.html', error='Invalid credentials')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('home'))

# ---------- PRODUCTS API ----------
@app.route('/api/products')
def api_products():
    # helper to check column existence
    def has_column(table, col):
        cur = conn.cursor()
        cur.execute(f"PRAGMA table_info({table})")
        return col in [row[1] for row in cur.fetchall()]

    category = request.args.get('category')
    featured = request.args.get('featured')
    q = request.args.get('q')
    date_from = request.args.get('date_from')  # YYYY-MM-DD
    date_to = request.args.get('date_to')      # YYYY-MM-DD
    conn = sqlite3.connect('database.db')
    # Determine if products.created_at exists
    created_ok = has_column('products', 'created_at')
    select_cols = 'id, name, price, image_url, category, is_featured' + (', created_at' if created_ok else '')
    query = f'SELECT {select_cols} FROM products'
    params = []
    clauses = []
    if category:
        clauses.append('category = ?')
        params.append(category)
    if featured == '1':
        clauses.append('is_featured = 1')
    if q:
        clauses.append('name LIKE ?')
        params.append(f'%{q}%')
    # Only apply date filters if created_at exists
    if created_ok and date_from:
        clauses.append("date(created_at) >= date(?)")
        params.append(date_from)
    if created_ok and date_to:
        clauses.append("date(created_at) <= date(?)")
        params.append(date_to)
    if clauses:
        query += ' WHERE ' + ' AND '.join(clauses)
    query += (' ORDER BY datetime(created_at) DESC, id DESC' if created_ok else ' ORDER BY id DESC')
    c = conn.cursor()
    c.execute(query, params)
    rows = c.fetchall()
    conn.close()
    items = []
    for r in rows:
        base = {
            'id': r[0],
            'name': r[1],
            'price': r[2],
            'image_url': r[3],
            'category': r[4],
            'is_featured': bool(r[5])
        }
        if created_ok:
            base['created_at'] = r[6]
        else:
            base['created_at'] = None
        items.append(base)
    return jsonify(items)

# ---------- ORDERS API ----------
@app.route('/api/orders', methods=['POST'])
def api_create_order():
    data = request.get_json(silent=True) or {}
    user = data.get('user') or {}
    items = data.get('items') or []
    payment = data.get('payment') or {}
    if not isinstance(items, list) or len(items) == 0:
        return jsonify({'error': 'No items provided'}), 400
    # Calculate total
    total = 0.0
    normalized_items = []
    for it in items:
        try:
            price = float(it.get('price', 0))
            qty = int(it.get('quantity', 1))
        except (ValueError, TypeError):
            return jsonify({'error': 'Invalid item price/quantity'}), 400
        total += price * qty
        normalized_items.append({
            'name': str(it.get('name', '')),
            'price': price,
            'quantity': qty,
            'image_url': it.get('image_url', '')
        })
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute('''INSERT INTO orders (customer_name, customer_email, customer_phone, customer_address, total)
                 VALUES (?, ?, ?, ?, ?)''', (
        user.get('name', ''), user.get('email', ''), user.get('phone', ''), user.get('address', ''), total
    ))
    order_id = c.lastrowid
    for it in normalized_items:
        c.execute('''INSERT INTO order_items (order_id, product_name, price, quantity, image_url)
                     VALUES (?, ?, ?, ?, ?)''', (
            order_id, it['name'], it['price'], it['quantity'], it['image_url']
        ))
    # Store payment
    method = (payment.get('method') or 'COD').upper()
    status = payment.get('status') or ('paid' if method in ('COD',) else 'pending')
    # keep only masked details
    details = payment.get('details') or ''
    c.execute('''INSERT INTO payments (order_id, method, status, details)
                 VALUES (?, ?, ?, ?)''', (order_id, method, status, details))
    conn.commit()
    conn.close()
    return jsonify({'order_id': order_id, 'total': total, 'payment': {'method': method, 'status': status}}), 201

@app.route('/admin', methods=['GET', 'POST'])
def admin():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        price = request.form.get('price', '').strip()
        image_url = request.form.get('image_url', '').strip()
        category = request.form.get('category', '').strip()
        is_featured = 1 if request.form.get('is_featured') == 'on' else 0
        if name and price:
            try:
                price_val = float(price)
            except ValueError:
                price_val = None
            if price_val is not None:
                conn = sqlite3.connect('database.db')
                c = conn.cursor()
                c.execute(
                    'INSERT INTO products (name, price, image_url, category, is_featured) VALUES (?, ?, ?, ?, ?)',
                    (name, price_val, image_url, category, is_featured)
                )
                conn.commit()
                conn.close()
        return redirect(url_for('admin'))

    # GET with filters
    q = request.args.get('q', '').strip()
    category = request.args.get('category', '').strip()
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    # helper using this cursor
    def has_column(table, col):
        c.execute(f"PRAGMA table_info({table})")
        return col in [row[1] for row in c.fetchall()]

    # Products list: include created_at only if column exists
    prod_created = has_column('products', 'created_at')
    select_cols = 'id, name, price, image_url, category, is_featured' + (', created_at' if prod_created else '')
    query = f'SELECT {select_cols} FROM products'
    params = []
    clauses = []
    if q:
        clauses.append('name LIKE ?')
        params.append(f'%{q}%')
    if category:
        clauses.append('category = ?')
        params.append(category)
    if clauses:
        query += ' WHERE ' + ' AND '.join(clauses)
    query += ' ORDER BY id DESC'
    c.execute(query, params)
    rows = c.fetchall()
    # categories for filter dropdown
    c.execute('SELECT DISTINCT COALESCE(category, "") FROM products ORDER BY 1')
    categories = [r[0] for r in c.fetchall()]
    products = []
    for r in rows:
        item = {
            'id': r[0],
            'name': r[1],
            'price': float(r[2] or 0),
            'image_url': r[3],
            'category': r[4] or '',
            'is_featured': bool(r[5]),
            'created_at': (r[6] if prod_created else None),
        }
        products.append(item)
    # Fetch orders summary
    # Orders listing, tolerate missing created_at
    ord_created = has_column('orders', 'created_at')
    if ord_created:
        c.execute('''SELECT o.id, o.customer_name, o.customer_email, o.customer_phone, o.customer_address, o.total, o.created_at,
                            COALESCE(p.method, ''), COALESCE(p.status, ''), COALESCE(p.details, '')
                     FROM orders o
                     LEFT JOIN payments p ON p.order_id = o.id
                     ORDER BY datetime(o.created_at) DESC, o.id DESC''')
    else:
        c.execute('''SELECT o.id, o.customer_name, o.customer_email, o.customer_phone, o.customer_address, o.total, '' as created_at,
                            COALESCE(p.method, ''), COALESCE(p.status, ''), COALESCE(p.details, '')
                     FROM orders o
                     LEFT JOIN payments p ON p.order_id = o.id
                     ORDER BY o.id DESC''')
    order_rows = c.fetchall()
    orders = []
    for o in order_rows:
        c.execute('''SELECT product_name, price, quantity, image_url FROM order_items WHERE order_id = ?''', (o[0],))
        items = [{'product_name': i[0], 'price': i[1], 'quantity': i[2], 'image_url': i[3]} for i in c.fetchall()]
        orders.append({
            'id': o[0],
            'customer_name': o[1],
            'customer_email': o[2],
            'customer_phone': o[3],
            'customer_address': o[4],
            'total': float(o[5] or 0),
            'created_at': o[6],
            'items': items,
            'items_count': sum(it['quantity'] for it in items)
            ,'payment_method': o[7]
            ,'payment_status': o[8]
            ,'payment_details': o[9]
        })
    # Fetch contacts/users
    c.execute('SELECT id, name, email, message FROM users ORDER BY id DESC')
    contact_users = [{'id': u[0], 'name': u[1], 'email': u[2], 'message': u[3]} for u in c.fetchall()]
    # Aggregate revenue
    revenue = sum((o['total'] or 0) for o in orders)
    conn.close()
    return render_template('admin.html', products=products, q=q, category=category, categories=categories, orders=orders, contact_users=contact_users, revenue=revenue)

# ---------- RUN APP ----------
if __name__ == '__main__':
    init_db()
    app.run(debug=True)
