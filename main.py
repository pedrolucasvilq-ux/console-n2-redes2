from flask import Flask, render_template, request, jsonify, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
import functools
import os

from app.modules.metrics import get_system_metrics, check_services, get_system_logs
from app.modules.ftp_service import upload_via_ftp
from app.modules.email_service import send_and_store_email
from app.modules.ssh_service import execute_ssh_hostname_change

app = Flask(__name__, template_folder='app/templates', static_folder='app/static')
app.config['SECRET_KEY'] = os.environ['CONSOLE_SECRET_KEY']  # sanitizado: valor fixo removido
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:////opt/console-n2/console.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(20), nullable=False)

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

def role_required(allowed_roles):
    def decorator(f):
        @functools.wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated or current_user.role not in allowed_roles:
                return jsonify({'error': 'Acesso negado: O seu perfil (' + current_user.role + ') não tem permissão para esta ação.'}), 403
            return f(*args, **kwargs)
        return decorated_function
    return decorator

def init_db():
    with app.app_context():
        db.create_all()
        if not User.query.filter_by(username='admin').first():
            db.session.add(User(username='admin', password_hash=generate_password_hash(os.environ['SENHA_INICIAL_ADMIN']), role='Admin'))
            db.session.add(User(username='operador', password_hash=generate_password_hash(os.environ['SENHA_INICIAL_OPERADOR']), role='Operador'))
            db.session.add(User(username='leitor', password_hash=generate_password_hash(os.environ['SENHA_INICIAL_LEITOR']), role='Leitor'))
            db.session.commit()

@app.route('/')
@login_required
def dashboard():
    return render_template('dashboard.html', user=current_user)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password_hash, password):
            login_user(user)
            return redirect(url_for('dashboard'))
        flash('Credenciais inválidas.')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

@app.route('/api/metrics')
@login_required
def api_metrics():
    return jsonify({
        'metrics': get_system_metrics(),
        'services': check_services(),
        'logs': get_system_logs()
    })

@app.route('/api/ftp/upload', methods=['POST'])
@login_required
@role_required(['Admin', 'Operador'])
def api_ftp():
    if 'file' not in request.files:
        return jsonify({'error': 'Nenhum ficheiro selecionado'}), 400
    file = request.files['file']
    save_path = os.path.join('/tmp', file.filename)
    file.save(save_path)
    res = upload_via_ftp(save_path, file.filename, 'ftpuser', 'ftpuser123')
    if os.path.exists(save_path):
        os.remove(save_path)
    return jsonify(res)

@app.route('/api/email/send', methods=['POST'])
@login_required
@role_required(['Admin', 'Operador'])
def api_email():
    data = request.json
    res = send_and_store_email(
        sender=data.get('sender'),
        password=data.get('password'),
        recipient=data.get('recipient'),
        subject=data.get('subject'),
        body=data.get('body')
    )
    return jsonify(res)

@app.route('/api/ssh/hostname', methods=['POST'])
@login_required
@role_required(['Admin'])
def api_ssh():
    data = request.json
    new_name = data.get('hostname')
    res = execute_ssh_hostname_change(new_name, user='pedro')
    return jsonify(res)

if __name__ == '__main__':
    init_db()
    app.run(host='0.0.0.0', port=5000, debug=True)
