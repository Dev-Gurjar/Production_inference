# test_post.py
import requests

token = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJkZXYiLCJleHAiOjE3NjQ5Mzk2NjZ9.AfVXwDT86e2cjGM0lBhdPZD1TGiEJ5vgPhgUuNzKVj0"
headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
resp = requests.post("http://localhost:8000/predict", json={"data": {"x": 1}}, headers=headers)
print("Response Status Code:")
print(resp.status_code)
print(resp.text)
