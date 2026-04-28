from datetime import datetime
from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from flask_mail import Message
from app import db, mail
from app.models import (
    RFIDTag, RFIDReader, ScanRecord, Asset, 
    Location, Alert, InventoryRecord, InventorySession
)
from app.services.rfid_service import RFIDService
import random

api = Blueprint('api', __name__)
rfid_service = RFIDService()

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
            
            if reader.is_fixed() and reader.location:
                if rfid_tag.asset and rfid_tag.asset.location_id != reader.location_id:
                    if reader.location.is_restricted:
                        scan_record.is_authorized = False
                        
                        alert = Alert(
                            type='unauthorized_movement',
                            asset_id=rfid_tag.asset.id,
                            rfid_tag_id=rfid_tag.id,
                            reader_id=reader.id,
                            message=f'资产 {rfid_tag.asset.name} (标签ID: {tag_id}) 在 {reader.location.name} 被检测到未经授权的移动',
                            is_read=False,
                            is_sent=False
                        )
                        db.session.add(alert)
                        alerts_triggered.append(alert)
            
            db.session.add(scan_record)
            results.append({
                'tag_id': tag_id,
                'status': 'recorded',
                'asset_id': rfid_tag.asset.id if rfid_tag.asset else None
            })
        else:
            results.append({
                'tag_id': tag_id,
                'status': 'unknown_tag'
            })
    
    reader.last_heartbeat = datetime.utcnow()
    db.session.commit()
    
    for alert in alerts_triggered:
        try:
            from flask import current_app
            msg = Message(
                subject=f'资产异常报警 - {alert.type}',
                recipients=current_app.config['ALERT_RECEIVERS'],
                body=f'''
                资产异常报警通知
                
                报警类型: {alert.type}
                资产名称: {alert.asset.name if alert.asset else '未知'}
                RFID标签ID: {alert.rfid_tag.tag_id if alert.rfid_tag else '未知'}
                检测位置: {alert.reader.location.name if alert.reader and alert.reader.location else '未知'}
                检测时间: {alert.created_at}
                详细信息: {alert.message}
                
                请立即核实资产状态。
                '''
            )
            mail.send(msg)
            alert.is_sent = True
            db.session.commit()
        except Exception as e:
            print(f'Error sending alert email: {e}')
    
    return jsonify({
        'success': True,
        'results': results,
        'alerts_count': len(alerts_triggered)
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
