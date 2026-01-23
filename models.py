# -*- coding: utf-8 -*-
"""
数据库模型定义
"""

from app import db
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import UserMixin

class Config(db.Model):
    """系统配置模型"""
    __tablename__ = 'config'
    
    id = db.Column(db.Integer, primary_key=True, autoincrement=True, comment='配置ID')
    key = db.Column(db.String(50), unique=True, nullable=False, comment='配置键')
    value = db.Column(db.String(200), nullable=False, comment='配置值')
    description = db.Column(db.String(200), comment='配置描述')
    created_at = db.Column(db.DateTime, default=datetime.utcnow, comment='创建时间')
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, comment='更新时间')

class WaterMeter(db.Model):
    """水表信息模型"""
    __tablename__ = 'water_meter'
    
    id = db.Column(db.Integer, primary_key=True, autoincrement=True, comment='记录ID')
    model = db.Column(db.String(20), nullable=False, comment='水表型号：NB、4G、蓝牙')
    operator = db.Column(db.String(20), nullable=True, default=None, comment='运营商')
    diameter = db.Column(db.String(20), nullable=False, comment='口径')
    warehouse = db.Column(db.String(20), nullable=False, comment='库房')
    quantity = db.Column(db.Integer, nullable=False, default=0, comment='库存数量')
    created_at = db.Column(db.DateTime, default=datetime.utcnow, comment='创建日期')
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, comment='更新日期')
    
    # 关系定义
    records = db.relationship('InventoryRecord', backref='water_meter', lazy=True)
    
    def __repr__(self):
        return f'<WaterMeter {self.id} - {self.model} - {self.diameter}>'

class InventoryRecord(db.Model):
    """出入库记录模型"""
    __tablename__ = 'inventory_record'
    
    id = db.Column(db.Integer, primary_key=True, autoincrement=True, comment='记录ID')
    water_meter_id = db.Column(db.Integer, db.ForeignKey('water_meter.id'), nullable=False, comment='水表记录ID')
    type = db.Column(db.String(10), nullable=False, comment='记录类型：in=入库，out=出库')
    quantity = db.Column(db.Integer, nullable=False, comment='数量')
    record_date = db.Column(db.DateTime, default=datetime.utcnow, comment='记录日期')
    notes = db.Column(db.Text, comment='备注')
    
    def __repr__(self):
        return f'<InventoryRecord {self.id} - {self.type} - {self.quantity}>'


class User(db.Model, UserMixin):
    """用户模型"""
    __tablename__ = 'user'
    
    id = db.Column(db.Integer, primary_key=True, autoincrement=True, comment='用户ID')
    username = db.Column(db.String(50), unique=True, nullable=False, comment='用户名')
    password_hash = db.Column(db.String(128), nullable=False, comment='密码哈希')
    role = db.Column(db.String(20), nullable=False, default='user', comment='角色：admin或user')
    created_at = db.Column(db.DateTime, default=datetime.utcnow, comment='创建时间')
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, comment='更新时间')
    
    # 密码属性，用于设置密码时自动生成哈希
    @property
    def password(self):
        raise AttributeError('password is not a readable attribute')
    
    @password.setter
    def password(self, password):
        self.password_hash = generate_password_hash(password)
    
    # 验证密码
    def verify_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    # 检查是否为管理员
    def is_admin(self):
        return self.role == 'admin'
    
    def __repr__(self):
        return f'<User {self.username} - {self.role}>'