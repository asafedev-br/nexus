// Desenhos das ferramentas. Cada um é montado uma vez; a única animação é a entrada.
const NS = "http://www.w3.org/2000/svg";

function svg(tag, attrs = {}, ...children) {
  const node = document.createElementNS(NS, tag);
  for (const [name, value] of Object.entries(attrs)) node.setAttribute(name, value);
  node.append(...children);
  return node;
}
const text = (x, y, cls, content) => svg("text", { x, y, class: cls }, content);
const div = (cls, ...children) => {
  const node = document.createElement("div");
  node.className = cls;
  node.append(...children);
  return node;
};

/** Anel com marcas, como o do diagnóstico. `part` vai de 0 a 1. */
export function gauge(part, big, label, level = "") {
  const clamped = Math.max(0, Math.min(1, part || 0));
  const arc = svg("circle", { cx: 70, cy: 70, r: 52, class: "g-arc", pathLength: 100, "stroke-dasharray": "100 100", "stroke-dashoffset": 100 - 100 * clamped });
  return svg("svg", { viewBox: "0 0 140 164", class: `dial ${level}`, role: "img", "aria-label": `${label}: ${big}` },
    svg("circle", { cx: 70, cy: 70, r: 64, class: "g-ticks", pathLength: 100 }),
    svg("circle", { cx: 70, cy: 70, r: 52, class: "g-track" }),
    arc,
    text(70, 76, "g-value", String(big)),
    text(70, 156, "g-name", label));
}

/** Barras horizontais proporcionais ao maior valor. */
function bars(items) {
  const top = Math.max(...items.map((i) => i.value), 1);
  return svg("svg", { viewBox: `0 0 600 ${items.length * 26}`, class: "chart-bars", role: "img", "aria-label": "Gráfico de barras" },
    ...items.flatMap((item, n) => [
      text(196, n * 26 + 17, "g-name end", item.label.length > 28 ? `${item.label.slice(0, 27)}…` : item.label),
      svg("rect", { x: 206, y: n * 26 + 6, width: Math.max(2, (300 * item.value) / top), height: 14, class: item.level || "" }),
      text(514, n * 26 + 17, "g-name", item.text),
    ]));
}

const gb = (bytes) => bytes >= 1024 ** 3 ? `${(bytes / 1024 ** 3).toFixed(1).replace(".", ",")} GB` : `${Math.round(bytes / 1024 ** 2)} MB`;
const count = (rows, level) => rows.filter((r) => r.level === level).length;

const DRAW = {
  saude: (rows) => rows.map((r) => r.life == null
    ? gauge(r.level === "ok" ? 1 : 0.3, r.level === "ok" ? "OK" : "!", r.label.slice(0, 18), r.level)
    : gauge(r.life / 100, `${r.life}%`, r.label.slice(0, 18), r.level)),
  otimizar: (rows) => rows.map((r) => gauge(r.used / 100, `${r.used}%`, `${r.label} ocupado`, r.used > 90 ? "bad" : "")),
  bateria: (rows) => rows.map((r) => gauge(r.value / 100, `${r.value}%`, r.label, r.level)),
  internet: (rows) => rows.filter((r) => r.gauge && r.value != null).map((r) =>
    gauge(r.value / r.max, `${Math.round(r.value * 10) / 10}`, `${r.gauge} (${r.unit})`, r.unit === "ms" && r.value > r.max / 2 ? "bad" : "")),
  win11: (rows) => [gauge(count(rows, "ok") / rows.length, `${count(rows, "ok")}/${rows.length}`, "requisitos atendidos", count(rows, "bad") ? "bad" : "ok")],
  ajustes: (rows) => [gauge(count(rows, "ok") / rows.length, `${count(rows, "ok")}/${rows.length}`, "já aplicados")],
  corrigir: (rows) => [gauge(1 - Math.min(rows.length, 6) / 6, rows.length, "pontos de atenção", count(rows, "bad") ? "bad" : "")],
  atualizar: (rows) => [gauge(1, rows.length, "para atualizar")],
  drivers: (rows) => [gauge(1, rows.length, "com problema", "bad")],
  novos: (rows) => [gauge(1, rows.length, "drivers novos")],
  boot: (rows) => [bars(rows.map((r) => ({ label: r.when, value: r.value, text: `${r.value} s`, level: r.level })))],
  desinstalar: (rows) => [bars(rows.filter((r) => r.size).sort((a, b) => b.size - a.size).slice(0, 8).map((r) => ({ label: r.label, value: r.size, text: gb(r.size) })))],
  duplicados: (rows) => {
    const spare = new Map();
    for (const r of rows) spare.set(r.badge, (spare.get(r.badge) ?? []).concat(r.size));
    const free = [...spare.values()].reduce((sum, sizes) => sum + sizes.slice(1).reduce((a, b) => a + b, 0), 0);
    return [gauge(1, gb(free), "dá para liberar"), gauge(1, spare.size, "grupos repetidos")];
  },
  benchmark: (rows) => rows.filter((r) => r.badge).map((r) => gauge(Number(r.badge) / 2000, r.badge, r.label)),
};

export function visual(tool, rows) {
  const parts = DRAW[tool]?.(rows);
  return parts?.length ? div("visual", ...parts) : null;
}
