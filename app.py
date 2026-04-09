from functools import wraps
from flask import Flask, render_template, request, redirect, flash, session, send_file
from flask_mail import Mail, Message
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
import csv
import io
from datetime import datetime, timedelta
import secrets

app = Flask(__name__)
app.secret_key = "supersecretkey"
DATABASE = "database.db"

# Flask-Mail configuration - Development mode (prints OTPs to console)
app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = None  # Disabled for development
app.config['MAIL_PASSWORD'] = None  # Disabled for development
mail = None  # Disable mail sending for development

# -------------------- DB CONNECTION --------------------
def get_db_connection():
    conn = sqlite3.connect(DATABASE, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

# -------------------- INIT DB --------------------
def init_db():
    conn = get_db_connection()

    conn.execute("""
    CREATE TABLE IF NOT EXISTS categories (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL
    )""")

    conn.execute("""
    CREATE TABLE IF NOT EXISTS subcategories (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        category_id INTEGER,
        FOREIGN KEY (category_id) REFERENCES categories(id)
    )""")

    conn.execute("""
    CREATE TABLE IF NOT EXISTS brands (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL
    )""")

    conn.execute("""
    CREATE TABLE IF NOT EXISTS items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        price INTEGER NOT NULL,
        quantity INTEGER NOT NULL,
        batch_no TEXT,
        expiry_date TEXT,
        low_stock_threshold INTEGER DEFAULT 10,
        category_id INTEGER,
        subcategory_id INTEGER,
        brand_id INTEGER,
        FOREIGN KEY (category_id) REFERENCES categories(id),
        FOREIGN KEY (subcategory_id) REFERENCES subcategories(id),
        FOREIGN KEY (brand_id) REFERENCES brands(id)
    )""")

    conn.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        email TEXT UNIQUE,
        email_verified BOOLEAN DEFAULT FALSE,
        role TEXT NOT NULL,
        branch_id INTEGER,
        FOREIGN KEY (branch_id) REFERENCES branches(id)
    )""")

    conn.execute("""
    CREATE TABLE IF NOT EXISTS email_otps (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email TEXT NOT NULL,
        otp TEXT NOT NULL,
        purpose TEXT NOT NULL,
        expires_at DATETIME NOT NULL,
        used BOOLEAN DEFAULT FALSE
    )""")

    conn.execute("""
    CREATE TABLE IF NOT EXISTS password_reset_tokens (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        token TEXT UNIQUE NOT NULL,
        expires_at DATETIME NOT NULL,
        FOREIGN KEY (user_id) REFERENCES users(id)
    )""")

    conn.execute("""
    CREATE TABLE IF NOT EXISTS branches (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        address TEXT,
        phone TEXT,
        email TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )""")

    conn.execute("""
    CREATE TABLE IF NOT EXISTS store_profile (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        address TEXT,
        phone TEXT,
        email TEXT,
        website TEXT,
        logo_url TEXT,
        description TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )""")

    conn.execute("""
    CREATE TABLE IF NOT EXISTS notifications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        title TEXT NOT NULL,
        message TEXT NOT NULL,
        type TEXT DEFAULT 'info',
        read BOOLEAN DEFAULT FALSE,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id)
    )""")

    conn.commit()
    conn.close()

# -------------------- MIGRATE DB --------------------
def migrate_db():
    conn = get_db_connection()

    # Check if email column exists in users table
    cursor = conn.execute("PRAGMA table_info(users)")
    columns = [column[1] for column in cursor.fetchall()]

    if 'email' not in columns:
        print("Adding email column to users table...")
        conn.execute("ALTER TABLE users ADD COLUMN email TEXT")
        conn.commit()

    if 'email_verified' not in columns:
        print("Adding email_verified column to users table...")
        conn.execute("ALTER TABLE users ADD COLUMN email_verified BOOLEAN DEFAULT FALSE")
        conn.commit()

    # Check if email_otps table exists
    cursor = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='email_otps'")
    if not cursor.fetchone():
        print("Creating email_otps table...")
        conn.execute("""
        CREATE TABLE email_otps (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL,
            otp TEXT NOT NULL,
            purpose TEXT NOT NULL,
            expires_at DATETIME NOT NULL,
            used BOOLEAN DEFAULT FALSE
        )""")
        conn.commit()

    # Check if password_reset_tokens table exists
    cursor = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='password_reset_tokens'")
    if not cursor.fetchone():
        print("Creating password_reset_tokens table...")
        conn.execute("""
        CREATE TABLE password_reset_tokens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            token TEXT UNIQUE NOT NULL,
            expires_at DATETIME NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )""")
        conn.commit()

    conn.close()

init_db()
migrate_db()

# -------------------- CREATE FIRST ADMIN --------------------
def create_first_admin():
    conn = get_db_connection()
    count = conn.execute("SELECT COUNT(*) c FROM users").fetchone()["c"]
    if count == 0:
        conn.execute(
            "INSERT INTO users (username,password,email,email_verified,role) VALUES (?,?,?,?,?)",
            ("admin", generate_password_hash("admin123"), "admin@example.com", True, "admin")
        )
        conn.commit()
        print("Admin created -> email: admin@example.com, password: admin123")
    conn.close()

create_first_admin()

# -------------------- AUTH DECORATORS --------------------
def login_required(f):
    @wraps(f)
    def wrap(*args, **kwargs):
        if "user_id" not in session:
            return redirect("/login")
        return f(*args, **kwargs)
    return wrap

def admin_required(f):
    @wraps(f)
    def wrap(*args, **kwargs):
        if session.get("role") != "admin":
            flash("Admin access required", "danger")
            return redirect("/")
        return f(*args, **kwargs)
    return wrap

# -------------------- DASHBOARD --------------------
@app.route("/")
@login_required
def index():
    conn = get_db_connection()

    # Get filter parameters
    category_filter = request.args.get('category', '')
    brand_filter = request.args.get('brand', '')
    min_price = request.args.get('min_price', '')
    max_price = request.args.get('max_price', '')
    min_stock = request.args.get('min_stock', '')
    max_stock = request.args.get('max_stock', '')
    expiry_filter = request.args.get('expiry', '')

    # Build query with filters
    query = """
        SELECT items.*,
        categories.name category,
        subcategories.name subcategory,
        brands.name brand,
        CASE WHEN quantity <= low_stock_threshold THEN 1 ELSE 0 END low_stock,
        CASE WHEN expiry_date IS NOT NULL
             AND expiry_date <= date('now','+7 days') THEN 1 ELSE 0 END expiring,
        CASE WHEN expiry_date IS NOT NULL
             THEN CAST((julianday(expiry_date) - julianday('now')) AS INTEGER)
             ELSE NULL END days_until_expiry
        FROM items
        LEFT JOIN categories ON items.category_id = categories.id
        LEFT JOIN subcategories ON items.subcategory_id = subcategories.id
        LEFT JOIN brands ON items.brand_id = brands.id
        WHERE 1=1
    """
    params = []

    if category_filter:
        query += " AND categories.name = ?"
        params.append(category_filter)

    if brand_filter:
        query += " AND brands.name = ?"
        params.append(brand_filter)

    if min_price:
        query += " AND items.price >= ?"
        params.append(float(min_price))

    if max_price:
        query += " AND items.price <= ?"
        params.append(float(max_price))

    if min_stock:
        query += " AND items.quantity >= ?"
        params.append(int(min_stock))

    if max_stock:
        query += " AND items.quantity <= ?"
        params.append(int(max_stock))

    if expiry_filter == 'expired':
        query += " AND expiry_date < date('now')"
    elif expiry_filter == 'expiring_soon':
        query += " AND expiry_date <= date('now','+7 days') AND expiry_date >= date('now')"
    elif expiry_filter == 'expiring_month':
        query += " AND expiry_date <= date('now','+30 days') AND expiry_date >= date('now')"

    query += " ORDER BY items.name"

    items = conn.execute(query, params).fetchall()

    # Get categories and brands for filters
    categories = conn.execute("SELECT * FROM categories ORDER BY name").fetchall()
    brands = conn.execute("SELECT * FROM brands ORDER BY name").fetchall()

    # Calculate dashboard stats
    total_items = len(items)
    low_stock = sum(1 for item in items if item['low_stock'])
    expiring_soon = sum(1 for item in items if item['expiring'])

    # Get category data for charts
    category_counts = {}
    for item in items:
        cat = item['category'] or 'Uncategorized'
        category_counts[cat] = category_counts.get(cat, 0) + 1

    category_data = {
        'labels': list(category_counts.keys()),
        'data': list(category_counts.values())
    }

    # Get unread notifications count
    unread_notifications = conn.execute(
        "SELECT COUNT(*) c FROM notifications WHERE user_id=? AND read=0",
        (session["user_id"],)
    ).fetchone()["c"]

    conn.close()
    return render_template("index.html", items=items, total_items=total_items, low_stock=low_stock, expiring_soon=expiring_soon,
                         categories=categories, brands=brands, category_filter=category_filter, brand_filter=brand_filter,
                         min_price=min_price, max_price=max_price, min_stock=min_stock, max_stock=max_stock, expiry_filter=expiry_filter,
                         category_data=category_data, unread_notifications=unread_notifications)

# -------------------- ADD ITEM --------------------
@app.route("/add", methods=["GET","POST"])
@login_required
def add():
    conn = get_db_connection()
    categories = conn.execute("SELECT * FROM categories").fetchall()
    subcategories = conn.execute("SELECT * FROM subcategories").fetchall()

    if request.method == "POST":
        data = request.form
        brand = conn.execute("SELECT id FROM brands WHERE name=?",(data["brand"],)).fetchone()
        if not brand:
            brand_id = conn.execute(
                "INSERT INTO brands (name) VALUES (?)",(data["brand"],)
            ).lastrowid
        else:
            brand_id = brand["id"]

        conn.execute("""
            INSERT INTO items 
            (name,price,quantity,batch_no,expiry_date,category_id,subcategory_id,brand_id)
            VALUES (?,?,?,?,?,?,?,?)
        """, (
            data["name"], data["price"], data["quantity"],
            data["batch_no"], data["expiry_date"],
            data["category_id"], data["subcategory_id"], brand_id
        ))
        conn.commit()
        conn.close()
        flash("Item added", "success")
        return redirect("/")

    conn.close()
    return render_template("add.html", categories=categories, subcategories=subcategories)

# -------------------- CSV EXPORT --------------------
@app.route("/export")
@login_required
def export_csv():
    conn = get_db_connection()
    items = conn.execute("SELECT * FROM items").fetchall()
    conn.close()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(items[0].keys())
    for i in items:
        writer.writerow(list(i))

    output.seek(0)
    return send_file(
        io.BytesIO(output.getvalue().encode()),
        mimetype="text/csv",
        download_name="inventory.csv",
        as_attachment=True
    )

# -------------------- EXCEL EXPORT --------------------
@app.route("/export_excel")
@login_required
def export_excel():
    from openpyxl import Workbook

    conn = get_db_connection()
    items = conn.execute("""
        SELECT items.*,
        categories.name category,
        subcategories.name subcategory,
        brands.name brand
        FROM items
        LEFT JOIN categories ON items.category_id = categories.id
        LEFT JOIN subcategories ON items.subcategory_id = subcategories.id
        LEFT JOIN brands ON items.brand_id = brands.id
    """).fetchall()
    conn.close()

    wb = Workbook()
    ws = wb.active
    ws.title = "Inventory"

    # Headers
    headers = ["ID", "Name", "Brand", "Category", "Subcategory", "Batch No", "Expiry Date", "Price", "Quantity", "Low Stock Threshold"]
    for col_num, header in enumerate(headers, 1):
        ws.cell(row=1, column=col_num, value=header)

    # Data
    for row_num, item in enumerate(items, 2):
        ws.cell(row=row_num, column=1, value=item["id"])
        ws.cell(row=row_num, column=2, value=item["name"])
        ws.cell(row=row_num, column=3, value=item["brand"])
        ws.cell(row=row_num, column=4, value=item["category"])
        ws.cell(row=row_num, column=5, value=item["subcategory"])
        ws.cell(row=row_num, column=6, value=item["batch_no"])
        ws.cell(row=row_num, column=7, value=item["expiry_date"])
        ws.cell(row=row_num, column=8, value=item["price"])
        ws.cell(row=row_num, column=9, value=item["quantity"])
        ws.cell(row=row_num, column=10, value=item["low_stock_threshold"])

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    return send_file(
        output,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        download_name="inventory.xlsx",
        as_attachment=True
    )

# -------------------- CSV IMPORT --------------------
@app.route("/import", methods=["POST"])
@login_required
@admin_required
def import_csv():
    file = request.files["file"]
    reader = csv.DictReader(io.StringIO(file.read().decode()))
    conn = get_db_connection()

    for row in reader:
        # Handle categories
        category_name = row.get("category")
        if category_name:
            category = conn.execute("SELECT id FROM categories WHERE name=?", (category_name,)).fetchone()
            if not category:
                category_id = conn.execute("INSERT INTO categories (name) VALUES (?)", (category_name,)).lastrowid
            else:
                category_id = category["id"]
        else:
            category_id = None

        # Handle subcategories
        subcategory_name = row.get("subcategory")
        subcategory_id = None
        if subcategory_name and category_id:
            subcategory = conn.execute("SELECT id FROM subcategories WHERE name=? AND category_id=?", (subcategory_name, category_id)).fetchone()
            if not subcategory:
                subcategory_id = conn.execute("INSERT INTO subcategories (name, category_id) VALUES (?, ?)", (subcategory_name, category_id)).lastrowid
            else:
                subcategory_id = subcategory["id"]

        # Handle brands
        brand_name = row.get("brand")
        if brand_name:
            brand = conn.execute("SELECT id FROM brands WHERE name=?", (brand_name,)).fetchone()
            if not brand:
                brand_id = conn.execute("INSERT INTO brands (name) VALUES (?)", (brand_name,)).lastrowid
            else:
                brand_id = brand["id"]
        else:
            brand_id = None

        conn.execute("""
        INSERT INTO items (name,price,quantity,batch_no,expiry_date,category_id,subcategory_id,brand_id)
        VALUES (?,?,?,?,?,?,?,?)
        """, (
            row["name"], row["price"], row["quantity"],
            row.get("batch_no"), row.get("expiry_date"),
            category_id, subcategory_id, brand_id
        ))

    conn.commit()
    conn.close()
    flash("CSV Imported", "success")
    return redirect("/")

# -------------------- EXCEL IMPORT --------------------
@app.route("/import_excel", methods=["POST"])
@login_required
@admin_required
def import_excel():
    from openpyxl import load_workbook

    file = request.files["file"]
    wb = load_workbook(filename=file)
    ws = wb.active

    conn = get_db_connection()

    # Skip header row
    rows = list(ws.iter_rows(values_only=True))[1:]

    for row in rows:
        name, brand_name, category_name, subcategory_name, batch_no, expiry_date, price, quantity, low_stock_threshold = row

        # Handle categories
        if category_name:
            category = conn.execute("SELECT id FROM categories WHERE name=?", (category_name,)).fetchone()
            if not category:
                category_id = conn.execute("INSERT INTO categories (name) VALUES (?)", (category_name,)).lastrowid
            else:
                category_id = category["id"]
        else:
            category_id = None

        # Handle subcategories
        subcategory_id = None
        if subcategory_name and category_id:
            subcategory = conn.execute("SELECT id FROM subcategories WHERE name=? AND category_id=?", (subcategory_name, category_id)).fetchone()
            if not subcategory:
                subcategory_id = conn.execute("INSERT INTO subcategories (name, category_id) VALUES (?, ?)", (subcategory_name, category_id)).lastrowid
            else:
                subcategory_id = subcategory["id"]

        # Handle brands
        if brand_name:
            brand = conn.execute("SELECT id FROM brands WHERE name=?", (brand_name,)).fetchone()
            if not brand:
                brand_id = conn.execute("INSERT INTO brands (name) VALUES (?)", (brand_name,)).lastrowid
            else:
                brand_id = brand["id"]
        else:
            brand_id = None

        conn.execute("""
        INSERT INTO items (name,price,quantity,batch_no,expiry_date,low_stock_threshold,category_id,subcategory_id,brand_id)
        VALUES (?,?,?,?,?,?,?,?,?)
        """, (
            name, price, quantity, batch_no, expiry_date, low_stock_threshold or 10,
            category_id, subcategory_id, brand_id
        ))

    conn.commit()
    conn.close()
    flash("Excel Imported", "success")
    return redirect("/")

# -------------------- SEND OTP --------------------
def send_otp_email(email, otp, purpose):
    if mail is None:
        # Email disabled - print OTP for development/testing
        print(f"OTP for {purpose}: {otp} (sent to {email})")
        return

    subject = f"OTP for {purpose}"
    msg = Message(subject, recipients=[email])
    msg.body = f"Your OTP for {purpose} is: {otp}\n\nThis OTP will expire in 10 minutes."
    mail.send(msg)

# -------------------- GENERATE OTP --------------------
def generate_otp():
    import random
    return ''.join([str(random.randint(0, 9)) for _ in range(6)])

# -------------------- LOGIN --------------------
@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email")
        otp = request.form.get("otp")

        if not email:
            flash("Email is required", "danger")
            return render_template("login.html")

        conn = get_db_connection()

        if not otp:
            # Step 1: Send OTP
            user = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
            if not user:
                conn.close()
                flash("Email not registered", "danger")
                return render_template("login.html")

            # Generate and store OTP
            otp_code = generate_otp()
            expires_at = datetime.utcnow() + timedelta(minutes=10)

            conn.execute(
                "INSERT INTO email_otps (email, otp, purpose, expires_at) VALUES (?, ?, ?, ?)",
                (email, otp_code, "login", expires_at)
            )
            conn.commit()
            conn.close()

            # Send OTP email
            send_otp_email(email, otp_code, "Login")

            flash("OTP sent to your email", "info")
            return render_template("login.html", email=email, show_otp=True)

        else:
            # Step 2: Verify OTP
            print(f"DEBUG: Verifying OTP for email: {email}, OTP: {otp}")

            # Check if user exists
            user_check = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
            print(f"DEBUG: User found: {user_check is not None}")

            # Check OTP records
            all_otps = conn.execute(
                "SELECT * FROM email_otps WHERE email=? AND purpose=? ORDER BY id DESC LIMIT 5",
                (email, "login")
            ).fetchall()
            print(f"DEBUG: Recent OTPs for {email}:")
            for otp_rec in all_otps:
                print(f"  ID: {otp_rec['id']}, OTP: {otp_rec['otp']}, Used: {otp_rec['used']}, Expires: {otp_rec['expires_at']}")

            otp_record = conn.execute(
                "SELECT * FROM email_otps WHERE email=? AND otp=? AND purpose=? AND expires_at > ? AND used=?",
                (email, otp, "login", datetime.utcnow(), False)
            ).fetchone()

            print(f"DEBUG: OTP record found: {otp_record is not None}")
            if otp_record:
                print(f"DEBUG: Found OTP ID: {otp_record['id']}, Used: {otp_record['used']}")

            if not otp_record:
                conn.close()
                print("DEBUG: OTP verification failed - invalid or expired")
                flash("Invalid or expired OTP", "danger")
                return render_template("login.html", email=email, show_otp=True)

            # Mark OTP as used
            print(f"DEBUG: Marking OTP {otp_record['id']} as used")
            conn.execute("UPDATE email_otps SET used=? WHERE id=?", (True, otp_record["id"]))

            # Get user and login
            print(f"DEBUG: Looking up user with email: {email}")
            user = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
            print(f"DEBUG: User lookup result: {user is not None}")
            if user:
                print(f"DEBUG: User found - ID: {user['id']}, Role: {user['role']}")

            conn.commit()
            conn.close()

            if user:
                print(f"DEBUG: Setting session - user_id: {user['id']}, role: {user['role']}")
                session["user_id"] = user["id"]
                session["role"] = user["role"]
                print(f"DEBUG: Session set, redirecting to dashboard")
                flash("Login successful", "success")
                return redirect("/")
            else:
                print("DEBUG: User not found after OTP verification!")
                flash("User account not found", "danger")
                return render_template("login.html")

    return render_template("login.html")

# -------------------- LOGOUT --------------------
@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")

# -------------------- REGISTER --------------------
@app.route("/register", methods=["GET","POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username")
        email = request.form.get("email")
        password = request.form.get("password")
        confirm_password = request.form.get("confirm_password")
        role = request.form.get("role")
        otp = request.form.get("otp")

        if not otp:
            # Step 1: Send OTP - require all registration fields
            if not all([username, email, password, confirm_password, role]):
                flash("All fields are required", "danger")
                return render_template("register.html")

            if password != confirm_password:
                flash("Passwords do not match", "danger")
                return render_template("register.html")
        else:
            # Step 2: Verify OTP - require username, email, password, otp
            if not all([username, email, password, otp]):
                flash("All fields are required", "danger")
                return render_template("register.html")

        conn = get_db_connection()

        # Check if username or email already exists
        existing_user = conn.execute(
            "SELECT * FROM users WHERE username=? OR email=?",
            (username, email)
        ).fetchone()

        if existing_user:
            conn.close()
            flash("Username or email already exists", "danger")
            return render_template("register.html")

        if not otp:
            # Step 1: Send OTP
            otp_code = generate_otp()
            expires_at = datetime.utcnow() + timedelta(minutes=10)

            conn.execute(
                "INSERT INTO email_otps (email, otp, purpose, expires_at) VALUES (?, ?, ?, ?)",
                (email, otp_code, "register", expires_at)
            )
            conn.commit()
            conn.close()

            # Send OTP email
            send_otp_email(email, otp_code, "Registration")

            flash("OTP sent to your email", "info")
            return render_template("register.html", username=username, email=email, password=password, role=role, show_otp=True)

        else:
            # Step 2: Verify OTP and create account
            otp_record = conn.execute(
                "SELECT * FROM email_otps WHERE email=? AND otp=? AND purpose=? AND expires_at > ? AND used=?",
                (email, otp, "register", datetime.utcnow(), False)
            ).fetchone()

            if not otp_record:
                conn.close()
                flash("Invalid or expired OTP", "danger")
                return render_template("register.html", username=username, email=email, password=password, role=role, show_otp=True)

            # Mark OTP as used and create user
            conn.execute("UPDATE email_otps SET used=? WHERE id=?", (True, otp_record["id"]))

            hashed_password = generate_password_hash(password)
            conn.execute(
                "INSERT INTO users (username, password, email, email_verified, role) VALUES (?, ?, ?, ?, ?)",
                (username, hashed_password, email, True, role)
            )
            conn.commit()
            conn.close()

            flash("Registration successful! Please login.", "success")
            return redirect("/login")

    return render_template("register.html")

# -------------------- FORGOT PASSWORD --------------------
@app.route("/forgot_password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        email = request.form.get("email")
        otp = request.form.get("otp")

        if not email:
            flash("Email is required", "danger")
            return render_template("forgot_password.html")

        conn = get_db_connection()
        user = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()

        if not user:
            conn.close()
            flash("Email not found", "danger")
            return render_template("forgot_password.html")

        if not otp:
            # Step 1: Send OTP
            otp_code = generate_otp()
            expires_at = datetime.utcnow() + timedelta(minutes=10)

            conn.execute(
                "INSERT INTO email_otps (email, otp, purpose, expires_at) VALUES (?, ?, ?, ?)",
                (email, otp_code, "password_reset", expires_at)
            )
            conn.commit()
            conn.close()

            # Send OTP email
            send_otp_email(email, otp_code, "Password Reset")

            flash("OTP sent to your email", "info")
            return render_template("forgot_password.html", email=email, show_otp=True)

        else:
            # Step 2: Verify OTP
            otp_record = conn.execute(
                "SELECT * FROM email_otps WHERE email=? AND otp=? AND purpose=? AND expires_at > ? AND used=?",
                (email, otp, "password_reset", datetime.utcnow(), False)
            ).fetchone()

            if not otp_record:
                conn.close()
                flash("Invalid or expired OTP", "danger")
                return render_template("forgot_password.html", email=email, show_otp=True)

            # Mark OTP as used
            conn.execute("UPDATE email_otps SET used=? WHERE id=?", (True, otp_record["id"]))
            conn.commit()
            conn.close()

            # Create reset token
            reset_token = secrets.token_urlsafe(32)
            expires_at = datetime.utcnow() + timedelta(hours=1)

            conn = get_db_connection()
            conn.execute(
                "INSERT INTO password_reset_tokens (user_id, token, expires_at) VALUES (?, ?, ?)",
                (user["id"], reset_token, expires_at)
            )
            conn.commit()
            conn.close()

            return redirect(f"/reset_password/{reset_token}")

    return render_template("forgot_password.html")

# -------------------- RESET PASSWORD --------------------
@app.route("/reset_password/<token>", methods=["GET", "POST"])
def reset_password(token):
    conn = get_db_connection()
    reset_token = conn.execute(
        "SELECT * FROM password_reset_tokens WHERE token=? AND expires_at > ?",
        (token, datetime.utcnow())
    ).fetchone()
    conn.close()

    if not reset_token:
        flash("Invalid or expired token", "danger")
        return redirect("/login")

    if request.method == "POST":
        password = request.form["password"]
        confirm_password = request.form["confirm_password"]

        if password != confirm_password:
            flash("Passwords do not match", "danger")
            return render_template("reset_password.html", token=token)

        hashed_password = generate_password_hash(password)
        conn = get_db_connection()
        conn.execute("UPDATE users SET password=? WHERE id=?", (hashed_password, reset_token["user_id"]))
        conn.execute("DELETE FROM password_reset_tokens WHERE user_id=?", (reset_token["user_id"],))
        conn.commit()
        conn.close()

        flash("Password reset successfully", "success")
        return redirect("/login")

    return render_template("reset_password.html", token=token)

# -------------------- CATEGORIES --------------------
@app.route("/categories", methods=["GET", "POST"])
@login_required
def categories():
    conn = get_db_connection()
    if request.method == "POST":
        name = request.form["name"]
        conn.execute("INSERT INTO categories (name) VALUES (?)", (name,))
        conn.commit()
        flash("Category added", "success")
        return redirect("/categories")
    categories = conn.execute("SELECT * FROM categories ORDER BY name").fetchall()
    conn.close()
    return render_template("categories.html", categories=categories)

# -------------------- SUBCATEGORIES --------------------
@app.route("/subcategories", methods=["GET", "POST"])
@login_required
def subcategories():
    conn = get_db_connection()
    if request.method == "POST":
        name = request.form["name"]
        category_id = request.form["category_id"]
        conn.execute("INSERT INTO subcategories (name, category_id) VALUES (?, ?)", (name, category_id))
        conn.commit()
        flash("Subcategory added", "success")
        return redirect("/subcategories")
    categories = conn.execute("SELECT * FROM categories ORDER BY name").fetchall()
    subcategories = conn.execute("""
        SELECT subcategories.*, categories.name as category_name
        FROM subcategories
        JOIN categories ON subcategories.category_id = categories.id
        ORDER BY categories.name, subcategories.name
    """).fetchall()
    conn.close()
    return render_template("subcategories.html", categories=categories, subcategories=subcategories)

# -------------------- UPDATE ITEM --------------------
@app.route("/update/<int:item_id>", methods=["GET", "POST"])
@login_required
def update(item_id):
    conn = get_db_connection()
    if request.method == "POST":
        data = request.form
        brand = conn.execute("SELECT id FROM brands WHERE name=?", (data["brand"],)).fetchone()
        if not brand:
            brand_id = conn.execute("INSERT INTO brands (name) VALUES (?)", (data["brand"],)).lastrowid
        else:
            brand_id = brand["id"]
        conn.execute("""
            UPDATE items SET
            name=?, price=?, quantity=?, batch_no=?, expiry_date=?, category_id=?, subcategory_id=?, brand_id=?
            WHERE id=?
        """, (
            data["name"], data["price"], data["quantity"],
            data["batch_no"], data["expiry_date"],
            data["category_id"], data["subcategory_id"], brand_id,
            item_id
        ))
        conn.commit()
        conn.close()
        flash("Item updated", "success")
        return redirect("/")
    item = conn.execute("""
        SELECT items.*, categories.name as category, subcategories.name as subcategory, brands.name as brand
        FROM items
        LEFT JOIN categories ON items.category_id = categories.id
        LEFT JOIN subcategories ON items.subcategory_id = subcategories.id
        LEFT JOIN brands ON items.brand_id = brands.id
        WHERE items.id=?
    """, (item_id,)).fetchone()
    if not item:
        conn.close()
        flash("Item not found", "danger")
        return redirect("/")
    categories = conn.execute("SELECT * FROM categories").fetchall()
    subcategories = conn.execute("SELECT * FROM subcategories").fetchall()
    brands = conn.execute("SELECT * FROM brands").fetchall()
    conn.close()
    return render_template("update.html", item=item, categories=categories, subcategories=subcategories, brands=brands)

# -------------------- DELETE ITEM --------------------
@app.route("/delete/<int:item_id>")
@login_required
def delete(item_id):
    conn = get_db_connection()
    conn.execute("DELETE FROM items WHERE id=?", (item_id,))
    conn.commit()
    conn.close()
    flash("Item deleted", "success")
    return redirect("/")

# -------------------- DELETE CATEGORY --------------------
@app.route("/delete-category/<int:category_id>")
@login_required
@admin_required
def delete_category(category_id):
    conn = get_db_connection()
    sub_count = conn.execute("SELECT COUNT(*) c FROM subcategories WHERE category_id=?", (category_id,)).fetchone()["c"]
    item_count = conn.execute("SELECT COUNT(*) c FROM items WHERE category_id=?", (category_id,)).fetchone()["c"]
    if sub_count > 0 or item_count > 0:
        conn.close()
        flash("Cannot delete category with existing subcategories or items", "danger")
        return redirect("/categories")
    conn.execute("DELETE FROM categories WHERE id=?", (category_id,))
    conn.commit()
    conn.close()
    flash("Category deleted", "success")
    return redirect("/categories")

# -------------------- DELETE SUBCATEGORY --------------------
@app.route("/delete-subcategory/<int:subcategory_id>")
@login_required
@admin_required
def delete_subcategory(subcategory_id):
    conn = get_db_connection()
    item_count = conn.execute("SELECT COUNT(*) c FROM items WHERE subcategory_id=?", (subcategory_id,)).fetchone()["c"]
    if item_count > 0:
        conn.close()
        flash("Cannot delete subcategory with existing items", "danger")
        return redirect("/subcategories")
    conn.execute("DELETE FROM subcategories WHERE id=?", (subcategory_id,))
    conn.commit()
    conn.close()
    flash("Subcategory deleted", "success")
    return redirect("/subcategories")

# -------------------- DARK MODE TOGGLE --------------------
@app.route("/toggle_dark_mode")
@login_required
def toggle_dark_mode():
    if session.get("dark_mode"):
        session["dark_mode"] = False
    else:
        session["dark_mode"] = True
    return {"success": True}, 200

# -------------------- BULK OPERATIONS --------------------
@app.route("/bulk_delete", methods=["POST"])
@login_required
def bulk_delete():
    item_ids = request.form.getlist("item_ids")
    if not item_ids:
        flash("No items selected", "warning")
        return redirect("/")

    conn = get_db_connection()
    for item_id in item_ids:
        conn.execute("DELETE FROM items WHERE id=?", (item_id,))
    conn.commit()
    conn.close()

    flash(f"Deleted {len(item_ids)} items", "success")
    return redirect("/")

@app.route("/bulk_update", methods=["POST"])
@login_required
def bulk_update():
    item_ids = request.form.getlist("item_ids")
    action = request.form.get("bulk_action")
    value = request.form.get("bulk_value")

    if not item_ids or not action:
        flash("No items selected or action specified", "warning")
        return redirect("/")

    conn = get_db_connection()
    if action == "category":
        category_id = value
        for item_id in item_ids:
            conn.execute("UPDATE items SET category_id=? WHERE id=?", (category_id, item_id))
    elif action == "low_stock_threshold":
        threshold = int(value)
        for item_id in item_ids:
            conn.execute("UPDATE items SET low_stock_threshold=? WHERE id=?", (threshold, item_id))

    conn.commit()
    conn.close()

    flash(f"Updated {len(item_ids)} items", "success")
    return redirect("/")

# -------------------- NOTIFICATIONS --------------------
@app.route("/notifications")
@login_required
def notifications():
    conn = get_db_connection()
    user_id = session["user_id"]
    notifications = conn.execute(
        "SELECT * FROM notifications WHERE user_id=? ORDER BY created_at DESC",
        (user_id,)
    ).fetchall()

    # Mark all as read
    conn.execute("UPDATE notifications SET read=1 WHERE user_id=? AND read=0", (user_id,))
    conn.commit()
    conn.close()

    return render_template("notifications.html", notifications=notifications)

@app.route("/create_notification", methods=["POST"])
@login_required
@admin_required
def create_notification():
    title = request.form["title"]
    message = request.form["message"]
    notification_type = request.form.get("type", "info")

    conn = get_db_connection()
    users = conn.execute("SELECT id FROM users").fetchall()

    for user in users:
        conn.execute(
            "INSERT INTO notifications (user_id, title, message, type) VALUES (?, ?, ?, ?)",
            (user["id"], title, message, notification_type)
        )

    conn.commit()
    conn.close()

    flash("Notification sent to all users", "success")
    return redirect("/profile")

# -------------------- BRANCHES --------------------
@app.route("/branches", methods=["GET", "POST"])
@login_required
@admin_required
def branches():
    conn = get_db_connection()
    if request.method == "POST":
        name = request.form["name"]
        address = request.form.get("address")
        phone = request.form.get("phone")
        email = request.form.get("email")

        conn.execute("""
            INSERT INTO branches (name, address, phone, email)
            VALUES (?, ?, ?, ?)
        """, (name, address, phone, email))
        conn.commit()
        flash("Branch added", "success")
        return redirect("/branches")

    branches = conn.execute("SELECT * FROM branches ORDER BY name").fetchall()
    conn.close()
    return render_template("branches.html", branches=branches)

@app.route("/update_branch/<int:branch_id>", methods=["GET", "POST"])
@login_required
@admin_required
def update_branch(branch_id):
    conn = get_db_connection()
    if request.method == "POST":
        name = request.form["name"]
        address = request.form.get("address")
        phone = request.form.get("phone")
        email = request.form.get("email")

        conn.execute("""
            UPDATE branches SET
            name=?, address=?, phone=?, email=?, updated_at=CURRENT_TIMESTAMP
            WHERE id=?
        """, (name, address, phone, email, branch_id))
        conn.commit()
        conn.close()
        flash("Branch updated", "success")
        return redirect("/branches")

    branch = conn.execute("SELECT * FROM branches WHERE id=?", (branch_id,)).fetchone()
    conn.close()
    if not branch:
        flash("Branch not found", "danger")
        return redirect("/branches")

    return render_template("update_branch.html", branch=branch)

@app.route("/delete_branch/<int:branch_id>")
@login_required
@admin_required
def delete_branch(branch_id):
    conn = get_db_connection()
    user_count = conn.execute("SELECT COUNT(*) c FROM users WHERE branch_id=?", (branch_id,)).fetchone()["c"]
    if user_count > 0:
        conn.close()
        flash("Cannot delete branch with existing users", "danger")
        return redirect("/branches")

    conn.execute("DELETE FROM branches WHERE id=?", (branch_id,))
    conn.commit()
    conn.close()
    flash("Branch deleted", "success")
    return redirect("/branches")

# -------------------- STORE PROFILE --------------------
@app.route("/profile", methods=["GET", "POST"])
@login_required
@admin_required
def profile():
    conn = get_db_connection()

    if request.method == "POST":
        name = request.form["name"]
        address = request.form.get("address")
        phone = request.form.get("phone")
        email = request.form.get("email")
        website = request.form.get("website")
        description = request.form.get("description")

        # Check if profile exists
        existing = conn.execute("SELECT id FROM store_profile").fetchone()
        if existing:
            conn.execute("""
                UPDATE store_profile SET
                name=?, address=?, phone=?, email=?, website=?, description=?, updated_at=CURRENT_TIMESTAMP
                WHERE id=?
            """, (name, address, phone, email, website, description, existing["id"]))
        else:
            conn.execute("""
                INSERT INTO store_profile (name, address, phone, email, website, description)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (name, address, phone, email, website, description))

        conn.commit()
        flash("Store profile updated", "success")
        return redirect("/profile")

    profile = conn.execute("SELECT * FROM store_profile").fetchone()
    branches = conn.execute("SELECT * FROM branches ORDER BY name").fetchall()
    conn.close()

    return render_template("profile.html", profile=profile, branches=branches)

# -------------------- RUN --------------------
if __name__ == "__main__":
    app.run(debug=True)
