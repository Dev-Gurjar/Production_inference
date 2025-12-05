import httpx, time, random
BASE="http://localhost:8000"
TOKEN_USER="eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJkZXYiLCJleHAiOjE3NjQ5NjM2MjR9.HEmz8WvI7rwd_PUGmb0m6ih80JkxrRv5xuVrolYKDzk"
TOKEN_ADMIN=""
def send(tenant, text, priority="throughput"):
    headers={"Authorization":f"Bearer {TOKEN_USER}", "X-Tenant-ID": tenant, "X-Priority": priority}
    r = httpx.post(f"{BASE}/predict", json={"text": text}, headers=headers, timeout=10)
    return r.json(), r.headers.get("X-Model-Version")
# mixed load
tests_urgent=["my internet is down", "outage in area", "no service"]
tests_normal=["how do i change plan", "billing question", "what are roaming rates"]
for i in range(100):
    if random.random() < 0.15:
        t=random.choice(tests_urgent); p="lowlatency"
    else:
        t=random.choice(tests_normal); p="throughput"
    tenant = "tenantA" if random.random()<0.6 else "tenantB"
    res, v = send(tenant, t, p)
    print(i, tenant, p, v, res)
    time.sleep(0.02)
