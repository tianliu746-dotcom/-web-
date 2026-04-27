from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, TextAreaField, SelectField, DateTimeField
from wtforms.validators import DataRequired, Email, Length, EqualTo, ValidationError
from models import User
from datetime import datetime


class LoginForm(FlaskForm):
    username = StringField('用户名', validators=[DataRequired()])
    password = PasswordField('密码', validators=[DataRequired()])


class RegisterForm(FlaskForm):
    username = StringField('用户名', validators=[DataRequired(), Length(3, 20)])
    email = StringField('邮箱', validators=[DataRequired(), Email()])
    password = PasswordField('密码', validators=[DataRequired(), Length(6, 20)])
    confirm_password = PasswordField('确认密码', validators=[DataRequired(), EqualTo('password')])

    def validate_username(self, username):
        user = User.query.filter_by(username=username.data).first()
        if user:
            raise ValidationError('用户名已存在')

    def validate_email(self, email):
        user = User.query.filter_by(email=email.data).first()
        if user:
            raise ValidationError('邮箱已注册')


class TaskForm(FlaskForm):
    title = StringField('任务标题', validators=[DataRequired(), Length(1, 200)])
    description = TextAreaField('任务描述')
    status = SelectField('状态', choices=[('todo', '待处理'), ('doing', '进行中'), ('done', '已完成')])
    priority = SelectField('优先级', choices=[('high', '高'), ('medium', '中'), ('low', '低')])
    assigned_to = SelectField('分配给', coerce=int, choices=[])
    due_date = DateTimeField('截止日期', format='%Y-%m-%dT%H:%M', validators=[])