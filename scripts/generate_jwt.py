import jwt, time
SECRET="replace_demo_secret"
def make(sub="user", role="user", exp=3600):
    return jwt.encode({"sub": sub, "role": role, "exp": int(time.time())+exp}, SECRET, algorithm="HS256")
print("user:", make("user1","user"))
print("admin:", make("admin1","admin"))
