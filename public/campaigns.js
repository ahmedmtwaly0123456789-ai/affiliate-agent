(() => {
  const panel = document.getElementById("campaign-panel");
  const status = document.getElementById("status-text");
  let view = "campaigns";

  function escapeHtml(value) {
    return String(value ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }

  function authHeaders() {
    const secret = sessionStorage.getItem("crm_admin_secret") || window.prompt("CRM_ADMIN_SECRET:");
    if (!secret) throw new Error("Authentication required");
    sessionStorage.setItem("crm_admin_secret", secret);
    return { "Authorization": `Bearer ${secret}` };
  }

  function renderTable(items) {
    if (!items.length) return `<div class="state-box">لا توجد بيانات.</div>`;
    const keys = Array.from(new Set(items.flatMap((item) => Object.keys(item))));
    return `<div class="table-wrap"><table><thead><tr>${keys.map((key) => `<th>${escapeHtml(key)}</th>`).join("")}</tr></thead><tbody>${items.map((item) => `<tr>${keys.map((key) => `<td>${escapeHtml(typeof item[key] === "object" ? JSON.stringify(item[key]) : item[key])}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
  }

  function renderCreateForm() {
    const fields = view === "campaigns"
      ? ["name", "objective", "budget", "channel", "status", "product_ids", "starts_at", "ends_at"]
      : ["target_url", "product_id", "campaign_id", "expires_at"];
    return `<form id="create-form" class="resource-form">${fields.map((field) => `<label><span>${escapeHtml(field)}</span><input class="input-control" name="${escapeHtml(field)}" type="${field.includes("at") ? "datetime-local" : "text"}" /></label>`).join("")}<button type="submit" class="btn btn-primary">إنشاء</button></form>`;
  }

  async function load() {
    status.textContent = "جاري التحميل...";
    try {
      const endpoint = view === "campaigns" ? "/api/campaigns" : "/api/links";
      const response = await fetch(endpoint, { headers: authHeaders() });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "تعذر التحميل");
      panel.innerHTML = renderCreateForm() + renderTable(data.items || []);
      bindCreateForm();
      status.textContent = "تم التحديث.";
    } catch (error) {
      status.textContent = error.message;
      panel.innerHTML = `<div class="error-text">${escapeHtml(error.message)}</div>`;
    }

    function bindCreateForm() {
      const form = document.getElementById("create-form");
      if (!form) return;
      form.addEventListener("submit", async (event) => {
        event.preventDefault();
        const payload = {};
        for (const input of form.elements) {
          if (!input.name || !input.value) continue;
          payload[input.name] = ["budget", "product_ids"].includes(input.name)
            ? input.name === "product_ids" ? input.value.split(",").map((value) => value.trim()).filter(Boolean) : Number(input.value)
            : input.value;
        }
        try {
          const endpoint = view === "campaigns" ? "/api/campaigns" : "/api/links";
          const response = await fetch(endpoint, {
            method: "POST",
            headers: { "Content-Type": "application/json", ...authHeaders() },
            body: JSON.stringify(payload)
          });
          const data = await response.json();
          if (!response.ok) throw new Error(data.error || "تعذر الإنشاء");
          if (view === "links") window.alert(`الرابط المختصر: /go/${data.item.code}`);
          load();
        } catch (error) {
          status.textContent = error.message;
        }
      });
    }
  }

  document.querySelectorAll("[data-view]").forEach((button) => {
    button.addEventListener("click", () => {
      view = button.dataset.view;
      document.querySelectorAll("[data-view]").forEach((item) => item.classList.toggle("active", item === button));
      load();
    });
  });
  load();
})();
