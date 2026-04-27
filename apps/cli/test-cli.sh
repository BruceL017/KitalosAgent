#!/usr/bin/env bash
set -e

echo "=== CLI Smoke Test ==="

cd "$(dirname "$0")"
npm run build >/dev/null 2>&1

CLI="node dist/index.js"

echo "1. agent --version"
$CLI --version

echo "2. agent skill list"
$CLI skill list || true

echo "3. agent memory list"
$CLI memory list || true

echo "4. agent approvals list"
$CLI approvals list || true

echo "5. agent task status 1"
$CLI task status 1 || true

echo "=== CLI Smoke Test Complete ==="
