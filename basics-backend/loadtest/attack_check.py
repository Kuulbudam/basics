"""Try to break in. Every check must hold. Needs a dev-mode server with demo data."""
import sys
import httpx

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
H = {"X-Requested-With": "basics"}
ok, bad = [], []

def check(name, cond):
    (ok if cond else bad).append(name)

def login(email, pw="basics-demo-1", ip="10.9.9.9"):
    c = httpx.Client(base_url=BASE, headers={**H, "X-Forwarded-For": ip}, timeout=20)
    s = c.post("/api/auth/login", json={"email": email, "password": pw}).json()
    if not s.get("signed_in"):
        c.post("/api/auth/verify", json={"challenge_id": s["challenge_id"], "code": s["dev_code"]})
    return c

victory = login("admin@victory.edu", ip="10.1.1.1")
river = login("admin@riverside.edu", ip="10.1.1.2")
stella = login("stella.adeyemi@victory.edu", ip="10.1.1.3")
rogue = login("tunde@example.com", ip="10.1.1.4")

vb = victory.get("/api/bootstrap").json()
v_note = vb["notes"][0]["id"]; v_course = vb["courses"][0]["id"]
v_test = vb["tests"][0]["id"]; v_sub = vb["submissions"][0]["id"] if vb["submissions"] else None
v_student = [p for p in vb["people"] if p["role"] == "student"][0]["id"]

# --- another school can reach nothing (ids leaked or guessed)
check("other school: read note", river.get(f"/api/notes/{v_note}").status_code == 404)
check("other school: edit note", river.put(f"/api/notes/{v_note}", json={"title": "pwned"}).status_code == 404)
check("other school: delete course", river.delete(f"/api/courses/{v_course}").status_code == 404)
check("other school: disable a student", river.post(f"/api/people/{v_student}/status", json={"status": "Disabled"}).status_code == 404)
check("other school: publish test", river.post(f"/api/tests/{v_test}/status", json={"status": "Closed"}).status_code == 404)
if v_sub:
    check("other school: read submission", river.get(f"/api/submissions/{v_sub}").status_code == 404)
    check("other school: grade submission", river.post(f"/api/submissions/{v_sub}/grade", json={"fraction": 1}).status_code == 404)
check("rogue: read school note", rogue.get(f"/api/notes/{v_note}").status_code == 404)
check("rogue: open school thread", rogue.post(f"/api/notes/{v_note}/thread", json={"concept": "x"}).status_code == 404)
rb = river.get("/api/bootstrap").json()
check("other school's people list is separate", all(p["id"] != v_student for p in rb.get("people", [])))

# --- privilege escalation inside a school
check("student: create person", stella.post("/api/people", json={"name": "x", "email": "x@x.io", "role": "admin"}).status_code == 403)
check("student: edit school", stella.put("/api/school", json={"name": "pwned"}).status_code == 403)
check("student: grade", stella.post(f"/api/submissions/{v_sub}/grade", json={"fraction": 1}).status_code in (403, 404))
check("student: list people", stella.get("/api/people").status_code == 403)
check("student never gets answer keys", "answer_key" not in stella.get("/api/bootstrap").text
      and '"answer":' not in stella.get("/api/tests").text)
check("admin cannot make a rogue/superuser role", victory.post("/api/people", json={"name": "x", "email": "y@x.io", "role": "rogue"}).status_code == 400)

# --- injection and traversal probes
for probe in ["' OR '1'='1", "1; DROP TABLE users;--", "\" OR 1=1 --", "%' --"]:
    r = stella.get(f"/api/notes/{probe}")
    check(f"SQL probe in path: {probe!r}", r.status_code == 404)
    r = stella.post("/api/courses/join", json={"code": probe})
    check(f"SQL probe in body: {probe!r}", r.status_code in (404, 429))
check("users table still there", victory.get("/api/people").status_code == 200)
for path in ["/app/../app/main.py", "/app/%2e%2e/basics-backend/.env", "/app/..%2f..%2fetc/passwd", "/app/../../etc/passwd"]:
    r = httpx.get(BASE + path)
    check(f"traversal {path}", r.status_code in (400, 404) and "root:" not in r.text and "DATABASE_URL" not in r.text)

# --- CSRF and session handling
anon = httpx.Client(base_url=BASE)
anon.cookies.update(stella.cookies)
check("no CSRF header -> refused", anon.post("/api/notifications/read-all").status_code == 403)
check("foreign origin -> refused", anon.post("/api/notifications/read-all", headers={**H, "Origin": "https://evil.example"}).status_code == 403)
check("forged cookie -> 401", httpx.get(BASE + "/api/me", cookies={"basics_session": "A" * 43}).status_code == 401)

# --- brute force: password guessing locks out and rate limits
codes = [httpx.post(BASE + "/api/auth/login", headers={**H, "X-Forwarded-For": "10.7.7.7"},
                    json={"email": "eze@victory.edu", "password": f"guess{i}"}).status_code for i in range(12)]
check("password guessing gets blocked", 429 in codes)
s = httpx.post(BASE + "/api/auth/login", headers={**H, "X-Forwarded-For": "10.7.7.8"},
               json={"email": "okafor@victory.edu", "password": "basics-demo-1"}).json()
vcodes = [httpx.post(BASE + "/api/auth/verify", headers={**H, "X-Forwarded-For": "10.7.7.8"},
                     json={"challenge_id": s["challenge_id"], "code": f"{i:05d}"}).status_code for i in range(7)]
real = httpx.post(BASE + "/api/auth/verify", headers={**H, "X-Forwarded-For": "10.7.7.8"},
                  json={"challenge_id": s["challenge_id"], "code": s["dev_code"]}).status_code
check("code guessing: right code refused after 5 wrong tries", real == 401)

print(f"{len(ok)} checks held")
for b in bad:
    print("FAILED:", b)
sys.exit(1 if bad else 0)
