#!/bin/bash

# Run database migrations
echo "Running database migrations..."
echo "DATABASE_URL: ${DATABASE_URL}"

# Test database connection first
echo "Testing database connection..."
python -c "
import psycopg2
import os
try:
    db_url = os.environ.get('DATABASE_URL', '')
    print(f'Attempting to connect with URL: {db_url}')
    conn = psycopg2.connect(db_url)
    conn.close()
    print('Database connection successful!')
except Exception as e:
    print(f'Database connection failed: {e}')
"

if alembic upgrade head; then
    echo "Migrations completed successfully"
else
    echo "Migration failed with exit code $?"
    echo "Continuing to start application anyway..."
fi

# Start the application
echo "Starting application..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8080