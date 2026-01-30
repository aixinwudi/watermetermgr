# -*- coding: utf-8 -*-
"""
视图函数和业务逻辑实现
"""

from flask import render_template, request, redirect, url_for, flash, jsonify, send_from_directory
from app import app, db
from models import WaterMeter, InventoryRecord, Config, User, RecordPhoto
from flask_login import login_user, logout_user, login_required, current_user
import os
import uuid
import pandas as pd
from werkzeug.utils import secure_filename
from datetime import datetime

# 确保上传目录存在
if not os.path.exists(app.config['UPLOAD_FOLDER']):
    os.makedirs(app.config['UPLOAD_FOLDER'])
photos_dir = app.config.get('PHOTOS_UPLOAD_FOLDER')
if photos_dir and not os.path.exists(photos_dir):
    os.makedirs(photos_dir)

# 登录路由
@app.route('/login', methods=['GET', 'POST'])
def login():
    """用户登录"""
    # 如果用户已登录，直接重定向到首页
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    
    if request.method == 'POST':
        # 获取用户输入
        username = request.form['username'].strip()
        password = request.form['password']
        
        # 验证输入
        if not username or not password:
            flash('用户名和密码不能为空', 'danger')
            return redirect(url_for('login'))
        
        # 查询用户
        user = User.query.filter_by(username=username).first()
        
        # 验证用户和密码
        if user and user.verify_password(password):
            # 登录用户
            login_user(user)
            flash(f'欢迎回来，{username}！', 'success')
            return redirect(url_for('index'))
        else:
            flash('用户名或密码错误', 'danger')
            return redirect(url_for('login'))
    
    return render_template('login.html')

# 登出路由
@app.route('/logout')
@login_required
def logout():
    """用户登出"""
    logout_user()
    flash('您已成功登出', 'success')
    return redirect(url_for('login'))

# 用户管理路由
@app.route('/users')
@login_required
def users():
    """用户列表"""
    # 获取所有用户
    users = User.query.all()
    return render_template('users.html', users=users)

# 添加用户路由
@app.route('/users/add', methods=['GET', 'POST'])
@login_required
def add_user():
    """添加新用户"""
    if request.method == 'POST':
        # 获取用户输入
        username = request.form['username'].strip()
        password = request.form['password']
        password_confirm = request.form['password_confirm']
        
        # 验证输入
        if not username or not password or not password_confirm:
            flash('用户名和密码不能为空', 'danger')
            return redirect(url_for('add_user'))
        
        if password != password_confirm:
            flash('两次输入的密码不一致', 'danger')
            return redirect(url_for('add_user'))
        
        # 检查用户名是否已存在
        if User.query.filter_by(username=username).first():
            flash('用户名已存在', 'danger')
            return redirect(url_for('add_user'))
        
        # 创建新用户
        user = User(
            username=username,
            password=password
        )
        
        # 保存到数据库
        db.session.add(user)
        db.session.commit()
        
        flash(f'用户 {username} 添加成功', 'success')
        return redirect(url_for('users'))
    
    return render_template('add_user.html')

# 修改用户密码路由
@app.route('/users/<int:user_id>/change_password', methods=['GET', 'POST'])
@login_required
def change_password(user_id):
    """修改用户密码"""
    # 获取用户
    user = User.query.get_or_404(user_id)
    
    if request.method == 'POST':
        # 获取用户输入
        password = request.form['password']
        password_confirm = request.form['password_confirm']
        
        # 验证输入
        if not password or not password_confirm:
            flash('密码不能为空', 'danger')
            return redirect(url_for('change_password', user_id=user_id))
        
        if password != password_confirm:
            flash('两次输入的密码不一致', 'danger')
            return redirect(url_for('change_password', user_id=user_id))
        
        # 更新密码
        user.password = password
        db.session.commit()
        
        flash(f'用户 {user.username} 的密码修改成功', 'success')
        return redirect(url_for('users'))
    
    return render_template('change_password.html', user=user)

# 删除用户路由
@app.route('/users/<int:user_id>/delete', methods=['POST'])
@login_required
def delete_user(user_id):
    """删除用户"""
    # 获取用户
    user = User.query.get_or_404(user_id)
    
    # 不允许删除自己
    if user.id == current_user.id:
        flash('不允许删除当前登录用户', 'danger')
        return redirect(url_for('users'))
    
    # 删除用户
    db.session.delete(user)
    db.session.commit()
    
    flash(f'用户 {user.username} 删除成功', 'success')
    return redirect(url_for('users'))

def allowed_file(filename):
    """检查文件扩展名是否允许
    
    Args:
        filename (str): 文件名
        
    Returns:
        bool: 如果文件扩展名在允许列表中，返回True，否则返回False
    """
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']


def allowed_photo_file(filename):
    """检查照片文件扩展名是否允许"""
    if not filename or '.' not in filename:
        return False
    return filename.rsplit('.', 1)[1].lower() in app.config.get('ALLOWED_PHOTO_EXTENSIONS', {'jpg', 'jpeg', 'png', 'gif', 'webp'})


def save_record_photos(record_id, file_list, remarks_list):
    """保存出入库记录关联的备注照片。不提交事务，由调用方 commit。
    file_list: request.files.getlist('photos')，remarks_list: request.form.getlist('photo_remarks')
    """
    base = app.config.get('PHOTOS_UPLOAD_FOLDER')
    if not base or not os.path.isdir(base):
        return
    remarks_list = list(remarks_list) if remarks_list else []
    for i, f in enumerate(file_list or []):
        if not f or not f.filename:
            continue
        if not allowed_photo_file(f.filename):
            continue
        ext = f.filename.rsplit('.', 1)[1].lower()
        name = f"record_{record_id}_{datetime.now().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:8]}.{ext}"
        path = os.path.join(base, name)
        try:
            f.save(path)
        except Exception:
            continue
        remark = (remarks_list[i].strip() or None) if i < len(remarks_list) else None
        photo = RecordPhoto(inventory_record_id=record_id, file_path=name, remark=remark)
        db.session.add(photo)

@app.route('/')
@login_required
def index():
    """首页"""
    # 计算统计数据
    from datetime import datetime
    
    # 总水表数量（所有水表记录的数量总和）
    total_meters = db.session.query(db.func.sum(WaterMeter.quantity)).scalar() or 0
    
    # 在库水表数量（库存大于0的水表数量总和）
    in_stock_meters = db.session.query(db.func.sum(WaterMeter.quantity)).filter(WaterMeter.quantity > 0).scalar() or 0
    
    # 已出库数量（所有出库记录的数量总和）
    out_stock_meters = db.session.query(db.func.sum(InventoryRecord.quantity)).filter(InventoryRecord.type == 'out').scalar() or 0
    
    # 操作记录总数
    total_records = InventoryRecord.query.count()
    
    # 查询库存为0的水表记录（库存预警）
    zero_stock_meters = WaterMeter.query.filter(WaterMeter.quantity == 0).all()
    
    # 当前时间
    current_time = datetime.now().strftime('%Y年%m月%d日 %H:%M:%S')
    
    return render_template('index.html', 
                          total_meters=total_meters, 
                          in_stock_meters=in_stock_meters, 
                          out_stock_meters=out_stock_meters, 
                          total_records=total_records, 
                          current_time=current_time,
                          zero_stock_meters=zero_stock_meters)

@app.route('/single_in', methods=['GET', 'POST'])
@login_required
def single_in():
    """按属性批量入库"""
    # 从配置中获取型号列表
    allowed_models = get_config_list('models', ['NB', '4G', '蓝牙'])
    # 从配置中获取运营商列表
    allowed_operators = get_config_list('operators', ['移动', '电信', '联通'])
    # 获取带有库存数量的库房列表
    warehouses = get_warehouse_with_quantity()
    # 从配置中获取口径列表
    diameters = get_config_list('diameters', ['DN15', 'DN20', 'DN25'])
    
    if request.method == 'POST':
        # 获取并清理用户输入
        model = request.form['model'].strip() if request.form['model'] else ''
        operator = request.form.get('operator', '').strip() or None
        warehouse = request.form['warehouse'].strip() if request.form['warehouse'] else ''
        diameter = request.form['diameter'].strip() if request.form['diameter'] else ''
        
        # 验证必填字段
        if not model:
            flash("型号不能为空", 'danger')
            return redirect(url_for('single_in'))
        if not warehouse:
            flash("库房不能为空", 'danger')
            return redirect(url_for('single_in'))
        if not diameter:
            flash("口径不能为空", 'danger')
            return redirect(url_for('single_in'))
        
        # 验证数量
        try:
            quantity = int(request.form['quantity'])
        except ValueError:
            flash("数量必须是整数", 'danger')
            return redirect(url_for('single_in'))
        
        # 验证型号是否允许
        if model not in allowed_models:
            flash(f"无效的型号，只能选择：{', '.join(allowed_models)}", 'danger')
            return redirect(url_for('single_in'))
        
        # 验证运营商是否允许（如果提供了运营商）
        if operator and operator not in allowed_operators:
            flash(f"无效的运营商，只能选择：{', '.join(allowed_operators)}", 'danger')
            return redirect(url_for('single_in'))
        
        # 验证库房是否允许
        warehouse_names = [w['name'] for w in warehouses]
        if warehouse not in warehouse_names:
            flash(f"无效的库房，只能选择：{', '.join(warehouse_names)}", 'danger')
            return redirect(url_for('single_in'))
        
        # 验证口径是否允许
        if diameter not in diameters:
            flash(f"无效的口径，只能选择：{', '.join(diameters)}", 'danger')
            return redirect(url_for('single_in'))
        
        # 验证数量是否合法
        if quantity <= 0:
            flash(f"入库数量必须大于0", 'danger')
            return redirect(url_for('single_in'))
        
        # 获取备注字段
        notes = request.form.get('notes', '').strip() or None
        if notes == '':
            notes = None
        
        # 检查是否已存在相同属性的水表记录（型号、口径、库房相同即为同一产品）
        existing_meter = WaterMeter.query.filter_by(
            model=model,
            diameter=diameter,
            warehouse=warehouse
        ).first()
        
        if existing_meter:
            # 更新现有记录的数量
            existing_meter.quantity += quantity
            meter_obj = existing_meter
        else:
            # 创建新的水表记录
            meter_obj = WaterMeter(
                model=model,
                operator=operator,
                diameter=diameter,
                warehouse=warehouse,
                quantity=quantity
            )
            db.session.add(meter_obj)
            # 先提交水表记录，确保生成id
            db.session.flush()
        
        # 创建入库记录
        record = InventoryRecord(
            water_meter_id=meter_obj.id,
            type='in',
            quantity=quantity,
            operator=current_user.username,
            notes=notes,
            amount=None
        )
        db.session.add(record)
        db.session.flush()
        # 可选：保存备注照片
        photos = request.files.getlist('photos')
        remarks = request.form.getlist('photo_remarks')
        if photos:
            save_record_photos(record.id, photos, remarks or [])
        db.session.commit()
        
        flash(f'{model}水表 {diameter} {operator} 批量入库成功，数量：{quantity}', 'success')
        return redirect(url_for('single_in'))
    
    return render_template('single_in.html', warehouses=warehouses, diameters=diameters, operators=allowed_operators, models=allowed_models)

@app.route('/single_out', methods=['GET', 'POST'])
@login_required
def single_out():
    """按属性批量出库"""
    # 从配置中获取型号列表
    allowed_models = get_config_list('models', ['NB', '4G', '蓝牙'])
    # 从配置中获取运营商列表
    allowed_operators = get_config_list('operators', ['移动', '电信', '联通'])
    # 获取带有库存数量的库房列表
    warehouses = get_warehouse_with_quantity()
    # 从配置中获取口径列表
    diameters = get_config_list('diameters', ['DN15', 'DN20', 'DN25'])
    
    if request.method == 'POST':
        # 获取并清理用户输入
        model = request.form['model'].strip() if request.form['model'] else ''
        operator = request.form.get('operator', '').strip() or None
        warehouse = request.form['warehouse'].strip() if request.form['warehouse'] else ''
        diameter = request.form['diameter'].strip() if request.form['diameter'] else ''
        
        # 验证必填字段
        if not model:
            flash("型号不能为空", 'danger')
            return redirect(url_for('single_out'))
        if not warehouse:
            flash("库房不能为空", 'danger')
            return redirect(url_for('single_out'))
        if not diameter:
            flash("口径不能为空", 'danger')
            return redirect(url_for('single_out'))
        
        # 验证数量
        try:
            quantity = int(request.form['quantity'])
        except ValueError:
            flash("数量必须是整数", 'danger')
            return redirect(url_for('single_out'))
        
        # 验证型号是否允许
        if model not in allowed_models:
            flash(f"无效的型号，只能选择：{', '.join(allowed_models)}", 'danger')
            return redirect(url_for('single_out'))
        
        # 验证运营商是否允许（如果提供了运营商）
        if operator and operator not in allowed_operators:
            flash(f"无效的运营商，只能选择：{', '.join(allowed_operators)}", 'danger')
            return redirect(url_for('single_out'))
        
        # 验证库房是否允许
        warehouse_names = [w['name'] for w in warehouses]
        if warehouse not in warehouse_names:
            flash(f"无效的库房，只能选择：{', '.join(warehouse_names)}", 'danger')
            return redirect(url_for('single_out'))
        
        # 验证口径是否允许
        if diameter not in diameters:
            flash(f"无效的口径，只能选择：{', '.join(diameters)}", 'danger')
            return redirect(url_for('single_out'))
        
        # 验证数量是否合法
        if quantity <= 0:
            flash(f"出库数量必须大于0", 'danger')
            return redirect(url_for('single_out'))
        
        # 获取并验证金额字段
        amount = request.form.get('amount')
        if amount:
            try:
                amount = float(amount)
                if amount < 0:
                    flash(f"金额不能为负数", 'danger')
                    return redirect(url_for('single_out'))
            except ValueError:
                flash(f"金额必须是有效的数字", 'danger')
                return redirect(url_for('single_out'))
        else:
            amount = None
        
        # 获取备注字段
        notes = request.form.get('notes', '').strip() or None
        if notes == '':
            notes = None
        
        # 获取客户信息字段
        customer_name = request.form.get('customer_name', '').strip() or None
        contact_person = request.form.get('contact_person', '').strip() or None
        contact_phone = request.form.get('contact_phone', '').strip() or None
        customer_address = request.form.get('customer_address', '').strip() or None
        shipping_address = request.form.get('shipping_address', '').strip() or None
        
        # 查找对应的水表记录（型号、口径、库房相同即为同一产品）
        meter = WaterMeter.query.filter_by(
            model=model,
            diameter=diameter,
            warehouse=warehouse
        ).first()
        
        if not meter:
            flash(f'未找到匹配的水表记录', 'danger')
            return redirect(url_for('single_out'))
        
        # 检查库存是否足够
        if meter.quantity < quantity:
            flash(f'库存不足，当前库存：{meter.quantity}，请求出库：{quantity}', 'danger')
            return redirect(url_for('single_out'))
        
        # 减少库存
        meter.quantity -= quantity
        
        # 创建出库记录
        record = InventoryRecord(
            water_meter_id=meter.id,
            type='out',
            quantity=quantity,
            operator=current_user.username,
            notes=notes,
            amount=amount
        )
        db.session.add(record)
        db.session.flush()
        # 可选：保存备注照片
        photos = request.files.getlist('photos')
        remarks = request.form.getlist('photo_remarks')
        if photos:
            save_record_photos(record.id, photos, remarks or [])
        db.session.commit()
        
        # 构建出库信息，用于打印
        out_info = {
            'model': model,
            'operator': operator,
            'diameter': diameter,
            'warehouse': warehouse,
            'quantity': quantity,
            'amount': amount,
            'notes': notes,
            'operator_name': current_user.username,
            'date': datetime.now().strftime('%Y年%m月%d日 %H:%M:%S'),
            'customer_name': customer_name,
            'contact_person': contact_person,
            'contact_phone': contact_phone,
            'customer_address': customer_address,
            'shipping_address': shipping_address
        }
        
        flash(f'{model}水表 {diameter} {operator} 批量出库成功，数量：{quantity}', 'success')
        # 重定向到出库成功页面，传递出库信息
        from flask import session
        session['out_info'] = out_info
        return redirect(url_for('single_out_success'))
    
    return render_template('single_out.html', warehouses=warehouses, diameters=diameters, operators=allowed_operators, models=allowed_models)

@app.route('/batch_in', methods=['GET', 'POST'])
@login_required
def batch_in():
    """Excel批量入库-上传文件并预览"""
    if request.method == 'POST':
        # 检查是否有文件上传
        if 'file' not in request.files:
            flash('请选择要上传的文件', 'danger')
            return redirect(url_for('batch_in'))
        
        file = request.files['file']
        
        # 检查文件名是否为空
        if file.filename == '':
            flash('请选择要上传的Excel文件', 'danger')
            return redirect(url_for('batch_in'))
        
        # 检查文件类型是否允许
        if file and allowed_file(file.filename):
            # 保存文件
            filename = secure_filename(file.filename)
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(file_path)
            
            try:
                # 读取Excel文件
                df = pd.read_excel(file_path)
                
                # 支持中文列名
                column_mapping = {
                    '型号': 'model',
                    '运营商': 'operator',
                    '口径': 'diameter',
                    '库房': 'warehouse',
                    '数量': 'quantity',
                    '出库数量': 'quantity'  # 支持新模板中的出库数量列
                }
                
                # 重命名列名以便后续处理
                df = df.rename(columns=column_mapping)
                
                # 检查必要列是否存在
                required_columns = ['model', 'diameter', 'warehouse', 'quantity']
                missing_columns = [col for col in required_columns if col not in df.columns]
                if missing_columns:
                    flash(f"Excel文件缺少必要列：{', '.join(missing_columns)}", 'danger')
                    return redirect(url_for('batch_in'))
                
                # 从配置中获取允许的型号列表
                allowed_models = get_config_list('models', ['NB', '4G', '蓝牙'])
                # 从配置中获取允许的运营商列表
                allowed_operators = get_config_list('operators', ['移动', '电信', '联通'])
                # 从配置中获取允许的库房列表
                allowed_warehouses = get_config_list('warehouses', ['大库房', '小库房'])
                # 从配置中获取允许的口径列表
                allowed_diameters = get_config_list('diameters', ['DN15', 'DN20', 'DN25'])
                
                # 处理每一行数据，生成预览信息
                preview_data = []
                for index, row in df.iterrows():
                    try:
                        model = str(row['model'])
                        operator = str(row['operator']) if pd.notna(row['operator']) else ''
                        diameter = str(row['diameter'])
                        warehouse = str(row['warehouse'])
                        quantity = int(row['quantity'])
                        
                        # 验证数据
                        errors = []
                        if model not in allowed_models:
                            errors.append(f"型号无效，只能选择：{', '.join(allowed_models)}")
                        if operator and operator not in allowed_operators:
                            errors.append(f"运营商无效，只能选择：{', '.join(allowed_operators)}")
                        if warehouse not in allowed_warehouses:
                            errors.append(f"库房无效，只能选择：{', '.join(allowed_warehouses)}")
                        if diameter not in allowed_diameters:
                            errors.append(f"口径无效，只能选择：{', '.join(allowed_diameters)}")
                        # 移除数量必须大于0的验证，允许0或负数
                        
                        preview_data.append({
                            'index': index + 1,
                            'model': model,
                            'operator': operator,
                            'diameter': diameter,
                            'warehouse': warehouse,
                            'quantity': quantity,
                            'errors': errors,
                            'valid': len(errors) == 0
                        })
                    except Exception as e:
                        preview_data.append({
                            'index': index + 1,
                            'model': str(row.get('model', '')),
                            'operator': str(row.get('operator', '')),
                            'diameter': str(row.get('diameter', '')),
                            'warehouse': str(row.get('warehouse', '')),
                            'quantity': int(row.get('quantity', 0)) if pd.notna(row.get('quantity')) else 0,
                            'errors': [f"数据格式错误：{str(e)}"],
                            'valid': False
                        })
                
                # 保存临时文件路径到session，以便后续处理
                from flask import session
                session['batch_in_file_path'] = file_path
                session['batch_in_preview_data'] = preview_data
                
                # 计算统计信息
                total = len(preview_data)
                valid_count = sum(1 for item in preview_data if item['valid'])
                invalid_count = total - valid_count
                
                return render_template('batch_in_preview.html', 
                                      preview_data=preview_data, 
                                      total=total, 
                                      valid_count=valid_count, 
                                      invalid_count=invalid_count)
                
            except Exception as e:
                flash(f'Excel导入失败：{str(e)}', 'danger')
                return redirect(url_for('batch_in'))
        
        flash('不支持的文件类型，请上传xlsx或xls文件', 'danger')
        return redirect(url_for('batch_in'))
    
    return render_template('batch_in.html')

@app.route('/batch_in_confirm', methods=['POST'])
@login_required
def batch_in_confirm():
    """确认批量入库"""
    from flask import session
    
    # 获取临时文件路径和预览数据
    file_path = session.get('batch_in_file_path')
    preview_data = session.get('batch_in_preview_data')
    
    if not file_path or not preview_data:
        flash('预览数据已过期，请重新上传文件', 'danger')
        return redirect(url_for('batch_in'))
    
    try:
        success_count = 0
        failed_count = 0
        
        # 处理有效的数据行
        for item in preview_data:
            if item['valid']:
                try:
                    model = item['model']
                    operator = item['operator']
                    diameter = item['diameter']
                    warehouse = item['warehouse']
                    quantity = item['quantity']
                    
                    # 查找是否已存在相同属性的水表记录（型号、口径、库房相同即为同一产品）
                    existing_meter = WaterMeter.query.filter_by(
                        model=model,
                        diameter=diameter,
                        warehouse=warehouse
                    ).first()
                    
                    if existing_meter:
                        # 更新现有记录的数量
                        existing_meter.quantity += quantity
                        meter_obj = existing_meter
                    else:
                        # 创建新的水表记录
                        meter_obj = WaterMeter(
                            model=model,
                            operator=operator,
                            diameter=diameter,
                            warehouse=warehouse,
                            quantity=quantity
                        )
                        db.session.add(meter_obj)
                        # 先提交水表记录，确保生成id
                        db.session.flush()
                    
                    # 创建入库记录
                    record = InventoryRecord(
                        water_meter_id=meter_obj.id,
                        type='in',
                        quantity=quantity,
                        operator=current_user.username,
                        notes='Excel批量入库'
                    )
                    
                    # 保存到数据库
                    db.session.add(record)
                    success_count += 1
                except Exception as e:
                    failed_count += 1
            else:
                failed_count += 1
        
        # 提交事务
        db.session.commit()
        
        flash(f'Excel批量入库完成：成功{success_count}条记录，失败{failed_count}条（无效数据或格式错误）', 'success')
        return redirect(url_for('batch_in'))
        
    except Exception as e:
        flash(f'批量入库失败：{str(e)}', 'danger')
        return redirect(url_for('batch_in'))
    finally:
        # 删除临时文件
        if file_path and os.path.exists(file_path):
            os.remove(file_path)
        # 清除session
        session.pop('batch_in_file_path', None)
        session.pop('batch_in_preview_data', None)

@app.route('/batch_out', methods=['GET', 'POST'])
@login_required
def batch_out():
    """Excel批量出库-上传文件并预览"""
    if request.method == 'POST':
        # 检查是否有文件上传
        if 'file' not in request.files:
            flash('请选择要上传的文件', 'danger')
            return redirect(url_for('batch_out'))
        
        file = request.files['file']
        
        # 检查文件名是否为空
        if file.filename == '':
            flash('请选择要上传的Excel文件', 'danger')
            return redirect(url_for('batch_out'))
        
        # 检查文件类型是否允许
        if file and allowed_file(file.filename):
            # 保存文件到临时目录
            filename = secure_filename(file.filename)
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(file_path)
            
            try:
                # 读取Excel文件
                df = pd.read_excel(file_path)
                
                # 支持中文列名
                column_mapping = {
                    '型号': 'model',
                    '运营商': 'operator',
                    '口径': 'diameter',
                    '库房': 'warehouse',
                    '数量': 'quantity',
                    '出库数量': 'quantity'  # 支持新模板中的出库数量列
                }
                
                # 重命名列名以便后续处理
                df = df.rename(columns=column_mapping)
                
                # 检查必要列是否存在
                required_columns = ['model', 'diameter', 'warehouse', 'quantity']
                missing_columns = [col for col in required_columns if col not in df.columns]
                if missing_columns:
                    flash(f"Excel文件缺少必要列：{', '.join(missing_columns)}", 'danger')
                    return redirect(url_for('batch_out'))
                
                # 处理每一行数据，生成预览信息
                preview_data = []
                for index, row in df.iterrows():
                    try:
                        model = str(row['model'])
                        operator = str(row['operator']) if pd.notna(row['operator']) else ''
                        diameter = str(row['diameter'])
                        warehouse = str(row['warehouse'])
                        quantity = int(row['quantity'])
                        
                        # 验证数据
                        errors = []
                        
                        # 查找对应的水表记录（型号、口径、库房相同即为同一产品）
                        meter = WaterMeter.query.filter_by(
                            model=model,
                            diameter=diameter,
                            warehouse=warehouse
                        ).first()
                        
                        if not meter:
                            errors.append("未找到匹配的水表记录")
                        else:
                            # 检查库存是否足够
                            if meter.quantity < quantity:
                                errors.append(f"库存不足，当前库存：{meter.quantity}，请求出库：{quantity}")
                        
                        preview_data.append({
                            'index': index + 1,
                            'model': model,
                            'operator': operator,
                            'diameter': diameter,
                            'warehouse': warehouse,
                            'quantity': quantity,
                            'errors': errors,
                            'valid': len(errors) == 0
                        })
                    except Exception as e:
                        preview_data.append({
                            'index': index + 1,
                            'model': str(row.get('model', '')),
                            'operator': str(row.get('operator', '')),
                            'diameter': str(row.get('diameter', '')),
                            'warehouse': str(row.get('warehouse', '')),
                            'quantity': int(row.get('quantity', 0)) if pd.notna(row.get('quantity')) else 0,
                            'errors': [f"数据格式错误：{str(e)}"],
                            'valid': False
                        })
                
                # 保存临时文件路径到session，以便后续处理
                from flask import session
                session['batch_out_file_path'] = file_path
                session['batch_out_preview_data'] = preview_data
                
                # 计算统计信息
                total = len(preview_data)
                valid_count = sum(1 for item in preview_data if item['valid'])
                invalid_count = total - valid_count
                
                return render_template('batch_out_preview.html', 
                                      preview_data=preview_data, 
                                      total=total, 
                                      valid_count=valid_count, 
                                      invalid_count=invalid_count)
                
            except Exception as e:
                flash(f'Excel处理失败：{str(e)}', 'danger')
                return redirect(url_for('batch_out'))
        else:
            flash('不支持的文件类型，请上传xlsx或xls文件', 'danger')
            return redirect(url_for('batch_out'))
    
    return render_template('batch_out.html')

@app.route('/batch_out_confirm', methods=['POST'])
@login_required
def batch_out_confirm():
    """确认批量出库"""
    from flask import session
    
    # 获取客户信息字段
    customer_name = request.form.get('customer_name', '').strip() or None
    contact_person = request.form.get('contact_person', '').strip() or None
    contact_phone = request.form.get('contact_phone', '').strip() or None
    customer_address = request.form.get('customer_address', '').strip() or None
    shipping_address = request.form.get('shipping_address', '').strip() or None
    
    # 获取临时文件路径和预览数据
    file_path = session.get('batch_out_file_path')
    preview_data = session.get('batch_out_preview_data')
    
    if not file_path or not preview_data:
        flash('预览数据已过期，请重新上传文件', 'danger')
        return redirect(url_for('batch_out'))
    
    try:
        success_count = 0
        failed_count = 0
        
        # 处理有效的数据行
        for item in preview_data:
            if item['valid']:
                try:
                    model = item['model']
                    operator = item['operator']
                    diameter = item['diameter']
                    warehouse = item['warehouse']
                    quantity = item['quantity']
                    
                    # 查找对应的水表记录（型号、口径、库房相同即为同一产品）
                    meter = WaterMeter.query.filter_by(
                        model=model,
                        diameter=diameter,
                        warehouse=warehouse
                    ).first()
                    
                    if meter and meter.quantity >= quantity:
                        # 减少库存
                        meter.quantity -= quantity
                        
                        # 创建出库记录
                        record = InventoryRecord(
                            water_meter_id=meter.id,
                            type='out',
                            quantity=quantity,
                            operator=current_user.username,
                            notes='Excel批量出库'
                        )
                        
                        # 保存到数据库
                        db.session.add(record)
                        success_count += 1
                    else:
                        failed_count += 1
                except Exception as e:
                    failed_count += 1
            else:
                failed_count += 1
        
        # 提交事务
        db.session.commit()
        
        # 构建批量出库信息，用于打印
        batch_out_info = {
            'success_count': success_count,
            'failed_count': failed_count,
            'operator_name': current_user.username,
            'date': datetime.now().strftime('%Y年%m月%d日 %H:%M:%S'),
            'records': [item for item in preview_data if item['valid']],
            'customer_name': customer_name,
            'contact_person': contact_person,
            'contact_phone': contact_phone,
            'customer_address': customer_address,
            'shipping_address': shipping_address
        }
        
        flash(f'Excel批量出库完成：成功{success_count}条记录，失败{failed_count}条（不存在、库存不足或格式错误）', 'success')
        # 重定向到批量出库成功页面，传递出库信息
        from flask import session
        session['batch_out_info'] = batch_out_info
        return redirect(url_for('batch_out_success'))
        
    except Exception as e:
        flash(f'批量出库失败：{str(e)}', 'danger')
        return redirect(url_for('batch_out'))
    finally:
        # 删除临时文件
        if file_path and os.path.exists(file_path):
            os.remove(file_path)
        # 清除session
        session.pop('batch_out_file_path', None)
        session.pop('batch_out_preview_data', None)

@app.route('/inventory', methods=['GET', 'POST'])
@login_required
def inventory():
    """查询在库水表，支持筛选和Excel导出导入"""
    # 处理导入功能
    if request.method == 'POST' and 'import_file' in request.files:
        file = request.files['import_file']
        if file and allowed_file(file.filename):
            try:
                # 读取Excel文件
                df = pd.read_excel(file)
                
                # 验证必要列是否存在
                required_columns = ['型号', '口径', '库房', '数量']
                if not all(col in df.columns for col in required_columns):
                    flash(f"导入失败：缺少必要列，必须包含：{', '.join(required_columns)}", 'danger')
                    return redirect(url_for('inventory'))
                
                # 处理每一行数据
                success_count = 0
                for index, row in df.iterrows():
                    try:
                        model = str(row['型号']).strip()
                        operator = str(row['运营商']) if '运营商' in row and pd.notna(row['运营商']) else None
                        diameter = str(row['口径']).strip()
                        warehouse = str(row['库房']).strip()
                        quantity = int(row['数量']) if pd.notna(row['数量']) else 0
                        
                        # 查找是否已存在相同属性的水表记录（型号、口径、库房相同即为同一产品）
                        existing_meter = WaterMeter.query.filter_by(
                            model=model,
                            diameter=diameter,
                            warehouse=warehouse
                        ).first()
                        
                        if existing_meter:
                            # 更新现有记录的数量
                            existing_meter.quantity += quantity
                        else:
                            # 创建新的水表记录
                            new_meter = WaterMeter(
                                model=model,
                                operator=operator,
                                diameter=diameter,
                                warehouse=warehouse,
                                quantity=quantity
                            )
                            db.session.add(new_meter)
                            # 先提交水表记录，确保生成id
                            db.session.flush()
                            
                            # 创建入库记录
                            record = InventoryRecord(
                                water_meter_id=new_meter.id,
                                type='in',
                                quantity=quantity,
                                operator=current_user.username,
                                notes='Excel批量导入'
                            )
                            db.session.add(record)
                        
                        success_count += 1
                    except Exception as e:
                        flash(f'导入第{index+1}行失败：{str(e)}', 'danger')
                
                # 提交事务
                db.session.commit()
                flash(f'库存数据导入成功，共处理{success_count}条记录', 'success')
            except Exception as e:
                flash(f'导入失败：{str(e)}', 'danger')
            return redirect(url_for('inventory'))
    
    # 获取筛选参数并清理
    model = request.args.get('model', '').strip()
    operator = request.args.get('operator', '').strip()
    diameter = request.args.get('diameter', '').strip()
    warehouse = request.args.get('warehouse', '').strip()
    stock_status = request.args.get('stock_status', 'in').strip()
    export = request.args.get('export', '').strip()
    
    # 构建查询
    query = WaterMeter.query
    
    # 添加筛选条件
    if model:
        query = query.filter_by(model=model)
    if operator:
        query = query.filter_by(operator=operator)
    if diameter:
        query = query.filter_by(diameter=diameter)
    if warehouse:
        query = query.filter_by(warehouse=warehouse)
    
    # 根据库存状态过滤
    if stock_status == 'in':
        # 只显示库存大于0的
        query = query.filter(WaterMeter.quantity > 0)
    elif stock_status == 'out':
        # 只显示库存等于0的
        query = query.filter(WaterMeter.quantity == 0)
    # 如果是'all'，则不添加任何过滤条件
    
    # 为列表页面添加分页，导出时不使用分页
    page = request.args.get('page', 1, type=int)
    per_page = 20
    
    if export == 'excel':
        # 导出时获取所有数据
        meters = query.all()
    else:
        # 列表页面使用分页
        meters = query.paginate(page=page, per_page=per_page)
    
    # 导出Excel功能
    if export == 'excel':
        import io
        from flask import send_file
        
        # 准备数据
        data = {
            '型号': [meter.model for meter in meters],
            '运营商': [meter.operator for meter in meters],
            '口径': [meter.diameter for meter in meters],
            '库房': [meter.warehouse for meter in meters],
            '数量': [meter.quantity for meter in meters],
            '入库日期': [meter.created_at.strftime('%Y-%m-%d %H:%M:%S') for meter in meters],
            '库存状态': ['在库' if meter.quantity > 0 else '已出库' for meter in meters]
        }
        
        # 创建DataFrame
        df = pd.DataFrame(data)
        
        # 创建Excel文件
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            if stock_status == 'in':
                sheet_name = '在库水表'
                download_name = '在库水表清单.xlsx'
            elif stock_status == 'out':
                sheet_name = '已出库水表'
                download_name = '已出库水表清单.xlsx'
            else:
                sheet_name = '水表清单'
                download_name = '水表清单.xlsx'
            df.to_excel(writer, index=False, sheet_name=sheet_name)
        
        output.seek(0)
        
        # 设置响应头，不设置超时
        return send_file(output, 
                        as_attachment=True, 
                        download_name=download_name, 
                        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    
    # 获取筛选选项
    # 型号选项
    models = get_config_list('models', ['NB', '4G', '蓝牙'])
    # 运营商选项
    operators = get_config_list('operators', ['移动', '电信', '联通'])
    # 口径选项
    diameters = get_config_list('diameters', ['DN15', 'DN20', 'DN25'])
    # 库房选项
    warehouses = get_config_list('warehouses', ['大库房', '小库房'])
    
    return render_template('inventory.html', 
                          meters=meters, 
                          models=models, 
                          operators=operators, 
                          diameters=diameters, 
                          warehouses=warehouses,
                          selected_model=model,
                          selected_operator=operator,
                          selected_diameter=diameter,
                          selected_warehouse=warehouse,
                          selected_stock_status=stock_status)

@app.route('/out_inventory', methods=['GET', 'POST'])
@login_required
def out_inventory():
    """查询已出库水表，支持筛选和Excel导出"""
    # 获取筛选参数并清理
    model = request.args.get('model', '').strip()
    operator = request.args.get('operator', '').strip()
    diameter = request.args.get('diameter', '').strip()
    warehouse = request.args.get('warehouse', '').strip()
    export = request.args.get('export', '').strip()
    
    # 构建查询：直接查询出库记录，关联水表信息
    query = InventoryRecord.query.options(
        db.joinedload(InventoryRecord.water_meter)
    ).filter(InventoryRecord.type == 'out')
    
    # 添加筛选条件，通过关联的水表表
    if model:
        query = query.filter(InventoryRecord.water_meter.has(model=model))
    if operator:
        query = query.filter(InventoryRecord.water_meter.has(operator=operator))
    if diameter:
        query = query.filter(InventoryRecord.water_meter.has(diameter=diameter))
    if warehouse:
        query = query.filter(InventoryRecord.water_meter.has(warehouse=warehouse))
    
    # 按出库时间倒序排列
    query = query.order_by(InventoryRecord.record_date.desc())
    
    # 为列表页面添加分页，导出时不使用分页
    page = request.args.get('page', 1, type=int)
    per_page = 20
    
    if export == 'excel':
        # 导出时获取所有数据
        records = query.all()
    else:
        # 列表页面使用分页
        records = query.paginate(page=page, per_page=per_page)
    
    # 导出Excel功能
    if export == 'excel':
        import io
        from flask import send_file
        
        # 准备数据
        data = {
            '型号': [record.water_meter.model for record in records],
            '运营商': [record.water_meter.operator for record in records],
            '口径': [record.water_meter.diameter for record in records],
            '库房': [record.water_meter.warehouse for record in records],
            '出库日期': [record.record_date.strftime('%Y-%m-%d %H:%M:%S') for record in records],
            '出库数量': [record.quantity for record in records],
            '金额': [record.amount for record in records],
            '备注': [record.notes if record.notes else '' for record in records],
            '操作员': [record.operator for record in records]
        }
        
        # 创建DataFrame
        df = pd.DataFrame(data)
        
        # 创建Excel文件
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, index=False, sheet_name='已出库记录')
        
        output.seek(0)
        
        # 设置响应头，不设置超时
        return send_file(output, 
                        as_attachment=True, 
                        download_name='已出库记录清单.xlsx', 
                        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    
    # 获取筛选选项
    # 型号选项
    models = get_config_list('models', ['NB', '4G', '蓝牙'])
    # 运营商选项
    operators = get_config_list('operators', ['移动', '电信', '联通'])
    # 口径选项
    diameters = get_config_list('diameters', ['DN15', 'DN20', 'DN25'])
    # 库房选项
    warehouses = get_config_list('warehouses', ['大库房', '小库房'])
    
    return render_template('out_inventory.html', 
                          records=records, 
                          models=models, 
                          operators=operators, 
                          diameters=diameters, 
                          warehouses=warehouses,
                          selected_model=model,
                          selected_operator=operator,
                          selected_diameter=diameter,
                          selected_warehouse=warehouse)



@app.route('/config', methods=['GET', 'POST'])
@login_required
def config():
    """配置管理页面"""
    # 获取所有配置
    configs = Config.query.all()
    
    # 处理表单提交
    if request.method == 'POST':
        # 更新或创建库房配置
        warehouses = request.form.get('warehouses', '')
        warehouses_config = Config.query.filter_by(key='warehouses').first()
        if warehouses_config:
            warehouses_config.value = warehouses
        else:
            # 如果配置不存在，创建新的配置项
            new_warehouses = Config(
                key='warehouses',
                value=warehouses,
                description='库房列表，逗号分隔'
            )
            db.session.add(new_warehouses)
        
        # 更新或创建口径配置
        diameters = request.form.get('diameters', '')
        diameters_config = Config.query.filter_by(key='diameters').first()
        if diameters_config:
            diameters_config.value = diameters
        else:
            new_diameters = Config(
                key='diameters',
                value=diameters,
                description='口径列表，逗号分隔'
            )
            db.session.add(new_diameters)
        
        # 更新或创建型号配置
        models = request.form.get('models', '')
        models_config = Config.query.filter_by(key='models').first()
        if models_config:
            models_config.value = models
        else:
            new_models = Config(
                key='models',
                value=models,
                description='水表型号列表，逗号分隔'
            )
            db.session.add(new_models)
        
        # 更新或创建运营商配置
        operators = request.form.get('operators', '')
        operators_config = Config.query.filter_by(key='operators').first()
        if operators_config:
            operators_config.value = operators
        else:
            new_operators = Config(
                key='operators',
                value=operators,
                description='运营商列表，逗号分隔'
            )
            db.session.add(new_operators)
        
        # 保存到数据库
        db.session.commit()
        
        flash('配置已成功更新', 'success')
        return redirect(url_for('config'))
    
    # 获取当前配置值
    warehouses = get_config('warehouses', '大库房,小库房')
    diameters = get_config('diameters', 'DN15,DN20,DN25')
    models = get_config('models', 'NB,4G,蓝牙')
    operators = get_config('operators', '移动,电信,联通')
    
    return render_template('config.html', warehouses=warehouses, diameters=diameters, models=models, operators=operators, configs=configs)

@app.route('/single_out_success')
@login_required
def single_out_success():
    """单个出库成功页面，包含打印功能"""
    from flask import session
    out_info = session.get('out_info')
    
    if not out_info:
        flash('未找到出库信息', 'danger')
        return redirect(url_for('single_out'))
    
    return render_template('single_out_success.html', out_info=out_info)

@app.route('/batch_out_success')
@login_required
def batch_out_success():
    """批量出库成功页面，包含打印功能"""
    from flask import session
    batch_out_info = session.get('batch_out_info')
    
    if not batch_out_info:
        flash('未找到批量出库信息', 'danger')
        return redirect(url_for('batch_out'))
    
    return render_template('batch_out_success.html', batch_out_info=batch_out_info)

@app.route('/download_in_template')
@login_required
def download_in_template():
    """下载入库模板，只有列名，带选择框功能"""
    import io
    from flask import send_file
    from openpyxl import Workbook
    from openpyxl.worksheet.datavalidation import DataValidation
    
    # 从配置中获取所有选项
    models = get_config_list('models', ['NB', '4G', '蓝牙'])
    operators = get_config_list('operators', ['移动', '电信', '联通'])
    diameters = get_config_list('diameters', ['DN15', 'DN20', 'DN25'])
    warehouses = get_config_list('warehouses', ['大库房', '小库房'])
    
    # 创建工作簿和工作表
    wb = Workbook()
    ws = wb.active
    ws.title = '入库模板'
    
    # 设置列名
    headers = ['型号', '运营商', '口径', '库房', '数量']
    for col, header in enumerate(headers, 1):
        ws.cell(row=1, column=col, value=header)
    
    # 添加配置数据到隐藏列
    ws['G1'] = '型号选项'
    for i, model in enumerate(models, 2):
        ws[f'G{i}'] = model
    
    ws['H1'] = '运营商选项'
    # 在运营商选项中添加一个空选项，使其成为可选字段
    ws[f'H2'] = ''
    for i, operator in enumerate(operators, 3):
        ws[f'H{i}'] = operator
    
    ws['I1'] = '口径选项'
    for i, diameter in enumerate(diameters, 2):
        ws[f'I{i}'] = diameter
    
    ws['J1'] = '库房选项'
    for i, warehouse in enumerate(warehouses, 2):
        ws[f'J{i}'] = warehouse
    
    # 创建数据验证规则，确保范围精确匹配实际数据
    # 型号选择框
    if models:
        dv_model = DataValidation(type="list", formula1=f"'{ws.title}'!$G$2:$G${len(models) + 1}", allow_blank=True)
        dv_model.error = "请从下拉列表中选择型号"
        dv_model.errorTitle = "输入错误"
        ws.add_data_validation(dv_model)
    
    # 运营商选择框
    if operators:
        dv_operator = DataValidation(type="list", formula1=f"'{ws.title}'!$H$2:$H${len(operators) + 1}", allow_blank=True)
        dv_operator.error = "请从下拉列表中选择运营商"
        dv_operator.errorTitle = "输入错误"
        ws.add_data_validation(dv_operator)
    
    # 口径选择框
    if diameters:
        dv_diameter = DataValidation(type="list", formula1=f"'{ws.title}'!$I$2:$I${len(diameters) + 1}", allow_blank=True)
        dv_diameter.error = "请从下拉列表中选择口径"
        dv_diameter.errorTitle = "输入错误"
        ws.add_data_validation(dv_diameter)
    
    # 库房选择框
    if warehouses:
        dv_warehouse = DataValidation(type="list", formula1=f"'{ws.title}'!$J$2:$J${len(warehouses) + 1}", allow_blank=True)
        dv_warehouse.error = "请从下拉列表中选择库房"
        dv_warehouse.errorTitle = "输入错误"
        ws.add_data_validation(dv_warehouse)
    
    # 数量输入限制
    dv_quantity = DataValidation(type="whole", operator="greaterThan", formula1="0", allow_blank=True)
    dv_quantity.error = "数量必须大于0"
    dv_quantity.errorTitle = "输入错误"
    ws.add_data_validation(dv_quantity)
    
    # 设置隐藏列
    ws.column_dimensions['G'].hidden = True
    ws.column_dimensions['H'].hidden = True
    ws.column_dimensions['I'].hidden = True
    ws.column_dimensions['J'].hidden = True
    
    # 应用数据验证到相应列（从第2行到第100行）
    dv_model.add(f'A2:A100')
    dv_operator.add(f'B2:B100')
    dv_diameter.add(f'C2:C100')
    dv_warehouse.add(f'D2:D100')
    dv_quantity.add(f'E2:E100')
    
    # 添加筛选
    ws.auto_filter.ref = 'A1:E1'
    
    # 设置列宽
    column_widths = {'A': 15, 'B': 15, 'C': 10, 'D': 15, 'E': 10}
    for col, width in column_widths.items():
        ws.column_dimensions[col].width = width
    
    # 创建Excel文件
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    
    # 发送文件
    return send_file(output, as_attachment=True, download_name='水表入库模板.xlsx', mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

@app.route('/inventory_log', methods=['GET', 'POST'])
@login_required
def inventory_log():
    """出入库日志管理，支持撤回操作"""
    # 处理撤回操作
    if request.method == 'POST':
        record_id = request.form.get('record_id')
        if record_id:
            try:
                # 查找要撤回的记录
                record = InventoryRecord.query.get_or_404(record_id)
                
                # 查找对应的水表记录
                meter = WaterMeter.query.get_or_404(record.water_meter_id)
                
                # 根据记录类型进行撤回操作
                rec_type = record.type
                rec_qty = record.quantity
                if record.type == 'in':
                    meter.quantity -= record.quantity
                    if meter.quantity < 0:
                        meter.quantity = 0
                elif record.type == 'out':
                    meter.quantity += record.quantity
                # 删除关联的备注照片文件
                base = app.config.get('PHOTOS_UPLOAD_FOLDER')
                for p in list(record.photos):
                    fp = os.path.join(base, p.file_path) if base and p.file_path else None
                    if fp and os.path.isfile(fp):
                        try:
                            os.remove(fp)
                        except Exception:
                            pass
                db.session.delete(record)
                db.session.commit()
                flash(f'成功撤回{rec_type}库记录，数量：{rec_qty}', 'success')
            except Exception as e:
                flash(f'撤回失败：{str(e)}', 'danger')
            return redirect(url_for('inventory_log', **request.args))
    
    # 获取筛选参数
    notes_search = request.args.get('notes', '').strip()
    
    # 为日志页面添加分页
    page = request.args.get('page', 1, type=int)
    per_page = 20
    
    # 构建查询，预加载水表与备注照片
    query = InventoryRecord.query.options(
        db.joinedload(InventoryRecord.water_meter),
        db.joinedload(InventoryRecord.photos)
    )
    
    # 添加备注模糊搜索条件
    if notes_search:
        query = query.filter(InventoryRecord.notes.like(f'%{notes_search}%'))
    
    # 按时间倒序排列
    records = query.order_by(InventoryRecord.record_date.desc()).paginate(page=page, per_page=per_page)
    
    # 准备日志数据（含备注照片）
    log_data = []
    for record in records.items:
        photos = [{'id': p.id, 'url': url_for('serve_photo', photo_id=p.id), 'remark': p.remark} for p in record.photos]
        log_data.append({
            'id': record.id,
            'model': record.water_meter.model,
            'diameter': record.water_meter.diameter,
            'warehouse': record.water_meter.warehouse,
            'operator': record.operator,
            'type': '入库' if record.type == 'in' else '出库',
            'quantity': record.quantity,
            'amount': record.amount,
            'record_date': record.record_date.strftime('%Y-%m-%d %H:%M:%S'),
            'notes': record.notes,
            'photos': photos
        })
    
    return render_template('inventory_log.html', records=log_data, pagination=records)


@app.route('/record/<int:record_id>/photos')
@login_required
def record_photos(record_id):
    """新标签页展示某条出入库记录的备注照片"""
    record = InventoryRecord.query.options(
        db.joinedload(InventoryRecord.water_meter),
        db.joinedload(InventoryRecord.photos)
    ).get_or_404(record_id)
    photos = [{'id': p.id, 'url': url_for('serve_photo', photo_id=p.id), 'remark': p.remark} for p in record.photos]
    rec_info = {
        'id': record.id,
        'model': record.water_meter.model,
        'diameter': record.water_meter.diameter,
        'warehouse': record.water_meter.warehouse,
        'type': '入库' if record.type == 'in' else '出库',
        'quantity': record.quantity,
        'record_date': record.record_date.strftime('%Y-%m-%d %H:%M:%S'),
    }
    return render_template('record_photos.html', record=rec_info, photos=photos)


@app.route('/photo/<int:photo_id>')
@login_required
def serve_photo(photo_id):
    """查看出入库记录关联的备注照片"""
    photo = RecordPhoto.query.get_or_404(photo_id)
    base = app.config.get('PHOTOS_UPLOAD_FOLDER')
    if not base or not photo.file_path:
        return '', 404
    path = os.path.join(base, photo.file_path)
    if not os.path.isfile(path):
        return '', 404
    return send_from_directory(base, photo.file_path, as_attachment=False)


@app.route('/get_warehouses')
@login_required
def get_warehouses():
    """根据型号和口径获取仓库库存数据"""
    model = request.args.get('model', '')
    diameter = request.args.get('diameter', '')
    
    # 验证参数
    if not model or not diameter:
        return jsonify({'warehouses': []})
    
    # 获取所有库房配置
    all_warehouses = get_config_list('warehouses', ['大库房', '小库房'])
    
    # 准备结果列表
    warehouse_data = []
    
    # 计算每个库房的库存数量
    for warehouse in all_warehouses:
        # 查询该库房中特定型号和口径的水表库存
        meter = WaterMeter.query.filter_by(
            model=model,
            diameter=diameter,
            warehouse=warehouse
        ).first()
        
        # 如果存在记录，获取数量，否则数量为0
        quantity = meter.quantity if meter else 0
        warehouse_data.append({
            'name': warehouse,
            'quantity': quantity
        })
    
    return jsonify({'warehouses': warehouse_data})


@app.route('/download_out_template')
@login_required
def download_out_template():
    """下载出库模板，只有列名，带选择框功能"""
    import io
    from flask import send_file
    from openpyxl import Workbook
    from openpyxl.worksheet.datavalidation import DataValidation
    
    # 从配置中获取所有选项
    models = get_config_list('models', ['NB', '4G', '蓝牙'])
    operators = get_config_list('operators', ['移动', '电信', '联通'])
    diameters = get_config_list('diameters', ['DN15', 'DN20', 'DN25'])
    warehouses = get_config_list('warehouses', ['大库房', '小库房'])
    
    # 创建工作簿和工作表
    wb = Workbook()
    ws = wb.active
    ws.title = '出库模板'
    
    # 设置列名
    headers = ['型号', '运营商', '口径', '库房', '出库数量']
    for col, header in enumerate(headers, 1):
        ws.cell(row=1, column=col, value=header)
    
    # 添加配置数据到隐藏列
    ws['G1'] = '型号选项'
    for i, model in enumerate(models, 2):
        ws[f'G{i}'] = model
    
    ws['H1'] = '运营商选项'
    # 在运营商选项中添加一个空选项，使其成为可选字段
    ws[f'H2'] = ''
    for i, operator in enumerate(operators, 3):
        ws[f'H{i}'] = operator
    
    ws['I1'] = '口径选项'
    for i, diameter in enumerate(diameters, 2):
        ws[f'I{i}'] = diameter
    
    ws['J1'] = '库房选项'
    for i, warehouse in enumerate(warehouses, 2):
        ws[f'J{i}'] = warehouse
    
    # 创建数据验证规则，确保范围精确匹配实际数据
    # 型号选择框
    if models:
        dv_model = DataValidation(type="list", formula1=f"'{ws.title}'!$G$2:$G${len(models) + 1}", allow_blank=True)
        dv_model.error = "请从下拉列表中选择型号"
        dv_model.errorTitle = "输入错误"
        ws.add_data_validation(dv_model)
    
    # 运营商选择框
    if operators:
        dv_operator = DataValidation(type="list", formula1=f"'{ws.title}'!$H$2:$H${len(operators) + 1}", allow_blank=True)
        dv_operator.error = "请从下拉列表中选择运营商"
        dv_operator.errorTitle = "输入错误"
        ws.add_data_validation(dv_operator)
    
    # 口径选择框
    if diameters:
        dv_diameter = DataValidation(type="list", formula1=f"'{ws.title}'!$I$2:$I${len(diameters) + 1}", allow_blank=True)
        dv_diameter.error = "请从下拉列表中选择口径"
        dv_diameter.errorTitle = "输入错误"
        ws.add_data_validation(dv_diameter)
    
    # 库房选择框
    if warehouses:
        dv_warehouse = DataValidation(type="list", formula1=f"'{ws.title}'!$J$2:$J${len(warehouses) + 1}", allow_blank=True)
        dv_warehouse.error = "请从下拉列表中选择库房"
        dv_warehouse.errorTitle = "输入错误"
        ws.add_data_validation(dv_warehouse)
    
    # 数量输入限制
    dv_quantity = DataValidation(type="whole", operator="greaterThan", formula1="0", allow_blank=True)
    dv_quantity.error = "出库数量必须大于0"
    dv_quantity.errorTitle = "输入错误"
    ws.add_data_validation(dv_quantity)
    
    # 设置隐藏列
    ws.column_dimensions['G'].hidden = True
    ws.column_dimensions['H'].hidden = True
    ws.column_dimensions['I'].hidden = True
    ws.column_dimensions['J'].hidden = True
    
    # 应用数据验证到相应列（从第2行到第100行）
    dv_model.add(f'A2:A100')
    dv_operator.add(f'B2:B100')
    dv_diameter.add(f'C2:C100')
    dv_warehouse.add(f'D2:D100')
    dv_quantity.add(f'E2:E100')
    
    # 添加筛选
    ws.auto_filter.ref = 'A1:E1'
    
    # 设置列宽
    column_widths = {'A': 15, 'B': 15, 'C': 10, 'D': 15, 'E': 12}
    for col, width in column_widths.items():
        ws.column_dimensions[col].width = width
    
    # 创建Excel文件
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    
    # 发送文件
    return send_file(output, as_attachment=True, download_name='水表出库模板.xlsx', mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

# 配置相关辅助函数
def init_default_config():
    """初始化系统默认配置
    
    该函数会检查系统配置表，如果不存在默认配置，则创建以下默认配置：
    - warehouses: 库房列表，默认值为 '大库房,小库房'
    - diameters: 口径列表，默认值为 'DN15,DN20,DN25'
    - models: 水表型号列表，默认值为 'NB,4G,蓝牙'
    - operators: 运营商列表，默认值为 '移动,电信,联通'
    
    该函数在应用启动时调用，确保系统有基本的配置数据可用。
    """
    # 默认库房配置
    default_warehouses = Config.query.filter_by(key='warehouses').first()
    if not default_warehouses:
        default_warehouses = Config(
            key='warehouses',
            value='大库房,小库房',
            description='库房列表，逗号分隔'
        )
        db.session.add(default_warehouses)
    
    # 默认口径配置
    default_diameters = Config.query.filter_by(key='diameters').first()
    if not default_diameters:
        default_diameters = Config(
            key='diameters',
            value='DN15,DN20,DN25,DN40,DN50,DN80,DN100,DN125,RTU',
            description='口径列表，逗号分隔'
        )
        db.session.add(default_diameters)
    
    # 默认型号配置
    default_models = Config.query.filter_by(key='models').first()
    if not default_models:
        default_models = Config(
            key='models',
            value='NB物联网水表（一体）,NB物联网水表（分体）,NB物联网蓝牙水表（分体）,机械表,4G物联网水表（分体）,垂直螺翼水平冷水表,NB抄表终端,4G抄表终端,田间电动阀门,智能网关',
            description='水表型号列表，逗号分隔'
        )
        db.session.add(default_models)
    
    # 默认运营商配置
    default_operators = Config.query.filter_by(key='operators').first()
    if not default_operators:
        default_operators = Config(
            key='operators',
            value='移动,电信,联通',
            description='运营商列表，逗号分隔'
        )
        db.session.add(default_operators)
    
    db.session.commit()

def get_config(key, default_value=None):
    """获取配置值
    
    Args:
        key (str): 配置键名
        default_value (any, optional): 如果配置不存在，返回的默认值
        
    Returns:
        str or any: 配置值，如果配置不存在则返回默认值
        
    Notes:
        - 配置值从Config表中查询
    """
    config = Config.query.filter_by(key=key).first()
    return config.value if config else default_value

def get_config_list(key, default_list=None):
    """获取配置列表，按逗号分隔
    
    Args:
        key (str): 配置键名
        default_list (list, optional): 如果配置不存在，返回的默认列表
        
    Returns:
        list: 配置值分割后的列表
        
    Notes:
        - 该函数会调用get_config获取配置值，然后按逗号分割
        - 会自动去除每个项的前后空格
        - 会过滤掉空字符串
        - 如果配置不存在或为空，返回默认列表
    """
    value = get_config(key)
    if value:
        return [item.strip() for item in value.split(',') if item.strip()]
    return default_list or []


def get_warehouse_with_quantity(model=None, diameter=None):
    """获取带有库存数量的库房列表
    
    Args:
        model (str, optional): 水表型号
        diameter (str, optional): 水表口径
        
    Returns:
        list: 包含库房名称和库存数量的字典列表，格式为{'name': '库房名称', 'quantity': 库存数量}
    """
    # 获取所有库房配置
    warehouses = get_config_list('warehouses', ['大库房', '小库房'])
    
    # 计算每个库房的库存数量
    warehouse_quantity = []
    for warehouse in warehouses:
        # 构建查询条件
        query = WaterMeter.query.filter_by(warehouse=warehouse)
        
        # 如果提供了型号和口径，添加到查询条件中
        if model and diameter:
            query = query.filter_by(model=model, diameter=diameter)
        
        # 查询该库房的库存数量
        meter = query.first()
        quantity = meter.quantity if meter else 0
        
        warehouse_quantity.append({
            'name': warehouse,
            'quantity': quantity
        })
    
    return warehouse_quantity

def format_diameter(diameter):
    """格式化口径值，确保数据的一致性
    
    Args:
        diameter (str): 口径值，可以是纯数字、包含DN前缀或其他格式
        
    Returns:
        str: 格式化后的口径值，统一为大写的DN格式
        
    Notes:
        - 如果输入为空，返回None
        - 如果是纯数字，自动添加DN前缀
        - 如果包含dn前缀，自动转为大写
        - 其他情况，直接返回原始值
    
    Examples:
        >>> format_diameter('15')
        'DN15'
        >>> format_diameter('dn20')
        'DN20'
        >>> format_diameter('DN25')
        'DN25'
        >>> format_diameter('')
        None
    """
    if not diameter:
        return diameter
    
    # 去除前后空格
    diameter = diameter.strip()
    
    # 如果是纯数字，添加DN前缀
    if diameter.isdigit():
        return f"DN{diameter}"
    
    # 如果包含dn或DN，转为大写
    if diameter.lower().startswith('dn'):
        return diameter.upper()
    
    # 其他情况，直接返回
    return diameter

def get_stock(meter_id):
    """计算水表的当前库存"""
    # 不再使用该函数，直接从WaterMeter.quantity获取库存
    return 0