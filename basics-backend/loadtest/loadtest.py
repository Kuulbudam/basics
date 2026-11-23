"""Load test: many students using Basics at the same time.

    python loadtest/loadtest.py --users 300 --minutes 3 --base http://127.0.0.1:8000

Each virtual student signs in (with its own IP address, like real users),
loads the app, then for the rest of the run behaves like a student in class:
polls for updates, opens lessons and concepts, works through phases, answers
mastery questions and reads notifications. Needs a server in developer mode
(the sign-in code is returned on screen) with load{N}@victory.edu accounts."""

import argparse
import asyncio
import random
import statistics
import time
from collections import defaultdict

import httpx

H = {"X-Requested-With": "basics"}
stats = defaultdict(list)
errors = defaultdict(int)


async def call(client, method, path, name, **kw):
    started = time.perf_counter()
    try:
        r = await client.request(method, path, **kw)
    except Exception as exc:
        errors[f"{name}: {type(exc).__name__}"] += 1
        return None
    stats[name].append((time.perf_counter() - started) * 1000)
    if r.status_code >= 400:
        errors[f"{name}: HTTP {r.status_code}"] += 1
    return r


async def student(n: int, base: str, until: float, password: str):
    ip = f"10.{n // 250}.{n % 250}.{random.randint(1, 250)}"
    headers = {**H, "X-Forwarded-For": ip}
    async with httpx.AsyncClient(base_url=base, headers=headers, timeout=60) as c:
        await asyncio.sleep(random.uniform(0, 20))          # people arrive over ~20 s
        r = await call(c, "POST", "/api/auth/login", "login", json={"email": f"load{n}@victory.edu", "password": password})
        if r is None or r.status_code != 200:
            return
        step = r.json()
        if not step.get("signed_in"):
            r = await call(c, "POST", "/api/auth/verify", "verify",
                           json={"challenge_id": step["challenge_id"], "code": step["dev_code"]})
            if r is None or r.status_code != 200:
                return

        boot = await call(c, "GET", "/api/bootstrap", "bootstrap")
        if boot is None or boot.status_code != 200:
            return
        data = boot.json()
        notes = [x for x in data.get("notes", []) if x.get("basics_status") == "ready"]

        while time.time() < until:
            action = random.random()
            if action < 0.45:
                await call(c, "GET", "/api/status", "status (poll)")
            elif action < 0.60 and notes:
                note = random.choice(notes)
                detail = await call(c, "GET", f"/api/notes/{note['id']}", "open lesson")
                if detail is not None and detail.status_code == 200:
                    concepts = detail.json().get("concepts") or []
                    if concepts:
                        concept = random.choice(concepts)
                        t = await call(c, "POST", f"/api/notes/{note['id']}/thread", "open concept (AI)",
                                       json={"concept": concept["name"], "trail": []})
                        if t is not None and t.status_code == 200:
                            unit = t.json()["unit"]["unit_id"]
                            for phase in (1, 2, 3):
                                await call(c, "POST", f"/api/basics/units/{unit}/phase", "complete phase",
                                           json={"phase": phase})
                            if random.random() < 0.3:
                                await call(c, "POST", f"/api/basics/units/{unit}/mastery", "mastery answer (AI)",
                                           json={"answer": "The concept describes how the quantity changes with "
                                                           "time; removing it breaks the system because..."})
            elif action < 0.75:
                await call(c, "GET", "/api/basics", "list basics")
            elif action < 0.85:
                await call(c, "GET", "/api/notifications", "notifications")
            elif action < 0.95:
                await call(c, "GET", "/api/tests", "list tests")
            else:
                await call(c, "GET", "/api/bootstrap", "bootstrap")
            await asyncio.sleep(random.uniform(1.5, 4.5))    # a person reading


def pct(values, p):
    values = sorted(values)
    return values[min(len(values) - 1, int(len(values) * p))]


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--users", type=int, default=300)
    ap.add_argument("--minutes", type=float, default=3)
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--password", default="load-test-pass-77")
    a = ap.parse_args()

    started = time.time()
    until = started + a.minutes * 60
    await asyncio.gather(*(student(n, a.base, until, a.password) for n in range(a.users)))
    elapsed = time.time() - started

    total = sum(len(v) for v in stats.values())
    failed = sum(errors.values())
    print(f"\n{a.users} students for {elapsed:.0f}s: {total} requests ({total / elapsed:.1f}/s), "
          f"{failed} errors ({failed / max(total, 1) * 100:.2f}%)\n")
    print(f"{'request':<24}{'count':>7}{'p50 ms':>9}{'p95 ms':>9}{'p99 ms':>9}{'max ms':>9}")
    for name, v in sorted(stats.items(), key=lambda x: -len(x[1])):
        print(f"{name:<24}{len(v):>7}{statistics.median(v):>9.0f}{pct(v, .95):>9.0f}{pct(v, .99):>9.0f}{max(v):>9.0f}")
    if errors:
        print("\nErrors:")
        for k, v in sorted(errors.items(), key=lambda x: -x[1]):
            print(f"  {k}: {v}")


if __name__ == "__main__":
    asyncio.run(main())
