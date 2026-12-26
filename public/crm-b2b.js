(() => {
  const namespace = document.body.dataset.namespace;
  const resources = {
    crm: [
      ["contacts", "جهات الاتصال"],
      ["deals", "الصفقات"],
      ["pipeline", "خط المبيعات"],
      ["tasks", "المهام"],
      ["notes", "الملاحظات"],
      ["campaigns", "الحملات"],
      ["audit", "سجل التدقيق"],
      ["analytics", "التحليلات"]
    ],
    b2b: [
      ["companies", "الشركات"],
      ["team_members", "أعضاء الفرق"],
      ["subscriptions", "الاشتراكات"],
      ["invoices", "الفواتير"],
      ["api_keys", "مفاتيح API"],
      ["webhooks", "Webhooks"],
      ["usage", "الاستخدام"],
      ["partner_dashboard", "لوحة الشريك"]
    ]
  };
  const fields = {
    contacts: ["name", "email", "phone", "company_id", "status", "source", "tags", "metadata"],
    deals: ["contact_id", "company_id", "title", "stage", "value", "currency", "probability", "owner", "expected_close", "status", "metadata"],
    tasks: ["contact_id", "deal_id", "title", "status", "priority", "due_at", "assignee", "notes"],
    notes: ["contact_id", "deal_id", "content", "author"],
    campaigns: ["name", "status", "channel", "subject", "content", "started_at", "ended_at", "metrics"],
    companies: ["name", "domain", "status", "plan", "metadata"],
    team_members: ["company_id", "name", "email", "role", "status"],
    subscriptions: ["company_id", "plan", "status", "amount", "currency", "billing_cycle", "current_period_start", "current_period_end"],
    invoices: ["company_id", "subscription_id", "invoice_number", "status", "amount", "currency", "due_at", "paid_at"],
    api_keys: ["company_id", "name", "scopes"],
    webhooks: ["name", "url", "events", "active"],
    usage: ["metric", "period", "used"]
  };
  const jsonFields = new Set(["tags", "metadata", "metrics", "scopes", "events"]);
  const tabs = document.getElementById("resource-tabs");
  const panel = document.getElementById("resource-panel");
  const status = document.getElementById("status-text");
  let active = resources[namespace]?.[0]?.[0] || "";

  function authHeaders() {
    const secret = sessionStorage.getItem("crm_admin_secret") || window.prompt("CRM_ADMIN_SECRET:");
    const companyId = sessionStorage.getItem("crm_company_id") || window.prompt("Company UUID:");
    if (!secret || !companyId) throw new Error("Authentication required");
    sessionStorage.setItem("crm_admin_secret", secret);
    sessionStorage.setItem("crm_company_id", companyId);
    return {
      "Authorization": `Bearer ${secret}`,
      "x-company-id": companyId
    };
  }

  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function formatValue(value) {
    if (value === null || value === undefined || value === "") return "—";
    if (typeof value === "object") return JSON.stringify(value);
    return String(value);
  }

  function renderTabs() {
    tabs.innerHTML = resources[namespace]
      .map(([key, label]) => `<button type="button" class="tab-btn${active === key ? " active" : ""}" data-resource="${key}">${escapeHtml(label)}</button>`)
      .join("");
    tabs.querySelectorAll("[data-resource]").forEach((button) => {
      button.addEventListener("click", () => {
        active = button.dataset.resource;
        renderTabs();
        loadResource();
      });
    });
  }

  function renderForm() {
    if (!fields[active]) return "";
    const inputs = fields[active].map((field) => {
      const type = ["due_at", "started_at", "ended_at", "current_period_start", "current_period_end", "paid_at"].includes(field)
        ? "datetime-local"
        : ["expected_close"].includes(field)
          ? "date"
          : ["value", "probability", "amount"].includes(field)
            ? "number"
            : "text";
      return `
        <label>
          <span>${escapeHtml(field)}</span>
          <input class="input-control" name="${escapeHtml(field)}" type="${type}" ${jsonFields.has(field) ? 'placeholder=\'["value"]\' ' : ""} />
        </label>`;
    }).join("");
    return `
      <form id="create-form" class="resource-form">
        ${inputs}
        <button type="submit" class="btn btn-primary">إنشاء</button>
      </form>`;
  }

  function renderTable(items) {
    if (!items.length) return `<div class="state-box">لا توجد بيانات بعد.</div>`;
    const columns = Array.from(new Set(items.flatMap((item) => Object.keys(item))));
    return `
      <div class="table-wrap">
        <table>
          <thead><tr>${columns.map((column) => `<th>${escapeHtml(column)}</th>`).join("")}</tr></thead>
          <tbody>${items.map((item) => `<tr>${columns.map((column) => `<td>${escapeHtml(formatValue(item[column]))}</td>`).join("")}</tr>`).join("")}</tbody>
        </table>
      </div>`;
  }

  function renderObject(value) {
    return `<pre class="json-output">${escapeHtml(JSON.stringify(value, null, 2))}</pre>`;
  }

  async function loadResource() {
    status.textContent = "جاري التحميل...";
    panel.innerHTML = "";
    try {
      let endpoint = `/api/${namespace}?resource=${encodeURIComponent(active)}`;
      if (active === "partner_dashboard") {
        const companyId = window.prompt("أدخل UUID للشركة:");
        if (!companyId) {
          status.textContent = "لم يتم تحديد شركة.";
          return;
        }
        endpoint += `&company_id=${encodeURIComponent(companyId)}`;
      }
      const response = await fetch(endpoint, { headers: authHeaders() });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "تعذر تحميل البيانات");
      if (active === "analytics") {
        panel.innerHTML = renderObject(data.analytics);
      } else if (active === "pipeline") {
        panel.innerHTML = renderTable(data.pipeline || []);
      } else if (active === "partner_dashboard") {
        panel.innerHTML = renderObject(data.dashboard);
      } else {
        panel.innerHTML = renderForm() + renderTable(data.items || []);
        bindCreateForm();
      }
      status.textContent = "تم التحديث.";
    } catch (error) {
      status.textContent = error.message;
      panel.innerHTML = `<div class="error-text">${escapeHtml(error.message)}</div>`;
    }
  }

  function bindCreateForm() {
    const form = document.getElementById("create-form");
    if (!form) return;
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const payload = {};
      for (const input of form.elements) {
        if (!input.name || !input.value) continue;
        payload[input.name] = jsonFields.has(input.name) ? JSON.parse(input.value) : input.value;
      }
      try {
        const response = await fetch(`/api/${namespace}?resource=${encodeURIComponent(active)}`, {
          method: "POST",
          headers: { "Content-Type": "application/json", ...authHeaders() },
          body: JSON.stringify(payload)
        });
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || "تعذر إنشاء السجل");
        if (active === "api_keys") {
          window.alert(`مفتاح API (يظهر مرة واحدة):\n${data.item.key}`);
        } else if (active === "webhooks") {
          window.alert(`Webhook secret (يظهر مرة واحدة):\n${data.item.secret}`);
        }
        loadResource();
      } catch (error) {
        status.textContent = error.message;
      }
    });
  }

  renderTabs();
  loadResource();
})();
