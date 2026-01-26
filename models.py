# -*- coding: utf-8 -*-
"""
数据库模型定义
"""

from app import db
from datetime import datetime, date, time
from sqlalchemy import DECIMAL
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import UserMixin

class Config(db.Model):
    """系统配置模型"""
    __tablename__ = 'config'
    
    id = db.Column(db.Integer, primary_key=True, autoincrement=True, comment='配置ID')
    key = db.Column(db.String(50), unique=True, nullable=False, comment='配置键')
    value = db.Column(db.String(200), nullable=False, comment='配置值')
    description = db.Column(db.String(200), comment='配置描述')
    created_at = db.Column(db.DateTime, default=datetime.now, comment='创建时间')
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now, comment='更新时间')

class WaterMeter(db.Model):
    """水表信息模型"""
    __tablename__ = 'water_meter'
    
    id = db.Column(db.Integer, primary_key=True, autoincrement=True, comment='记录ID')
    model = db.Column(db.String(20), nullable=False, index=True, comment='水表型号：NB、4G、蓝牙')
    operator = db.Column(db.String(20), nullable=True, default=None, comment='运营商')
    diameter = db.Column(db.String(20), nullable=False, index=True, comment='口径')
    warehouse = db.Column(db.String(20), nullable=False, index=True, comment='库房')
    quantity = db.Column(db.Integer, nullable=False, default=0, index=True, comment='库存数量')
    created_at = db.Column(db.DateTime, default=datetime.now, comment='创建日期')
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now, comment='更新日期')
    
    # 关系定义
    records = db.relationship('InventoryRecord', backref='water_meter', lazy=True)
    
    def __repr__(self):
        return f'<WaterMeter {self.id} - {self.model} - {self.diameter}>'

class InventoryRecord(db.Model):
    """出入库记录模型"""
    __tablename__ = 'inventory_record'
    
    id = db.Column(db.Integer, primary_key=True, autoincrement=True, comment='记录ID')
    water_meter_id = db.Column(db.Integer, db.ForeignKey('water_meter.id'), nullable=False, index=True, comment='水表记录ID')
    type = db.Column(db.String(10), nullable=False, index=True, comment='记录类型：in=入库，out=出库')
    quantity = db.Column(db.Integer, nullable=False, comment='数量')
    record_date = db.Column(db.DateTime, default=datetime.now, index=True, comment='记录日期')
    operator = db.Column(db.String(50), nullable=False, comment='操作员')
    notes = db.Column(db.Text, comment='备注')
    amount = db.Column(DECIMAL(10, 2), nullable=True, default=None, comment='金额')

    # 关联的备注照片（可选）
    photos = db.relationship('RecordPhoto', backref='inventory_record', lazy=True, cascade='all, delete-orphan')
    
    def __repr__(self):
        return f'<InventoryRecord {self.id} - {self.type} - {self.quantity} - {self.operator}>'


class RecordPhoto(db.Model):
    """出入库记录关联的备注照片模型（可选功能）"""
    __tablename__ = 'record_photo'
    
    id = db.Column(db.Integer, primary_key=True, autoincrement=True, comment='照片ID')
    inventory_record_id = db.Column(db.Integer, db.ForeignKey('inventory_record.id', ondelete='CASCADE'), nullable=False, index=True, comment='出入库记录ID')
    file_path = db.Column(db.String(255), nullable=False, comment='存储路径')
    remark = db.Column(db.String(500), nullable=True, comment='照片备注')
    created_at = db.Column(db.DateTime, default=datetime.now, comment='上传时间')
    
    def __repr__(self):
        return f'<RecordPhoto {self.id} - record {self.inventory_record_id}>'


class User(db.Model, UserMixin):
    """用户模型"""
    __tablename__ = 'user'
    
    id = db.Column(db.Integer, primary_key=True, autoincrement=True, comment='用户ID')
    username = db.Column(db.String(50), unique=True, nullable=False, comment='用户名')
    password_hash = db.Column(db.String(128), nullable=False, comment='密码哈希')
    created_at = db.Column(db.DateTime, default=datetime.now, comment='创建时间')
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now, comment='更新时间')
    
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
    
    def __repr__(self):
        return f'<User {self.username}>'