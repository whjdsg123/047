from flask import Blueprint, render_template, redirect, url_for, request, flash, jsonify
from flask_login import login_required, current_user
from app import db
from app.models import Location, Asset

locations = Blueprint('locations', __name__)

@locations.route('/')
@login_required
def list():
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    
    pagination = Location.query.order_by(Location.created_at.desc()).paginate(page=page, per_page=per_page)
    
    return render_template('locations/list.html', pagination=pagination)

@locations.route('/add', methods=['GET', 'POST'])
@login_required
def add():
    if request.method == 'POST':
        name = request.form.get('name')
        floor = request.form.get('floor')
        room_number = request.form.get('room_number')
        description = request.form.get('description')
        svg_position_x = request.form.get('svg_position_x', type=float)
        svg_position_y = request.form.get('svg_position_y', type=float)
        svg_id = request.form.get('svg_id')
        is_restricted = request.form.get('is_restricted') == 'on'
        
        location = Location(
            name=name,
            floor=floor,
            room_number=room_number,
            description=description,
            svg_position_x=svg_position_x,
            svg_position_y=svg_position_y,
            svg_id=svg_id,
            is_restricted=is_restricted
        )
        
        db.session.add(location)
        db.session.commit()
        
        flash('位置添加成功！', 'success')
        return redirect(url_for('locations.list'))
    
    return render_template('locations/add.html')

@locations.route('/<int:location_id>')
@login_required
def detail(location_id):
    location = Location.query.get_or_404(location_id)
    assets = Asset.query.filter_by(location_id=location_id).all()
    
    return render_template('locations/detail.html', location=location, assets=assets)

@locations.route('/<int:location_id>/edit', methods=['GET', 'POST'])
@login_required
def edit(location_id):
    location = Location.query.get_or_404(location_id)
    
    if request.method == 'POST':
        location.name = request.form.get('name')
        location.floor = request.form.get('floor')
        location.room_number = request.form.get('room_number')
        location.description = request.form.get('description')
        location.svg_position_x = request.form.get('svg_position_x', type=float)
        location.svg_position_y = request.form.get('svg_position_y', type=float)
        location.svg_id = request.form.get('svg_id')
        location.is_restricted = request.form.get('is_restricted') == 'on'
        
        db.session.commit()
        
        flash('位置信息更新成功！', 'success')
        return redirect(url_for('locations.detail', location_id=location_id))
    
    return render_template('locations/edit.html', location=location)

@locations.route('/<int:location_id>/delete', methods=['POST'])
@login_required
def delete(location_id):
    location = Location.query.get_or_404(location_id)
    
    assets_count = Asset.query.filter_by(location_id=location_id).count()
    if assets_count > 0:
        flash(f'该位置下还有 {assets_count} 个资产，无法删除。', 'danger')
        return redirect(url_for('locations.detail', location_id=location_id))
    
    db.session.delete(location)
    db.session.commit()
    
    flash('位置删除成功！', 'success')
    return redirect(url_for('locations.list'))

@locations.route('/map')
@login_required
def map():
    locations = Location.query.filter(Location.svg_id.isnot(None)).all()
    
    assets_by_location = {}
    for location in locations:
        assets = Asset.query.filter_by(
            location_id=location.id,
            status='in_stock'
        ).all()
        assets_by_location[location.id] = assets
    
    return render_template('locations/map.html', 
                          locations=locations,
                          assets_by_location=assets_by_location)
