import sqlite3
import os

db_path = os.path.join('instance', 'zeytoon.db')

if not os.path.exists(db_path):
    print(f"❌ فایل دیتابیس پیدا نشد: {db_path}")
else:
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    try:
        # اضافه کردن ستون created_at
        cursor.execute("ALTER TABLE product ADD COLUMN created_at DATETIME;")
        print("✓ ستون created_at با موفقیت اضافه شد.")
    except sqlite3.OperationalError:
        print("ℹ ستون created_at از قبل وجود دارد.")

    conn.commit()
    conn.close()
    print("🎉 عملیات پایان یافت.")
