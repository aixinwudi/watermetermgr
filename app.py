# -*- coding: utf-8 -*-
"""
水表出入库系统 - Web版本
主应用入口文件
"""

from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
import os

# 创建Flask应用实例
app = Flask(__name__)

# 加载配置文件
app.config.from_object('config.Config')

# 初始化数据库
db = SQLAlchemy(app)

# 初始化登录管理
login_manager = LoginManager(app)
login_manager.login_view = 'login'  # 设置登录视图
login_manager.login_message = '请先登录才能访问该页面'
login_manager.login_message_category = 'warning'


# 用户加载函数
@login_manager.user_loader
def load_user(user_id):
    from models import User
    return User.query.get(int(user_id))

if __name__ == '__main__':
    # 导入模型和视图（放在这里避免循环导入）
    from models import *
    from views import *
    
    # 确保数据库表已创建
    with app.app_context():
        db.create_all()
        # 确保照片上传目录存在
        photos_dir = app.config.get('PHOTOS_UPLOAD_FOLDER')
        if photos_dir and not os.path.exists(photos_dir):
            os.makedirs(photos_dir)
        
        # 初始化默认配置
        from views import init_default_config
        init_default_config()
        
        # 初始化默认管理员账户
        from models import User
        admin = User.query.filter_by(username='admin').first()
        if not admin:
            admin = User(username='admin')
            admin.password = 'admin123'  # 设置默认密码
            db.session.add(admin)
            db.session.commit()
            print("默认管理员账户已创建: 用户名='admin', 密码='admin123'")
    # 运行应用
    app.run(host='0.0.0.0', port=4567, debug=False)