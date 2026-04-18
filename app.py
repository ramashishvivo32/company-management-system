from flask import Flask, render_template, request, redirect, url_for, session, jsonify, Response
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, date, timedelta
from sqlalchemy import func, extract
import calendar
import csv
from io import StringIO

app = Flask(__name__)
app.secret_key = 'workforce-secret-key-2024'
app.permanent_session_lifetime = timedelta(days=7)

app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///workforce.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# ============================================================
# DATABASE MODELS
# ============================================================

class Employee(db.Model):
    __tablename__ = 'employee'
    emp_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    first_name = db.Column(db.String(50), nullable=False)
    last_name = db.Column(db.String(50), nullable=False)
    email = db.Column(db.String(100), unique=True, nullable=False)
    phone = db.Column(db.String(15))
    hire_date = db.Column(db.Date, nullable=False)
    job_title = db.Column(db.String(50))
    department = db.Column(db.String(50))
    salary = db.Column(db.Float)
    status = db.Column(db.String(20), default='active')
    password = db.Column(db.String(100), default='123')

class Attendance(db.Model):
    __tablename__ = 'attendance'
    att_id = db.Column(db.Integer, primary_key=True)
    emp_id = db.Column(db.Integer, db.ForeignKey('employee.emp_id'), nullable=False)
    date = db.Column(db.Date, nullable=False)
    check_in = db.Column(db.String(10))
    check_out = db.Column(db.String(10))
    status = db.Column(db.String(20), default='present')
    employee = db.relationship('Employee', backref='attendances')

class LeaveRequest(db.Model):
    __tablename__ = 'leave_request'
    leave_id = db.Column(db.Integer, primary_key=True)
    emp_id = db.Column(db.Integer, db.ForeignKey('employee.emp_id'), nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    leave_type = db.Column(db.String(20), nullable=False)
    status = db.Column(db.String(20), default='pending')
    reason = db.Column(db.String(255))
    applied_on = db.Column(db.DateTime, default=datetime.utcnow)
    employee = db.relationship('Employee', backref='leaves')

class Payroll(db.Model):
    __tablename__ = 'payroll'
    pay_id = db.Column(db.Integer, primary_key=True)
    emp_id = db.Column(db.Integer, db.ForeignKey('employee.emp_id'), nullable=False)
    month = db.Column(db.String(20), nullable=False)
    basic_salary = db.Column(db.Float)
    deductions = db.Column(db.Float, default=0)
    bonus = db.Column(db.Float, default=0)
    net_pay = db.Column(db.Float)
    paid_date = db.Column(db.Date)
    employee = db.relationship('Employee', backref='payrolls')

class Review(db.Model):
    __tablename__ = 'review'
    review_id = db.Column(db.Integer, primary_key=True)
    emp_id = db.Column(db.Integer, db.ForeignKey('employee.emp_id'), nullable=False)
    review_date = db.Column(db.Date, nullable=False)
    reviewer = db.Column(db.String(100))
    rating = db.Column(db.Integer)
    comments = db.Column(db.Text)
    employee = db.relationship('Employee', backref='reviews')

# ============================================================
# HOLIDAYS DATA
# ============================================================

HOLIDAYS = [
    {'date': '2025-01-26', 'name': 'Republic Day', 'type': 'national'},
    {'date': '2025-03-14', 'name': 'Holi', 'type': 'festival'},
    {'date': '2025-08-15', 'name': 'Independence Day', 'type': 'national'},
    {'date': '2025-10-02', 'name': 'Gandhi Jayanti', 'type': 'national'},
    {'date': '2025-10-22', 'name': 'Diwali', 'type': 'festival'},
    {'date': '2025-12-25', 'name': 'Christmas', 'type': 'festival'},
]

# ============================================================
# LOGIN & AUTH ROUTES
# ============================================================

@app.route('/')
def login_page():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return render_template('index.html')

@app.route('/login', methods=['POST'])
def login():
    email_or_id = request.form.get('emailOrId')
    password = request.form.get('password')
    remember = request.form.get('remember')
    
    if email_or_id.isdigit():
        employee = Employee.query.filter_by(emp_id=int(email_or_id), password=password).first()
    else:
        employee = Employee.query.filter_by(email=email_or_id, password=password).first()
    
    if employee:
        session['user_id'] = employee.emp_id
        session['user_name'] = f"{employee.first_name} {employee.last_name}"
        session['user_email'] = employee.email
        
        if employee.email == 'admin@workforce.com':
            session['user_role'] = 'admin'
        else:
            session['user_role'] = 'employee'
        
        if remember:
            session.permanent = True
        
        return redirect(url_for('dashboard'))
    else:
        return render_template('index.html', error='Invalid credentials. Use admin@workforce.com / 123')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login_page'))

# ============================================================
# CREATE ACCOUNT & FORGOT PASSWORD
# ============================================================

@app.route('/create-account', methods=['GET', 'POST'])
def create_account():
    if request.method == 'GET':
        return render_template('create_account.html')
    
    try:
        first_name = request.form.get('first_name')
        last_name = request.form.get('last_name')
        email = request.form.get('email')
        phone = request.form.get('phone')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        
        if password != confirm_password:
            return render_template('create_account.html', error="Passwords do not match")
        
        existing = Employee.query.filter_by(email=email).first()
        if existing:
            return render_template('create_account.html', error="Email already exists")
        
        new_employee = Employee(
            first_name=first_name,
            last_name=last_name,
            email=email,
            phone=phone,
            hire_date=date.today(),
            job_title='Employee',
            department='General',
            salary=0,
            password=password,
            status='active'
        )
        db.session.add(new_employee)
        db.session.commit()
        
        return render_template('index.html', success="Account created! Please login.")
    except Exception as e:
        db.session.rollback()
        return render_template('create_account.html', error=str(e))

@app.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'GET':
        return render_template('forgot_password.html')
    
    email = request.form.get('email')
    employee = Employee.query.filter_by(email=email).first()
    
    if employee:
        return render_template('forgot_password.html', 
                             success=f"Your password is: {employee.password}",
                             email=email)
    else:
        return render_template('forgot_password.html', error="Email not found")

# ============================================================
# DASHBOARD
# ============================================================

@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('login_page'))
    
    today = date.today()
    total_employees = Employee.query.filter_by(status='active').count()
    present_today = Attendance.query.filter_by(date=today, status='present').count()
    absent_today = Attendance.query.filter_by(date=today, status='absent').count()
    late_today = Attendance.query.filter_by(date=today, status='late').count()
    pending_leaves = LeaveRequest.query.filter_by(status='pending').count()
    current_month = today.strftime('%Y-%m')
    payroll_total = db.session.query(func.sum(Payroll.net_pay)).filter_by(month=current_month).scalar() or 0
    
    recent_activities = []
    thirty_days_ago = today - timedelta(days=30)
    recent_joins = Employee.query.filter(Employee.hire_date >= thirty_days_ago).order_by(Employee.hire_date.desc()).limit(5).all()
    for emp in recent_joins:
        recent_activities.append({
            'icon': '👤',
            'message': f'New employee joined: {emp.first_name} {emp.last_name}',
            'date': emp.hire_date.strftime('%Y-%m-%d')
        })
    
    dept_stats = db.session.query(Employee.department, func.count(Employee.emp_id).label('count')).filter_by(status='active').group_by(Employee.department).all()
    
    week_dates = []
    week_attendance = []
    for i in range(6, -1, -1):
        d = today - timedelta(days=i)
        week_dates.append(d.strftime('%a'))
        present_count = Attendance.query.filter_by(date=d, status='present').count()
        week_attendance.append(present_count)
    
    return render_template('dashboard.html',
                         total_employees=total_employees,
                         present_today=present_today,
                         absent_today=absent_today,
                         late_today=late_today,
                         pending_leaves=pending_leaves,
                         payroll_total=payroll_total,
                         recent_activities=recent_activities,
                         dept_stats=dept_stats,
                         week_dates=week_dates,
                         week_attendance=week_attendance,
                         user_name=session['user_name'],
                         current_date=today.strftime('%B %d, %Y'))

# ============================================================
# EMPLOYEE MANAGEMENT
# ============================================================

@app.route('/employees')
def employees():
    if 'user_id' not in session:
        return redirect(url_for('login_page'))
    
    search_term = request.args.get('search', '')
    
    if search_term:
        # Search in first_name, last_name, email, department, job_title
        employees = Employee.query.filter(
            (Employee.first_name.contains(search_term)) |
            (Employee.last_name.contains(search_term)) |
            (Employee.email.contains(search_term)) |
            (Employee.department.contains(search_term)) |
            (Employee.job_title.contains(search_term))
        ).order_by(Employee.emp_id).all()
    else:
        employees = Employee.query.order_by(Employee.emp_id).all()
    
    return render_template('employees.html', employees=employees, search_term=search_term, today=date.today())

@app.route('/employee/add', methods=['POST'])
def add_employee():
    if 'user_id' not in session:
        return redirect(url_for('login_page'))
    try:
        emp = Employee(
            first_name=request.form.get('first_name'),
            last_name=request.form.get('last_name'),
            email=request.form.get('email'),
            phone=request.form.get('phone'),
            hire_date=datetime.strptime(request.form.get('hire_date'), '%Y-%m-%d').date() if request.form.get('hire_date') else date.today(),
            job_title=request.form.get('job_title'),
            department=request.form.get('department'),
            salary=float(request.form.get('salary')) if request.form.get('salary') else 0,
            password='123'
        )
        db.session.add(emp)
        db.session.commit()
        return redirect(url_for('employees'))
    except Exception as e:
        db.session.rollback()
        return f"Error: {str(e)}", 500

@app.route('/employee/edit/<int:emp_id>', methods=['POST'])
def edit_employee(emp_id):
    if 'user_id' not in session:
        return redirect(url_for('login_page'))
    try:
        emp = Employee.query.get_or_404(emp_id)
        emp.first_name = request.form.get('first_name')
        emp.last_name = request.form.get('last_name')
        emp.email = request.form.get('email')
        emp.phone = request.form.get('phone')
        emp.job_title = request.form.get('job_title')
        emp.department = request.form.get('department')
        emp.salary = float(request.form.get('salary')) if request.form.get('salary') else emp.salary
        emp.status = request.form.get('status')
        db.session.commit()
        return redirect(url_for('employees'))
    except Exception as e:
        db.session.rollback()
        return f"Error: {str(e)}", 500

@app.route('/employee/delete/<int:emp_id>')
def delete_employee(emp_id):
    if 'user_id' not in session:
        return redirect(url_for('login_page'))
    try:
        emp = Employee.query.get_or_404(emp_id)
        if emp.email == 'admin@workforce.com':
            return "Cannot delete admin", 400
        db.session.delete(emp)
        db.session.commit()
        return redirect(url_for('employees'))
    except Exception as e:
        db.session.rollback()
        return f"Error: {str(e)}", 500

@app.route('/employee/get/<int:emp_id>')
def get_employee(emp_id):
    if 'user_id' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    emp = Employee.query.get_or_404(emp_id)
    return jsonify({
        'emp_id': emp.emp_id,
        'first_name': emp.first_name,
        'last_name': emp.last_name,
        'email': emp.email,
        'phone': emp.phone,
        'job_title': emp.job_title,
        'department': emp.department,
        'salary': emp.salary,
        'status': emp.status
    })

# ============================================================
# ATTENDANCE MANAGEMENT
# ============================================================

@app.route('/attendance')
def attendance():
    if 'user_id' not in session:
        return redirect(url_for('login_page'))
    
    selected_date_str = request.args.get('date', date.today().strftime('%Y-%m-%d'))
    selected_date = datetime.strptime(selected_date_str, '%Y-%m-%d').date()
    employees = Employee.query.filter_by(status='active').order_by(Employee.emp_id).all()
    
    attendance_data = {}
    for emp in employees:
        att = Attendance.query.filter_by(emp_id=emp.emp_id, date=selected_date).first()
        if att:
            attendance_data[emp.emp_id] = {'status': att.status, 'check_in': att.check_in or '', 'check_out': att.check_out or ''}
        else:
            attendance_data[emp.emp_id] = {'status': 'not_marked', 'check_in': '', 'check_out': ''}
    
    return render_template('attendance.html', employees=employees, attendance_data=attendance_data, selected_date=selected_date)

@app.route('/attendance/mark', methods=['POST'])
def mark_attendance():
    if 'user_id' not in session:
        return redirect(url_for('login_page'))
    try:
        att_date = datetime.strptime(request.form.get('att_date'), '%Y-%m-%d').date()
        for key in request.form:
            if key.startswith('status_'):
                emp_id = int(key.split('_')[1])
                status = request.form[key]
                check_in = request.form.get(f'checkin_{emp_id}', '')
                check_out = request.form.get(f'checkout_{emp_id}', '')
                
                existing = Attendance.query.filter_by(emp_id=emp_id, date=att_date).first()
                if existing:
                    existing.status = status
                    existing.check_in = check_in
                    existing.check_out = check_out
                else:
                    if status != 'not_marked':
                        db.session.add(Attendance(emp_id=emp_id, date=att_date, status=status, check_in=check_in, check_out=check_out))
        db.session.commit()
        return redirect(url_for('attendance', date=att_date.strftime('%Y-%m-%d')))
    except Exception as e:
        db.session.rollback()
        return f"Error: {str(e)}", 500

# ============================================================
# LEAVE MANAGEMENT
# ============================================================

@app.route('/leaves')
def leaves():
    if 'user_id' not in session:
        return redirect(url_for('login_page'))
    
    my_leaves = LeaveRequest.query.filter_by(emp_id=session['user_id']).order_by(LeaveRequest.applied_on.desc()).all()
    pending_leaves = []
    employees = []
    
    if session.get('user_role') == 'admin':
        pending_leaves = LeaveRequest.query.filter_by(status='pending').order_by(LeaveRequest.applied_on.asc()).all()
        employees = Employee.query.all()
    
    return render_template('leaves.html', my_leaves=my_leaves, pending_leaves=pending_leaves, employees=employees)

@app.route('/leave/apply', methods=['POST'])
def apply_leave():
    if 'user_id' not in session:
        return redirect(url_for('login_page'))
    try:
        start_date = datetime.strptime(request.form.get('start_date'), '%Y-%m-%d').date()
        end_date = datetime.strptime(request.form.get('end_date'), '%Y-%m-%d').date()
        leave_type = request.form.get('leave_type')
        reason = request.form.get('reason', '')
        
        if start_date > end_date:
            return "Start date cannot be after end date", 400
        
        new_leave = LeaveRequest(
            emp_id=session['user_id'],
            start_date=start_date,
            end_date=end_date,
            leave_type=leave_type,
            reason=reason,
            status='pending'
        )
        db.session.add(new_leave)
        db.session.commit()
        return redirect(url_for('leaves'))
    except Exception as e:
        db.session.rollback()
        return f"Error: {str(e)}", 500

@app.route('/leave/approve/<int:leave_id>')
def approve_leave(leave_id):
    if 'user_id' not in session or session.get('user_role') != 'admin':
        return redirect(url_for('login_page'))
    try:
        leave = LeaveRequest.query.get_or_404(leave_id)
        leave.status = 'approved'
        db.session.commit()
        return redirect(url_for('leaves'))
    except Exception as e:
        db.session.rollback()
        return f"Error: {str(e)}", 500

@app.route('/leave/reject/<int:leave_id>')
def reject_leave(leave_id):
    if 'user_id' not in session or session.get('user_role') != 'admin':
        return redirect(url_for('login_page'))
    try:
        leave = LeaveRequest.query.get_or_404(leave_id)
        leave.status = 'rejected'
        db.session.commit()
        return redirect(url_for('leaves'))
    except Exception as e:
        db.session.rollback()
        return f"Error: {str(e)}", 500

# ============================================================
# PAYROLL MANAGEMENT
# ============================================================

@app.route('/payroll')
def payroll():
    if 'user_id' not in session:
        return redirect(url_for('login_page'))
    
    current_month = date.today().strftime('%Y-%m')
    selected_month = request.args.get('month', current_month)
    payroll_records = Payroll.query.filter_by(month=selected_month).all()
    employees = Employee.query.all()
    
    return render_template('payroll.html', payroll_records=payroll_records, employees=employees, selected_month=selected_month, current_month=current_month)

@app.route('/payroll/generate', methods=['POST'])
def generate_payroll():
    if 'user_id' not in session or session.get('user_role') != 'admin':
        return redirect(url_for('login_page'))
    try:
        month = request.form.get('month')
        year = int(month[:4])
        month_num = int(month[5:])
        days_in_month = calendar.monthrange(year, month_num)[1]
        
        Payroll.query.filter_by(month=month).delete()
        employees = Employee.query.filter_by(status='active').all()
        
        for emp in employees:
            month_start = date(year, month_num, 1)
            month_end = date(year, month_num, days_in_month)
            
            absent_count = Attendance.query.filter(
                Attendance.emp_id == emp.emp_id,
                Attendance.date >= month_start,
                Attendance.date <= month_end,
                Attendance.status == 'absent'
            ).count()
            
            daily_salary = emp.salary / days_in_month
            deduction = daily_salary * absent_count
            net_pay = emp.salary - deduction
            
            payroll = Payroll(
                emp_id=emp.emp_id,
                month=month,
                basic_salary=emp.salary,
                deductions=deduction,
                bonus=0,
                net_pay=net_pay,
                paid_date=date.today()
            )
            db.session.add(payroll)
        
        db.session.commit()
        return redirect(url_for('payroll', month=month))
    except Exception as e:
        db.session.rollback()
        return f"Error: {str(e)}", 500

# ============================================================
# REVIEW MANAGEMENT
# ============================================================

@app.route('/reviews')
def reviews():
    if 'user_id' not in session:
        return redirect(url_for('login_page'))
    
    all_reviews = Review.query.order_by(Review.review_date.desc()).all()
    employees = Employee.query.all()
    
    return render_template('reviews.html', reviews=all_reviews, employees=employees)

@app.route('/review/add', methods=['POST'])
def add_review():
    if 'user_id' not in session:
        return redirect(url_for('login_page'))
    try:
        new_review = Review(
            emp_id=int(request.form.get('emp_id')),
            review_date=datetime.strptime(request.form.get('review_date'), '%Y-%m-%d').date(),
            reviewer=request.form.get('reviewer'),
            rating=int(request.form.get('rating')),
            comments=request.form.get('comments', '')
        )
        db.session.add(new_review)
        db.session.commit()
        return redirect(url_for('reviews'))
    except Exception as e:
        db.session.rollback()
        return f"Error: {str(e)}", 500

@app.route('/review/delete/<int:review_id>')
def delete_review(review_id):
    if 'user_id' not in session or session.get('user_role') != 'admin':
        return redirect(url_for('login_page'))
    try:
        review = Review.query.get_or_404(review_id)
        db.session.delete(review)
        db.session.commit()
        return redirect(url_for('reviews'))
    except Exception as e:
        db.session.rollback()
        return f"Error: {str(e)}", 500

# ============================================================
# PROFILE & CHANGE PASSWORD
# ============================================================

@app.route('/profile')
def profile():
    if 'user_id' not in session:
        return redirect(url_for('login_page'))
    
    employee = Employee.query.get(session['user_id'])
    present_count = Attendance.query.filter_by(emp_id=employee.emp_id, status='present').count()
    absent_count = Attendance.query.filter_by(emp_id=employee.emp_id, status='absent').count()
    late_count = Attendance.query.filter_by(emp_id=employee.emp_id, status='late').count()
    approved_leaves = LeaveRequest.query.filter_by(emp_id=employee.emp_id, status='approved').count()
    
    return render_template('profile.html', employee=employee, present_count=present_count, absent_count=absent_count, late_count=late_count, approved_leaves=approved_leaves)

@app.route('/change-password', methods=['GET', 'POST'])
def change_password():
    if 'user_id' not in session:
        return redirect(url_for('login_page'))
    
    if request.method == 'GET':
        return render_template('change_password.html')
    
    current_password = request.form.get('current_password')
    new_password = request.form.get('new_password')
    confirm_password = request.form.get('confirm_password')
    
    employee = Employee.query.get(session['user_id'])
    
    if employee.password != current_password:
        return render_template('change_password.html', error="Current password is incorrect")
    
    if new_password != confirm_password:
        return render_template('change_password.html', error="New passwords do not match")
    
    if len(new_password) < 3:
        return render_template('change_password.html', error="Password must be at least 3 characters")
    
    employee.password = new_password
    db.session.commit()
    
    return render_template('change_password.html', success="Password changed successfully!")

# ============================================================
# HOLIDAYS
# ============================================================

@app.route('/holidays')
def holidays():
    if 'user_id' not in session:
        return redirect(url_for('login_page'))
    
    current_year = date.today().year
    return render_template('holidays.html', holidays=HOLIDAYS, current_year=current_year)

# ============================================================
# NOTIFICATIONS
# ============================================================

@app.route('/notifications')
def notifications():
    if 'user_id' not in session:
        return redirect(url_for('login_page'))
    
    notifications_list = []
    
    if session.get('user_role') == 'admin':
        pending_count = LeaveRequest.query.filter_by(status='pending').count()
        if pending_count > 0:
            notifications_list.append({
                'type': 'warning',
                'message': f'{pending_count} leave request(s) pending approval',
                'link': '/leaves',
                'date': date.today().strftime('%Y-%m-%d')
            })
    
    today = date.today()
    present_today = Attendance.query.filter_by(date=today, status='present').count()
    if present_today == 0:
        notifications_list.append({
            'type': 'info',
            'message': 'No attendance marked for today',
            'link': '/attendance',
            'date': today.strftime('%Y-%m-%d')
        })
    
    for h in HOLIDAYS:
        holiday_date = datetime.strptime(h['date'], '%Y-%m-%d').date()
        if holiday_date >= today and holiday_date <= today + timedelta(days=7):
            notifications_list.append({
                'type': 'success',
                'message': f'Upcoming holiday: {h["name"]} on {h["date"]}',
                'link': '/holidays',
                'date': h['date']
            })
    
    return render_template('notifications.html', notifications=notifications_list)

# ============================================================
# EXPORT ROUTES
# ============================================================

@app.route('/export/<string:type>')
def export_data(type):
    if 'user_id' not in session:
        return redirect(url_for('login_page'))
    
    si = StringIO()
    writer = csv.writer(si)
    
    if type == 'employees':
        writer.writerow(['ID', 'First Name', 'Last Name', 'Email', 'Phone', 'Job Title', 'Department', 'Salary', 'Status', 'Hire Date'])
        employees = Employee.query.all()
        for emp in employees:
            writer.writerow([emp.emp_id, emp.first_name, emp.last_name, emp.email, emp.phone or '', emp.job_title or '', emp.department or '', emp.salary, emp.status, emp.hire_date])
        filename = 'employees_export.csv'
    
    elif type == 'attendance':
        writer.writerow(['ID', 'Employee Name', 'Date', 'Status', 'Check In', 'Check Out'])
        attendances = Attendance.query.all()
        for att in attendances:
            emp = Employee.query.get(att.emp_id)
            writer.writerow([att.att_id, f"{emp.first_name} {emp.last_name}", att.date, att.status, att.check_in or '', att.check_out or ''])
        filename = 'attendance_export.csv'
    
    elif type == 'payroll':
        writer.writerow(['ID', 'Employee Name', 'Month', 'Basic Salary', 'Deductions', 'Bonus', 'Net Pay', 'Paid Date'])
        payrolls = Payroll.query.all()
        for p in payrolls:
            emp = Employee.query.get(p.emp_id)
            writer.writerow([p.pay_id, f"{emp.first_name} {emp.last_name}", p.month, p.basic_salary, p.deductions, p.bonus, p.net_pay, p.paid_date])
        filename = 'payroll_export.csv'
    
    else:
        return "Invalid export type", 400
    
    output = si.getvalue()
    return Response(output, mimetype='text/csv', headers={'Content-Disposition': f'attachment; filename={filename}'})

# ============================================================
# CHART DATA
# ============================================================

@app.route('/chart-data')
def chart_data():
    if 'user_id' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    
    today = date.today()
    labels = []
    present_data = []
    absent_data = []
    
    for i in range(6, -1, -1):
        d = today - timedelta(days=i)
        labels.append(d.strftime('%a, %d %b'))
        present_data.append(Attendance.query.filter_by(date=d, status='present').count())
        absent_data.append(Attendance.query.filter_by(date=d, status='absent').count())
    
    return jsonify({'labels': labels, 'present': present_data, 'absent': absent_data})

# ============================================================
# LEAVE BALANCE API
# ============================================================

@app.route('/leave-balance')
def leave_balance():
    if 'user_id' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    
    employee = Employee.query.get(session['user_id'])
    current_year = date.today().year
    
    approved_annual = LeaveRequest.query.filter(
        LeaveRequest.emp_id == employee.emp_id,
        LeaveRequest.status == 'approved',
        LeaveRequest.leave_type == 'annual',
        extract('year', LeaveRequest.start_date) == current_year
    ).count()
    
    approved_casual = LeaveRequest.query.filter(
        LeaveRequest.emp_id == employee.emp_id,
        LeaveRequest.status == 'approved',
        LeaveRequest.leave_type == 'casual',
        extract('year', LeaveRequest.start_date) == current_year
    ).count()
    
    approved_sick = LeaveRequest.query.filter(
        LeaveRequest.emp_id == employee.emp_id,
        LeaveRequest.status == 'approved',
        LeaveRequest.leave_type == 'sick',
        extract('year', LeaveRequest.start_date) == current_year
    ).count()
    
    return jsonify({
        'annual': {'total': 12, 'used': approved_annual, 'remaining': max(0, 12 - approved_annual)},
        'casual': {'total': 6, 'used': approved_casual, 'remaining': max(0, 6 - approved_casual)},
        'sick': {'total': 6, 'used': approved_sick, 'remaining': max(0, 6 - approved_sick)}
    })

# ============================================================
# CREATE DATABASE & SAMPLE DATA
# ============================================================

def create_sample_data():
    if Employee.query.count() == 0:
        print("📝 Adding sample data...")
        admin = Employee(first_name='Admin', last_name='User', email='admin@workforce.com', phone='9999999999', hire_date=date.today(), job_title='HR Manager', department='HR', salary=50000, password='123')
        db.session.add(admin)
        
        employees_data = [
            ('John', 'Doe', 'john@workforce.com', '9876543210', date(2024, 1, 15), 'Software Engineer', 'IT', 45000),
            ('Jane', 'Smith', 'jane@workforce.com', '9876543211', date(2023, 6, 10), 'HR Executive', 'HR', 35000),
            ('Mike', 'Johnson', 'mike@workforce.com', '9876543212', date(2024, 3, 20), 'Accountant', 'Finance', 40000),
        ]
        for data in employees_data:
            db.session.add(Employee(first_name=data[0], last_name=data[1], email=data[2], phone=data[3], hire_date=data[4], job_title=data[5], department=data[6], salary=data[7], password='123'))
        db.session.commit()
        print(f"✅ Added {Employee.query.count()} employees")

# ============================================================
# RUN THE APP
# ============================================================

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        create_sample_data()
    app.run(debug=True)