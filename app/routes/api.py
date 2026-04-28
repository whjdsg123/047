from datetime import datetime
from flask import Blueprint, request, jsonify, current_app
from flask_login import login_required, current_user
from flask_mail import Message
from app import db, mail
from app.models import (
    RFIDTag, RFIDReader, ScanRecord, Asset, 
    Location, Alert, InventoryRecord, InventorySession,
    BorrowRecord, BorrowRequest, LocationHistory, LifecycleLog
)
from app.services.rfid_service import RFIDService
import random

api = Blueprint('api', __name__)
rfid_service = RFIDService()


def check_authorized_movement(asset, from_location, to_location):
    if not asset or not from_location or not to_location:
        return True, None
    
    if asset.is_borrowed():
        active_borrow = BorrowRecord.query.filter_by(
            asset_id=asset.id,
            status='active'
        ).first()
        
        if active_borrow:
            if active_borrow.to_location_id == to_location.id:
                return True, 'authorized_borrow_destination'
            elif active_borrow.from_location_id == to_location.id:
                return True, 'authorized_borrow_return'
            else:
                pending_requests = BorrowRequest.query.filter_by(
                    asset_id=asset.id,
                    status='approved'
                ).filter(
                    BorrowRequest.to_location_id == to_location.id
                ).first()
                
                if pending_requests:
                    return True, 'authorized_approved_request'
    
    if from_location.id == to_location.id:
        return True, 'same_location'
    
    if from_location.is_restricted:
        return False, 'unauthorized_exit_restricted'
    
    return True, 'normal_movement'


def record_location_change(asset, from_location, to_location, change_type, source, 
                           reader=None, borrow_request=None, borrow_record=None,
                           operator=None, is_authorized=True, comments=None):
    try:
        location_history = LocationHistory(
            asset_id=asset.id,
            from_location_id=from_location.id if from_location else None,
            to_location_id=to_location.id if to_location else None,
            change_type=change_type,
            source=source,
            source_reader_id=reader.id if reader else None,
            borrow_request_id=borrow_request.id if borrow_request else None,
            borrow_record_id=borrow_record.id if borrow_record else None,
            operator_id=operator.id if operator else None,
            comments=comments,
            is_authorized=is_authorized
        )
        db.session.add(location_history)
        
        old_location_name = from_location.name if from_location else '未知位置'
        new_location_name = to_location.name if to_location else '未知位置'
        
        lifecycle_log = LifecycleLog(
            asset_id=asset.id,
            action=change_type,
            description=f'资产从 {old_location_name} 移动到 {new_location_name}',
            from_location_id=from_location.id if from_location else None,
            to_location_id=to_location.id if to_location else None,
            operator_id=operator.id if operator else None
        )
        db.session.add(lifecycle_log)
        
        return True
    except Exception as e:
        current_app.logger.error(f'Error recording location change: {e}')
        return False


def create_alert(alert_type, asset, rfid_tag, reader, message, send_email=True):
    try:
        alert = Alert(
            type=alert_type,
            asset_id=asset.id if asset else None,
            rfid_tag_id=rfid_tag.id if rfid_tag else None,
            reader_id=reader.id if reader else None,
            message=message,
            is_read=False,
            is_sent=False
        )
        db.session.add(alert)
        db.session.flush()
        
        if send_email:
            try:
                msg = Message(
                    subject=f'资产异常报警 - {alert_type}',
                    recipients=current_app.config['ALERT_RECEIVERS'],
                    body=f'''
资产异常报警通知

报警类型: {alert_type}
资产名称: {asset.name if asset else '未知'}
RFID标签ID: {rfid_tag.tag_id if rfid_tag else '未知'}
检测位置: {reader.location.name if reader and reader.location else '未知'}
检测阅读器: {reader.name if reader else '未知'}
检测时间: {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')}

详细信息:
{message}

请立即核实资产状态。
                    '''
                )
                mail.send(msg)
                alert.is_sent = True
                db.session.commit()
            except Exception as e:
                current_app.logger.error(f'Error sending alert email: {e}')
        
        return alert
    except Exception as e:
        current_app.logger.error(f'Error creating alert: {e}')
        return None


@api.route('/rfid/scan', methods=['POST'])
def rfid_scan():
    data = request.get_json()
    
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    
    reader_id = data.get('reader_id')
    tag_ids = data.get('tag_ids', [])
    rssi_values = data.get('rssi_values', {})
    
    if not reader_id or not tag_ids:
        return jsonify({'error': 'Missing required fields'}), 400
    
    reader = RFIDReader.query.filter_by(reader_id=reader_id).first()
    
    if not reader:
        return jsonify({'error': 'Invalid reader ID'}), 404
    
    if not reader.is_active:
        return jsonify({'error': 'Reader is not active'}), 400
    
    results = []
    alerts_triggered = []
    location_changes = []
    
    for tag_id in tag_ids:
        rfid_tag = RFIDTag.query.filter_by(tag_id=tag_id).first()
        
        if rfid_tag:
            rssi = rssi_values.get(tag_id)
            scan_record = ScanRecord(
                tag_id=rfid_tag.id,
                reader_id=reader.id,
                scan_time=datetime.utcnow(),
                rssi=rssi,
                is_authorized=True
            )
            
            if rfid_tag.asset and reader.is_fixed() and reader.location:
                asset = rfid_tag.asset
                current_asset_location = asset.location
                
                if current_asset_location:
                    is_authorized, auth_reason = check_authorized_movement(
                        asset, current_asset_location, reader.location
                    )
                    
                    scan_record.is_authorized = is_authorized
                    
                    if not is_authorized:
                        alert_message = (
                            f'资产 {asset.name} (标签ID: {tag_id}) 在 {reader.location.name} '
                            f'被检测到未经授权的移动。'
                            f'原位置: {current_asset_location.name}, '
                            f'检测位置: {reader.location.name}'
                        )
                        
                        alert = create_alert(
                            alert_type='unauthorized_movement',
                            asset=asset,
                            rfid_tag=rfid_tag,
                            reader=reader,
                            message=alert_message
                        )
                        if alert:
                            alerts_triggered.append(alert)
                        
                        record_location_change(
                            asset=asset,
                            from_location=current_asset_location,
                            to_location=reader.location,
                            change_type='异常移动',
                            source='rfid_scan',
                            reader=reader,
                            is_authorized=False,
                            comments=f'未经授权从 {current_asset_location.name} 移动到 {reader.location.name}'
                        )
                        location_changes.append({
                            'asset_id': asset.id,
                            'asset_name': asset.name,
                            'from': current_asset_location.name,
                            'to': reader.location.name,
                            'status': 'unauthorized'
                        })
                    
                    elif auth_reason == 'authorized_borrow_destination':
                        record_location_change(
                            asset=asset,
                            from_location=current_asset_location,
                            to_location=reader.location,
                            change_type='借出移动',
                            source='rfid_scan',
                            reader=reader,
                            is_authorized=True,
                            comments='授权借出到达目的地'
                        )
                        
                        if current_asset_location.id != reader.location.id:
                            asset.location_id = reader.location.id
                            location_changes.append({
                                'asset_id': asset.id,
                                'asset_name': asset.name,
                                'from': current_asset_location.name,
                                'to': reader.location.name,
                                'status': 'authorized_borrow'
                            })
                    
                    elif auth_reason == 'authorized_borrow_return':
                        record_location_change(
                            asset=asset,
                            from_location=current_asset_location,
                            to_location=reader.location,
                            change_type='归还移动',
                            source='rfid_scan',
                            reader=reader,
                            is_authorized=True,
                            comments='授权归还到达原位置'
                        )
                        
                        if current_asset_location.id != reader.location.id:
                            asset.location_id = reader.location.id
                            location_changes.append({
                                'asset_id': asset.id,
                                'asset_name': asset.name,
                                'from': current_asset_location.name,
                                'to': reader.location.name,
                                'status': 'authorized_return'
                            })
                    
                    elif auth_reason != 'same_location':
                        if current_asset_location.id != reader.location.id:
                            record_location_change(
                                asset=asset,
                                from_location=current_asset_location,
                                to_location=reader.location,
                                change_type='位置更新',
                                source='rfid_scan',
                                reader=reader,
                                is_authorized=True,
                                comments=f'通过RFID扫描自动更新位置'
                            )
                            
                            asset.location_id = reader.location.id
                            location_changes.append({
                                'asset_id': asset.id,
                                'asset_name': asset.name,
                                'from': current_asset_location.name,
                                'to': reader.location.name,
                                'status': 'auto_updated'
                            })
            
            db.session.add(scan_record)
            results.append({
                'tag_id': tag_id,
                'status': 'recorded',
                'asset_id': rfid_tag.asset.id if rfid_tag.asset else None,
                'asset_name': rfid_tag.asset.name if rfid_tag.asset else None,
                'is_authorized': scan_record.is_authorized
            })
        else:
            results.append({
                'tag_id': tag_id,
                'status': 'unknown_tag'
            })
    
    reader.last_heartbeat = datetime.utcnow()
    db.session.commit()
    
    return jsonify({
        'success': True,
        'results': results,
        'alerts_count': len(alerts_triggered),
        'location_changes': location_changes
    })

@api.route('/rfid/mock/scan', methods=['POST'])
@login_required
def mock_rfid_scan():
    data = request.get_json() or {}
    reader_type = data.get('reader_type', 'handheld')
    location_id = data.get('location_id')
    
    mock_tags = RFIDTag.query.filter_by(status='assigned').all()
    
    if location_id:
        location = Location.query.get(location_id)
        if location:
            mock_tags = [
                tag for tag in mock_tags 
                if tag.asset and tag.asset.location_id == location_id
            ]
    
    scanned_tags = []
    if mock_tags:
        num_tags_to_scan = random.randint(1, min(len(mock_tags), 10))
        selected_tags = random.sample(mock_tags, num_tags_to_scan)
        
        for tag in selected_tags:
            scanned_tags.append({
                'tag_id': tag.tag_id,
                'rssi': random.randint(-80, -30)
            })
    
    return jsonify({
        'success': True,
        'scanned_tags': scanned_tags,
        'reader_type': reader_type,
        'location_id': location_id,
        'total_tags_available': len(mock_tags)
    })

@api.route('/rfid/readers')
@login_required
def list_readers():
    readers = RFIDReader.query.all()
    
    result = []
    for reader in readers:
        result.append({
            'id': reader.id,
            'reader_id': reader.reader_id,
            'name': reader.name,
            'type': reader.type,
            'location': {
                'id': reader.location.id,
                'name': reader.location.name
            } if reader.location else None,
            'is_active': reader.is_active,
            'last_heartbeat': reader.last_heartbeat.isoformat() if reader.last_heartbeat else None
        })
    
    return jsonify({'success': True, 'readers': result})

@api.route('/rfid/readers/<int:reader_id>/heartbeat', methods=['POST'])
def reader_heartbeat(reader_id):
    reader = RFIDReader.query.get_or_404(reader_id)
    reader.last_heartbeat = datetime.utcnow()
    db.session.commit()
    
    return jsonify({'success': True, 'message': 'Heartbeat received'})

@api.route('/inventory/<int:session_id>/scan', methods=['POST'])
@login_required
def inventory_scan(session_id):
    session = InventorySession.query.get_or_404(session_id)
    
    if not session.is_in_progress():
        return jsonify({'error': 'Inventory session not in progress'}), 400
    
    data = request.get_json()
    scanned_tags = data.get('tag_ids', []) if data else []
    
    if not scanned_tags:
        return jsonify({'error': 'No tags provided'}), 400
    
    processed = []
    for tag_id in scanned_tags:
        existing_record = InventoryRecord.query.filter_by(
            session_id=session_id,
            expected_tag_id=tag_id
        ).first()
        
        if existing_record:
            existing_record.status = 'found'
            existing_record.scanned_tag_id = tag_id
            existing_record.operator_id = current_user.id
            processed.append({
                'tag_id': tag_id,
                'status': 'found',
                'asset_name': existing_record.asset.name if existing_record.asset else None
            })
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
                processed.append({
                    'tag_id': tag_id,
                    'status': 'unexpected',
                    'asset_name': rfid_tag.asset.name
                })
            else:
                processed.append({
                    'tag_id': tag_id,
                    'status': 'unknown'
                })
    
    db.session.commit()
    
    return jsonify({
        'success': True,
        'processed': processed,
        'total': len(processed)
    })

@api.route('/assets/search')
@login_required
def search_assets():
    query = request.args.get('q', '')
    
    if len(query) < 2:
        return jsonify({'error': 'Query too short'}), 400
    
    assets = Asset.query.filter(
        db.or_(
            Asset.name.contains(query),
            Asset.model.contains(query),
            Asset.serial_number.contains(query)
        )
    ).limit(20).all()
    
    result = []
    for asset in assets:
        result.append({
            'id': asset.id,
            'name': asset.name,
            'model': asset.model,
            'serial_number': asset.serial_number,
            'status': asset.status,
            'location': asset.location.name if asset.location else None,
            'rfid_tag_id': asset.rfid_tag.tag_id if asset.rfid_tag else None
        })
    
    return jsonify({'success': True, 'assets': result})

@api.route('/tags/<tag_id>/info')
@login_required
def get_tag_info(tag_id):
    rfid_tag = RFIDTag.query.filter_by(tag_id=tag_id).first()
    
    if not rfid_tag:
        return jsonify({'error': 'Tag not found'}), 404
    
    last_scan = ScanRecord.query.filter_by(tag_id=rfid_tag.id).order_by(
        ScanRecord.scan_time.desc()
    ).first()
    
    result = {
        'tag_id': rfid_tag.tag_id,
        'status': rfid_tag.status,
        'asset': {
            'id': rfid_tag.asset.id,
            'name': rfid_tag.asset.name,
            'model': rfid_tag.asset.model,
            'status': rfid_tag.asset.status,
            'location': rfid_tag.asset.location.name if rfid_tag.asset.location else None
        } if rfid_tag.asset else None,
        'last_scan': {
            'reader_name': last_scan.reader.name if last_scan and last_scan.reader else None,
            'location': last_scan.reader.location.name if last_scan and last_scan.reader and last_scan.reader.location else None,
            'scan_time': last_scan.scan_time.isoformat() if last_scan else None,
            'rssi': last_scan.rssi if last_scan else None
        } if last_scan else None
    }
    
    return jsonify({'success': True, 'tag_info': result})
