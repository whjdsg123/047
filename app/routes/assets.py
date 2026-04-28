from datetime import datetime
from flask import Blueprint, render_template, redirect, url_for, request, flash
from flask_login import login_required, current_user
from app import db
from app.models import Asset, Location, RFIDTag, LifecycleLog, BorrowRecord

assets = Blueprint('assets', __name__)

@assets.route('/')
@login_required
def list():
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    status = request.args.get('status', '')
    location_id = request.args.get('location', '', type=int)
    
    query = Asset.query
    
    if status:
        query = query.filter_by(status=status)
    
    if location_id:
        query = query.filter_by(location_id=location_id)
    
    pagination = query.order_by(Asset.created_at.desc()).paginate(page=page, per_page=per_page)
    
    locations = Location.query.all()
    
    return render_template('assets/list.html', 
                          pagination=pagination, 
                          locations=locations,
                          current_status=status,
                          current_location=location_id)

@assets.route('/add', methods=['GET', 'POST'])
@login_required
def add():
    if request.method == 'POST':
        name = request.form.get('name')
        model = request.form.get('model')
        serial_number = request.form.get('serial_number')
        purchase_date_str = request.form.get('purchase_date')
        purchase_price = request.form.get('purchase_price')
        location_id = request.form.get('location_id', type=int)
        tag_id = request.form.get('tag_id')
        
        purchase_date = None
        if purchase_date_str:
            try:
                purchase_date = datetime.strptime(purchase_date_str, '%Y-%m-%d').date()
            except ValueError:
                flash('日期格式不正确，请使用YYYY-MM-DD格式。', 'danger')
                return redirect(url_for('assets.add'))
        
        rfid_tag = None
        if tag_id:
            rfid_tag = RFIDTag.query.filter_by(tag_id=tag_id).first()
            if not rfid_tag:
                flash('RFID标签不存在。', 'danger')
                return redirect(url_for('assets.add'))
            
            if rfid_tag.asset_id:
                flash('该RFID标签已被其他资产使用。', 'danger')
                return redirect(url_for('assets.add'))
        
        asset = Asset(
            name=name,
            model=model,
            serial_number=serial_number,
            purchase_date=purchase_date,
            purchase_price=purchase_price,
            location_id=location_id,
            creator_id=current_user.id
        )
        
        db.session.add(asset)
        db.session.flush()
        
        if rfid_tag:
            rfid_tag.asset_id = asset.id
            rfid_tag.status = 'assigned'
            asset.rfid_tag_id = rfid_tag.id
        
        log = LifecycleLog(
            asset_id=asset.id,
            action='入库',
            description=f'资产 {name} 入库',
            to_location_id=location_id,
            operator_id=current_user.id
        )
        db.session.add(log)
        
        db.session.commit()
        
        flash('资产添加成功！', 'success')
        return redirect(url_for('assets.list'))
    
    locations = Location.query.all()
    available_tags = RFIDTag.query.filter_by(status='available').all()
    
    return render_template('assets/add.html', locations=locations, available_tags=available_tags)

@assets.route('/<int:asset_id>')
@login_required
def detail(asset_id):
    asset = Asset.query.get_or_404(asset_id)
    lifecycle_logs = LifecycleLog.query.filter_by(asset_id=asset_id).order_by(LifecycleLog.created_at.desc()).all()
    borrow_records = BorrowRecord.query.filter_by(asset_id=asset_id).order_by(BorrowRecord.created_at.desc()).all()
    
    return render_template('assets/detail.html', 
                          asset=asset, 
                          lifecycle_logs=lifecycle_logs,
                          borrow_records=borrow_records)

@assets.route('/<int:asset_id>/edit', methods=['GET', 'POST'])
@login_required
def edit(asset_id):
    asset = Asset.query.get_or_404(asset_id)
    
    if request.method == 'POST':
        old_location_id = asset.location_id
        
        asset.name = request.form.get('name')
        asset.model = request.form.get('model')
        asset.serial_number = request.form.get('serial_number')
        
        purchase_date_str = request.form.get('purchase_date')
        if purchase_date_str:
            try:
                asset.purchase_date = datetime.strptime(purchase_date_str, '%Y-%m-%d').date()
            except ValueError:
                flash('日期格式不正确，请使用YYYY-MM-DD格式。', 'danger')
                return redirect(url_for('assets.edit', asset_id=asset_id))
        
        purchase_price = request.form.get('purchase_price')
        if purchase_price:
            asset.purchase_price = purchase_price
        
        new_location_id = request.form.get('location_id', type=int)
        asset.location_id = new_location_id
        
        tag_id = request.form.get('tag_id')
        if tag_id:
            rfid_tag = RFIDTag.query.filter_by(tag_id=tag_id).first()
            if rfid_tag and rfid_tag.asset_id != asset.id:
                if rfid_tag.asset_id:
                    flash('该RFID标签已被其他资产使用。', 'danger')
                    return redirect(url_for('assets.edit', asset_id=asset_id))
                
                if asset.rfid_tag:
                    asset.rfid_tag.asset_id = None
                    asset.rfid_tag.status = 'available'
                
                rfid_tag.asset_id = asset.id
                rfid_tag.status = 'assigned'
                asset.rfid_tag_id = rfid_tag.id
        
        log = LifecycleLog(
            asset_id=asset.id,
            action='信息更新',
            description=f'资产 {asset.name} 信息已更新',
            from_location_id=old_location_id,
            to_location_id=new_location_id,
            operator_id=current_user.id
        )
        db.session.add(log)
        
        db.session.commit()
        
        flash('资产信息更新成功！', 'success')
        return redirect(url_for('assets.detail', asset_id=asset_id))
    
    locations = Location.query.all()
    available_tags = RFIDTag.query.filter(
        (RFIDTag.status == 'available') | 
        (RFIDTag.asset_id == asset_id)
    ).all()
    
    return render_template('assets/edit.html', 
                          asset=asset, 
                          locations=locations, 
                          available_tags=available_tags)

@assets.route('/<int:asset_id>/borrow', methods=['GET', 'POST'])
@login_required
def borrow(asset_id):
    asset = Asset.query.get_or_404(asset_id)
    
    if not asset.is_in_stock():
        flash('该资产当前状态不可借用。', 'danger')
        return redirect(url_for('assets.detail', asset_id=asset_id))
    
    if request.method == 'POST':
        borrower_name = request.form.get('borrower_name')
        borrower_department = request.form.get('borrower_department')
        borrower_contact = request.form.get('borrower_contact')
        expected_return_date_str = request.form.get('expected_return_date')
        notes = request.form.get('notes')
        
        expected_return_date = None
        if expected_return_date_str:
            try:
                expected_return_date = datetime.strptime(expected_return_date_str, '%Y-%m-%d').date()
            except ValueError:
                flash('日期格式不正确，请使用YYYY-MM-DD格式。', 'danger')
                return redirect(url_for('assets.borrow', asset_id=asset_id))
        
        borrow_record = BorrowRecord(
            asset_id=asset.id,
            borrower_name=borrower_name,
            borrower_department=borrower_department,
            borrower_contact=borrower_contact,
            expected_return_date=expected_return_date,
            operator_id=current_user.id,
            notes=notes
        )
        
        asset.status = 'borrowed'
        
        log = LifecycleLog(
            asset_id=asset.id,
            action='借出',
            description=f'资产 {asset.name} 被 {borrower_name} 借出',
            operator_id=current_user.id
        )
        
        db.session.add(borrow_record)
        db.session.add(log)
        db.session.commit()
        
        flash('资产借出登记成功！', 'success')
        return redirect(url_for('assets.detail', asset_id=asset_id))
    
    return render_template('assets/borrow.html', asset=asset)

@assets.route('/<int:asset_id>/return', methods=['POST'])
@login_required
def return_asset(asset_id):
    asset = Asset.query.get_or_404(asset_id)
    
    if not asset.is_borrowed():
        flash('该资产当前状态不可归还。', 'danger')
        return redirect(url_for('assets.detail', asset_id=asset_id))
    
    active_borrow = BorrowRecord.query.filter_by(
        asset_id=asset_id,
        status='active'
    ).first()
    
    if active_borrow:
        active_borrow.status = 'returned'
        active_borrow.actual_return_date = datetime.utcnow().date()
    
    asset.status = 'in_stock'
    
    log = LifecycleLog(
        asset_id=asset.id,
        action='归还',
        description=f'资产 {asset.name} 已归还',
        operator_id=current_user.id
    )
    
    db.session.add(log)
    db.session.commit()
    
    flash('资产归还成功！', 'success')
    return redirect(url_for('assets.detail', asset_id=asset_id))
