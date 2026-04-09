import sqlite3

conn = sqlite3.connect('database.db')
conn.row_factory = sqlite3.Row

print("=== USERS TABLE ===")
users = conn.execute('SELECT id, username, email, role FROM users').fetchall()
for user in users:
    print(f'ID: {user["id"]}, Username: {user["username"]}, Email: {user["email"]}, Role: {user["role"]}')

print("\n=== EMAIL OTPS TABLE (Recent) ===")
otps = conn.execute('SELECT id, email, otp, purpose, expires_at, used FROM email_otps ORDER BY id DESC LIMIT 5').fetchall()
for otp in otps:
    print(f'ID: {otp["id"]}, Email: {otp["email"]}, OTP: {otp["otp"]}, Purpose: {otp["purpose"]}, Expires: {otp["expires_at"]}, Used: {otp["used"]}')

conn.close()
