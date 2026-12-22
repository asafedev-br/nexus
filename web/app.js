import { setupCare } from "./care.js";
import { buildCore, drawCore } from "./core.js";

const METRICS = { cpu: "Processador", memoria: "Memória", disco: "Disco" };
const VISIBLE = 360;
const $ = (id) => document.getElementById(id);

let frames = [];
let events = [];
let index = 0;
let timer = null;
let demo = null;
let step = 10;
let voice = false;
let spoken = "";

buildCore($("core"));

/** Fala o veredito quando ele muda. Só se a pessoa ligar a voz. */
function announce(text) {
  if (!voice || text === spoken || !("speechSynthesis" in window)) return;
  spoken = text;
  speechSynthesis.cancel();
  const phrase = new SpeechSynthesisUtterance(text);
  phrase.lang = "pt-BR";
  speechSynthesis.speak(phrase);
}

$("voice").onclick = () => {
  voice = !voice;
  $("voice").textContent = voice ? "Voz ligada" : "Voz desligada";
  $("voice").setAttribute("aria-pressed", String(voice));
  spoken = "";
  if (voice) announce($("headline").textContent);
  else speechSynthesis?.cancel();
};

for (const [key, name] of Object.entries(METRICS)) {
  $("charts").insertAdjacentHTML(
    "beforeend",
    `<figure id="${key}"><figcaption><h3>${name}</h3><strong></strong><span class="usual"></span></figcaption>
     <div class="plot"><span class="y top">100%</span><span class="y mid">50%</span><span class="y bottom">0%</span>
     <svg viewBox="0 0 ${VISIBLE - 1} 100" preserveAspectRatio="none" role="img"></svg></div>
     <div class="times"></div></figure>`,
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

const minutes = (s) => (s < 90 ? `${Math.round(s)} s` : `${Math.round(s / 60)} min`);
const RANK = { limite: 3, desvio: 2, tendencia: 1 };

/** O normal é um rio ao fundo; a leitura corre por cima e muda de cor quando sai dele. */
function chart(key, shown) {
  const figure = $(key);
  const points = shown.map((f) => f.metrics[key]);
  const y = (v) => (98 - v * 0.96).toFixed(2);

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

  // Trechos anormais: o fundo aquece e a própria linha fica laranja.
  const spans = [];
  points.forEach((p, i) => {
    if (!p.abnormal) return;
    const last = spans.at(-1);
    if (last && last[1] === i - 1) last[1] = i;
    else spans.push([i, i]);
  });
  const heat = spans.map(([a, b]) => `<rect class="heat" x="${a}" y="0" width="${Math.max(1, b - a)}" height="100"/>`).join("");
  const line = (from, to, className) => `<polyline class="${className}" points="${points.slice(from, to + 1).map((p, i) => `${from + i},${y(p.value)}`).join(" ")}"/>`;

  const svg = figure.querySelector("svg");
  svg.innerHTML =
    `${heat}<line class="rule" x1="0" x2="${VISIBLE}" y1="50" y2="50"/>${bands.join("")}` +
    line(0, points.length - 1, "value") + spans.map(([a, b]) => line(a, b, "value hot")).join("");

  const now = points.at(-1);
  figure.classList.toggle("abnormal", Boolean(now?.abnormal));
  figure.querySelector("strong").textContent = now ? `${Math.round(now.value)}%` : "";
  figure.querySelector(".usual").textContent = !now || now.low === null ? "aprendendo o seu normal" : `seu normal: ${Math.round(now.low)} a ${Math.round(now.high)}%`;
  svg.setAttribute("aria-label", `${METRICS[key]}: ${now ? Math.round(now.value) : 0}%${now?.abnormal ? ", fora do normal" : ""}`);

  // Eixo do tempo: a janela inteira sempre representa VISIBLE leituras.
  const times = figure.querySelector(".times");
  times.replaceChildren(
    ...[0, 0.25, 0.5, 0.75, 1].map((share) => {
      const i = Math.round(share * (VISIBLE - 1));
      const span = document.createElement("span");
      span.textContent = clock(shown[0].t + i * step);
      return span;
    }),
  );
}

function el(tag, text, className) {
  const node = document.createElement(tag);
  node.textContent = text;
  if (className) node.className = className;
  return node;
}

/** Um cartão por métrica e tipo de problema atual: os episódios simultâneos viram um só. */
function group(t) {
  const started = events.filter((e) => e.start <= t).sort((a, b) => a.start - b.start);
  const groups = [];
  for (const e of started) {
    const end = e.end ?? Infinity;
    // Um episódio que começa quando o outro termina (ou durante) é o mesmo problema.
    const same = groups.find((g) => g.metric === e.metric && g.until >= e.start);
    if (same) {
      same.parts.push(e);
      same.until = Math.max(same.until, end);
      if (RANK[e.kind] > RANK[same.main.kind]) same.main = e;
    } else groups.push({ metric: e.metric, until: end, main: e, parts: [e] });
  }
  for (const g of groups) g.open = g.until > t;
  return groups.sort((a, b) => Number(b.open) - Number(a.open) || b.main.start - a.main.start);
}

function jumpTo(start) {
  pause();
  // Um pouco depois do começo, para o episódio já aparecer.
  index = Math.min(frames.length - 1, frames.findIndex((f) => f.t >= start) + 12);
  $("scrub").value = index;
  render();
}

function render() {
  $("scrub").style.setProperty("--done", `${(index / Math.max(1, frames.length - 1)) * 100}%`);
  const shown = frames.slice(Math.max(0, index + 1 - VISIBLE), index + 1);
  const frame = shown.at(-1);
  if (!frame) return;
  if (!demo && shown.length > 1) step = (frame.t - shown[0].t) / (shown.length - 1);
  for (const key of Object.keys(METRICS)) chart(key, shown);
  $("clock").textContent = clock(frame.t);

  const groups = group(frame.t);
  const active = groups.filter((g) => g.open).sort((a, b) => RANK[b.main.kind] - RANK[a.main.kind]);
  // A métrica com problema sobe e cresce; as outras ficam como faixas.
  const focus = active[0]?.metric ?? null;
  $("charts").classList.toggle("split", Boolean(focus));
  for (const key of Object.keys(METRICS)) {
    $(key).classList.toggle("focus", key === focus);
    $(key).style.order = key === focus ? 0 : 1;
  }

  const top = active[0];
  drawCore($("core"), frame.metrics, focus, METRICS, frame.processes ?? []);
  document.body.classList.toggle("alarm", Boolean(top));
  $("temp").hidden = frame.temperatura == null;
  $("temp").textContent = `temperatura: ${Math.round(frame.temperatura)} °C`;
  document.querySelector(".verdict").classList.toggle("bad", Boolean(top));
  $("headline").textContent = top ? top.main.title : "Tudo dentro do normal";
  $("advice").textContent = top ? `${top.main.explanation} ${top.main.action}` : "Nenhum programa fugindo do costume.";

  // A voz só anuncia o título, e não repete enquanto o problema for o mesmo.
  if (!timer || top) announce($("headline").textContent);

  const list = $("events");
  list.replaceChildren();
  if (groups.length === 0) list.append(el("li", "Nada fora do normal até aqui.", "empty"));
  for (const g of groups) {
    const item = el("li", "", g.open ? "open" : "closed");
    const title = el("h3", "");
    const jump = el("button", g.main.title, "jump");
    jump.type = "button";
    jump.title = "Ver o momento no gráfico";
    jump.disabled = !demo;
    jump.onclick = () => jumpTo(g.main.start);
    title.append(jump);
    const when = g.open ? `há ${minutes(frame.t - g.parts[0].start)}` : `resolvido, durou ${minutes(g.until - g.parts[0].start)}`;
    item.append(title, el("time", `${clock(g.parts[0].start)} · ${when}`));
    // O aviso principal já está explicado no alto da página.
    if (g !== top) item.append(el("p", g.main.explanation));
    list.append(item);
  }

  const rows = [...frame.processes].sort((a, b) => b.cpu + b.memory - (a.cpu + a.memory)).slice(0, 6);
  $("processes").replaceChildren(
    ...rows.map((p) => {
      const row = document.createElement("tr");
      const cpu = el("td", `${Math.round(p.cpu)}%`);
      const memory = el("td", `${Math.round(p.memory)}%`);
      cpu.style.setProperty("--share", `${Math.min(100, p.cpu)}%`);
      memory.style.setProperty("--share", `${Math.min(100, p.memory)}%`);
      row.append(el("th", p.name), cpu, memory);
      return row;
    }),
  );
}

/** Marcas na linha do tempo onde houve aviso. */
function marks() {
  const total = frames.at(-1).t - frames[0].t || 1;
  $("marks").replaceChildren(
    ...events.map((e) => {
      const mark = document.createElement("i");
      mark.style.left = `${(e.start / total) * 100}%`;
      mark.style.width = `${(((e.end ?? frames.at(-1).t) - e.start) / total) * 100}%`;
      return mark;
    }),
  );
}

/** Na demonstração, arrastar sobre qualquer gráfico leva a página inteira para aquele instante. */
function travel(event) {
  if (!demo || !(event.buttons & 1)) return;
  const svg = event.target.closest(".plot")?.querySelector("svg");
  if (!svg) return;
  const { left, width } = svg.getBoundingClientRect();
  pause();
  index = Math.max(0, Math.min(frames.length - 1, Math.round(((event.clientX - left) / width) * (VISIBLE - 1))));
  $("scrub").value = index;
  render();
}
$("charts").addEventListener("pointerdown", travel);
$("charts").addEventListener("pointermove", travel);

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
  marks();
  for (const b of $("scenarios").children) b.setAttribute("aria-pressed", String(b.dataset.name === name));
  history.replaceState(null, "", `#${name}`);
  render();
}

async function startDemo() {
  const response = await fetch("demo.json");
  if (!response.ok) throw new Error("demo.json não encontrado; rode: nexus demo");
  demo = await response.json();
  $("mode").textContent = "Demonstração: uma hora simulada";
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
  const care = await fetch("care.json");
  if (care.ok) setupCare(await care.json());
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
  setupCare();
  return true;
}

try {
  const local = ["127.0.0.1", "localhost"].includes(location.hostname);
  if (!(local && (await startLive()))) await startDemo();
} catch (error) {
  $("mode").textContent = "Não foi possível carregar";
  $("status").textContent = error.message;
}
