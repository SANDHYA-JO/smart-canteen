import os
import re
import sqlite3
import secrets
from datetime import datetime
from functools import wraps
from flask import (
    Flask,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATABASE_PATH = os.path.join(BASE_DIR, "database.db")
UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "images")
ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "gif"}

VALID_CATEGORIES = ["Breakfast", "Lunch", "Snacks", "Beverages", "Fast Food"]
VALID_ORDER_STATUSES = [
    "Order Placed",
    "Preparing",
    "Ready for Pickup",
    "Completed",
    "Cancelled",
]

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get(
    "SMART_CANTEEN_SECRET", "smart-canteen-campus-secret-2026-dev"
)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 MB max upload

os.makedirs(UPLOAD_FOLDER, exist_ok=True)


# ---------------------------------------------------------------------------
# Database Connection & Initialization
# ---------------------------------------------------------------------------
def get_db():
    """Get a per-request SQLite database connection with row factory enabled."""
    if "db" not in g:
        conn = sqlite3.connect(DATABASE_PATH)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        g.db = conn
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    """Close the per-request SQLite connection."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """Create database tables if they do not exist and seed initial data."""
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")

    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS Users (
            user_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            student_id TEXT UNIQUE,
            role TEXT NOT NULL DEFAULT 'student' CHECK (role IN ('student', 'admin'))
        );

        CREATE TABLE IF NOT EXISTS Food_Items (
            food_id INTEGER PRIMARY KEY AUTOINCREMENT,
            food_name TEXT NOT NULL,
            description TEXT NOT NULL,
            category TEXT NOT NULL,
            price REAL NOT NULL CHECK (price > 0),
            image_url TEXT NOT NULL,
            availability INTEGER NOT NULL DEFAULT 1 CHECK (availability IN (0, 1)),
            is_popular INTEGER NOT NULL DEFAULT 0 CHECK (is_popular IN (0, 1))
        );

        CREATE TABLE IF NOT EXISTS Orders (
            order_id TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            total_amount REAL NOT NULL CHECK (total_amount >= 0),
            order_status TEXT NOT NULL DEFAULT 'Order Placed',
            order_date TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES Users(user_id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS Order_Items (
            order_item_id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id TEXT NOT NULL,
            food_id INTEGER,
            food_name TEXT NOT NULL DEFAULT '',
            unit_price REAL NOT NULL DEFAULT 0,
            quantity INTEGER NOT NULL CHECK (quantity > 0),
            subtotal REAL NOT NULL CHECK (subtotal >= 0),
            FOREIGN KEY (order_id) REFERENCES Orders(order_id) ON DELETE CASCADE,
            FOREIGN KEY (food_id) REFERENCES Food_Items(food_id) ON DELETE SET NULL
        );
        """
    )

    # Seed Admin user if missing
    admin = conn.execute(
        "SELECT user_id FROM Users WHERE email = ?", ("admin@smartcanteen.edu",)
    ).fetchone()
    if not admin:
        conn.execute(
            """
            INSERT INTO Users (name, email, password_hash, student_id, role)
            VALUES (?, ?, ?, ?, 'admin')
            """,
            (
                "Canteen Manager",
                "admin@smartcanteen.edu",
                generate_password_hash("Admin@123"),
                "ADMIN-001",
            ),
        )

    # Seed Demo Student user if missing
    demo_student = conn.execute(
        "SELECT user_id FROM Users WHERE email = ?", ("aarav@college.edu",)
    ).fetchone()
    if not demo_student:
        conn.execute(
            """
            INSERT INTO Users (name, email, password_hash, student_id, role)
            VALUES (?, ?, ?, ?, 'student')
            """,
            (
                "Aarav Sharma",
                "aarav@college.edu",
                generate_password_hash("Student@123"),
                "STU-2026-101",
            ),
        )

    # Seed Food_Items if empty
    food_count = conn.execute("SELECT COUNT(*) FROM Food_Items").fetchone()[0]
    if food_count == 0:
        sample_foods = [
            (
                "Classic Masala Dosa",
                "Crispy golden fermented rice crepe stuffed with spiced potato masala, served with fresh coconut chutney and steaming sambar.",
                "Breakfast",
                65.00,
                "/static/images/masala_dosa.jpg",
                1,
                1,
            ),
            (
                "Fluffy Berry Pancakes",
                "Warm buttermilk pancake stack drizzled with pure golden honey, butter pat, and fresh seasonal berries.",
                "Breakfast",
                85.00,
                "/static/images/berry_pancakes.svg",
                1,
                0,
            ),
            (
                "Paneer Tikka Rice Bowl",
                "Char-grilled spiced cottage cheese cubes over fragrant jeera rice with crunchy veggies and mint yogurt dressing.",
                "Lunch",
                140.00,
                "/static/images/paneer_bowl.jpg",
                1,
                1,
            ),
            (
                "Hyderabadi Veg Biryani",
                "Aromatic long-grain basmati rice slow-cooked with saffron, garden vegetables, and whole spices, paired with cool raita.",
                "Lunch",
                130.00,
                "/static/images/veg_biryani.svg",
                1,
                1,
            ),
            (
                "Homestyle Dal Tadka Thali",
                "Comforting tempered yellow lentils, seasonal vegetable curry, soft whole-wheat rotis, steamed rice, and fresh salad.",
                "Lunch",
                110.00,
                "/static/images/dal_thali.jpg",
                1,
                0,
            ),
            (
                "Crispy Samosa Duo",
                "Two golden flaky pastry triangles filled with spiced potatoes and green peas, served with tangy tamarind and mint chutneys.",
                "Snacks",
                35.00,
                "/static/images/samosa_duo.svg",
                1,
                1,
            ),
            (
                "Peri-Peri Masala Fries",
                "Crisp hand-cut potato fries dusted with smoky peri-peri seasoning and served alongside creamy herb garlic dip.",
                "Snacks",
                70.00,
                "/static/images/peri_fries.svg",
                1,
                0,
            ),
            (
                "Iced Caramel Cold Coffee",
                "Double-shot campus roast espresso blended with chilled milk, creamy vanilla scoop, and a rich caramel drizzle.",
                "Beverages",
                75.00,
                "/static/images/cold_coffee.svg",
                1,
                1,
            ),
            (
                "Fresh Mango Lassi",
                "Thick, velvety yogurt smoothie blended with ripe Alphonso mango pulp, honey, and a delicate pinch of cardamom.",
                "Beverages",
                60.00,
                "/static/images/mango_lassi.svg",
                1,
                0,
            ),
            (
                "Masala Chai Cup",
                "Freshly brewed Indian spiced tea infused with crushed ginger, green cardamom pods, and farm-fresh milk.",
                "Beverages",
                25.00,
                "/static/images/masala_chai.svg",
                1,
                0,
            ),
            (
                "Crispy Veg Crunch Burger",
                "Golden herb-crusted vegetable patty topped with melted cheddar, crisp iceberg lettuce, and tangy house sauce in a brioche bun.",
                "Fast Food",
                95.00,
                "/static/images/veg_burger.jpg",
                1,
                1,
            ),
            (
                "Cheesy Margherita Pizza",
                "Stone-baked 8-inch artisan crust layered with tangy tomato sauce, bubbling mozzarella, and fresh sweet basil leaves.",
                "Fast Food",
                150.00,
                "/static/images/margherita_pizza.svg",
                1,
                1,
            ),
        ]
        conn.executemany(
            """
            INSERT INTO Food_Items (food_name, description, category, price, image_url, availability, is_popular)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            sample_foods,
        )

    # Seed sample orders for demo experience if Orders table is empty
    order_count = conn.execute("SELECT COUNT(*) FROM Orders").fetchone()[0]
    if order_count == 0:
        student_row = conn.execute(
            "SELECT user_id FROM Users WHERE email = ?", ("aarav@college.edu",)
        ).fetchone()
        if student_row:
            sid = student_row["user_id"]
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            today_prefix = datetime.now().strftime("%Y%m%d")

            # Order 1: Completed today (populates daily sales nicely)
            o1_id = f"SC-{today_prefix}-1001"
            conn.execute(
                """
                INSERT INTO Orders (order_id, user_id, total_amount, order_status, order_date)
                VALUES (?, ?, ?, 'Completed', ?)
                """,
                (o1_id, sid, 215.00, now_str),
            )
            paneer = conn.execute(
                "SELECT food_id, food_name, price FROM Food_Items WHERE food_name = ?",
                ("Paneer Tikka Rice Bowl",),
            ).fetchone()
            coffee = conn.execute(
                "SELECT food_id, food_name, price FROM Food_Items WHERE food_name = ?",
                ("Iced Caramel Cold Coffee",),
            ).fetchone()
            if paneer and coffee:
                conn.execute(
                    """
                    INSERT INTO Order_Items (order_id, food_id, food_name, unit_price, quantity, subtotal)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (o1_id, paneer["food_id"], paneer["food_name"], paneer["price"], 1, paneer["price"]),
                )
                conn.execute(
                    """
                    INSERT INTO Order_Items (order_id, food_id, food_name, unit_price, quantity, subtotal)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (o1_id, coffee["food_id"], coffee["food_name"], coffee["price"], 1, coffee["price"]),
                )

            # Order 2: Preparing (shows live tracking bar immediately)
            o2_id = f"SC-{today_prefix}-1002"
            conn.execute(
                """
                INSERT INTO Orders (order_id, user_id, total_amount, order_status, order_date)
                VALUES (?, ?, ?, 'Preparing', ?)
                """,
                (o2_id, sid, 130.00, now_str),
            )
            dosa = conn.execute(
                "SELECT food_id, food_name, price FROM Food_Items WHERE food_name = ?",
                ("Classic Masala Dosa",),
            ).fetchone()
            if dosa:
                conn.execute(
                    """
                    INSERT INTO Order_Items (order_id, food_id, food_name, unit_price, quantity, subtotal)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (o2_id, dosa["food_id"], dosa["food_name"], dosa["price"], 2, dosa["price"] * 2),
                )

    conn.commit()
    conn.close()


# ---------------------------------------------------------------------------
# Auth & Helper Utilities
# ---------------------------------------------------------------------------
def current_user():
    """Return a dict representing the logged-in user or None."""
    if "user_id" not in session:
        return None
    return {
        "user_id": session["user_id"],
        "name": session.get("name"),
        "email": session.get("email"),
        "student_id": session.get("student_id"),
        "role": session.get("role"),
    }


@app.context_processor
def inject_user_and_cart_count():
    """Expose current user and cart item count to all Jinja templates."""
    cart = session.get("cart", {})
    cart_count = sum(int(qty) for qty in cart.values()) if isinstance(cart, dict) else 0
    return {
        "user": current_user(),
        "cart_count": cart_count,
        "categories": VALID_CATEGORIES,
    }


def login_required_api(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return jsonify({"error": "Authentication required. Please log in."}), 401
        return fn(*args, **kwargs)

    return wrapper


def admin_required_api(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return jsonify({"error": "Admin authentication required."}), 401
        if session.get("role") != "admin":
            return jsonify({"error": "Forbidden: Administrator privileges required."}), 403
        return fn(*args, **kwargs)

    return wrapper


def is_valid_email(email):
    return bool(re.match(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$", email))


def is_valid_student_id(student_id):
    return bool(re.match(r"^[A-Za-z0-9_-]{3,30}$", student_id))


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_IMAGE_EXTENSIONS


def generate_unique_order_id(db):
    """Generate a readable unique order ID such as SC-20261211-4829."""
    date_part = datetime.now().strftime("%Y%m%d")
    for _ in range(15):
        suffix = f"{secrets.randbelow(9000) + 1000}"
        candidate = f"SC-{date_part}-{suffix}"
        exists = db.execute(
            "SELECT 1 FROM Orders WHERE order_id = ?", (candidate,)
        ).fetchone()
        if not exists:
            return candidate
    return f"SC-{date_part}-{secrets.token_hex(3).upper()}"


def build_cart_summary(db):
    """Compute live cart items and totals strictly from database Food_Items."""
    raw_cart = session.get("cart", {})
    if not isinstance(raw_cart, dict):
        raw_cart = {}

    items = []
    total_amount = 0.0
    total_items = 0
    has_unavailable = False
    cleaned_cart = {}

    for food_id_str, qty in raw_cart.items():
        try:
            food_id = int(food_id_str)
            quantity = int(qty)
        except (ValueError, TypeError):
            continue
        if quantity <= 0:
            continue

        food = db.execute(
            "SELECT food_id, food_name, description, category, price, image_url, availability FROM Food_Items WHERE food_id = ?",
            (food_id,),
        ).fetchone()
        if not food:
            continue

        cleaned_cart[str(food_id)] = quantity
        subtotal = round(float(food["price"]) * quantity, 2)
        is_available = bool(food["availability"])
        if not is_available:
            has_unavailable = True

        total_amount = round(total_amount + subtotal, 2)
        total_items += quantity

        items.append(
            {
                "food_id": food["food_id"],
                "food_name": food["food_name"],
                "description": food["description"],
                "category": food["category"],
                "price": round(float(food["price"]), 2),
                "image_url": food["image_url"],
                "availability": is_available,
                "quantity": quantity,
                "subtotal": subtotal,
            }
        )

    if cleaned_cart != raw_cart:
        session["cart"] = cleaned_cart
        session.modified = True

    return {
        "items": items,
        "total_items": total_items,
        "total_amount": round(total_amount, 2),
        "has_unavailable": has_unavailable,
    }


def serialize_order_with_items(db, order_row):
    """Attach line items and customer metadata to an order row."""
    item_rows = db.execute(
        """
        SELECT
            oi.order_item_id,
            oi.order_id,
            oi.food_id,
            COALESCE(NULLIF(oi.food_name, ''), f.food_name, 'Menu Item') AS food_name,
            CASE WHEN oi.unit_price > 0 THEN oi.unit_price ELSE COALESCE(f.price, 0) END AS unit_price,
            oi.quantity,
            oi.subtotal,
            COALESCE(f.image_url, '/static/images/placeholder_food.jpg') AS image_url,
            COALESCE(f.category, 'Canteen') AS category
        FROM Order_Items oi
        LEFT JOIN Food_Items f ON oi.food_id = f.food_id
        WHERE oi.order_id = ?
        ORDER BY oi.order_item_id ASC
        """,
        (order_row["order_id"],),
    ).fetchall()

    return {
        "order_id": order_row["order_id"],
        "user_id": order_row["user_id"],
        "customer_name": order_row["customer_name"] if "customer_name" in order_row.keys() else None,
        "student_id": order_row["student_id"] if "student_id" in order_row.keys() else None,
        "customer_email": order_row["customer_email"] if "customer_email" in order_row.keys() else None,
        "total_amount": round(float(order_row["total_amount"]), 2),
        "order_status": order_row["order_status"],
        "order_date": order_row["order_date"],
        "items": [
            {
                "order_item_id": item["order_item_id"],
                "food_id": item["food_id"],
                "food_name": item["food_name"],
                "unit_price": round(float(item["unit_price"]), 2),
                "quantity": item["quantity"],
                "subtotal": round(float(item["subtotal"]), 2),
                "image_url": item["image_url"],
                "category": item["category"],
            }
            for item in item_rows
        ],
    }


# ---------------------------------------------------------------------------
# Frontend Page Routes
# ---------------------------------------------------------------------------
@app.route("/")
def home_page():
    db = get_db()
    popular_foods = db.execute(
        """
        SELECT food_id, food_name, description, category, price, image_url, availability, is_popular
        FROM Food_Items
        WHERE availability = 1
        ORDER BY is_popular DESC, food_id ASC
        LIMIT 6
        """
    ).fetchall()
    return render_template("index.html", popular_foods=popular_foods)


@app.route("/login")
def login_page():
    if "user_id" in session:
        if session.get("role") == "admin":
            return redirect(url_for("admin_page"))
        return redirect(url_for("menu_page"))
    return render_template("login.html", login_mode="student")


@app.route("/admin/login")
def admin_login_page():
    if "user_id" in session and session.get("role") == "admin":
        return redirect(url_for("admin_page"))
    return render_template("login.html", login_mode="admin")


@app.route("/register")
def register_page():
    if "user_id" in session:
        return redirect(url_for("menu_page"))
    return render_template("register.html")


@app.route("/menu")
def menu_page():
    return render_template("menu.html")


@app.route("/cart")
def cart_page():
    return render_template("cart.html")


@app.route("/orders")
def orders_page():
    if "user_id" not in session:
        return redirect(url_for("login_page", next="/orders"))
    return render_template("orders.html")


@app.route("/admin")
def admin_page():
    if "user_id" not in session or session.get("role") != "admin":
        return redirect(url_for("admin_login_page"))
    return render_template("admin.html")


@app.route("/logout")
def logout_redirect():
    session.clear()
    return redirect(url_for("home_page"))


# ---------------------------------------------------------------------------
# Authentication REST API
# ---------------------------------------------------------------------------
@app.route("/api/register", methods=["POST"])
def api_register():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    student_id = (data.get("student_id") or "").strip().upper()
    password = data.get("password") or ""

    if len(name) < 2 or len(name) > 80:
        return jsonify({"error": "Full name must be between 2 and 80 characters."}), 400
    if not is_valid_email(email):
        return jsonify({"error": "Please enter a valid email address."}), 400
    if not is_valid_student_id(student_id):
        return jsonify(
            {
                "error": "Student ID must be 3–30 characters (letters, numbers, hyphens, or underscores)."
            }
        ), 400
    if len(password) < 6:
        return jsonify({"error": "Password must be at least 6 characters long."}), 400

    db = get_db()
    existing_email = db.execute(
        "SELECT 1 FROM Users WHERE email = ?", (email,)
    ).fetchone()
    if existing_email:
        return jsonify({"error": "An account with this email already exists."}), 409

    existing_sid = db.execute(
        "SELECT 1 FROM Users WHERE student_id = ?", (student_id,)
    ).fetchone()
    if existing_sid:
        return jsonify({"error": "This Student ID is already registered."}), 409

    password_hash = generate_password_hash(password)
    cursor = db.execute(
        """
        INSERT INTO Users (name, email, password_hash, student_id, role)
        VALUES (?, ?, ?, ?, 'student')
        """,
        (name, email, password_hash, student_id),
    )
    db.commit()

    user_id = cursor.lastrowid
    # Preserve any guest cart items across registration
    existing_cart = session.get("cart", {})
    session.clear()
    session["user_id"] = user_id
    session["name"] = name
    session["email"] = email
    session["student_id"] = student_id
    session["role"] = "student"
    session["cart"] = existing_cart

    return (
        jsonify(
            {
                "message": "Registration successful! Welcome to Smart Canteen.",
                "user": current_user(),
            }
        ),
        201,
    )


@app.route("/api/login", methods=["POST"])
def api_login():
    data = request.get_json(silent=True) or {}
    identifier = (data.get("identifier") or data.get("email") or "").strip()
    password = data.get("password") or ""
    login_mode = (data.get("login_mode") or "student").strip().lower()

    if not identifier or not password:
        return jsonify({"error": "Email / Student ID and password are required."}), 400

    db = get_db()
    user = db.execute(
        """
        SELECT user_id, name, email, password_hash, student_id, role
        FROM Users
        WHERE LOWER(email) = LOWER(?) OR UPPER(student_id) = UPPER(?)
        """,
        (identifier, identifier),
    ).fetchone()

    if not user or not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "Invalid credentials. Please check your details and try again."}), 401

    if login_mode == "admin" and user["role"] != "admin":
        return jsonify({"error": "Access denied. This portal is restricted to canteen administrators."}), 403

    if login_mode == "student" and user["role"] == "admin":
        # Allow seamless clarity: direct admin to use Admin Login or log them in properly
        pass

    existing_cart = session.get("cart", {})
    session.clear()
    session["user_id"] = user["user_id"]
    session["name"] = user["name"]
    session["email"] = user["email"]
    session["student_id"] = user["student_id"]
    session["role"] = user["role"]
    session["cart"] = existing_cart

    return jsonify(
        {
            "message": f"Welcome back, {user['name']}!",
            "user": current_user(),
        }
    )


@app.route("/api/logout", methods=["POST"])
def api_logout():
    session.clear()
    return jsonify({"message": "Logged out successfully."})


@app.route("/api/me", methods=["GET"])
def api_me():
    user = current_user()
    if not user:
        return jsonify({"authenticated": False, "user": None})
    return jsonify({"authenticated": True, "user": user})


# ---------------------------------------------------------------------------
# Food Menu REST API
# ---------------------------------------------------------------------------
@app.route("/api/menu", methods=["GET"])
def api_get_menu():
    category = (request.args.get("category") or "").strip()
    search = (request.args.get("search") or "").strip()
    available_only = request.args.get("available_only") == "1"

    query = """
        SELECT food_id, food_name, description, category, price, image_url, availability, is_popular
        FROM Food_Items
        WHERE 1=1
    """
    params = []

    if category and category.lower() != "all":
        query += " AND LOWER(category) = LOWER(?)"
        params.append(category)

    if search:
        query += " AND (LOWER(food_name) LIKE LOWER(?) OR LOWER(description) LIKE LOWER(?) OR LOWER(category) LIKE LOWER(?))"
        like_term = f"%{search}%"
        params.extend([like_term, like_term, like_term])

    if available_only:
        query += " AND availability = 1"

    query += " ORDER BY is_popular DESC, category ASC, food_id ASC"

    db = get_db()
    rows = db.execute(query, params).fetchall()
    items = [
        {
            "food_id": row["food_id"],
            "food_name": row["food_name"],
            "description": row["description"],
            "category": row["category"],
            "price": round(float(row["price"]), 2),
            "image_url": row["image_url"],
            "availability": bool(row["availability"]),
            "is_popular": bool(row["is_popular"]),
        }
        for row in rows
    ]
    return jsonify({"items": items, "count": len(items)})


def _parse_menu_payload():
    """Parse either JSON or multipart form data for creating/updating a food item."""
    if request.content_type and "multipart/form-data" in request.content_type:
        data = request.form.to_dict()
        file = request.files.get("image_file")
    else:
        data = request.get_json(silent=True) or {}
        file = None

    food_name = (data.get("food_name") or "").strip()
    description = (data.get("description") or "").strip()
    category = (data.get("category") or "").strip()
    raw_price = data.get("price")
    raw_avail = data.get("availability", True)
    raw_popular = data.get("is_popular", False)
    image_url = (data.get("image_url") or "").strip()

    if len(food_name) < 2 or len(food_name) > 100:
        return None, "Food name must be between 2 and 100 characters."
    if len(description) < 5 or len(description) > 400:
        return None, "Description must be between 5 and 400 characters."
    if category not in VALID_CATEGORIES:
        return None, f"Category must be one of: {', '.join(VALID_CATEGORIES)}."

    try:
        price = round(float(raw_price), 2)
    except (TypeError, ValueError):
        return None, "Price must be a valid positive number."
    if price <= 0 or price > 10000:
        return None, "Price must be greater than 0 and at most 10,000."

    if isinstance(raw_avail, str):
        availability = 1 if raw_avail.lower() in ("1", "true", "yes", "on", "available") else 0
    else:
        availability = 1 if bool(raw_avail) else 0

    if isinstance(raw_popular, str):
        is_popular = 1 if raw_popular.lower() in ("1", "true", "yes", "on") else 0
    else:
        is_popular = 1 if bool(raw_popular) else 0

    if file and file.filename:
        if not allowed_file(file.filename):
            return None, "Uploaded image must be PNG, JPG, JPEG, WEBP, or GIF."
        safe_name = secure_filename(file.filename)
        unique_name = f"food_{secrets.token_hex(4)}_{safe_name}"
        file.save(os.path.join(UPLOAD_FOLDER, unique_name))
        image_url = f"/static/images/{unique_name}"
    elif not image_url:
        image_url = "/static/images/placeholder_food.jpg"
    elif not (
        image_url.startswith("/static/")
        or image_url.startswith("http://")
        or image_url.startswith("https://")
    ):
        return None, "Image URL must start with /static/, http://, or https://."

    return {
        "food_name": food_name,
        "description": description,
        "category": category,
        "price": price,
        "image_url": image_url,
        "availability": availability,
        "is_popular": is_popular,
    }, None


@app.route("/api/menu", methods=["POST"])
@admin_required_api
def api_create_menu_item():
    payload, error = _parse_menu_payload()
    if error:
        return jsonify({"error": error}), 400

    db = get_db()
    cursor = db.execute(
        """
        INSERT INTO Food_Items (food_name, description, category, price, image_url, availability, is_popular)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            payload["food_name"],
            payload["description"],
            payload["category"],
            payload["price"],
            payload["image_url"],
            payload["availability"],
            payload["is_popular"],
        ),
    )
    db.commit()
    new_id = cursor.lastrowid
    row = db.execute("SELECT * FROM Food_Items WHERE food_id = ?", (new_id,)).fetchone()
    return (
        jsonify(
            {
                "message": f"'{payload['food_name']}' added to the menu.",
                "item": {
                    "food_id": row["food_id"],
                    "food_name": row["food_name"],
                    "description": row["description"],
                    "category": row["category"],
                    "price": round(float(row["price"]), 2),
                    "image_url": row["image_url"],
                    "availability": bool(row["availability"]),
                    "is_popular": bool(row["is_popular"]),
                },
            }
        ),
        201,
    )


@app.route("/api/menu/<int:food_id>", methods=["PUT"])
@admin_required_api
def api_update_menu_item(food_id):
    db = get_db()
    existing = db.execute(
        "SELECT * FROM Food_Items WHERE food_id = ?", (food_id,)
    ).fetchone()
    if not existing:
        return jsonify({"error": "Food item not found."}), 404

    payload, error = _parse_menu_payload()
    if error:
        return jsonify({"error": error}), 400

    db.execute(
        """
        UPDATE Food_Items
        SET food_name = ?, description = ?, category = ?, price = ?, image_url = ?, availability = ?, is_popular = ?
        WHERE food_id = ?
        """,
        (
            payload["food_name"],
            payload["description"],
            payload["category"],
            payload["price"],
            payload["image_url"],
            payload["availability"],
            payload["is_popular"],
            food_id,
        ),
    )
    db.commit()
    updated = db.execute("SELECT * FROM Food_Items WHERE food_id = ?", (food_id,)).fetchone()
    return jsonify(
        {
            "message": f"'{updated['food_name']}' updated successfully.",
            "item": {
                "food_id": updated["food_id"],
                "food_name": updated["food_name"],
                "description": updated["description"],
                "category": updated["category"],
                "price": round(float(updated["price"]), 2),
                "image_url": updated["image_url"],
                "availability": bool(updated["availability"]),
                "is_popular": bool(updated["is_popular"]),
            },
        }
    )


@app.route("/api/menu/<int:food_id>/availability", methods=["PATCH"])
@admin_required_api
def api_toggle_availability(food_id):
    db = get_db()
    existing = db.execute(
        "SELECT food_id, food_name, availability FROM Food_Items WHERE food_id = ?",
        (food_id,),
    ).fetchone()
    if not existing:
        return jsonify({"error": "Food item not found."}), 404

    data = request.get_json(silent=True) or {}
    if "availability" in data:
        new_avail = 1 if bool(data["availability"]) else 0
    else:
        new_avail = 0 if existing["availability"] == 1 else 1

    db.execute(
        "UPDATE Food_Items SET availability = ? WHERE food_id = ?",
        (new_avail, food_id),
    )
    db.commit()

    status_label = "Available" if new_avail == 1 else "Unavailable"
    return jsonify(
        {
            "message": f"'{existing['food_name']}' marked as {status_label}.",
            "food_id": food_id,
            "availability": bool(new_avail),
        }
    )


@app.route("/api/menu/<int:food_id>", methods=["DELETE"])
@admin_required_api
def api_delete_menu_item(food_id):
    db = get_db()
    existing = db.execute(
        "SELECT food_id, food_name FROM Food_Items WHERE food_id = ?", (food_id,)
    ).fetchone()
    if not existing:
        return jsonify({"error": "Food item not found."}), 404

    db.execute("DELETE FROM Food_Items WHERE food_id = ?", (food_id,))
    db.commit()
    return jsonify({"message": f"'{existing['food_name']}' deleted from the menu."})


# ---------------------------------------------------------------------------
# Shopping Cart REST API (Server-side session backed & DB price validated)
# ---------------------------------------------------------------------------
@app.route("/api/cart", methods=["GET"])
def api_get_cart():
    db = get_db()
    return jsonify(build_cart_summary(db))


@app.route("/api/cart", methods=["POST"])
def api_add_to_cart():
    data = request.get_json(silent=True) or {}
    try:
        food_id = int(data.get("food_id"))
        quantity = int(data.get("quantity", 1))
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid food item or quantity."}), 400

    if quantity < 1 or quantity > 20:
        return jsonify({"error": "Quantity must be between 1 and 20."}), 400

    db = get_db()
    food = db.execute(
        "SELECT food_id, food_name, availability FROM Food_Items WHERE food_id = ?",
        (food_id,),
    ).fetchone()
    if not food:
        return jsonify({"error": "Food item does not exist."}), 404
    if food["availability"] != 1:
        return jsonify({"error": f"'{food['food_name']}' is currently unavailable."}), 400

    cart = session.get("cart", {})
    if not isinstance(cart, dict):
        cart = {}

    current_qty = int(cart.get(str(food_id), 0))
    new_qty = current_qty + quantity
    if new_qty > 20:
        return jsonify({"error": f"Maximum 20 units of '{food['food_name']}' allowed per order."}), 400

    cart[str(food_id)] = new_qty
    session["cart"] = cart
    session.modified = True

    summary = build_cart_summary(db)
    summary["message"] = f"Added {food['food_name']} to your cart."
    return jsonify(summary)


@app.route("/api/cart/<int:food_id>", methods=["PUT"])
def api_update_cart_item(food_id):
    data = request.get_json(silent=True) or {}
    try:
        quantity = int(data.get("quantity"))
    except (TypeError, ValueError):
        return jsonify({"error": "Quantity must be a valid integer."}), 400

    cart = session.get("cart", {})
    if not isinstance(cart, dict):
        cart = {}

    db = get_db()
    if quantity <= 0:
        cart.pop(str(food_id), None)
        session["cart"] = cart
        session.modified = True
        summary = build_cart_summary(db)
        summary["message"] = "Item removed from cart."
        return jsonify(summary)

    if quantity > 20:
        return jsonify({"error": "Maximum 20 units allowed per item."}), 400

    food = db.execute(
        "SELECT food_id, food_name, availability FROM Food_Items WHERE food_id = ?",
        (food_id,),
    ).fetchone()
    if not food:
        return jsonify({"error": "Food item does not exist."}), 404
    if food["availability"] != 1:
        return jsonify({"error": f"'{food['food_name']}' is currently unavailable."}), 400

    cart[str(food_id)] = quantity
    session["cart"] = cart
    session.modified = True
    summary = build_cart_summary(db)
    summary["message"] = "Cart updated."
    return jsonify(summary)


@app.route("/api/cart/<int:food_id>", methods=["DELETE"])
def api_remove_cart_item(food_id):
    cart = session.get("cart", {})
    if isinstance(cart, dict):
        cart.pop(str(food_id), None)
        session["cart"] = cart
        session.modified = True
    db = get_db()
    summary = build_cart_summary(db)
    summary["message"] = "Item removed from cart."
    return jsonify(summary)


@app.route("/api/cart", methods=["DELETE"])
def api_clear_cart():
    session["cart"] = {}
    session.modified = True
    db = get_db()
    summary = build_cart_summary(db)
    summary["message"] = "Cart cleared."
    return jsonify(summary)


# ---------------------------------------------------------------------------
# Orders & Tracking REST API
# ---------------------------------------------------------------------------
@app.route("/api/orders", methods=["POST"])
@login_required_api
def api_place_order():
    db = get_db()
    data = request.get_json(silent=True) or {}

    # Accept optional explicit items list, otherwise read server-side cart
    requested_items = data.get("items")
    if requested_items is not None:
        if not isinstance(requested_items, list) or len(requested_items) == 0:
            return jsonify({"error": "Your order must contain at least one item."}), 400
        # Normalize into {food_id: qty}
        item_map = {}
        for entry in requested_items:
            try:
                fid = int(entry.get("food_id"))
                qty = int(entry.get("quantity", 1))
            except (TypeError, ValueError, AttributeError):
                return jsonify({"error": "Invalid item format in order request."}), 400
            if qty < 1 or qty > 20:
                return jsonify({"error": "Item quantity must be between 1 and 20."}), 400
            item_map[fid] = item_map.get(fid, 0) + qty
    else:
        raw_cart = session.get("cart", {})
        if not raw_cart:
            return jsonify({"error": "Your cart is empty. Add items before placing an order."}), 400
        item_map = {}
        for fid_str, qty in raw_cart.items():
            try:
                fid = int(fid_str)
                q = int(qty)
                if q > 0:
                    item_map[fid] = q
            except (TypeError, ValueError):
                continue

    if not item_map:
        return jsonify({"error": "Your cart is empty. Add items before placing an order."}), 400

    # Strictly verify availability & compute all prices/totals from SQLite
    validated_lines = []
    total_amount = 0.0
    for fid, qty in item_map.items():
        if qty < 1 or qty > 20:
            return jsonify({"error": "Item quantity must be between 1 and 20."}), 400
        food = db.execute(
            "SELECT food_id, food_name, price, availability FROM Food_Items WHERE food_id = ?",
            (fid,),
        ).fetchone()
        if not food:
            return jsonify({"error": f"Food item #{fid} is no longer available."}), 404
        if food["availability"] != 1:
            return (
                jsonify(
                    {
                        "error": f"'{food['food_name']}' is currently out of stock. Please remove it from your cart before ordering."
                    }
                ),
                400,
            )
        unit_price = round(float(food["price"]), 2)
        subtotal = round(unit_price * qty, 2)
        total_amount = round(total_amount + subtotal, 2)
        validated_lines.append(
            {
                "food_id": food["food_id"],
                "food_name": food["food_name"],
                "unit_price": unit_price,
                "quantity": qty,
                "subtotal": subtotal,
            }
        )

    order_id = generate_unique_order_id(db)
    order_date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    user_id = session["user_id"]

    try:
        db.execute(
            """
            INSERT INTO Orders (order_id, user_id, total_amount, order_status, order_date)
            VALUES (?, ?, ?, 'Order Placed', ?)
            """,
            (order_id, user_id, total_amount, order_date),
        )
        for line in validated_lines:
            db.execute(
                """
                INSERT INTO Order_Items (order_id, food_id, food_name, unit_price, quantity, subtotal)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    order_id,
                    line["food_id"],
                    line["food_name"],
                    line["unit_price"],
                    line["quantity"],
                    line["subtotal"],
                ),
            )
        db.commit()
    except Exception:
        db.rollback()
        return jsonify({"error": "Could not place order due to a database error. Please try again."}), 500

    # Clear cart after successful order
    session["cart"] = {}
    session.modified = True

    order_row = db.execute(
        """
        SELECT o.*, u.name AS customer_name, u.student_id, u.email AS customer_email
        FROM Orders o
        JOIN Users u ON o.user_id = u.user_id
        WHERE o.order_id = ?
        """,
        (order_id,),
    ).fetchone()

    return (
        jsonify(
            {
                "message": f"Order {order_id} placed successfully!",
                "order": serialize_order_with_items(db, order_row),
            }
        ),
        201,
    )


@app.route("/api/orders", methods=["GET"])
@login_required_api
def api_get_user_orders():
    db = get_db()
    rows = db.execute(
        """
        SELECT o.*, u.name AS customer_name, u.student_id, u.email AS customer_email
        FROM Orders o
        JOIN Users u ON o.user_id = u.user_id
        WHERE o.user_id = ?
        ORDER BY o.order_date DESC, o.rowid DESC
        """,
        (session["user_id"],),
    ).fetchall()
    orders = [serialize_order_with_items(db, row) for row in rows]
    return jsonify({"orders": orders, "count": len(orders)})


@app.route("/api/orders/<order_id>", methods=["GET"])
@login_required_api
def api_track_order(order_id):
    db = get_db()
    order_row = db.execute(
        """
        SELECT o.*, u.name AS customer_name, u.student_id, u.email AS customer_email
        FROM Orders o
        JOIN Users u ON o.user_id = u.user_id
        WHERE o.order_id = ?
        """,
        (order_id.strip(),),
    ).fetchone()
    if not order_row:
        return jsonify({"error": "Order not found."}), 404

    if order_row["user_id"] != session["user_id"] and session.get("role") != "admin":
        return jsonify({"error": "Forbidden: You cannot access another student's order."}), 403

    return jsonify({"order": serialize_order_with_items(db, order_row)})


@app.route("/api/orders/<order_id>/cancel", methods=["POST"])
@login_required_api
def api_cancel_own_order(order_id):
    db = get_db()
    order_row = db.execute(
        "SELECT * FROM Orders WHERE order_id = ?", (order_id.strip(),)
    ).fetchone()
    if not order_row:
        return jsonify({"error": "Order not found."}), 404

    if order_row["user_id"] != session["user_id"] and session.get("role") != "admin":
        return jsonify({"error": "Forbidden: You cannot modify another student's order."}), 403

    if order_row["order_status"] != "Order Placed":
        return (
            jsonify(
                {
                    "error": f"Cannot cancel order because it is already '{order_row['order_status']}'."
                }
            ),
            400,
        )

    db.execute(
        "UPDATE Orders SET order_status = 'Cancelled' WHERE order_id = ?",
        (order_row["order_id"],),
    )
    db.commit()
    return jsonify({"message": f"Order {order_row['order_id']} has been cancelled."})


# ---------------------------------------------------------------------------
# Admin Dashboard REST API
# ---------------------------------------------------------------------------
@app.route("/api/admin/stats", methods=["GET"])
@admin_required_api
def api_admin_stats():
    db = get_db()
    today_str = datetime.now().strftime("%Y-%m-%d")

    total_orders = db.execute("SELECT COUNT(*) FROM Orders").fetchone()[0]
    total_students = db.execute(
        "SELECT COUNT(*) FROM Users WHERE role = 'student'"
    ).fetchone()[0]
    daily_sales_row = db.execute(
        """
        SELECT COALESCE(SUM(total_amount), 0) AS total
        FROM Orders
        WHERE substr(order_date, 1, 10) = ? AND order_status != 'Cancelled'
        """,
        (today_str,),
    ).fetchone()
    daily_sales = round(float(daily_sales_row["total"]), 2)

    active_orders = db.execute(
        """
        SELECT COUNT(*) FROM Orders
        WHERE order_status IN ('Order Placed', 'Preparing', 'Ready for Pickup')
        """
    ).fetchone()[0]

    total_menu_items = db.execute("SELECT COUNT(*) FROM Food_Items").fetchone()[0]
    available_items = db.execute(
        "SELECT COUNT(*) FROM Food_Items WHERE availability = 1"
    ).fetchone()[0]

    return jsonify(
        {
            "total_orders": total_orders,
            "total_students": total_students,
            "daily_sales": daily_sales,
            "active_orders": active_orders,
            "total_menu_items": total_menu_items,
            "available_items": available_items,
        }
    )


@app.route("/api/admin/orders", methods=["GET"])
@admin_required_api
def api_admin_orders():
    status_filter = (request.args.get("status") or "").strip()
    search = (request.args.get("search") or "").strip()

    query = """
        SELECT o.*, u.name AS customer_name, u.student_id, u.email AS customer_email
        FROM Orders o
        JOIN Users u ON o.user_id = u.user_id
        WHERE 1=1
    """
    params = []

    if status_filter and status_filter.lower() != "all":
        query += " AND o.order_status = ?"
        params.append(status_filter)

    if search:
        query += " AND (LOWER(o.order_id) LIKE LOWER(?) OR LOWER(u.name) LIKE LOWER(?) OR LOWER(u.student_id) LIKE LOWER(?))"
        like_term = f"%{search}%"
        params.extend([like_term, like_term, like_term])

    query += " ORDER BY o.order_date DESC, o.rowid DESC"

    db = get_db()
    rows = db.execute(query, params).fetchall()
    orders = [serialize_order_with_items(db, row) for row in rows]
    return jsonify({"orders": orders, "count": len(orders)})


@app.route("/api/admin/orders/<order_id>/status", methods=["PUT"])
@admin_required_api
def api_admin_update_order_status(order_id):
    data = request.get_json(silent=True) or {}
    new_status = (data.get("order_status") or "").strip()

    if new_status not in VALID_ORDER_STATUSES:
        return (
            jsonify(
                {
                    "error": f"Invalid status. Choose one of: {', '.join(VALID_ORDER_STATUSES)}."
                }
            ),
            400,
        )

    db = get_db()
    existing = db.execute(
        "SELECT order_id FROM Orders WHERE order_id = ?", (order_id.strip(),)
    ).fetchone()
    if not existing:
        return jsonify({"error": "Order not found."}), 404

    db.execute(
        "UPDATE Orders SET order_status = ? WHERE order_id = ?",
        (new_status, existing["order_id"]),
    )
    db.commit()

    updated = db.execute(
        """
        SELECT o.*, u.name AS customer_name, u.student_id, u.email AS customer_email
        FROM Orders o
        JOIN Users u ON o.user_id = u.user_id
        WHERE o.order_id = ?
        """,
        (existing["order_id"],),
    ).fetchone()

    return jsonify(
        {
            "message": f"Order {existing['order_id']} updated to '{new_status}'.",
            "order": serialize_order_with_items(db, updated),
        }
    )


# ---------------------------------------------------------------------------
# Error Handlers
# ---------------------------------------------------------------------------
@app.errorhandler(404)
def not_found_error(err):
    if request.path.startswith("/api/"):
        return jsonify({"error": "Requested API endpoint was not found."}), 404
    return render_template("index.html", popular_foods=[]), 404


@app.errorhandler(500)
def internal_error(err):
    if request.path.startswith("/api/"):
        return jsonify({"error": "An internal server error occurred."}), 500
    return "Internal Server Error", 500


# Initialize DB on startup so `database.db` always exists
init_db()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
