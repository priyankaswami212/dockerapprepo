import os
import time
from flask import Flask, render_template, request, redirect, url_for, flash
from flask_login import LoginManager, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from dotenv import load_dotenv

# import the db and models from models.py
from models import db, User, Todo

# load .env (harmless in container; env_file via compose will also be picked up)
load_dotenv()

def create_app():
    base_dir = os.path.dirname(__file__)

    app = Flask(
        __name__,
        static_folder='static',
        template_folder=os.path.join(base_dir, 'templates')
    )

    app.config['SECRET_KEY'] = os.getenv("SECRET_KEY", "dev-key")
    db_user = os.getenv('DB_USER', 'todo')
    db_pass = os.getenv('DB_PASSWORD', 'todo123')
    db_host = os.getenv('DB_HOST', 'db')            # default 'db' for compose
    db_port = os.getenv('DB_PORT', '3306')
    db_name = os.getenv('DB_NAME', 'todoappdb')     # default to your compose DB name

    app.config['SQLALCHEMY_DATABASE_URI'] = (
        f"mysql+pymysql://{db_user}:{db_pass}@{db_host}:{db_port}/{db_name}"
    )
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

    # initialize db
    db.init_app(app)

    # Flask-Login setup
    login_manager = LoginManager()
    login_manager.login_view = 'login'
    login_manager.init_app(app)

    @login_manager.user_loader
    def load_user(user_id):
        return User.query.get(int(user_id))

    # --- Optional: try to create tables on startup with retries ---
    # This helps if the DB container is still initializing when web starts.
    # It's safe because create_all() is idempotent.
    with app.app_context():
        max_retries = 10
        for attempt in range(1, max_retries + 1):
            try:
                db.create_all()
                app.logger.info("Database tables ensured.")
                break
            except Exception as exc:
                app.logger.warning(f"DB not ready (attempt {attempt}/{max_retries}): {exc}")
                if attempt == max_retries:
                    app.logger.error("Could not connect to DB after retries. Exiting.")
                    raise
                time.sleep(2)

    # --- Routes ---
    @app.route('/', methods=['GET'])
    def home():
        if current_user.is_authenticated:
            return redirect(url_for('todos'))
        return render_template('login.html')

    @app.route('/register', methods=['GET', 'POST'])
    def register():
        if request.method == 'POST':
            username = request.form.get('username', '').strip()
            password = request.form.get('password', '')
            if not username or not password:
                flash("Username and password required.", "danger")
                return redirect(url_for('register'))
            if User.query.filter_by(username=username).first():
                flash("Username already exists.", "danger")
                return redirect(url_for('register'))
            hashed = generate_password_hash(password)
            user = User(username=username, password_hash=hashed)
            db.session.add(user)
            db.session.commit()
            flash("Account created. Please login.", "success")
            return redirect(url_for('login'))
        return render_template('register.html')

    @app.route('/login', methods=['GET', 'POST'])
    def login():
        if request.method == 'POST':
            username = request.form.get('username', '').strip()
            password = request.form.get('password', '')
            user = User.query.filter_by(username=username).first()
            if not user or not check_password_hash(user.password_hash, password):
                flash("Invalid username or password.", "danger")
                return redirect(url_for('login'))
            login_user(user)
            return redirect(url_for('todos'))
        return render_template('login.html')

    @app.route('/logout')
    @login_required
    def logout():
        logout_user()
        flash("Logged out.", "info")
        return redirect(url_for('login'))

    @app.route('/todos', methods=['GET', 'POST'])
    @login_required
    def todos():
        if request.method == 'POST':
            title = request.form.get('task', '').strip()
            if title:
                t = Todo(task=title, user_id=current_user.id)
                db.session.add(t)
                db.session.commit()
                flash("Task added.", "success")
            return redirect(url_for('todos'))
        tasks = Todo.query.filter_by(user_id=current_user.id).order_by(Todo.created_at.desc()).all()
        return render_template('todos.html', todos=tasks)

    @app.route('/complete/<int:todo_id>')
    @login_required
    def complete(todo_id):
        t = Todo.query.get_or_404(todo_id)
        if t.user_id == current_user.id:
            t.completed = True
            db.session.commit()
        return redirect(url_for('todos'))

    @app.route('/delete/<int:todo_id>')
    @login_required
    def delete(todo_id):
        t = Todo.query.get_or_404(todo_id)
        if t.user_id == current_user.id:
            db.session.delete(t)
            db.session.commit()
            flash("Task deleted.", "info")
        return redirect(url_for('todos'))

    return app

if __name__ == '__main__':
    app = create_app()
    app.run(host='0.0.0.0', port=5000, debug=True)
