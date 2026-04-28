from flask import Blueprint, render_template, redirect, url_for, request, flash
from flask_login import login_user, logout_user, login_required
from app import db
from app.models import User

auth = Blueprint('auth', __name__)

@auth.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        remember = request.form.get('remember') == 'on'
        
        user = User.query.filter_by(username=username).first()
        
        if user and user.verify_password(password):
            login_user(user, remember=remember)
            flash('登录成功！', 'success')
            
            next_page = request.args.get('next')
            if next_page:
                return redirect(next_page)
            return redirect(url_for('main.index'))
        else:
            flash('用户名或密码错误。', 'danger')
    
    return render_template('auth/login.html')

@auth.route('/logout')
@login_required
def logout():
    logout_user()
    flash('您已成功登出。', 'info')
    return redirect(url_for('auth.login'))

@auth.route('/register', methods=['GET', 'POST'])
@login_required
def register():
    from flask_login import current_user
    if not current_user.is_admin():
        flash('您没有权限执行此操作。', 'danger')
        return redirect(url_for('main.index'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        role = request.form.get('role', 'user')
        email = request.form.get('email')
        
        if User.query.filter_by(username=username).first():
            flash('用户名已存在。', 'danger')
            return redirect(url_for('auth.register'))
        
        user = User(
            username=username,
            password=password,
            role=role,
            email=email
        )
        
        db.session.add(user)
        db.session.commit()
        
        flash('用户创建成功。', 'success')
        return redirect(url_for('main.index'))
    
    return render_template('auth/register.html')
