from flask import Flask, render_template, redirect, url_for, flash, request, jsonify
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from apscheduler.schedulers.background import BackgroundScheduler
from datetime import datetime, timedelta
import atexit
from models import db, User, Task, TaskLog
from forms import LoginForm, RegisterForm, TaskForm

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-change-in-production'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///task_manager.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# 初始化扩展
db.init_app(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message = '请先登录'

# 定时任务
scheduler = BackgroundScheduler()
scheduler.start()
atexit.register(lambda: scheduler.shutdown())


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# 首页
@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return render_template('index.html')


# 登录
@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))

    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(username=form.username.data).first()
        if user and check_password_hash(user.password_hash, form.password.data):
            login_user(user)
            flash('登录成功！', 'success')
            next_page = request.args.get('next')
            return redirect(next_page) if next_page else redirect(url_for('dashboard'))
        else:
            flash('用户名或密码错误', 'danger')
    return render_template('login.html', form=form)


# 注册
@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))

    form = RegisterForm()
    if form.validate_on_submit():
        hashed_password = generate_password_hash(form.password.data)
        user = User(
            username=form.username.data,
            email=form.email.data,
            password_hash=hashed_password
        )
        db.session.add(user)
        db.session.commit()
        flash('注册成功，请登录', 'success')
        return redirect(url_for('login'))
    return render_template('register.html', form=form)


# 退出
@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('您已退出登录', 'info')
    return redirect(url_for('index'))


# 仪表盘
@app.route('/dashboard')
@login_required
def dashboard():
    # 统计信息
    total_tasks = Task.query.count()
    my_tasks = Task.query.filter_by(assigned_to=current_user.id).count()
    completed_tasks = Task.query.filter_by(status='done', assigned_to=current_user.id).count()
    overdue_tasks = Task.query.filter(
        Task.assigned_to == current_user.id,
        Task.status != 'done',
        Task.due_date < datetime.utcnow()
    ).count()

    # 最近任务
    recent_tasks = Task.query.filter_by(assigned_to=current_user.id) \
        .order_by(Task.created_at.desc()) \
        .limit(5) \
        .all()

    # 按状态统计
    todo_tasks = Task.query.filter_by(status='todo', assigned_to=current_user.id).count()
    doing_tasks = Task.query.filter_by(status='doing', assigned_to=current_user.id).count()

    return render_template('dashboard.html',
                           total_tasks=total_tasks,
                           my_tasks=my_tasks,
                           completed_tasks=completed_tasks,
                           overdue_tasks=overdue_tasks,
                           recent_tasks=recent_tasks,
                           todo_tasks=todo_tasks,
                           doing_tasks=doing_tasks)


# 任务列表
@app.route('/tasks')
@login_required
def tasks():
    # 获取筛选参数
    status = request.args.get('status')
    priority = request.args.get('priority')
    assigned = request.args.get('assigned')

    query = Task.query

    # 普通用户只能看自己的任务
    if not current_user.is_admin():
        query = query.filter_by(assigned_to=current_user.id)

    # 应用筛选
    if status:
        query = query.filter_by(status=status)
    if priority:
        query = query.filter_by(priority=priority)
    if assigned and current_user.is_admin():
        query = query.filter_by(assigned_to=assigned)

    # 预加载关联用户，解决N+1问题
    tasks = query.options(db.joinedload(Task.creator), db.joinedload(Task.assignee)) \
        .order_by(Task.created_at.desc()) \
        .all()

    return render_template('tasks.html', tasks=tasks)


# 创建任务
@app.route('/tasks/create', methods=['GET', 'POST'])
@login_required
def create_task():
    form = TaskForm()
    # 获取用户列表供分配
    form.assigned_to.choices = [(0, '未分配')] + [(u.id, u.username) for u in User.query.all()]

    if form.validate_on_submit():
        task = Task(
            title=form.title.data,
            description=form.description.data,
            status=form.status.data,
            priority=form.priority.data,
            created_by=current_user.id,
            assigned_to=form.assigned_to.data if form.assigned_to.data != 0 else None,
            due_date=form.due_date.data
        )
        db.session.add(task)
        db.session.flush()

        # 记录日志
        log = TaskLog(
            task_id=task.id,
            user_id=current_user.id,
            action='create'
        )
        db.session.add(log)
        db.session.commit()

        flash('任务创建成功', 'success')
        return redirect(url_for('tasks'))

    return render_template('task_detail.html', form=form, task=None)


# 任务详情/编辑
@app.route('/tasks/<int:task_id>', methods=['GET', 'POST'])
@login_required
def task_detail(task_id):
    task = Task.query.get_or_404(task_id)

    # 权限检查：只有管理员或被分配者能查看
    if not current_user.is_admin() and task.assigned_to != current_user.id:
        flash('您没有权限查看此任务', 'danger')
        return redirect(url_for('tasks'))

    form = TaskForm(obj=task)
    form.assigned_to.choices = [(0, '未分配')] + [(u.id, u.username) for u in User.query.all()]

    if form.validate_on_submit():
        # 记录变更
        changes = []
        if task.title != form.title.data:
            changes.append(('title', task.title, form.title.data))
        if task.status != form.status.data:
            changes.append(('status', task.status, form.status.data))
        if task.priority != form.priority.data:
            changes.append(('priority', task.priority, form.priority.data))
        if task.assigned_to != form.assigned_to.data:
            old_assignee = User.query.get(task.assigned_to).username if task.assigned_to else '未分配'
            new_assignee = User.query.get(form.assigned_to.data).username if form.assigned_to.data != 0 else '未分配'
            changes.append(('assigned_to', old_assignee, new_assignee))

        # 更新任务
        form.populate_obj(task)
        task.assigned_to = form.assigned_to.data if form.assigned_to.data != 0 else None

        # 记录每个变更
        for field, old, new in changes:
            log = TaskLog(
                task_id=task.id,
                user_id=current_user.id,
                action='update',
                old_value=f'{field}:{old}',
                new_value=f'{field}:{new}'
            )
            db.session.add(log)

        db.session.commit()
        flash('任务更新成功', 'success')
        return redirect(url_for('tasks'))

    # 获取任务日志
    logs = TaskLog.query.filter_by(task_id=task.id) \
        .order_by(TaskLog.created_at.desc()) \
        .all()

    return render_template('task_detail.html', form=form, task=task, logs=logs)


# 更新任务状态（AJAX）
@app.route('/api/tasks/<int:task_id>/status', methods=['POST'])
@login_required
def update_task_status(task_id):
    task = Task.query.get_or_404(task_id)

    # 权限检查
    if not current_user.is_admin() and task.assigned_to != current_user.id:
        return jsonify({'error': '无权限'}), 403

    data = request.get_json()
    new_status = data.get('status')

    if new_status not in ['todo', 'doing', 'done']:
        return jsonify({'error': '无效状态'}), 400

    old_status = task.status
    task.status = new_status

    # 记录日志
    log = TaskLog(
        task_id=task.id,
        user_id=current_user.id,
        action='update',
        old_value=f'status:{old_status}',
        new_value=f'status:{new_status}'
    )
    db.session.add(log)
    db.session.commit()

    return jsonify({'success': True, 'new_status': new_status})


# 删除任务
@app.route('/tasks/<int:task_id>/delete', methods=['POST'])
@login_required
def delete_task(task_id):
    task = Task.query.get_or_404(task_id)

    # 只有管理员能删除
    if not current_user.is_admin():
        flash('只有管理员可以删除任务', 'danger')
        return redirect(url_for('tasks'))

    db.session.delete(task)
    db.session.commit()
    flash('任务已删除', 'success')
    return redirect(url_for('tasks'))


# 定时任务：检查逾期任务
def check_overdue_tasks():
    with app.app_context():
        overdue_tasks = Task.query.filter(
            Task.status != 'done',
            Task.due_date < datetime.utcnow()
        ).all()

        for task in overdue_tasks:
            # 这里可以发送邮件通知
            print(f'任务逾期: {task.title}, 负责人: {task.assignee.username if task.assignee else "未分配"}')
# 添加模板全局函数，让模板中可以调用 now()
@app.context_processor
def utility_processor():
    from datetime import datetime
    return {'now': datetime.now}


# 添加定时任务（每天8点执行）
scheduler.add_job(func=check_overdue_tasks, trigger='cron', hour=8, minute=0)

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)