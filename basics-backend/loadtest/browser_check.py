"""Drive the real front end in Chrome against a running dev server."""
import sys
from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
problems, csp = [], []

def open_login(page):
    page.wait_for_timeout(400)
    if page.is_visible("#land"):
        page.click("#land .nb2[data-lg]")
    page.wait_for_selector("#login [data-acct='student']:visible")


def sign_in(page, role, email, pw="basics-demo-1"):
    page.goto(BASE + "/app/")
    open_login(page)
    page.click(f"#login [data-acct='{role}']")
    page.fill("#lemail", email); page.fill("#lpass", pw)
    page.click("[data-vf]")
    page.wait_for_selector("#vc:visible", timeout=10000)
    page.click("[data-login]")
    page.wait_for_selector("#side .nv", timeout=15000)

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    ctx = browser.new_context(viewport={"width": 1366, "height": 900})
    page = ctx.new_page()
    page.on("console", lambda m: (csp if "Content Security Policy" in m.text else problems).append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: problems.append(f"JS error: {e}"))

    # Student: sign in, open a lesson, tap a concept, work a phase
    sign_in(page, "student", "stella.adeyemi@victory.edu")
    page.screenshot(path="/tmp/shots/1-student-dashboard.png")
    cookies = {c["name"]: c for c in ctx.cookies()}
    assert cookies["basics_session"]["httpOnly"], "session cookie must be HttpOnly"
    assert page.evaluate("document.cookie").find("basics_session") == -1, "JS can read the session!"
    assert page.evaluate("localStorage.length") == 0, "nothing stored in localStorage"
    page.click("[data-v='basics']"); page.wait_for_timeout(800)
    page.screenshot(path="/tmp/shots/2-student-basics.png")
    page.click("[data-v='courses']"); page.wait_for_timeout(500)
    page.reload(); page.wait_for_selector("#side .nv", timeout=15000)   # session survives a refresh
    page.click("[data-out]"); page.wait_for_selector("#login [data-acct='student']:visible")

    # Instructor: lectures and submissions
    sign_in(page, "instructor", "okafor@victory.edu")
    page.screenshot(path="/tmp/shots/3-instructor-dashboard.png")
    page.click("[data-v='sublist']"); page.wait_for_timeout(800)
    page.screenshot(path="/tmp/shots/4-instructor-submissions.png")
    page.click("[data-out]"); page.wait_for_selector("#login [data-acct='admin']:visible")

    # Admin
    sign_in(page, "admin", "admin@victory.edu")
    page.click("[data-v='users']"); page.wait_for_timeout(800)
    page.screenshot(path="/tmp/shots/5-admin-users.png")
    page.click("[data-out]"); page.wait_for_selector("#login [data-acct='rogue']:visible")

    # Forgot password screen
    page.click("#login [data-acct='student']"); page.click("[data-forgot]")
    page.fill("#femail", "stella.adeyemi@victory.edu"); page.click("[data-fsend]")
    page.wait_for_selector("#fdone:visible")
    page.screenshot(path="/tmp/shots/6-forgot.png")

    # Stored XSS attempt by a rogue learner: must render as text, never run
    page.goto(BASE + "/app/"); open_login(page); page.click("#login [data-acct='rogue']")
    page.click("[data-lswitch]")
    page.fill("#lname", "<img src=x onerror=alert(1)>Eve"); page.fill("#lemail", "eve@example.com")
    page.fill("#lpass", "eve-strong-pass-91"); page.click("[data-vf]")
    page.wait_for_selector("#vc:visible"); page.click("[data-login]")
    page.wait_for_selector("#side .nv", timeout=15000)
    fired = []
    page.on("dialog", lambda d: (fired.append(d.message), d.dismiss()))
    page.click("[data-v='profile']"); page.wait_for_timeout(600)
    assert not fired, "XSS fired!"
    assert "<img src=x" in page.inner_text("#v-profile"), "name should show as plain text"
    page.screenshot(path="/tmp/shots/7-rogue-xss-as-text.png")
    browser.close()

print("CSP violations:", csp or "none")
print("Console/JS errors:", problems or "none")
print("Browser check passed")
