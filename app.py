from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime, date
import os, json

app = Flask(__name__)
app.secret_key = 'tripzo-secret-key-2025'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///tripzo.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 10 * 1024 * 1024

db = SQLAlchemy(app)

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'pdf'}

# ─────────────────────────────── MODELS ──────────────────────────────── #

class User(db.Model):
    id          = db.Column(db.Integer, primary_key=True)
    first_name  = db.Column(db.String(80))
    last_name   = db.Column(db.String(80))
    email       = db.Column(db.String(120), unique=True, nullable=False)
    phone       = db.Column(db.String(30))
    dob         = db.Column(db.String(20))
    university  = db.Column(db.String(200))
    course      = db.Column(db.String(80))
    password    = db.Column(db.String(200))
    card_file   = db.Column(db.String(200))
    role        = db.Column(db.String(20), default='student')   # student | admin
    status      = db.Column(db.String(20), default='pending')   # pending | approved | rejected
    created_at  = db.Column(db.DateTime, default=datetime.utcnow)
    trips_created = db.relationship('Trip', backref='organizer', lazy=True)
    participations = db.relationship('Participant', backref='user', lazy=True)
    notifications  = db.relationship('Notification', backref='user', lazy=True)

class Trip(db.Model):
    id          = db.Column(db.Integer, primary_key=True)
    city        = db.Column(db.String(100))
    description = db.Column(db.Text)
    date_from   = db.Column(db.String(20))
    date_to     = db.Column(db.String(20))
    max_people  = db.Column(db.Integer, default=15)
    cost        = db.Column(db.Integer, default=0)
    status      = db.Column(db.String(20), default='open')   # open | closed | cancelled
    organizer_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at  = db.Column(db.DateTime, default=datetime.utcnow)
    participants = db.relationship('Participant', backref='trip', lazy=True, cascade='all, delete-orphan')

class Participant(db.Model):
    id       = db.Column(db.Integer, primary_key=True)
    trip_id  = db.Column(db.Integer, db.ForeignKey('trip.id'))
    user_id  = db.Column(db.Integer, db.ForeignKey('user.id'))
    joined_at = db.Column(db.DateTime, default=datetime.utcnow)

class Notification(db.Model):
    id         = db.Column(db.Integer, primary_key=True)
    user_id    = db.Column(db.Integer, db.ForeignKey('user.id'))
    icon       = db.Column(db.String(10), default='🔔')
    message    = db.Column(db.Text)
    is_read    = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

# ─────────────────────────────── HELPERS ──────────────────────────────── #

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def current_user():
    uid = session.get('user_id')
    if uid:
        return User.query.get(uid)
    return None

def login_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get('user_id'):
            flash('Zəhmət olmasa daxil olun.', 'error')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def admin_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        u = current_user()
        if not u or u.role != 'admin':
            flash('Admin icazəsi tələb olunur.', 'error')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def student_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        u = current_user()
        if not u or u.role != 'student':
            return redirect(url_for('login'))
        if u.status != 'approved':
            flash('Hesabınız hələ təsdiqlənməyib.', 'error')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

CITY_EMOJI = {
    'Bakı':'🏙️','Şəki':'🏔️','Quba':'⛰️','Lənkəran':'🌿','Gəncə':'🏛️',
    'Şuşa':'🌄','Naxçıvan':'🌊','İsmayıllı':'🏞️','Qəbələ':'🎡','Ağdaş':'🌾',
    'Mingəçevir':'💧','Şamaxı':'🌙','Zaqatala':'🌲','Balakən':'🍃'
}

app.jinja_env.globals['CITY_EMOJI'] = CITY_EMOJI

# ─────────────────────────────── AUTH ROUTES ──────────────────────────── #

@app.route('/')
def index():
    approved_count = User.query.filter_by(role='student', status='approved').count()
    trip_count = Trip.query.filter_by(status='open').count()
    recent_trips = Trip.query.filter_by(status='open').order_by(Trip.created_at.desc()).limit(3).all()
    return render_template('index.html', approved_count=approved_count,
                           trip_count=trip_count, recent_trips=recent_trips,
                           city_emoji=CITY_EMOJI, user=current_user())

@app.route('/uploads/<path:filename>')
@admin_required
def uploaded_file(filename):
    upload_dir = os.path.join(app.root_path, app.config['UPLOAD_FOLDER'])
    return send_from_directory(upload_dir, filename)

@app.route('/register', methods=['GET','POST'])
def register():
    if request.method == 'POST':
        first = request.form.get('first_name','').strip()
        last  = request.form.get('last_name','').strip()
        email = request.form.get('email','').strip().lower()
        phone = request.form.get('phone','').strip()
        dob   = request.form.get('dob','').strip()
        uni   = request.form.get('university','').strip()
        course= request.form.get('course','').strip()
        pwd   = request.form.get('password','').strip()

        errors = []
        if not all([first,last,email,phone,dob,uni,course,pwd]):
            errors.append('Bütün sahələri doldurun.')
        if User.query.filter_by(email=email).first():
            errors.append('Bu email artıq qeydiyyatdadır.')
        if len(pwd) < 6:
            errors.append('Şifrə ən az 6 simvol olmalıdır.')

        card_filename = None
        if 'card_file' not in request.files or request.files['card_file'].filename == '':
            errors.append('Tələbə kartı yükləyin.')
        else:
            f = request.files['card_file']
            if not allowed_file(f.filename):
                errors.append('Yalnız JPG, PNG və ya PDF formatı qəbul edilir.')
            else:
                card_filename = secure_filename(f'card_{email}_{f.filename}')
                f.save(os.path.join(app.config['UPLOAD_FOLDER'], card_filename))

        if errors:
            for e in errors:
                flash(e, 'error')
            return render_template('register.html', user=None)

        user = User(first_name=first, last_name=last, email=email,
                    phone=phone, dob=dob, university=uni, course=course,
                    password=generate_password_hash(pwd), card_file=card_filename,
                    role='student', status='pending')
        db.session.add(user)
        db.session.commit()
        flash('Qeydiyyat tamamlandı! Admin təsdiqini gözləyin.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html', user=None)

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email','').strip().lower()
        pwd   = request.form.get('password','').strip()
        user  = User.query.filter_by(email=email).first()
        if not user or not check_password_hash(user.password, pwd):
            flash('Email və ya şifrə yanlışdır.', 'error')
            return render_template('login.html', user=None)
        if user.role == 'admin':
            session['user_id'] = user.id
            return redirect(url_for('admin_dashboard'))
        if user.status == 'pending':
            flash('Hesabınız hələ admin tərəfindən təsdiqlənməyib. Gözləyin.', 'warning')
            return render_template('login.html', user=None)
        if user.status == 'rejected':
            flash('Müraciətiniz rədd edildi. Ətraflı məlumat üçün adminlə əlaqə saxlayın.', 'error')
            return render_template('login.html', user=None)
        session['user_id'] = user.id
        return redirect(url_for('student_dashboard'))
    return render_template('login.html', user=None)

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

# ──────────────────────────── STUDENT ROUTES ──────────────────────────── #

@app.route('/dashboard')
@student_required
def student_dashboard():
    u = current_user()
    trips = Trip.query.filter_by(status='open').order_by(Trip.created_at.desc()).all()
    unread = Notification.query.filter_by(user_id=u.id, is_read=False).count()
    return render_template('student/dashboard.html', user=u, trips=trips,
                           city_emoji=CITY_EMOJI, unread=unread, active='discover')

@app.route('/dashboard/my-trips')
@student_required
def my_trips():
    u = current_user()
    organized = Trip.query.filter_by(organizer_id=u.id).order_by(Trip.created_at.desc()).all()
    joined_parts = Participant.query.filter_by(user_id=u.id).all()
    joined_ids = [p.trip_id for p in joined_parts]
    joined = Trip.query.filter(Trip.id.in_(joined_ids), Trip.organizer_id != u.id).all()
    unread = Notification.query.filter_by(user_id=u.id, is_read=False).count()
    return render_template('student/my_trips.html', user=u, organized=organized,
                           joined=joined, city_emoji=CITY_EMOJI, unread=unread, active='mytrips')

@app.route('/dashboard/explore')
@student_required
def explore():
    u = current_user()
    city = request.args.get('city','')
    q    = request.args.get('q','')
    trips = Trip.query.filter_by(status='open')
    if city:
        trips = trips.filter_by(city=city)
    trips = trips.order_by(Trip.created_at.desc()).all()
    if q:
        trips = [t for t in trips if q.lower() in t.city.lower() or
                 q.lower() in (t.organizer.first_name+' '+t.organizer.last_name).lower()]
    my_parts = {p.trip_id for p in Participant.query.filter_by(user_id=u.id).all()}
    unread = Notification.query.filter_by(user_id=u.id, is_read=False).count()
    return render_template('student/explore.html', user=u, trips=trips,
                           city_emoji=CITY_EMOJI, my_parts=my_parts,
                           cities=list(CITY_EMOJI.keys()), selected_city=city,
                           q=q, unread=unread, active='explore')

@app.route('/dashboard/profile')
@student_required
def profile():
    u = current_user()
    total_trips = len(u.participations) + len(u.trips_created)
    unread = Notification.query.filter_by(user_id=u.id, is_read=False).count()
    return render_template('student/profile.html', user=u, total_trips=total_trips,
                           unread=unread, active='profile')

@app.route('/dashboard/notifications')
@student_required
def notifications():
    u = current_user()
    notifs = Notification.query.filter_by(user_id=u.id).order_by(Notification.created_at.desc()).all()
    Notification.query.filter_by(user_id=u.id, is_read=False).update({'is_read': True})
    db.session.commit()
    return render_template('student/notifications.html', user=u,
                           notifs=notifs, unread=0, active='notifications')

@app.route('/trip/<int:trip_id>')
@student_required
def trip_detail(trip_id):
    u = current_user()
    trip = Trip.query.get_or_404(trip_id)
    is_joined = Participant.query.filter_by(trip_id=trip_id, user_id=u.id).first() is not None
    is_org    = trip.organizer_id == u.id
    is_full   = len(trip.participants) >= trip.max_people
    unread    = Notification.query.filter_by(user_id=u.id, is_read=False).count()
    return render_template('student/trip_detail.html', user=u, trip=trip,
                           is_joined=is_joined, is_org=is_org, is_full=is_full,
                           city_emoji=CITY_EMOJI, unread=unread, active='discover')

@app.route('/trip/create', methods=['GET','POST'])
@student_required
def create_trip():
    u = current_user()
    if request.method == 'POST':
        city  = request.form.get('city','').strip()
        desc  = request.form.get('description','').strip()
        dfrom = request.form.get('date_from','').strip()
        dto   = request.form.get('date_to','').strip()
        maxp  = int(request.form.get('max_people') or 15)
        cost  = int(request.form.get('cost') or 0)
        if not all([city, desc, dfrom, dto]):
            flash('Bütün sahələri doldurun.', 'error')
            return render_template('student/create_trip.html', user=u,
                                   cities=list(CITY_EMOJI.keys()), city_emoji=CITY_EMOJI, unread=0, active='create')
        trip = Trip(city=city, description=desc, date_from=dfrom, date_to=dto,
                    max_people=maxp, cost=cost, organizer_id=u.id)
        db.session.add(trip)
        db.session.flush()
        part = Participant(trip_id=trip.id, user_id=u.id)
        db.session.add(part)
        db.session.commit()
        flash(f'{city} şəhərinə səfər yaradıldı!', 'success')
        return redirect(url_for('my_trips'))
    unread = Notification.query.filter_by(user_id=u.id, is_read=False).count()
    return render_template('student/create_trip.html', user=u,
                           cities=list(CITY_EMOJI.keys()), city_emoji=CITY_EMOJI, unread=unread, active='create')

@app.route('/trip/<int:trip_id>/join', methods=['POST'])
@student_required
def join_trip(trip_id):
    u    = current_user()
    trip = Trip.query.get_or_404(trip_id)
    if Participant.query.filter_by(trip_id=trip_id, user_id=u.id).first():
        flash('Artıq bu səfərə qoşulmusunuz.', 'info')
        return redirect(url_for('trip_detail', trip_id=trip_id))
    if len(trip.participants) >= trip.max_people:
        flash('Səfər doludur.', 'error')
        return redirect(url_for('trip_detail', trip_id=trip_id))
    db.session.add(Participant(trip_id=trip_id, user_id=u.id))
    # notify organizer
    db.session.add(Notification(user_id=trip.organizer_id, icon='👋',
        message=f'{u.first_name} {u.last_name} {trip.city} səfərinə qoşuldu!'))
    db.session.commit()
    flash(f'{trip.city} səfərinə qoşuldunuz! 🎉', 'success')
    return redirect(url_for('trip_detail', trip_id=trip_id))

@app.route('/trip/<int:trip_id>/leave', methods=['POST'])
@student_required
def leave_trip(trip_id):
    u = current_user()
    p = Participant.query.filter_by(trip_id=trip_id, user_id=u.id).first()
    if p:
        db.session.delete(p)
        db.session.commit()
        flash('Səfərdən ayrıldınız.', 'info')
    return redirect(url_for('trip_detail', trip_id=trip_id))

@app.route('/trip/<int:trip_id>/delete', methods=['POST'])
@student_required
def delete_trip(trip_id):
    u    = current_user()
    trip = Trip.query.get_or_404(trip_id)
    if trip.organizer_id != u.id:
        flash('İcazəniz yoxdur.', 'error')
        return redirect(url_for('my_trips'))
    db.session.delete(trip)
    db.session.commit()
    flash('Səfər silindi.', 'info')
    return redirect(url_for('my_trips'))

# ──────────────────────────── ADMIN ROUTES ──────────────────────────── #

@app.route('/admin')
@admin_required
def admin_dashboard():
    u = current_user()
    pending  = User.query.filter_by(role='student', status='pending').count()
    approved = User.query.filter_by(role='student', status='approved').count()
    rejected = User.query.filter_by(role='student', status='rejected').count()
    trips    = Trip.query.count()
    parts    = Participant.query.count()
    recent_students = User.query.filter_by(role='student').order_by(User.created_at.desc()).limit(5).all()
    recent_trips    = Trip.query.order_by(Trip.created_at.desc()).limit(5).all()
    return render_template('admin/dashboard.html', user=u,
                           pending=pending, approved=approved, rejected=rejected,
                           trips=trips, parts=parts, city_emoji=CITY_EMOJI,
                           recent_students=recent_students, recent_trips=recent_trips,
                           active='overview')

@app.route('/admin/pending')
@admin_required
def admin_pending():
    u = current_user()
    students = User.query.filter_by(role='student', status='pending').order_by(User.created_at.desc()).all()
    return render_template('admin/pending.html', user=u, students=students,
                           pending_count=len(students), active='pending')

@app.route('/admin/students')
@admin_required
def admin_students():
    u = current_user()
    status = request.args.get('status', '')
    q = User.query.filter_by(role='student')
    if status:
        q = q.filter_by(status=status)
    students = q.order_by(User.created_at.desc()).all()
    pending_count = User.query.filter_by(role='student', status='pending').count()
    return render_template('admin/students.html', user=u, students=students,
                           pending_count=pending_count, selected_status=status, active='students')

@app.route('/admin/trips')
@admin_required
def admin_trips():
    u = current_user()
    trips = Trip.query.order_by(Trip.created_at.desc()).all()
    pending_count = User.query.filter_by(role='student', status='pending').count()
    return render_template('admin/trips.html', user=u, trips=trips,
                           city_emoji=CITY_EMOJI, pending_count=pending_count, active='trips')

@app.route('/admin/student/<int:student_id>')
@admin_required
def admin_student_detail(student_id):
    u = current_user()
    s = User.query.get_or_404(student_id)
    pending_count = User.query.filter_by(role='student', status='pending').count()
    return render_template('admin/student_detail.html', user=u, student=s,
                           pending_count=pending_count, city_emoji=CITY_EMOJI, active='students')

@app.route('/admin/approve/<int:student_id>', methods=['POST'])
@admin_required
def approve_student(student_id):
    s = User.query.get_or_404(student_id)
    s.status = 'approved'
    db.session.add(Notification(user_id=s.id, icon='✅',
        message='Qeydiyyatınız admin tərəfindən təsdiqləndi! İndi daxil olub səfərlərə qoşula bilərsiniz.'))
    db.session.commit()
    flash(f'{s.first_name} {s.last_name} təsdiqləndi.', 'success')
    return redirect(request.referrer or url_for('admin_pending'))

@app.route('/admin/reject/<int:student_id>', methods=['POST'])
@admin_required
def reject_student(student_id):
    s = User.query.get_or_404(student_id)
    s.status = 'rejected'
    db.session.add(Notification(user_id=s.id, icon='❌',
        message='Qeydiyyat müraciətiniz rədd edildi. Ətraflı məlumat üçün adminlə əlaqə saxlayın.'))
    db.session.commit()
    flash(f'{s.first_name} {s.last_name} rədd edildi.', 'error')
    return redirect(request.referrer or url_for('admin_pending'))

@app.route('/admin/trip/<int:trip_id>/delete', methods=['POST'])
@admin_required
def admin_delete_trip(trip_id):
    trip = Trip.query.get_or_404(trip_id)
    db.session.delete(trip)
    db.session.commit()
    flash('Səfər silindi.', 'info')
    return redirect(url_for('admin_trips'))

# ─────────────────────────────── SEED & RUN ──────────────────────────── #

def seed():
    if User.query.filter_by(role='admin').first():
        return
    admin = User(first_name='Admin', last_name='Tripzo',
                 email='admin@tripzo.az',
                 password=generate_password_hash('admin123'),
                 role='admin', status='approved')
    db.session.add(admin)

    s1 = User(first_name='Aysel', last_name='Hüseynova',
              email='aysel@bdu.edu.az', phone='+994 50 111 22 33',
              dob='2002-04-15', university='Bakı Dövlət Universiteti (BDU)',
              course='3-cü kurs (Bakalavr)',
              password=generate_password_hash('123456'),
              card_file='sample.jpg', role='student', status='approved')
    s2 = User(first_name='Rauf', last_name='Əliyev',
              email='rauf@unec.edu.az', phone='+994 55 222 33 44',
              dob='2001-11-20', university='UNEC',
              course='4-cü kurs (Bakalavr)',
              password=generate_password_hash('123456'),
              card_file='sample.jpg', role='student', status='approved')
    s3 = User(first_name='Nigar', last_name='Qasımova',
              email='nigar@aztu.edu.az', phone='+994 51 333 44 55',
              dob='2003-07-08', university='AzTU',
              course='2-ci kurs (Bakalavr)',
              password=generate_password_hash('123456'),
              card_file='sample.jpg', role='student', status='pending')
    db.session.add_all([s1, s2, s3])
    db.session.flush()

    t1 = Trip(city='Şəki', organizer_id=s1.id,
              description='Şəki Xan Sarayı, karvan-saray, yerli sənətkarlıq bazarı. Tarix sevənlər üçün mükəmməl!',
              date_from='2025-04-12', date_to='2025-04-14', max_people=12, cost=95)
    t2 = Trip(city='Quba', organizer_id=s2.id,
              description='Quba rayonu — Qırmızı Qəsəbə və Xudat alma bağları. Tarixi ekskursiya!',
              date_from='2025-04-20', date_to='2025-04-21', max_people=8, cost=60)
    t3 = Trip(city='Lənkəran', organizer_id=s1.id,
              description='Hirkan Milli Parkı, Lerik dağ kəndləri, subtropik mətbəx. 3 günlük möhtəşəm səfər!',
              date_from='2025-05-03', date_to='2025-05-05', max_people=15, cost=110)
    db.session.add_all([t1, t2, t3])
    db.session.flush()

    db.session.add(Participant(trip_id=t1.id, user_id=s1.id))
    db.session.add(Participant(trip_id=t1.id, user_id=s2.id))
    db.session.add(Participant(trip_id=t2.id, user_id=s2.id))
    db.session.add(Participant(trip_id=t3.id, user_id=s1.id))

    db.session.add(Notification(user_id=s1.id, icon='✅',
        message='Xoş gəldiniz! Hesabınız təsdiqləndi. Səfərləri kəşf edin!'))
    db.session.add(Notification(user_id=s2.id, icon='✅',
        message='Xoş gəldiniz! Hesabınız təsdiqləndi. Səfərləri kəşf edin!'))
    db.session.commit()

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        seed()
    app.run(debug=True, port=5000)
