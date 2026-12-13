import os
import secrets
import sqlite3
from contextlib import contextmanager
from functools import wraps

from flask import (Flask, abort, flash, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

BASE = os.path.dirname(os.path.abspath(__file__))
UPLOAD_DIR = os.path.join(BASE, 'static', 'uploads')
DB_FILE = os.path.join(BASE, 'portfolio.db')
os.makedirs(UPLOAD_DIR, exist_ok=True)

IMAGE_EXT = {'png', 'jpg', 'jpeg', 'webp'}
STATUSES = ['Live', 'In progress', 'Coming soon']
LINK_FIELDS = [('email', 'Email'), ('linkedin', 'LinkedIn'), ('github', 'GitHub'),
               ('fiverr', 'Fiverr'), ('upwork', 'Upwork'), ('youtube', 'YouTube'),
               ('instagram', 'Instagram')]

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'dev-only-secret')
app.config['MAX_CONTENT_LENGTH'] = 8 * 1024 * 1024
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'

ADMIN_USER = os.environ.get('ADMIN_USER', 'admin')
ADMIN_PASSWORD_HASH = generate_password_hash(os.environ.get('ADMIN_PASSWORD', 'admin123'))


@contextmanager
def db():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def set_setting(conn, key, value):
    conn.execute('INSERT INTO settings (key, value) VALUES (?, ?) '
                 'ON CONFLICT(key) DO UPDATE SET value = excluded.value', (key, value))


def init_db():
    with db() as conn:
        conn.execute('CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
        conn.execute("""CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            tags TEXT NOT NULL DEFAULT '',
            live_url TEXT NOT NULL DEFAULT '',
            code_url TEXT NOT NULL DEFAULT '',
            image TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'Live'
        )""")
        columns = [row['name'] for row in conn.execute('PRAGMA table_info(projects)')]
        if 'status' not in columns:
            conn.execute("ALTER TABLE projects ADD COLUMN status TEXT NOT NULL DEFAULT 'Live'")
        conn.execute("""CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            message TEXT NOT NULL,
            created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        if not conn.execute("SELECT 1 FROM settings WHERE key = 'seeded'").fetchone():
            starter = [
                ('Lumina Dental Care: Online Booking',
                 'A complete appointment booking website for a clinic. Patients choose a treatment, '
                 'doctor and time, receive a booking code and can cancel online. Staff manage every '
                 'booking from an admin dashboard.',
                 'Python, Flask, SQLite, HTML, CSS, JavaScript', 'In progress'),
                ('Excel Report Automation Tool',
                 'A Python tool that cleans messy sales files and creates a formatted Excel report '
                 'with totals and charts.',
                 'Python, Pandas, Excel', 'Coming soon'),
                ('Inventory and Billing Dashboard',
                 'A web dashboard for small shops with stock alerts, invoices and sales charts.',
                 'Python, Flask, SQL', 'Coming soon'),
            ]
            conn.executemany(
                'INSERT INTO projects (title, description, tags, status) VALUES (?, ?, ?, ?)', starter)
            set_setting(conn, 'seeded', '1')


init_db()


def get_settings():
    values = {key: '' for key, _ in LINK_FIELDS}
    values.update({'photo': '', 'resume': ''})
    with db() as conn:
        for row in conn.execute('SELECT key, value FROM settings'):
            values[row['key']] = row['value']
    return values


def notice(message, ok=True):
    flash(message, 'ok' if ok else 'error')


def safe_url(value):
    value = value.strip()
    return value if value.startswith(('http://', 'https://')) and ' ' not in value else ''


def save_upload(file, allowed):
    if not file or not file.filename:
        return None
    ext = file.filename.rsplit('.', 1)[-1].lower() if '.' in file.filename else ''
    if ext not in allowed:
        notice('Only these file types are allowed: ' + ', '.join(sorted(allowed)) + '.', False)
        return None
    name = secrets.token_hex(6) + '-' + secure_filename(file.filename)
    file.save(os.path.join(UPLOAD_DIR, name))
    return name


def delete_upload(name):
    if name:
        path = os.path.join(UPLOAD_DIR, os.path.basename(name))
        if os.path.exists(path):
            os.remove(path)


def photo_url(settings):
    if settings['photo']:
        return url_for('static', filename='uploads/' + settings['photo'])
    if os.path.exists(os.path.join(BASE, 'static', 'img', 'photo.jpg')):
        return url_for('static', filename='img/photo.jpg')
    return None


def csrf_token():
    if '_csrf' not in session:
        session['_csrf'] = secrets.token_hex(16)
    return session['_csrf']


app.jinja_env.globals['csrf_token'] = csrf_token


@app.before_request
def check_csrf():
    if request.method == 'POST':
        token = request.form.get('_csrf', '')
        if not token or not secrets.compare_digest(token, session.get('_csrf', '')):
            abort(400)


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get('admin'):
            return redirect(url_for('login'))
        return view(*args, **kwargs)
    return wrapped


# ---------- Public pages ----------

@app.route('/')
def index():
    settings = get_settings()
    with db() as conn:
        projects = conn.execute(
            "SELECT * FROM projects ORDER BY CASE status WHEN 'Live' THEN 0 "
            "WHEN 'In progress' THEN 1 ELSE 2 END, id DESC").fetchall()
    links = [(label, key, settings[key]) for key, label in LINK_FIELDS if settings[key]]
    return render_template('index.html', s=settings, photo=photo_url(settings),
                           projects=projects, links=links)


@app.route('/contact', methods=['POST'])
def contact():
    if request.form.get('website'):  # hidden trap field: real people leave it empty
        return redirect(url_for('index') + '#contact')
    name = request.form.get('name', '').strip()
    email = request.form.get('email', '').strip()
    message = request.form.get('message', '').strip()
    if not (1 <= len(name) <= 80 and '@' in email and len(email) <= 120 and 5 <= len(message) <= 2000):
        notice('Please enter your name, a valid email and a message.', False)
    else:
        with db() as conn:
            conn.execute('INSERT INTO messages (name, email, message) VALUES (?, ?, ?)',
                         (name, email, message))
        notice('Thank you. Your message has been sent and I will reply soon.')
    return redirect(url_for('index') + '#contact')


# ---------- Admin ----------

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        if (request.form['username'] == ADMIN_USER and
                check_password_hash(ADMIN_PASSWORD_HASH, request.form['password'])):
            session['admin'] = True
            return redirect(url_for('admin'))
        notice('Wrong username or password.', False)
    return render_template('login.html')


@app.route('/logout')
def logout():
    session.pop('admin', None)
    return redirect(url_for('index'))


@app.route('/admin')
@login_required
def admin():
    with db() as conn:
        projects = conn.execute('SELECT * FROM projects ORDER BY id DESC').fetchall()
        messages = conn.execute('SELECT * FROM messages ORDER BY id DESC').fetchall()
    settings = get_settings()
    return render_template('admin.html', s=settings, photo=photo_url(settings),
                           fields=LINK_FIELDS, projects=projects, messages=messages)


@app.route('/admin/profile', methods=['POST'])
@login_required
def save_profile():
    values = {}
    for key, label in LINK_FIELDS:
        raw = request.form.get(key, '').strip()
        valid = raw == '' or (('@' in raw and ' ' not in raw) if key == 'email' else bool(safe_url(raw)))
        if not valid:
            notice(label + ' is not valid. Links must start with https://', False)
            return redirect(url_for('admin'))
        values[key] = raw
    photo = save_upload(request.files.get('photo'), IMAGE_EXT)
    resume = save_upload(request.files.get('resume'), {'pdf'})
    current = get_settings()
    with db() as conn:
        for key, value in values.items():
            set_setting(conn, key, value)
        if photo:
            delete_upload(current['photo'])
            set_setting(conn, 'photo', photo)
        if resume:
            delete_upload(current['resume'])
            set_setting(conn, 'resume', resume)
    notice('Profile saved.')
    return redirect(url_for('admin'))


@app.route('/admin/project/new', methods=['GET', 'POST'])
@app.route('/admin/project/<int:pid>/edit', methods=['GET', 'POST'])
@login_required
def project_form(pid=None):
    project = None
    if pid:
        with db() as conn:
            project = conn.execute('SELECT * FROM projects WHERE id = ?', (pid,)).fetchone()
        if not project:
            abort(404)
    if request.method == 'POST':
        title = request.form['title'].strip()
        description = request.form['description'].strip()
        tags = ', '.join(t.strip() for t in request.form['tags'].split(',') if t.strip())
        live = request.form['live_url'].strip()
        code = request.form['code_url'].strip()
        status = request.form.get('status', 'Live')
        if not title or not description:
            notice('Title and description are required.', False)
        elif status not in STATUSES:
            notice('Please choose a valid status.', False)
        elif (live and not safe_url(live)) or (code and not safe_url(code)):
            notice('Links must start with http:// or https://', False)
        else:
            image = save_upload(request.files.get('image'), IMAGE_EXT)
            with db() as conn:
                if project:
                    if image:
                        delete_upload(project['image'])
                    conn.execute(
                        'UPDATE projects SET title = ?, description = ?, tags = ?, live_url = ?, '
                        'code_url = ?, image = ?, status = ? WHERE id = ?',
                        (title, description, tags, live, code, image or project['image'], status, pid))
                else:
                    conn.execute(
                        'INSERT INTO projects (title, description, tags, live_url, code_url, image, status) '
                        'VALUES (?, ?, ?, ?, ?, ?, ?)', (title, description, tags, live, code, image or '', status))
            notice('Project saved.')
            return redirect(url_for('admin'))
    return render_template('project_form.html', project=project, form=request.form, statuses=STATUSES)


@app.route('/admin/project/<int:pid>/delete', methods=['POST'])
@login_required
def delete_project(pid):
    with db() as conn:
        row = conn.execute('SELECT image FROM projects WHERE id = ?', (pid,)).fetchone()
        if row:
            delete_upload(row['image'])
            conn.execute('DELETE FROM projects WHERE id = ?', (pid,))
    notice('Project deleted.')
    return redirect(url_for('admin'))


@app.route('/admin/message/<int:mid>/delete', methods=['POST'])
@login_required
def delete_message(mid):
    with db() as conn:
        conn.execute('DELETE FROM messages WHERE id = ?', (mid,))
    return redirect(url_for('admin'))


if __name__ == '__main__':
    app.run(debug=True)