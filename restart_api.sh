#!/bin/bash

# Restart API Server Script
# Stops existing server, clears Python cache, and starts fresh

echo "🛑 Stopping existing API server..."
pkill -f "uvicorn.*api_server" 2>/dev/null
sleep 1

echo "🧹 Clearing Python cache..."
find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null
find . -type f -name "*.pyc" -delete 2>/dev/null

echo "🚀 Starting API server..."
nohup uv run uvicorn api_server:app --host 0.0.0.0 --port 8000 --reload > logs/api_server.log 2>&1 &
API_PID=$!

sleep 2

# Check if server started successfully
if ps -p $API_PID > /dev/null; then
    echo ""
    echo "✅ API server started successfully!"
    echo "   PID: $API_PID"
    echo ""
    echo "   - Swagger UI: http://localhost:8000/docs"
    echo "   - API Base:   http://localhost:8000/api/v1/"
    echo "   - Health:     http://localhost:8000/api/v1/health"
    echo ""
    echo "   To view logs:  tail -f logs/api_server.log"
    echo "   To stop:       pkill -f 'uvicorn.*api_server'"
    echo "                  OR kill $API_PID"
    echo ""
else
    echo "❌ Failed to start API server. Check logs/api_server.log"
    exit 1
fi
