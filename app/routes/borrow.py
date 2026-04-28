from datetime import datetime
from flask import Blueprint, render_template, redirect, url_for, request, flash, jsonify
from flask_login import login_required, current_user
from flask_mail import Message
from app import db, mail
from app.models import (
    Asset, Location, BorrowRequest, BorrowRecord, 
    LifecycleLog, LocationHistory, User
)

borrow = Blueprint('borrow', __name__, url_prefix='/borrow')


@borrow.route('/')
@login_required
def list_requests():
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    status = request.args.get('status', '')
    
    query = BorrowRequest.query
    
    if status:
        query = query.filter_by(status=status)
    elif current_user.is_admin():
        pass
    else:
        query = query.filter(
            (BorrowRequest.requester_id == current_user.id) |
            (BorrowRequest.status == 'approved')
        )
    
    pagination = query.order_by(BorrowRequest.created_at.desc()).paginate(page=page, per_page=per_page)
    
    return render_template('borrow/list.html', 
                          pagination=pagination,
                          current_status=status)


@borrow.route('/create', methods=['GET', 'POST'])
@login_required
def create_request():
    if request.method == 'POST':
        asset_id = request.form.get('asset_id', type=int)
        requester_name = request.form.get('requester_name')
        requester_department = request.form.get('requester_department')
        requester_contact = request.form.get('requester_contact')
        purpose = request.form.get('purpose')
        
        expected_borrow_date_str = request.form.get('expected_borrow_date')
        expected_return_date_str = request.form.get('expected_return_date')
        to_location_id = request.form.get('to_location_id', type=int)
        
        expected_borrow_date = None
        if expected_borrow_date_str:
            try:
                expected_borrow_date = datetime.strptime(expected_borrow_date_str, '%Y-%m-%d').date()
            except ValueError:
                flash('借出日期格式不正确。', 'danger')
                return redirect(url_for('borrow.create_request'))
        
        expected_return_date = None
        if expected_return_date_str:
            try:
                expected_return_date = datetime.strptime(expected_return_date_str, '%Y-%m-%d').date()
            except ValueError:
                flash('归还日期格式不正确。', 'danger')
                return redirect(url_for('borrow.create_request'))
        
        asset = Asset.query.get(asset_id)
        if not asset:
            flash('资产不存在。', 'danger')
            return redirect(url_for('borrow.create_request'))
        
        if not asset.is_in_stock():
            flash('该资产当前不可借用。', 'danger')
            return redirect(url_for('borrow.create_request'))
        
        pending_request = BorrowRequest.query.filter_by(
            asset_id=asset_id,
            status='pending'
        ).first()
        
        if pending_request:
            flash('该资产已有待审批的外借申请。', 'danger')
            return redirect(url_for('borrow.create_request'))
        
        borrow_request = BorrowRequest(
            asset_id=asset_id,
            requester_name=requester_name,
            requester_department=requester_department,
            requester_contact=requester_contact,
            purpose=purpose,
            expected_borrow_date=expected_borrow_date,
            expected_return_date=expected_return_date,
            to_location_id=to_location_id,
            status='pending',
            requester_id=current_user.id
        )
        
        db.session.add(borrow_request)
        db.session.commit()
        
        try:
            admins = User.query.filter_by(role='admin').all()
            admin_emails = [admin.email for admin in admins if admin.email]
            
            if admin_emails:
                from flask import current_app
                msg = Message(
                    subject=f'新外借申请 - {asset.name}',
                    recipients=admin_emails,
                    body=f'''
新外借申请通知

资产信息:
- 资产名称: {asset.name}
- 资产型号: {asset.model or '无'}
- 当前位置: {asset.location.name if asset.location else '未知'}

申请人信息:
- 申请人: {requester_name}
- 部门: {requester_department or '未填写'}
- 联系方式: {requester_contact or '未填写'}

外借详情:
- 借出用途: {purpose}
- 预计借出日期: {expected_borrow_date or '未指定'}
- 预计归还日期: {expected_return_date or '未指定'}
- 目标位置: {Location.query.get(to_location_id).name if to_location_id else '未指定'}

请及时审批此申请。
申请链接: {url_for('borrow.request_detail', request_id=borrow_request.id, _external=True)}
                    '''
                )
                mail.send(msg)
        except Exception as e:
            print(f'Error sending notification email: {e}')
        
        flash('外借申请已提交，请等待审批。', 'success')
        return redirect(url_for('borrow.request_detail', request_id=borrow_request.id))
    
    assets = Asset.query.filter_by(status='in_stock').all()
    locations = Location.query.all()
    
    return render_template('borrow/create.html', 
                          assets=assets,
                          locations=locations)


@borrow.route('/request/<int:request_id>')
@login_required
def request_detail(request_id):
    borrow_request = BorrowRequest.query.get_or_404(request_id)
    
    if not current_user.is_admin() and borrow_request.requester_id != current_user.id:
        flash('您没有权限查看此申请。', 'danger')
        return redirect(url_for('borrow.list_requests'))
    
    return render_template('borrow/detail.html', borrow_request=borrow_request)


@borrow.route('/request/<int:request_id>/approve', methods=['POST'])
@login_required
def approve_request(request_id):
    if not current_user.is_admin():
        flash('您没有权限审批此申请。', 'danger')
        return redirect(url_for('borrow.list_requests'))
    
    borrow_request = BorrowRequest.query.get_or_404(request_id)
    
    if not borrow_request.can_approve():
        flash('此申请不可审批。', 'danger')
        return redirect(url_for('borrow.request_detail', request_id=request_id))
    
    approval_comments = request.form.get('approval_comments', '')
    
    asset = borrow_request.asset
    
    old_location = asset.location
    
    borrow_request.status = 'approved'
    borrow_request.approver_id = current_user.id
    borrow_request.approval_comments = approval_comments
    borrow_request.approved_at = datetime.utcnow()
    
    borrow_record = BorrowRecord(
        asset_id=asset.id,
        borrow_request_id=borrow_request.id,
        borrower_name=borrow_request.requester_name,
        borrower_department=borrow_request.requester_department,
        borrower_contact=borrow_request.requester_contact,
        expected_return_date=borrow_request.expected_return_date,
        from_location_id=old_location.id if old_location else None,
        to_location_id=borrow_request.to_location_id,
        status='active',
        operator_id=current_user.id,
        notes=approval_comments
    )
    
    asset.status = 'borrowed'
    
    lifecycle_log = LifecycleLog(
        asset_id=asset.id,
        action='借出批准',
        description=f'资产 {asset.name} 外借申请已批准，借用人: {borrow_request.requester_name}',
        from_location_id=old_location.id if old_location else None,
        to_location_id=borrow_request.to_location_id,
        operator_id=current_user.id
    )
    
    if old_location and borrow_request.to_location_id:
        to_location = Location.query.get(borrow_request.to_location_id)
        
        LocationHistory(
            asset_id=asset.id,
            from_location_id=old_location.id,
            to_location_id=borrow_request.to_location_id,
            change_type='外借移动',
            source='borrow',
            borrow_request_id=borrow_request.id,
            borrow_record_id=borrow_record.id,
            operator_id=current_user.id,
            comments=f'外借批准，从 {old_location.name} 移动到 {to_location.name if to_location else "未知"}',
            is_authorized=True
        )
    
    db.session.add(borrow_record)
    db.session.add(lifecycle_log)
    db.session.commit()
    
    try:
        if borrow_request.requester_id:
            requester = User.query.get(borrow_request.requester_id)
            if requester and requester.email:
                msg = Message(
                    subject=f'外借申请已批准 - {asset.name}',
                    recipients=[requester.email],
                    body=f'''
您的外借申请已批准

资产信息:
- 资产名称: {asset.name}
- 资产型号: {asset.model or '无'}

审批信息:
- 审批人: {current_user.username}
- 审批意见: {approval_comments or '无'}
- 审批时间: {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')}

请按时归还资产。
                    '''
                )
                mail.send(msg)
    except Exception as e:
        print(f'Error sending approval email: {e}')
    
    flash('外借申请已批准，资产状态已更新为借出。', 'success')
    return redirect(url_for('borrow.request_detail', request_id=request_id))


@borrow.route('/request/<int:request_id>/reject', methods=['POST'])
@login_required
def reject_request(request_id):
    if not current_user.is_admin():
        flash('您没有权限审批此申请。', 'danger')
        return redirect(url_for('borrow.list_requests'))
    
    borrow_request = BorrowRequest.query.get_or_404(request_id)
    
    if not borrow_request.can_reject():
        flash('此申请不可拒绝。', 'danger')
        return redirect(url_for('borrow.request_detail', request_id=request_id))
    
    approval_comments = request.form.get('approval_comments', '')
    
    borrow_request.status = 'rejected'
    borrow_request.approver_id = current_user.id
    borrow_request.approval_comments = approval_comments
    borrow_request.rejected_at = datetime.utcnow()
    
    db.session.commit()
    
    try:
        if borrow_request.requester_id:
            requester = User.query.get(borrow_request.requester_id)
            if requester and requester.email:
                asset = borrow_request.asset
                msg = Message(
                    subject=f'外借申请被拒绝 - {asset.name}',
                    recipients=[requester.email],
                    body=f'''
您的外借申请被拒绝

资产信息:
- 资产名称: {asset.name}
- 资产型号: {asset.model or '无'}

审批信息:
- 审批人: {current_user.username}
- 拒绝原因: {approval_comments or '无'}
- 审批时间: {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')}

如有疑问，请联系管理员。
                    '''
                )
                mail.send(msg)
    except Exception as e:
        print(f'Error sending rejection email: {e}')
    
    flash('外借申请已拒绝。', 'warning')
    return redirect(url_for('borrow.request_detail', request_id=request_id))


@borrow.route('/request/<int:request_id>/cancel', methods=['POST'])
@login_required
def cancel_request(request_id):
    borrow_request = BorrowRequest.query.get_or_404(request_id)
    
    if borrow_request.requester_id != current_user.id and not current_user.is_admin():
        flash('您没有权限取消此申请。', 'danger')
        return redirect(url_for('borrow.list_requests'))
    
    if not borrow_request.can_cancel():
        flash('此申请不可取消。', 'danger')
        return redirect(url_for('borrow.request_detail', request_id=request_id))
    
    borrow_request.status = 'cancelled'
    
    db.session.commit()
    
    flash('外借申请已取消。', 'info')
    return redirect(url_for('borrow.list_requests'))


@borrow.route('/api/assets/available')
@login_required
def get_available_assets():
    assets = Asset.query.filter_by(status='in_stock').all()
    
    result = []
    for asset in assets:
        result.append({
            'id': asset.id,
            'name': asset.name,
            'model': asset.model,
            'serial_number': asset.serial_number,
            'location': asset.location.name if asset.location else None,
            'rfid_tag_id': asset.rfid_tag.tag_id if asset.rfid_tag else None
        })
    
    return jsonify({'success': True, 'assets': result})


@borrow.route('/api/request/<int:request_id>')
@login_required
def get_request_api(request_id):
    borrow_request = BorrowRequest.query.get_or_404(request_id)
    
    if not current_user.is_admin() and borrow_request.requester_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    result = {
        'id': borrow_request.id,
        'asset_id': borrow_request.asset_id,
        'asset_name': borrow_request.asset.name if borrow_request.asset else None,
        'requester_name': borrow_request.requester_name,
        'requester_department': borrow_request.requester_department,
        'requester_contact': borrow_request.requester_contact,
        'purpose': borrow_request.purpose,
        'expected_borrow_date': borrow_request.expected_borrow_date.isoformat() if borrow_request.expected_borrow_date else None,
        'expected_return_date': borrow_request.expected_return_date.isoformat() if borrow_request.expected_return_date else None,
        'to_location_id': borrow_request.to_location_id,
        'to_location_name': borrow_request.to_location.name if borrow_request.to_location else None,
        'status': borrow_request.status,
        'requester_id': borrow_request.requester_id,
        'approver_id': borrow_request.approver_id,
        'approval_comments': borrow_request.approval_comments,
        'approved_at': borrow_request.approved_at.isoformat() if borrow_request.approved_at else None,
        'rejected_at': borrow_request.rejected_at.isoformat() if borrow_request.rejected_at else None,
        'created_at': borrow_request.created_at.isoformat()
    }
    
    return jsonify({'success': True, 'request': result})
