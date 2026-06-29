"""
WorkSphere — Sistema de Gestión Empresarial
PARTE 4 — Completa
Módulos nuevos: Encuestas | Búsqueda Global (SuperAdmin) | Auditoría | Diagrama de Gantt
Tecnologías: Flask + SQLAlchemy + Jinja2 + Bootstrap 5 + smtplib + Chart.js
"""
from flask import Flask, render_template, request, redirect, url_for, flash, send_file, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_login import (LoginManager, UserMixin, login_user, logout_user,
                          login_required, current_user)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import date, datetime, timedelta
from functools import wraps
import smtplib, os, uuid, json
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

# ──────────────────────────────────────────────────────────────────
#  CONFIGURACIÓN
# ──────────────────────────────────────────────────────────────────
app = Flask(__name__)
app.config['SECRET_KEY'] = 'worksphere-secret-2024'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///worksphere.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
ALLOWED_EXTENSIONS = {'pdf', 'docx', 'xlsx', 'txt', 'jpg', 'jpeg', 'png'}

app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USERNAME'] = os.environ.get('MAIL_USERNAME', '')
app.config['MAIL_PASSWORD'] = os.environ.get('MAIL_PASSWORD', '')

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message = 'Inicia sesión para continuar.'
login_manager.login_message_category = 'warning'


# ──────────────────────────────────────────────────────────────────
#  MODELOS — PARTE 1, 2, 3 (sin cambios)
# ──────────────────────────────────────────────────────────────────
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), default='user')  # user | admin | superadmin

    def set_password(self, pw): self.password_hash = generate_password_hash(pw)
    def check_password(self, pw): return check_password_hash(self.password_hash, pw)
    def is_superadmin(self): return self.role == 'superadmin'
    def is_admin(self): return self.role in ('admin', 'superadmin')


class Team(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)


class TeamMember(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    team_id = db.Column(db.Integer, db.ForeignKey('team.id'))
    user = db.relationship('User')
    team = db.relationship('Team')


class Project(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text)
    team_id = db.Column(db.Integer, db.ForeignKey('team.id'))
    start_date = db.Column(db.Date, default=date.today)
    end_date = db.Column(db.Date)
    team = db.relationship('Team')
    tasks = db.relationship('Task', backref='project_ref', lazy=True)


class Task(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    status = db.Column(db.String(20), default='pending')
    priority = db.Column(db.String(10), default='medium')
    project_id = db.Column(db.Integer, db.ForeignKey('project.id'))
    assigned_to = db.Column(db.Integer, db.ForeignKey('user.id'))
    due_date = db.Column(db.Date)
    start_date = db.Column(db.Date, default=date.today)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    project = db.relationship('Project', foreign_keys=[project_id])
    assignee = db.relationship('User')


class Meeting(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    project_id = db.Column(db.Integer, db.ForeignKey('project.id'), nullable=True)
    meeting_date = db.Column(db.DateTime, nullable=False)
    notes = db.Column(db.Text)
    next_steps = db.Column(db.Text)
    participants_csv = db.Column(db.Text)
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    is_finished = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    project = db.relationship('Project')
    organizer = db.relationship('User')
    minutes = db.relationship('MeetingMinutes', backref='meeting', uselist=False,
                               cascade='all, delete-orphan')

    def get_participants(self):
        if not self.participants_csv:
            return []
        ids = [int(x) for x in self.participants_csv.split(',') if x]
        return User.query.filter(User.id.in_(ids)).all()


class MeetingMinutes(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    meeting_id = db.Column(db.Integer, db.ForeignKey('meeting.id'))
    content_html = db.Column(db.Text)
    approved_by = db.Column(db.String(100))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Document(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    task_id = db.Column(db.Integer, db.ForeignKey('task.id'), nullable=True)
    uploaded_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    current_version = db.Column(db.Integer, default=1)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    task = db.relationship('Task')
    uploader = db.relationship('User')
    versions = db.relationship('DocumentVersion', backref='document', lazy=True,
                                cascade='all, delete-orphan',
                                order_by='DocumentVersion.version_number.desc()')


class DocumentVersion(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    document_id = db.Column(db.Integer, db.ForeignKey('document.id'))
    version_number = db.Column(db.Integer, nullable=False)
    filename = db.Column(db.String(300), nullable=False)
    filepath = db.Column(db.String(500), nullable=False)
    file_size = db.Column(db.Integer, default=0)
    comment = db.Column(db.String(300))
    uploaded_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    uploader = db.relationship('User')


class EvaluationCycle(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    team_id = db.Column(db.Integer, db.ForeignKey('team.id'))
    period = db.Column(db.String(20), default='monthly')
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    team = db.relationship('Team')


class EvaluationResponse(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    cycle_id = db.Column(db.Integer, db.ForeignKey('evaluation_cycle.id'))
    evaluator_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    evaluated_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    score_deadlines = db.Column(db.Float)
    score_quality = db.Column(db.Float)
    score_participation = db.Column(db.Float)
    score_collaboration = db.Column(db.Float)
    final_score = db.Column(db.Float)
    comments = db.Column(db.Text)
    is_self_eval = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    cycle = db.relationship('EvaluationCycle')
    evaluator = db.relationship('User', foreign_keys=[evaluator_id])
    evaluated = db.relationship('User', foreign_keys=[evaluated_id])

    def calculate_final(self):
        self.final_score = round(
            (self.score_deadlines or 0) * 0.4 +
            (self.score_quality or 0) * 0.3 +
            (self.score_participation or 0) * 0.2 +
            (self.score_collaboration or 0) * 0.1, 2)
        return self.final_score


class Course(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    team_id = db.Column(db.Integer, db.ForeignKey('team.id'))
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    team = db.relationship('Team')
    lessons = db.relationship('Lesson', backref='course', lazy=True,
                               cascade='all, delete-orphan',
                               order_by='Lesson.order_num')
    enrollments = db.relationship('Enrollment', backref='course', lazy=True,
                                   cascade='all, delete-orphan')

    def total_lessons(self):
        return len(self.lessons)


class Lesson(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey('course.id'))
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text)
    order_num = db.Column(db.Integer, default=0)
    quiz_question = db.Column(db.Text)
    quiz_option_a = db.Column(db.String(300))
    quiz_option_b = db.Column(db.String(300))
    quiz_option_c = db.Column(db.String(300))
    quiz_correct = db.Column(db.String(1))


class Enrollment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey('course.id'))
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    completed_lessons_csv = db.Column(db.Text, default='')
    completed_at = db.Column(db.DateTime, nullable=True)
    enrolled_at = db.Column(db.DateTime, default=datetime.utcnow)
    user = db.relationship('User')

    def completed_ids(self):
        if not self.completed_lessons_csv:
            return []
        return [int(x) for x in self.completed_lessons_csv.split(',') if x]

    def is_completed(self, lesson_id):
        return lesson_id in self.completed_ids()

    def progress_percent(self):
        total = self.course.total_lessons()
        if total == 0:
            return 0
        return int(len(self.completed_ids()) / total * 100)


# ──────────────────────────────────────────────────────────────────
#  MODELOS PARTE 4 — ENCUESTAS
# ──────────────────────────────────────────────────────────────────
class Survey(db.Model):
    """Encuesta creada por un admin, asignada a un equipo."""
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    team_id = db.Column(db.Integer, db.ForeignKey('team.id'), nullable=True)
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    team = db.relationship('Team')
    creator = db.relationship('User')
    questions = db.relationship('SurveyQuestion', backref='survey', lazy=True,
                                 cascade='all, delete-orphan', order_by='SurveyQuestion.order_num')
    responses = db.relationship('SurveyResponse', backref='survey', lazy=True,
                                 cascade='all, delete-orphan')

    def total_respondents(self):
        return db.session.query(SurveyResponse.user_id).filter_by(
            survey_id=self.id).distinct().count()


class SurveyQuestion(db.Model):
    """Pregunta dentro de una encuesta (texto libre o escala 1-5)."""
    id = db.Column(db.Integer, primary_key=True)
    survey_id = db.Column(db.Integer, db.ForeignKey('survey.id'))
    text = db.Column(db.String(500), nullable=False)
    question_type = db.Column(db.String(20), default='scale')  # scale | text
    order_num = db.Column(db.Integer, default=0)
    answers = db.relationship('SurveyResponse', backref='question', lazy=True,
                               cascade='all, delete-orphan')


class SurveyResponse(db.Model):
    """Respuesta de un usuario a una pregunta de una encuesta."""
    id = db.Column(db.Integer, primary_key=True)
    survey_id = db.Column(db.Integer, db.ForeignKey('survey.id'))
    question_id = db.Column(db.Integer, db.ForeignKey('survey_question.id'))
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    scale_value = db.Column(db.Integer, nullable=True)   # 1-5 para tipo scale
    text_value = db.Column(db.Text, nullable=True)        # para tipo text
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    user = db.relationship('User')


# ──────────────────────────────────────────────────────────────────
#  MODELOS PARTE 4 — AUDITORÍA
# ──────────────────────────────────────────────────────────────────
class AuditLog(db.Model):
    """Registro de acciones importantes en el sistema."""
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    action = db.Column(db.String(100), nullable=False)   # ej: 'create_task', 'delete_user'
    module = db.Column(db.String(50))                     # ej: 'tasks', 'users'
    description = db.Column(db.Text)
    ip_address = db.Column(db.String(50))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    user = db.relationship('User')


# ──────────────────────────────────────────────────────────────────
#  HELPERS
# ──────────────────────────────────────────────────────────────────
@login_manager.user_loader
def load_user(uid):
    return User.query.get(int(uid))


def admin_required(f):
    @wraps(f)
    def wrapper(*a, **kw):
        if not current_user.is_admin():
            flash('No tienes permisos para acceder a esta sección.', 'danger')
            return redirect(url_for('dashboard'))
        return f(*a, **kw)
    return wrapper


def superadmin_required(f):
    @wraps(f)
    def wrapper(*a, **kw):
        if not current_user.is_superadmin():
            flash('Solo el SuperAdmin puede acceder a esta sección.', 'danger')
            return redirect(url_for('dashboard'))
        return f(*a, **kw)
    return wrapper


def audit(action, module, description):
    """Registra una acción en el log de auditoría."""
    try:
        log = AuditLog(
            user_id=current_user.id if current_user.is_authenticated else None,
            action=action,
            module=module,
            description=description,
            ip_address=request.remote_addr
        )
        db.session.add(log)
        db.session.commit()
    except Exception:
        pass


def send_email(to_emails, subject, html_body):
    user = app.config['MAIL_USERNAME']
    pw = app.config['MAIL_PASSWORD']
    if isinstance(to_emails, str):
        to_emails = [to_emails]
    if not user or not pw:
        print(f"\n📧 [EMAIL DEMO] Para: {', '.join(to_emails)} | Asunto: {subject}\n")
        return True
    try:
        msg = MIMEMultipart('alternative')
        msg['Subject'] = subject
        msg['From'] = user
        msg['To'] = ', '.join(to_emails)
        msg.attach(MIMEText(html_body, 'html', 'utf-8'))
        with smtplib.SMTP(app.config['MAIL_SERVER'], app.config['MAIL_PORT']) as server:
            server.starttls()
            server.login(user, pw)
            server.sendmail(user, to_emails, msg.as_string())
        return True
    except Exception as e:
        print(f"⚠️  Error email: {e}")
        return False


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


# ──────────────────────────────────────────────────────────────────
#  RUTAS — AUTENTICACIÓN
# ──────────────────────────────────────────────────────────────────
@app.route('/')
def index():
    return redirect(url_for('dashboard')) if current_user.is_authenticated else redirect(url_for('login'))


@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        pw = request.form.get('password', '')
        user = User.query.filter_by(email=email).first()
        if user and user.check_password(pw):
            login_user(user, remember=True)
            flash(f'¡Bienvenido, {user.username}!', 'success')
            return redirect(url_for('dashboard'))
        flash('Email o contraseña incorrectos.', 'danger')
    return render_template('login.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip()
        pw = request.form.get('password', '')
        if User.query.filter_by(username=username).first():
            flash('El usuario ya existe.', 'danger')
        elif User.query.filter_by(email=email).first():
            flash('El email ya está registrado.', 'danger')
        elif len(pw) < 6:
            flash('La contraseña debe tener mínimo 6 caracteres.', 'danger')
        else:
            u = User(username=username, email=email, role='user')
            u.set_password(pw)
            db.session.add(u)
            db.session.commit()
            audit('register', 'auth', f'Nuevo usuario: {username}')
            flash('¡Cuenta creada! Inicia sesión.', 'success')
            return redirect(url_for('login'))
    return render_template('register.html')


@app.route('/logout')
@login_required
def logout():
    audit('logout', 'auth', f'{current_user.username} cerró sesión')
    logout_user()
    flash('Sesión cerrada.', 'info')
    return redirect(url_for('login'))


# ──────────────────────────────────────────────────────────────────
#  DASHBOARD
# ──────────────────────────────────────────────────────────────────
@app.route('/dashboard')
@login_required
def dashboard():
    if current_user.is_admin():
        tasks_q = Task.query
    else:
        tasks_q = Task.query.filter_by(assigned_to=current_user.id)
    all_tasks = tasks_q.all()
    pending = sum(1 for t in all_tasks if t.status == 'pending')
    in_progress = sum(1 for t in all_tasks if t.status == 'in_progress')
    completed = sum(1 for t in all_tasks if t.status == 'completed')
    return render_template('dashboard.html',
        total_users=User.query.count(),
        total_teams=Team.query.count(),
        total_projects=Project.query.count(),
        total_tasks=len(all_tasks),
        pending=pending, in_progress=in_progress, completed=completed,
        recent_tasks=tasks_q.order_by(Task.created_at.desc()).limit(8).all())


# ──────────────────────────────────────────────────────────────────
#  EQUIPOS
# ──────────────────────────────────────────────────────────────────
@app.route('/teams')
@login_required
def teams():
    all_teams = Team.query.all()
    all_users = User.query.all()
    return render_template('teams.html', teams=all_teams, all_users=all_users)


@app.route('/teams/create', methods=['POST'])
@login_required
@admin_required
def create_team():
    name = request.form.get('name', '').strip()
    desc = request.form.get('description', '').strip()
    if name:
        db.session.add(Team(name=name, description=desc))
        db.session.commit()
        audit('create_team', 'teams', f'Equipo creado: {name}')
        flash(f'Equipo "{name}" creado.', 'success')
    return redirect(url_for('teams'))


@app.route('/teams/<int:tid>/add-member', methods=['POST'])
@login_required
@admin_required
def add_member(tid):
    email = request.form.get('email', '').strip()
    user = User.query.filter_by(email=email).first()
    if not user:
        flash('Usuario no encontrado.', 'danger')
    elif TeamMember.query.filter_by(user_id=user.id, team_id=tid).first():
        flash(f'{user.username} ya es miembro.', 'warning')
    else:
        db.session.add(TeamMember(user_id=user.id, team_id=tid))
        db.session.commit()
        audit('add_member', 'teams', f'{user.username} añadido al equipo {tid}')
        flash(f'{user.username} agregado al equipo.', 'success')
    return redirect(url_for('teams'))


# ──────────────────────────────────────────────────────────────────
#  PROYECTOS
# ──────────────────────────────────────────────────────────────────
@app.route('/projects')
@login_required
def projects():
    all_projects = Project.query.all()
    all_teams = Team.query.all()
    return render_template('projects.html', projects=all_projects, teams=all_teams)


@app.route('/projects/create', methods=['POST'])
@login_required
@admin_required
def create_project():
    name = request.form.get('name', '').strip()
    team_id = request.form.get('team_id')
    desc = request.form.get('description', '').strip()
    start = request.form.get('start_date')
    end = request.form.get('end_date')
    if name and team_id:
        proj = Project(
            name=name, description=desc, team_id=team_id,
            start_date=date.fromisoformat(start) if start else date.today(),
            end_date=date.fromisoformat(end) if end else None
        )
        db.session.add(proj)
        db.session.commit()
        audit('create_project', 'projects', f'Proyecto creado: {name}')
        flash(f'Proyecto "{name}" creado.', 'success')
    return redirect(url_for('projects'))


@app.route('/projects/<int:pid>/delete', methods=['POST'])
@login_required
@admin_required
def delete_project(pid):
    proj = Project.query.get_or_404(pid)
    audit('delete_project', 'projects', f'Proyecto eliminado: {proj.name}')
    db.session.delete(proj)
    db.session.commit()
    flash('Proyecto eliminado.', 'warning')
    return redirect(url_for('projects'))


# ──────────────────────────────────────────────────────────────────
#  DIAGRAMA DE GANTT (PARTE 4)
# ──────────────────────────────────────────────────────────────────
@app.route('/projects/<int:pid>/gantt')
@login_required
def project_gantt(pid):
    """Vista del diagrama de Gantt de un proyecto basado en sus tareas."""
    project = Project.query.get_or_404(pid)
    tasks = Task.query.filter_by(project_id=pid).all()

    # Construir datos JSON para Chart.js (barra horizontal tipo Gantt)
    today = date.today()
    proj_start = project.start_date or today
    proj_end = project.end_date or (today + timedelta(days=30))

    gantt_data = []
    for t in tasks:
        t_start = t.start_date or proj_start
        t_end = t.due_date or proj_end
        # días desde inicio del proyecto
        offset = (t_start - proj_start).days
        duration = max(1, (t_end - t_start).days)
        color_map = {
            'completed': 'rgba(16,185,129,0.7)',
            'in_progress': 'rgba(99,102,241,0.7)',
            'pending': 'rgba(245,158,11,0.7)'
        }
        gantt_data.append({
            'label': t.title[:35] + ('…' if len(t.title) > 35 else ''),
            'offset': offset,
            'duration': duration,
            'status': t.status,
            'color': color_map.get(t.status, 'rgba(148,163,184,0.7)'),
            'assignee': t.assignee.username if t.assignee else '—',
            'due': t.due_date.isoformat() if t.due_date else '—'
        })

    total_days = max(1, (proj_end - proj_start).days)
    return render_template('gantt.html',
        project=project,
        gantt_data=json.dumps(gantt_data),
        total_days=total_days,
        proj_start=proj_start.isoformat(),
        proj_end=proj_end.isoformat())


# ──────────────────────────────────────────────────────────────────
#  TAREAS
# ──────────────────────────────────────────────────────────────────
@app.route('/tasks')
@login_required
def tasks_list():
    status_f = request.args.get('status')
    priority_f = request.args.get('priority')
    if current_user.is_admin():
        q = Task.query
    else:
        q = Task.query.filter_by(assigned_to=current_user.id)
    if status_f:
        q = q.filter_by(status=status_f)
    if priority_f:
        q = q.filter_by(priority=priority_f)
    all_tasks = q.order_by(Task.created_at.desc()).all()
    return render_template('tasks.html', tasks=all_tasks,
        status_filter=status_f, priority_filter=priority_f)


@app.route('/tasks/create', methods=['GET', 'POST'])
@login_required
@admin_required
def create_task():
    if request.method == 'POST':
        due = request.form.get('due_date')
        start = request.form.get('start_date')
        task = Task(
            title=request.form['title'],
            description=request.form.get('description', ''),
            status=request.form.get('status', 'pending'),
            priority=request.form.get('priority', 'medium'),
            project_id=request.form.get('project_id') or None,
            assigned_to=request.form.get('assigned_to') or None,
            due_date=date.fromisoformat(due) if due else None,
            start_date=date.fromisoformat(start) if start else date.today()
        )
        db.session.add(task)
        db.session.commit()
        audit('create_task', 'tasks', f'Tarea creada: {task.title}')
        flash(f'Tarea "{task.title}" creada.', 'success')
        return redirect(url_for('tasks_list'))
    return render_template('create_task.html',
        projects=Project.query.all(), users=User.query.all())


@app.route('/tasks/<int:tid>/status', methods=['POST'])
@login_required
def update_status(tid):
    task = Task.query.get_or_404(tid)
    if not current_user.is_admin() and task.assigned_to != current_user.id:
        flash('No tienes permiso para modificar esta tarea.', 'danger')
        return redirect(url_for('tasks_list'))
    new_status = request.form.get('status')
    if new_status in ('pending', 'in_progress', 'completed'):
        task.status = new_status
        db.session.commit()
        audit('update_task_status', 'tasks', f'Tarea {task.title} → {new_status}')
        flash('Estado actualizado.', 'success')
    return redirect(request.referrer or url_for('tasks_list'))


@app.route('/tasks/<int:tid>/delete', methods=['POST'])
@login_required
@admin_required
def delete_task(tid):
    task = Task.query.get_or_404(tid)
    audit('delete_task', 'tasks', f'Tarea eliminada: {task.title}')
    db.session.delete(task)
    db.session.commit()
    flash('Tarea eliminada.', 'warning')
    return redirect(url_for('tasks_list'))


# ──────────────────────────────────────────────────────────────────
#  REUNIONES
# ──────────────────────────────────────────────────────────────────
@app.route('/meetings')
@login_required
def meetings_list():
    if current_user.is_admin():
        all_meetings = Meeting.query.order_by(Meeting.meeting_date.desc()).all()
    else:
        all_meetings = [m for m in Meeting.query.order_by(Meeting.meeting_date.desc()).all()
                         if m.created_by == current_user.id
                         or current_user.id in [u.id for u in m.get_participants()]]
    return render_template('meetings.html', meetings=all_meetings)


@app.route('/meetings/create', methods=['GET', 'POST'])
@login_required
def create_meeting():
    if request.method == 'POST':
        participants = request.form.getlist('participants')
        meeting = Meeting(
            title=request.form['title'],
            project_id=request.form.get('project_id') or None,
            meeting_date=datetime.fromisoformat(request.form['meeting_date']),
            participants_csv=','.join(participants),
            created_by=current_user.id
        )
        db.session.add(meeting)
        db.session.commit()
        audit('create_meeting', 'meetings', f'Reunión creada: {meeting.title}')
        flash('Reunión creada.', 'success')
        return redirect(url_for('meetings_list'))
    return render_template('create_meeting.html',
        projects=Project.query.all(), users=User.query.all())


@app.route('/meetings/<int:mid>')
@login_required
def meeting_detail(mid):
    meeting = Meeting.query.get_or_404(mid)
    return render_template('meeting_detail.html', meeting=meeting,
                            participants=meeting.get_participants())


@app.route('/meetings/<int:mid>/finalize', methods=['POST'])
@login_required
def finalize_meeting(mid):
    meeting = Meeting.query.get_or_404(mid)
    meeting.notes = request.form.get('notes', '')
    meeting.next_steps = request.form.get('next_steps', '')
    meeting.is_finished = True
    participants = meeting.get_participants()
    names = ', '.join(p.username for p in participants) or 'Sin participantes'
    acta_html = f"""
    <h2>{meeting.title}</h2>
    <p><strong>Fecha:</strong> {meeting.meeting_date.strftime('%d/%m/%Y %H:%M')}</p>
    <p><strong>Participantes:</strong> {names}</p>
    <h3>Notas</h3><p>{meeting.notes or 'Sin notas.'}</p>
    <h3>Próximos pasos</h3><p>{meeting.next_steps or 'Sin próximos pasos.'}</p>
    <hr><p><em>Aprobado por: {current_user.username}</em></p>
    """
    minutes = MeetingMinutes(meeting_id=meeting.id, content_html=acta_html,
                              approved_by=current_user.username)
    db.session.add(minutes)
    db.session.commit()
    emails = [p.email for p in participants]
    if emails:
        send_email(emails, f"Acta de reunión: {meeting.title}", acta_html)
    audit('finalize_meeting', 'meetings', f'Reunión finalizada: {meeting.title}')
    flash('Reunión finalizada. Acta generada y enviada por email.', 'success')
    return redirect(url_for('meeting_detail', mid=mid))


@app.route('/meetings/<int:mid>/resend', methods=['POST'])
@login_required
@admin_required
def resend_minutes(mid):
    meeting = Meeting.query.get_or_404(mid)
    if meeting.minutes:
        emails = [p.email for p in meeting.get_participants()]
        if emails:
            send_email(emails, f"[Reenvío] Acta: {meeting.title}", meeting.minutes.content_html)
            flash('Acta reenviada.', 'success')
    return redirect(url_for('meeting_detail', mid=mid))


# ──────────────────────────────────────────────────────────────────
#  DOCUMENTOS
# ──────────────────────────────────────────────────────────────────
@app.route('/documents')
@login_required
def documents_list():
    if current_user.is_admin():
        docs = Document.query.order_by(Document.created_at.desc()).all()
    else:
        docs = Document.query.filter_by(uploaded_by=current_user.id).order_by(Document.created_at.desc()).all()
    return render_template('documents.html', docs=docs)


@app.route('/documents/upload', methods=['GET', 'POST'])
@login_required
def upload_document():
    if request.method == 'POST':
        file = request.files.get('file')
        if not file or file.filename == '':
            flash('Debes seleccionar un archivo.', 'danger')
            return redirect(request.url)
        if not allowed_file(file.filename):
            flash('Tipo de archivo no permitido.', 'danger')
            return redirect(request.url)
        original_name = secure_filename(file.filename)
        ext = original_name.rsplit('.', 1)[1].lower()
        stored_name = f"{uuid.uuid4().hex}.{ext}"
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], stored_name)
        file.save(filepath)
        doc = Document(
            name=request.form.get('name', '').strip() or original_name,
            task_id=request.form.get('task_id') or None,
            uploaded_by=current_user.id, current_version=1
        )
        db.session.add(doc)
        db.session.commit()
        db.session.add(DocumentVersion(
            document_id=doc.id, version_number=1,
            filename=original_name, filepath=filepath,
            file_size=os.path.getsize(filepath),
            comment=request.form.get('comment', '').strip(),
            uploaded_by=current_user.id
        ))
        db.session.commit()
        audit('upload_document', 'documents', f'Documento subido: {doc.name}')
        flash(f'Documento "{doc.name}" subido (versión 1).', 'success')
        return redirect(url_for('documents_list'))
    tasks = Task.query.all() if current_user.is_admin() else Task.query.filter_by(assigned_to=current_user.id).all()
    return render_template('upload_document.html', tasks=tasks)


@app.route('/documents/<int:did>')
@login_required
def document_detail(did):
    doc = Document.query.get_or_404(did)
    return render_template('document_detail.html', doc=doc)


@app.route('/documents/<int:did>/new-version', methods=['POST'])
@login_required
def new_document_version(did):
    doc = Document.query.get_or_404(did)
    file = request.files.get('file')
    if not file or file.filename == '' or not allowed_file(file.filename):
        flash('Archivo inválido.', 'danger')
        return redirect(url_for('document_detail', did=did))
    original_name = secure_filename(file.filename)
    ext = original_name.rsplit('.', 1)[1].lower()
    stored_name = f"{uuid.uuid4().hex}.{ext}"
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], stored_name)
    file.save(filepath)
    doc.current_version += 1
    db.session.add(DocumentVersion(
        document_id=doc.id, version_number=doc.current_version,
        filename=original_name, filepath=filepath,
        file_size=os.path.getsize(filepath),
        comment=request.form.get('comment', '').strip(),
        uploaded_by=current_user.id
    ))
    db.session.commit()
    audit('new_version', 'documents', f'Nueva versión v{doc.current_version} de: {doc.name}')
    flash(f'Nueva versión (v{doc.current_version}) subida.', 'success')
    return redirect(url_for('document_detail', did=did))


@app.route('/documents/download/<int:vid>')
@login_required
def download_version(vid):
    version = DocumentVersion.query.get_or_404(vid)
    if not os.path.exists(version.filepath):
        flash('El archivo ya no existe en el servidor.', 'danger')
        return redirect(url_for('documents_list'))
    return send_file(version.filepath, as_attachment=True, download_name=version.filename)


# ──────────────────────────────────────────────────────────────────
#  EVALUACIONES 360°
# ──────────────────────────────────────────────────────────────────
@app.route('/evaluations')
@login_required
def evaluations_list():
    if current_user.is_admin():
        cycles = EvaluationCycle.query.order_by(EvaluationCycle.created_at.desc()).all()
    else:
        cycles = EvaluationCycle.query.filter(
            EvaluationCycle.team_id.in_(
                [tm.team_id for tm in TeamMember.query.filter_by(user_id=current_user.id).all()]
            )
        ).order_by(EvaluationCycle.created_at.desc()).all()
    my_evals = EvaluationResponse.query.filter_by(
        evaluated_id=current_user.id, is_self_eval=False
    ).order_by(EvaluationResponse.created_at.desc()).all()
    return render_template('evaluations.html', cycles=cycles, my_evals=my_evals)


@app.route('/evaluations/create-cycle', methods=['GET', 'POST'])
@login_required
@admin_required
def create_cycle():
    if request.method == 'POST':
        cycle = EvaluationCycle(
            name=request.form['name'],
            team_id=request.form['team_id'],
            period=request.form.get('period', 'monthly'),
            created_by=current_user.id
        )
        db.session.add(cycle)
        db.session.commit()
        audit('create_cycle', 'evaluations', f'Ciclo creado: {cycle.name}')
        flash(f'Ciclo "{cycle.name}" creado.', 'success')
        return redirect(url_for('evaluations_list'))
    return render_template('create_cycle.html', teams=Team.query.all())


@app.route('/evaluations/cycle/<int:cid>')
@login_required
@admin_required
def cycle_detail(cid):
    cycle = EvaluationCycle.query.get_or_404(cid)
    members = [tm.user for tm in TeamMember.query.filter_by(team_id=cycle.team_id).all()]
    admin_evals = {e.evaluated_id: e for e in EvaluationResponse.query.filter_by(cycle_id=cid, is_self_eval=False).all()}
    self_evals = {e.evaluated_id: e for e in EvaluationResponse.query.filter_by(cycle_id=cid, is_self_eval=True).all()}
    return render_template('cycle_detail.html', cycle=cycle, members=members,
                           admin_evals=admin_evals, self_evals=self_evals)


@app.route('/evaluations/cycle/<int:cid>/evaluate/<int:uid>', methods=['GET', 'POST'])
@login_required
@admin_required
def evaluate_user(cid, uid):
    cycle = EvaluationCycle.query.get_or_404(cid)
    evaluated = User.query.get_or_404(uid)
    self_eval = EvaluationResponse.query.filter_by(cycle_id=cid, evaluated_id=uid, is_self_eval=True).first()
    if request.method == 'POST':
        existing = EvaluationResponse.query.filter_by(cycle_id=cid, evaluated_id=uid, is_self_eval=False).first()
        if not existing:
            existing = EvaluationResponse(cycle_id=cid, evaluator_id=current_user.id,
                                          evaluated_id=uid, is_self_eval=False)
            db.session.add(existing)
        existing.score_deadlines = float(request.form['score_deadlines'])
        existing.score_quality = float(request.form['score_quality'])
        existing.score_participation = float(request.form['score_participation'])
        existing.score_collaboration = float(request.form['score_collaboration'])
        existing.comments = request.form.get('comments', '').strip()
        existing.calculate_final()
        db.session.commit()
        send_email(evaluated.email, f"Evaluación de Desempeño - {cycle.name}",
            f"<h2>Nueva Evaluación</h2><p>Hola {evaluated.username}, puntaje: {existing.final_score}/5.0</p>")
        audit('evaluate_user', 'evaluations', f'Evaluación de {evaluated.username} en {cycle.name}')
        flash(f'Evaluación de {evaluated.username} guardada y notificada.', 'success')
        return redirect(url_for('cycle_detail', cid=cid))
    return render_template('evaluate_user.html', cycle=cycle, evaluated=evaluated, self_eval=self_eval)


@app.route('/evaluations/cycle/<int:cid>/self-evaluate', methods=['GET', 'POST'])
@login_required
def self_evaluate(cid):
    cycle = EvaluationCycle.query.get_or_404(cid)
    if request.method == 'POST':
        existing = EvaluationResponse.query.filter_by(
            cycle_id=cid, evaluated_id=current_user.id, is_self_eval=True).first()
        if not existing:
            existing = EvaluationResponse(cycle_id=cid, evaluator_id=current_user.id,
                                          evaluated_id=current_user.id, is_self_eval=True)
            db.session.add(existing)
        existing.score_deadlines = float(request.form['score_deadlines'])
        existing.score_quality = float(request.form['score_quality'])
        existing.score_participation = float(request.form['score_participation'])
        existing.score_collaboration = float(request.form['score_collaboration'])
        existing.comments = request.form.get('comments', '').strip()
        existing.calculate_final()
        db.session.commit()
        audit('self_evaluate', 'evaluations', f'Auto-evaluación de {current_user.username} en {cycle.name}')
        flash('Auto-evaluación guardada.', 'success')
        return redirect(url_for('evaluations_list'))
    existing = EvaluationResponse.query.filter_by(
        cycle_id=cid, evaluated_id=current_user.id, is_self_eval=True).first()
    return render_template('self_evaluate.html', cycle=cycle, existing=existing)


# ──────────────────────────────────────────────────────────────────
#  LMS — CURSOS Y LECCIONES
# ──────────────────────────────────────────────────────────────────
@app.route('/courses')
@login_required
def courses_list():
    if current_user.is_admin():
        courses = Course.query.order_by(Course.created_at.desc()).all()
    else:
        team_ids = [tm.team_id for tm in TeamMember.query.filter_by(user_id=current_user.id).all()]
        courses = Course.query.filter(Course.team_id.in_(team_ids)).order_by(Course.created_at.desc()).all()
    my_enrollments = {e.course_id: e for e in Enrollment.query.filter_by(user_id=current_user.id).all()}
    return render_template('courses.html', courses=courses, my_enrollments=my_enrollments)


@app.route('/courses/create', methods=['GET', 'POST'])
@login_required
@admin_required
def create_course():
    if request.method == 'POST':
        course = Course(title=request.form['title'],
                        description=request.form.get('description', ''),
                        team_id=request.form['team_id'], created_by=current_user.id)
        db.session.add(course)
        db.session.commit()
        audit('create_course', 'lms', f'Curso creado: {course.title}')
        flash(f'Curso "{course.title}" creado.', 'success')
        return redirect(url_for('course_detail', cid=course.id))
    return render_template('create_course.html', teams=Team.query.all())


@app.route('/courses/<int:cid>')
@login_required
def course_detail(cid):
    course = Course.query.get_or_404(cid)
    enrollment = Enrollment.query.filter_by(course_id=cid, user_id=current_user.id).first()
    return render_template('course_detail.html', course=course, enrollment=enrollment)


@app.route('/courses/<int:cid>/add-lesson', methods=['GET', 'POST'])
@login_required
@admin_required
def add_lesson(cid):
    course = Course.query.get_or_404(cid)
    if request.method == 'POST':
        lesson = Lesson(
            course_id=course.id, title=request.form['title'],
            content=request.form.get('content', ''),
            order_num=course.total_lessons() + 1,
            quiz_question=request.form.get('quiz_question', '').strip(),
            quiz_option_a=request.form.get('quiz_option_a', '').strip(),
            quiz_option_b=request.form.get('quiz_option_b', '').strip(),
            quiz_option_c=request.form.get('quiz_option_c', '').strip(),
            quiz_correct=request.form.get('quiz_correct', 'a')
        )
        db.session.add(lesson)
        db.session.commit()
        enrolled_users = [e.user for e in course.enrollments]
        if enrolled_users:
            send_email([u.email for u in enrolled_users],
                f"Nueva lección en {course.title}",
                f"<h2>Nueva lección: {lesson.title}</h2><p>Disponible en WorkSphere LMS.</p>")
        audit('add_lesson', 'lms', f'Lección añadida: {lesson.title} al curso {course.title}')
        flash(f'Lección "{lesson.title}" agregada.', 'success')
        return redirect(url_for('course_detail', cid=cid))
    return render_template('add_lesson.html', course=course)


@app.route('/courses/<int:cid>/enroll', methods=['POST'])
@login_required
def enroll_course(cid):
    course = Course.query.get_or_404(cid)
    if not Enrollment.query.filter_by(course_id=cid, user_id=current_user.id).first():
        db.session.add(Enrollment(course_id=cid, user_id=current_user.id))
        db.session.commit()
        audit('enroll', 'lms', f'{current_user.username} inscrito en {course.title}')
        flash(f'Inscrito en "{course.title}".', 'success')
    return redirect(url_for('course_detail', cid=cid))


@app.route('/lessons/<int:lid>')
@login_required
def lesson_detail(lid):
    lesson = Lesson.query.get_or_404(lid)
    course = lesson.course
    enrollment = Enrollment.query.filter_by(course_id=course.id, user_id=current_user.id).first()
    if not enrollment:
        flash('Debes inscribirte al curso primero.', 'warning')
        return redirect(url_for('course_detail', cid=course.id))
    return render_template('lesson_detail.html', lesson=lesson, course=course, enrollment=enrollment)


@app.route('/lessons/<int:lid>/complete', methods=['POST'])
@login_required
def complete_lesson(lid):
    lesson = Lesson.query.get_or_404(lid)
    course = lesson.course
    enrollment = Enrollment.query.filter_by(course_id=course.id, user_id=current_user.id).first_or_404()
    if lesson.quiz_question:
        answer = request.form.get('quiz_answer', '')
        if answer != lesson.quiz_correct:
            flash('Respuesta incorrecta. Revisa el contenido e intenta de nuevo.', 'danger')
            return redirect(url_for('lesson_detail', lid=lid))
    ids = enrollment.completed_ids()
    if lesson.id not in ids:
        ids.append(lesson.id)
        enrollment.completed_lessons_csv = ','.join(str(i) for i in ids)
    if enrollment.progress_percent() == 100 and not enrollment.completed_at:
        enrollment.completed_at = datetime.utcnow()
        db.session.commit()
        send_email(current_user.email, f"Certificado: {course.title}",
            f"<h2>🎓 ¡Felicidades, {current_user.username}!</h2><p>Completaste el 100% de {course.title}.</p>")
        audit('complete_course', 'lms', f'{current_user.username} completó {course.title}')
        flash('¡Curso completado al 100%! Certificado enviado por email.', 'success')
    else:
        db.session.commit()
        flash('Lección completada.', 'success')
    return redirect(url_for('course_detail', cid=course.id))


# ──────────────────────────────────────────────────────────────────
#  PARTE 4 — ENCUESTAS
# ──────────────────────────────────────────────────────────────────
@app.route('/surveys')
@login_required
def surveys_list():
    if current_user.is_admin():
        surveys = Survey.query.order_by(Survey.created_at.desc()).all()
    else:
        team_ids = [tm.team_id for tm in TeamMember.query.filter_by(user_id=current_user.id).all()]
        surveys = Survey.query.filter(
            (Survey.team_id.in_(team_ids)) | (Survey.team_id == None),
            Survey.is_active == True
        ).order_by(Survey.created_at.desc()).all()

    # Cuáles ha respondido el usuario actual
    answered = set(
        r.survey_id for r in SurveyResponse.query.filter_by(user_id=current_user.id).all()
    )
    return render_template('surveys.html', surveys=surveys, answered=answered)


@app.route('/surveys/create', methods=['GET', 'POST'])
@login_required
@admin_required
def create_survey():
    if request.method == 'POST':
        survey = Survey(
            title=request.form['title'],
            description=request.form.get('description', ''),
            team_id=request.form.get('team_id') or None,
            created_by=current_user.id
        )
        db.session.add(survey)
        db.session.commit()

        # Preguntas enviadas dinámicamente desde el formulario
        texts = request.form.getlist('question_text')
        types = request.form.getlist('question_type')
        for i, text in enumerate(texts):
            text = text.strip()
            if text:
                q_type = types[i] if i < len(types) else 'scale'
                db.session.add(SurveyQuestion(
                    survey_id=survey.id, text=text,
                    question_type=q_type, order_num=i + 1
                ))
        db.session.commit()

        # Notificar por email a los miembros del equipo
        if survey.team_id:
            members = [tm.user for tm in TeamMember.query.filter_by(team_id=survey.team_id).all()]
            if members:
                send_email(
                    [u.email for u in members],
                    f"Nueva encuesta: {survey.title}",
                    f"<h2>Nueva encuesta disponible</h2>"
                    f"<p>Se ha publicado la encuesta <strong>{survey.title}</strong>.</p>"
                    f"<p>Ingresa a WorkSphere para responderla.</p>"
                )

        audit('create_survey', 'surveys', f'Encuesta creada: {survey.title}')
        flash(f'Encuesta "{survey.title}" creada y notificada.', 'success')
        return redirect(url_for('surveys_list'))
    return render_template('create_survey.html', teams=Team.query.all())


@app.route('/surveys/<int:sid>')
@login_required
def survey_detail(sid):
    survey = Survey.query.get_or_404(sid)
    # Respuestas del usuario actual
    my_answers = {r.question_id: r for r in
                  SurveyResponse.query.filter_by(survey_id=sid, user_id=current_user.id).all()}
    already_answered = len(my_answers) > 0

    # Estadísticas para admin
    stats = {}
    if current_user.is_admin():
        for q in survey.questions:
            if q.question_type == 'scale':
                answers = SurveyResponse.query.filter_by(question_id=q.id).all()
                vals = [r.scale_value for r in answers if r.scale_value]
                stats[q.id] = {
                    'count': len(vals),
                    'avg': round(sum(vals) / len(vals), 2) if vals else 0,
                    'dist': [vals.count(i) for i in range(1, 6)]
                }
            else:
                answers = SurveyResponse.query.filter_by(question_id=q.id).all()
                stats[q.id] = {
                    'count': len(answers),
                    'texts': [r.text_value for r in answers if r.text_value][:10]
                }

    return render_template('survey_detail.html', survey=survey,
                           my_answers=my_answers, already_answered=already_answered,
                           stats=stats)


@app.route('/surveys/<int:sid>/respond', methods=['POST'])
@login_required
def respond_survey(sid):
    survey = Survey.query.get_or_404(sid)
    if not survey.is_active:
        flash('Esta encuesta ya no está activa.', 'warning')
        return redirect(url_for('surveys_list'))

    already = SurveyResponse.query.filter_by(survey_id=sid, user_id=current_user.id).first()
    if already:
        flash('Ya respondiste esta encuesta.', 'warning')
        return redirect(url_for('survey_detail', sid=sid))

    for q in survey.questions:
        if q.question_type == 'scale':
            val = request.form.get(f'q_{q.id}')
            if val:
                db.session.add(SurveyResponse(
                    survey_id=sid, question_id=q.id,
                    user_id=current_user.id, scale_value=int(val)
                ))
        else:
            val = request.form.get(f'q_{q.id}', '').strip()
            if val:
                db.session.add(SurveyResponse(
                    survey_id=sid, question_id=q.id,
                    user_id=current_user.id, text_value=val
                ))
    db.session.commit()
    audit('respond_survey', 'surveys', f'{current_user.username} respondió encuesta: {survey.title}')
    flash('¡Gracias por responder la encuesta!', 'success')
    return redirect(url_for('surveys_list'))


@app.route('/surveys/<int:sid>/toggle', methods=['POST'])
@login_required
@admin_required
def toggle_survey(sid):
    survey = Survey.query.get_or_404(sid)
    survey.is_active = not survey.is_active
    db.session.commit()
    status = 'activada' if survey.is_active else 'desactivada'
    audit('toggle_survey', 'surveys', f'Encuesta {status}: {survey.title}')
    flash(f'Encuesta {status}.', 'success')
    return redirect(url_for('surveys_list'))


# ──────────────────────────────────────────────────────────────────
#  PARTE 4 — BÚSQUEDA GLOBAL (Solo SuperAdmin)
# ──────────────────────────────────────────────────────────────────
@app.route('/search')
@login_required
@superadmin_required
def global_search():
    q = request.args.get('q', '').strip()
    results = {'users': [], 'tasks': [], 'projects': [], 'teams': [],
               'courses': [], 'surveys': [], 'documents': []}

    if q and len(q) >= 2:
        like = f'%{q}%'
        results['users'] = User.query.filter(
            (User.username.ilike(like)) | (User.email.ilike(like))).limit(10).all()
        results['tasks'] = Task.query.filter(
            (Task.title.ilike(like)) | (Task.description.ilike(like))).limit(10).all()
        results['projects'] = Project.query.filter(
            (Project.name.ilike(like)) | (Project.description.ilike(like))).limit(10).all()
        results['teams'] = Team.query.filter(
            (Team.name.ilike(like)) | (Team.description.ilike(like))).limit(10).all()
        results['courses'] = Course.query.filter(
            (Course.title.ilike(like)) | (Course.description.ilike(like))).limit(10).all()
        results['surveys'] = Survey.query.filter(
            Survey.title.ilike(like)).limit(10).all()
        results['documents'] = Document.query.filter(
            Document.name.ilike(like)).limit(10).all()

        total = sum(len(v) for v in results.values())
        if q:
            audit('global_search', 'search', f'Búsqueda global: "{q}" ({total} resultados)')

    return render_template('search.html', q=q, results=results)


# ──────────────────────────────────────────────────────────────────
#  PARTE 4 — AUDITORÍA (Solo SuperAdmin)
# ──────────────────────────────────────────────────────────────────
@app.route('/audit')
@login_required
@superadmin_required
def audit_log():
    page = request.args.get('page', 1, type=int)
    module_f = request.args.get('module', '')
    user_f = request.args.get('user_id', '', type=str)

    q = AuditLog.query
    if module_f:
        q = q.filter_by(module=module_f)
    if user_f:
        q = q.filter_by(user_id=int(user_f))

    logs = q.order_by(AuditLog.created_at.desc()).limit(200).all()
    modules = db.session.query(AuditLog.module).distinct().all()
    users = User.query.all()
    return render_template('audit.html', logs=logs, modules=[m[0] for m in modules],
                           users=users, module_f=module_f, user_f=user_f)


# ──────────────────────────────────────────────────────────────────
#  DATOS DEMO + ARRANQUE
# ──────────────────────────────────────────────────────────────────
def seed_data():
    if User.query.first():
        return

    su = User(username='superadmin', email='superadmin@ws.com', role='superadmin')
    su.set_password('super123')
    adm = User(username='admin', email='admin@ws.com', role='admin')
    adm.set_password('admin123')
    u1 = User(username='juan', email='juan@ws.com', role='user')
    u1.set_password('user123')
    u2 = User(username='maria', email='maria@ws.com', role='user')
    u2.set_password('user123')
    db.session.add_all([su, adm, u1, u2])
    db.session.commit()

    team = Team(name='Equipo Tecnología', description='Desarrollo de producto')
    db.session.add(team)
    db.session.commit()

    for u in (adm, u1, u2):
        db.session.add(TeamMember(user_id=u.id, team_id=team.id))
    db.session.commit()

    today = date.today()
    proj = Project(name='WorkSphere App',
                   description='Plataforma de gestión empresarial',
                   team_id=team.id,
                   start_date=today,
                   end_date=today + timedelta(days=60))
    db.session.add(proj)
    db.session.commit()

    demo_tasks = [
        ('Diseñar interfaz de login', 'Wireframes y prototipo visual', 'completed', 'high', u2.id, 0, 7),
        ('Implementar autenticación', 'Sistema de login, registro y roles', 'in_progress', 'high', u1.id, 5, 15),
        ('CRUD de tareas', 'Crear, editar, eliminar y filtrar tareas', 'pending', 'high', u1.id, 10, 20),
        ('Dashboard con gráficos', 'Estadísticas con Chart.js', 'pending', 'medium', u2.id, 12, 25),
        ('Sistema de notificaciones', 'Alertas por email (SMTP)', 'pending', 'medium', u1.id, 15, 35),
        ('Documentación técnica', 'Manual de usuario y despliegue', 'pending', 'low', u2.id, 20, 45),
    ]
    for title, desc, status, prio, uid, start_d, end_d in demo_tasks:
        db.session.add(Task(
            title=title, description=desc, status=status, priority=prio,
            project_id=proj.id, assigned_to=uid,
            start_date=today + timedelta(days=start_d),
            due_date=today + timedelta(days=end_d)
        ))
    db.session.commit()

    # Ciclo de evaluación demo
    cycle = EvaluationCycle(name='Q1 2026', team_id=team.id, period='quarterly', created_by=adm.id)
    db.session.add(cycle)
    db.session.commit()

    # Curso demo
    course = Course(title='Introducción a Flask', description='Fundamentos del framework Flask',
                    team_id=team.id, created_by=adm.id)
    db.session.add(course)
    db.session.commit()
    db.session.add(Lesson(course_id=course.id, title='¿Qué es Flask?', order_num=1,
        content='Flask es un microframework de Python para crear aplicaciones web.'))
    db.session.add(Lesson(course_id=course.id, title='Rutas y vistas', order_num=2,
        content='Las rutas se definen con @app.route().',
        quiz_question='¿Qué decorador define una ruta en Flask?',
        quiz_option_a='@app.route()', quiz_option_b='@app.view()', quiz_option_c='@app.path()',
        quiz_correct='a'))
    db.session.commit()
    db.session.add(Enrollment(course_id=course.id, user_id=u1.id))
    db.session.commit()

    # Encuesta demo (PARTE 4)
    survey = Survey(title='Satisfacción del equipo Q1 2026',
                    description='Encuesta de satisfacción y clima laboral del equipo',
                    team_id=team.id, created_by=adm.id)
    db.session.add(survey)
    db.session.commit()
    questions_demo = [
        ('¿Cómo calificarías el ambiente de trabajo del equipo?', 'scale'),
        ('¿Las herramientas y recursos disponibles son suficientes?', 'scale'),
        ('¿Cómo evalúas la comunicación dentro del equipo?', 'scale'),
        ('¿Qué mejorarías del proceso de trabajo actual?', 'text'),
    ]
    for i, (text, qtype) in enumerate(questions_demo):
        db.session.add(SurveyQuestion(survey_id=survey.id, text=text,
                                       question_type=qtype, order_num=i+1))
    db.session.commit()

    # Logs de auditoría demo
    for action, module, desc in [
        ('create_project', 'projects', 'Proyecto WorkSphere App creado'),
        ('create_team', 'teams', 'Equipo Tecnología creado'),
        ('create_course', 'lms', 'Curso Introducción a Flask creado'),
        ('create_survey', 'surveys', 'Encuesta de satisfacción creada'),
    ]:
        db.session.add(AuditLog(user_id=adm.id, action=action, module=module,
                                description=desc, ip_address='127.0.0.1'))
    db.session.commit()

    print("✅ Datos de demostración (Parte 4) insertados.")


if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        seed_data()

    print("\n" + "=" * 55)
    print("  WorkSphere — PARTE 4 COMPLETA")
    print("  URL: http://127.0.0.1:5000")
    print("-" * 55)
    print("  SuperAdmin : superadmin@ws.com / super123")
    print("  Admin      : admin@ws.com      / admin123")
    print("  Usuario    : juan@ws.com        / user123")
    print("  Usuario    : maria@ws.com       / user123")
    print("-" * 55)
    print("  Parte 4 — Módulos nuevos:")
    print("  /surveys      → Encuestas")
    print("  /search       → Búsqueda Global (SuperAdmin)")
    print("  /audit        → Log de Auditoría (SuperAdmin)")
    print("  /projects/<id>/gantt → Diagrama de Gantt")
    print("=" * 55 + "\n")

    app.run(debug=True, host='127.0.0.1', port=5000)
