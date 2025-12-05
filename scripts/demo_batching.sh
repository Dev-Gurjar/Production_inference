#!/bin/bash
# scripts/demo_batching.sh
# Starts server, runs synthetic load, and prints logs for adaptive batching demo

set -e

# Start server in background
uvicorn app.main:app --host 0.0.0.0 --port 8000 --log-level info &
SERVER_PID=$!
sleep 2

echo "Generating synthetic load (latency and throughput lanes)..."
python -c "import asyncio, httpx, os, time;\
BASE='http://localhost:8000';\
TOKEN=os.environ.get('DEMO_TOKEN') or '<PASTE_TOKEN_HERE>';\
async def go():\
    async with httpx.AsyncClient() as c:\
        tasks = []\
        for i in range(16):\
            lane = 'latency' if i % 4 == 0 else 'throughput'\
            tasks.append(c.post(f'{BASE}/predict?lane={lane}', json={'data': {'i': i}}, headers={'Authorization': f'Bearer {TOKEN}'}))\
        results = await asyncio.gather(*tasks, return_exceptions=True)\
        for r in results: print(r.status_code, getattr(r, 'json', lambda: None)())\
asyncio.run(go())"

sleep 2
echo "--- Recent server logs (batch grouping) ---"
ps -p $SERVER_PID && kill $SERVER_PID
