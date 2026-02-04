#!/bin/bash
# Script để chạy migration trong Docker container

set -e

echo "🔄 Waiting for databases to be ready..."
sleep 5

echo "📊 Running database migration..."
python migration/migrate_data.py

echo "✅ Migration completed!"
