from datetime import datetime
from flask import Blueprint, render_template, redirect, url_for, request, flash, jsonify
from flask_login import login_required, current_user
from app import db
from app.models import InventorySession, InventoryRecord, Asset, Location, RFIDTag

inventory = Blueprint('inventory', __name__)

@inventory.route('/')
@login_required
def list():
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    status = request.args.get('status', '')
    
    query = InventorySession.query
    
    if status:
        query = query.filter_by(status=status)
    
    pagination = query.order_by(InventorySession.created_at.desc()).paginate(page=page, per_page=per_page)
    
    return render_template('inventory/list.html', 
                          pagination=pagination,
                          current_status=status)

@inventory.route('/create', methods=['GET', 'POST'])
@login_required
def create():
    if request.method == 'POST':
        name = request.form.get('name')
        location_id = request.form.get('location_id', type=int)
        
        session = InventorySession(
            name=name,
            location_id=location_id,
            status='pending'
        )
        
        db.session.add(session)
        db.session.commit()
        
        flash('盘点任务创建成功！', 'success')
        return redirect(url_for('inventory.detail', session_id=session.id))
    
    locations = Location.query.all()
    
    return render_template('inventory/create.html', locations=locations)

@inventory.route('/<int:session_id>')
@login_required
def detail(session_id):
    session = InventorySession.query.get_or_404(session_id)
    records = InventoryRecord.query.filter_by(session_id=session_id).order_by(InventoryRecord.created_at.desc()).all()
    
    stats = {
        'total': len(records),
        'found': len([r for r in records if r.is_found()]),
        'missing': len([r for r in records if r.is_missing()]),
        'unexpected': len([r for r in records if r.is_unexpected()])
    }
    
    return render_template('inventory/detail.html', 
                          session=session, 
                          records=records,
                          stats=stats)

@inventory.route('/<int:session_id>/start', methods=['POST'])
@login_required
def start(session_id):
    session = InventorySession.query.get_or_404(session_id)
    
    if not session.is_pending():
        flash('该盘点任务已开始或已完成。', 'danger')
        return redirect(url_for('inventory.detail', session_id=session_id))
    
    session.status = 'in_progress'
    session.start_time = datetime.utcnow()
    
    expected_assets = Asset.query.filter_by(
        location_id=session.location_id,
        status='in_stock'
    ).all()
    
    for asset in expected_assets:
        if asset.rfid_tag:
            record = InventoryRecord(
                session_id=session.id,
                asset_id=asset.id,
                expected_tag_id=asset.rfid_tag.tag_id,
                status='missing'
            )
            db.session.add(record)
    
    db.session.commit()
    
    flash('盘点任务已开始！', 'success')
    return redirect(url_for('inventory.scan', session_id=session_id))

@inventory.route('/<int:session_id>/scan', methods=['GET', 'POST'])
@login_required
def scan(session_id):
    session = InventorySession.query.get_or_404(session_id)
    
    if not session.is_in_progress():
        flash('该盘点任务未处于进行中状态。', 'danger')
        return redirect(url_for('inventory.detail', session_id=session_id))
    
    if request.method == 'POST':
        scanned_tags = request.form.getlist('scanned_tags')
        scanned_tags = [tag.strip() for tag in scanned_tags if tag.strip()]
        
        if not scanned_tags:
            flash('请输入扫描到的RFID标签ID。', 'warning')
            return redirect(url_for('inventory.scan', session_id=session_id))
        
        for tag_id in scanned_tags:
            existing_record = InventoryRecord.query.filter_by(
                session_id=session_id,
                expected_tag_id=tag_id
            ).first()
            
            if existing_record:
                existing_record.status = 'found'
                existing_record.scanned_tag_id = tag_id
                existing_record.operator_id = current_user.id
            else:
                rfid_tag = RFIDTag.query.filter_by(tag_id=tag_id).first()
                if rfid_tag and rfid_tag.asset:
                    record = InventoryRecord(
                        session_id=session.id,
                        asset_id=rfid_tag.asset.id,
                        expected_tag_id=tag_id,
                        scanned_tag_id=tag_id,
                        status='unexpected',
                        operator_id=current_user.id
                    )
                    db.session.add(record)
        
        db.session.commit()
        
        flash(f'已处理 {len(scanned_tags)} 个标签。', 'success')
        return redirect(url_for('inventory.scan', session_id=session_id))
    
    pending_records = InventoryRecord.query.filter_by(
        session_id=session_id,
        status='missing'
    ).all()
    
    completed_records = InventoryRecord.query.filter(
        InventoryRecord.session_id == session_id,
        InventoryRecord.status != 'missing'
    ).all()
    
    return render_template('inventory/scan.html', 
                          session=session,
                          pending_records=pending_records,
                          completed_records=completed_records)

@inventory.route('/<int:session_id>/complete', methods=['POST'])
@login_required
def complete(session_id):
    session = InventorySession.query.get_or_404(session_id)
    
    if not session.is_in_progress():
        flash('该盘点任务未处于进行中状态。', 'danger')
        return redirect(url_for('inventory.detail', session_id=session_id))
    
    session.status = 'completed'
    session.end_time = datetime.utcnow()
    
    db.session.commit()
    
    flash('盘点任务已完成！', 'success')
    return redirect(url_for('inventory.detail', session_id=session_id))

@inventory.route('/<int:session_id>/report')
@login_required
def report(session_id):
    session = InventorySession.query.get_or_404(session_id)
    
    if not session.is_completed():
        flash('该盘点任务尚未完成。', 'warning')
        return redirect(url_for('inventory.detail', session_id=session_id))
    
    records = InventoryRecord.query.filter_by(session_id=session_id).all()
    
    missing_assets = []
    unexpected_assets = []
    found_assets = []
    
    for record in records:
        asset_data = {
            'asset_name': record.asset.name,
            'asset_model': record.asset.model,
            'tag_id': record.expected_tag_id,
            'scanned_tag_id': record.scanned_tag_id
        }
        
        if record.is_missing():
            missing_assets.append(asset_data)
        elif record.is_unexpected():
            unexpected_assets.append(asset_data)
        elif record.is_found():
            found_assets.append(asset_data)
    
    report_data = {
        'session_name': session.name,
        'location': session.location.name if session.location else '未指定',
        'start_time': session.start_time,
        'end_time': session.end_time,
        'total_expected': len([r for r in records if r.status != 'unexpected']),
        'found': len(found_assets),
        'missing': len(missing_assets),
        'unexpected': len(unexpected_assets),
        'missing_assets': missing_assets,
        'unexpected_assets': unexpected_assets
    }
    
    return render_template('inventory/report.html', 
                          session=session,
                          report=report_data)
