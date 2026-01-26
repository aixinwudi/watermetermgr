# -*- coding: utf-8 -*-
"""
系统配置文件
"""

import os
import secrets

class Config:
    """系统配置类"""
    
    # 应用配置
    # 使用环境变量或生成随机密钥，避免硬编码
    SECRET_KEY = os.environ.get('SECRET_KEY') or secrets.token_urlsafe(32)
    
    # 数据库配置 - SQLite3
    # 使用SQLite3数据库，文件存储在instance目录
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or 'sqlite:///' + os.path.join(os.path.abspath(os.path.dirname(__file__)), 'instance', 'water_meter.db')
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    
    # 文件上传配置
    UPLOAD_FOLDER = os.path.join(os.path.abspath(os.path.dirname(__file__)), 'uploads')
    # 限制文件大小为10MB
    MAX_CONTENT_LENGTH = 10 * 1024 * 1024
    
    # 允许的文件扩展名
    ALLOWED_EXTENSIONS = {'xlsx', 'xls'}

    # 照片上传配置（可选功能：备注照片）
    PHOTOS_UPLOAD_FOLDER = os.path.join(os.path.abspath(os.path.dirname(__file__)), 'uploads', 'photos')
    ALLOWED_PHOTO_EXTENSIONS = {'jpg', 'jpeg', 'png', 'gif', 'webp'}