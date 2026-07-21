import sqlite3

def fix_database():
    database_name = 'quiz.db'
    
    # 1. Connect to your database file
    conn = sqlite3.connect(database_name)
    cursor = conn.cursor()
    
    # 2. Find all tables in your database to see where the column should go
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
    tables = [row[0] for row in cursor.fetchall() if not row[0].startswith('sqlite_')]
    
    print(f"Found tables: {tables}")
    
    # 3. Add the 'topic' column to the tables that need it
    # We will try adding it to common tables like 'quiz', 'questions', or 'results'
    for table in tables:
        try:
            print(f"Attempting to add 'topic' column to table: {table}...")
            cursor.execute(f"ALTER TABLE {table} ADD COLUMN topic TEXT;")
            conn.commit()
            print(f"-> Success! 'topic' added to {table}.")
        except sqlite3.OperationalError as e:
            # If the column already exists or table cannot be modified, it skips safely
            if "duplicate column name" in str(e).lower():
                print(f"-> Note: Column already exists in {table}.")
            else:
                print(f"-> Skipped {table}: {e}")
                
    conn.close()
    print("\nDatabase update attempt finished!")

if __name__ == '__main__':
    fix_database()