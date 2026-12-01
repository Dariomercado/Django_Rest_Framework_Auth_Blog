FROM python:3.9

# Instal SSH client
RUN apt-get update && apt-get install -y openssh-client

# Set environment variables
ENV PYTHONUNBUFFERED 1

# Set the working directory
WORKDIR /app

# Copy requirements.txt file
COPY requirements.txt /app/requirements.txt

# Install python dependencies
# pip de la imagen (23.x) falla con TLS detras del proxy de Docker Desktop:
# se actualiza antes de instalar los pins del proyecto.
RUN pip install --no-cache-dir --upgrade pip
RUN pip install --no-cache-dir --retries 5 --timeout 60 -r requirements.txt

# Copy the application to the working directory
COPY . /app

# El arranque de produccion vive en deploy/start.sh (migraciones, estáticos,
# Celery y uvicorn). En desarrollo docker-compose sobreescribe `command`.
CMD ["bash", "deploy/start.sh"]