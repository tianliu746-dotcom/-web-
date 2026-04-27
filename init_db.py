from app import app
from models import db, User
from werkzeug.security import generate_password_hash

with app.app_context():
    # 创建所有表
    db.create_all()
    print("✅ 数据表创建成功")

    # 创建管理员账户
    admin = User.query.filter_by(username='admin').first()
    if not admin:
        admin = User(
            username='admin',
            email='admin@example.com',
            password_hash=generate_password_hash('admin123'),
            role='admin'
        )
        db.session.add(admin)
        print("✅ 管理员账户创建成功")

    # 创建测试用户
    test_user = User.query.filter_by(username='test').first()
    if not test_user:
        test_user = User(
            username='test',
            email='test@example.com',
            password_hash=generate_password_hash('test123')
        )
        db.session.add(test_user)
        print("✅ 测试用户创建成功")

    # 提交到数据库
    db.session.commit()
    print("=" * 40)
    print("🎉 数据库初始化完成！")
    print("管理员账号: admin / admin123")
    print("测试账号: test / test123")
    print("=" * 40)