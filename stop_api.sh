#!/bin/bash

# Stop API Server Script

echo "🛑 Stopping API server..."

# Kill the uvicorn process
pkill -f "uvicorn.*api_server"

if [ $? -eq 0 ]; then
    echo "✅ API server stopped successfully"
else
    echo "⚠️  No running API server found"
fi
