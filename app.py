from flask import Flask, render_template, request, redirect, url_for, session
import sqlite3
import random

app = Flask(__name__)
app.secret_key = 'temp-key-12345-for-now'

def init_db():
    conn = sqlite3.connect('logs.db')
    c = conn.cursor()
    
    c.execute('''
        CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY CHECK(length(username) = 4),
            pin TEXT CHECK(length(pin) = 4),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    c.execute('''
        CREATE TABLE IF NOT EXISTS rooms (
            room_key TEXT PRIMARY KEY CHECK(length(room_key) = 4),
            room_name TEXT DEFAULT '',
            created_by TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (created_by) REFERENCES users (username)
        )
    ''')
    
    c.execute('''
        CREATE TABLE IF NOT EXISTS room_members (
            room_key TEXT NOT NULL,
            username TEXT NOT NULL,
            joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (room_key, username),
            FOREIGN KEY (room_key) REFERENCES rooms (room_key),
            FOREIGN KEY (username) REFERENCES users (username)
        )
    ''')
    
    c.execute('''
        CREATE TABLE IF NOT EXISTS logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            room_key TEXT NOT NULL,
            author_name TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (room_key) REFERENCES rooms (room_key),
            FOREIGN KEY (author_name) REFERENCES users (username)
        )
    ''')
    conn.commit()
    conn.close()

def get_db_connection():
    conn = sqlite3.connect('logs.db')
    conn.row_factory = sqlite3.Row
    return conn

@app.route('/')
def index():
    if 'username' in session:
        return redirect(url_for('dashboard'))
    return render_template('index.html')

@app.route('/register')
def register_page():
    if 'username' in session:
        return redirect(url_for('dashboard'))
    return render_template('register.html')

@app.route('/register', methods=['POST'])
def register():
    username = request.form['username'].upper()
    pin = request.form['pin']
    
    if len(username) != 4 or len(pin) != 4:
        return "Username must be 4 letters and PIN must be 4 digits", 400
    
    conn = get_db_connection()
    
    existing_user = conn.execute(
        'SELECT * FROM users WHERE username = ?', (username,)
    ).fetchone()
    
    if existing_user:
        conn.close()
        return "<h1> Username already exists. Kindly <a href='/'>login</a> or <a href='/register'>register</a> a new account with a different username. </h1>", 400
    
    conn.execute(
        'INSERT INTO users (username, pin) VALUES (?, ?)',
        (username, pin)
    )
    conn.commit()
    conn.close()
    
    session['username'] = username
    return redirect(url_for('dashboard'))

@app.route('/login', methods=['POST'])
def login():
    username = request.form['username'].upper()
    pin = request.form['pin']
    
    conn = get_db_connection()
    user = conn.execute(
        'SELECT * FROM users WHERE username = ? AND pin = ?', 
        (username, pin)
    ).fetchone()
    conn.close()
    
    if user:
        session['username'] = username
        return redirect(url_for('dashboard'))
    else:
        return "Invalid username or PIN", 401

@app.route('/dashboard')
def dashboard():
    if 'username' not in session:
        return redirect(url_for('index'))
    
    username = session['username']
    conn = get_db_connection()
    
    user_rooms = conn.execute('''
        SELECT r.room_key, r.room_name, r.created_by 
        FROM rooms r
        JOIN room_members rm ON r.room_key = rm.room_key
        WHERE rm.username = ?
        ORDER BY r.created_at DESC
    ''', (username,)).fetchall()
    
    conn.close()
    
    return render_template('dashboard.html', 
                         username=username, 
                         user_rooms=user_rooms)

@app.route('/create-room', methods=['POST'])
def create_room():
    if 'username' not in session:
        return redirect(url_for('index'))
    
    room_name = request.form.get('room_name', '')
    username = session['username']
    
    conn = get_db_connection()
    
    attempts = 0
    while attempts < 100:
        room_key = str(random.randint(1000, 9999))
        existing_room = conn.execute(
            'SELECT * FROM rooms WHERE room_key = ?', (room_key,)
        ).fetchone()
        if not existing_room:
            break
        attempts += 1
    else:
        conn.close()
        return "Could not generate unique room key. Try again.", 500
    
    conn.execute(
        'INSERT INTO rooms (room_key, room_name, created_by) VALUES (?, ?, ?)',
        (room_key, room_name, username)
    )
    
    conn.execute(
        'INSERT INTO room_members (room_key, username) VALUES (?, ?)',
        (room_key, username)
    )
    
    conn.commit()
    conn.close()
    
    return redirect(url_for('room', room_key=room_key))

@app.route('/join-room', methods=['POST'])
def join_room():
    if 'username' not in session:
        return redirect(url_for('index'))
    
    room_key = request.form['room_key']
    username = session['username']
    
    conn = get_db_connection()
    
    room = conn.execute(
        'SELECT * FROM rooms WHERE room_key = ?', (room_key,)
    ).fetchone()
    
    if not room:
        conn.close()
        return "Room not found", 404
    
    existing_member = conn.execute(
        'SELECT * FROM room_members WHERE room_key = ? AND username = ?',
        (room_key, username)
    ).fetchone()
    
    if not existing_member:
        conn.execute(
            'INSERT INTO room_members (room_key, username) VALUES (?, ?)',
            (room_key, username)
        )
        conn.commit()
    
    conn.close()
    return redirect(url_for('room', room_key=room_key))

@app.route('/r/<room_key>')
def room(room_key):
    if 'username' not in session:
        return redirect(url_for('index'))
    
    username = session['username']
    conn = get_db_connection()
    
    membership = conn.execute(
        'SELECT * FROM room_members WHERE room_key = ? AND username = ?',
        (room_key, username)
    ).fetchone()
    
    if not membership:
        conn.close()
        return "You are not a member of this room", 403
    
    room_data = conn.execute(
        'SELECT * FROM rooms WHERE room_key = ?', (room_key,)
    ).fetchone()
    
    logs = conn.execute(
        'SELECT * FROM logs WHERE room_key = ? ORDER BY created_at ASC',
        (room_key,)
    ).fetchall()
    
    import datetime
    logs_with_ist = []
    for log in logs:
        log_dict = dict(log)
        utc_time = datetime.datetime.strptime(log_dict['created_at'], '%Y-%m-%d %H:%M:%S')
        ist_time = utc_time + datetime.timedelta(hours=5, minutes=30)
        log_dict['ist_time'] = ist_time.strftime('%Y-%m-%d %H:%M:%S')
        logs_with_ist.append(log_dict)
    
    return render_template('room.html',
                         room_key=room_key,
                         room_name=room_data['room_name'],
                         username=username,
                         logs=logs_with_ist)

@app.route('/add-log/<room_key>', methods=['POST'])
def add_log(room_key):
    if 'username' not in session:
        return redirect(url_for('index'))
    
    username = session['username']
    content = request.form['content']
    
    conn = get_db_connection()
    
    # Get the next log number for this room
    log_count = conn.execute(
        'SELECT COUNT(*) as count FROM logs WHERE room_key = ?', 
        (room_key,)
    ).fetchone()['count']
    
    log_number = log_count + 1
    
    conn.execute(
        'INSERT INTO logs (room_key, author_name, content) VALUES (?, ?, ?)',
        (room_key, username, content)
    )
    conn.commit()
    conn.close()
    
    return redirect(url_for('room', room_key=room_key))

@app.route('/logout')
def logout():
    session.pop('username', None)
    return redirect(url_for('index'))

if __name__ == '__main__':
    init_db()
    app.run(debug=True)