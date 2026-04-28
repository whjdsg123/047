from flask import Blueprint, render_template
from flask_login import login_required
from app.models import Asset, Location, Alert, InventorySession
from sqlalchemy import func

main = Blueprint('main', __name__)

@main.route('/')
@login_required
def index():
    total_assets = Asset.query.count()
    in_stock_assets = Asset.query.filter_by(status='in_stock').count()
    borrowed_assets = Asset.query.filter_by(status='borrowed').count()
    total_locations = Location.query.count()
    unread_alerts = Alert.query.filter_by(is_read=False).count()
    recent_sessions = InventorySession.query.order_by(InventorySession.created_at.desc()).limit(5).all()
    
    stats = {
        'total_assets': total_assets,
        'in_stock_assets': in_stock_assets,
        'borrowed_assets': borrowed_assets,
        'total_locations': total_locations,
        'unread_alerts': unread_alerts
    }
    
    return render_template('index.html', stats=stats, recent_sessions=recent_sessions)

@main.route('/dashboard')
@login_required
def dashboard():
    return index()
