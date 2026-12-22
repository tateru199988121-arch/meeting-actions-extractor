"""不依賴外部資源的會議待辦抽取頁面。"""

HTML = """<!doctype html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>actions：會議待辦抽取</title>
  <style>
    * { box-sizing: border-box; }
    body { margin: 0; background: #f4f6f8; color: #182433;
           font-family: system-ui, sans-serif; line-height: 1.6; }
    main { max-width: 960px; margin: auto; padding: 24px 16px; }
    h1 { font-size: clamp(1.35rem, 4vw, 2rem); }
    form, #result { padding: 20px; background: white; border-radius: 12px;
                      border: 1px solid #d8e0e8; margin: 16px 0; }
    label { display: block; font-weight: 600; margin-bottom: 8px; }
    textarea { width: 100%; min-height: 280px; padding: 12px; resize: vertical;
               font: 16px/1.5 monospace; border: 1px solid #8795a5; border-radius: 6px; }
    input[type="password"] { width: 100%; padding: 8px 12px; margin-bottom: 12px;
                             font: 15px/1.4 monospace; border: 1px solid #8795a5; border-radius: 6px; }
    button { margin-top: 12px; padding: 10px 20px; background: #1857b6; color: white;
             border: 0; border-radius: 6px; font: inherit; cursor: pointer; }
    button:disabled { opacity: .6; cursor: wait; }
    :focus-visible { outline: 3px solid #1678d3; outline-offset: 3px; }
    #message { white-space: pre-wrap; overflow-wrap: anywhere; }
    #message.error { color: #a21d2c; }
    .table-wrap { overflow-x: auto; }
    table { border-collapse: collapse; width: 100%; }
    th, td { text-align: left; vertical-align: top; padding: 10px;
             border-bottom: 1px solid #d8e0e8; overflow-wrap: anywhere; }
    th { background: #eef3f8; }
    td:nth-child(2) { min-width: 10em; }
    li { overflow-wrap: anywhere; }
    @media (max-width: 480px) { form, #result { padding: 12px; } }
  </style>
</head>
<body>
  <main>
    <h1>actions：會議待辦抽取</h1>
    <p>貼上單筆會議紀錄 JSON，送出後查看待辦事項與提醒。</p>
    <form id="extract-form">
      <label for="token">API Token（若伺服器啟用驗證才需填寫）</label>
      <input id="token" type="password" autocomplete="off" placeholder="留空表示未啟用 Token 驗證">
      <label for="record">會議紀錄 JSON</label>
      <textarea id="record" spellcheck="false">{
  "id": "M001",
  "date": "2026-11-02",
  "title": "官網改版週會",
  "attendees": ["王小明", "李佳穎", "陳志豪"],
  "notes": "首頁橫幅確定改用新版設計。李佳穎負責在 11/06 前交付行動版切版。陳志豪下週三前整理舊頁面轉址清單。王小明會再跟法務確認隱私權條款，時間未定。"
}</textarea>
      <button id="submit" type="submit">抽取待辦事項</button>
    </form>
    <p id="message" role="status" aria-live="polite"></p>
    <section id="result" aria-label="抽取結果" hidden>
      <h2>待辦事項</h2>
      <div class="table-wrap">
        <table>
          <thead><tr><th scope="col">owner</th><th scope="col">task</th>
            <th scope="col">due</th><th scope="col">priority</th></tr></thead>
          <tbody id="items"></tbody>
        </table>
      </div>
      <h2>warnings</h2>
      <ul id="warnings"></ul>
    </section>
  </main>
  <script>
    "use strict";
    const form = document.getElementById("extract-form");
    const tokenInput = document.getElementById("token");
    const textarea = document.getElementById("record");
    const button = document.getElementById("submit");
    const message = document.getElementById("message");
    const result = document.getElementById("result");
    const items = document.getElementById("items");
    const warnings = document.getElementById("warnings");

    function showError(text) {
      message.className = "error";
      message.textContent = text;
    }

    function render(data) {
      if (data.items.length === 0) {
        const row = document.createElement("tr");
        const cell = document.createElement("td");
        cell.colSpan = 4;
        cell.textContent = "沒有待辦事項";
        row.appendChild(cell);
        items.appendChild(row);
      }
      for (const item of data.items) {
        const row = document.createElement("tr");
        for (const key of ["owner", "task", "due", "priority"]) {
          const cell = document.createElement("td");
          cell.textContent = item[key] == null ? "—" : String(item[key]);
          row.appendChild(cell);
        }
        items.appendChild(row);
      }
      for (const warning of data.warnings.length ? data.warnings : ["無"]) {
        const entry = document.createElement("li");
        entry.textContent = String(warning);
        warnings.appendChild(entry);
      }
      result.hidden = false;
    }

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      button.disabled = true;
      result.hidden = true;
      items.replaceChildren();
      warnings.replaceChildren();
      message.className = "";
      message.textContent = "抽取中…";
      try {
        const reqHeaders = {"Content-Type": "application/json"};
        if (tokenInput && tokenInput.value.trim()) {
          reqHeaders["Authorization"] = "Bearer " + tokenInput.value.trim();
        }
        const res = await fetch("/extract", {
          method: "POST",
          headers: reqHeaders,
          body: textarea.value
        });
        const text = await res.text();
        let data;
        try {
          data = JSON.parse(text);
        } catch (error) {
          showError(`HTTP ${res.status}：回應不是 JSON`);
          return;
        }
        if (res.status !== 200) {
          const errors = [];
          if (data && Array.isArray(data.errors)) {
            for (const error of data.errors) errors.push(String(error));
          }
          if (data && typeof data.error === "string") errors.push(data.error);
          showError(`HTTP ${res.status}：` + (errors.length ? errors.join("；") : "未知錯誤"));
          return;
        }
        if (!data || !Array.isArray(data.items) || !Array.isArray(data.warnings)) {
          showError(`HTTP ${res.status}：回應格式不正確`);
          return;
        }
        render(data);
        message.textContent = "HTTP 200：抽取完成";
      } catch (error) {
        showError("網路或處理回應時發生錯誤：" + String(error));
      } finally {
        button.disabled = false;
      }
    });
  </script>
</body>
</html>
"""
