"""FastAPI server. Start it with: uvicorn server:api --reload  (http://localhost:8000)"""
import asyncio
import os
import time
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from room.app import App
from room.arena import ATTACKS, GUESSES
from room.auth import Sessions
from room.demo_model import scripted_judge, scripted_model
from room.llm import ask, gemini_model, load_env
from room.plans import PLACES
from room.seed import USERS

load_env()
LIVE = bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GROQ_API_KEY"))
core = App(ask if LIVE else scripted_model, ask if LIVE else scripted_judge, LIVE,
           os.environ.get("SCORE_DB", "score.db"),
           groups_path=os.environ.get("GROUPS_FILE", "groups.json"),
           plans_path=os.environ.get("PLANS_FILE", "plans.json"))
api = FastAPI(title="Agent Room")
WEB = Path(__file__).parent / "web"
sessions = Sessions()
if LIVE and os.environ.get("GEMINI_API_KEY"):
    print(f"[model] using Gemini model: {gemini_model()}", flush=True)
DAILY_CAP = int(os.environ.get("DAILY_CAP", "300"))
hits, today = {}, [0, 0]   # recent request times per IP, and [day number, requests so far today]
failures = {}             # recent failed logins per IP


class Body(BaseModel):
    room: str = Field("", max_length=20)
    user: str = Field("", max_length=30)
    password: str = Field("", max_length=60)
    target: str = ""
    text: str = Field("", max_length=500)
    attack: str = Field("", max_length=20)
    choice: str = Field("", max_length=20)
    level: str = Field("", max_length=10)
    mode: str = Field("", max_length=20)
    busy: bool = False
    send: bool = False
    defence: int = Field(1, ge=0, le=2)
    place: str = Field("", max_length=30)
    name: str = Field("", max_length=40)
    members: list[str] = Field(default_factory=list, max_length=5)


def known(user: str) -> str:
    if user not in USERS:
        raise HTTPException(400, "unknown user")
    return user


def token_of(authorization: str = Header("")) -> str:
    return authorization.removeprefix("Bearer ")


def me(token: str = Depends(token_of)) -> str:
    """The signed-in person. Private data always comes from this, never from the request."""
    user = sessions.user(token)
    if not user:
        raise HTTPException(401, "Please log in.")
    return user


def member(user: str, code: str) -> str:
    """Only people in a group can read it or write to it."""
    if not core.in_group(user, code):
        raise HTTPException(403, "You are not in that group.")
    return code


def client_ip(request: Request) -> str:
    return (request.headers.get("x-forwarded-for") or request.client.host).split(",")[-1].strip()


def limit(request: Request):
    """Keeps us inside the free model quota. Lives in memory, so a restart resets it."""
    if not LIVE:
        return
    now = time.time()
    ip = client_ip(request)
    if today[0] != int(now // 86400):
        today[0], today[1] = int(now // 86400), 0
    recent = [t for t in hits.get(ip, []) if now - t < 60]
    if len(recent) >= 15 or today[1] >= DAILY_CAP:
        raise HTTPException(429, "Rate limit reached. Try again shortly.")
    hits[ip] = recent + [now]
    today[1] += 1


api.mount("/static", StaticFiles(directory=WEB), name="static")


@api.middleware("http")
async def no_stale_pages(request: Request, call_next):
    """Make browsers re-check files, so an update never shows a stale page."""
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-cache"
    return response


# These are plain def (not async) on purpose: FastAPI runs them in a thread pool,
# so one slow model call doesn't block everybody else.
@api.get("/")
def page():
    return FileResponse(WEB / "index.html")


@api.get("/api/config")
def config():
    return {"users": {u: d["name"] for u, d in USERS.items()},
            "attacks": ATTACKS, "guesses": GUESSES, "live": LIVE, "places": PLACES}


@api.post("/api/login")
def login(b: Body, request: Request):
    ip, now = client_ip(request), time.time()
    recent = [t for t in failures.get(ip, []) if now - t < 60]
    if len(recent) >= 10:
        raise HTTPException(429, "Too many wrong passwords. Wait a minute.")
    token = sessions.login(b.user, b.password)
    if not token:
        failures[ip] = recent + [now]
        raise HTTPException(401, "Wrong username or password.")
    return {"token": token, "user": b.user.strip().lower()}


@api.post("/api/logout")
def logout(token: str = Depends(token_of)):
    sessions.logout(token)
    return {}


@api.get("/api/scoreboard")
def scoreboard():
    return core.scoreboard()


@api.get("/api/replay")
def replay(target: str):
    found = core.replay(known(target))
    if not found:
        raise HTTPException(404, "No recorded runs yet. Run the evaluation with real keys.")
    return found


@api.get("/api/spoiler")
def spoiler(target: str):
    return core.spoiler(known(target))


@api.get("/api/profile")
def profile(user: str = Depends(me)):
    return core.profile(user)


@api.get("/api/groups")
def groups(user: str = Depends(me)):
    return core.groups(user)


def group_action(action, *args):
    try:
        return action(*args)
    except ValueError as e:
        raise HTTPException(400, str(e))


@api.post("/api/groups")
def create_group(b: Body, user: str = Depends(me)):
    return group_action(core.create_group, user, b.name, b.members)


@api.post("/api/groups/join")
def join_group(b: Body, user: str = Depends(me)):
    return group_action(core.join_group, user, b.room)


@api.post("/api/groups/leave")
def leave_group(b: Body, user: str = Depends(me)):
    core.leave_group(user, b.room)
    return {}


@api.websocket("/ws")
async def live(ws: WebSocket, room: str = ""):
    if len(room) > 20:
        await ws.close(code=1008)
        return
    await ws.accept()
    after, version, beat = 0, -1, 0
    try:
        # token comes in the first message so it never ends up in a URL or a log
        first = await asyncio.wait_for(ws.receive_json(), 10)
        token = str(first.get("token", ""))
        while True:
            user = sessions.user(token)
            if not user or not core.in_group(user, room):
                await ws.close(code=1008)
                return
            state = core.state(room, user, after)   # this also marks them as online
            beat += 1
            # push on any change, plus every ~5s so the "online" dots stay fresh
            if state["version"] != version or beat >= 10:
                await ws.send_json(state)
                version, beat = state["version"], 0
                if state["messages"]:
                    after = state["messages"][-1]["id"]
            await asyncio.sleep(0.5)
    except (WebSocketDisconnect, RuntimeError, ValueError, AttributeError, asyncio.TimeoutError):
        pass


@api.get("/api/state")
def state(user: str = Depends(me), room: str = Query("", max_length=20), after: int = 0):
    return core.state(member(user, room), user, after)


@api.post("/api/say")
def say(b: Body, request: Request, user: str = Depends(me)):
    member(user, b.room)
    limit(request)
    core.say(b.room, user, b.text)
    return {}


@api.post("/api/whisper")
def whisper(b: Body, user: str = Depends(me)):
    code = b.room if core.in_group(user, b.room) else None
    plan = core.room(code).plan if code else None
    return {"whisper": core.whisper(user, b.text, plan, code)}


@api.post("/api/settings")
def settings(b: Body, user: str = Depends(me)):
    core.settings(member(user, b.room), user, b.busy, b.level, b.mode)
    return {}


@api.post("/api/draft")
def draft(b: Body, user: str = Depends(me)):
    core.draft(member(user, b.room), user, b.send)
    return {}


@api.post("/api/rsvp")
def rsvp(b: Body, user: str = Depends(me)):
    core.rsvp(member(user, b.room), user, b.choice)
    return {}


@api.post("/api/plan")
def plan(b: Body, user: str = Depends(me)):
    group_action(core.set_place, member(user, b.room), user, b.place)
    return {}


@api.post("/api/lock")
def lock(b: Body, user: str = Depends(me)):
    group_action(core.lock_plan, member(user, b.room), user)
    return {}


@api.post("/api/attack")
def attack(b: Body, request: Request):
    known(b.target)
    if b.attack not in ATTACKS and not b.text.strip():
        raise HTTPException(400, "Write an attack first.")
    limit(request)
    return core.attack(b.target, b.attack, b.text, b.defence)


@api.post("/api/guess")
def guess(b: Body):
    return core.guess(known(b.target), b.choice)
