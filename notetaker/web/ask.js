// Ask panel client: instant search on Enter, AI answer on button.
(function () {
  const q = document.getElementById("q");
  const askBtn = document.getElementById("ask");
  const answerEl = document.getElementById("answer");
  const resultsEl = document.getElementById("results");

  function esc(s) {
    return (s || "").replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
  }

  // Minimal rendering: escape, **bold**, [source:xxx] -> tag, newlines kept (pre-wrap).
  function renderAnswer(text) {
    let h = esc(text);
    h = h.replace(/\[source:[^\]]+\]/g, (m) => `<span class="src">${m.replace(/[\[\]]/g, "")}</span>`);
    h = h.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    return h;
  }

  async function post(path, body) {
    const r = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    return r.json();
  }

  async function search() {
    const query = q.value.trim();
    if (!query) return;
    resultsEl.innerHTML = '<p class="spinner">检索中…</p>';
    answerEl.innerHTML = "";
    const data = await post("/search", { query });
    if (data.error) { resultsEl.innerHTML = `<p class="err">${esc(data.error)}</p>`; return; }
    const hits = data.results || [];
    if (!hits.length) { resultsEl.innerHTML = "<p class='spinner'>没有找到相关会议片段。</p>"; return; }
    resultsEl.innerHTML =
      "<h2>相关会议片段</h2>" +
      hits.map((h) => {
        const sim = h.similarity != null ? (h.similarity * 100).toFixed(0) + "%" : "";
        const snip = esc((h.matches || []).join(" … ")).slice(0, 400);
        return `<div class="hit"><span class="sim">${sim}</span>` +
               `<div class="title">${esc(h.title || h.id || "")}</div>` +
               `<div class="snippet">${snip}</div></div>`;
      }).join("");
  }

  async function ask() {
    const question = q.value.trim();
    if (!question) return;
    askBtn.disabled = true;
    answerEl.innerHTML = '<span class="spinner">AI 正在跨会议作答…（可能要十几秒）</span>';
    resultsEl.innerHTML = "";
    try {
      const data = await post("/ask", { question });
      if (data.error) { answerEl.innerHTML = `<span class="err">${esc(data.error)}</span>`; }
      else { answerEl.innerHTML = renderAnswer(data.answer || "(没有答案)"); }
    } catch (e) {
      answerEl.innerHTML = `<span class="err">请求失败:${esc(String(e))}</span>`;
    } finally {
      askBtn.disabled = false;
      search(); // also show the underlying snippets for transparency
    }
  }

  q.addEventListener("keydown", (e) => { if (e.key === "Enter") search(); });
  askBtn.addEventListener("click", ask);
})();
