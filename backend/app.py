"""AAMASON backend: Flask + MongoDB REST API. Also serves the frontend and Swagger UI."""
import os
import re
from datetime import datetime, timezone
from functools import wraps

from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_from_directory, session
from pymongo import MongoClient, ReturnDocument
from werkzeug.security import check_password_hash, generate_password_hash

from openapi import build_spec

BASE = os.path.dirname(os.path.abspath(__file__))
FRONTEND = os.path.join(BASE, "..", "frontend")

load_dotenv(os.path.join(BASE, ".env"))

app = Flask(__name__, static_folder=FRONTEND, static_url_path="")
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-me")

is_https = (
    os.environ.get("RENDER", "").lower() == "true"
    or os.environ.get("SESSION_COOKIE_SECURE", "").lower() == "true"
)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=is_https,
)

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
PHONE_RE = re.compile(r"^\d{7,15}$")
POSTAL_RE = re.compile(r"^[A-Za-z0-9 -]{4,10}$")
MAX_QTY = 10  # per-item limit in cart (boundary value: 1..10)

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

MONGO_URI = os.environ.get("MONGODB_URI", "mongodb://localhost:27017")
DB_NAME = os.environ.get("DB_NAME", "aamason")

mongo_client = MongoClient(MONGO_URI)
mongo_db = mongo_client[DB_NAME]

users_col = mongo_db["users"]
products_col = mongo_db["products"]
cart_col = mongo_db["cart_items"]
orders_col = mongo_db["orders"]
counters_col = mongo_db["counters"]

users_col.create_index("email", unique=True)
cart_col.create_index([("user_id", 1), ("product_id", 1)], unique=True)


def next_id(name: str) -> int:
    doc = counters_col.find_one_and_update(
        {"_id": name},
        {"$inc": {"seq": 1}},
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )
    return int(doc["seq"])


def init_db():
    if products_col.count_documents({}) == 0:
        docs = []
        for name, category, price, stock, rating, emoji, description, featured, sold in SEED:
            docs.append({
                "id": next_id("products"),
                "name": name,
                "category": category,
                "price": float(price),
                "stock": int(stock),
                "rating": float(rating),
                "emoji": emoji,
                "description": description,
                "featured": int(featured),
                "sold": int(sold),
            })
        if docs:
            products_col.insert_many(docs)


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
    name = str(d.get("name", "")).strip()
    email = str(d.get("email", "")).strip().lower()
    pw = d.get("password", "")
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
    session["user_id"] = uid
    return jsonify(message="Registration successful.", user={"id": uid, "name": name, "email": email}), 201


@app.post("/api/login")
def login():
    d = body()
    email = str(d.get("email", "")).strip().lower()
    pw = d.get("password", "")
    if not email or not pw:
        return err("Email and password are required.", 400)

    u = users_col.find_one({"email": email})
    if not u or not check_password_hash(u["password_hash"], str(pw)):
        return err("Invalid email or password.", 401)

    session["user_id"] = int(u["id"])
    return jsonify(message="Login successful.", user={"id": int(u["id"]), "name": u["name"], "email": u["email"]})


@app.post("/api/logout")
def logout():
    session.clear()
    return jsonify(message="Logged out.")


@app.get("/api/me")
def me():
    if "user_id" not in session:
        return jsonify(user=None)
    u = users_col.find_one({"id": session["user_id"]}, {"_id": 0, "id": 1, "name": 1, "email": 1})
    return jsonify(user=u)


# ---------------------------------------------------------------- products
def product_dict(doc):
    d = {k: v for k, v in doc.items() if k != "_id"}
    stock = int(d.get("stock", 0))
    d["stock"] = stock
    d["in_stock"] = stock > 0
    d["featured"] = bool(d.get("featured", 0))
    return d


def query_products(q="", category="", sort="", featured=False, limit=None):
    query = {}
    if q:
        pattern = {"$regex": re.escape(q), "$options": "i"}
        query["$or"] = [{"name": pattern}, {"description": pattern}, {"category": pattern}]
    if category:
        query["category"] = category
    if featured:
        query["featured"] = 1

    sort_map = {
        "": [("id", 1)],
        "price_asc": [("price", 1), ("id", 1)],
        "price_desc": [("price", -1), ("id", 1)],
        "best": [("sold", -1), ("id", 1)],
    }
    cursor = products_col.find(query).sort(sort_map[sort])
    if limit:
        cursor = cursor.limit(int(limit))
    return [product_dict(doc) for doc in cursor]


def list_args():
    sort = request.args.get("sort", "")
    if sort not in ("", "price_asc", "price_desc", "best"):
        return None, err("Invalid sort. Use price_asc, price_desc or best.", 400)
    limit = request.args.get("limit")
    if limit is not None and (not limit.isdigit() or int(limit) < 1):
        return None, err("limit must be a positive integer.", 400)
    return (
        dict(
            category=request.args.get("category", "").strip(),
            sort=sort,
            limit=int(limit) if limit else None,
        ),
        None,
    )


@app.get("/api/products")
def products():
    a, e = list_args()
    if e:
        return e
    return jsonify(products=query_products(featured=request.args.get("featured") == "1", **a))


@app.get("/api/products/search")
def search_products():
    a, e = list_args()
    if e:
        return e
    q = request.args.get("q", "").strip()
    if not q:
        return err("Search query 'q' is required.", 400)
    return jsonify(query=q, products=query_products(q=q, **a))


@app.get("/api/products/<int:pid>")
def product(pid):
    doc = products_col.find_one({"id": pid})
    return jsonify(product=product_dict(doc)) if doc else err("Product not found.", 404)


@app.get("/api/categories")
def categories():
    cats = sorted(c for c in products_col.distinct("category") if c)
    return jsonify(categories=cats)


# ---------------------------------------------------------------- cart
def cart_payload():
    uid = session["user_id"]
    cart_docs = list(cart_col.find({"user_id": uid}))
    if not cart_docs:
        return {"items": [], "item_count": 0, "subtotal": 0.0}

    pids = [int(c["product_id"]) for c in cart_docs]
    prod_map = {
        int(p["id"]): p
        for p in products_col.find({"id": {"$in": pids}})
    }

    items = []
    for c in sorted(cart_docs, key=lambda x: int(x["product_id"])):
        pid = int(c["product_id"])
        p = prod_map.get(pid)
        if not p:
            continue
        qty = int(c["quantity"])
        price = float(p["price"])
        items.append({
            "product_id": pid,
            "name": p["name"],
            "price": price,
            "emoji": p.get("emoji", "🛍️"),
            "stock": int(p.get("stock", 0)),
            "quantity": qty,
            "line_total": round(price * qty, 2),
        })

    return {
        "items": items,
        "item_count": sum(i["quantity"] for i in items),
        "subtotal": round(sum(i["line_total"] for i in items), 2),
    }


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
    if e:
        return e
    p = products_col.find_one({"id": pid})
    if not p:
        return err("Product not found.", 404)
    uid = session["user_id"]
    row = cart_col.find_one({"user_id": uid, "product_id": pid})
    new_qty = qty + (int(row["quantity"]) if row else 0)
    stock = int(p.get("stock", 0))
    if stock < 1:
        return err("This product is out of stock.", 409)
    if new_qty > stock:
        return err(f"Only {stock} unit(s) available in stock.", 409)
    if new_qty > MAX_QTY:
        return err(f"You can order at most {MAX_QTY} units of one product.", 400)

    cart_col.update_one(
        {"user_id": uid, "product_id": pid},
        {"$set": {"user_id": uid, "product_id": pid, "quantity": new_qty}},
        upsert=True,
    )
    return jsonify(message="Added to cart.", **cart_payload()), 201


@app.put("/api/cart/update")
@login_required
def cart_update():
    pid, qty, e = check_qty(body(), 0)  # 0 removes the item
    if e:
        return e
    uid = session["user_id"]
    if not cart_col.find_one({"user_id": uid, "product_id": pid}):
        return err("Item is not in your cart.", 404)
    p = products_col.find_one({"id": pid})
    stock = int(p.get("stock", 0)) if p else 0
    if qty > stock:
        return err(f"Only {stock} unit(s) available in stock.", 409)
    if qty == 0:
        cart_col.delete_one({"user_id": uid, "product_id": pid})
    else:
        cart_col.update_one({"user_id": uid, "product_id": pid}, {"$set": {"quantity": qty}})
    return jsonify(message="Cart updated.", **cart_payload())


@app.delete("/api/cart/remove/<int:pid>")
@login_required
def cart_remove(pid):
    uid = session["user_id"]
    res = cart_col.delete_one({"user_id": uid, "product_id": pid})
    if res.deleted_count == 0:
        return err("Item is not in your cart.", 404)
    return jsonify(message="Item removed.", **cart_payload())


# ---------------------------------------------------------------- orders
def order_dict(doc, with_items=True):
    d = {k: v for k, v in doc.items() if k != "_id"}
    if isinstance(d.get("created_at"), datetime):
        d["created_at"] = d["created_at"].isoformat()
    if not with_items:
        d.pop("items", None)
    return d


@app.post("/api/orders")
@login_required
def create_order():
    d = body()
    rules = {
        "full_name": lambda v: 2 <= len(v) <= 80,
        "phone": lambda v: PHONE_RE.match(v),
        "street": lambda v: 5 <= len(v) <= 120,
        "city": lambda v: 2 <= len(v) <= 50,
        "postal_code": lambda v: POSTAL_RE.match(v),
    }
    for field, ok in rules.items():
        v = str(d.get(field, "")).strip()
        if not v or not ok(v):
            return err(f"Invalid or missing {field.replace('_', ' ')}.", 400)
    if d.get("payment_method") != "COD":
        return err("Only Cash on Delivery (COD) is supported.", 400)

    cart = cart_payload()
    if not cart["items"]:
        return err("Your cart is empty.", 400)
    for i in cart["items"]:
        if i["quantity"] > i["stock"]:
            return err(f"Insufficient stock for '{i['name']}' (available: {i['stock']}).", 409)

    uid = session["user_id"]
    oid = next_id("orders")
    order_items = [
        {
            "product_id": i["product_id"],
            "name": i["name"],
            "price": i["price"],
            "quantity": i["quantity"],
        }
        for i in cart["items"]
    ]
    order_doc = {
        "id": oid,
        "user_id": uid,
        "total": cart["subtotal"],
        "status": "Placed",
        "payment_method": "COD",
        "full_name": str(d["full_name"]).strip(),
        "phone": str(d["phone"]).strip(),
        "street": str(d["street"]).strip(),
        "city": str(d["city"]).strip(),
        "postal_code": str(d["postal_code"]).strip(),
        "created_at": datetime.now(timezone.utc),
        "items": order_items,
    }
    orders_col.insert_one(order_doc)

    for i in cart["items"]:
        products_col.update_one(
            {"id": i["product_id"]},
            {"$inc": {"stock": -i["quantity"], "sold": i["quantity"]}},
        )
    cart_col.delete_many({"user_id": uid})

    return jsonify(message="Order placed successfully.", order=order_dict(order_doc)), 201


@app.get("/api/orders")
@login_required
def list_orders():
    rows = orders_col.find({"user_id": session["user_id"]}).sort("id", -1)
    return jsonify(orders=[order_dict(o, False) for o in rows])


@app.get("/api/orders/<int:oid>")
@login_required
def get_order(oid):
    o = orders_col.find_one({"id": oid, "user_id": session["user_id"]})
    return jsonify(order=order_dict(o)) if o else err("Order not found.", 404)


# ---------------------------------------------------------------- docs, pages, errors
@app.get("/api/openapi.json")
def openapi():
    return jsonify(build_spec())


@app.get("/docs")
def docs():
    return (
        "<!doctype html><title>AAMASON API Docs</title>"
        '<link rel="stylesheet" href="https://unpkg.com/swagger-ui-dist@5/swagger-ui.css">'
        '<div id="ui"></div><script src="https://unpkg.com/swagger-ui-dist@5/swagger-ui-bundle.js"></script>'
        '<script>SwaggerUIBundle({url:"/api/openapi.json",dom_id:"#ui"})</script>'
    )


@app.get("/")
def index():
    return send_from_directory(FRONTEND, "index.html")


@app.errorhandler(404)
def not_found(_):
    return (
        err("Resource not found.", 404)
        if request.path.startswith("/api")
        else send_from_directory(FRONTEND, "index.html")
    )


@app.errorhandler(405)
def bad_method(_):
    return err("Method not allowed.", 405)


@app.errorhandler(500)
def server_error(_):
    return err("Internal server error.", 500)


init_db()

if __name__ == "__main__":
    app.run(debug=True, port=5000)