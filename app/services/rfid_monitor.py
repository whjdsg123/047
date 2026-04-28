import serial
import threading
import time
import requests
import json
from datetime import datetime
from queue import Queue
from flask import current_app

class RFIDReaderConnection:
    def __init__(self, reader_config, on_tag_read_callback=None, on_error_callback=None):
        self.reader_id = reader_config.get('reader_id')
        self.reader_db_id = reader_config.get('id')
        self.port = reader_config.get('serial_port', 'COM1')
        self.baud_rate = reader_config.get('baud_rate', 9600)
        self.reader_type = reader_config.get('type', 'fixed')
        self.location_id = reader_config.get('location_id')
        self.location_name = reader_config.get('location_name')
        
        self.serial_port = None
        self.is_connected = False
        self.is_running = False
        self.read_thread = None
        self.heartbeat_thread = None
        self.stop_event = threading.Event()
        self.lock = threading.Lock()
        
        self.on_tag_read = on_tag_read_callback
        self.on_error = on_error_callback
        
        self.tag_buffer = Queue()
        self.last_read_time = None
        self.read_count = 0
    
    def connect(self):
        try:
            with self.lock:
                if self.serial_port and self.serial_port.is_open:
                    self.serial_port.close()
                
                self.serial_port = serial.Serial(
                    port=self.port,
                    baudrate=self.baud_rate,
                    timeout=1,
                    parity=serial.PARITY_NONE,
                    stopbits=serial.STOPBITS_ONE,
                    bytesize=serial.EIGHTBITS
                )
                self.is_connected = True
                self._log(f"Connected to reader {self.reader_id} on {self.port}")
                return True
                
        except serial.SerialException as e:
            self._log(f"Failed to connect to {self.port}: {e}", error=True)
            if self.on_error:
                self.on_error(self.reader_id, str(e))
            return False
    
    def disconnect(self):
        self.is_running = False
        self.stop_event.set()
        
        if self.read_thread and self.read_thread.is_alive():
            self.read_thread.join(timeout=3)
        
        if self.heartbeat_thread and self.heartbeat_thread.is_alive():
            self.heartbeat_thread.join(timeout=2)
        
        with self.lock:
            if self.serial_port and self.serial_port.is_open:
                self.serial_port.close()
                self._log(f"Disconnected from reader {self.reader_id}")
        
        self.is_connected = False
    
    def start(self):
        if not self.is_connected:
            if not self.connect():
                return False
        
        self.is_running = True
        self.stop_event.clear()
        
        self.read_thread = threading.Thread(target=self._read_loop, daemon=True)
        self.read_thread.start()
        
        self.heartbeat_thread = threading.Thread(target=self._heartbeat_loop, daemon=True)
        self.heartbeat_thread.start()
        
        self._log(f"Reader {self.reader_id} started")
        return True
    
    def stop(self):
        self.disconnect()
    
    def _read_loop(self):
        buffer = b''
        
        while not self.stop_event.is_set() and self.is_running:
            try:
                with self.lock:
                    if self.serial_port and self.serial_port.is_open and self.serial_port.in_waiting > 0:
                        data = self.serial_port.read(self.serial_port.in_waiting)
                        buffer += data
                        
                        while b'\r\n' in buffer or b'\n' in buffer:
                            if b'\r\n' in buffer:
                                line, buffer = buffer.split(b'\r\n', 1)
                            else:
                                line, buffer = buffer.split(b'\n', 1)
                            
                            try:
                                tag_id = line.decode('ascii').strip()
                                if tag_id and len(tag_id) >= 8:
                                    self._handle_tag_read(tag_id)
                            except UnicodeDecodeError:
                                continue
                            except Exception as e:
                                self._log(f"Error processing tag: {e}", error=True)
                
                time.sleep(0.05)
                
            except Exception as e:
                self._log(f"Read loop error: {e}", error=True)
                time.sleep(1)
                
                if not self.stop_event.is_set():
                    self._log("Attempting to reconnect...")
                    self.connect()
    
    def _heartbeat_loop(self):
        while not self.stop_event.is_set():
            try:
                if self.on_tag_read:
                    self.on_tag_read(
                        reader_id=self.reader_id,
                        reader_db_id=self.reader_db_id,
                        tag_id=None,
                        is_heartbeat=True,
                        location_id=self.location_id
                    )
            except Exception as e:
                self._log(f"Heartbeat error: {e}", error=True)
            
            for _ in range(30):
                if self.stop_event.is_set():
                    break
                time.sleep(1)
    
    def _handle_tag_read(self, tag_id):
        self.last_read_time = datetime.now()
        self.read_count += 1
        
        self._log(f"Tag read: {tag_id}")
        
        if self.on_tag_read:
            self.on_tag_read(
                reader_id=self.reader_id,
                reader_db_id=self.reader_db_id,
                tag_id=tag_id,
                is_heartbeat=False,
                location_id=self.location_id,
                reader_type=self.reader_type,
                location_name=self.location_name
            )
    
    def send_command(self, command):
        with self.lock:
            if not self.is_connected or not self.serial_port:
                return False
            
            try:
                if isinstance(command, str):
                    command = command.encode('ascii')
                
                if not command.endswith(b'\r\n'):
                    command += b'\r\n'
                
                self.serial_port.write(command)
                return True
            except Exception as e:
                self._log(f"Error sending command: {e}", error=True)
                return False
    
    def _log(self, message, error=False):
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        level = 'ERROR' if error else 'INFO'
        print(f"[{timestamp}] [{level}] [Reader {self.reader_id}] {message}")
    
    def get_status(self):
        return {
            'reader_id': self.reader_id,
            'is_connected': self.is_connected,
            'is_running': self.is_running,
            'port': self.port,
            'baud_rate': self.baud_rate,
            'last_read_time': self.last_read_time.isoformat() if self.last_read_time else None,
            'read_count': self.read_count
        }


class RFIDMonitorManager:
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        
        self._initialized = True
        self.readers = {}
        self.reader_configs = {}
        self.is_running = False
        self.monitor_thread = None
        self.stop_event = threading.Event()
        
        self.tag_read_callbacks = []
        self.api_base_url = None
        self.app = None
    
    def init_app(self, app, api_base_url=None):
        self.app = app
        if api_base_url:
            self.api_base_url = api_base_url
    
    def add_tag_read_callback(self, callback):
        self.tag_read_callbacks.append(callback)
    
    def load_readers_from_config(self, readers_config):
        self.reader_configs = readers_config
        self._log(f"Loaded {len(readers_config)} reader configurations")
    
    def load_readers_from_database(self, db_session, RFIDReaderModel, LocationModel):
        try:
            readers = RFIDReaderModel.query.filter_by(is_active=True).all()
            configs = []
            
            for reader in readers:
                config = {
                    'id': reader.id,
                    'reader_id': reader.reader_id,
                    'name': reader.name,
                    'type': reader.type,
                    'serial_port': reader.serial_port,
                    'baud_rate': reader.baud_rate,
                    'location_id': reader.location_id,
                    'location_name': reader.location.name if reader.location else None
                }
                configs.append(config)
            
            self.load_readers_from_config(configs)
            self._log(f"Loaded {len(configs)} readers from database")
            return True
            
        except Exception as e:
            self._log(f"Error loading readers from database: {e}", error=True)
            return False
    
    def start(self):
        if self.is_running:
            self._log("Monitor already running")
            return True
        
        self.is_running = True
        self.stop_event.clear()
        
        for config in self.reader_configs:
            self._start_reader(config)
        
        self.monitor_thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self.monitor_thread.start()
        
        self._log("RFID Monitor Manager started")
        return True
    
    def stop(self):
        self._log("Stopping RFID Monitor Manager...")
        self.is_running = False
        self.stop_event.set()
        
        for reader_id, reader in list(self.readers.items()):
            try:
                reader.stop()
            except Exception as e:
                self._log(f"Error stopping reader {reader_id}: {e}", error=True)
        
        self.readers.clear()
        
        if self.monitor_thread and self.monitor_thread.is_alive():
            self.monitor_thread.join(timeout=5)
        
        self._log("RFID Monitor Manager stopped")
    
    def _start_reader(self, config):
        reader_id = config.get('reader_id')
        
        if reader_id in self.readers:
            self._log(f"Reader {reader_id} already running, stopping first...")
            self.readers[reader_id].stop()
        
        reader = RFIDReaderConnection(
            config,
            on_tag_read_callback=self._on_tag_read,
            on_error_callback=self._on_reader_error
        )
        
        if reader.start():
            self.readers[reader_id] = reader
            self._log(f"Started reader: {reader_id}")
            return True
        else:
            self._log(f"Failed to start reader: {reader_id}", error=True)
            return False
    
    def _monitor_loop(self):
        reconnect_attempts = {}
        max_reconnect_interval = 60
        
        while not self.stop_event.is_set():
            try:
                for reader_id, reader in list(self.readers.items()):
                    if not reader.is_connected or not reader.is_running:
                        self._log(f"Reader {reader_id} not connected, checking for reconnect...")
                        
                        if reader_id not in reconnect_attempts:
                            reconnect_attempts[reader_id] = {
                                'count': 0,
                                'last_attempt': datetime.now()
                            }
                        
                        attempts = reconnect_attempts[reader_id]
                        elapsed = (datetime.now() - attempts['last_attempt']).total_seconds()
                        wait_time = min(attempts['count'] * 5, max_reconnect_interval)
                        
                        if elapsed >= wait_time:
                            self._log(f"Attempting to reconnect reader {reader_id} (attempt {attempts['count'] + 1})")
                            
                            config = None
                            for c in self.reader_configs:
                                if c.get('reader_id') == reader_id:
                                    config = c
                                    break
                            
                            if config:
                                reader.stop()
                                del self.readers[reader_id]
                                
                                if self._start_reader(config):
                                    reconnect_attempts[reader_id] = {
                                        'count': 0,
                                        'last_attempt': datetime.now()
                                    }
                                else:
                                    attempts['count'] += 1
                                    attempts['last_attempt'] = datetime.now()
                
                for _ in range(10):
                    if self.stop_event.is_set():
                        break
                    time.sleep(1)
                    
            except Exception as e:
                self._log(f"Monitor loop error: {e}", error=True)
                time.sleep(5)
    
    def _on_tag_read(self, **kwargs):
        reader_id = kwargs.get('reader_id')
        tag_id = kwargs.get('tag_id')
        is_heartbeat = kwargs.get('is_heartbeat', False)
        
        if is_heartbeat:
            self._send_heartbeat(reader_id, kwargs.get('reader_db_id'))
            return
        
        self._log(f"Tag {tag_id} read by reader {reader_id}")
        
        self._send_scan_data(
            reader_id=reader_id,
            tag_id=tag_id,
            reader_db_id=kwargs.get('reader_db_id'),
            location_id=kwargs.get('location_id'),
            reader_type=kwargs.get('reader_type')
        )
        
        for callback in self.tag_read_callbacks:
            try:
                callback(**kwargs)
            except Exception as e:
                self._log(f"Error in tag read callback: {e}", error=True)
    
    def _on_reader_error(self, reader_id, error_message):
        self._log(f"Reader {reader_id} error: {error_message}", error=True)
    
    def _send_scan_data(self, reader_id, tag_id, reader_db_id=None, location_id=None, reader_type=None):
        if not self.api_base_url:
            self._log("API base URL not configured, cannot send scan data")
            return
        
        try:
            url = f"{self.api_base_url}/api/rfid/scan"
            payload = {
                'reader_id': reader_id,
                'tag_ids': [tag_id],
                'rssi_values': {tag_id: -50}
            }
            
            response = requests.post(url, json=payload, timeout=5)
            
            if response.status_code == 200:
                self._log(f"Scan data sent successfully: {tag_id}")
            else:
                self._log(f"Failed to send scan data: {response.status_code}", error=True)
                
        except requests.exceptions.RequestException as e:
            self._log(f"Error sending scan data: {e}", error=True)
    
    def _send_heartbeat(self, reader_id, reader_db_id):
        if not self.api_base_url or not reader_db_id:
            return
        
        try:
            url = f"{self.api_base_url}/api/rfid/readers/{reader_db_id}/heartbeat"
            response = requests.post(url, timeout=5)
            
            if response.status_code != 200:
                self._log(f"Failed to send heartbeat: {response.status_code}", error=True)
                
        except requests.exceptions.RequestException as e:
            self._log(f"Error sending heartbeat: {e}", error=True)
    
    def get_reader_status(self, reader_id=None):
        if reader_id:
            reader = self.readers.get(reader_id)
            return reader.get_status() if reader else None
        else:
            return {rid: reader.get_status() for rid, reader in self.readers.items()}
    
    def _log(self, message, error=False):
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        level = 'ERROR' if error else 'INFO'
        print(f"[{timestamp}] [{level}] [RFIDMonitor] {message}")


rfid_monitor_manager = RFIDMonitorManager()
