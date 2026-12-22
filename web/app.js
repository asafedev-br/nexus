const METRICS = { cpu: "Processador", memoria: "Memória", disco: "Disco" };
const VISIBLE = 360;
const $ = (id) => document.getElementById(id);

let frames = [];
let events = [];
let index = 0;
let timer = null;
let demo = null;
let step = 10;

for (const [key, name] of Object.entries(METRICS)) {
  $("charts").insertAdjacentHTML(
    "beforeend",
    `<figure id="${key}"><figcaption><h2>${name}</h2><span class="usual"></span><strong></strong></figcaption>
     <svg viewBox="0 0 ${VISIBLE} 100" preserveAspectRatio="none" role="img"></svg></figure>`,
  );
}

const clock = (t) => {
  if (!demo) {
    const date = new Date(t * 1000);
    const today = date.toDateString() === new Date().toDateString();
    return today ? date.toLocaleTimeString("pt-BR") : date.toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
  }
  return `${String(Math.floor(t / 60)).padStart(2, "0")}:${String(Math.floor(t % 60)).padStart(2, "0")}`;
};

/** Faixa esperada ao fundo, a leitura por cima e os trechos anormais destacados. */
function chart(key, shown) {
  const figure = $(key);
  const points = shown.map((f) => f.metrics[key]);
  const y = (v) => (98 - v * 0.96).toFixed(2);
  const line = points.map((p, i) => `${i},${y(p.value)}`).join(" ");

  const bands = [];
  let run = [];
  const flush = () => {
    if (run.length > 1) {
      const top = run.map(([i, p]) => `${i},${y(p.high)}`);
      const bottom = run.map(([i, p]) => `${i},${y(p.low)}`).reverse();
      bands.push(`<polygon class="band" points="${top.concat(bottom).join(" ")}"/>`);
    }
    run = [];
  };
  points.forEach((p, i) => (p.low === null ? flush() : run.push([i, p])));
  flush();

  const alerts = points.map((p, i) => (p.abnormal ? `<rect class="alert" x="${i - 0.5}" y="0" width="1.05" height="100"/>` : "")).join("");
  const svg = figure.querySelector("svg");
  svg.innerHTML = `${alerts}${bands.join("")}<line class="half" x1="0" x2="${VISIBLE}" y1="50" y2="50"/><polyline class="value" points="${line}"/>`;

  const now = points.at(-1);
  figure.classList.toggle("abnormal", Boolean(now?.abnormal));
  figure.querySelector("strong").textContent = now ? `${Math.round(now.value)}%` : "";
  figure.querySelector(".usual").textContent = !now || now.low === null ? "aprendendo o normal" : `normal entre ${Math.round(now.low)}% e ${Math.round(now.high)}%`;
  svg.setAttribute("aria-label", `${METRICS[key]}: ${now ? Math.round(now.value) : 0}%${now?.abnormal ? ", fora do normal" : ""}`);
}

function el(tag, text, className) {
  const node = document.createElement(tag);
  node.textContent = text;
  if (className) node.className = className;
  return node;
}

function render() {
  const shown = frames.slice(Math.max(0, index + 1 - VISIBLE), index + 1);
  const frame = shown.at(-1);
  if (!frame) return;
  for (const key of Object.keys(METRICS)) chart(key, shown);
  $("clock").textContent = clock(frame.t);

  const past = events.filter((e) => e.start <= frame.t).sort((a, b) => b.start - a.start);
  const list = $("events");
  list.replaceChildren();
  if (past.length === 0) list.append(el("li", "Nada fora do normal até aqui.", "empty"));
  for (const e of past) {
    const open = e.end === null || e.end > frame.t;
    const item = el("li", "", open ? "open" : "closed");
    const title = el("h3", "");
    const jump = el("button", e.title, "jump");
    jump.type = "button";
    jump.title = "Ver o momento no gráfico";
    jump.disabled = !demo;
    jump.onclick = () => {
      pause();
      // Um pouco depois do começo, para o episódio já aparecer.
      index = Math.min(frames.length - 1, frames.findIndex((f) => f.t >= e.start) + 12);
      $("scrub").value = index;
      render();
    };
    title.append(jump);
    item.append(title, el("time", open ? `desde ${clock(e.start)}` : `${clock(e.start)} a ${clock(e.end)}`), el("p", e.explanation), el("p", e.action, "action"));
    list.append(item);
  }

  const rows = [...frame.processes].sort((a, b) => b.cpu + b.memory - (a.cpu + a.memory)).slice(0, 6);
  $("processes").replaceChildren(
    ...rows.map((p) => {
      const row = document.createElement("tr");
      row.append(el("td", p.name), el("td", `${Math.round(p.cpu)}%`), el("td", `${Math.round(p.memory)}%`));
      return row;
    }),
  );
}

function pause() {
  clearInterval(timer);
  timer = null;
  $("play").textContent = "Reproduzir";
}

function play() {
  if (index >= frames.length - 1) index = 0;
  $("play").textContent = "Pausar";
  timer = setInterval(() => {
    index += 1;
    $("scrub").value = index;
    render();
    if (index >= frames.length - 1) pause();
  }, 60);
}

function choose(name) {
  pause();
  ({ frames, events } = demo[name]);
  index = frames.length - 1;
  $("scrub").max = index;
  $("scrub").value = index;
  for (const b of $("scenarios").children) b.setAttribute("aria-pressed", String(b.dataset.name === name));
  history.replaceState(null, "", `#${name}`);
  render();
}

async function startDemo() {
  const response = await fetch("demo.json");
  if (!response.ok) throw new Error("demo.json não encontrado; rode: nexus demo");
  demo = await response.json();
  $("mode").textContent = "Demonstração com dados simulados: uma hora por cenário";
  $("controls").hidden = false;
  for (const [name, { title }] of Object.entries(demo)) {
    const button = el("button", title);
    button.type = "button";
    button.dataset.name = name;
    button.onclick = () => choose(name);
    $("scenarios").append(button);
  }
  $("play").onclick = () => (timer ? pause() : play());
  $("scrub").oninput = () => {
    pause();
    index = Number($("scrub").value);
    render();
  };
  const wanted = location.hash.slice(1);
  choose(wanted in demo ? wanted : "vazamento");
}

async function startLive() {
  const response = await fetch("api/history");
  if (!response.ok) return false;
  const saved = await response.json();
  frames = saved.frames;
  events = saved.events;
  $("mode").textContent = "Ao vivo neste computador";
  const connect = () => {
    const socket = new WebSocket(`ws://${location.host}/api/live`);
    socket.onopen = () => ($("status").textContent = "");
    socket.onmessage = ({ data }) => {
      const frame = JSON.parse(data);
      frames.push(frame);
      if (frames.length > VISIBLE) frames.shift();
      for (const e of frame.open) {
        const known = events.findIndex((k) => k.metric === e.metric && k.kind === e.kind && k.start === e.start);
        if (known < 0) events.push(e);
      }
      // O que sumiu da lista de abertos terminou agora.
      for (const e of events) if (e.end === null && !frame.open.some((o) => o.metric === e.metric && o.kind === e.kind && o.start === e.start)) e.end = frame.t;
      index = frames.length - 1;
      render();
    };
    socket.onclose = () => {
      $("status").textContent = "Sem conexão com o coletor. Tentando de novo...";
      setTimeout(connect, 2000);
    };
  };
  index = frames.length - 1;
  render();
  connect();
  return true;
}

try {
  const local = ["127.0.0.1", "localhost"].includes(location.hostname);
  if (!(local && (await startLive()))) await startDemo();
} catch (error) {
  $("mode").textContent = "Não foi possível carregar";
  $("status").textContent = error.message;
}
