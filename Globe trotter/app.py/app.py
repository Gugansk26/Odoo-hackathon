import os
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from sqlalchemy import text
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = os.path.dirname(os.path.dirname(__file__))
TEMPLATE_DIR = os.path.join(BASE_DIR, 'templates')
STATIC_DIR = os.path.join(BASE_DIR, 'static')

app = Flask(__name__, template_folder=TEMPLATE_DIR, static_folder=STATIC_DIR)
app.config['SECRET_KEY'] = 'globetrotter_secret_key_123'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///globetrotter.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password = db.Column(db.String(150), nullable=False)
    is_admin = db.Column(db.Boolean, default=False)
    trips = db.relationship('Trip', backref='author', lazy=True)

class Trip(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    destination = db.Column(db.String(100), nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    is_public = db.Column(db.Boolean, default=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    estimated_budget = db.Column(db.Float, nullable=True, default=0.0)
    sections = db.relationship('TripSection', backref='trip', lazy=True, cascade="all, delete-orphan")
    stops = db.relationship('Stop', backref='trip', lazy=True, cascade="all, delete-orphan")

class TripSection(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    trip_id = db.Column(db.Integer, db.ForeignKey('trip.id'), nullable=False)
    title = db.Column(db.String(100), nullable=False)
    activity = db.Column(db.Text, nullable=False)
    budget = db.Column(db.Float, default=0.0)
    date = db.Column(db.Date, nullable=True)


# --- Models for multi-city itineraries ---
class City(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    country = db.Column(db.String(150), nullable=True)
    cost_index = db.Column(db.Float, default=1.0)
    popularity = db.Column(db.Integer, default=0)

class Stop(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    trip_id = db.Column(db.Integer, db.ForeignKey('trip.id'), nullable=False)
    city_id = db.Column(db.Integer, db.ForeignKey('city.id'), nullable=False)
    arrival = db.Column(db.Date, nullable=True)
    depart = db.Column(db.Date, nullable=True)
    ord = db.Column(db.Integer, default=0)
    city = db.relationship('City')
    activities = db.relationship('Activity', backref='stop', lazy=True, cascade="all, delete-orphan")

class Activity(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    stop_id = db.Column(db.Integer, db.ForeignKey('stop.id'), nullable=False)
    title = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text, nullable=True)
    cost = db.Column(db.Float, default=0.0)
    duration_hours = db.Column(db.Float, default=1.0)
    category = db.Column(db.String(100), nullable=True)

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        user = User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password, password):
            login_user(user)
            return redirect(url_for('dashboard'))
        flash('Invalid credentials')
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        email = request.form.get('email')
        username = request.form.get('username')
        password = request.form.get('password')
        if User.query.filter_by(email=email).first():
            flash('Email already exists')
            return redirect(url_for('register'))
        hashed_pw = generate_password_hash(password, method='pbkdf2:sha256')
        new_user = User(email=email, username=username, password=hashed_pw)
        if User.query.count() == 0: new_user.is_admin = True
        db.session.add(new_user)
        db.session.commit()
        login_user(new_user)
        return redirect(url_for('dashboard'))
    return render_template('register.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

@app.route('/')
@login_required
def dashboard():
    user_trips = Trip.query.filter_by(user_id=current_user.id).order_by(Trip.start_date.desc()).limit(3).all()
    return render_template('dashboard.html', trips=user_trips)

@app.route('/create_trip', methods=['GET', 'POST'])
@login_required
def create_trip():
    if request.method == 'POST':
        name = request.form.get('name')
        dest = request.form.get('destination')
        start = datetime.strptime(request.form.get('start_date'), '%Y-%m-%d').date()
        end = datetime.strptime(request.form.get('end_date'), '%Y-%m-%d').date()
        is_public = True if request.form.get('is_public') else False
        estimated_budget = float(request.form.get('estimated_budget') or 0)
        new_trip = Trip(name=name, destination=dest, start_date=start, end_date=end, is_public=is_public, estimated_budget=estimated_budget, author=current_user)
        db.session.add(new_trip)
        db.session.commit()
        return redirect(url_for('view_trip', trip_id=new_trip.id))
    return render_template('create_trip.html')

@app.route('/trip/<int:trip_id>')
def view_trip(trip_id):
    trip = Trip.query.get_or_404(trip_id)
    if not trip.is_public and (not current_user.is_authenticated or trip.author != current_user):
        flash("You do not have permission to view this trip.")
        return redirect(url_for('dashboard'))
    # compute total cost including TripSections and per-stop Activities
    section_cost = sum((s.budget or 0) for s in trip.sections)
    activity_cost = 0.0
    for stop in trip.stops:
        for a in stop.activities:
            activity_cost += (a.cost or 0)
    total_cost = section_cost + activity_cost
    # compute budget status if estimated_budget provided
    budget_status = None
    if trip.estimated_budget and trip.estimated_budget > 0:
        diff = trip.estimated_budget - total_cost
        if diff < 0:
            budget_status = {'status': 'over', 'amount': abs(diff)}
        else:
            budget_status = {'status': 'under', 'amount': diff}
    return render_template('trip_view.html', trip=trip, total_cost=total_cost, budget_status=budget_status,
                           section_cost=section_cost, activity_cost=activity_cost)


@app.route('/public/trip/<int:trip_id>')
def public_trip(trip_id):
    trip = Trip.query.get_or_404(trip_id)
    if not trip.is_public:
        flash('This trip is not public.')
        return redirect(url_for('dashboard'))
    # reuse view logic but render read-only
    section_cost = sum((s.budget or 0) for s in trip.sections)
    activity_cost = sum((a.cost or 0) for s in trip.stops for a in s.activities)
    total_cost = section_cost + activity_cost
    return render_template('trip_view.html', trip=trip, total_cost=total_cost, budget_status=None,
                           section_cost=section_cost, activity_cost=activity_cost, read_only=True)

@app.route('/trip/<int:trip_id>/add_section', methods=['POST'])
@login_required
def add_section(trip_id):
    trip = Trip.query.get_or_404(trip_id)
    if trip.author != current_user: return "Unauthorized", 403
    title = request.form.get('title')
    activity = request.form.get('activity')
    budget = float(request.form.get('budget') or 0)
    date = datetime.strptime(request.form.get('date'), '%Y-%m-%d').date()
    new_section = TripSection(trip_id=trip.id, title=title, activity=activity, budget=budget, date=date)
    db.session.add(new_section)
    db.session.commit()
    return redirect(url_for('view_trip', trip_id=trip.id))

@app.route('/delete_section/<int:section_id>')
@login_required
def delete_section(section_id):
    section = TripSection.query.get_or_404(section_id)
    if section.trip.author != current_user: return "Unauthorized", 403
    trip_id = section.trip.id
    db.session.delete(section)
    db.session.commit()
    return redirect(url_for('view_trip', trip_id=trip_id))


@app.route('/trip/<int:trip_id>/add_stop', methods=['POST'])
@login_required
def add_stop(trip_id):
    trip = Trip.query.get_or_404(trip_id)
    if trip.author != current_user: return "Unauthorized", 403
    city_name = request.form.get('city')
    arrival = request.form.get('arrival')
    depart = request.form.get('depart')
    # find or create city
    city = City.query.filter_by(name=city_name).first()
    if not city:
        city = City(name=city_name)
        db.session.add(city)
        db.session.commit()
    new_stop = Stop(trip_id=trip.id, city_id=city.id,
                    arrival=(datetime.strptime(arrival, '%Y-%m-%d').date() if arrival else None),
                    depart=(datetime.strptime(depart, '%Y-%m-%d').date() if depart else None),
                    ord=(Stop.query.filter_by(trip_id=trip.id).count()+1))
    db.session.add(new_stop)
    db.session.commit()
    return redirect(url_for('view_trip', trip_id=trip.id))


@app.route('/trip/<int:trip_id>/add_activity', methods=['POST'])
@login_required
def add_activity(trip_id):
    trip = Trip.query.get_or_404(trip_id)
    if trip.author != current_user: return "Unauthorized", 403
    stop_id = request.form.get('stop_id')
    title = request.form.get('title')
    description = request.form.get('description')
    cost = float(request.form.get('cost') or 0)
    duration = float(request.form.get('duration') or 1)
    stop = Stop.query.get_or_404(int(stop_id))
    new_act = Activity(stop_id=stop.id, title=title, description=description, cost=cost, duration_hours=duration)
    db.session.add(new_act)
    db.session.commit()
    return redirect(url_for('view_trip', trip_id=trip.id))


@app.route('/search/cities')
def search_cities():
    q = request.args.get('q','')
    if q:
        results = City.query.filter(City.name.ilike(f"%{q}%")).limit(20).all()
    else:
        results = City.query.limit(20).all()
    out = [{'id':c.id,'name':c.name,'country':c.country,'cost_index':c.cost_index} for c in results]
    return {'results': out}


@app.route('/search/activities')
def search_activities():
    q = request.args.get('q','')
    if q:
        results = Activity.query.filter(Activity.title.ilike(f"%{q}%")).limit(30).all()
    else:
        results = Activity.query.limit(30).all()
    out = [{'id':a.id,'title':a.title,'cost':a.cost,'category':a.category} for a in results]
    return {'results': out}


@app.route('/trip/<int:trip_id>/builder')
@login_required
def itinerary_builder_view(trip_id):
    trip = Trip.query.get_or_404(trip_id)
    if trip.author != current_user:
        flash('You do not have permission to edit this itinerary.')
        return redirect(url_for('view_trip', trip_id=trip.id))
    return render_template('itinerary_builder.html', trip=trip)


@app.route('/api/trip/<int:trip_id>')
def api_get_trip(trip_id):
    trip = Trip.query.get_or_404(trip_id)
    if not trip.is_public and (not current_user.is_authenticated or trip.author != current_user):
        return jsonify({'error': 'forbidden'}), 403
    stops = []
    for s in trip.stops:
        stops.append({
            'id': s.id,
            'city': {'id': s.city.id, 'name': s.city.name, 'country': s.city.country},
            'arrival': s.arrival.isoformat() if s.arrival else None,
            'depart': s.depart.isoformat() if s.depart else None,
            'activities': [
                {'id': a.id, 'title': a.title, 'description': a.description, 'cost': a.cost, 'duration_hours': a.duration_hours, 'category': a.category}
                for a in s.activities
            ]
        })
    sections = [
        {'id': sec.id, 'title': sec.title, 'activity': sec.activity, 'budget': sec.budget, 'date': sec.date.isoformat() if sec.date else None}
        for sec in trip.sections
    ]
    payload = {
        'id': trip.id,
        'name': trip.name,
        'destination': trip.destination,
        'start_date': trip.start_date.isoformat(),
        'end_date': trip.end_date.isoformat(),
        'is_public': trip.is_public,
        'author': {'id': trip.author.id, 'username': trip.author.username},
        'stops': stops,
        'sections': sections
    }
    return jsonify(payload)


@app.route('/api/trip/<int:trip_id>/budget')
def api_trip_budget(trip_id):
    trip = Trip.query.get_or_404(trip_id)
    if not trip.is_public and (not current_user.is_authenticated or trip.author != current_user):
        return jsonify({'error': 'forbidden'}), 403
    section_cost = sum((s.budget or 0) for s in trip.sections)
    activity_cost = 0.0
    per_stop = []
    for s in trip.stops:
        sc = sum((a.cost or 0) for a in s.activities)
        activity_cost += sc
        per_stop.append({'stop_id': s.id, 'city': s.city.name, 'activities_cost': sc})
    total = section_cost + activity_cost
    # include estimated budget and balance/over status
    estimated = trip.estimated_budget or 0.0
    balance = estimated - total
    status = 'none'
    over_by = 0.0
    if estimated > 0:
        if balance < 0:
            status = 'over'
            over_by = abs(balance)
        else:
            status = 'under'
    breakdown = {
        'trip_id': trip.id,
        'section_cost': section_cost,
        'activity_cost': activity_cost,
        'per_stop': per_stop,
        'total': total,
        'estimated_budget': estimated,
        'balance': balance,
        'status': status,
        'over_by': over_by,
        'average_per_day': (total / ((trip.end_date - trip.start_date).days + 1)) if trip.end_date >= trip.start_date else total
    }
    return jsonify(breakdown)

@app.route('/my_trips')
@login_required
def my_trips():
    trips = Trip.query.filter_by(user_id=current_user.id).order_by(Trip.start_date).all()
    return render_template('calendar.html', trips=trips, title="My Trips")

@app.route('/community')
def community():
    public_trips = Trip.query.filter_by(is_public=True).all()
    return render_template('community.html', trips=public_trips)

@app.route('/calendar')
@login_required
def calendar_view():
    trips = Trip.query.filter_by(user_id=current_user.id).order_by(Trip.start_date).all()
    return render_template('calendar.html', trips=trips, title="Calendar View")


@app.route('/trip/<int:trip_id>/copy')
@login_required
def copy_trip(trip_id):
    orig = Trip.query.get_or_404(trip_id)
    # only allow copying public trips or own trips
    if not orig.is_public and orig.author != current_user:
        flash('Cannot copy private trip')
        return redirect(url_for('view_trip', trip_id=trip_id))
    # duplicate Trip
    new_trip = Trip(name=f"Copy of {orig.name}", destination=orig.destination,
                    start_date=orig.start_date, end_date=orig.end_date,
                    is_public=False, estimated_budget=orig.estimated_budget, author=current_user)
    db.session.add(new_trip)
    db.session.flush()
    # copy sections
    for sec in orig.sections:
        ns = TripSection(trip_id=new_trip.id, title=sec.title, activity=sec.activity, budget=sec.budget, date=sec.date)
        db.session.add(ns)
    # copy stops and activities
    for stop in orig.stops:
        ns = Stop(trip_id=new_trip.id, city_id=stop.city_id, arrival=stop.arrival, depart=stop.depart, ord=stop.ord)
        db.session.add(ns)
        db.session.flush()
        for a in stop.activities:
            na = Activity(stop_id=ns.id, title=a.title, description=a.description, cost=a.cost, duration_hours=a.duration_hours, category=a.category)
            db.session.add(na)
    db.session.commit()
    flash('Trip copied to your account')
    return redirect(url_for('view_trip', trip_id=new_trip.id))

@app.route('/admin')
@login_required
def admin_panel():
    if not current_user.is_admin: return "Access Denied", 403
    stats = {
        'user_count': User.query.count(),
        'trip_count': Trip.query.count(),
        'public_trip_count': Trip.query.filter_by(is_public=True).count(),
        'users': User.query.all()
    }
    return render_template('admin.html', **stats)


@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    user = current_user
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        if username: user.username = username
        if email: user.email = email
        if password:
            user.password = generate_password_hash(password, method='pbkdf2:sha256')
        db.session.commit()
        flash('Profile updated')
        return redirect(url_for('profile'))
    return render_template('profile.html', user=user)

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        # Ensure `estimated_budget` column exists for older databases
        try:
            res = db.session.execute(text("PRAGMA table_info('trip')")).fetchall()
            cols = [r[1] for r in res]
            if 'estimated_budget' not in cols:
                db.session.execute(text("ALTER TABLE trip ADD COLUMN estimated_budget REAL DEFAULT 0.0"))
                db.session.commit()
                print('Added estimated_budget column to trip table')
        except Exception as _e:
            # If anything fails here, don't break startup; print for debugging
            print('Schema check/alter failed:', _e)
        def seed_data():
            if City.query.count() == 0:
                cities = [City(name='Paris', country='France', cost_index=1.4, popularity=95),
                          City(name='Tokyo', country='Japan', cost_index=1.6, popularity=92),
                          City(name='Lisbon', country='Portugal', cost_index=1.0, popularity=78)]
                db.session.add_all(cities)
                db.session.commit()
        try:
            seed_data()
        except Exception:
            pass
    app.run(debug=True)