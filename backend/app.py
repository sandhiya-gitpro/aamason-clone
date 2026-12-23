"""AAMASON backend: Flask + SQLite REST API. Also serves the frontend and Swagger UI."""
import os, re, sqlite3
from functools import wraps
from flask import Flask, jsonify, request, session, g, send_from_directory
from werkzeug.security import generate_password_hash, check_password_hash
from openapi import build_spec

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("AAMASON_DB", os.path.join(BASE, "aamason.db"))
FRONTEND = os.path.join(BASE, "..", "frontend")

app = Flask(__name__, static_folder=FRONTEND, static_url_path="")
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-me")

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
PHONE_RE = re.compile(r"^\d{7,15}$")
POSTAL_RE = re.compile(r"^[A-Za-z0-9 -]{4,10}$")
MAX_QTY = 10  # per-item limit in cart (boundary value: 1..10)

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT NOT NULL,
  email TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL,
  price REAL NOT NULL, stock INTEGER NOT NULL, rating REAL, emoji TEXT, description TEXT,
  featured INTEGER DEFAULT 0, sold INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS cart_items(user_id INTEGER, product_id INTEGER, quantity INTEGER NOT NULL,
  PRIMARY KEY(user_id, product_id));
CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, user_id INTEGER, total REAL, status TEXT,
  payment_method TEXT, full_name TEXT, phone TEXT, street TEXT, city TEXT, postal_code TEXT,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS order_items(order_id INTEGER, product_id INTEGER, name TEXT, price REAL, quantity INTEGER);
"""

# name, category, price, stock, rating, emoji, description, featured, sold
SEED = [
 ("Nova X Smartphone", "Electronics", 599.00, 25, 4.5, "📱", "6.5-inch OLED display, 128GB storage, 50MP camera.", 1, 320),
 ("AirBeat Wireless Earbuds", "Electronics", 59.99, 80, 4.3, "🎧", "Noise-cancelling earbuds with 24-hour battery.", 1, 540),
 ("UltraBook 14 Laptop", "Electronics", 899.00, 12, 4.6, "💻", "14-inch laptop, 16GB RAM, 512GB SSD.", 1, 150),
 ("PulseFit Smartwatch", "Electronics", 129.50, 0, 4.1, "⌚", "Heart-rate, sleep and step tracking. Currently sold out.", 0, 210),
 ("Classic Denim Jacket", "Fashion", 49.99, 40, 4.2, "🧥", "Regular-fit denim jacket in washed blue.", 1, 130),
 ("Runner Pro Sneakers", "Fashion", 79.00, 55, 4.4, "👟", "Lightweight breathable running shoes.", 0, 410),
 ("Everyday Cotton T-Shirt", "Fashion", 12.99, 200, 4.0, "👕", "100% cotton crew-neck tee.", 0, 620),
 ("Trail Backpack 30L", "Fashion", 39.99, 35, 4.5, "🎒", "Water-resistant backpack with laptop sleeve.", 0, 280),
 ("Brewmaster Coffee Maker", "Home & Kitchen", 69.00, 20, 4.4, "☕", "12-cup programmable coffee maker.", 1, 190),
 ("Chef's Non-Stick Pan Set", "Home & Kitchen", 54.50, 30, 4.3, "🍳", "3-piece non-stick frying pan set.", 0, 240),
 ("Cozy Fleece Blanket", "Home & Kitchen", 24.99, 3, 4.6, "🛏️", "Soft throw blanket. Low stock item for testing.", 0, 360),
 ("The Testing Mindset (Book)", "Books", 18.00, 100, 4.8, "📘", "A practical guide to software quality.", 1, 470),
 ("Python for Beginners (Book)", "Books", 22.50, 75, 4.7, "🐍", "Learn Python step by step.", 0, 520),
 ("Mystery at Midnight (Novel)", "Books", 9.99, 150, 4.1, "📕", "A gripping mystery novel.", 0, 300),
 ("Pro Yoga Mat", "Sports", 29.00, 60, 4.5, "🧘", "6mm anti-slip yoga mat.", 0, 270),
 ("Adjustable Dumbbell Set", "Sports", 149.00, 10, 4.6, "🏋️", "Adjustable 2-24kg dumbbell pair.", 1, 95),
 ("Smart LED Desk Lamp", "Home & Kitchen", 34.00, 45, 4.2, "💡", "Dimmable lamp with USB charging port.", 0, 175),
]


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_):
    db = g.pop("db", None)
    if db:
        db.close()


def init_db():
    db = sqlite3.connect(DB_PATH)
    db.executescript(SCHEMA)
    if db.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0:
        db.executemany("INSERT INTO products(name,category,price,stock,rating,emoji,description,featured,sold)"
                       " VALUES(?,?,?,?,?,?,?,?,?)", SEED)
    db.commit()
    db.close()


def err(msg, code):
    return jsonify(error=msg), code


def login_required(f):
    @wraps(f)
    def wrapper(*a, **kw):
        if "user_id" not in session:
            return err("Authentication required. Please log in.", 401)
        return f(*a, **kw)
    return wrapper


def as_int(v):
    """Return v as int, or None when it is not a whole number (bools/floats/strings rejected)."""
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


# ---------------------------------------------------------------- auth
@app.post("/api/register")
def register():
    d = body()
    name, email, pw = str(d.get("name", "")).strip(), str(d.get("email", "")).strip().lower(), d.get("password", "")
    if not 2 <= len(name) <= 50:
        return err("Name must be 2-50 characters.", 400)
    if not EMAIL_RE.match(email):
        return err("Please enter a valid email address.", 400)
    if not isinstance(pw, str) or len(pw) < 8 or not re.search(r"[A-Za-z]", pw) or not re.search(r"\d", pw):
        return err("Password must be at least 8 characters and contain a letter and a number.", 400)
    if users_col.find_one({"email": email}):
        return err("An account with this email already exists.", 409)

    uid = next_id("users")
    users_col.insert_one({
        "id": uid,
        "name": name,
        "email": email,
        "password_hash": generate_password_hash(pw),
        "created_at": datetime.now(timezone.utc),
    })
    return jsonify(message="Registration successful.", user={"id": uid, "name": name, "email": email}), 201


@app.post("/api/login")
def login():
    d = body()
    email, pw = str(d.get("email", "")).strip().lower(), d.get("password", "")
    if not email or not pw:
        return err("Email and password are required.", 400)
    u = get_db().execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if not u or not check_password_hash(u["password_hash"], str(pw)):
        return err("Invalid email or password.", 401)
    session["user_id"] = u["id"]
    return jsonify(message="Login successful.", user={"id": u["id"], "name": u["name"], "email": u["email"]})


@app.post("/api/logout")
def logout():
    session.clear()
    return jsonify(message="Logged out.")


@app.get("/api/me")
def me():
    if "user_id" not in session:
        return jsonify(user=None)
    u = get_db().execute("SELECT id,name,email FROM users WHERE id=?", (session["user_id"],)).fetchone()
    return jsonify(user=dict(u) if u else None)


# ---------------------------------------------------------------- products
def product_dict(r):
    d = dict(r)
    d["in_stock"] = d["stock"] > 0
    d["featured"] = bool(d["featured"])
    return d


def query_products(q="", category="", sort="", featured=False, limit=None):
    sql, args = "SELECT * FROM products WHERE 1=1", []
    if q:
        sql += " AND (name LIKE ? OR description LIKE ? OR category LIKE ?)"
        args += [f"%{q}%"] * 3
    if category:
        sql += " AND category=?"; args.append(category)
    if featured:
        sql += " AND featured=1"
    order = {"": "id", "price_asc": "price ASC", "price_desc": "price DESC", "best": "sold DESC"}
    sql += " ORDER BY " + order[sort]
    if limit:
        sql += " LIMIT ?"; args.append(limit)
    return [product_dict(r) for r in get_db().execute(sql, args)]


def list_args():
    sort = request.args.get("sort", "")
    if sort not in ("", "price_asc", "price_desc", "best"):
        return None, err("Invalid sort. Use price_asc, price_desc or best.", 400)
    limit = request.args.get("limit")
    if limit is not None and (not limit.isdigit() or int(limit) < 1):
        return None, err("limit must be a positive integer.", 400)
    return dict(category=request.args.get("category", "").strip(), sort=sort,
                limit=int(limit) if limit else None), None


@app.get("/api/products")
def products():
    a, e = list_args()
    if e: return e
    return jsonify(products=query_products(featured=request.args.get("featured") == "1", **a))


@app.get("/api/products/search")
def search_products():
    a, e = list_args()
    if e: return e
    q = request.args.get("q", "").strip()
    if not q:
        return err("Search query 'q' is required.", 400)
    return jsonify(query=q, products=query_products(q=q, **a))


@app.get("/api/products/<int:pid>")
def product(pid):
    r = get_db().execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
    return jsonify(product=product_dict(r)) if r else err("Product not found.", 404)


@app.get("/api/categories")
def categories():
    rows = get_db().execute("SELECT DISTINCT category FROM products ORDER BY category")
    return jsonify(categories=[r[0] for r in rows])


# ---------------------------------------------------------------- cart
def cart_payload():
    rows = get_db().execute(
        "SELECT p.id product_id,p.name,p.price,p.emoji,p.stock,c.quantity FROM cart_items c "
        "JOIN products p ON p.id=c.product_id WHERE c.user_id=? ORDER BY p.id", (session["user_id"],)).fetchall()
    items = [dict(r, line_total=round(r["price"] * r["quantity"], 2)) for r in rows]
    return {"items": items, "item_count": sum(i["quantity"] for i in items),
            "subtotal": round(sum(i["line_total"] for i in items), 2)}


def check_qty(d, min_qty):
    pid, qty = as_int(d.get("product_id")), as_int(d.get("quantity"))
    if pid is None:
        return None, None, err("product_id must be an integer.", 400)
    if qty is None or qty < min_qty or qty > MAX_QTY:
        return None, None, err(f"quantity must be a whole number between {min_qty} and {MAX_QTY}.", 400)
    return pid, qty, None


@app.get("/api/cart")
@login_required
def get_cart():
    return jsonify(cart_payload())


@app.post("/api/cart/add")
@login_required
def cart_add():
    pid, qty, e = check_qty(body(), 1)
    if e: return e
    db = get_db()
    p = db.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
    if not p:
        return err("Product not found.", 404)
    row = db.execute("SELECT quantity FROM cart_items WHERE user_id=? AND product_id=?", (session["user_id"], pid)).fetchone()
    new_qty = qty + (row["quantity"] if row else 0)
    if p["stock"] < 1:
        return err("This product is out of stock.", 409)
    if new_qty > p["stock"]:
        return err(f"Only {p['stock']} unit(s) available in stock.", 409)
    if new_qty > MAX_QTY:
        return err(f"You can order at most {MAX_QTY} units of one product.", 400)
    db.execute("INSERT INTO cart_items VALUES(?,?,?) ON CONFLICT(user_id,product_id) DO UPDATE SET quantity=?",
               (session["user_id"], pid, new_qty, new_qty))
    db.commit()
    return jsonify(message="Added to cart.", **cart_payload()), 201


@app.put("/api/cart/update")
@login_required
def cart_update():
    pid, qty, e = check_qty(body(), 0)  # 0 removes the item
    if e: return e
    db = get_db()
    if not db.execute("SELECT 1 FROM cart_items WHERE user_id=? AND product_id=?", (session["user_id"], pid)).fetchone():
        return err("Item is not in your cart.", 404)
    stock = db.execute("SELECT stock FROM products WHERE id=?", (pid,)).fetchone()["stock"]
    if qty > stock:
        return err(f"Only {stock} unit(s) available in stock.", 409)
    if qty == 0:
        db.execute("DELETE FROM cart_items WHERE user_id=? AND product_id=?", (session["user_id"], pid))
    else:
        db.execute("UPDATE cart_items SET quantity=? WHERE user_id=? AND product_id=?", (qty, session["user_id"], pid))
    db.commit()
    return jsonify(message="Cart updated.", **cart_payload())


@app.delete("/api/cart/remove/<int:pid>")
@login_required
def cart_remove(pid):
    db = get_db()
    cur = db.execute("DELETE FROM cart_items WHERE user_id=? AND product_id=?", (session["user_id"], pid))
    db.commit()
    if cur.rowcount == 0:
        return err("Item is not in your cart.", 404)
    return jsonify(message="Item removed.", **cart_payload())


# ---------------------------------------------------------------- orders
def order_dict(o, with_items=True):
    d = dict(o)
    if with_items:
        d["items"] = [dict(i) for i in get_db().execute(
            "SELECT product_id,name,price,quantity FROM order_items WHERE order_id=?", (o["id"],))]
    return d


@app.post("/api/orders")
@login_required
def create_order():
    d = body()
    rules = {"full_name": lambda v: 2 <= len(v) <= 80, "phone": lambda v: PHONE_RE.match(v),
             "street": lambda v: 5 <= len(v) <= 120, "city": lambda v: 2 <= len(v) <= 50,
             "postal_code": lambda v: POSTAL_RE.match(v)}
    for field, ok in rules.items():
        v = str(d.get(field, "")).strip()
        if not v or not ok(v):
            return err(f"Invalid or missing {field.replace('_', ' ')}.", 400)
    if d.get("payment_method") != "COD":
        return err("Only Cash on Delivery (COD) is supported.", 400)
    cart = cart_payload()
    if not cart["items"]:
        return err("Your cart is empty.", 400)
    db = get_db()
    for i in cart["items"]:
        if i["quantity"] > i["stock"]:
            return err(f"Insufficient stock for '{i['name']}' (available: {i['stock']}).", 409)
    cur = db.execute("INSERT INTO orders(user_id,total,status,payment_method,full_name,phone,street,city,postal_code)"
                     " VALUES(?,?,?,?,?,?,?,?,?)",
                     (session["user_id"], cart["subtotal"], "Placed", "COD",
                      *[str(d[f]).strip() for f in rules]))
    oid = cur.lastrowid
    for i in cart["items"]:
        db.execute("INSERT INTO order_items VALUES(?,?,?,?,?)", (oid, i["product_id"], i["name"], i["price"], i["quantity"]))
        db.execute("UPDATE products SET stock=stock-?, sold=sold+? WHERE id=?", (i["quantity"], i["quantity"], i["product_id"]))
    db.execute("DELETE FROM cart_items WHERE user_id=?", (session["user_id"],))
    db.commit()
    o = db.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()
    return jsonify(message="Order placed successfully.", order=order_dict(o)), 201


@app.get("/api/orders")
@login_required
def list_orders():
    rows = get_db().execute("SELECT * FROM orders WHERE user_id=? ORDER BY id DESC", (session["user_id"],))
    return jsonify(orders=[order_dict(o, False) for o in rows])


@app.get("/api/orders/<int:oid>")
@login_required
def get_order(oid):
    o = get_db().execute("SELECT * FROM orders WHERE id=? AND user_id=?", (oid, session["user_id"])).fetchone()
    return jsonify(order=order_dict(o)) if o else err("Order not found.", 404)


# ---------------------------------------------------------------- docs, pages, errors
@app.get("/api/openapi.json")
def openapi():
    return jsonify(build_spec())


@app.get("/docs")
def docs():
    return ('<!doctype html><title>AAMASON API Docs</title>'
            '<link rel="stylesheet" href="https://unpkg.com/swagger-ui-dist@5/swagger-ui.css">'
            '<div id="ui"></div><script src="https://unpkg.com/swagger-ui-dist@5/swagger-ui-bundle.js"></script>'
            '<script>SwaggerUIBundle({url:"/api/openapi.json",dom_id:"#ui"})</script>')


@app.get("/")
def index():
    return send_from_directory(FRONTEND, "index.html")


@app.errorhandler(404)
def not_found(_):
    return err("Resource not found.", 404) if request.path.startswith("/api") else send_from_directory(FRONTEND, "index.html")


@app.errorhandler(405)
def bad_method(_):
    return err("Method not allowed.", 405)


@app.errorhandler(500)
def server_error(_):
    return err("Internal server error.", 500)


init_db()

if __name__ == "__main__":
    app.run(debug=True, port=5000)
