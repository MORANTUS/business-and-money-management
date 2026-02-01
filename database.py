import sqlite3

# Connexion à la base
conn = sqlite3.connect("business.db")
cursor = conn.cursor()

# ----------------- CREATION TABLES -----------------
# Table achats
cursor.execute("""
CREATE TABLE IF NOT EXISTS purchases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_email TEXT,
    product_name TEXT,
    quantity REAL,
    price REAL,
    fees REAL DEFAULT 0,
    sale_price_min REAL DEFAULT 0,
    date TEXT
)
""")

# Table ventes
cursor.execute("""
CREATE TABLE IF NOT EXISTS sales (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_email TEXT,
    product_name TEXT,
    quantity REAL,
    price REAL,
    date TEXT
)
""")

# Dépenses business
cursor.execute("""
CREATE TABLE IF NOT EXISTS business_expenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_email TEXT,
    amount REAL,
    description TEXT,
    date TEXT
)
""")



conn.commit()
