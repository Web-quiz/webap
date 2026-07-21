from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
import pandas as pd
import os
import random
from functools import wraps

app = Flask(__name__)
app.secret_key = 'super_secret_quiz_key'  # Required for sessions
DATABASE = 'quiz.db'

def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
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
        
        # 2. Questions Table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS questions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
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

# Decorator to enforce login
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
            session['user_id'] = user['id']  # <-- Store user_id in session
            session['logged_in_user'] = user['username']
            session['user_role'] = user['role']
            flash("Login successful!")
            
            if user['role'] == 'admin':
                return redirect(url_for('admin'))
            return redirect(url_for('home'))
        else:
            flash("Invalid credentials!")
            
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
            flash("Username already exists! Please choose another.")
            
    return render_template('register.html')

@app.route('/logout')
def logout():
    session.clear()
    flash("You have been logged out.")
    return redirect(url_for('login'))

# --- Quiz Routes ---

@app.route('/')
@login_required
def home():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT DISTINCT topic FROM questions")
    topics = [row['topic'] for row in cursor.fetchall()]
    conn.close()
    
    return render_template('index.html', username=session['logged_in_user'], topics=topics)

@app.route('/start_quiz', methods=['POST'])
@login_required
def start_quiz():
    selected_topics = request.form.getlist('topics')
    num_questions = int(request.form.get('num_questions', 10))
    
    conn = get_db()
    cursor = conn.cursor()
    
    if selected_topics and 'All' not in selected_topics:
        placeholders = ','.join(['?'] * len(selected_topics))
        query = f"SELECT * FROM questions WHERE topic IN ({placeholders})"
        cursor.execute(query, selected_topics)
    else:
        cursor.execute("SELECT * FROM questions")
        
    all_qs = [dict(row) for row in cursor.fetchall()]
    conn.close()
    
    if not all_qs:
        flash("No questions found for the selected topics!")
        return redirect(url_for('home'))
        
    random.shuffle(all_qs)
    quiz_qs = all_qs[:num_questions]
    
    session['selected_topics'] = ", ".join(selected_topics) if selected_topics else "All Topics"
    session['quiz_questions'] = quiz_qs
    
    return render_template('quiz.html', username=session['logged_in_user'], questions=quiz_qs)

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
        # Updated to match 'question_<id>' from quiz.html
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
    
    # Save Attempt permanently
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
    cursor.execute("SELECT DISTINCT topic, COUNT(*) as question_count FROM questions GROUP BY topic")
    topic_list = cursor.fetchall()
    conn.close()
    return render_template('topics.html', topics=topic_list)

# --- ADMIN DASHBOARD & MANAGEMENT ROUTES ---

@app.route('/admin')
@login_required
def admin():
    if session.get('user_role') != 'admin':
        flash("Access denied. Admin privileges required.")
        return redirect(url_for('home'))
        
    conn = get_db()
    cursor = conn.cursor()
    
    # Direct fetch ensures the latest values are loaded
    cursor.execute("SELECT id, username, password, role FROM users ORDER BY id ASC")
    users = cursor.fetchall()
    
    cursor.execute("SELECT * FROM questions ORDER BY id DESC")
    questions = cursor.fetchall()
    
    cursor.execute("SELECT * FROM quiz_attempts ORDER BY timestamp DESC")
    attempts = cursor.fetchall()
    
    conn.close()
    return render_template('admin.html', users=users, questions=questions, attempts=attempts)


# --- UPLOAD CSV ROUTE (Fixes your 404 error!) ---
@app.route('/admin/upload_csv', methods=['POST'])
@login_required
def upload_csv():
    if session.get('user_role') != 'admin':
        flash("Access denied.")
        return redirect(url_for('home'))

    file = request.files.get('file') or request.files.get('csv_file')
    if not file or file.filename == '':
        flash("No file selected!")
        return redirect(url_for('admin'))

    if file.filename.endswith('.csv'):
        try:
            df = pd.read_csv(file)
            # Clean column names
            df.columns = [c.strip().lower() for c in df.columns]

            conn = get_db()
            cursor = conn.cursor()

            for _, row in df.iterrows():
                cursor.execute('''
                    INSERT INTO questions (topic, question_text, option_a, option_b, option_c, option_d, correct_option, explanation)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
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
            flash("CSV questions uploaded successfully!")
        except Exception as e:
            flash(f"Error processing CSV: {str(e)}")
    else:
        flash("Please upload a valid .csv file.")

    return redirect(url_for('admin'))


# --- ADD QUESTION MANUALLY ---
@app.route('/admin/add_question', methods=['POST'])
@login_required
def add_question():
    if session.get('user_role') != 'admin':
        return redirect(url_for('home'))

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
            INSERT INTO questions (topic, question_text, option_a, option_b, option_c, option_d, correct_option, explanation)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (topic, question_text, option_a, option_b, option_c, option_d, correct_option, explanation))
        conn.commit()
        conn.close()
        flash("Question added successfully!")
    else:
        flash("Please fill in all required question fields.")

    return redirect(url_for('admin'))


# --- DELETE QUESTION ---
@app.route('/admin/delete_question/<int:q_id>', methods=['POST'])
@login_required
def delete_question(q_id):
    if session.get('user_role') != 'admin':
        return redirect(url_for('home'))

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM questions WHERE id = ?", (q_id,))
    conn.commit()
    conn.close()
    flash("Question deleted successfully!")
    return redirect(url_for('admin'))


# --- ADD USER ---
@app.route('/admin/add_user', methods=['POST'])
@login_required
def add_user():
    if session.get('user_role') != 'admin':
        return redirect(url_for('home'))

    username = request.form.get('username', '').strip()
    password = request.form.get('password', '').strip()
    role = request.form.get('role', 'user')

    if username and password:
        conn = get_db()
        cursor = conn.cursor()
        try:
            cursor.execute("INSERT INTO users (username, password, role) VALUES (?, ?, ?)", (username, password, role))
            conn.commit()
            flash("User created successfully!")
        except sqlite3.IntegrityError:
            flash("Username already exists!")
        finally:
            conn.close()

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

# --- USER PROFILE MANAGEMENT ---

@app.route('/profile')
@login_required
def profile():
    return render_template('profile.html', username=session.get('logged_in_user'))

@app.route('/update_profile', methods=['POST'])
@login_required
def update_profile():
    user_id = session.get('user_id')
    old_username = session.get('logged_in_user')
    new_username = request.form.get('new_username', '').strip()
    new_password = request.form.get('new_password', '').strip()
    
    if not new_username:
        flash("Username cannot be empty.")
        return redirect(url_for('profile'))

    conn = get_db()
    cursor = conn.cursor()

    try:
        if new_password:
            # Update both username and password using user_id
            cursor.execute('''
                UPDATE users 
                SET username = ?, password = ? 
                WHERE id = ?
            ''', (new_username, new_password, user_id))
        else:
            # Update only username using user_id
            cursor.execute('''
                UPDATE users 
                SET username = ? 
                WHERE id = ?
            ''', (new_username, user_id))

        # Synchronize historical quiz attempts to match the updated username
        cursor.execute('''
            UPDATE quiz_attempts 
            SET username = ? 
            WHERE username = ?
        ''', (new_username, old_username))

        conn.commit()
        
        # Update current session data
        session['logged_in_user'] = new_username
        flash("Profile updated successfully!")
        
    except sqlite3.IntegrityError:
        flash("Username already taken! Please choose a different one.")
    finally:
        conn.close()

    return redirect(url_for('profile'))

if __name__ == '__main__':
    init_db()
    app.run(debug=True)