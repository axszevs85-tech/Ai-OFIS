import asyncio, hmac, os, re, uuid
from urllib.parse import unquote
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

import agents, services, telegram

JOBS: dict = {}
TASKS: set = set()


def background(coro):
    t = asyncio.create_task(coro)
    TASKS.add(t)
    t.add_done_callback(TASKS.discard)
    return t


@asynccontextmanager
async def lifespan(app):
    if os.getenv("BUILDER_BOT_TOKEN") and os.getenv("OWNER_ID"):
        background(telegram.poll())
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, openapi_url=None)


async def auth(x_password: str = Header("")):
    real = os.getenv("ACCESS_PASSWORD", "")
    if not real or not hmac.compare_digest(unquote(x_password).encode(), real.encode()):
        await asyncio.sleep(1)
        raise HTTPException(401, "Parol noto'g'ri yoki ACCESS_PASSWORD qo'yilmagan")


class Task(BaseModel):
    task: str = Field(min_length=3, max_length=4000)


class Deploy(BaseModel):
    bot_token: str
    give_gemini: bool = False


def get(job_id):
    if job_id not in JOBS:
        raise HTTPException(404, "Vazifa topilmadi (server qayta ishga tushgan bo'lishi mumkin)")
    return JOBS[job_id]


@app.get("/")
def index():
    return FileResponse("index.html")


@app.get("/app.js")
def script():
    return FileResponse("app.js", media_type="text/javascript")


@app.post("/api/tasks", dependencies=[Depends(auth)])
async def create(t: Task):
    if any(j["status"] == "ishlayapti" for j in JOBS.values()):
        raise HTTPException(409, "Ofis band, oldingi vazifa tugashini kuting")
    job_id = uuid.uuid4().hex
    JOBS[job_id] = job = agents.new_job(t.task)
    job["runner"] = background(agents.run(job))
    return {"id": job_id}


def public(job):
    return {k: v for k, v in job.items() if k not in ("runner", "deploy", "files")} | {
        "has_code": bool(job["files"]), "deployed": bool(job["deploy"])}


@app.get("/api/tasks/{job_id}", dependencies=[Depends(auth)])
def status(job_id: str):
    return public(get(job_id))


@app.post("/api/tasks/{job_id}/stop", dependencies=[Depends(auth)])
def stop(job_id: str):
    job = get(job_id)
    if job["status"] == "ishlayapti" and job.get("runner"):
        job["runner"].cancel()
        agents.fail(job, "To'xtatildi")
    return {"ok": True}


@app.post("/api/tasks/{job_id}/deploy", dependencies=[Depends(auth)])
async def deploy(job_id: str, d: Deploy):
    job = get(job_id)
    if not job["files"] or job["status"] == "ishlayapti":
        raise HTTPException(400, "Deploy uchun tayyor kod yo'q")
    if not re.fullmatch(r"\d+:[\w-]{30,}", d.bot_token.strip()):
        raise HTTPException(400, "Bot token formati noto'g'ri")
    job["status"] = "ishlayapti"
    try:
        await agents.deploy(job, d.bot_token.strip(), d.give_gemini)
    except Exception as e:
        raise HTTPException(502, str(e))
    finally:
        job["status"] = "tayyor"
    return {"repo": job["repo"]}


@app.get("/api/tasks/{job_id}/railway", dependencies=[Depends(auth)])
async def railway_state(job_id: str):
    job = get(job_id)
    if not job["deploy"]:
        raise HTTPException(400, "Hali deploy qilinmagan")
    try:
        state, logs = await services.railway_status(job["deploy"])
    except Exception as e:
        raise HTTPException(502, str(e))
    return {"status": state, "logs": logs}


@app.post("/api/tasks/{job_id}/fix", dependencies=[Depends(auth)])
async def fix(job_id: str):
    job = get(job_id)
    if not job["deploy"] or job["status"] == "ishlayapti":
        raise HTTPException(400, "Tuzatib bo'lmaydi")
    job["status"] = "ishlayapti"
    job["runner"] = background(agents.fix(job))
    return {"ok": True}
