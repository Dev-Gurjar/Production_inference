# concurrent_test.py
import asyncio, httpx, time, os
BASE="http://localhost:8000"
TOKEN = os.environ.get("JWT_SECRET") or ""

async def do_one(client, i):
    headers = {"Authorization": f"Bearer {TOKEN}"}
    start = time.time()
    r = await client.post("/predict", json={"data": {"i": i}}, headers=headers, timeout=20)
    return i, r.status_code, r.json(), time.time()-start

async def main(n=192, concurrency=92):
    async with httpx.AsyncClient(base_url=BASE, timeout=30) as client:
        tasks = [do_one(client, i) for i in range(n)]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        for r in results:
            print(r)

if __name__ == "__main__":
    asyncio.run(main())
