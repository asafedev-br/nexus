// Benchmark da placa de vídeo: uma cena 3D calculada ponto a ponto. Só desenha enquanto o teste roda.
const SECONDS = 8;
const REFERENCE = 300; // quadros por segundo em 1280x720 que valem 1000 pontos

// Faixas aproximadas, só para dar noção: a nota vale para esta cena, não para um jogo.
const SCALE = [
  [0, "Até 1000", "básica: vídeo, escritório e jogos leves"],
  [1000, "1000 a 3000", "razoável: jogos leves e antigos"],
  [3000, "3000 a 7000", "boa: jogos atuais com ajustes médios"],
  [7000, "7000 ou mais", "forte: jogos atuais com folga"],
];

const VERTEX = "attribute vec2 p; void main() { gl_Position = vec4(p, 0.0, 1.0); }";
// Raymarching de um chip com anéis em órbita: muita conta por ponto, quase nenhuma memória.
const FRAGMENT = `
precision highp float;
uniform float t; uniform vec2 size;
mat2 turn(float a) { return mat2(cos(a), -sin(a), sin(a), cos(a)); }
float box(vec3 p, vec3 b) { vec3 q = abs(p) - b; return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0); }
float ring(vec3 p, float r, float w) { return length(vec2(length(p.xz) - r, p.y)) - w; }
float scene(vec3 p) {
  vec3 q = p; q.xz *= turn(t * 0.6); q.xy *= turn(t * 0.35);
  float d = box(q, vec3(0.75)) - 0.08;
  d = max(d, -(length(q) - 1.02));
  d = min(d, length(q) - 0.42 - 0.04 * sin(12.0 * q.x + t * 3.0) * sin(12.0 * q.y));
  vec3 a = p; a.xy *= turn(t * 0.9); d = min(d, ring(a, 1.55, 0.035));
  vec3 b = p; b.yz *= turn(1.2 - t * 0.7); d = min(d, ring(b, 1.9, 0.025));
  d = min(d, p.y + 1.7);
  return d;
}
float march(vec3 o, vec3 d, int steps) {
  float s = 0.0;
  for (int i = 0; i < 96; i++) {
    if (i >= steps) break;
    float h = scene(o + d * s);
    if (h < 0.001 || s > 14.0) break;
    s += h;
  }
  return s;
}
vec3 normal(vec3 p) {
  vec2 e = vec2(0.002, 0.0);
  return normalize(vec3(scene(p + e.xyy) - scene(p - e.xyy), scene(p + e.yxy) - scene(p - e.yxy), scene(p + e.yyx) - scene(p - e.yyx)));
}
void main() {
  vec2 uv = (gl_FragCoord.xy * 2.0 - size) / size.y;
  vec3 o = vec3(0.0, 0.5, 4.2), d = normalize(vec3(uv, -1.9));
  d.yz *= turn(-0.1);
  vec3 color = vec3(0.008, 0.035, 0.08) + 0.05 * (1.0 - length(uv) * 0.5);
  float s = march(o, d, 96);
  if (s < 14.0) {
    vec3 p = o + d * s, n = normal(p), light = normalize(vec3(0.6, 0.9, 0.5));
    float shade = march(p + n * 0.02, light, 48) < 6.0 ? 0.35 : 1.0;
    float diffuse = max(dot(n, light), 0.0) * shade;
    float rim = pow(1.0 - max(dot(n, -d), 0.0), 3.0);
    vec3 base = p.y < -1.68 ? vec3(0.04, 0.12, 0.24) * (0.7 + 0.3 * step(0.0, sin(p.x * 6.0) * sin(p.z * 6.0))) : vec3(0.07, 0.42, 0.95);
    color = base * (0.18 + diffuse) + vec3(0.45, 0.9, 1.0) * (rim * 0.6 + pow(max(dot(reflect(d, n), light), 0.0), 40.0) * shade);
  }
  gl_FragColor = vec4(color, 1.0);
}`;

function setup(canvas) {
  const gl = canvas.getContext("webgl", { antialias: false, powerPreference: "high-performance" });
  if (!gl) return null;
  const program = gl.createProgram();
  for (const [type, source] of [[gl.VERTEX_SHADER, VERTEX], [gl.FRAGMENT_SHADER, FRAGMENT]]) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    gl.attachShader(program, shader);
  }
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return null;
  gl.useProgram(program);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  const at = gl.getAttribLocation(program, "p");
  gl.enableVertexAttribArray(at);
  gl.vertexAttribPointer(at, 2, gl.FLOAT, false, 0, 0);
  gl.uniform2f(gl.getUniformLocation(program, "size"), canvas.width, canvas.height);
  const info = gl.getExtension("WEBGL_debug_renderer_info");
  const name = info ? gl.getParameter(info.UNMASKED_RENDERER_WEBGL) : "placa de vídeo";
  const time = gl.getUniformLocation(program, "t");
  const pixel = new Uint8Array(4);
  return {
    name: name.replace(/ \(0x[0-9A-F]+\)/i, "").replace(/^ANGLE \([^,]+, (.+?)( Direct3D.*|, [^,]+)?\)$/, "$1"),
    draw(t) {
      gl.uniform1f(time, t);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    },
    // Ler um ponto obriga a placa a terminar: só assim o tempo medido é o dela.
    lost: () => gl.isContextLost(),
    wait: () => gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, pixel),
    end: () => gl.getExtension("WEBGL_lose_context")?.loseContext(),
  };
}

export function gpuBench(root) {
  const el = (tag, props = {}) => Object.assign(document.createElement(tag), props);
  let canvas = el("canvas", { width: 1280, height: 720 });
  const status = el("p", { className: "muted", textContent: "Desenha uma cena 3D por 8 segundos. Feche jogos e vídeos antes." });
  const button = el("button", { type: "button", className: "go", textContent: "Testar a placa de vídeo" });
  const panel = el("section", { className: "panel gpu" });
  const legend = el("ul", { className: "scale" });
  legend.append(...SCALE.map(([, range, meaning]) => {
    const li = el("li");
    li.append(el("b", { textContent: range }), ` ${meaning}`);
    return li;
  }));
  const mark = (points) => {
    const band = SCALE.findLastIndex(([from]) => points >= from);
    [...legend.children].forEach((li, n) => li.classList.toggle("on", n === band));
  };
  const note = el("p", { className: "muted", textContent: "1000 pontos = 300 quadros por segundo nesta cena. Faixas aproximadas." });
  panel.append(canvas, status, button, note, legend);
  try {
    const last = Number(localStorage.getItem("nexus-gpu"));
    if (last) mark(last);
  } catch {
    // sem armazenamento, a legenda fica sem destaque
  }
  root.append(panel);
  let frame = 0;
  let gpu = null;
  const stop = () => { cancelAnimationFrame(frame); gpu?.end(); gpu = null; };

  // A cena parada, de capa: um quadro só.
  const preview = el("canvas", { width: 1280, height: 720 });
  const still = setup(preview);
  if (still) {
    still.draw(2.4);
    canvas.getContext("2d").drawImage(preview, 0, 0);
    still.end();
  }

  button.onclick = () => {
    stop();
    const live = el("canvas", { width: 1280, height: 720 });
    canvas.replaceWith(live);
    canvas = live; // é este que está na tela na próxima vez
    gpu = setup(live);
    if (!gpu) return void (status.textContent = "Este computador não consegue desenhar em 3D aqui.");
    button.disabled = true;
    let frames = 0;
    let busy = 0;
    let batch = 1;
    const start = performance.now();
    const step = () => {
      const elapsed = (performance.now() - start) / 1000;
      const before = performance.now();
      for (let i = 0; i < batch; i++) gpu.draw(elapsed + i * 0.002);
      gpu.wait();
      const spent = performance.now() - before;
      if (gpu.lost()) {
        status.textContent = "A placa de vídeo interrompeu o teste. Nada foi salvo.";
        button.disabled = false;
        return;
      }
      frames += batch;
      busy += spent;
      // Lotes de uns 30 ms: a placa fica cheia e a janela continua respondendo.
      batch = Math.max(1, Math.min(64, Math.round(batch * (30 / Math.max(spent, 1)))));
      const fps = (1000 * frames) / busy;
      status.textContent = `${gpu.name}: ${Math.round(fps)} quadros por segundo, faltam ${Math.max(0, Math.ceil(SECONDS - elapsed))} s`;
      if (elapsed < SECONDS) return void (frame = requestAnimationFrame(step));
      const points = Math.round((1000 * fps) / REFERENCE);
      let before_ = "";
      try {
        const last = localStorage.getItem("nexus-gpu");
        if (last) before_ = ` Antes: ${last}.`;
        localStorage.setItem("nexus-gpu", points);
      } catch {
        // sem armazenamento, não há comparação
      }
      status.textContent = `${gpu.name}: ${points} pontos, ${Math.round(fps)} quadros por segundo em 1280 x 720.${before_}`;
      mark(points);
      button.disabled = false;
      button.textContent = "Testar de novo";
      gpu = null; // o último quadro fica na tela
    };
    frame = requestAnimationFrame(step);
  };
  return stop;
}
