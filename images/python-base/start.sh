#!/bin/bash

# Устанавливаем пароль для code-server
export PASSWORD="${CODE_PASSWORD:-student123}"

# Запускаем SSH сервер если установлен
if command -v sshd &> /dev/null; then
    sudo service ssh start
fi

# Создаем базовую структуру проекта
if [ ! -f "/home/student/workspace/.project-setup" ]; then
    echo "Setting up workspace..."
    echo "This file indicates workspace is set up" > /home/student/workspace/.project-setup
fi

# Запускаем code-server
echo "Starting code-server..."
echo "Access at: http://localhost:8080"
echo "Password: $PASSWORD"

code-server \
    --auth password \
    --bind-addr 0.0.0.0:8080 \
    --disable-telemetry \
    /home/student/workspace