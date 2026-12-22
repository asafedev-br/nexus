// Aviso de versão nova embaixo e a tela de novidades depois de atualizar.
const $ = (id) => document.getElementById(id);
const post = (url) => fetch(url, { method: "POST", headers: { "x-nexus": "painel" } });
let later = false;

async function check() {
  const response = await fetch("api/update").catch(() => null);
  if (!response?.ok) return; // demonstração: não há o que atualizar
  const state = await response.json();
  if (state.news.items.length && !$("news").open && !$("news").dataset.done) {
    $("news-title").textContent = `Novidades do NEXUS ${state.news.version}`;
    $("news-list").replaceChildren(...state.news.items.map((item) => {
      const li = document.createElement("li");
      const title = document.createElement("b");
      title.textContent = item.title;
      li.append(title, ` ${item.text}`);
      return li;
    }));
    $("news").showModal();
  }
  if (state.available && !later) {
    $("update-text").textContent = `Nova atualização: NEXUS ${state.available}. Quer atualizar?`;
    $("update-bar").hidden = false;
    return;
  }
  // A versão nova é baixada depois que o app abre: olha de novo por alguns minutos.
  if (!later && performance.now() < 10 * 60 * 1000) setTimeout(check, 15000);
}

$("update-later").onclick = () => {
  later = true;
  $("update-bar").hidden = true;
};
$("update-now").onclick = async () => {
  const response = await post("api/update").catch(() => null);
  if (!response?.ok) {
    const data = await response?.json().catch(() => ({}));
    $("update-text").textContent = `Não deu certo: ${data?.detail ?? "o NEXUS não respondeu"}.`;
    return;
  }
  $("update-text").textContent = "Instalando. O NEXUS vai fechar e abrir de novo em alguns segundos.";
  $("update-now").hidden = $("update-later").hidden = true;
};
$("news").addEventListener("close", () => {
  $("news").dataset.done = "1";
  post("api/news/seen");
});
$("news-ok").onclick = () => $("news").close();

check();
