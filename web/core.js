// Gêmeo do computador: desenho isométrico em SVG, peça por peça. Desenhado uma vez; cada leitura só troca classes e textos.
import { attr, changed } from "./hud.js";

const COS = Math.cos(Math.PI / 6);
/** x vai para baixo e direita, y para baixo e esquerda, z para cima. */
const iso = ([x, y, z]) => [(x - y) * COS, (x + y) / 2 - z];
const xy = (p) => iso(p).map((v) => v.toFixed(1)).join(" ");
const shape = (points, cls) => `<path class="${cls}" d="M${points.map(xy).join("L")}Z"/>`;
const lines = (segments, cls = "ink") => `<path class="${cls}" d="${segments.map((s) => `M${s.map(xy).join("L")}`).join("")}"/>`;

/** As três faces visíveis de uma caixa. */
function box([x, y, z], [a, b, c]) {
  const [X, Y, Z] = [x + a, y + b, z + c];
  return (
    shape([[x, y, Z], [X, y, Z], [X, Y, Z], [x, Y, Z]], "face top") +
    shape([[X, y, z], [X, Y, z], [X, Y, Z], [X, y, Z]], "face right") +
    shape([[x, Y, z], [X, Y, z], [X, Y, Z], [x, Y, Z]], "face left")
  );
}

// Retângulos e círculos deitados em cada um dos três planos.
const onX = (x, y, z, b, c, cls = "ink") => shape([[x, y, z], [x, y + b, z], [x, y + b, z + c], [x, y, z + c]], cls);
const onZ = (z, x, y, a, b, cls = "ink") => shape([[x, y, z], [x + a, y, z], [x + a, y + b, z], [x, y + b, z]], cls);
const round = (r, at, cls = "ink") => shape(Array.from({ length: 24 }, (_, i) => at(Math.cos((i / 12) * Math.PI) * r, Math.sin((i / 12) * Math.PI) * r)), cls);
const blades = (r, at) => lines(Array.from({ length: 7 }, (_, i) => {
  const t = (i / 7) * Math.PI * 2;
  return [at(Math.cos(t) * 5, Math.sin(t) * 5), at(Math.cos(t + 0.7) * r, Math.sin(t + 0.7) * r)];
}));
const range = (n, f) => Array.from({ length: n }, (_, i) => f(i));

const disk = (x, y, z) => box([x, y, z], [70, 34, 12]) + onZ(z + 12, x + 8, y + 6, 40, 22) + lines([[[x + 70, y + 6, z + 6], [x + 70, y + 28, z + 6]]]);

// Cada peça: desenho (em camadas), para onde cada camada vai ao desmontar, ponto da linha de chamada e lugar da legenda.
// A ordem é a de pintura: o que está atrás vem primeiro.
const PARTS = [
  {
    id: "case", name: "Gabinete", label: [-300, -30], anchor: [0, 250, 150],
    layers: [{ out: [-60, 0, 0], art:
      shape([[0, 0, 0], [0, 260, 0], [0, 260, 280], [0, 0, 280]], "face wall") +
      shape([[0, 0, 0], [120, 0, 0], [120, 0, 280], [0, 0, 280]], "face wall back") +
      shape([[0, 0, 0], [120, 0, 0], [120, 260, 0], [0, 260, 0]], "face floor") +
      range(4, (i) => lines([[[20, 0, 40 + i * 18], [84, 0, 40 + i * 18]]])).join("") +
      shape([[24, 0, 168], [52, 0, 168], [52, 0, 250], [24, 0, 250]], "ink") }],
  },
  {
    id: "mb", name: "Placa-mãe", label: [215, -255], anchor: [14, 40, 250],
    layers: [{ out: [-10, 0, 0], art:
      box([6, 16, 78], [8, 188, 186]) +
      onX(14, 74, 174, 74, 72) + onX(14, 146, 144, 34, 112) +
      range(3, (i) => onX(14, 30, 90 + i * 14, 120, 5)).join("") + onX(14, 164, 92, 28, 28) +
      range(7, (i) => onX(14, 28 + i * 6, 240, 3, 14)).join("") +
      lines([[[14, 40, 225], [14, 74, 225]], [[14, 40, 215], [14, 60, 215], [14, 74, 205]], [[14, 150, 106], [14, 164, 106]]]) }],
  },
  {
    id: "psu", name: "Fonte", label: [215, 105], anchor: [105, 90, 30],
    layers: [{ out: [70, 0, -75], art:
      box([10, 34, 4], [95, 112, 54]) +
      round(21, (u, v) => [105, 78 + u, 31 + v]) + round(10, (u, v) => [105, 78 + u, 31 + v]) +
      blades(20, (u, v) => [105, 78 + u, 31 + v]) + onX(105, 112, 18, 22, 22) +
      lines([[[30, 146, 40], [30, 164, 40], [30, 164, 58]], [[40, 146, 40], [40, 170, 40], [40, 170, 58]]]) }],
  },
  {
    id: "gpu", name: "Placa de vídeo", label: [215, 0], anchor: [100, 100, 130],
    layers: [{ out: [150, 0, -12], art:
      box([14, 24, 120], [86, 172, 20]) +
      [68, 150].map((y) => round(33, (u, v) => [57 + u, y + v, 140]) + blades(31, (u, v) => [57 + u, y + v, 140])).join("") +
      lines([[[100, 24, 126], [100, 196, 126]], [[14, 16, 112], [14, 16, 148], [104, 16, 148]]]) }],
  },
  {
    id: "cpu", name: "Processador", label: [215, -165], anchor: [56, 82, 240],
    layers: [
      { out: [45, 0, 30], art: box([14, 92, 190], [7, 40, 40]) + onX(21, 102, 200, 20, 20) },
      { out: [140, 0, 66], art:
        box([24, 82, 180], [32, 60, 60]) +
        range(6, (i) => lines([[[24, 142, 189 + i * 9], [56, 142, 189 + i * 9], [56, 82, 189 + i * 9]]])).join("") +
        onX(56, 82, 180, 60, 60, "face right") +
        round(27, (u, v) => [56, 112 + u, 210 + v]) + blades(25, (u, v) => [56, 112 + u, 210 + v]) + round(6, (u, v) => [56, 112 + u, 210 + v]) },
    ],
  },
  {
    id: "ram", name: "Memória", label: [-300, -125], anchor: [44, 179, 215],
    layers: [{ out: [95, 62, 48], art: [152, 174].map((y) =>
      box([14, y, 146], [30, 7, 108]) + range(4, (i) => onX(44, y + 1.5, 154 + i * 25, 4, 18)).join("")).join("") }],
  },
  {
    id: "disk", name: "Disco", label: [-300, 105], anchor: [40, 248, 74],
    layers: [{ out: [30, 100, -24], art: disk(24, 214, 62) + `<g class="disk2">${disk(24, 214, 96)}</g>` }],
  },
];

// Arestas da frente do gabinete: ficam por cima das peças e somem ao desmontar.
const FRONT = lines([
  [[120, 0, 0], [120, 260, 0], [0, 260, 0]], [[0, 260, 280], [120, 260, 280], [120, 0, 280]],
  [[120, 0, 0], [120, 0, 280]], [[120, 260, 0], [120, 260, 280]],
], "front");

const STATES = {
  normal: "Normal",
  anomalia: "Anomalia: fora do normal, sem defeito confirmado",
  suspeita: "Suspeita: indício, nada confirmado",
  sem: "Sem leitura",
};

const nodes = {};
let picked = null; // escolha da pessoa; sem ela, o gêmeo mostra a peça com problema
let shown = "cpu";
let open = false;
let facts = {};
let sheet = null;
let past = { shown: [], groups: [], clock: String };

const path = (part) => {
  const layer = part.layers.at(-1);
  const [x, y] = iso(part.anchor.map((v, i) => v + (open ? layer.out[i] : 0)));
  const [lx, ly] = part.label;
  const elbow = lx < 0 ? lx + 14 : lx - 14;
  return `M${x.toFixed(1)} ${y.toFixed(1)}L${elbow} ${ly - 4}H${lx < 0 ? lx + 4 : lx - 4}`;
};

function place() {
  for (const part of PARTS) {
    const node = nodes[part.id];
    part.layers.forEach((layer, i) => {
      const [x, y] = open ? iso(layer.out) : [0, 0];
      node.layers[i].style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)`;
    });
    const d = path(part);
    node.leader.setAttribute("d", d);
    node.leader.style.d = `path("${d}")`; // onde o navegador aceita, a linha acompanha a peça
  }
}

/** A grade do piso, como a folha de um desenho técnico. */
function floor() {
  const across = range(11, (i) => [[-140 + i * 40, -100, -90], [-140 + i * 40, 340, -90]]);
  const along = range(12, (i) => [[-140, -100 + i * 40, -90], [260, -100 + i * 40, -90]]);
  return lines([...across, ...along], "grid");
}

function choose(id) {
  picked = id;
  shown = id;
  paint();
}

/** Só o desenho, para a figura pequena do HUD. */
export function miniTwin(group) {
  group.innerHTML = PARTS.map((p) => `<g class="part" data-part="${p.id}">${p.layers.map((l) => l.art).join("")}</g>`).join("") + FRONT;
}

function setOpen(value) {
  open = value;
  const toggle = document.getElementById("explode");
  toggle.textContent = open ? "Montar" : "Desmontar";
  toggle.setAttribute("aria-pressed", String(open));
  document.getElementById("twin").classList.toggle("open", open);
  place();
}

/** Abre a vista grande já desmontada. */
export function openTwin() {
  document.getElementById("bay").showModal();
  // Um quadro depois, para a peça sair do lugar à vista.
  requestAnimationFrame(() => requestAnimationFrame(() => setOpen(true)));
}

export function buildCore(svg, sheetNode, toggle) {
  sheet = sheetNode;
  svg.innerHTML =
    floor() +
    PARTS.map((p) => `<g class="part" data-part="${p.id}" tabindex="0" role="button">${p.layers.map((l) => `<g class="layer">${l.art}</g>`).join("")}</g>`).join("") +
    FRONT +
    PARTS.map((p) => {
      const [x, y] = p.label;
      const anchor = x < 0 ? "end" : "start";
      return `<g class="tag" data-part="${p.id}" aria-hidden="true"><path class="leader"/><text class="tag-name" x="${x}" y="${y}" text-anchor="${anchor}">${p.name}</text><text class="tag-value" x="${x}" y="${y + 19}" text-anchor="${anchor}"></text></g>`;
    }).join("");

  const chips = document.getElementById("chips");
  for (const p of PARTS) {
    const part = svg.querySelector(`.part[data-part="${p.id}"]`);
    const tag = svg.querySelector(`.tag[data-part="${p.id}"]`);
    const chip = document.createElement("button");
    chip.type = "button";
    chip.textContent = p.name;
    chip.onclick = tag.onclick = part.onclick = () => choose(p.id);
    part.onkeydown = (e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), choose(p.id));
    chip.style.order = ["cpu", "ram", "gpu", "disk", "mb", "psu", "case"].indexOf(p.id);
    chips.append(chip);
    nodes[p.id] = { part, tag, chip, layers: [...part.children], leader: tag.querySelector(".leader"), value: tag.querySelector(".tag-value") };
  }
  toggle.onclick = () => setOpen(!open);
  const bay = document.getElementById("bay");
  document.getElementById("close").onclick = () => bay.close();
  bay.addEventListener("close", () => setOpen(false));
  // Em tela estreita as legendas viram botões abaixo do desenho, e o quadro aperta.
  const narrow = matchMedia("(max-width: 640px)");
  const frame = () => svg.setAttribute("viewBox", narrow.matches ? "-292 -330 512 590" : "-405 -328 780 582");
  narrow.addEventListener("change", frame);
  frame();
  place();
}

export function forgetPick() {
  picked = null;
}

const percent = (v) => `${Math.round(v)}%`;

/** Traduz o quadro atual e os avisos abertos em estado, número e texto de cada peça. */
function read(frame, active, hardware) {
  const metric = (key, unit, more) => {
    const { value, low, high, abnormal } = frame.metrics[key];
    const group = active.find((g) => g.metric === key);
    const state = group ? (group.main.kind === "tendencia" ? "suspeita" : "anomalia") : abnormal ? "anomalia" : "normal";
    const usual = low === null ? "O NEXUS ainda está aprendendo o seu normal." : `O seu normal vai de ${Math.round(low)} a ${percent(high)}.`;
    // O aviso principal já está explicado no veredito; a ficha não repete.
    const why = group && group !== active[0] ? `${group.main.explanation} ${group.main.action}` : usual;
    return { state, value: `${percent(value)} ${unit}`, text: [why, ...more].filter(Boolean) };
  };
  const top = (key) => {
    const p = [...(frame.processes ?? [])].sort((a, b) => b[key] - a[key])[0];
    return p && `Quem mais usa agora: ${p.name} (${percent(p[key])}).`;
  };
  const unread = (name) => ({ state: "sem", value: "sem leitura", text: [`O NEXUS não mede ${name}. Se houver defeito aqui, esta tela não tem como saber.`] });
  const temp = frame.temperatura;
  return {
    case: unread("o gabinete"),
    mb: unread("a placa-mãe"),
    psu: unread("a fonte"),
    cpu: metric("cpu", "em uso", [top("cpu"), hardware.cpu && `${hardware.cpu}, ${hardware.cores} núcleos.`, "O Windows não informa a temperatura do processador."]),
    ram: metric("memoria", "ocupada", [top("memory"), `${hardware.memory_gb ? `${hardware.memory_gb} GB no total. ` : ""}A leitura é da memória somada: os dois pentes do desenho são ilustrativos.`]),
    disk: metric("disco", "cheio", [hardware.disks?.map((d) => `${d.name} tem ${d.total_gb} GB no total.`).join(" ")]),
    gpu: temp == null
      ? { state: "sem", value: "sem leitura", text: ["Nenhum sensor de placa de vídeo respondeu nesta leitura.", hardware.gpu && `${hardware.gpu.name}, ${hardware.gpu.memory_gb} GB.`].filter(Boolean) }
      : {
        state: temp >= 80 ? "suspeita" : "normal",
        value: `${Math.round(temp)} °C`,
        text: [temp >= 80 ? "Temperatura alta. Verifique a ventilação e a poeira do gabinete." : "Temperatura tranquila.", hardware.gpu && `${hardware.gpu.name}, ${hardware.gpu.memory_gb} GB.`].filter(Boolean),
      },
  };
}

const write = (node, text) => node.textContent !== text && (node.textContent = text);
const METRIC = { cpu: "cpu", ram: "memoria", disk: "disco" };

/** Histórico da peça escolhida: a linha da última hora e os avisos que ela já teve. */
function history() {
  const metric = METRIC[shown];
  const readings = past.shown.map((f) => (metric ? f.metrics[metric] : shown === "gpu" ? { value: f.temperatura, abnormal: f.temperatura >= 80 } : { value: null }));
  const measured = readings.filter((r) => r.value != null);
  const width = Math.max(1, readings.length - 1);
  let line = "";
  let hot = "";
  readings.forEach((r, i) => {
    if (r.value == null) return;
    const at = `${((i / width) * 359).toFixed(1)} ${(98 - r.value * 0.96).toFixed(1)}`;
    line += `${line ? "L" : "M"}${at}`;
    if (r.abnormal) hot += `${readings[i - 1]?.abnormal ? "L" : "M"}${at}`;
  });
  const box = sheet.querySelector(".history");
  box.querySelector("svg").style.display = measured.length ? "" : "none";
  attr(box.querySelector(".value"), "d", line);
  attr(box.querySelector(".value.hot"), "d", hot);
  const unit = shown === "gpu" ? " °C" : "%";
  const values = measured.map((r) => r.value);
  write(box.querySelector(".range"), measured.length ? `Na última hora: de ${Math.round(Math.min(...values))} a ${Math.round(Math.max(...values))}${unit}.` : "Sem histórico: o NEXUS não mede esta peça.");
  const log = past.groups.filter((g) => g.metric === metric).slice(0, 4).map((g) => `${past.clock(g.parts[0].start)}  ${g.main.title}${g.open ? "" : " (resolvido)"}`);
  if (measured.length && !log.length) log.push("Nenhum aviso nesta peça até aqui.");
  const list = box.querySelector(".log");
  if (changed(list, log.join("\n"))) list.replaceChildren(...log.map((t) => Object.assign(document.createElement("li"), { textContent: t })));
}

function paint() {
  for (const part of PARTS) {
    const { state, value } = facts[part.id];
    const node = nodes[part.id];
    for (const element of [node.part, node.tag, node.chip]) {
      attr(element, "data-state", state);
      element.classList.toggle("picked", part.id === shown);
    }
    write(node.value, value);
    attr(node.part, "aria-label", `${part.name}: ${STATES[state]}. ${value}`);
    attr(node.part, "aria-pressed", part.id === shown);
    attr(node.chip, "aria-current", part.id === shown);
  }
  const fact = facts[shown];
  attr(sheet, "data-state", fact.state);
  write(sheet.querySelector("h2"), PARTS.find((p) => p.id === shown).name);
  write(sheet.querySelector(".state"), STATES[fact.state]);
  write(sheet.querySelector(".reading"), fact.value);
  const body = sheet.querySelector(".body");
  if (body.dataset.text !== fact.text.join("\n")) {
    body.dataset.text = fact.text.join("\n");
    // Nomes de programas vêm do computador: entram como texto, nunca como marcação.
    body.replaceChildren(...fact.text.map((t) => Object.assign(document.createElement("p"), { textContent: t })));
  }
  history();
}

/** `frame` é o quadro atual, `active` os avisos abertos e `hardware` o que o diagnóstico leu do computador. */
export function drawCore(frame, active, hardware, readings) {
  past = readings;
  facts = read(frame, active, hardware);
  nodes.disk.part.classList.toggle("two", (hardware.disks?.length ?? 0) > 1);
  const metricPart = { cpu: "cpu", memoria: "ram", disco: "disk" }[active[0]?.metric];
  shown = picked ?? metricPart ?? (facts.gpu.state === "suspeita" ? "gpu" : "cpu");
  paint();
  const worst = PARTS.find((p) => ["anomalia", "suspeita"].includes(facts[p.id].state) && p.id === (metricPart ?? "gpu"));
  return { facts, alert: worst?.name, alertState: worst && facts[worst.id].state };
}
