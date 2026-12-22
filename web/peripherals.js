// Testes de periféricos, todos no próprio navegador. Devolve a função que desliga tudo.
const el = (tag, props = {}, ...children) => {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
};

export function peripherals(root) {
  const cleanups = [];
  const listen = (target, type, handler, options) => {
    target.addEventListener(type, handler, options);
    cleanups.push(() => target.removeEventListener(type, handler, options));
  };
  const card = (title, ...children) => el("section", { className: "panel probe" }, el("h3", { textContent: title }), ...children);
  const button = (textContent, onclick) => el("button", { type: "button", textContent, onclick });

  // Teclado: cada tecla apertada aparece uma vez e fica.
  const keys = el("p", { className: "keys" });
  const seen = new Set();
  listen(window, "keydown", (e) => {
    if (document.querySelector("dialog[open]") || e.ctrlKey || e.metaKey) return;
    // Só segura a rolagem da página; Tab, botões e campos continuam funcionando.
    if ((e.key === " " || e.key.startsWith("Arrow")) && e.target === document.body) e.preventDefault();
    if (seen.has(e.code)) return;
    seen.add(e.code);
    keys.append(el("kbd", { textContent: e.key === " " ? "Espaço" : e.key.length === 1 ? e.key.toUpperCase() : e.code }));
  });

  const clicks = [0, 0, 0, 0, 0];
  let wheel = 0;
  const mouse = el("p", { textContent: "Clique, clique com o botão direito e role aqui dentro." });
  const pad = el("div", { className: "mousepad" }, mouse);
  const tell = () => (mouse.textContent = `Esquerdo ${clicks[0]}, meio ${clicks[1]}, direito ${clicks[2]}, voltar ${clicks[3]}, avançar ${clicks[4]}, rolagem ${wheel}`);
  pad.onmousedown = (e) => { e.preventDefault(); clicks[e.button]++; tell(); };
  pad.oncontextmenu = (e) => e.preventDefault();
  pad.addEventListener("wheel", (e) => { e.preventDefault(); wheel += Math.sign(e.deltaY); tell(); }, { passive: false });

  const gamepad = el("p", { textContent: "Ligue o controle e aperte um botão." });
  const poll = setInterval(() => {
    const found = [...(navigator.getGamepads?.() ?? [])].find(Boolean);
    if (!found) return;
    const pressed = found.buttons.flatMap((b, i) => (b.pressed ? [i] : []));
    const text = `${found.id.slice(0, 40)}: botões ${pressed.join(", ") || "nenhum"}; eixos ${found.axes.map((a) => a.toFixed(1)).join(" ")}`;
    if (gamepad.textContent !== text) gamepad.textContent = text;
  }, 120);
  cleanups.push(() => clearInterval(poll));

  // Tela: cores chapadas para achar pixel morto.
  const screenTest = button("Testar a tela (cores)", () => {
    const colors = ["#ff0000", "#00ff00", "#0000ff", "#ffffff", "#000000"];
    let i = 0;
    const sheet = el("div", { className: "pixels", tabIndex: 0, title: "Clique para trocar a cor" });
    const close = () => { sheet.remove(); if (document.fullscreenElement) document.exitFullscreen(); };
    sheet.style.background = colors[0];
    sheet.onclick = () => (++i < colors.length ? (sheet.style.background = colors[i]) : close());
    sheet.onkeydown = (e) => e.key === "Escape" && close();
    document.body.append(sheet);
    sheet.focus();
    sheet.requestFullscreen?.().catch(() => {});
    cleanups.push(close);
  });

  let audio = null;
  const beep = (side) => {
    audio ??= new AudioContext();
    const tone = audio.createOscillator();
    const gain = audio.createGain();
    const pan = audio.createStereoPanner();
    pan.pan.value = side;
    gain.gain.value = 0.15;
    tone.frequency.value = 440;
    tone.connect(gain).connect(pan).connect(audio.destination);
    tone.start();
    tone.stop(audio.currentTime + 0.6);
  };
  cleanups.push(() => audio?.close());

  // Microfone e câmera só ligam quando pedidos.
  const note = el("p", { className: "muted" });
  const meter = el("progress", { max: 1, value: 0 });
  const video = el("video", { autoplay: true, muted: true, playsInline: true, hidden: true });
  const streams = [];
  let level = 0;
  let gone = false;
  const open = async (what) => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia(what);
      if (gone) return stream.getTracks().forEach((t) => t.stop());
      streams.push(stream);
      return stream;
    } catch {
      note.textContent = "Não consegui abrir: confira se o aparelho está ligado e a permissão do Windows.";
    }
  };
  const microphone = button("Ligar o microfone", async () => {
    const stream = await open({ audio: true });
    if (!stream) return;
    microphone.disabled = true;
    audio ??= new AudioContext();
    const analyser = audio.createAnalyser();
    audio.createMediaStreamSource(stream).connect(analyser);
    const data = new Uint8Array(analyser.fftSize);
    level = setInterval(() => {
      analyser.getByteTimeDomainData(data);
      meter.value = Math.min(1, Math.max(...data.map((v) => Math.abs(v - 128))) / 64);
    }, 100);
    note.textContent = "Fale: a barra precisa se mexer.";
  });
  const camera = button("Ligar a câmera", async () => {
    const stream = await open({ video: true });
    if (!stream) return;
    camera.disabled = true;
    video.hidden = false;
    video.srcObject = stream;
  });
  cleanups.push(() => {
    gone = true;
    clearInterval(level);
    streams.forEach((s) => s.getTracks().forEach((t) => t.stop()));
  });

  root.append(el("div", { className: "probes" },
    card("Teclado", el("p", { className: "muted", textContent: "Aperte todas as teclas; as que funcionarem aparecem aqui." }), keys),
    card("Mouse", pad),
    card("Controle", gamepad),
    card("Tela e som", screenTest, button("Som à esquerda", () => beep(-1)), button("Som à direita", () => beep(1))),
    card("Microfone", microphone, meter),
    card("Câmera", camera, video, note),
  ));
  return () => cleanups.forEach((fn) => fn());
}
