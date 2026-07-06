import os
import sys
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, flash, session, g, jsonify
from flask_cors import CORS
import sqlite3
from pathlib import Path
import threading
import schedule
import time
import uuid
from werkzeug.security import generate_password_hash, check_password_hash
from dotenv import load_dotenv
from price_alerter import get_product_info, get_price, send_email, send_notification, check_price

load_dotenv()

app = Flask(__name__)
CORS(app, supports_credentials=True)
app.secret_key = os.getenv('SECRET_KEY', os.urandom(24))
app.config['DATABASE'] = 'app.db'
# Email configuration: Use Gmail with app password, or SendGrid API key (starts with 'SG.') for EMAIL_PASSWORD
# For SendGrid, FROM_EMAIL must be a verified sender in your SendGrid account
app.config['SMTP_HOST'] = os.getenv('SMTP_HOST', 'smtp.gmail.com')
app.config['SMTP_PORTS'] = [int(p) for p in os.getenv('SMTP_PORTS', '465,587,2525').split(',') if p.strip()]
app.config['FROM_EMAIL'] = os.getenv('FROM_EMAIL')
app.config['EMAIL_PASSWORD'] = os.getenv('EMAIL_PASSWORD')

print(f"Starting app with Python: {sys.executable}")
if '.venv' not in sys.executable.replace('/', '\\').lower():
    print('WARNING: App is not running inside .venv. Use .venv\\Scripts\\python.exe app.py to start the server.')
print(f"Email mode: {'SendGrid' if app.config['EMAIL_PASSWORD'].startswith('SG.') else 'SMTP'}")
print(f"SMTP host: {app.config['SMTP_HOST']} ports: {app.config['SMTP_PORTS']}")
print(f"From email: {app.config['FROM_EMAIL']}")

def get_db():
    if 'db' not in g:
        db_path = Path(app.config['DATABASE'])
        db_path.parent.mkdir(parents=True, exist_ok=True)
        g.db = sqlite3.connect(str(db_path), check_same_thread=False)
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_connection(exception):
    db = g.pop('db', None)
    if db is not None:
        db.close()

def init_db():
    db_path = Path(app.config['DATABASE'])
    db = sqlite3.connect(str(db_path))
    db.execute(
        '''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
        '''
    )
    db.execute(
        '''
        CREATE TABLE IF NOT EXISTS monitors (
            id TEXT PRIMARY KEY,
            url TEXT NOT NULL,
            threshold REAL NOT NULL,
            interval INTEGER NOT NULL,
            method TEXT NOT NULL,
            status TEXT NOT NULL,
            owner_email TEXT NOT NULL,
            created_at TEXT NOT NULL,
            last_price REAL,
            title TEXT,
            image_url TEXT,
            is_paused INTEGER DEFAULT 0
        )
        '''
    )
    db.execute(
        '''
        CREATE TABLE IF NOT EXISTS history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            monitor_id TEXT NOT NULL,
            time TEXT NOT NULL,
            price REAL,
            status TEXT NOT NULL,
            FOREIGN KEY (monitor_id) REFERENCES monitors (id) ON DELETE CASCADE
        )
        '''
    )
    db.commit()

    # Migrate existing monitors table — add missing columns if not present
    existing_cols = {row[1] for row in db.execute("PRAGMA table_info(monitors)").fetchall()}
    migrations = {
        'title':     'ALTER TABLE monitors ADD COLUMN title TEXT',
        'image_url': 'ALTER TABLE monitors ADD COLUMN image_url TEXT',
        'is_paused': 'ALTER TABLE monitors ADD COLUMN is_paused INTEGER DEFAULT 0',
    }
    for col, sql in migrations.items():
        if col not in existing_cols:
            db.execute(sql)
            print(f"DB migration: added column '{col}' to monitors table.")
    db.commit()
    db.close()

def create_user(email, password):
    db_path = Path(app.config['DATABASE'])
    db = sqlite3.connect(str(db_path))
    try:
        db.execute(
            'INSERT INTO users (email, password) VALUES (?, ?)',
            (email, generate_password_hash(password))
        )
        db.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        db.close()

def get_user_by_email(email):
    db_path = Path(app.config['DATABASE'])
    db = sqlite3.connect(str(db_path))
    db.row_factory = sqlite3.Row
    user = db.execute('SELECT * FROM users WHERE email = ?', (email,)).fetchone()
    db.close()
    return user

def login_required(view):
    @wraps(view)
    def wrapped_view(**kwargs):
        if not session.get('logged_in'):
            return redirect(url_for('login'))
        return view(**kwargs)
    return wrapped_view

def scheduler_loop():
    while True:
        schedule.run_pending()
        time.sleep(30)

def start_scheduler_thread():
    thread = threading.Thread(target=scheduler_loop, daemon=True)
    thread.start()

@app.route('/')
def home():
    return render_template('home.html')

@app.route('/privacy')
def privacy():
    return render_template('privacy.html')

@app.route('/dashboard')
@login_required
def dashboard():
    return render_template('index.html')

@app.route('/monitors')
@login_required
def active_monitors():
    user_email = session.get('email')
    db = get_db()
    monitors_rows = db.execute('SELECT * FROM monitors WHERE owner_email = ?', (user_email,)).fetchall()
    user_monitors = [dict(m) for m in monitors_rows]
    return render_template('monitors.html', monitors=user_monitors)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if session.get('logged_in'):
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '').strip()
        if not email or not password:
            flash('Please fill in all registration fields.', 'danger')
            return render_template('register.html')

        if create_user(email, password):
            flash('Registration successful. Please log in.', 'success')
            return redirect(url_for('login'))

        flash('Email is already registered.', 'danger')

    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if session.get('logged_in'):
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '').strip()

        user = get_user_by_email(email)
        if user and check_password_hash(user['password'], password):
            session['logged_in'] = True
            session['email'] = email
            flash(f'Logged in as {email}', 'success')
            return redirect(url_for('dashboard'))

        flash('Invalid email or password. Try again.', 'danger')

    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out.', 'info')
    return redirect(url_for('login'))

@app.route('/history/<monitor_id>')
@login_required
def history(monitor_id):
    db = get_db()
    monitor = db.execute('SELECT * FROM monitors WHERE id = ?', (monitor_id,)).fetchone()
    user_email = session.get('email')
    
    if monitor is None or monitor['owner_email'] != user_email:
        flash('Monitor not found.', 'danger')
        return redirect(url_for('dashboard'))

    history_rows = db.execute('SELECT * FROM history WHERE monitor_id = ? ORDER BY time DESC', (monitor_id,)).fetchall()
    
    monitor_dict = dict(monitor)
    monitor_dict['history'] = [dict(h) for h in history_rows]

    return render_template('history.html', monitor=monitor_dict)

@app.route('/global_history')
@login_required
def global_history():
    user_email = session.get('email')
    db = get_db()
    
    query = '''
        SELECT h.time, h.price, h.status, m.id as monitor_id, m.url as monitor_url, m.threshold as monitor_threshold
        FROM history h
        JOIN monitors m ON h.monitor_id = m.id
        WHERE m.owner_email = ?
        ORDER BY h.time DESC
    '''
    history_rows = db.execute(query, (user_email,)).fetchall()
    all_history = [dict(h) for h in history_rows]
    
    return render_template('global_history.html', history=all_history)

@app.route('/clear_history/<monitor_id>', methods=['POST'])
@login_required
def clear_history(monitor_id):
    db = get_db()
    monitor = db.execute('SELECT * FROM monitors WHERE id = ?', (monitor_id,)).fetchone()
    user_email = session.get('email')
    
    if monitor is None or monitor['owner_email'] != user_email:
        flash('Monitor not found.', 'danger')
    else:
        db.execute('DELETE FROM history WHERE monitor_id = ?', (monitor_id,))
        db.execute('UPDATE monitors SET status = ? WHERE id = ?', ('History cleared', monitor_id))
        db.commit()
        flash('Monitor history cleared.', 'success')
    return redirect(url_for('history', monitor_id=monitor_id))

@app.route('/delete_monitor/<monitor_id>', methods=['POST'])
@login_required
def delete_monitor(monitor_id):
    db = get_db()
    monitor = db.execute('SELECT * FROM monitors WHERE id = ?', (monitor_id,)).fetchone()
    user_email = session.get('email')
    
    if monitor and monitor['owner_email'] == user_email:
        db.execute('DELETE FROM history WHERE monitor_id = ?', (monitor_id,))
        db.execute('DELETE FROM monitors WHERE id = ?', (monitor_id,))
        db.commit()
        flash('Monitor removed successfully.', 'success')
    else:
        flash('Monitor not found.', 'danger')
    return redirect(url_for('dashboard'))

@app.route('/api/preview', methods=['POST'])
@login_required
def api_preview():
    data = request.json
    url = data.get('url')
    if not url:
        return jsonify({'error': 'URL is required'}), 400
    
    info = get_product_info(url)
    suggested_threshold = None
    if info.get('price'):
        # Suggest 10% drop
        suggested_threshold = round(info['price'] * 0.9, 2)
        
    return jsonify({
        'title': info.get('title'),
        'image_url': info.get('image_url'),
        'current_price': info.get('price'),
        'suggested_threshold': suggested_threshold
    })

# --- Extension APIs ---

@app.route('/api/login', methods=['POST'])
def api_login():
    data = request.json
    email = data.get('email', '').strip()
    password = data.get('password', '').strip()

    user = get_user_by_email(email)
    if user and check_password_hash(user['password'], password):
        session['logged_in'] = True
        session['email'] = email
        return jsonify({'success': True, 'email': email})
    return jsonify({'success': False, 'error': 'Invalid credentials'}), 401

@app.route('/api/status', methods=['GET'])
def api_status():
    if session.get('logged_in'):
        return jsonify({'logged_in': True, 'email': session.get('email')})
    return jsonify({'logged_in': False}), 401

@app.route('/api/monitors/list', methods=['GET'])
def api_monitors_list():
    if not session.get('logged_in'):
        return jsonify({'error': 'Unauthorized'}), 401
    
    user_email = session.get('email')
    db = get_db()
    monitors_rows = db.execute('SELECT * FROM monitors WHERE owner_email = ? ORDER BY created_at DESC', (user_email,)).fetchall()
    return jsonify({'monitors': [dict(m) for m in monitors_rows]})

@app.route('/api/monitors/start', methods=['POST'])
def api_start_monitor():
    if not session.get('logged_in'):
        return jsonify({'error': 'Unauthorized'}), 401
        
    data = request.json
    url = data.get('url', '').strip()
    threshold = data.get('threshold')
    method = data.get('method', 'email')
    interval_value = 1 # Default interval

    if not url or not threshold:
        return jsonify({'error': 'URL and threshold are required'}), 400

    try:
        threshold_value = float(threshold)
    except ValueError:
        return jsonify({'error': 'Invalid threshold'}), 400

    email_config = None
    if method == 'email':
        to_email = session.get('email')
        email_config = {'to': to_email, 'from': app.config['FROM_EMAIL'], 'password': app.config['EMAIL_PASSWORD']}

    monitor_id = str(uuid.uuid4())
    created_at = time.strftime('%Y-%m-%d %H:%M:%S')

    info = get_product_info(url)
    title = info.get('title', 'Unknown Product')
    image_url = info.get('image_url', '')

    db = get_db()
    db.execute('''
        INSERT INTO monitors (id, url, threshold, interval, method, status, owner_email, created_at, title, image_url, is_paused)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
    ''', (monitor_id, url, threshold_value, interval_value, method, 'Scheduled', session.get('email'), created_at, title, image_url))
    db.commit()

    schedule.every(interval_value).hours.do(
        lambda url=url, threshold=threshold_value, method=method, email_config=email_config, monitor_id=monitor_id: run_check(url, threshold, method, email_config, monitor_id)
    )

    # Run first check immediately
    threading.Thread(
        target=run_check, 
        args=(url, threshold_value, method, email_config, monitor_id), 
        daemon=True
    ).start()

    return jsonify({'success': True, 'monitor_id': monitor_id})

# ----------------------

@app.route('/toggle_pause/<monitor_id>', methods=['POST'])
@login_required
def toggle_pause(monitor_id):
    db = get_db()
    monitor = db.execute('SELECT * FROM monitors WHERE id = ?', (monitor_id,)).fetchone()
    user_email = session.get('email')
    
    if monitor and monitor['owner_email'] == user_email:
        new_status = 0 if monitor['is_paused'] else 1
        db.execute('UPDATE monitors SET is_paused = ?, status = ? WHERE id = ?', 
                   (new_status, 'Paused' if new_status else 'Resumed', monitor_id))
        db.commit()
        flash('Monitor paused.' if new_status else 'Monitor resumed.', 'success')
    else:
        flash('Monitor not found.', 'danger')
    return redirect(url_for('dashboard'))

@app.route('/start', methods=['POST'])
@login_required
def start_monitor():
    url = request.form.get('url', '').strip()
    threshold = request.form.get('threshold', '').strip()
    interval = request.form.get('interval', '1').strip()
    method = request.form.get('method', 'email')

    if not interval:
        interval = '1'

    if not url or not threshold:
        flash('Please enter both URL and threshold.', 'danger')
        return redirect(url_for('dashboard'))

    try:
        threshold_value = float(threshold)
        interval_value = int(interval)
    except ValueError:
        flash('Threshold must be a number and interval must be an integer.', 'danger')
        return redirect(url_for('dashboard'))

    email_config = None
    if method == 'email':
        to_email = session.get('email')
        if not to_email:
            flash('No registered email found. Please log in with a valid email.', 'danger')
            return redirect(url_for('dashboard'))
        email_config = {'to': to_email, 'from': app.config['FROM_EMAIL'], 'password': app.config['EMAIL_PASSWORD']}

    monitor_id = str(uuid.uuid4())
    created_at = time.strftime('%Y-%m-%d %H:%M:%S')

    info = get_product_info(url)
    title = info.get('title', 'Unknown Product')
    image_url = info.get('image_url', '')

    db = get_db()
    db.execute('''
        INSERT INTO monitors (id, url, threshold, interval, method, status, owner_email, created_at, title, image_url, is_paused)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
    ''', (monitor_id, url, threshold_value, interval_value, method, 'Scheduled', session.get('email'), created_at, title, image_url))
    db.commit()

    schedule.every(interval_value).hours.do(
        lambda url=url, threshold=threshold_value, method=method, email_config=email_config, monitor_id=monitor_id: run_check(url, threshold, method, email_config, monitor_id)
    )

    # Run the first check immediately in the background
    threading.Thread(
        target=run_check, 
        args=(url, threshold_value, method, email_config, monitor_id), 
        daemon=True
    ).start()

    flash('Price monitoring started successfully.', 'success')

    if method == 'email':
        registered_email = session.get('email')
        if registered_email:
            success, error = send_email(
                "Tracking Started",
                f"Started tracking {url} with threshold ₹{threshold_value:.2f}. You will receive alerts to {registered_email}.",
                registered_email,
                app.config['FROM_EMAIL'],
                app.config['EMAIL_PASSWORD'],
                smtp_host=app.config['SMTP_HOST'],
                smtp_ports=app.config['SMTP_PORTS']
            )
            if success:
                flash('Confirmation email sent to your registered email.', 'info')
            else:
                flash(f'Failed to send confirmation email: {error}. Your network may be blocking SMTP ports; try a different SMTP provider or port.', 'warning')
    return redirect(url_for('dashboard'))

def run_check(url, threshold, method, email_config, monitor_id):
    # This runs in a background thread, use direct DB connection
    db_path = Path(app.config['DATABASE'])
    db = sqlite3.connect(str(db_path))
    db.row_factory = sqlite3.Row
    
    monitor = db.execute('SELECT * FROM monitors WHERE id = ?', (monitor_id,)).fetchone()
    if monitor is None:
        db.close()
        return # Monitor deleted, ignore
        
    if monitor['is_paused']:
        db.close()
        return # Do nothing if paused

    db.execute('UPDATE monitors SET status = ? WHERE id = ?', ('Checking...', monitor_id))
    db.commit()

    price = get_price(url)
    event_time = time.strftime('%Y-%m-%d %H:%M:%S')

    if price is None:
        db.execute('UPDATE monitors SET status = ? WHERE id = ?', ('Tracking price', monitor_id))
        db.execute('INSERT INTO history (monitor_id, time, price, status) VALUES (?, ?, ?, ?)', (monitor_id, event_time, None, 'Tracking price'))
        db.commit()
        db.close()
        return

    status = f'Checked at ₹{price:.2f}'
    event_status = status

    if price < threshold:
        message = (
            f"Great news! 🎉 The product you're monitoring has reached your target price!\n\n"
            f"Current Price: ₹{price:.2f} (Below your threshold of ₹{threshold:.2f})\n\n"
            f"Grab it now before the price goes back up! Here is the link to the product:\n"
            f"{url}\n\n"
            f"Happy Shopping,\n"
            f"SnipeIt"
        )
        if method == 'email':
            email_success, email_error = send_email(
                'Price Drop Alert',
                message,
                email_config['to'],
                email_config['from'],
                email_config['password'],
                smtp_host=app.config['SMTP_HOST'],
                smtp_ports=app.config['SMTP_PORTS']
            )
            if email_success:
                event_status = 'Email alert sent'
                status = 'Email alert sent'
            else:
                event_status = f'Email alert failed: {email_error}'
                status = 'Email alert failed'
        else:
            send_notification('Price Drop Alert', message)
            event_status = 'Desktop alert sent'
            status = 'Alert sent'
            
    db.execute('UPDATE monitors SET status = ?, last_price = ? WHERE id = ?', (status, price, monitor_id))
    db.execute('INSERT INTO history (monitor_id, time, price, status) VALUES (?, ?, ?, ?)', (monitor_id, event_time, price, event_status))
    db.commit()
    db.close()

def load_and_schedule_monitors():
    db_path = Path(app.config['DATABASE'])
    db = sqlite3.connect(str(db_path))
    db.row_factory = sqlite3.Row
    try:
        monitors_rows = db.execute('SELECT * FROM monitors').fetchall()
        for m in monitors_rows:
            email_config = None
            if m['method'] == 'email':
                email_config = {'to': m['owner_email'], 'from': app.config['FROM_EMAIL'], 'password': app.config['EMAIL_PASSWORD']}
            
            schedule.every(m['interval']).hours.do(
                lambda url=m['url'], threshold=m['threshold'], method=m['method'], email_config=email_config, monitor_id=m['id']: run_check(url, threshold, method, email_config, monitor_id)
            )
        print(f"Loaded and scheduled {len(monitors_rows)} monitors from database.")
    except sqlite3.OperationalError:
        pass # Table doesn't exist yet
    finally:
        db.close()

if __name__ == '__main__':
    init_db()
    load_and_schedule_monitors()
    start_scheduler_thread()
    app.run(debug=True, host='0.0.0.0', port=5000)
