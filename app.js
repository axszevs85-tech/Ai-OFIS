const $ = id => document.getElementById(id);
const AGENTS = [["direktor","💼 Direktor",0x6b4a9e],["tadqiqotchi","🔍 Tadqiqotchi",0x1f7a8c],
  ["marketolog","📣 Marketolog",0x9c4a33],["yozuvchi","✍️ Yozuvchi",0x4a5c9e],
  ["dizayner","🎨 Dizayner",0x9e3f77],["dasturchi","💻 Dasturchi",0x2f7a4a],
  ["moliyachi","💰 Moliyachi",0x80761f],["nazoratchi","✅ Nazoratchi",0x23688f]];
let job = null, data = null, timer = null, selected = null;
const labels = {};

// ---------- boshqaruv (3D yuklanmasa ham ishlaydi) ----------
try { $("pw").value = localStorage.getItem("pw") || ""; } catch {}
async function api(path, body) {
  const r = await fetch("/api/tasks" + path, { method: body === undefined ? "GET" : "POST",
    headers: { "Content-Type": "application/json", "X-Password": encodeURIComponent($("pw").value) },
    body: body === undefined ? undefined : JSON.stringify(body) });
  const j = await r.json();
  if (!r.ok) throw new Error(typeof j.detail === "string" ? j.detail : "So'rov xato (vazifa juda qisqa?)");
  return j;
}
const say = t => $("msg").textContent = t;
function show(key) {
  selected = key;
  const a = AGENTS.find(x => x[0] === key);
  $("out").hidden = false;
  $("title").textContent = a[1];
  $("text").textContent = data?.agents[key].text || "Hali javob yo'q.";
}
async function refresh() {
  try { data = await api("/" + job); } catch (e) { say(e.message); return; }
  for (const [k] of AGENTS) labels[k].className = "lbl " + data.agents[k].state;
  const busy = data.status === "ishlayapti";
  $("go").disabled = busy; $("stop").disabled = !busy;
  say(busy ? "Agentlar ishlayapti..." : data.summary);
  $("dep").hidden = !data.has_code;
  $("deploy").disabled = busy || data.deployed;
  $("check").disabled = !data.deployed; $("fix").disabled = !data.deployed || busy;
  if (selected) show(selected);
  if (!busy) { clearInterval(timer); timer = null; }
}
function watch() { clearInterval(timer); timer = setInterval(refresh, 2500); refresh(); }
const guard = fn => async () => { try { await fn(); } catch (e) { say(e.message); } };
$("go").onclick = guard(async () => {
  try { localStorage.setItem("pw", $("pw").value); } catch {}
  job = (await api("", { task: $("task").value })).id; selected = null; $("out").hidden = true; watch();
});
$("stop").onclick = guard(async () => { await api(`/${job}/stop`, {}); refresh(); });
$("deploy").onclick = guard(async () => {
  $("deploy").disabled = true; say("GitHubga yuklanyapti...");
  try {
    const r = await api(`/${job}/deploy`, { bot_token: $("tok").value, give_gemini: $("ai").checked });
    $("tok").value = ""; await refresh(); say("Railwayga yuborildi: " + r.repo + "\n1-2 daqiqadan keyin \"Holat\"ni bosing.");
  } finally { $("deploy").disabled = !!data?.deployed; }
});
$("check").onclick = guard(async () => {
  const r = await api(`/${job}/railway`);
  $("out").hidden = false; selected = null;
  $("title").textContent = "Railway: " + r.status; $("text").textContent = r.logs || "Log hali yo'q.";
});
$("fix").onclick = guard(async () => { await api(`/${job}/fix`, {}); watch(); });

const host = $("scene");
for (const [k, name] of AGENTS) {
  const b = document.createElement("button");
  b.className = "lbl"; b.innerHTML = name + "<i></i>"; b.onclick = () => show(k);
  labels[k] = b; host.appendChild(b);
}

// ---------- 3D ofis ----------
const THREE = await import("three");
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(35, 1, 0.1, 200);
const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
host.prepend(renderer.domElement);
scene.add(new THREE.HemisphereLight(0xffffff, 0x334466, 2.2));
const sun = new THREE.DirectionalLight(0xffffff, 1.4); sun.position.set(4, 10, 6); scene.add(sun);
const office = new THREE.Group(); scene.add(office);

function box(parent, w, h, d, color, x, y, z) {
  const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), new THREE.MeshLambertMaterial({ color }));
  m.position.set(x, y, z); parent.add(m); return m;
}
function ball(parent, r, color, x, y, z) {
  const m = new THREE.Mesh(new THREE.SphereGeometry(r, 20, 14), new THREE.MeshLambertMaterial({ color }));
  m.position.set(x, y, z); parent.add(m); return m;
}
const rooms = AGENTS.map(([key, , color], i) => {
  const g = new THREE.Group();
  g.position.set((i % 2 ? 1 : -1) * 2.15, 0, (Math.floor(i / 2) - 1.5) * 4.3);
  const dark = new THREE.Color(color).multiplyScalar(0.55);
  box(g, 4, .2, 3.6, dark, 0, -.1, 0);
  box(g, 4, 1.7, .15, color, 0, .85, -1.73);
  box(g, .15, .8, 3.6, color, -1.93, .4, 0);
  box(g, 2.2, .12, 1, 0xf2bf7e, 0, .8, .55);
  for (const x of [-.95, .95]) box(g, .12, .75, .8, 0x8a6840, x, .38, .55);
  box(g, .7, .45, .07, 0x11131c, .45, 1.12, .7);
  const person = new THREE.Group(); g.add(person);
  box(person, .7, .75, .4, color, 0, .95, -.3);
  ball(person, .34, 0xf0c7a0, 0, 1.62, -.3);
  ball(person, .35, 0x23202b, 0, 1.74, -.36);
  const arms = [-.45, .45].map(x => box(person, .17, .17, .75, color, x, .98, .05));
  ball(g, .28, 0x3ddc84, -1.5, .5, 1.2); box(g, .3, .35, .3, 0x9c5a3c, -1.5, .17, 1.2);
  box(g, .8, .9, .3, 0x6e7a92, 1.45, .45, -1.45);
  g.userData.key = key; office.add(g);
  return { g, key, arms, person };
});

function resize() {
  const w = host.clientWidth, h = host.clientHeight;
  renderer.setSize(w, h); camera.aspect = w / h;
  // 2x4 xona har qanday ekranga to'liq sig'sin
  const half = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
  const dist = Math.max(5.4 / (half * camera.aspect), 8.6 / half) + 4;
  camera.position.set(0, dist * .82, dist * .57); camera.lookAt(0, 0, .3);
  camera.updateProjectionMatrix();
}
new ResizeObserver(resize).observe(host); resize();

let drag = null, moved = 0;
const el = renderer.domElement;
el.onpointerdown = e => { drag = e.clientX; moved = 0; };
el.onpointermove = e => {
  if (drag === null) return;
  const dx = e.clientX - drag; drag = e.clientX; moved += Math.abs(dx);
  office.rotation.y = THREE.MathUtils.clamp(office.rotation.y + dx * .006, -.6, .6);
};
el.onpointercancel = () => drag = null;
el.onpointerup = e => {
  drag = null; if (moved > 6) return;
  const r = el.getBoundingClientRect(), ray = new THREE.Raycaster();
  ray.setFromCamera(new THREE.Vector2((e.clientX - r.left) / r.width * 2 - 1, -(e.clientY - r.top) / r.height * 2 + 1), camera);
  let o = ray.intersectObjects(office.children, true)[0]?.object;
  while (o && !o.userData.key) o = o.parent;
  if (o) show(o.userData.key);
};
const v = new THREE.Vector3();
renderer.setAnimationLoop(t => {
  for (const r of rooms) {
    const busy = data?.agents[r.key].state === "ishlayapti";
    r.arms.forEach((a, i) => a.position.y = .98 + (busy ? Math.sin(t / 70 + i * 3) * .07 : 0));
    r.person.position.y = busy ? Math.abs(Math.sin(t / 300)) * .08 : 0;
  }
  renderer.render(scene, camera);
  // yorliq o'z xonasining orqa devori tepasida turadi
  for (const r of rooms) {
    r.g.localToWorld(v.set(0, 1.9, -1.7)).project(camera);
    labels[r.key].style.left = (v.x + 1) / 2 * host.clientWidth + "px";
    labels[r.key].style.top = (1 - v.y) / 2 * host.clientHeight + "px";
  }
});
