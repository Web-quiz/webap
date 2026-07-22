import sqlite3

def reset_database():
    conn = sqlite3.connect('quiz.db')
    cursor = conn.cursor()

    # Safely clear tables if they exist
    tables = ['user_history', 'history', 'results', 'questions', 'users']
    for table in tables:
        try:
            cursor.execute(f"DELETE FROM {table};")
            print(f"Cleared table: {table}")
        except sqlite3.OperationalError:
            # Skip tables that don't exist in your current DB schema
            pass

    # Clear auto-increment sequence counters if table exists
    try:
        cursor.execute("DELETE FROM sqlite_sequence;")
    except sqlite3.OperationalError:
        pass

    # Re-create default Admin account
    try:
        cursor.execute('''
            INSERT INTO users (username, password, role) 
            VALUES (?, ?, ?)
        ''', ('admin', 'admin123', 'admin'))
        print("Default admin account created: (admin / admin123)")
    except sqlite3.OperationalError as e:
        print(f"Could not create admin account: {e}")

    conn.commit()
    conn.close()
    print("\nDatabase reset complete!")

if __name__ == '__main__':
    reset_database()