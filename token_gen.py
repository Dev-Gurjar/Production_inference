# token_gen.py
import jwt, time
SECRET = "doingforjob"  # must match app/config.py settings.JWT_SECRET
payload = {"sub": "dev", "exp": int(time.time()) + 6000}
token = jwt.encode(payload, SECRET, algorithm="HS256")
print(token)
