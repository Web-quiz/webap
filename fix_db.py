import sqlite3

def update_database():
    conn = sqlite3.connect('quiz.db')
    cursor = conn.cursor()
    try:
        cursor.execute("ALTER TABLE questions ADD COLUMN subject TEXT NOT NULL DEFAULT 'General';")
        conn.commit()
        print("Successfully added 'subject' column to 'questions' table.")
    except sqlite3.OperationalError as e:
        print(f"Notice: {e}")
    conn.close()

if __name__ == '__main__':
    update_database()