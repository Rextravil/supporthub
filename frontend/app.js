/**
 * SupportHub - frontend (JavaScript puro, sem framework).
 *
 * Toda chamada passa pelo Nginx (API Gateway), que encaminha para:
 *   /api/kb/...     -> kb-service
 *   /api/chat       -> chatbot-service
 *   /api/tickets... -> ticket-service
 */

// ---------------- Utilidades ----------------
const $ = (sel) => document.querySelector(sel);

/** Escapa HTML para evitar XSS ao exibir texto vindo da API. */
function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

/** fetch com JSON e mensagem de erro legível. */
async function api(path, options = {}) {
  const resp = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!resp.ok) {
    let detail = resp.statusText;
    try { detail = JSON.stringify((await resp.json()).detail); } catch (_) { /* sem corpo */ }
    throw new Error(`Erro ${resp.status}: ${detail}`);
  }
  return resp.status === 204 ? null : resp.json();
}

const STATUS_LABEL = {
  aberto: "Aberto", em_andamento: "Em andamento", aguardando_cliente: "Aguardando cliente",
  resolvido: "Resolvido", fechado: "Fechado",
};
const fmtDate = (iso) => new Date(iso).toLocaleString("pt-BR");

// ---------------- Navegação por abas ----------------
document.querySelectorAll(".tab").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((b) => b.classList.toggle("active", b === btn));
    document.querySelectorAll(".view").forEach((v) =>
      v.classList.toggle("active", v.id === `view-${btn.dataset.view}`));
    if (btn.dataset.view === "agente") loadAgentPanel();
  });
});

// ---------------- Portal de autoatendimento ----------------
async function loadPopularArticles() {
  try {
    const articles = await api("/api/kb/articles");
    renderArticleCards(articles.slice(0, 6).map((a) => ({
      id: a.id, title: a.title, category: a.category, snippet: a.content.slice(0, 120) + "...",
    })), "Artigos mais acessados");
  } catch (err) {
    $("#kb-results").innerHTML = `<p class="error">${esc(err.message)}</p>`;
  }
}

function renderArticleCards(items, heading) {
  $("#kb-article").classList.add("hidden");
  if (!items.length) {
    $("#kb-results").innerHTML = `<p>Nenhum artigo encontrado. <a href="#" data-goto="novo">Abra um chamado</a>.</p>`;
    return;
  }
  $("#kb-results").innerHTML = `<h2>${esc(heading)}</h2>` + items.map((a) => `
    <article class="card" data-id="${a.id}">
      <span class="tag">${esc(a.category)}</span>
      <h3>${esc(a.title)}</h3>
      <p>${esc(a.snippet)}</p>
      ${a.score !== undefined ? `<small>relevância ${(a.score * 100).toFixed(0)}%</small>` : ""}
    </article>`).join("");
}

$("#kb-results").addEventListener("click", (e) => {
  const goto = e.target.closest("[data-goto]");
  if (goto) { e.preventDefault(); document.querySelector(`.tab[data-view="${goto.dataset.goto}"]`).click(); return; }
  const card = e.target.closest(".card");
  if (card) openArticle(card.dataset.id);
});

async function openArticle(id) {
  const a = await api(`/api/kb/articles/${id}`);
  const box = $("#kb-article");
  box.innerHTML = `
    <button class="link" id="kb-back">← voltar</button>
    <span class="tag">${esc(a.category)}</span>
    <h2>${esc(a.title)}</h2>
    <p>${esc(a.content)}</p>
    <div class="feedback">Este artigo ajudou?
      <button data-helpful="true">👍 Sim</button>
      <button data-helpful="false">👎 Não</button>
      <small>${a.views} visualizações</small>
    </div>`;
  box.classList.remove("hidden");
  $("#kb-results").innerHTML = "";
  $("#kb-back").onclick = loadPopularArticles;
  box.querySelectorAll("[data-helpful]").forEach((b) => b.onclick = async () => {
    await api(`/api/kb/articles/${id}/feedback`, {
      method: "POST", body: JSON.stringify({ helpful: b.dataset.helpful === "true" }),
    });
    box.querySelector(".feedback").innerHTML = b.dataset.helpful === "true"
      ? "Obrigado pelo retorno! 🙌"
      : 'Que pena! <a href="#" id="kb-open-ticket">Abra um chamado</a> que a gente resolve.';
    const link = $("#kb-open-ticket");
    if (link) link.onclick = (e) => { e.preventDefault(); document.querySelector('.tab[data-view="novo"]').click(); };
  });
}

$("#kb-search-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const q = $("#kb-q").value.trim();
  if (q.length < 2) return loadPopularArticles();
  try {
    const results = await api(`/api/kb/search?q=${encodeURIComponent(q)}&limit=6`);
    renderArticleCards(results, `Resultados para "${q}"`);
  } catch (err) {
    $("#kb-results").innerHTML = `<p class="error">${esc(err.message)}</p>`;
  }
});

// ---------------- Chat ----------------
let chatSession = sessionStorage.getItem("chatSession");

function addChatBubble(from, text) {
  const div = document.createElement("div");
  div.className = `bubble ${from}`;
  // Converte **negrito** e quebras de linha depois de escapar o HTML
  div.innerHTML = esc(text).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/\n/g, "<br>");
  $("#chat-log").appendChild(div);
  $("#chat-log").scrollTop = $("#chat-log").scrollHeight;
}

addChatBubble("bot", "Olá! Sou o assistente virtual. Pergunte o que precisar.");

$("#chat-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const message = $("#chat-msg").value.trim();
  if (!message) return;
  $("#chat-msg").value = "";
  addChatBubble("user", message);
  try {
    const res = await api("/api/chat", {
      method: "POST",
      body: JSON.stringify({
        session_id: chatSession,
        message,
        customer_name: $("#chat-name").value.trim() || null,
        customer_email: $("#chat-email").value.trim() || null,
      }),
    });
    chatSession = res.session_id;
    sessionStorage.setItem("chatSession", chatSession);
    addChatBubble("bot", res.reply);
  } catch (err) {
    addChatBubble("bot", `⚠️ ${err.message}`);
  }
});

// ---------------- Abrir chamado ----------------
$("#ticket-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const data = Object.fromEntries(new FormData(e.target).entries());
  data.channel = "portal";
  try {
    const t = await api("/api/tickets", { method: "POST", body: JSON.stringify(data) });
    $("#ticket-result").innerHTML = `
      <div class="success">Chamado <strong>#${t.id}</strong> aberto!
      Prioridade definida: <strong>${esc(t.priority)}</strong> ·
      Responsável: <strong>${esc(t.assigned_to || "fila")}</strong>.
      Você receberá a confirmação por e-mail.</div>`;
    e.target.reset();
  } catch (err) {
    $("#ticket-result").innerHTML = `<p class="error">${esc(err.message)}</p>`;
  }
});

// ---------------- Painel do agente ----------------
async function loadAgentPanel() {
  try {
    const stats = await api("/api/tickets/stats");
    const s = stats.by_status;
    $("#stats").innerHTML = [
      ["Total", stats.total],
      ["Abertos", s.aberto || 0],
      ["Em andamento", s.em_andamento || 0],
      ["Resolvidos", (s.resolvido || 0) + (s.fechado || 0)],
      ["Urgentes", stats.by_priority.urgente || 0],
    ].map(([label, n]) => `<div class="stat"><span>${n}</span>${label}</div>`).join("");

    const params = new URLSearchParams();
    if ($("#f-status").value) params.set("status", $("#f-status").value);
    if ($("#f-priority").value) params.set("priority", $("#f-priority").value);
    const tickets = await api(`/api/tickets?${params}`);
    $("#tickets-body").innerHTML = tickets.map((t) => `
      <tr data-id="${t.id}">
        <td>${t.id}</td><td>${esc(t.subject)}</td><td>${esc(t.customer_name)}</td>
        <td>${esc(t.channel)}</td><td><span class="prio ${esc(t.priority)}">${esc(t.priority)}</span></td>
        <td>${esc(STATUS_LABEL[t.status] || t.status)}</td><td>${esc(t.assigned_to || "-")}</td>
      </tr>`).join("") || `<tr><td colspan="7">Nenhum chamado.</td></tr>`;
  } catch (err) {
    $("#stats").innerHTML = `<p class="error">${esc(err.message)}</p>`;
  }
}

$("#refresh").onclick = loadAgentPanel;
$("#f-status").onchange = loadAgentPanel;
$("#f-priority").onchange = loadAgentPanel;
$("#tickets-body").addEventListener("click", (e) => {
  const row = e.target.closest("tr[data-id]");
  if (row) openTicket(row.dataset.id);
});

async function openTicket(id) {
  const t = await api(`/api/tickets/${id}`);
  const panel = $("#ticket-detail");
  panel.classList.remove("hidden");
  panel.innerHTML = `
    <h2>#${t.id} · ${esc(t.subject)}</h2>
    <p class="meta">${esc(t.customer_name)} &lt;${esc(t.customer_email)}&gt; · ${esc(t.channel)} · ${fmtDate(t.created_at)}</p>
    <pre class="desc">${esc(t.description)}</pre>
    <label>Status
      <select id="d-status">${Object.entries(STATUS_LABEL).map(([v, l]) =>
        `<option value="${v}" ${v === t.status ? "selected" : ""}>${l}</option>`).join("")}</select>
    </label>
    <h3>Conversa</h3>
    <div class="comments">${t.comments.map((c) => `
      <div class="comment ${c.is_internal ? "internal" : ""}">
        <strong>${esc(c.author)}</strong> <small>${fmtDate(c.created_at)}${c.is_internal ? " · nota interna" : ""}</small>
        <p>${esc(c.body)}</p>
      </div>`).join("") || "<p class='hint'>Sem respostas ainda.</p>"}
    </div>
    <form id="d-comment">
      <textarea name="body" rows="3" placeholder="Responder ao cliente..." required></textarea>
      <label class="inline"><input type="checkbox" name="is_internal"> Nota interna (cliente não vê)</label>
      <button type="submit">Enviar resposta</button>
    </form>`;

  $("#d-status").onchange = async (e) => {
    await api(`/api/tickets/${id}`, { method: "PATCH", body: JSON.stringify({ status: e.target.value }) });
    loadAgentPanel();
  };
  $("#d-comment").onsubmit = async (e) => {
    e.preventDefault();
    const form = new FormData(e.target);
    await api(`/api/tickets/${id}/comments`, {
      method: "POST",
      body: JSON.stringify({
        author: t.assigned_to || "Agente",
        body: form.get("body"),
        is_internal: form.get("is_internal") === "on",
      }),
    });
    openTicket(id);
    loadAgentPanel();
  };
}

loadPopularArticles();
