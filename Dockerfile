# ── Etapa 1: imagen base liviana ────────────────────────────────────────────
FROM python:3.11-slim

# Evita archivos .pyc y activa logs sin buffer
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Directorio de trabajo dentro del contenedor
WORKDIR /app

# Instalar dependencias primero (aprovecha caché de capas)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copiar el resto del código
COPY . .

# Cloud Run inyecta PORT; 8080 es el valor por defecto
EXPOSE 8080

# Gunicorn como servidor WSGI de producción
CMD ["gunicorn", "--bind", "0.0.0.0:8080", "--workers", "2", \
     "--threads", "4", "--timeout", "60", "app:app"]
