from flask import Blueprint, render_template, request
from flask_login import login_required
from app.models import LifecycleLog, Alert, BorrowRecord
from app import db

logs = Blueprint('logs', __name__)

@logs.route('/')
@login_required
def list():
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    action = request.args.get('action', '')
    asset_id = request.args.get('asset', '', type=int)
    
    query = LifecycleLog.query
    
    if action:
        query = query.filter_by(action=action)
    
    if asset_id:
        query = query.filter_by(asset_id=asset_id)
    
    pagination = query.order_by(LifecycleLog.created_at.desc()).paginate(page=page, per_page=per_page)
    
    actions = db.session.query(LifecycleLog.action).distinct().all()
    actions = [a[0] for a in actions]
    
    return render_template('logs/list.html', 
                          pagination=pagination,
                          actions=actions,
                          current_action=action,
                          current_asset=asset_id)

@logs.route('/alerts')
@login_required
def alerts():
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    is_read = request.args.get('is_read', '')
    
    query = Alert.query
    
    if is_read == 'true':
        query = query.filter_by(is_read=True)
    elif is_read == 'false':
        query = query.filter_by(is_read=False)
    
    pagination = query.order_by(Alert.created_at.desc()).paginate(page=page, per_page=per_page)
    
    return render_template('logs/alerts.html', 
                          pagination=pagination,
                          current_is_read=is_read)

@logs.route('/alerts/<int:alert_id>/read', methods=['POST'])
@login_required
def mark_alert_read(alert_id):
    alert = Alert.query.get_or_404(alert_id)
    alert.is_read = True
    db.session.commit()
    
    return {'success': True}

@logs.route('/alerts/<int:alert_id>')
@login_required
def alert_detail(alert_id):
    alert = Alert.query.get_or_404(alert_id)
    
    if not alert.is_read:
        alert.is_read = True
        db.session.commit()
    
    return render_template('logs/alert_detail.html', alert=alert)

@logs.route('/borrow')
@login_required
def borrow_logs():
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    status = request.args.get('status', '')
    
    query = BorrowRecord.query
    
    if status:
        query = query.filter_by(status=status)
    
    pagination = query.order_by(BorrowRecord.created_at.desc()).paginate(page=page, per_page=per_page)
    
    return render_template('logs/borrow.html', 
                          pagination=pagination,
                          current_status=status)

@logs.route('/borrow/<int:record_id>')
@login_required
def borrow_detail(record_id):
    record = BorrowRecord.query.get_or_404(record_id)
    
    return render_template('logs/borrow_detail.html', record=record)
