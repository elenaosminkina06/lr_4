# -*- coding: utf-8 -*-
"""
Консольное приложение АЗС "Ленкойл".
Работает через REST API WSGI-приложения (app.py).
"""

try:
    import requests as _req
    _HAS_REQUESTS = True
except ImportError:
    _HAS_REQUESTS = False


# ============================================================
# Доменные классы (для локального хранения / .dat файлов)
# ============================================================

class User:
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

    def display(self):
        print(f"  ID: {self.id}")
        print(f"  Логин: {self.login}")
        print(f"  Имя: {self.name} {self.surname} {self.patronymic}")
        print(f"  Телефон: {self.phone}")
        print(f"  Email: {self.email}")
        print(f"  Роль: {self.role}")
        print(f"  Дата рожд.: {self.birth_date or '(не указана)'}")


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

    def get_by_login(self, login):
        return next((u for u in self.items.values() if u.login == login), None)


# ============================================================
# API-клиент
# ============================================================

class ApiClient:
    def __init__(self, base_url="http://127.0.0.1:5010"):
        if not _HAS_REQUESTS:
            raise RuntimeError("Установите requests: pip install requests")
        self.base_url = base_url.rstrip("/")
        self._session = _req.Session()

    def _url(self, path):
        return f"{self.base_url}{path}"

    def _handle(self, r):
        try:
            return r.json()
        except Exception:
            if r.status_code == 401:
                return {"ok": False, "message": "Не авторизован (войдите снова)"}
            if r.status_code == 403:
                return {"ok": False, "message": "Недостаточно прав"}
            return {"ok": False, "message": f"Сервер вернул код {r.status_code}"}

    def _get(self, path):
        try:
            return self._handle(self._session.get(self._url(path), timeout=5))
        except _req.ConnectionError:
            return {"ok": False, "message": "Нет соединения. Запущен ли app.py?"}
        except Exception as e:
            return {"ok": False, "message": str(e)}

    def _post(self, path, json=None):
        try:
            return self._handle(self._session.post(self._url(path), json=json or {}, timeout=5))
        except _req.ConnectionError:
            return {"ok": False, "message": "Нет соединения. Запущен ли app.py?"}
        except Exception as e:
            return {"ok": False, "message": str(e)}

    def _patch(self, path, json=None):
        try:
            return self._handle(self._session.patch(self._url(path), json=json or {}, timeout=5))
        except _req.ConnectionError:
            return {"ok": False, "message": "Нет соединения. Запущен ли app.py?"}
        except Exception as e:
            return {"ok": False, "message": str(e)}

    def _delete(self, path):
        try:
            return self._handle(self._session.delete(self._url(path), timeout=5))
        except _req.ConnectionError:
            return {"ok": False, "message": "Нет соединения. Запущен ли app.py?"}
        except Exception as e:
            return {"ok": False, "message": str(e)}

    def _put(self, path, json=None):
        try:
            return self._handle(self._session.put(self._url(path), json=json or {}, timeout=5))
        except _req.ConnectionError:
            return {"ok": False, "message": "Нет соединения. Запущен ли app.py?"}
        except Exception as e:
            return {"ok": False, "message": str(e)}

    # Auth
    def login(self, login, password):
        return self._post("/api/login", {"login": login, "password": password})

    def logout(self):
        return self._post("/api/logout")

    def register(self, **kwargs):
        return self._post("/api/register", kwargs)

    # Profile
    def get_profile(self):
        return self._get("/api/profile")

    def update_profile(self, **kwargs):
        return self._patch("/api/profile", kwargs)

    # Products
    def get_products(self):
        return self._get("/api/products")

    # Actions
    def get_actions(self):
        return self._get("/api/actions")

    def select_action(self, action_id):
        return self._post(f"/api/actions/select/{action_id}")

    # Fuel
    def get_fuel(self):
        return self._get("/api/fuel")

    def update_fuel(self, fuel_id, liters):
        return self._put("/api/fuel", {"fuel_id": fuel_id, "liters": liters})

    # Admin
    def get_users(self):
        return self._get("/api/users")

    def change_role(self, user_id, role):
        return self._patch(f"/api/users/{user_id}/role", {"role": role})

    def delete_user(self, user_id):
        return self._delete(f"/api/users/{user_id}")


# ============================================================
# Основной класс
# ============================================================

class App:
    def __init__(self, api_url="http://127.0.0.1:5010"):
        if not _HAS_REQUESTS:
            print("⚠️  Установите requests: pip install requests")
            raise SystemExit(1)
        self.api = ApiClient(api_url)
        self.current_user = None  # dict из /api/profile

    def _role(self):
        return self.current_user.get("role", "") if self.current_user else ""

    def _is_director(self):
        return self._role() == "директор"

    def _is_admin_or_director(self):
        return self._role() in ("директор", "администратор")

    # ----------------------------------------------------------
    # Авторизация
    # ----------------------------------------------------------

    def do_login(self):
        print("\n=== ВХОД ===")
        login = input("Логин: ").strip()
        password = input("Пароль: ")
        resp = self.api.login(login, password)
        if resp.get("ok"):
            pr = self.api.get_profile()
            if pr.get("ok"):
                self.current_user = pr["user"]
            print(f"✅ Добро пожаловать, {self.current_user.get('name')}! (роль: {self._role()})")
            return True
        print(f"❌ {resp.get('message')}")
        return False

    def do_logout(self):
        self.api.logout()
        self.current_user = None
        print("Вы вышли из аккаунта")

    def do_register(self):
        print("\n=== РЕГИСТРАЦИЯ ===")
        print("Логин: только латинские буквы")
        print("Пароль: латиница + цифры, больше 8 символов, минимум 1 цифра")
        name     = input("Имя (кириллица): ").strip()
        surname  = input("Фамилия (кириллица): ").strip()
        login    = input("Логин: ").strip()
        password = input("Пароль: ")
        resp = self.api.register(name=name, surname=surname, login=login, password=password)
        if resp.get("ok"):
            print(f"✅ Зарегистрирован! ID: {resp['user_id']}")
        else:
            print(f"❌ {resp.get('message')}")

    # ----------------------------------------------------------
    # Профиль
    # ----------------------------------------------------------

    def show_profile(self):
        resp = self.api.get_profile()
        if not resp.get("ok"):
            print(f"❌ {resp.get('message')}")
            return
        u = resp["user"]
        print(f"\n=== МОЙ ПРОФИЛЬ ===")
        print(f"  Логин:        {u.get('login')}")
        print(f"  Имя:          {u.get('name')} {u.get('surname')} {u.get('patronymic') or ''}")
        print(f"  Дата рожд.:   {u.get('birth_date') or '(не указана)'}")
        print(f"  Телефон:      {u.get('phone') or '(не указан)'}")
        print(f"  Email:        {u.get('email') or '(не указан)'}")
        print(f"  Роль:         {u.get('role')}")
        action = u.get('selected_action')
        print(f"  Акция:        {'#' + str(action) if action else '(не выбрана)'}")

    def edit_profile(self):
        print("\n=== РЕДАКТИРОВАНИЕ ПРОФИЛЯ ===")
        print("(оставьте поле пустым, чтобы не менять)")
        fields = {}
        for key, label in [
            ("name",       "Имя (кириллица)"),
            ("surname",    "Фамилия (кириллица)"),
            ("patronymic", "Отчество (кириллица)"),
            ("birth_date", "Дата рождения (ГГГГ-ММ-ДД)"),
            ("phone",      "Телефон (8ХXXXXXXXXXX)"),
            ("email",      "Email"),
        ]:
            val = input(f"  {label}: ").strip()
            if val:
                fields[key] = val
        if not fields:
            print("Нет изменений")
            return
        resp = self.api.update_profile(**fields)
        if resp.get("ok"):
            print("✅ Профиль обновлён!")
            pr = self.api.get_profile()
            if pr.get("ok"):
                self.current_user = pr["user"]
        else:
            for e in (resp.get("errors") or [resp.get("message")]):
                print(f"  ❌ {e}")

    # ----------------------------------------------------------
    # Товары
    # ----------------------------------------------------------

    def show_products(self):
        resp = self.api.get_products()
        if not resp.get("ok"):
            print(f"❌ {resp.get('message')}")
            return
        print("\n=== МАГАЗИН ===")
        by_cat = {}
        for p in resp["products"]:
            by_cat.setdefault(p["category"], []).append(p)
        for cat, items in by_cat.items():
            print(f"\n  [{cat}]")
            for p in items:
                print(f"    {p['id']}. {p['name']} — {p['price']} ₽")

    # ----------------------------------------------------------
    # Акции
    # ----------------------------------------------------------

    def show_actions(self):
        resp = self.api.get_actions()
        if not resp.get("ok"):
            print(f"❌ {resp.get('message')}")
            return
        print("\n=== АКЦИИ ===")
        for a in resp["actions"]:
            print(f"\n  {a['id']}. {a['title']}")
            print(f"     {a['desc']}")
        current = self.current_user.get("selected_action") if self.current_user else None
        if current:
            print(f"\n  Ваша акция: #{current}")

    def select_action(self):
        self.show_actions()
        if self.current_user and self.current_user.get("selected_action"):
            print("Вы уже выбрали акцию")
            return
        try:
            action_id = int(input("\nНомер акции для выбора (0 — отмена): "))
        except ValueError:
            return
        if action_id == 0:
            return
        resp = self.api.select_action(action_id)
        if resp.get("ok"):
            print(f"✅ {resp['message']}")
            pr = self.api.get_profile()
            if pr.get("ok"):
                self.current_user = pr["user"]
        else:
            print(f"❌ {resp.get('message')}")

    # ----------------------------------------------------------
    # Топливо
    # ----------------------------------------------------------

    def show_fuel(self):
        resp = self.api.get_fuel()
        if not resp.get("ok"):
            print(f"❌ {resp.get('message')}")
            return
        print("\n=== ТОПЛИВО ===")
        for grade, liters in resp["fuel"].items():
            print(f"  АИ-{grade}: {liters} л")

    def update_fuel(self):
        self.show_fuel()
        print("\nУстановить количество литров:")
        try:
            grade = int(input("  Марка (92/95/98/100): "))
            liters = int(input("  Количество литров: "))
        except ValueError:
            print("Введите число")
            return
        resp = self.api.update_fuel(grade, liters)
        if resp.get("ok"):
            print(f"✅ {resp['message']}")
            self.show_fuel()
        else:
            print(f"❌ {resp.get('message')}")

    # ----------------------------------------------------------
    # Администрирование
    # ----------------------------------------------------------

    def admin_users(self):
        resp = self.api.get_users()
        if not resp.get("ok"):
            print(f"❌ {resp.get('message')}")
            return
        print(f"\n=== ВСЕ ПОЛЬЗОВАТЕЛИ ({len(resp['users'])}) ===")
        for u in resp["users"]:
            print(f"  [{u['id']}] {u['login']} | {u['name']} {u['surname']} | {u['role']} | {u['email'] or '—'}")

    def admin_change_role(self):
        self.admin_users()
        try:
            uid = int(input("\nID пользователя (0 — выход): "))
        except ValueError:
            return
        if uid == 0:
            return
        print("Роли: покупатель / администратор / директор")
        new_role = input("Новая роль: ").strip()
        resp = self.api.change_role(uid, new_role)
        if resp.get("ok"):
            print(f"✅ {resp['message']}")
        else:
            print(f"❌ {resp.get('message')}")

    def admin_delete_user(self):
        self.admin_users()
        try:
            uid = int(input("\nID для удаления (0 — выход): "))
        except ValueError:
            return
        if uid == 0:
            return
        if input(f"Удалить #{uid}? (да/нет): ").strip().lower() != "да":
            print("Отменено")
            return
        resp = self.api.delete_user(uid)
        if resp.get("ok"):
            print(f"✅ {resp['message']}")
        else:
            print(f"❌ {resp.get('message')}")

    # ----------------------------------------------------------
    # Главное меню
    # ----------------------------------------------------------

    def main_menu(self):
        print("\n" + "=" * 52)
        print("   АЗС ЛЕНКОЙЛ  —  консольный клиент")
        print("   Источник данных: API на http://127.0.0.1:5010")
        print("=" * 52)

        while True:
            if self.current_user:
                name = self.current_user.get("name", "")
                role = self._role()
                print(f"\n[ {name} | {role} ] Выберите действие:")
                print("  1. Мой профиль")
                print("  2. Редактировать профиль")
                print("  3. Акции")
                print("  4. Выбрать акцию")
                print("  5. Магазин (товары)")
                print("  6. Топливо")
                if self._is_admin_or_director():
                    print("  ── Администрирование ──────────")
                    print("  7. Обновить топливо")
                if self._is_director():
                    print("  8.  Все пользователи")
                    print("  9.  Изменить роль пользователя")
                    print("  10. Удалить пользователя")
                print("  0. Выйти из аккаунта")

                try:
                    choice = int(input("→ "))
                except ValueError:
                    print("Введите число")
                    continue

                actions = {
                    0:  self.do_logout,
                    1:  self.show_profile,
                    2:  self.edit_profile,
                    3:  self.show_actions,
                    4:  self.select_action,
                    5:  self.show_products,
                    6:  self.show_fuel,
                    7:  self.update_fuel,
                    8:  self.admin_users,
                    9:  self.admin_change_role,
                    10: self.admin_delete_user,
                }
                if choice in actions:
                    actions[choice]()
                else:
                    print("Нет такого пункта")

            else:
                print("\n[ Главное меню ]")
                print("  1. Войти")
                print("  2. Зарегистрироваться")
                print("  0. Выход")

                try:
                    choice = int(input("→ "))
                except ValueError:
                    print("Введите число")
                    continue
                except KeyboardInterrupt:
                    print("\nПрограмма завершена")
                    break

                if choice == 0:
                    print("До свидания!")
                    break
                elif choice == 1:
                    self.do_login()
                elif choice == 2:
                    self.do_register()
                else:
                    print("Нет такого пункта")


def main():
    app = App()
    app.main_menu()


if __name__ == "__main__":
    main()
