from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
import sqlite3
import pandas as pd
import random
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
# --- ADD FLASK-LIMITER IMPORTS HERE ---
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from datetime import datetime
from flask import request, jsonify, session

app = Flask(__name__)
app.secret_key = 'super_secret_quiz_key'
DATABASE = 'quiz.db'
app = Flask(__name__)
app.secret_key = 'your_secret_key'  # or os.environ.get('SECRET_KEY')

# --- ADD LIMITER INITIALIZATION HERE ---
limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=["200 per day", "50 per hour"],
    storage_uri="memory://"  # Keeps rate-limit counts in server memory
)


def get_db():
    # Make sure to use your real database file name if it's not database.db
    conn = sqlite3.connect('database.db')  
    conn.row_factory = sqlite3.Row  # Enables dict-like access for templates
    return conn

def init_db():
    with get_db() as conn:
        cursor = conn.cursor()
        
        # 1. Users Table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                role TEXT DEFAULT 'user'
            )
        ''')
        
        # 2. Questions Table with SUBJECT added
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS questions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                subject TEXT NOT NULL,
                topic TEXT NOT NULL,
                question_text TEXT NOT NULL,
                option_a TEXT NOT NULL,
                option_b TEXT NOT NULL,
                option_c TEXT NOT NULL,
                option_d TEXT NOT NULL,
                correct_option TEXT NOT NULL,
                explanation TEXT DEFAULT ''
            )
        ''')
        
        # 3. Quiz Attempts Table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS quiz_attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                topic_filter TEXT NOT NULL,
                score INTEGER NOT NULL,
                total INTEGER NOT NULL,
                percentage REAL NOT NULL,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Default Admin User
        cursor.execute("SELECT * FROM users WHERE username = 'admin'")
        if not cursor.fetchone():
            cursor.execute("INSERT INTO users (username, password, role) VALUES ('admin', 'admin123', 'admin')")
            
        conn.commit()

# Run database schema migration automatically if subject column doesn't exist
def migrate_db():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(questions);")
    columns = [col['name'] for col in cursor.fetchall()]
    if 'subject' not in columns:
        cursor.execute("ALTER TABLE questions ADD COLUMN subject TEXT NOT NULL DEFAULT 'General';")
        conn.commit()
    conn.close()

# Enforce login decorator
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'logged_in_user' not in session:
            flash("Please log in first to access the quiz.")
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# --- Authentication Routes ---

@app.route('/login', methods=['GET', 'POST'])
@limiter.limit("5 per minute")
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()
        
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE username = ? AND password = ?", (username, password))
        user = cursor.fetchone()
        conn.close()
        
        if user:
            session['user_id'] = user['id']
            session['logged_in_user'] = user['username']
            session['user_role'] = user['role']
            flash("Login successful!")
            if user['role'] == 'admin':
                return redirect(url_for('admin'))
            return redirect(url_for('home'))
        else:
            flash("Invalid credentials!")
            
    pass
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()
        
        if not username or not password:
            flash("Please fill out all fields.")
            return redirect(url_for('register'))
            
        conn = get_db()
        cursor = conn.cursor()
        try:
            cursor.execute("INSERT INTO users (username, password, role) VALUES (?, ?, 'user')", (username, password))
            conn.commit()
            conn.close()
            flash("Registration successful! Please log in.")
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            conn.close()
            flash("Username already exists!")
            
    return render_template('register.html')

@app.route('/logout')
def logout():
    session.clear()
    flash("You have been logged out.")
    return redirect(url_for('login'))

# --- USER PROFILE PAGE ---
@app.route('/user/profile')
def user_profile():
    if not session.get('logged_in_user'):
        flash("Please log in first.")
        return redirect(url_for('login')) # change 'login' to your login route name if different
    
    return render_template('user_profile.html')


# --- HANDLE USER PASSWORD UPDATE ---
@app.route('/user/update_password', methods=['POST'])
def update_user_password():
    current_user = session.get('logged_in_user')
    if not current_user:
        flash("Please log in first.")
        return redirect(url_for('login'))

    new_password = request.form.get('new_password', '').strip()
    confirm_password = request.form.get('confirm_password', '').strip()

    if not new_password or not confirm_password:
        flash("Password fields cannot be empty!")
        return redirect(url_for('user_profile'))

    if new_password != confirm_password:
        flash("Passwords do not match!")
        return redirect(url_for('user_profile'))

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET password = ? WHERE username = ?", (new_password, current_user))
    conn.commit()
    conn.close()

    flash("Password updated successfully!")
    return redirect(url_for('user_profile'))

# --- Quiz Routes ---

@app.route('/')
@login_required
def home():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT DISTINCT subject FROM questions")
    subjects = [row['subject'] for row in cursor.fetchall()]
    conn.close()
    
    return render_template('index.html', username=session['logged_in_user'], subjects=subjects)

# Endpoint to fetch topics based on selected subject dynamically
@app.route('/get_topics/<subject>')
@login_required
def get_topics(subject):
    conn = get_db()
    cursor = conn.cursor()
    if subject == 'All':
        cursor.execute("SELECT DISTINCT topic FROM questions")
    else:
        cursor.execute("SELECT DISTINCT topic FROM questions WHERE subject = ?", (subject,))
    topics = [row['topic'] for row in cursor.fetchall()]
    conn.close()
    return jsonify(topics)

@app.route('/start_quiz', methods=['POST'])
@login_required
def start_quiz():
    selected_subject = request.form.get('subject', 'All')
    selected_topics = request.form.getlist('topics')
    num_questions = int(request.form.get('num_questions', 10))
    
    conn = get_db()
    cursor = conn.cursor()
    
    query = "SELECT * FROM questions WHERE 1=1"
    params = []

    if selected_subject != 'All':
        query += " AND subject = ?"
        params.append(selected_subject)
        
    if selected_topics and 'All' not in selected_topics:
        placeholders = ','.join(['?'] * len(selected_topics))
        query += f" AND topic IN ({placeholders})"
        params.extend(selected_topics)
        
    cursor.execute(query, params)
    all_qs = [dict(row) for row in cursor.fetchall()]
    conn.close()
    
    if not all_qs:
        flash("No questions found for your selection!")
        return redirect(url_for('home'))
        
    random.shuffle(all_qs)
    quiz_qs = all_qs[:num_questions]
    
    session['selected_topics'] = f"Subject: {selected_subject} | Topics: " + (", ".join(selected_topics) if selected_topics else "All")
    session['quiz_questions'] = quiz_qs
    
    return render_template('quiz.html', username=session['logged_in_user'], questions=quiz_qs, topic=selected_subject)

@app.route('/submit_quiz', methods=['POST'])
@login_required
def submit_quiz():
    quiz_qs = session.get('quiz_questions', [])
    username = session.get('logged_in_user')
    topic_filter = session.get('selected_topics', 'All')
    
    if not quiz_qs:
        return redirect(url_for('home'))
        
    score = 0
    results = []
    
    for q in quiz_qs:
        q_id = str(q['id'])
        user_ans = request.form.get(f'question_{q_id}', '').upper()
        is_correct = (user_ans == q['correct_option'])
        
        if is_correct:
            score += 1
            
        results.append({
            'question': q['question_text'],
            'options': {
                'A': q['option_a'],
                'B': q['option_b'],
                'C': q['option_c'],
                'D': q['option_d']
            },
            'user_ans': user_ans,
            'correct_ans': q['correct_option'],
            'is_correct': is_correct,
            'explanation': q['explanation']
        })
        
    total = len(quiz_qs)
    percentage = round((score / total) * 100, 2) if total > 0 else 0
    
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO quiz_attempts (username, topic_filter, score, total, percentage)
        VALUES (?, ?, ?, ?, ?)
    ''', (username, topic_filter, score, total, percentage))
    conn.commit()
    conn.close()
    
    return render_template('results.html', username=username, score=score, total=total, percentage=percentage, results=results)

@app.route('/topics')
@login_required
def topics():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT subject, topic, COUNT(*) as question_count FROM questions GROUP BY subject, topic")
    topic_list = cursor.fetchall()
    
    # Fetch counts to define the stats dictionary
    cursor.execute("SELECT COUNT(*) FROM questions")
    total_questions = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(DISTINCT topic) FROM questions")
    total_topics = cursor.fetchone()[0]
    
    conn.close()

    stats = {
        'total_questions': total_questions,
        'total_topics': total_topics
    }

    return render_template('topics.html', topics=topic_list, stats=stats)

# --- ADMIN ROUTES ---

@app.route('/admin')
def admin():
    # Ensure user is admin
    if session.get('user_role') != 'admin':
        flash("Unauthorized access!")
        return redirect(url_for('home'))

    conn = get_db()
    cursor = conn.cursor()

    # 1. Existing queries (Questions, Users, Attempts, etc.)
    cursor.execute("SELECT * FROM questions")
    questions = cursor.fetchall()

    cursor.execute("SELECT * FROM users")
    users = cursor.fetchall()

    # 2. Fetch User Location History (Users with non-null location data)
    cursor.execute("""
        SELECT username, latitude, longitude, last_location_time 
        FROM users 
        WHERE latitude IS NOT NULL AND longitude IS NOT NULL
        ORDER BY last_location_time DESC
    """)
    locations = cursor.fetchall()

    conn.close()

    return render_template('admin.html', 
                           questions=questions, 
                           users=users, 
                           locations=locations)

@app.route('/admin/upload_csv', methods=['POST'])
@login_required
def upload_csv():
    if session.get('user_role') != 'admin':
        return redirect(url_for('home'))

    file = request.files.get('file') or request.files.get('csv_file')
    if not file or file.filename == '':
        flash("No file selected!")
        return redirect(url_for('admin'))

    if file.filename.endswith('.csv'):
        try:
            df = pd.read_csv(file)
            df.columns = [c.strip().lower() for c in df.columns]

            conn = get_db()
            cursor = conn.cursor()

            for _, row in df.iterrows():
                cursor.execute('''
                    INSERT INTO questions (subject, topic, question_text, option_a, option_b, option_c, option_d, correct_option, explanation)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    str(row.get('subject', 'General')),
                    str(row.get('topic', 'General')),
                    str(row.get('question_text', '')),
                    str(row.get('option_a', '')),
                    str(row.get('option_b', '')),
                    str(row.get('option_c', '')),
                    str(row.get('option_d', '')),
                    str(row.get('correct_option', '')).strip().upper(),
                    str(row.get('explanation', ''))
                ))
            conn.commit()
            conn.close()
            flash("CSV uploaded successfully!")
        except Exception as e:
            flash(f"Error processing CSV: {str(e)}")
    return redirect(url_for('admin'))

@app.route('/admin/add_question', methods=['POST'])
@login_required
def add_question():
    if session.get('user_role') != 'admin':
        return redirect(url_for('home'))

    subject = request.form.get('subject', 'General').strip()
    topic = request.form.get('topic', '').strip()
    question_text = request.form.get('question_text', '').strip()
    option_a = request.form.get('option_a', '').strip()
    option_b = request.form.get('option_b', '').strip()
    option_c = request.form.get('option_c', '').strip()
    option_d = request.form.get('option_d', '').strip()
    correct_option = request.form.get('correct_option', '').strip().upper()
    explanation = request.form.get('explanation', '').strip()

    if topic and question_text and correct_option:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO questions (subject, topic, question_text, option_a, option_b, option_c, option_d, correct_option, explanation)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (subject, topic, question_text, option_a, option_b, option_c, option_d, correct_option, explanation))
        conn.commit()
        conn.close()
        flash("Question added successfully!")
    return redirect(url_for('admin'))
# --- DELETE USER ---
@app.route('/admin/delete_user/<int:user_id>', methods=['POST'])
@login_required
def delete_user(user_id):
    if session.get('user_role') != 'admin':
        return redirect(url_for('home'))

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM users WHERE id = ?", (user_id,))
    conn.commit()
    conn.close()
    flash("User deleted successfully!")
    return redirect(url_for('admin'))

@app.route('/admin/delete_question/<int:q_id>', methods=['POST'])
@login_required
def delete_question(q_id):
    if session.get('user_role') != 'admin':
        return redirect(url_for('home'))

    conn = get_db()
    cursor = conn.cursor()
    # ✅ Fixed version:
    cursor.execute("DELETE FROM questions WHERE id = ?", (q_id,))
    conn.commit()
    conn.close()
    flash("Question deleted successfully!")
    return redirect(url_for('admin'))
# --- ADMIN: ADD NEW USER ---
@app.route('/admin/add_user', methods=['POST'])
@login_required
def add_user():
    if session.get('user_role') != 'admin':
        return redirect(url_for('home'))

    username = request.form.get('username', '').strip()
    password = request.form.get('password', '').strip()
    role = request.form.get('role', 'user').strip()

    if username and password:
        conn = get_db()
        cursor = conn.cursor()
        
        # Check if username already exists
        cursor.execute("SELECT id FROM users WHERE username = ?", (username,))
        if cursor.fetchone():
            flash("Username already exists!")
        else:
            # Note: Hash password here if using Werkzeug, e.g. generate_password_hash(password)
            cursor.execute("INSERT INTO users (username, password, role) VALUES (?, ?, ?)", 
                           (username, password, role))
            conn.commit()
            flash("New user created successfully!")
        conn.close()
    else:
        flash("Please provide both username and password.")

    return redirect(url_for('admin'))


@app.route('/admin/profile')
@login_required
def admin_profile():
    if session.get('user_role') != 'admin':
        flash("Unauthorized access!")
        return redirect(url_for('home'))
    return render_template('admin_profile.html')

# --- HANDLE PROFILE UPDATE ---
@app.route('/admin/update_profile', methods=['POST'])
@login_required
def admin_update_profile():
    if session.get('user_role') != 'admin':
        flash("Unauthorized access!")
        return redirect(url_for('home'))

    new_username = request.form.get('username', '').strip()
    new_password = request.form.get('password', '').strip()
    current_admin = session.get('logged_in_user')

    if not new_username:
        flash("Username cannot be empty!")
        return redirect(url_for('admin_profile'))

    conn = get_db()
    cursor = conn.cursor()

    if new_username != current_admin:
        cursor.execute("SELECT id FROM users WHERE username = ?", (new_username,))
        if cursor.fetchone():
            conn.close()
            flash("Username already taken!")
            return redirect(url_for('admin_profile'))

    if new_password:
        cursor.execute("UPDATE users SET username = ?, password = ? WHERE username = ?", 
                       (new_username, new_password, current_admin))
    else:
        cursor.execute("UPDATE users SET username = ? WHERE username = ?", 
                       (new_username, current_admin))

    conn.commit()
    conn.close()

    session['logged_in_user'] = new_username
    flash("Admin profile updated successfully!")

    return redirect(url_for('admin_profile'))
@app.route('/save_location', methods=['POST'])
def save_location():
    current_user = session.get('logged_in_user')
    if not current_user:
        return jsonify({"status": "error", "message": "User not logged in"}), 401

    data = request.get_json()
    if not data or 'latitude' not in data or 'longitude' not in data:
        return jsonify({"status": "error", "message": "Invalid location data"}), 400

    lat = data['latitude']
    lng = data['longitude']
    now = datetime.now()

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE users 
        SET latitude = ?, longitude = ?, last_location_time = ? 
        WHERE username = ?
    """, (lat, lng, now, current_user))
    
    conn.commit()
    conn.close()

    return jsonify({"status": "success", "message": "Location updated successfully!"})
# Place this at the bottom of app.py before app.run()
def init_db_columns():
    conn = get_db()
    cursor = conn.cursor()
    for col in ['latitude REAL', 'longitude REAL', 'last_location_time TIMESTAMP']:
        try:
            cursor.execute(f"ALTER TABLE users ADD COLUMN {col}")
        except sqlite3.OperationalError:
            pass  # Column already exists
    conn.commit()
    conn.close()

init_db_columns()  # Runs automatically when app starts
if __name__ == '__main__':
    init_db()
    migrate_db()
    app.run(debug=True)