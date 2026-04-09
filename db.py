import sqlite3

DATABASE = "database.db"

# -------------------- CONNECTION --------------------
def get_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")  # enforce foreign keys
    return conn


# -------------------- INIT DATABASE --------------------
def init_db():
    conn = get_connection()

    # Categories
    conn.execute("""
        CREATE TABLE IF NOT EXISTS categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL
        )
    """)

    # Subcategories
    conn.execute("""
        CREATE TABLE IF NOT EXISTS subcategories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            category_id INTEGER,
            FOREIGN KEY (category_id) REFERENCES categories(id)
        )
    """)

    # Brands
    conn.execute("""
        CREATE TABLE IF NOT EXISTS brands (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL
        )
    """)

    # Items
    conn.execute("""
        CREATE TABLE IF NOT EXISTS items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            price INTEGER NOT NULL,
            quantity INTEGER NOT NULL,
            category_id INTEGER,
            subcategory_id INTEGER,
            brand_id INTEGER,
            expiry_date TEXT,  -- optional: YYYY-MM-DD
            low_stock_threshold INTEGER DEFAULT 10,
            FOREIGN KEY (category_id) REFERENCES categories(id),
            FOREIGN KEY (subcategory_id) REFERENCES subcategories(id),
            FOREIGN KEY (brand_id) REFERENCES brands(id)
        )
    """)

    conn.commit()
    conn.close()


# =====================================================
#                        ITEMS
# =====================================================
def get_all_items():
    conn = get_connection()
    items = conn.execute("""
        SELECT items.*,
               categories.name AS category,
               subcategories.name AS subcategory,
               brands.name AS brand
        FROM items
        LEFT JOIN categories ON items.category_id = categories.id
        LEFT JOIN subcategories ON items.subcategory_id = subcategories.id
        LEFT JOIN brands ON items.brand_id = brands.id
    """).fetchall()
    conn.close()
    return items


def get_item_by_id(item_id):
    conn = get_connection()
    item = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    conn.close()
    return item


def add_item(name, price, quantity, category_id, subcategory_id, brand_id, expiry_date=None, low_stock_threshold=10):
    conn = get_connection()
    conn.execute("""
        INSERT INTO items (name, price, quantity, category_id, subcategory_id, brand_id, expiry_date, low_stock_threshold)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (name, price, quantity, category_id, subcategory_id, brand_id, expiry_date, low_stock_threshold))
    conn.commit()
    conn.close()


def update_item(item_id, name, price, quantity, category_id, subcategory_id, brand_id, expiry_date=None, low_stock_threshold=10):
    conn = get_connection()
    conn.execute("""
        UPDATE items
        SET name = ?, price = ?, quantity = ?, category_id = ?, subcategory_id = ?, brand_id = ?, expiry_date = ?, low_stock_threshold = ?
        WHERE id = ?
    """, (name, price, quantity, category_id, subcategory_id, brand_id, expiry_date, low_stock_threshold, item_id))
    conn.commit()
    conn.close()


def delete_item(item_id):
    conn = get_connection()
    conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
    conn.commit()
    conn.close()


def search_items(query):
    conn = get_connection()
    items = conn.execute("""
        SELECT items.*,
               categories.name AS category,
               subcategories.name AS subcategory,
               brands.name AS brand
        FROM items
        LEFT JOIN categories ON items.category_id = categories.id
        LEFT JOIN subcategories ON items.subcategory_id = subcategories.id
        LEFT JOIN brands ON items.brand_id = brands.id
        WHERE items.name LIKE ? OR brands.name LIKE ?
    """, (f"%{query}%", f"%{query}%")).fetchall()
    conn.close()
    return items


# =====================================================
#                      CATEGORIES
# =====================================================
def get_categories():
    conn = get_connection()
    categories = conn.execute("SELECT * FROM categories ORDER BY name").fetchall()
    conn.close()
    return categories


def add_category(name):
    conn = get_connection()
    try:
        conn.execute("INSERT INTO categories (name) VALUES (?)", (name,))
        conn.commit()
    except sqlite3.IntegrityError:
        pass
    conn.close()


def delete_category(category_id):
    conn = get_connection()
    conn.execute("UPDATE items SET category_id = NULL WHERE category_id = ?", (category_id,))
    conn.execute("DELETE FROM categories WHERE id = ?", (category_id,))
    conn.commit()
    conn.close()


# =====================================================
#                    SUBCATEGORIES
# =====================================================
def get_subcategories():
    conn = get_connection()
    subs = conn.execute("""
        SELECT subcategories.*,
               categories.name AS category
        FROM subcategories
        LEFT JOIN categories ON subcategories.category_id = categories.id
        ORDER BY subcategories.name
    """).fetchall()
    conn.close()
    return subs


def add_subcategory(name, category_id):
    conn = get_connection()
    conn.execute("INSERT INTO subcategories (name, category_id) VALUES (?, ?)", (name, category_id))
    conn.commit()
    conn.close()


def delete_subcategory(subcategory_id):
    conn = get_connection()
    conn.execute("UPDATE items SET subcategory_id = NULL WHERE subcategory_id = ?", (subcategory_id,))
    conn.execute("DELETE FROM subcategories WHERE id = ?", (subcategory_id,))
    conn.commit()
    conn.close()


# =====================================================
#                       BRANDS
# =====================================================
def get_brands():
    conn = get_connection()
    brands = conn.execute("SELECT * FROM brands ORDER BY name").fetchall()
    conn.close()
    return brands


def add_brand(name):
    conn = get_connection()
    try:
        cur = conn.execute("INSERT INTO brands (name) VALUES (?)", (name,))
        conn.commit()
        brand_id = cur.lastrowid
    except sqlite3.IntegrityError:
        brand = get_brand_by_name(name)
        brand_id = brand["id"] if brand else None
    conn.close()
    return brand_id


def get_brand_by_name(name):
    conn = get_connection()
    brand = conn.execute("SELECT * FROM brands WHERE name = ?", (name,)).fetchone()
    conn.close()
    return brand


def delete_brand(brand_id):
    conn = get_connection()
    conn.execute("UPDATE items SET brand_id = NULL WHERE brand_id = ?", (brand_id,))
    conn.execute("DELETE FROM brands WHERE id = ?", (brand_id,))
    conn.commit()
    conn.close()
