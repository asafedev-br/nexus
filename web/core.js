// Núcleo do painel: três arcos concêntricos com a faixa do normal e a leitura de cada métrica.
const RADII = { cpu: 168, memoria: 138, disco: 108 };
const START = 135; // graus; o arco cobre 270
const SWEEP = 270;

const point = (r, degrees) => {
  const a = (degrees * Math.PI) / 180;
  return `${(r * Math.cos(a)).toFixed(2)} ${(r * Math.sin(a)).toFixed(2)}`;
};

/** Trecho do arco entre duas porcentagens. */
export function arc(r, from, to) {
  const a = START + (SWEEP * from) / 100;
  const b = START + (SWEEP * Math.max(to, from + 0.2)) / 100;
  return `M${point(r, a)}A${r} ${r} 0 ${b - a > 180 ? 1 : 0} 1 ${point(r, b)}`;
}

/** Anel de marcas, como o bisel de um instrumento. */
function ticks(r, count, length, every) {
  let d = "";
  for (let i = 0; i < count; i++) {
    const degrees = (360 / count) * i;
    d += `M${point(r, degrees)}L${point(r + (i % every ? length : length * 2.2), degrees)}`;
  }
  return d;
}

export function buildCore(svg) {
  svg.setAttribute("viewBox", "-330 -220 660 440");
  const rings = Object.entries(RADII)
    .map(([key, r]) => `<g class="ring" data-metric="${key}"><path class="track" d="${arc(r, 0, 100)}"/><path class="normal"/><path class="level"/><circle class="tip" r="5"/></g>`)
    .join("");
  svg.innerHTML =
    `<path class="bezel spin" d="${ticks(196, 144, 5, 12)}"/>` +
    `<circle class="orbit spin back" r="186" pathLength="360" stroke-dasharray="64 26 8 82 40 140"/>` +
    rings +
    `<circle class="orbit spin" r="86" pathLength="360" stroke-dasharray="120 60 30 150"/>` +
    `<path class="bezel spin back" d="${ticks(72, 60, 4, 5)}"/>` +
    `<circle class="heart" r="62"/>` +
    `<g class="map"></g>` +
    `<text class="core-value" y="6"></text><text class="core-label" y="30"></text>`;
  for (const path of svg.querySelectorAll(".spin")) path.setAttribute("aria-hidden", "true");
}

const SLOTS = [-28, 208, 28, 152, 0, 180]; // graus: direita e esquerda, alternando

/**
 * Mapa dos programas em volta do núcleo: o tamanho do ponto é a memória, o brilho
 * é o processador. Quando há problema, o maior responsável fica em destaque.
 */
function drawMap(group, processes, focus) {
  const weight = (p) => (focus === "cpu" ? p.cpu : p.memory);
  const shown = [...processes].sort((a, b) => weight(b) - weight(a)).slice(0, SLOTS.length);
  group.innerHTML = shown
    .map((p, i) => {
      const degrees = SLOTS[i];
      const right = Math.cos((degrees * Math.PI) / 180) > 0;
      const [x, y] = point(216, degrees).split(" ").map(Number);
      const culprit = i === 0 && (focus === "cpu" || focus === "memoria");
      return (
        `<g class="node${culprit ? " culprit" : ""}">` +
        `<path d="M${point(188, degrees)}L${x} ${y}"/>` +
        `<circle cx="${x}" cy="${y}" r="${(3 + Math.sqrt(p.memory) * 1.3).toFixed(1)}" fill-opacity="${Math.min(1, 0.35 + p.cpu / 40).toFixed(2)}"/>` +
        `<text x="${right ? x + 16 : x - 16}" y="${y + 4}" text-anchor="${right ? "start" : "end"}"></text></g>`
      );
    })
    .join("");
  // Nome de programa vem do computador: entra como texto, nunca como marcação.
  group.querySelectorAll("text").forEach((t, i) => {
    const name = shown[i].name.replace(/\.exe$/i, "");
    t.textContent = name.length > 13 ? `${name.slice(0, 12)}…` : name;
  });
}

/** `metrics` é o quadro atual; `focus` é a métrica com problema, se houver. */
export function drawCore(svg, metrics, focus, names, processes = []) {
  drawMap(svg.querySelector(".map"), processes, focus);
  for (const group of svg.querySelectorAll(".ring")) {
    const key = group.dataset.metric;
    const r = RADII[key];
    const { value, low, high, abnormal } = metrics[key];
    group.classList.toggle("hot", Boolean(abnormal) || key === focus);
    group.querySelector(".level").setAttribute("d", arc(r, 0, value));
    group.querySelector(".normal").setAttribute("d", low === null ? "" : arc(r + 9, low, high));
    const [x, y] = point(r, START + (SWEEP * value) / 100).split(" ");
    group.querySelector(".tip").setAttribute("cx", x);
    group.querySelector(".tip").setAttribute("cy", y);
  }
  const shown = focus ?? "cpu";
  svg.classList.toggle("alarm", Boolean(focus));
  svg.querySelector(".core-value").textContent = `${Math.round(metrics[shown].value)}%`;
  svg.querySelector(".core-label").textContent = names[shown].toUpperCase();
  svg.setAttribute("aria-label", Object.entries(names).map(([k, n]) => `${n} ${Math.round(metrics[k].value)}%`).join(", "));
}
