"""Gemini, GitHub va Railway bilan ishlash."""
import asyncio, base64, os, re, uuid
import httpx

GEMINI_MODEL = os.getenv("GEMINI_MODEL") or "gemini-3.8-flash"


async def gemini(system: str, prompt: str, as_json: bool = False) -> str:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    body = {"systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}]}
    if as_json:
        body["generationConfig"] = {"responseMimeType": "application/json"}
    async with httpx.AsyncClient(timeout=120) as c:
        for attempt in range(3):
            print(f"Gemini: so'rov {attempt + 1}, model {GEMINI_MODEL}", flush=True)
            try:
                r = await c.post(url, json=body, headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"].strip()})
            except httpx.TimeoutException:
                print("Gemini: 120 soniyada javob kelmadi", flush=True)
                raise RuntimeError("Gemini 120 soniyada javob bermadi. Keyinroq urining yoki GEMINI_MODEL ni almashtiring")
            print(f"Gemini: javob kodi {r.status_code}", flush=True)
            if r.status_code != 200:
                print("Gemini:", r.text[:500], flush=True)
            if r.status_code not in (429, 500, 503):
                break
            if attempt < 2:
                await asyncio.sleep(10 * (attempt + 1))  # limit yoki band server
    if r.status_code != 200:
        raise RuntimeError(f"Gemini xatosi {r.status_code}: {r.text[:300]}")
    cand = (r.json().get("candidates") or [{}])[0]
    text = "".join(p.get("text", "") for p in cand.get("content", {}).get("parts", [])
                   if not p.get("thought"))
    if not text:
        raise RuntimeError("Gemini bo'sh javob qaytardi: " + str(cand.get("finishReason")))
    return text


async def github(method: str, path: str, **kw):
    headers = {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
               "Accept": "application/vnd.github+json"}
    async with httpx.AsyncClient(timeout=60) as c:
        return await c.request(method, "https://api.github.com" + path, headers=headers, **kw)


async def create_repo(name: str) -> str:
    slug = re.sub(r"[^a-z0-9-]+", "-", name.lower()).strip("-")[:40] or "bot"
    r = await github("POST", "/user/repos",
                     json={"name": f"{slug}-{uuid.uuid4().hex[:5]}", "private": True, "auto_init": True})
    if r.status_code != 201:
        raise RuntimeError(f"GitHub repo yaratilmadi {r.status_code}: {r.text[:300]}")
    return r.json()["full_name"]


async def push_files(repo: str, files: dict):
    for path, content in files.items():
        url = f"/repos/{repo}/contents/{path}"
        old = await github("GET", url)
        body = {"message": f"AI ofis: {path}",
                "content": base64.b64encode(content.encode()).decode()}
        if old.status_code == 200:
            body["sha"] = old.json()["sha"]
        r = await github("PUT", url, json=body)
        if r.status_code not in (200, 201):
            raise RuntimeError(f"GitHubga yuklanmadi ({path}): {r.text[:300]}")


async def railway(query: str, variables: dict):
    async with httpx.AsyncClient(timeout=60) as c:
        r = await c.post("https://backboard.railway.com/graphql/v2",
                         headers={"Authorization": f"Bearer {os.environ['RAILWAY_TOKEN']}"},
                         json={"query": query, "variables": variables})
    data = r.json()
    if data.get("errors"):
        raise RuntimeError("Railway: " + data["errors"][0]["message"])
    return data["data"]


async def railway_deploy(repo: str, env: dict) -> dict:
    name = repo.split("/")[1]
    inp = {"name": name}
    if os.getenv("RAILWAY_WORKSPACE_ID"):
        inp["workspaceId"] = os.environ["RAILWAY_WORKSPACE_ID"]
    project = (await railway(
        "mutation($input: ProjectCreateInput!){projectCreate(input:$input)"
        "{id environments{edges{node{id}}}}}", {"input": inp}))["projectCreate"]
    env_id = project["environments"]["edges"][0]["node"]["id"]
    service = (await railway(
        "mutation($input: ServiceCreateInput!){serviceCreate(input:$input){id}}",
        {"input": {"projectId": project["id"], "name": name,
                   "source": {"repo": repo}, "variables": env}}))["serviceCreate"]
    return {"projectId": project["id"], "environmentId": env_id, "serviceId": service["id"]}


async def railway_redeploy(d: dict):
    await railway("mutation($s:String!,$e:String!){serviceInstanceDeploy"
                  "(serviceId:$s,environmentId:$e,latestCommit:true)}",
                  {"s": d["serviceId"], "e": d["environmentId"]})


async def railway_status(d: dict):
    """Oxirgi deploy holati va loglari."""
    data = await railway(
        "query($input: DeploymentListInput!){deployments(first:1,input:$input)"
        "{edges{node{id status}}}}", {"input": d})
    edges = data["deployments"]["edges"]
    if not edges:
        return "NAVBATDA", ""
    node, logs = edges[0]["node"], []
    for field in ("buildLogs", "deploymentLogs"):
        try:
            res = await railway(f"query($id:String!){{{field}(deploymentId:$id,limit:60){{message}}}}",
                                {"id": node["id"]})
            logs += [x["message"] for x in res[field]]
        except Exception:
            pass
    return node["status"], "\n".join(logs)[-4000:]
    
