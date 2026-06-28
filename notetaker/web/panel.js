// Live panel client. Connects to the local WebSocket, renders the two-track
// transcript and the running summary, and auto-reconnects.
(function () {
  const linesEl = document.getElementById("lines");
  const summaryEl = document.getElementById("summary-body");
  const statusEl = document.getElementById("status");
  const connEl = document.getElementById("conn");

  function appendSegment(ev) {
    const div = document.createElement("div");
    div.className = "line " + (ev.track === "you" ? "you" : "others");
    div.innerHTML = '<span class="tag">[' + ev.track + "]</span>";
    div.appendChild(document.createTextNode(ev.text));
    linesEl.appendChild(div);
    // autoscroll if near the bottom
    const sec = linesEl.parentElement;
    sec.scrollTop = sec.scrollHeight;
  }

  function setSummary(text) {
    summaryEl.textContent = text && text.length ? text : "—";
  }

  function handle(ev) {
    if (ev.type === "state") {
      linesEl.innerHTML = "";
      (ev.segments || []).forEach(appendSegment);
      setSummary(ev.summary);
    } else if (ev.type === "segment") {
      appendSegment(ev);
    } else if (ev.type === "summary") {
      setSummary(ev.text);
    }
  }

  function connect() {
    const ws = new WebSocket("ws://" + location.host + "/ws");
    ws.onopen = () => { statusEl.classList.add("live"); connEl.textContent = "live"; };
    ws.onmessage = (m) => handle(JSON.parse(m.data));
    ws.onclose = () => {
      statusEl.classList.remove("live");
      connEl.textContent = "reconnecting…";
      setTimeout(connect, 1500);
    };
    ws.onerror = () => ws.close();
  }
  connect();
})();
