#!/bin/bash
# Quick test script for OpenWB E2E tests
# This script runs the tests locally without Docker

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "OpenWB E2E Test Runner"
echo "====================="

# Check if Docker is available
if ! command -v docker &> /dev/null; then
    echo "Docker not found. Running local tests only."
    echo ""
    echo "To run with Docker:"
    echo "  docker compose up --build test-runner"
    echo ""
    echo "Running local tests..."
    python -m pytest test_ha_integration.py -v
    exit $?
fi

# Check if docker-compose is available
if ! docker compose version &> /dev/null; then
    echo "docker compose not found. Please install Docker Compose."
    exit 1
fi

echo "Starting services..."
docker compose up -d mosquitto homeassistant

echo "Waiting for services to be ready..."
sleep 10

echo "Running tests..."
docker compose up --build --abort-on-container-exit test-runner

EXIT_CODE=$?

echo ""
echo "Cleaning up..."
docker compose down

exit $EXIT_CODE
