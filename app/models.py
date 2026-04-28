from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import UserMixin
from app import db, login_manager

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), nullable=False, default='user')
    email = db.Column(db.String(120), unique=True, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    assets = db.relationship('Asset', backref='creator', lazy='dynamic')
    inventory_records = db.relationship('InventoryRecord', backref='operator', lazy='dynamic')
    borrow_records = db.relationship('BorrowRecord', backref='operator', lazy='dynamic')
    
    @property
    def password(self):
        raise AttributeError('password is not a readable attribute')
    
    @password.setter
    def password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def verify_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    def is_admin(self):
        return self.role == 'admin'
    
    def __repr__(self):
        return f'<User {self.username}>'

class Location(db.Model):
    __tablename__ = 'locations'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    floor = db.Column(db.String(20), nullable=True)
    room_number = db.Column(db.String(50), nullable=True)
    description = db.Column(db.Text, nullable=True)
    svg_position_x = db.Column(db.Float, nullable=True)
    svg_position_y = db.Column(db.Float, nullable=True)
    svg_id = db.Column(db.String(100), nullable=True)
    is_restricted = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    assets = db.relationship('Asset', backref='location', lazy='dynamic')
    rfid_readers = db.relationship('RFIDReader', backref='location', lazy='dynamic')
    
    def __repr__(self):
        return f'<Location {self.name}>'

class RFIDReader(db.Model):
    __tablename__ = 'rfid_readers'
    
    id = db.Column(db.Integer, primary_key=True)
    reader_id = db.Column(db.String(64), unique=True, nullable=False, index=True)
    name = db.Column(db.String(100), nullable=False)
    type = db.Column(db.String(20), nullable=False)
    location_id = db.Column(db.Integer, db.ForeignKey('locations.id'), nullable=True)
    serial_port = db.Column(db.String(50), nullable=True)
    baud_rate = db.Column(db.Integer, default=9600)
    is_active = db.Column(db.Boolean, default=True)
    last_heartbeat = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    scan_records = db.relationship('ScanRecord', backref='reader', lazy='dynamic')
    
    def is_handheld(self):
        return self.type == 'handheld'
    
    def is_fixed(self):
        return self.type == 'fixed'
    
    def __repr__(self):
        return f'<RFIDReader {self.name}>'

class RFIDTag(db.Model):
    __tablename__ = 'rfid_tags'
    
    id = db.Column(db.Integer, primary_key=True)
    tag_id = db.Column(db.String(64), unique=True, nullable=False, index=True)
    status = db.Column(db.String(20), nullable=False, default='available')
    asset_id = db.Column(db.Integer, db.ForeignKey('assets.id'), nullable=True, unique=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    scan_records = db.relationship('ScanRecord', backref='tag', lazy='dynamic')
    
    def is_available(self):
        return self.status == 'available'
    
    def is_assigned(self):
        return self.status == 'assigned'
    
    def is_lost(self):
        return self.status == 'lost'
    
    def __repr__(self):
        return f'<RFIDTag {self.tag_id}>'

class Asset(db.Model):
    __tablename__ = 'assets'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    model = db.Column(db.String(100), nullable=True)
    serial_number = db.Column(db.String(100), nullable=True)
    purchase_date = db.Column(db.Date, nullable=True)
    purchase_price = db.Column(db.Numeric(10, 2), nullable=True)
    status = db.Column(db.String(20), nullable=False, default='in_stock')
    location_id = db.Column(db.Integer, db.ForeignKey('locations.id'), nullable=True)
    rfid_tag_id = db.Column(db.Integer, db.ForeignKey('rfid_tags.id'), nullable=True, unique=True)
    creator_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    rfid_tag = db.relationship('RFIDTag', backref=db.backref('asset', uselist=False))
    lifecycle_logs = db.relationship('LifecycleLog', backref='asset', lazy='dynamic')
    borrow_records = db.relationship('BorrowRecord', backref='asset', lazy='dynamic')
    
    def is_in_stock(self):
        return self.status == 'in_stock'
    
    def is_borrowed(self):
        return self.status == 'borrowed'
    
    def is_maintenance(self):
        return self.status == 'maintenance'
    
    def is_retired(self):
        return self.status == 'retired'
    
    def __repr__(self):
        return f'<Asset {self.name}>'

class LifecycleLog(db.Model):
    __tablename__ = 'lifecycle_logs'
    
    id = db.Column(db.Integer, primary_key=True)
    asset_id = db.Column(db.Integer, db.ForeignKey('assets.id'), nullable=False)
    action = db.Column(db.String(50), nullable=False)
    description = db.Column(db.Text, nullable=True)
    from_location_id = db.Column(db.Integer, db.ForeignKey('locations.id'), nullable=True)
    to_location_id = db.Column(db.Integer, db.ForeignKey('locations.id'), nullable=True)
    operator_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f'<LifecycleLog {self.asset_id} - {self.action}>'

class BorrowRequest(db.Model):
    __tablename__ = 'borrow_requests'
    
    id = db.Column(db.Integer, primary_key=True)
    asset_id = db.Column(db.Integer, db.ForeignKey('assets.id'), nullable=False)
    requester_name = db.Column(db.String(100), nullable=False)
    requester_department = db.Column(db.String(100), nullable=True)
    requester_contact = db.Column(db.String(50), nullable=True)
    purpose = db.Column(db.String(500), nullable=False)
    expected_borrow_date = db.Column(db.Date, nullable=True)
    expected_return_date = db.Column(db.Date, nullable=True)
    to_location_id = db.Column(db.Integer, db.ForeignKey('locations.id'), nullable=True)
    
    status = db.Column(db.String(20), nullable=False, default='pending')
    requester_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    approver_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    approval_comments = db.Column(db.Text, nullable=True)
    approved_at = db.Column(db.DateTime, nullable=True)
    rejected_at = db.Column(db.DateTime, nullable=True)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    asset = db.relationship('Asset', backref='borrow_requests', lazy=True)
    to_location = db.relationship('Location', backref='incoming_requests', lazy=True)
    
    def is_pending(self):
        return self.status == 'pending'
    
    def is_approved(self):
        return self.status == 'approved'
    
    def is_rejected(self):
        return self.status == 'rejected'
    
    def is_completed(self):
        return self.status == 'completed'
    
    def is_cancelled(self):
        return self.status == 'cancelled'
    
    def can_approve(self):
        return self.is_pending()
    
    def can_reject(self):
        return self.is_pending()
    
    def can_cancel(self):
        return self.is_pending()
    
    def __repr__(self):
        return f'<BorrowRequest {self.id} - {self.status}>'


class BorrowRecord(db.Model):
    __tablename__ = 'borrow_records'
    
    id = db.Column(db.Integer, primary_key=True)
    asset_id = db.Column(db.Integer, db.ForeignKey('assets.id'), nullable=False)
    borrow_request_id = db.Column(db.Integer, db.ForeignKey('borrow_requests.id'), nullable=True)
    borrower_name = db.Column(db.String(100), nullable=False)
    borrower_department = db.Column(db.String(100), nullable=True)
    borrower_contact = db.Column(db.String(50), nullable=True)
    expected_return_date = db.Column(db.Date, nullable=True)
    actual_return_date = db.Column(db.Date, nullable=True)
    from_location_id = db.Column(db.Integer, db.ForeignKey('locations.id'), nullable=True)
    to_location_id = db.Column(db.Integer, db.ForeignKey('locations.id'), nullable=True)
    
    status = db.Column(db.String(20), nullable=False, default='active')
    operator_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    borrow_request = db.relationship('BorrowRequest', backref='borrow_record', uselist=False)
    from_location = db.relationship('Location', foreign_keys=[from_location_id], backref='outgoing_borrows', lazy=True)
    to_location = db.relationship('Location', foreign_keys=[to_location_id], backref='incoming_borrows', lazy=True)
    
    def is_active(self):
        return self.status == 'active'
    
    def is_returned(self):
        return self.status == 'returned'
    
    def is_overdue(self):
        if self.expected_return_date and self.is_active():
            return datetime.utcnow().date() > self.expected_return_date
        return False
    
    def __repr__(self):
        return f'<BorrowRecord {self.asset_id} - {self.borrower_name}>'


class LocationHistory(db.Model):
    __tablename__ = 'location_history'
    
    id = db.Column(db.Integer, primary_key=True)
    asset_id = db.Column(db.Integer, db.ForeignKey('assets.id'), nullable=False)
    from_location_id = db.Column(db.Integer, db.ForeignKey('locations.id'), nullable=True)
    to_location_id = db.Column(db.Integer, db.ForeignKey('locations.id'), nullable=True)
    
    change_type = db.Column(db.String(50), nullable=False)
    source = db.Column(db.String(50), nullable=False)
    source_reader_id = db.Column(db.Integer, db.ForeignKey('rfid_readers.id'), nullable=True)
    borrow_request_id = db.Column(db.Integer, db.ForeignKey('borrow_requests.id'), nullable=True)
    borrow_record_id = db.Column(db.Integer, db.ForeignKey('borrow_records.id'), nullable=True)
    
    operator_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    comments = db.Column(db.Text, nullable=True)
    is_authorized = db.Column(db.Boolean, default=True)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    asset = db.relationship('Asset', backref='location_history', lazy=True)
    from_location = db.relationship('Location', foreign_keys=[from_location_id], backref='outgoing_history', lazy=True)
    to_location = db.relationship('Location', foreign_keys=[to_location_id], backref='incoming_history', lazy=True)
    source_reader = db.relationship('RFIDReader', backref='location_changes', lazy=True)
    
    def is_from_rfid_scan(self):
        return self.source == 'rfid_scan'
    
    def is_from_manual(self):
        return self.source == 'manual'
    
    def is_from_borrow(self):
        return self.source == 'borrow'
    
    def is_from_return(self):
        return self.source == 'return'
    
    def is_from_inventory(self):
        return self.source == 'inventory'
    
    def __repr__(self):
        return f'<LocationHistory {self.asset_id} - {self.change_type}>'

class InventorySession(db.Model):
    __tablename__ = 'inventory_sessions'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    location_id = db.Column(db.Integer, db.ForeignKey('locations.id'), nullable=True)
    status = db.Column(db.String(20), nullable=False, default='pending')
    start_time = db.Column(db.DateTime, nullable=True)
    end_time = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    records = db.relationship('InventoryRecord', backref='session', lazy='dynamic')
    
    def is_pending(self):
        return self.status == 'pending'
    
    def is_in_progress(self):
        return self.status == 'in_progress'
    
    def is_completed(self):
        return self.status == 'completed'
    
    def __repr__(self):
        return f'<InventorySession {self.name}>'

class InventoryRecord(db.Model):
    __tablename__ = 'inventory_records'
    
    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey('inventory_sessions.id'), nullable=False)
    asset_id = db.Column(db.Integer, db.ForeignKey('assets.id'), nullable=False)
    expected_tag_id = db.Column(db.String(64), nullable=False)
    scanned_tag_id = db.Column(db.String(64), nullable=True)
    status = db.Column(db.String(20), nullable=False)
    operator_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def is_found(self):
        return self.status == 'found'
    
    def is_missing(self):
        return self.status == 'missing'
    
    def is_unexpected(self):
        return self.status == 'unexpected'
    
    def __repr__(self):
        return f'<InventoryRecord {self.asset_id} - {self.status}>'

class ScanRecord(db.Model):
    __tablename__ = 'scan_records'
    
    id = db.Column(db.Integer, primary_key=True)
    tag_id = db.Column(db.Integer, db.ForeignKey('rfid_tags.id'), nullable=False)
    reader_id = db.Column(db.Integer, db.ForeignKey('rfid_readers.id'), nullable=False)
    scan_time = db.Column(db.DateTime, default=datetime.utcnow)
    rssi = db.Column(db.Integer, nullable=True)
    is_authorized = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f'<ScanRecord {self.tag_id} at {self.scan_time}>'

class Alert(db.Model):
    __tablename__ = 'alerts'
    
    id = db.Column(db.Integer, primary_key=True)
    type = db.Column(db.String(50), nullable=False)
    asset_id = db.Column(db.Integer, db.ForeignKey('assets.id'), nullable=True)
    rfid_tag_id = db.Column(db.Integer, db.ForeignKey('rfid_tags.id'), nullable=True)
    reader_id = db.Column(db.Integer, db.ForeignKey('rfid_readers.id'), nullable=True)
    message = db.Column(db.Text, nullable=False)
    is_read = db.Column(db.Boolean, default=False)
    is_sent = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f'<Alert {self.type} - {self.message[:50]}>'
