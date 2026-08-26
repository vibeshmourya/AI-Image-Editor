# Production Deployment Guide

## Docker Compose Deployment

The project includes a production-ready Docker Compose configuration with Gunicorn, Nginx, PostgreSQL, and Redis.

### 1. Configure Environment
Copy `.env.example` to `.env`:
```bash
cp .env.example .env
```

Set production configuration:
```env
DJANGO_SECRET_KEY=your-secure-50-character-random-secret
DJANGO_DEBUG=False
DJANGO_ALLOWED_HOSTS=yourdomain.com
DJANGO_CSRF_TRUSTED_ORIGINS=https://yourdomain.com
POSTGRES_DB=imagestudio
POSTGRES_USER=imagestudio
POSTGRES_PASSWORD=your-strong-db-password
POSTGRES_HOST=db
REDIS_URL=redis://redis:6379/0
CELERY_BROKER_URL=redis://redis:6379/0
CELERY_RESULT_BACKEND=redis://redis:6379/0
DJANGO_SECURE_SSL_REDIRECT=True
DJANGO_SESSION_COOKIE_SECURE=True
DJANGO_CSRF_COOKIE_SECURE=True
```

### 2. Build and Start Services
```bash
docker compose up --build -d
```

### 3. Verify Container Health
```bash
docker compose ps
docker compose logs -f web
```

### 4. Create an Admin User (Superuser)
```bash
docker compose exec web python manage.py createsuperuser
```

---

## Bare-Metal / Virtual Machine Deployment

1. **System Packages**:
   ```bash
   sudo apt update && sudo apt install -y python3-venv python3-pip redis-server postgresql libgl1 libglib2.0-0 nginx
   ```
2. **Setup Virtualenv**:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```
3. **Run Migrations & Collect Static**:
   ```bash
   python manage.py migrate --noinput
   python manage.py collectstatic --noinput
   ```
4. **Start Celery Worker (systemd or supervisor)**:
   ```bash
   celery -A imagestudio worker --loglevel=info
   ```
5. **Start Gunicorn**:
   ```bash
   gunicorn imagestudio.wsgi:application --bind 127.0.0.1:8000 --workers 3
   ```
