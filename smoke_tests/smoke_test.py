# smoke_tests/smoke_test.py
import httpx, time
BASE="http://localhost:8000"
# run token_gen.py and paste token here or export as env
TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJkZXYiLCJleHAiOjE3NjQ5NDA4OTh9.iV8U04QJjelQXydjE_U2cz4UT78taQaFsNnGJBK1sdE"

def simple():
    with httpx.Client() as c:
        r = c.get(f"{BASE}/health")
        assert r.status_code == 200
        headers = {"Authorization": f"Bearer {TOKEN}"}
        start = time.time()
        r = c.post(f"{BASE}/predict", json={"data": {"x": 1}}, headers=headers, timeout=10)
        dur = time.time()-start
        assert r.status_code == 200
        print("predict:", r.json(), "latency:", dur)

if __name__ == "__main__":
    simple()