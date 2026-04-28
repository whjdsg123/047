import os
from dotenv import load_dotenv

load_dotenv()

from app import create_app, db
from app.models import User, Location, RFIDTag, RFIDReader

app = create_app(os.getenv('FLASK_ENV', 'development'))

@app.shell_context_processor
def make_shell_context():
    return {
        'db': db,
        'User': User,
        'Location': Location,
        'RFIDTag': RFIDTag,
        'RFIDReader': RFIDReader
    }

@app.cli.command()
def init_db():
    db.create_all()
    
    if not User.query.filter_by(username='admin').first():
        admin = User(
            username='admin',
            password='admin123',
            role='admin',
            email='admin@example.com'
        )
        db.session.add(admin)
        
        user = User(
            username='user',
            password='user123',
            role='user',
            email='user@example.com'
        )
        db.session.add(user)
    
    if Location.query.count() == 0:
        locations = [
            Location(
                name='实验室A',
                floor='3层',
                room_number='301',
                description='计算机科学实验室',
                svg_position_x=150.0,
                svg_position_y=150.0,
                svg_id='lab_a',
                is_restricted=False
            ),
            Location(
                name='实验室B',
                floor='3层',
                room_number='302',
                description='电子工程实验室',
                svg_position_x=400.0,
                svg_position_y=150.0,
                svg_id='lab_b',
                is_restricted=False
            ),
            Location(
                name='仓库',
                floor='3层',
                room_number='303',
                description='资产存储仓库',
                svg_position_x=650.0,
                svg_position_y=150.0,
                svg_id='warehouse',
                is_restricted=True
            ),
            Location(
                name='办公室',
                floor='3层',
                room_number='304',
                description='教师办公室',
                svg_position_x=150.0,
                svg_position_y=350.0,
                svg_id='office',
                is_restricted=False
            )
        ]
        
        for loc in locations:
            db.session.add(loc)
    
    if RFIDTag.query.count() == 0:
        tags = [
            RFIDTag(tag_id='E20000172211013218304715', status='available'),
            RFIDTag(tag_id='E20000172211013218304716', status='available'),
            RFIDTag(tag_id='E20000172211013218304717', status='available'),
            RFIDTag(tag_id='E20000172211013218304718', status='available'),
            RFIDTag(tag_id='E20000172211013218304719', status='available'),
            RFIDTag(tag_id='E20000172211013218304720', status='available'),
            RFIDTag(tag_id='E20000172211013218304721', status='available'),
            RFIDTag(tag_id='E20000172211013218304722', status='available'),
            RFIDTag(tag_id='E20000172211013218304723', status='available'),
            RFIDTag(tag_id='E20000172211013218304724', status='available')
        ]
        
        for tag in tags:
            db.session.add(tag)
    
    if RFIDReader.query.count() == 0:
        readers = [
            RFIDReader(
                reader_id='HANDHELD_001',
                name='手持阅读器1',
                type='handheld',
                serial_port='COM1',
                baud_rate=9600,
                is_active=True
            ),
            RFIDReader(
                reader_id='FIXED_LAB_A',
                name='实验室A固定阅读器',
                type='fixed',
                location_id=1,
                serial_port='COM2',
                baud_rate=9600,
                is_active=True
            ),
            RFIDReader(
                reader_id='FIXED_LAB_B',
                name='实验室B固定阅读器',
                type='fixed',
                location_id=2,
                serial_port='COM3',
                baud_rate=9600,
                is_active=True
            ),
            RFIDReader(
                reader_id='FIXED_WAREHOUSE',
                name='仓库固定阅读器',
                type='fixed',
                location_id=3,
                serial_port='COM4',
                baud_rate=9600,
                is_active=True
            )
        ]
        
        for reader in readers:
            db.session.add(reader)
    
    db.session.commit()
    print('数据库初始化完成！')
    print('默认管理员账号: admin / admin123')
    print('普通用户账号: user / user123')

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
