// HUD do monitor: núcleo segmentado, painéis em cunha, relógio, discos e régua. SVG parado: só muda quando chega leitura.
import { miniTwin } from "./core.js";

const $ = (id) => document.getElementById(id);
const point = (r, deg) => [r * Math.cos((deg * Math.PI) / 180), r * Math.sin((deg * Math.PI) / 180)];
const at = (r, deg) => point(r, deg).map((v) => v.toFixed(1)).join(" ");
const arc = (r, from, to) => `M${at(r, from)}A${r} ${r} 0 ${to - from > 180 ? 1 : 0} 1 ${at(r, to)}`;
const many = (n, f) => Array.from({ length: n }, (_, i) => f(i)).join("");
const percent = (v) => `${Math.round(v)}%`;
const short = (name, max) => (name.length > max ? `${name.slice(0, max - 1)}…` : name);

const RINGS = [["cpu", "CPU", 170, 15], ["memoria", "Memória", 146, 13], ["disco", "Disco", 123, 11]];
const START = 135;
const SWEEP = 270;
const SEGMENTS = 54;
const HISTORY = 180;

// Cada cunha: centro na tela larga, ângulos, e o retângulo que a substitui no celular.
const WEDGES = {
  diag: { wide: [-322, 0], angles: [144, 216], narrow: [0, 494, 440, 360] },
  temp: { wide: [306, -92], angles: [-37, -3], narrow: [-113, 752, 214, 132] },
  top: { wide: [306, 92], angles: [3, 37], narrow: [113, 752, 214, 132] },
};

const chamfer = (w, h, c = 16) => {
  const [x, y] = [w / 2, h / 2];
  return `M${-x + c} ${-y}H${x}V${y - c}L${x - c} ${y}H${-x}V${-y + c}Z`;
};

function sector([cx, cy], [a, b]) {
  const p = (r, d) => point(r, d).map((v, i) => (v - [cx, cy][i]).toFixed(1)).join(" ");
  return `M${p(232, a)}L${p(418, a)}A418 418 0 0 1 ${p(418, b)}L${p(232, b)}A232 232 0 0 0 ${p(232, a)}Z`;
}

const text = (cls, y) => `<text class="${cls}" y="${y}"></text>`;
// Ao vivo chega um quadro atrás do outro: só o que mudou é escrito na página.
const set = (node, value) => node.textContent !== value && (node.textContent = value);
export const attr = (node, name, value) => node.getAttribute(name) !== String(value) && node.setAttribute(name, value);
/** Refaz um trecho só quando o conteúdo dele muda. */
export const changed = (node, key) => node.dataset.key !== key && Boolean((node.dataset.key = key) || true);

// Rótulo de cada anel: de onde sai a linha guia e onde fica o nome.
const CALLOUTS = {
  cpu: { from: [170, -120], to: [-118, -256], anchor: "end" },
  memoria: { from: [146, -90], to: [0, -256], anchor: "middle" },
  disco: { from: [123, -60], to: [118, -256], anchor: "start" },
  past: { from: [207, 116], to: [-84, 258], anchor: "end" },
  shares: { from: [96, 70], to: [70, 258], anchor: "start" },
};

function callout(key) {
  const { from, to: [x, y], anchor } = CALLOUTS[key];
  const [ax, ay] = point(...from);
  const up = y < 0;
  const elbow = anchor === "end" ? x + 10 : anchor === "start" ? x - 10 : x;
  const textY = anchor === "middle" ? y - 10 : y + 5;
  return `<g class="callout" data-for="${key}"><path d="M${ax.toFixed(1)} ${ay.toFixed(1)}L${elbow} ${y + (up ? 0 : 0)}${anchor === "middle" ? "" : `H${x + (anchor === "end" ? 4 : -4)}`}"/><circle cx="${ax.toFixed(1)}" cy="${ay.toFixed(1)}" r="3.5"/><text x="${x}" y="${textY}" style="text-anchor:${anchor}"></text></g>`;
}

/** Globo de pontos atrás do núcleo: um único traço, desenhado uma vez. */
function globe(r) {
  let d = "";
  const tilt = (22 * Math.PI) / 180;
  for (let lat = -80; lat <= 80; lat += 8) {
    const a = (lat * Math.PI) / 180;
    const around = Math.max(6, Math.round(64 * Math.cos(a)));
    for (let i = 0; i < around; i++) {
      const b = (i / around) * Math.PI * 2;
      const x = r * Math.cos(a) * Math.sin(b);
      const y0 = -r * Math.sin(a);
      const z0 = r * Math.cos(a) * Math.cos(b);
      const y = y0 * Math.cos(tilt) + z0 * Math.sin(tilt);
      const z = z0 * Math.cos(tilt) - y0 * Math.sin(tilt);
      // Só a face de frente, e sem passar por cima do número do meio.
      if (z > 0 && Math.hypot(x, y) > 108) d += `M${x.toFixed(1)} ${y.toFixed(1)}h0`;
    }
  }
  return `<path class="globe" d="${d}"/>`;
}

export function buildHud(svg, openTwin) {
  const bezel = many(90, (i) => `M${at(190, i * 4)}L${at(i % 5 ? 186 : 182, i * 4)}`);
  const rings = RINGS.map(([key, , r, width]) => {
    const step = SWEEP / SEGMENTS;
    return `<g data-ring="${key}">${many(SEGMENTS, (i) => `<path class="seg" style="stroke-width:${width}px" d="${arc(r, START + i * step, START + i * step + step - 1.3)}"/>`)}<path class="usual-arc"/></g>`;
  }).join("");
  const history = many(HISTORY, (i) => `<path class="past"/>`);
  svg.innerHTML =
    `<g class="core">` +
    globe(246) +
    `<g class="history">${history}</g>` +
    `<path class="bezel" d="${bezel}"/><circle class="hair" r="194"/><circle class="hair" r="107"/>` +
    `<path class="rod" d="${[-90, 0, 180].map((d) => `M${at(216, d)}L${at(232, d)}`).join("")}"/>` +
    [0, 180].map((d) => `<circle class="dot" cx="${point(232, d)[0]}" cy="${point(232, d)[1]}" r="3.5"/>`).join("") +
    rings +
    `<g class="shares"><circle class="share-track" r="96"/>${many(8, (i) => `<path class="share s${i % 2}"><title></title></path>`)}</g>` +
    Object.keys(CALLOUTS).map(callout).join("") +
    `<text class="big" y="6"></text><text class="big-name" y="30"></text><text class="big-usual" y="50"></text>` +
    `</g>` +
    `<g class="wedge w-diag" tabindex="0" role="button" aria-haspopup="dialog"><path class="plate"/>` +
    text("wedge-title", -150) + `<g class="mini iso" transform="translate(32 25) scale(.55)"></g>` + text("wedge-note", 150) + text("wedge-hint", 170) + `</g>` +
    `<g class="wedge w-temp"><path class="plate"/>${text("wedge-title", -34)}${text("wedge-value", 4)}${text("wedge-hint", 30)}<path class="gauge-track" d="M-55 46H55"/><path class="gauge"/></g>` +
    `<g class="wedge w-top"><path class="plate"/>${text("wedge-title", -34)}${text("wedge-value name", 2)}${text("wedge-hint", 28)}<path class="gauge-track" d="M-55 46H55"/><path class="gauge"/></g>`;

  const diag = svg.querySelector(".w-diag");
  miniTwin(diag.querySelector(".mini"));
  set(diag.querySelector(".wedge-title"), "Diagnóstico do PC");
  set(diag.querySelector(".wedge-hint"), "abrir e desmontar");
  diag.onclick = openTwin;
  diag.onkeydown = (e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), openTwin());

  const narrow = matchMedia("(max-width: 900px)");
  const layout = () => {
    svg.setAttribute("viewBox", narrow.matches ? "-232 -290 464 1116" : "-424 -290 848 570");
    for (const [name, w] of Object.entries(WEDGES)) {
      const group = svg.querySelector(`.w-${name}`);
      const [x, y, width, height] = narrow.matches ? w.narrow : [...w.wide];
      group.setAttribute("transform", `translate(${x} ${y})`);
      group.querySelector(".plate").setAttribute("d", narrow.matches ? chamfer(width, height) : sector(w.wide, w.angles));
    }
  };
  narrow.addEventListener("change", layout);
  layout();
}

/** `shown` são as leituras da janela; `focus` a métrica com problema; `twin` o que o gêmeo concluiu. */
export function drawHud(svg, { shown, frame, focus, names, window: size, twin }) {
  const main = focus ?? "cpu";
  const { value, low, high, abnormal } = frame.metrics[main];
  svg.classList.toggle("alarm", Boolean(focus));

  // Anel de fora: a história da métrica principal, uma barra para cada duas leituras.
  const step = size / HISTORY;
  svg.querySelectorAll(".past").forEach((bar, i) => {
    const reading = shown[Math.floor(i * step)]?.metrics[main];
    const degrees = -90 + (i * 360) / HISTORY;
    attr(bar, "d", `M${at(196, degrees)}L${at(reading ? 198 + Math.round(reading.value) * 0.2 : 197, degrees)}`);
    attr(bar, "class", reading ? (reading.abnormal ? "past hot" : "past") : "past empty");
  });

  for (const [key, label, r] of RINGS) {
    const m = frame.metrics[key];
    const group = svg.querySelector(`[data-ring="${key}"]`);
    const hot = Boolean(m.abnormal) || key === focus;
    group.classList.toggle("hot", hot);
    group.querySelectorAll(".seg").forEach((seg, i) => seg.classList.toggle("on", i < Math.round((m.value / 100) * SEGMENTS)));
    attr(group.querySelector(".usual-arc"), "d", m.low === null ? "" : arc(r + 11, START + (SWEEP * m.low) / 100, START + (SWEEP * Math.max(m.high, m.low + 1)) / 100));
    const name = svg.querySelector(`[data-for="${key}"]`);
    set(name.querySelector("text"), `${label} ${percent(m.value)}`);
    name.classList.toggle("hot", hot);
  }

  // Anel de dentro: quanto da memória cada programa ocupa.
  let turn = -90;
  const shares = [...(frame.processes ?? [])].sort((a, b) => b.memory - a.memory).slice(0, 8);
  svg.querySelectorAll(".share").forEach((path, i) => {
    const p = shares[i];
    const from = turn;
    if (p) turn += Math.min(360 - (from + 90), p.memory * 3.6);
    attr(path, "d", p && turn - from > 3 ? arc(96, from, turn - 2) : "");
    set(path.firstChild, p ? `${p.name}: ${percent(p.memory)} da memória` : "");
  });
  set(svg.querySelector('[data-for="past"] text'), "fora: última hora");
  set(svg.querySelector('[data-for="shares"] text'), "dentro: programas");

  set(svg.querySelector(".big"), percent(value));
  set(svg.querySelector(".big-name"), names[main]);
  set(svg.querySelector(".big-usual"), low === null ? "aprendendo" : `normal ${Math.round(low)} a ${percent(high)}`);
  svg.querySelector(".big").classList.toggle("hot", Boolean(abnormal) || Boolean(focus));
  attr(svg, "aria-label", RINGS.map(([k]) => `${names[k]} ${percent(frame.metrics[k].value)}`).join(", "));

  const diag = svg.querySelector(".w-diag");
  for (const part of diag.querySelectorAll(".mini .part")) attr(part, "data-state", twin.facts[part.dataset.part].state);
  diag.classList.toggle("hot", Boolean(twin.alert));
  const note = twin.alert ? `${twin.alert}: ${twin.alertState}` : "Nenhuma peça em alerta";
  set(diag.querySelector(".wedge-note"), note);
  attr(diag, "aria-label", `Diagnóstico do PC. ${note}. Abrir a vista desmontada.`);

  const gauge = (name, title, big, hint, share, hot) => {
    const wedge = svg.querySelector(`.w-${name}`);
    wedge.classList.toggle("hot", hot);
    set(wedge.querySelector(".wedge-title"), title);
    set(wedge.querySelector(".wedge-value"), big);
    wedge.querySelector(".wedge-value").classList.toggle("none", big === "sem leitura");
    set(wedge.querySelector(".wedge-hint"), hint);
    attr(wedge.querySelector(".gauge"), "d", share > 0 ? `M-55 46H${(-55 + Math.min(1, share) * 110).toFixed(1)}` : "");
  };
  const temp = frame.temperatura;
  gauge("temp", "Placa de vídeo", temp == null ? "sem leitura" : `${Math.round(temp)} °C`, temp == null ? "nenhum sensor respondeu" : "temperatura agora", (temp ?? 0) / 100, temp >= 80);
  const key = main === "cpu" ? "cpu" : "memory";
  const top = [...(frame.processes ?? [])].sort((a, b) => b[key] - a[key])[0];
  gauge("top", "Maior consumo", top ? short(top.name.replace(/\.exe$/i, ""), 15) : "sem leitura", top ? `${percent(top[key])} ${key === "cpu" ? "da CPU" : "da memória"}` : "", (top?.[key] ?? 0) / 100, Boolean(focus && focus !== "disco"));
}

/** Relógio e data de verdade; a volta do anel é a parte do dia que já passou, com as horas 0, 6, 12 e 18. */
export function startClock(svg) {
  const hours = [0, 6, 12, 18].map((h) => {
    const [x, y] = point(61, h * 15 - 90);
    return `<text class="dial-hour" x="${x.toFixed(1)}" y="${(y + 3.5).toFixed(1)}">${h}h</text>`;
  }).join("");
  svg.innerHTML = `<circle class="dial-track" r="45"/><path class="dial-day"/>${hours}<text class="dial-time" y="0"></text><text class="dial-date" y="17"></text><text class="dial-hour" y="31"></text>`;
  const tick = () => {
    const now = new Date();
    const day = (now.getHours() * 60 + now.getMinutes()) / 1440;
    attr(svg.querySelector(".dial-day"), "d", arc(45, -90, -90 + Math.max(0.01, day) * 360));
    set(svg.querySelector(".dial-time"), now.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" }));
    set(svg.querySelector(".dial-date"), now.toLocaleDateString("pt-BR", { day: "2-digit", month: "short" }).replace(" de ", " ").replace(".", ""));
    set(svg.querySelector("text:last-of-type"), `${Math.round(day * 100)}% do dia`);
    svg.setAttribute("aria-label", `${now.toLocaleString("pt-BR", { dateStyle: "long", timeStyle: "short" })}. ${Math.round(day * 100)}% do dia já passou.`);
    setTimeout(tick, 60_000 - (Date.now() % 60_000));
  };
  tick();
}

/** Discos, peças e tempo ligado. O disco do sistema usa a leitura do quadro; o resto vem do diagnóstico. */
export function drawMachine(frame, hardware) {
  const disks = hardware.disks?.length ? hardware.disks : [{ name: "Disco do sistema" }];
  const rows = disks.map((d, i) => ({
    name: d.total_gb ? `${d.name} de ${d.total_gb} GB` : d.name,
    used: percent(i === 0 ? frame.metrics.disco.value : d.percent),
    hot: i === 0 && Boolean(frame.metrics.disco.abnormal),
  }));
  if (changed($("disks"), JSON.stringify(rows))) {
    $("disks").replaceChildren(
      ...rows.map((row) => {
        const item = document.createElement("li");
        item.classList.toggle("hot", row.hot);
        const head = document.createElement("span");
        head.textContent = row.name;
        const number = document.createElement("b");
        number.textContent = `${row.used} cheio`;
        const bar = document.createElement("i");
        bar.style.setProperty("--share", row.used);
        item.append(head, number, bar);
        return item;
      }),
    );
  }
  const hours = hardware.uptime_hours;
  const none = "sem leitura";
  const facts = [
    ["Ligado há", hours == null ? none : hours >= 48 ? `${Math.round(hours / 24)} dias` : `${Math.round(hours)} horas`],
    ["Sistema", hardware.os ?? none],
    ["Processador", hardware.cpu ?? none],
    ["Memória", hardware.memory_gb ? `${hardware.memory_gb} GB` : none],
    ["Placa de vídeo", hardware.gpu?.name ?? none],
    ["Abrem com o Windows", hardware.startup ? `${hardware.startup.length} programas` : none],
  ];
  if (changed($("machine"), JSON.stringify(facts))) {
    $("machine").replaceChildren(
      ...facts.flatMap(([k, v]) => [["dt", k], ["dd", v]].map(([tag, t]) => Object.assign(document.createElement(tag), { textContent: t, className: t === none ? "none" : "" }))),
    );
  }
}

/** A régua do topo: números da janela de leituras. Na demonstração, minutos; ao vivo, horários. */
export function drawRuler(start, step, size, simulated) {
  const count = simulated ? 31 : 7;
  const labels = Array.from({ length: count }, (_, i) => {
    const t = start + (i / (count - 1)) * size * step;
    return simulated ? String(Math.round(t / 60)).padStart(2, "0") : new Date(t * 1000).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  });
  set($("unit"), simulated ? "min" : "hora");
  const scale = $("scale");
  scale.classList.toggle("live", !simulated);
  if (scale.children.length !== count) scale.replaceChildren(...labels.map(() => document.createElement("span")));
  labels.forEach((label, i) => set(scale.children[i], label));
}

/** Núcleo das outras telas: um setor numerado e clicável por item. Com `weight`, o setor é proporcional. */
export function drawSectors(svg, items, { count, caption, selected, onPick }) {
  if (changed(svg, JSON.stringify([items, count, caption]))) {
    const total = items.reduce((sum, item) => sum + (item.weight ?? 1), 0) || 1;
    // Fatias muito pequenas ganham um mínimo, para continuarem clicáveis.
    const raw = items.map((item) => Math.max(12, ((item.weight ?? 1) / total) * 360));
    const fit = 360 / (raw.reduce((sum, v) => sum + v, 0) || 360);
    let turn = -90;
    const bezel = many(90, (i) => `M${at(194, i * 4)}L${at(i % 5 ? 188 : 183, i * 4)}`);
    svg.innerHTML =
      `<path class="bezel" d="${bezel}"/><circle class="hair" r="104"/>` +
      (items.length
        ? items.map((item, i) => {
          const step = raw[i] * fit;
          const gap = items.length > 1 ? Math.min(2.4, step / 3) : 0.1;
          const from = turn + gap / 2;
          const to = turn + step - gap / 2;
          turn += step;
          const [x, y] = point(144, (from + to) / 2);
          const large = to - from > 180 ? 1 : 0;
          return `<g class="sector ${item.level}" tabindex="0" role="button"><path class="band" d="M${at(118, from)}L${at(170, from)}A170 170 0 ${large} 1 ${at(170, to)}L${at(118, to)}A118 118 0 ${large} 0 ${at(118, from)}Z"/>${step >= 9 ? `<text x="${x.toFixed(1)}" y="${(y + 5).toFixed(1)}">${i + 1}</text>` : ""}</g>`;
        }).join("")
        : `<circle class="hair" r="144"/>`) +
      `<text class="big" y="10"></text><text class="big-name" y="38"></text>`;
    const big = svg.querySelector(".big");
    big.textContent = count;
    big.classList.toggle("long", String(count).length > 4);
    svg.querySelector(".big-name").textContent = caption;
  }
  svg.querySelectorAll(".sector").forEach((node, i) => {
    attr(node, "aria-label", items[i].title);
    attr(node, "aria-pressed", i === selected);
    node.onclick = () => onPick(i);
    node.onkeydown = (e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), onPick(i));
  });
}

/** Três riscos com a última hora de cada medida e a faixa que ela percorreu. */
export function drawHour(shown, names) {
  const list = $("hour");
  if (!list.children.length) {
    list.innerHTML = RINGS.map(([key]) => `<li data-hour="${key}"><span><b></b><em></em></span><svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><path class="value"/><path class="value hot"/></svg></li>`).join("");
  }
  const width = Math.max(1, shown.length - 1);
  for (const [key] of RINGS) {
    const item = list.querySelector(`[data-hour="${key}"]`);
    let line = "";
    let hot = "";
    let low = 100;
    let high = 0;
    shown.forEach((frame, i) => {
      const { value, abnormal } = frame.metrics[key];
      low = Math.min(low, value);
      high = Math.max(high, value);
      const spot = `${((i / width) * 100).toFixed(1)} ${(96 - value * 0.92).toFixed(1)}`;
      line += `${i ? "L" : "M"}${spot}`;
      if (abnormal) hot += `${shown[i - 1]?.metrics[key].abnormal ? "L" : "M"}${spot}`;
    });
    attr(item.querySelector(".value"), "d", line);
    attr(item.querySelector(".value.hot"), "d", hot);
    set(item.querySelector("b"), names[key]);
    set(item.querySelector("em"), `${Math.round(low)} a ${percent(high)}`);
  }
}
