from assignments.api import router as assignments_router
from fastapi import FastAPI, Request, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
import sys
import os
from pathlib import Path


# Получаем абсолютный путь к текущей папке web
BASE_DIR = Path(__file__).parent

# Добавляем путь к manager для импорта
manager_path = BASE_DIR.parent / "manager"
sys.path.insert(0, str(manager_path))

# Импортируем модуль аутентификации
try:
    from auth import get_user, create_student, load_users
except ImportError:
    print("⚠  Модуль auth.py не найден. Создайте файл auth.py")
    # Заглушка для тестирования
    def get_user(username):
        users = {
            "admin": {"password": "admin123", "role": "admin"},
            "teacher": {"password": "teacher123", "role": "teacher"},
            "student001": {"password": "student123", "role": "student"},
            "student002": {"password": "student123", "role": "student"},
            "student003": {"password": "student123", "role": "student"},
        }
        return users.get(username)
    
    def create_student(username, password="student123"):
        return {"password": password, "role": "student"}
    
    def load_users():
        return {}

try:
    from docker_manager import DockerManager
    from config import config
except ImportError as e:
    print(f"Import error: {e}")
    print(f"Manager path: {manager_path}")
    print(f"Current dir: {os.getcwd()}")
    # Создаем заглушки для тестирования
    class DockerManager:
        def list_environments(self): return []
        def create_environment(self, student_id, course): 
            return {"web_url": "http://localhost:10000", "password": "test123", "student_id": student_id}
        def stop_environment(self, student_id): return True
        def remove_environment(self, student_id): return True
        def get_environment_info(self, student_id): 
            return {"status": "running", "host_port": "10000", "password": "test123"}

app = FastAPI(
    title="Dev Environment Manager",
    description="Веб-интерфейс управления средами разработки",
    version="1.0.0"
)
# Подключаем роутер заданий
app.include_router(assignments_router, prefix="/assignments", tags=["assignments"])
print("✅ Роутер системы заданий подключен")
# Настройка путей к шаблонам и статическим файлам
templates_dir = BASE_DIR / "templates"
static_dir = BASE_DIR / "static"

print(f"🔧 Конфигурация путей:")
print(f"   Base directory: {BASE_DIR}")
print(f"   Templates: {templates_dir}")
print(f"   Static files: {static_dir}")
print(f"   Templates exists: {templates_dir.exists()}")
print(f"   Static exists: {static_dir.exists()}")

# Создаем папки если их нет
templates_dir.mkdir(exist_ok=True)
static_dir.mkdir(exist_ok=True)

# Настраиваем шаблоны и статические файлы
templates = Jinja2Templates(directory=str(templates_dir))

# Монтируем статические файлы
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")
else:
    print("⚠  Папка static не найдена!")

# Инициализация менеджера Docker
try:
    docker_manager = DockerManager()
    print("✅ Docker менеджер инициализирован")
except Exception as e:
    print(f"⚠  Ошибка инициализации Docker менеджера: {e}")
    docker_manager = None

# Загружаем пользователей
users = load_users()
print(f"✅ Загружено {len(users)} пользователей")

# Текущие сессии (в памяти)
sessions = {}

@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    """Главная страница"""
    return templates.TemplateResponse("index.html", {"request": request})

@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    """Страница входа"""
    return templates.TemplateResponse("login.html", {"request": request})

@app.post("/login")
async def login(request: Request, username: str = Form(...), password: str = Form(...)):
    """Аутентификация пользователя"""
    # Получаем пользователя из базы
    user = get_user(username)
    
    # Если пользователь не найден и имя начинается с "student", создаем нового
    if not user and username.startswith("student"):
        user = create_student(username)
    
    # Проверяем пароль
    if user and user["password"] == password:
        # Генерируем токен сессии
        import secrets
        token = secrets.token_hex(16)
        sessions[token] = {
            "username": username,
            "role": user["role"]
        }
        
        # Создаем ответ с куки
        response = RedirectResponse(url="/", status_code=302)
        
        # Редирект в зависимости от роли
        if user["role"] == "admin":
            response = RedirectResponse(url="/admin", status_code=302)
        elif user["role"] == "teacher":
            response = RedirectResponse(url="/teacher", status_code=302)
        else:
            response = RedirectResponse(url=f"/student/{username}", status_code=302)
        
        response.set_cookie(key="session_token", value=token, httponly=True)
        return response
    
    # Неверные учетные данные
    return templates.TemplateResponse("login.html", {
        "request": request,
        "error": "Неверные имя пользователя или пароль"
    })

def check_auth(request: Request, allowed_roles=None):
    """Проверка авторизации пользователя"""
    if allowed_roles is None:
        allowed_roles = ["admin", "teacher", "student"]
    
    token = request.cookies.get("session_token")
    if not token or token not in sessions:
        return None
    
    user_role = sessions[token]["role"]
    if user_role not in allowed_roles:
        return None
    
    return sessions[token]

@app.get("/admin", response_class=HTMLResponse)
async def admin_dashboard(request: Request):
    """Панель администратора"""
    user = check_auth(request, ["admin"])
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    
    # Получаем список всех сред
    environments = []
    if docker_manager:
        try:
            environments = docker_manager.list_environments()
        except Exception as e:
            print(f"Ошибка получения списка сред: {e}")
    
    # Получаем всех пользователей-студентов
    all_users = load_users()
    student_users = [u for u in all_users if all_users[u]["role"] == "student"]
    
    return templates.TemplateResponse(
        "admin.html", 
        {
            "request": request,
            "environments": environments,
            "username": user["username"],
            "role": user["role"],
            "student_users": student_users
        }
    )

@app.get("/teacher", response_class=HTMLResponse)
async def teacher_dashboard(request: Request):
    """Панель преподавателя"""
    user = check_auth(request, ["admin", "teacher"])
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    
    # Получаем список всех сред
    environments = []
    if docker_manager:
        try:
            environments = docker_manager.list_environments()
        except Exception as e:
            print(f"Ошибка получения списка сред: {e}")
    
    # Получаем всех пользователей-студентов
    all_users = load_users()
    student_users = [u for u in all_users if all_users[u]["role"] == "student"]
    
    return templates.TemplateResponse(
        "teacher.html", 
        {
            "request": request,
            "environments": environments,
            "username": user["username"],
            "role": user["role"],
            "student_users": student_users  # Важно передать список студентов!
        }
    )
@app.get("/student/{student_id}", response_class=HTMLResponse)
async def student_dashboard(request: Request, student_id: str):
    """Панель студента"""
    user = check_auth(request, ["admin", "teacher", "student"])
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    
    # Студент может видеть только свою среду
    if user["role"] == "student" and user["username"] != student_id:
        raise HTTPException(status_code=403, detail="Доступ запрещен")
    
    # Получаем информацию о среде
    env_info = None
    if docker_manager:
        try:
            env_info = docker_manager.get_environment_info(student_id)
            print(f"DEBUG env_info для {student_id}: {env_info}")  # ДОБАВЬТЕ ЭТУ СТРОКУ
        except Exception as e:
            print(f"Ошибка получения информации о среде: {e}")
    
    # Инициализируем переменные
    env_status = "not_created"
    web_url = None
    password = None
    password_hint = "неизвестен"
    container_id = None
    
    if env_info:
        env_status = env_info.get("status", "unknown")
        host_port = env_info.get("host_port", "N/A")
        web_url = f"http://localhost:{host_port}" if host_port != "N/A" else None
        password = env_info.get("password", "")  # ВОТ ЗДЕСЬ БЕРЕМ ПАРОЛЬ
        
        print(f"DEBUG password для {student_id}: '{password}'")  # ДОБАВЬТЕ ЭТУ СТРОКУ
        
        if password and password != "неизвестен":
            password_hint = password
        else:
            password_hint = "неизвестен"
        
        container_id = env_info.get("container_id", "N/A")
    
    return templates.TemplateResponse(
        "student.html", 
        {
            "request": request,
            "student_id": student_id,
            "env_status": env_status,
            "web_url": web_url,
            "password": password,  # ПЕРЕДАЕМ ПАРОЛЬ В ШАБЛОН
            "password_hint": password_hint,
            "container_id": container_id,
            "username": user["username"],
            "role": user["role"]
        }
    )
@app.post("/api/environments/create")
async def create_environment_api(
    request: Request,
    student_id: str = Form(...),
    course: str = Form("python")
):
    """API для создания среды"""
    user = check_auth(request, ["admin", "teacher"])
    if not user:
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    
    if not docker_manager:
        return {
            "success": False,
            "message": "Docker менеджер не инициализирован"
        }
    
    try:
        result = docker_manager.create_environment(student_id, course)
        
        # Автоматически создаем пользователя если его нет
        if not get_user(student_id):
            create_student(student_id)
        
        return {
            "success": True,
            "message": "Среда успешно создана",
            "data": {
                "web_url": result.get("web_url", "N/A"),
                "student_id": result.get("student_id", student_id),
                "password": result.get("password", "неизвестен")
            }
        }
    except Exception as e:
        return {
            "success": False,
            "message": f"Ошибка создания среды: {str(e)}"
        }

@app.post("/api/environments/{student_id}/stop")
async def stop_environment_api(request: Request, student_id: str):
    """API для остановки среды"""
    user = check_auth(request)
    if not user:
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    
    # Проверка прав
    if user["role"] not in ["admin", "teacher"]:
        # Студент может останавливать только свою среду
        if user["role"] == "student" and user["username"] != student_id:
            raise HTTPException(status_code=403, detail="Недостаточно прав")
    
    if not docker_manager:
        return {
            "success": False,
            "message": "Docker менеджер не инициализирован"
        }
    
    success = docker_manager.stop_environment(student_id)
    return {
        "success": success,
        "message": "Среда остановлена" if success else "Не удалось остановить среду"
    }

@app.post("/api/environments/{student_id}/remove")
async def remove_environment_api(request: Request, student_id: str):
    """API для удаления среды"""
    user = check_auth(request, ["admin", "teacher"])
    if not user:
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    
    if not docker_manager:
        return {
            "success": False,
            "message": "Docker менеджер не инициализирован"
        }
    
    success = docker_manager.remove_environment(student_id)
    return {
        "success": success,
        "message": "Среда удалена" if success else "Не удалось удалить среду"
    }

@app.get("/api/environments")
async def list_environments_api(request: Request):
    """API для получения списка сред"""
    user = check_auth(request, ["admin", "teacher"])
    if not user:
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    
    environments = []
    if docker_manager:
        try:
            environments = docker_manager.list_environments()
        except Exception as e:
            print(f"Ошибка получения списка сред: {e}")
    
    return {
        "success": True,
        "data": environments
    }

@app.get("/api/environment/{student_id}")
async def get_environment_api(request: Request, student_id: str):
    """API для получения информации о среде"""
    user = check_auth(request)
    if not user:
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    
    # Студент может получать информацию только о своей среде
    if user["role"] == "student" and user["username"] != student_id:
        raise HTTPException(status_code=403, detail="Недостаточно прав")
    
    env_info = None
    if docker_manager:
        try:
            env_info = docker_manager.get_environment_info(student_id)
        except Exception as e:
            print(f"Ошибка получения информации о среде: {e}")
    
    if not env_info:
        return {
            "success": False,
            "message": "Среда не найдена"
        }
    
    return {
        "success": True,
        "data": env_info
    }

@app.get("/api/users/students")
async def get_students_api(request: Request):
    """API для получения списка студентов"""
    user = check_auth(request, ["admin", "teacher"])
    if not user:
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    
    all_users = load_users()
    student_users = [u for u in all_users if all_users[u]["role"] == "student"]
    
    return {
        "success": True,
        "data": student_users
    }

@app.get("/logout")
async def logout():
    """Выход из системы"""
    response = RedirectResponse(url="/", status_code=302)
    response.delete_cookie("session_token")
    return response

@app.get("/health")
async def health_check():
    """Проверка здоровья приложения"""
    return {
        "status": "healthy",
        "service": "dev-env-manager-web",
        "docker_available": docker_manager is not None
    }

if __name__ == "__main__":
    import uvicorn
    
    print("\n" + "="*50)
    print("🚀 Запуск Dev Environment Manager Web")
    print("="*50)
    print(f"📁 Рабочая директория: {BASE_DIR}")
    print(f"🌐 Доступно по адресу: http://localhost:8000")
    print(f"👤 Тестовые пользователи:")
    print(f"   - admin / admin123 (администратор)")
    print(f"   - teacher / teacher123 (преподаватель)")
    print(f"   - studentXXX / student123 (любой студент)")
    print("="*50 + "\n")
    
    uvicorn.run(app, host="0.0.0.0", port=8000)