"""Ixtiyoriy: ofisni Telegramdan boshqarish. Faqat OWNER_ID ga javob beradi."""
import asyncio, os
import httpx
import agents

LAST = {"job": None}


async def api(c, method, **data):
    url = f"https://api.telegram.org/bot{os.environ['BUILDER_BOT_TOKEN']}/{method}"
    return (await c.post(url, json=data)).json()


async def say(c, chat, text):
    for i in range(0, len(text), 4000):
        await api(c, "sendMessage", chat_id=chat, text=text[i:i + 4000])


async def handle(c, msg):
    chat, text = msg["chat"]["id"], msg.get("text", "")
    if str(msg.get("from", {}).get("id")) != os.environ["OWNER_ID"] or msg["chat"]["type"] != "private":
        return
    job = LAST["job"]
    if text.startswith("/deploy"):
        parts = text.split()
        await api(c, "deleteMessage", chat_id=chat, message_id=msg["message_id"])  # token chatda qolmasin
        if not job or not job["files"] or len(parts) < 2:
            return await say(c, chat, "Avval bot so'rang, keyin: /deploy BOT_TOKEN [ai]")
        try:
            await agents.deploy(job, parts[1], "ai" in parts[2:])
            await say(c, chat, f"Railwayga yuborildi. Repo: {job['repo']}")
        except Exception as e:
            await say(c, chat, f"Xato: {e}")
    elif text.startswith("/") or not text:
        await say(c, chat, "Vazifani oddiy matn bilan yozing.")
    else:
        await say(c, chat, "Ofis ishga tushdi...")
        LAST["job"] = job = agents.new_job(text[:4000])
        await agents.run(job)
        extra = "\n\nIshga tushirish: /deploy BOT_TOKEN (botga AI kerak bo'lsa oxiriga: ai)" if job["files"] else ""
        await say(c, chat, job["summary"] + extra)


async def poll():
    offset = 0
    async with httpx.AsyncClient(timeout=40) as c:
        while True:
            try:
                res = await api(c, "getUpdates", offset=offset, timeout=25)
                for u in res.get("result", []):
                    offset = u["update_id"] + 1
                    if "message" in u:
                        await handle(c, u["message"])
            except Exception as e:
                print("Telegram:", type(e).__name__)  # URL ichida token bor, matnini chiqarmaymiz
                await asyncio.sleep(5)
