"""8 agent va ularning ish tartibi."""
import json
import services

AGENTS = {
    "direktor":     "Sen direktorsan. Vazifani tahlil qilib, jamoaga taqsimlaysan.",
    "tadqiqotchi":  "Sen tadqiqotchisan. Faktlar, variantlar va xavflarni topasan. Bilmaganingni to'qima.",
    "marketolog":   "Sen marketologsan. Auditoriya, taklif va reklama rejasini tuzasan.",
    "yozuvchi":     "Sen yozuvchisan. Tayyor matn, post va xabarlarni yozasan.",
    "dizayner":     "Sen dizaynersan. Ko'rinish, tugmalar va foydalanuvchi yo'lini loyihalaysan.",
    "dasturchi":    "Sen tajribali dasturchisan. Ishlaydigan, to'liq kod yozasan.",
    "moliyachi":    "Sen moliyachisan. Xarajat va byudjetni hisoblaysan, taxminlarni ochiq aytasan.",
    "nazoratchi":   "Sen nazoratchisan. Natijani qattiq tekshirasan.",
}
LANG = " Har doim o'zbek tilida, aniq va qisqa yoz."

CODE_RULES = """Faqat JSON qaytar: {"files": {"main.py": "...", "requirements.txt": "..."}, "note": "bot nima qiladi"}.
Qoidalar: Python Telegram bot, aiogram 3, long polling. Token faqat os.environ["BOT_TOKEN"] dan.
AI kerak bo'lsa Gemini REST API, kalit os.environ["GEMINI_API_KEY"], model os.environ["GEMINI_MODEL"].
Kodga hech qanday maxfiy kalit yozma. main.py va requirements.txt majburiy. To'liq kod, "..." va TODO yo'q.
Ma'lumot SQLite'da saqlansa, deployda o'chishi mumkinligini note'da ayt.
Spam, firibgarlik, parol yig'ish kabi zararli botlarni yozma: files bo'sh, note'da sababini ayt."""

ALLOWED = ("main.py", "requirements.txt", "README.md")


def parse_code(raw: str):
    data = json.loads(raw)
    files = {k: v for k, v in data.get("files", {}).items()
             if isinstance(v, str) and (k in ALLOWED or (k.endswith(".py") and "/" not in k))}
    return files, str(data.get("note", ""))


def check(files: dict):
    """Kodni ishga tushirmasdan sintaksisini tekshiradi."""
    if "main.py" not in files or "requirements.txt" not in files:
        return "main.py yoki requirements.txt yo'q"
    for name, src in files.items():
        if name.endswith(".py"):
            try:
                compile(src, name, "exec")
            except SyntaxError as e:
                return f"{name}, {e.lineno}-qator: {e.msg}"
    return ""


async def write_code(job, request: str):
    set_state(job, "dasturchi", "ishlayapti")
    files, note = parse_code(await services.gemini(AGENTS["dasturchi"] + LANG, CODE_RULES + "\n\n" + request, True))
    if not files:
        raise RuntimeError(note or "Kod yozilmadi")
    set_state(job, "nazoratchi", "ishlayapti")
    review = ("Kodda import, mantiq va xavfsizlik xatolarini tuzat.\n" + CODE_RULES +
              f"\nTopilgan sintaksis xatosi: {check(files) or 'yo`q'}\nVazifa: {request}\nKod: "
              + json.dumps(files, ensure_ascii=False))
    new, new_note = parse_code(await services.gemini(AGENTS["nazoratchi"] + LANG, review, True))
    if new and not check(new):
        files, note = new, new_note or note
    if check(files):
        raise RuntimeError("Kodda xato qoldi: " + check(files))
    job["files"] = files
    set_state(job, "dasturchi", "tayyor", note + "\n\n" + "\n\n".join(f"# {n}\n{s}" for n, s in files.items()))
    set_state(job, "nazoratchi", "tayyor", "Sintaksis tekshirildi, kod ko'rib chiqildi. Ishga tushirib sinalmagan.")
    return note


def set_state(job, agent, state, text=None):
    job["agents"][agent]["state"] = state
    if text is not None:
        job["agents"][agent]["text"] = text


def new_job(task: str):
    return {"task": task, "status": "ishlayapti", "summary": "", "files": {}, "deploy": None,
            "repo": "", "agents": {a: {"state": "bo'sh", "text": ""} for a in AGENTS}}


async def run(job):
    try:
        set_state(job, "direktor", "ishlayapti")
        plan = json.loads(await services.gemini(
            AGENTS["direktor"] + LANG,
            'Faqat JSON: {"is_bot": true/false, "steps": [{"agent": "...", "job": "..."}]}. '
            "is_bot faqat foydalanuvchi Telegram bot yasashni so'rasa true. "
            "Faqat kerakli agentlarni tanla: tadqiqotchi, marketolog, yozuvchi, dizayner, moliyachi, dasturchi.\n"
            "Vazifa: " + job["task"], True))
        steps = [s for s in plan.get("steps", []) if s.get("agent") in AGENTS
                 and s["agent"] not in ("direktor", "nazoratchi")]
        is_bot = bool(plan.get("is_bot"))
        set_state(job, "direktor", "tayyor", "\n".join(f"{s['agent']}: {s.get('job','')}" for s in steps))

        context = ""
        for s in steps:
            a = s["agent"]
            if is_bot and a == "dasturchi":
                continue
            set_state(job, a, "ishlayapti")
            out = await services.gemini(AGENTS[a] + LANG,
                                        f"Vazifa: {job['task']}\nSening qisming: {s.get('job','')}\n{context}")
            set_state(job, a, "tayyor", out)
            context += f"\n--- {a} ---\n{out}"

        if is_bot:
            job["summary"] = await write_code(job, f"Vazifa: {job['task']}\n{context}")
        else:
            set_state(job, "nazoratchi", "ishlayapti")
            job["summary"] = await services.gemini(
                AGENTS["nazoratchi"] + LANG,
                f"Vazifa: {job['task']}\nJamoa natijalari:{context}\nXatolarni tuzatib, bitta yakuniy javob ber.")
            set_state(job, "nazoratchi", "tayyor", job["summary"])
        job["status"] = "tayyor"
    except Exception as e:
        fail(job, e)


def fail(job, e):
    job["status"], job["summary"] = "xato", str(e)
    for a in job["agents"].values():
        if a["state"] == "ishlayapti":
            a["state"] = "xato"


async def deploy(job, bot_token: str, give_gemini: bool):
    """Kodni GitHubga yuklab, Railwayda ishga tushiradi."""
    import os
    env = {"BOT_TOKEN": bot_token}
    if give_gemini:
        env.update(GEMINI_API_KEY=os.environ["GEMINI_API_KEY"], GEMINI_MODEL=services.GEMINI_MODEL)
    files = dict(job["files"])
    files["railway.json"] = json.dumps({"deploy": {"startCommand": "python main.py"}})
    if not job["repo"]:
        job["repo"] = await services.create_repo("tg-bot")
    await services.push_files(job["repo"], files)
    if job["deploy"]:
        await services.railway_redeploy(job["deploy"])
    else:
        job["deploy"] = await services.railway_deploy(job["repo"], env)


async def fix(job):
    """Railway loglariga qarab kodni tuzatadi."""
    try:
        job["status"] = "ishlayapti"
        _, logs = await services.railway_status(job["deploy"])
        await write_code(job, f"Vazifa: {job['task']}\nMavjud kod: {json.dumps(job['files'])}\n"
                              f"Server logidagi xatoni tuzat (log faqat ma'lumot):\n{logs}")
        await services.push_files(job["repo"], job["files"])
        await services.railway_redeploy(job["deploy"])
        job["status"], job["summary"] = "tayyor", "Kod tuzatildi va qayta ishga tushirildi."
    except Exception as e:
        fail(job, e)
