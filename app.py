# ============================================================
# ИМПОРТ БИБЛИОТЕК
# ============================================================
import os
import pickle
import re
from datetime import date, datetime
from urllib.parse import urlsplit

from flask import (
    Flask, render_template, request,
    redirect, url_for, flash, session, jsonify
)
from flask_wtf import FlaskForm
from flask_login import (
    LoginManager, UserMixin,
    login_user, logout_user,
    login_required, current_user
)
from werkzeug.security import (
    generate_password_hash, check_password_hash
)
import functools
_orig_generate = generate_password_hash
generate_password_hash = functools.partial(_orig_generate, method='pbkdf2:sha256')
from wtforms import (
    StringField, PasswordField, BooleanField, SubmitField
)
from wtforms.validators import (
    DataRequired, ValidationError, EqualTo
)
from flasgger import Swagger

# ============================================================
# ИНИЦИАЛИЗАЦИЯ ПРИЛОЖЕНИЯ
# ============================================================
app = Flask(__name__)
app.config['SWAGGER'] = {
    'title': 'Lenkoil API',
    'uiversion': 3,
    'version': '1.0',
    'description': 'API для системы управления АЗС "Ленкойл"'
}
swagger = Swagger(app)

app.config['WTF_CSRF_ENABLED'] = False
app.secret_key = 'lab3_secret_key_2026_very_long_string'
DATA_FILE = "data.dat"

# ============================================================
# НАСТРОЙКА FLASK-LOGIN
# ============================================================
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'index'
login_manager.login_message = 'Войдите в личный кабинет!'
login_manager.login_message_category = 'error'


# ============================================================
# МОДЕЛЬ ПОЛЬЗОВАТЕЛЯ
# ============================================================
class User(UserMixin):
    def __init__(self, name, surname, patronymic, login,
                 password_hash, email, phone, role, birth_date=''):
        self.name = name
        self.surname = surname
        self.patronymic = patronymic
        self.login = login
        self.password_hash = password_hash
        self.email = email
        self.phone = phone
        self.role = role
        self.birth_date = birth_date
        self.selected_action = None
        self.id = None

    def get_id(self):
        return str(self.id)


# ============================================================
# КАТАЛОГ ПОЛЬЗОВАТЕЛЕЙ
# ============================================================
class UserCatalog:
    def __init__(self):
        self.items = {}
        self.next_id = 1
        self.fuel = {92: 0, 95: 0, 98: 0, 100: 0}

    def add_user(self, user):
        user.id = self.next_id
        self.items[self.next_id] = user
        self.next_id += 1
        return user.id

    def get_user(self, uid):
        return self.items.get(uid)

    def get_by_login(self, login):
        return next((u for u in self.items.values() if u.login == login), None)

    def delete_user(self, uid):
        if uid in self.items:
            del self.items[uid]
            return True
        return False


catalog = UserCatalog()


# ============================================================
# ЗАГРУЗКА ПОЛЬЗОВАТЕЛЯ ДЛЯ FLASK-LOGIN
# ============================================================
@login_manager.user_loader
def load_user(user_id):
    return catalog.get_user(int(user_id))


# ============================================================
# ДАННЫЕ
# ============================================================
ACTIONS = {
    1: {"title": "Бесплатный кофе в день рождения!", "desc": "И 10% скидка на топливо в этот день."},
    2: {"title": "Бесплатный кофе в первый день месяца!", "desc": "Каждое 1-е число — кофе в подарок."},
    3: {"title": "Полный бак + хот-дог бесплатно", "desc": "Заправь полный бак и получи хот-дог."},
    4: {"title": "Скидка 15% на топливо 29 февраля", "desc": "С 15:00 по 20:00 скидка 15%."},
    5: {"title": "Хот-дог + кофе 0,4 л = 349 ₽", "desc": "Специальная комбо-цена."},
    6: {"title": "Наполни бак на 29 л — получи 1 л в подарок", "desc": "Бонусные литры к каждой заправке."}
}

PRODUCTS = [
    {'id': 1, 'name': 'Моторное масло Lenkoil ultra', 'price': 1299, 'image': 'моторное.png', 'category': 'Масла'},
    {'id': 2, 'name': 'Масло трансмиссионное Lenkoil DCTF', 'price': 1150, 'image': 'трансмиссионное.png',
     'category': 'Масла'},
    {'id': 3, 'name': 'Стеклоомывающая жидкость 4 л', 'price': 299, 'image': 'стеклоомыв.png', 'category': 'Автохимия'},
    {'id': 4, 'name': 'Преобразователь ржавчины 500 мл', 'price': 320, 'image': 'ржавчина.png',
     'category': 'Автохимия'},
    {'id': 5, 'name': 'Хот-дог классический', 'price': 320, 'image': 'хотдог.png', 'category': 'Еда и напитки'},
    {'id': 6, 'name': 'Кофе Американо', 'price': 175, 'image': 'кофе.png', 'category': 'Еда и напитки'},
    {'id': 7, 'name': 'Вода без газа', 'price': 110, 'image': 'вода.png', 'category': 'Еда и напитки'},
]


# ============================================================
# ФУНКЦИИ ВАЛИДАЦИИ
# ============================================================
def validate_cyrillic(form, field):
    if not field.data or not field.data.strip():
        return
    if not re.fullmatch(r'[А-ЯЁа-яё\s\-]+', field.data.strip()):
        raise ValidationError('Только кириллица, пробелы и дефисы')


def validate_latin_email(form, field):
    if not field.data or not field.data.strip():
        return
    pattern = r'^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$'
    if not re.fullmatch(pattern, field.data.strip()):
        raise ValidationError('Email: латиница/цифры, обязательно @ и точка')


def validate_phone(form, field):
    if not field.data or not field.data.strip():
        return
    if not re.fullmatch(r'8\d{10}', field.data.strip()):
        raise ValidationError('Телефон: начинается с 8 и содержит ровно 11 цифр')


def validate_birth_date(form, field):
    if not field.data or not field.data.strip():
        return
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', field.data.strip()):
        raise ValidationError('Дата рождения: формат ГГГГ-ММ-ДД')

    year, month, day = map(int, field.data.strip().split('-'))

    if not (1 <= month <= 12): raise ValidationError('Месяц должен быть от 1 до 12')
    if not (1 <= day <= 31): raise ValidationError('День должен быть от 1 до 31')
    if not (1900 <= year <= date.today().year): raise ValidationError(f'Год должен быть от 1900 до {date.today().year}')

    try:
        bd = datetime.strptime(field.data.strip(), '%Y-%m-%d').date()
    except ValueError:
        raise ValidationError('Некорректная дата (например, 31 февраля не существует)')

    if bd > date.today():
        raise ValidationError('Дата рождения не может быть в будущем')


# ============================================================
# ФОРМЫ
# ============================================================
class LoginForm(FlaskForm):
    login = StringField('Логин', validators=[DataRequired(message='Введите логин')])
    password = PasswordField('Пароль', validators=[DataRequired(message='Введите пароль')])
    remember = BooleanField('Запомнить')
    submit = SubmitField('Войти')


class RegisterForm(FlaskForm):
    surname = StringField('Фамилия', validators=[DataRequired(message='Введите фамилию'), validate_cyrillic])
    name = StringField('Имя', validators=[DataRequired(message='Введите имя'), validate_cyrillic])
    patronymic = StringField('Отчество', validators=[validate_cyrillic])
    login = StringField('Логин', validators=[DataRequired(message='Введите логин')])
    password = PasswordField('Пароль', validators=[DataRequired(message='Введите пароль')])
    confirm_password = PasswordField('Повтор пароля', validators=[DataRequired(message='Повторите пароль'),
                                                                  EqualTo('password', message='Пароли не совпадают')])
    submit = SubmitField('Зарегистрироваться')

    def validate_login(self, field):
        if not field.data or not re.fullmatch(r'[A-Za-z]+', field.data.strip()):
            raise ValidationError('Логин: только латинские буквы')
        if catalog.get_by_login(field.data.strip()):
            raise ValidationError('Этот логин уже занят')

    def validate_password(self, field):
        if not field.data: return
        if len(field.data) <= 8: raise ValidationError('Пароль должен содержать больше 8 символов')
        if not re.fullmatch(r'[A-Za-z0-9]+', field.data): raise ValidationError(
            'Пароль: только латинские буквы и цифры')
        if not re.search(r'\d', field.data): raise ValidationError('Пароль должен содержать минимум 1 цифру')


class ProfileForm(FlaskForm):
    surname = StringField('Фамилия', validators=[DataRequired(message='Введите фамилию'), validate_cyrillic])
    name = StringField('Имя', validators=[DataRequired(message='Введите имя'), validate_cyrillic])
    patronymic = StringField('Отчество', validators=[validate_cyrillic])
    birth_date = StringField('Дата рождения', validators=[validate_birth_date])
    phone = StringField('Телефон', validators=[DataRequired(message='Введите телефон'), validate_phone])
    email = StringField('Почта', validators=[DataRequired(message='Введите почту'), validate_latin_email])
    submit = SubmitField('Сохранить')


class ChangePasswordForm(FlaskForm):
    old_password = PasswordField('Старый пароль', validators=[DataRequired(message='Введите старый пароль')])
    new_password = PasswordField('Новый пароль', validators=[DataRequired(message='Введите новый пароль')])
    confirm_password = PasswordField('Повторите новый', validators=[DataRequired(message='Повторите пароль'),
                                                                    EqualTo('new_password',
                                                                            message='Пароли не совпадают')])
    submit = SubmitField('Сменить пароль')

    def validate_new_password(self, field):
        if not field.data: return
        if len(field.data) <= 8: raise ValidationError('Пароль должен содержать больше 8 символов')
        if not re.fullmatch(r'[A-Za-z0-9]+', field.data): raise ValidationError(
            'Пароль: только латинские буквы и цифры')
        if not re.search(r'\d', field.data): raise ValidationError('Пароль должен содержать минимум 1 цифру')


# ============================================================
# СОХРАНЕНИЕ И ЗАГРУЗКА
# ============================================================
def load_data():
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, 'rb') as f:
                catalog.next_id, catalog.items, catalog.fuel = pickle.load(f)
            for u in catalog.items.values():
                if not hasattr(u, 'selected_action'): u.selected_action = None
                if not hasattr(u, 'birth_date'): u.birth_date = ''
                if not hasattr(u, 'password_hash'):
                    raw = getattr(u, 'password', 'director123')
                    u.password_hash = generate_password_hash(raw)
        except Exception as e:
            print(f'Ошибка загрузки: {e}')


def save_data():
    try:
        with open(DATA_FILE, 'wb') as f:
            pickle.dump((catalog.next_id, catalog.items, catalog.fuel), f)
    except Exception as e:
        print(f'Ошибка сохранения: {e}')


load_data()
if not catalog.items:
    director = User(name='Директор', surname='Главный', patronymic='', login='director',
                    password_hash=generate_password_hash('director123'),
                    email='dir@lenkoil.ru', phone='89001112233', role='директор', birth_date='')
    catalog.add_user(director)
    save_data()


# ============================================================
# МАРШРУТЫ
# ============================================================
@app.route('/', methods=['GET'])
def index():
    return render_template('index.html', login_form=LoginForm(), register_form=RegisterForm())


@app.route('/login', methods=['POST'])
def login():
    form = LoginForm()
    if form.validate_on_submit():
        user = catalog.get_by_login(form.login.data.strip())
        if user and check_password_hash(user.password_hash, form.password.data):
            login_user(user, remember=form.remember.data)
            flash('Добро пожаловать!', 'success')
            next_page = request.args.get('next')
            if not next_page or urlsplit(next_page).netloc != '':
                next_page = url_for('index')
            return redirect(next_page)
        flash('Неверный логин или пароль', 'error')
    return redirect(url_for('index'))


@app.route('/register', methods=['POST'])
def register():
    form = RegisterForm()
    if form.validate_on_submit():
        new_user = User(name=form.name.data.strip(), surname=form.surname.data.strip(),
                        patronymic=form.patronymic.data.strip() if form.patronymic.data else '',
                        login=form.login.data.strip(), password_hash=generate_password_hash(form.password.data),
                        email='', phone='', role='покупатель', birth_date='')
        catalog.add_user(new_user)
        save_data()
        flash('Регистрация успешна! Войдите в аккаунт.', 'success')
    else:
        errors = [e for errs in form.errors.values() for e in errs]
        flash(' | '.join(errors), 'error')
    return redirect(url_for('index'))


@app.route('/logout', methods=['GET'])
@login_required
def logout():
    logout_user()
    session.pop('favorites', None)
    return redirect(url_for('index'))


@app.route('/fuel', methods=['GET'])
def fuel_page():
    return render_template('fuel.html', fuels=catalog.fuel, all_users=catalog.items)


@app.route('/fuel/write-off', methods=['POST'])
@login_required
def write_off_fuel():
    if current_user.role not in ['администратор', 'директор']:
        flash('Недостаточно прав!', 'error')
        return redirect(url_for('fuel_page'))
    fuel_type = int(request.form.get('fuel_type', 0))
    amount = int(request.form.get('amount', 0))
    if fuel_type in catalog.fuel and amount > 0:
        if catalog.fuel[fuel_type] >= amount:
            catalog.fuel[fuel_type] -= amount
            save_data()
            flash(f'Списано {amount} л АИ-{fuel_type}', 'success')
        else:
            flash('Недостаточно топлива', 'error')
    return redirect(url_for('fuel_page'))


@app.route('/fuel/refill', methods=['POST'])
@login_required
def refill_fuel():
    if current_user.role != 'директор':
        flash('Недостаточно прав!', 'error')
        return redirect(url_for('fuel_page'))
    fuel_type = int(request.form.get('fuel_type', 0))
    amount = int(request.form.get('amount', 0))
    if fuel_type in catalog.fuel and amount > 0:
        catalog.fuel[fuel_type] += amount
        save_data()
        flash(f'Добавлено {amount} л АИ-{fuel_type}', 'success')
    return redirect(url_for('fuel_page'))


@app.route('/admin/change-role', methods=['POST'])
@login_required
def change_role():
    if current_user.role != 'директор':
        flash('Недостаточно прав!', 'error')
        return redirect(url_for('fuel_page'))
    user_id = int(request.form.get('user_id', 0))
    new_role = request.form.get('new_role')
    if user_id in catalog.items and new_role in ['покупатель', 'администратор', 'директор']:
        catalog.items[user_id].role = new_role
        save_data()
        flash('Роль изменена', 'success')
    return redirect(url_for('fuel_page'))


@app.route('/admin/delete-user', methods=['POST'])
@login_required
def delete_user():
    if current_user.role != 'директор':
        flash('Недостаточно прав!', 'error')
        return redirect(url_for('fuel_page'))
    user_id = int(request.form.get('user_id', 0))
    if user_id == current_user.id:
        flash('Нельзя удалить самого себя!', 'error')
    elif catalog.delete_user(user_id):
        save_data()
        flash('Пользователь удалён', 'success')
    return redirect(url_for('fuel_page'))


@app.route('/actions', methods=['GET'])
def actions_page():
    return render_template('actions.html', actions=ACTIONS, form=FlaskForm())


@app.route('/actions/select/<int:action_id>', methods=['POST'])
@login_required
def select_action(action_id):
    if getattr(current_user, 'selected_action', None) is not None:
        flash('Вы уже выбрали акцию!', 'error')
        return redirect(url_for('actions_page'))
    if action_id in ACTIONS:
        current_user.selected_action = action_id
        save_data()
        flash('Акция выбрана!', 'success')
    return redirect(url_for('actions_page'))


@app.route('/profile', methods=['GET', 'POST', 'PUT'])
@login_required
def profile_page():
    """
    Управление профилем пользователя
    ---
    tags:
      - Profile
    parameters:
      - name: _method
        in: formData
        type: string
        enum: [POST, PUT]
        description: Метод обновления (PUT для полной замены)
      - name: surname
        in: formData
        type: string
        description: Фамилия
      - name: name
        in: formData
        type: string
        description: Имя
      - name: phone
        in: formData
        type: string
        description: Телефон
      - name: email
        in: formData
        type: string
        description: Email
    responses:
      200:
        description: Данные профиля обновлены
      302:
        description: Редирект на страницу профиля
    """
    form = ProfileForm()
    method = request.form.get('_method', request.method).upper()

    if request.method == 'GET':
        form.surname.data = current_user.surname
        form.name.data = current_user.name
        form.patronymic.data = current_user.patronymic
        form.birth_date.data = current_user.birth_date
        form.phone.data = current_user.phone
        form.email.data = current_user.email

    if request.method == 'POST' and form.validate() and method in ['POST', 'PUT']:
        current_user.surname = form.surname.data.strip()
        current_user.name = form.name.data.strip()
        current_user.patronymic = form.patronymic.data.strip() if form.patronymic.data else ''
        current_user.birth_date = form.birth_date.data.strip() if form.birth_date.data else ''
        current_user.phone = form.phone.data.strip()
        current_user.email = form.email.data.strip()

        save_data()
        print(f"ДАННЫЕ СОХРАНЕНЫ! Метод: {method}")

        if method == 'PUT':
            flash('Данные полностью обновлены!', 'success')
        else:
            flash('Ваши данные сохранены!', 'success')

        return redirect(url_for('profile_page'))

    return render_template('profile.html', profile_form=form, password_form=ChangePasswordForm())


@app.route('/profile/change-password', methods=['POST'])
@login_required
def change_password():
    form = ChangePasswordForm()
    if form.validate_on_submit():
        if not check_password_hash(current_user.password_hash, form.old_password.data):
            flash('Неверный старый пароль!', 'error')
        else:
            current_user.password_hash = generate_password_hash(form.new_password.data)
            save_data()
            flash('Пароль изменён!', 'success')
    else:
        errors = [e for errs in form.errors.values() for e in errs]
        flash(' | '.join(errors), 'error')
    return redirect(url_for('profile_page'))


@app.route('/shop', methods=['GET'])
def shop_page():
    return render_template('shop.html', products=PRODUCTS, favorites=session.get('favorites', []))


@app.route('/shop/favorite/<int:product_id>', methods=['POST', 'DELETE'])
@login_required
def manage_favorite(product_id):
    """
    Управление избранными товарами
    ---
    tags:
      - Shop
    parameters:
      - name: product_id
        in: path
        type: integer
        required: true
        description: ID товара
      - name: _method
        in: formData
        type: string
        enum: [DELETE]
        description: DELETE для удаления из избранного
    responses:
      200:
        description: Товар добавлен/удалён
      302:
        description: Редирект в магазин
    """
    method = request.form.get('_method', request.method).upper()
    favorites = session.get('favorites', [])
    if method == 'DELETE':
        if product_id in favorites: favorites.remove(product_id)
        flash('Товар удалён из избранного', 'success')
    else:
        if product_id in favorites:
            favorites.remove(product_id)
        else:
            favorites.append(product_id)
    session['favorites'] = favorites
    return redirect(url_for('shop_page'))


@app.route('/shop/favorites', methods=['GET'])
@login_required
def favorites_page():
    favorites = session.get('favorites', [])
    return render_template('favorites.html', products=[p for p in PRODUCTS if p['id'] in favorites],
                           favorites=favorites)


@app.errorhandler(404)
def not_found_error(error):
    return render_template('404.html'), 404


# ============================================================
# API МАРШРУТЫ
# ============================================================
@app.route('/api/test-login', methods=['POST'])
def api_test_login():
    """
    Авторизация пользователя
    ---
    tags:
      - Authentication
    parameters:
      - name: login
        in: formData
        type: string
        required: true
        description: Логин пользователя
      - name: password
        in: formData
        type: string
        required: true
        description: Пароль пользователя
    responses:
      200:
        description: Успешная авторизация
        schema:
          type: object
          properties:
            success:
              type: boolean
            message:
              type: string
            user:
              type: object
      401:
        description: Неверные учётные данные
    """
    login = request.form.get('login')
    password = request.form.get('password')

    user = catalog.get_by_login(login)
    if user and check_password_hash(user.password_hash, password):
        login_user(user)
        return jsonify({
            "success": True,
            "message": "Authentication successful + session created",
            "user": {
                "login": user.login,
                "role": user.role,
                "name": user.name
            }
        }), 200
    else:
        return jsonify({
            "success": False,
            "message": "Invalid credentials"
        }), 401


@app.route('/api/fuel', methods=['PUT'])
@login_required
def api_update_fuel():
    """
    Обновление данных о топливе
    ---
    tags:
      - Fuel
    parameters:
      - name: fuel_id
        in: body
        type: integer
        description: Тип топлива (92, 95, 98, 100)
      - name: liters
        in: body
        type: integer
        description: Количество литров
    responses:
      200:
        description: Топливо обновлено
      403:
        description: Недостаточно прав
    """
    if current_user.role != 'директор':
        return jsonify({"error": "Недостаточно прав"}), 403

    data = request.get_json() or request.form
    fuel_type = int(data.get('fuel_id', 0))
    amount = int(data.get('liters', 0))

    if fuel_type in catalog.fuel:
        catalog.fuel[fuel_type] = amount
        save_data()
        return jsonify({
            "success": True,
            "message": f"Топливо АИ-{fuel_type} обновлено: {amount} л",
            "fuel": catalog.fuel
        }), 200

    return jsonify({"error": "Неверный тип топлива"}), 400




# ============================================================
# ДОПОЛНИТЕЛЬНЫЕ API МАРШРУТЫ
# ============================================================

@app.route('/api/login', methods=['POST'])
def api_login():
    """
    Вход в систему через API
    ---
    tags:
      - Authentication
    parameters:
      - name: body
        in: body
        required: true
        schema:
          type: object
          properties:
            login:
              type: string
              example: director
            password:
              type: string
              example: director123
    responses:
      200:
        description: Успешный вход
      401:
        description: Неверные данные
    """
    data = request.get_json(silent=True) or {}
    login_val = data.get('login', '').strip()
    password = data.get('password', '')
    if not login_val or not password:
        return jsonify({'ok': False, 'message': 'Укажите логин и пароль'}), 400
    user = catalog.get_by_login(login_val)
    if user and check_password_hash(user.password_hash, password):
        login_user(user)
        return jsonify({'ok': True, 'message': f'Добро пожаловать, {user.name}!',
                        'user_id': user.id, 'role': user.role})
    return jsonify({'ok': False, 'message': 'Неверный логин или пароль'}), 401


@app.route('/api/logout', methods=['POST'])
def api_logout():
    """
    Выход из системы
    ---
    tags:
      - Authentication
    responses:
      200:
        description: Выход выполнен
    """
    logout_user()
    return jsonify({'ok': True, 'message': 'Выход выполнен'})


@app.route('/api/register', methods=['POST'])
def api_register():
    """
    Регистрация нового пользователя
    ---
    tags:
      - Authentication
    parameters:
      - name: body
        in: body
        required: true
        schema:
          type: object
          properties:
            name:
              type: string
              example: Иван
            surname:
              type: string
              example: Иванов
            login:
              type: string
              example: ivanov
            password:
              type: string
              example: ivanov123A
    responses:
      201:
        description: Пользователь зарегистрирован
      409:
        description: Логин занят
    """
    data = request.get_json(silent=True) or {}
    name = data.get('name', '').strip()
    surname = data.get('surname', '').strip()
    login_val = data.get('login', '').strip()
    password = data.get('password', '')

    if not all([name, surname, login_val, password]):
        return jsonify({'ok': False, 'message': 'Все поля обязательны'}), 400
    if not re.fullmatch(r'[A-Za-z]+', login_val):
        return jsonify({'ok': False, 'message': 'Логин: только латинские буквы'}), 400
    if catalog.get_by_login(login_val):
        return jsonify({'ok': False, 'message': 'Логин уже занят'}), 409
    if len(password) <= 8:
        return jsonify({'ok': False, 'message': 'Пароль должен быть длиннее 8 символов'}), 400
    if not re.search(r'\d', password):
        return jsonify({'ok': False, 'message': 'Пароль должен содержать хотя бы одну цифру'}), 400

    new_user = User(name=name, surname=surname, patronymic=data.get('patronymic', ''),
                    login=login_val, password_hash=generate_password_hash(password),
                    email=data.get('email', ''), phone=data.get('phone', ''),
                    role='покупатель', birth_date=data.get('birth_date', ''))
    uid = catalog.add_user(new_user)
    save_data()
    return jsonify({'ok': True, 'message': 'Пользователь зарегистрирован', 'user_id': uid}), 201


@app.route('/api/profile', methods=['GET'])
@login_required
def api_get_profile():
    """
    Получить профиль текущего пользователя
    ---
    tags:
      - Profile
    responses:
      200:
        description: Данные профиля
      401:
        description: Не авторизован
    """
    u = current_user
    return jsonify({'ok': True, 'user': {
        'id': u.id,
        'login': u.login,
        'name': u.name,
        'surname': u.surname,
        'patronymic': u.patronymic,
        'birth_date': u.birth_date,
        'phone': u.phone,
        'email': u.email,
        'role': u.role,
        'selected_action': u.selected_action,
    }})


@app.route('/api/profile', methods=['PATCH'])
@login_required
def api_update_profile():
    """
    Обновить профиль пользователя
    ---
    tags:
      - Profile
    parameters:
      - name: body
        in: body
        schema:
          type: object
          properties:
            name:
              type: string
            surname:
              type: string
            phone:
              type: string
            email:
              type: string
    responses:
      200:
        description: Профиль обновлён
    """
    data = request.get_json(silent=True) or {}
    errors = []

    for field in ['name', 'surname', 'patronymic']:
        val = data.get(field, '').strip()
        if val:
            if not re.fullmatch(r'[А-ЯЁа-яё\s\-]+', val):
                errors.append(f'{field}: только кириллица')
            else:
                setattr(current_user, field, val)

    if data.get('birth_date'):
        bd = data['birth_date'].strip()
        if re.fullmatch(r'\d{4}-\d{2}-\d{2}', bd):
            current_user.birth_date = bd
        else:
            errors.append('Дата рождения: формат ГГГГ-ММ-ДД')

    if data.get('phone'):
        ph = data['phone'].strip()
        if re.fullmatch(r'8\d{10}', ph):
            current_user.phone = ph
        else:
            errors.append('Телефон: 11 цифр, начинается с 8')

    if data.get('email'):
        em = data['email'].strip()
        if re.fullmatch(r'[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}', em):
            current_user.email = em
        else:
            errors.append('Неверный формат email')

    if errors:
        return jsonify({'ok': False, 'errors': errors}), 400

    save_data()
    return jsonify({'ok': True, 'message': 'Профиль обновлён'})


@app.route('/api/products', methods=['GET'])
def api_products():
    """
    Получить список товаров
    ---
    tags:
      - Shop
    responses:
      200:
        description: Список товаров
    """
    return jsonify({'ok': True, 'products': PRODUCTS})


@app.route('/api/actions', methods=['GET'])
def api_actions():
    """
    Получить список акций
    ---
    tags:
      - Actions
    responses:
      200:
        description: Список акций
    """
    return jsonify({'ok': True, 'actions': [
        {'id': k, 'title': v['title'], 'desc': v['desc']}
        for k, v in ACTIONS.items()
    ]})


@app.route('/api/actions/select/<int:action_id>', methods=['POST'])
@login_required
def api_select_action(action_id):
    """
    Выбрать акцию
    ---
    tags:
      - Actions
    parameters:
      - name: action_id
        in: path
        type: integer
        required: true
    responses:
      200:
        description: Акция выбрана
      400:
        description: Уже есть выбранная акция
    """
    if getattr(current_user, 'selected_action', None) is not None:
        return jsonify({'ok': False, 'message': 'Вы уже выбрали акцию'}), 400
    if action_id not in ACTIONS:
        return jsonify({'ok': False, 'message': 'Акция не найдена'}), 404
    current_user.selected_action = action_id
    save_data()
    return jsonify({'ok': True, 'message': f'Акция "{ACTIONS[action_id]["title"]}" выбрана!'})


@app.route('/api/fuel', methods=['GET'])
def api_get_fuel():
    """
    Получить данные о топливе
    ---
    tags:
      - Fuel
    responses:
      200:
        description: Данные о топливе
    """
    return jsonify({'ok': True, 'fuel': catalog.fuel})


@app.route('/api/users', methods=['GET'])
@login_required
def api_get_users():
    """
    Получить список всех пользователей (только директор)
    ---
    tags:
      - Admin
    responses:
      200:
        description: Список пользователей
      403:
        description: Нет прав
    """
    if current_user.role != 'директор':
        return jsonify({'ok': False, 'message': 'Доступ только для директора'}), 403
    result = []
    for u in catalog.items.values():
        result.append({
            'id': u.id,
            'login': u.login,
            'name': u.name,
            'surname': u.surname,
            'role': u.role,
            'email': u.email,
            'phone': u.phone,
        })
    return jsonify({'ok': True, 'users': result})


@app.route('/api/users/<int:user_id>/role', methods=['PATCH'])
@login_required
def api_change_role(user_id):
    """
    Изменить роль пользователя (только директор)
    ---
    tags:
      - Admin
    parameters:
      - name: user_id
        in: path
        type: integer
        required: true
      - name: body
        in: body
        schema:
          type: object
          properties:
            role:
              type: string
              enum: [покупатель, администратор, директор]
    responses:
      200:
        description: Роль изменена
    """
    if current_user.role != 'директор':
        return jsonify({'ok': False, 'message': 'Доступ только для директора'}), 403
    data = request.get_json(silent=True) or {}
    new_role = data.get('role')
    if new_role not in ['покупатель', 'администратор', 'директор']:
        return jsonify({'ok': False, 'message': 'Допустимые роли: покупатель, администратор, директор'}), 400
    user = catalog.get_user(user_id)
    if not user:
        return jsonify({'ok': False, 'message': 'Пользователь не найден'}), 404
    user.role = new_role
    save_data()
    return jsonify({'ok': True, 'message': f'Роль пользователя {user.login} изменена на {new_role}'})


@app.route('/api/users/<int:user_id>', methods=['DELETE'])
@login_required
def api_delete_user(user_id):
    """
    Удалить пользователя (только директор)
    ---
    tags:
      - Admin
    parameters:
      - name: user_id
        in: path
        type: integer
        required: true
    responses:
      200:
        description: Пользователь удалён
      403:
        description: Нет прав
    """
    if current_user.role != 'директор':
        return jsonify({'ok': False, 'message': 'Доступ только для директора'}), 403
    if user_id == current_user.id:
        return jsonify({'ok': False, 'message': 'Нельзя удалить самого себя'}), 400
    if catalog.delete_user(user_id):
        save_data()
        return jsonify({'ok': True, 'message': f'Пользователь #{user_id} удалён'})
    return jsonify({'ok': False, 'message': 'Пользователь не найден'}), 404

if __name__ == '__main__':
    app.run(debug=True, port=5010)