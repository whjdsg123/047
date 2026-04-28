import serial
import time
import threading
from datetime import datetime
from flask import current_app

class RFIDService:
    def __init__(self):
        self.serial_port = None
        self.is_connected = False
        self.read_thread = None
        self.stop_event = threading.Event()
        self.on_tag_read = None
        self.on_error = None
    
    def connect(self, port=None, baud_rate=None):
        if self.is_connected:
            return True
        
        if port is None:
            port = current_app.config.get('RFID_SERIAL_PORT', 'COM1')
        if baud_rate is None:
            baud_rate = current_app.config.get('RFID_BAUD_RATE', 9600)
        
        try:
            self.serial_port = serial.Serial(
                port=port,
                baudrate=baud_rate,
                timeout=1,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                bytesize=serial.EIGHTBITS
            )
            self.is_connected = True
            self.stop_event.clear()
            
            self.read_thread = threading.Thread(target=self._read_loop, daemon=True)
            self.read_thread.start()
            
            return True
        except serial.SerialException as e:
            if self.on_error:
                self.on_error(f"Failed to connect to RFID reader: {e}")
            return False
    
    def disconnect(self):
        self.is_connected = False
        self.stop_event.set()
        
        if self.read_thread and self.read_thread.is_alive():
            self.read_thread.join(timeout=2)
        
        if self.serial_port and self.serial_port.is_open:
            self.serial_port.close()
            self.serial_port = None
    
    def _read_loop(self):
        buffer = b''
        
        while not self.stop_event.is_set() and self.is_connected:
            try:
                if self.serial_port.in_waiting > 0:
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
                                if self.on_tag_read:
                                    self.on_tag_read(tag_id)
                        except UnicodeDecodeError:
                            continue
                
                time.sleep(0.1)
            except Exception as e:
                if self.on_error:
                    self.on_error(f"Error reading from RFID reader: {e}")
                time.sleep(1)
    
    def send_command(self, command):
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
            if self.on_error:
                self.on_error(f"Error sending command to RFID reader: {e}")
            return False
    
    def start_inventory(self):
        return self.send_command('INVENTORY')
    
    def stop_inventory(self):
        return self.send_command('STOP')
    
    def read_tag(self):
        return self.send_command('READ')
    
    def write_tag(self, tag_id):
        return self.send_command(f'WRITE {tag_id}')


class MockRFIDReader:
    def __init__(self):
        self.is_running = False
        self.scan_interval = 2.0
        self.on_tag_read = None
        self.mock_tags = [
            'E20000172211013218304715',
            'E20000172211013218304716',
            'E20000172211013218304717',
            'E20000172211013218304718',
            'E20000172211013218304719',
            'E20000172211013218304720',
            'E20000172211013218304721',
            'E20000172211013218304722',
            'E20000172211013218304723',
            'E20000172211013218304724'
        ]
        self._thread = None
        self._stop_event = threading.Event()
    
    def start(self):
        if self.is_running:
            return
        
        self.is_running = True
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._scan_loop, daemon=True)
        self._thread.start()
    
    def stop(self):
        self.is_running = False
        self._stop_event.set()
        
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3)
    
    def _scan_loop(self):
        import random
        
        while not self._stop_event.is_set():
            if self.mock_tags and self.on_tag_read:
                num_tags_to_scan = random.randint(1, min(5, len(self.mock_tags)))
                selected_tags = random.sample(self.mock_tags, num_tags_to_scan)
                
                for tag_id in selected_tags:
                    self.on_tag_read(tag_id)
                    time.sleep(0.1)
            
            time.sleep(self.scan_interval)
    
    def scan_once(self):
        import random
        
        if not self.mock_tags:
            return []
        
        num_tags_to_scan = random.randint(1, min(5, len(self.mock_tags)))
        selected_tags = random.sample(self.mock_tags, num_tags_to_scan)
        
        results = []
        for tag_id in selected_tags:
            rssi = random.randint(-80, -30)
            results.append({
                'tag_id': tag_id,
                'rssi': rssi,
                'timestamp': datetime.utcnow().isoformat()
            })
            
            if self.on_tag_read:
                self.on_tag_read(tag_id)
        
        return results
    
    def add_tag(self, tag_id):
        if tag_id not in self.mock_tags:
            self.mock_tags.append(tag_id)
            return True
        return False
    
    def remove_tag(self, tag_id):
        if tag_id in self.mock_tags:
            self.mock_tags.remove(tag_id)
            return True
        return False
    
    def set_tags(self, tag_ids):
        self.mock_tags = list(tag_ids)
