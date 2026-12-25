(() => {
  const SESSION_KEY = "affiliate_admin_secret";
  const authPanel = document.getElementById("auth-panel");
  const authForm = document.getElementById("auth-form");
  const secretInput = document.getElementById("secret-input");
  const authError = document.getElementById("auth-error");
  const statsView = document.getElementById("stats-view");
  const logoutBtn = document.getElementById("logout-btn");
  const refreshBtn = document.getElementById("refresh-btn");
  const subtitle = document.getElementById("status-subtitle");
  const kpiGrid = document.getElementById("kpi-grid");
  const productsBody = document.getElementById("products-tbody");
  const channelsBody = document.getElementById("channels-tbody");

  function esc(v) {
    return String(v ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
  }

  function showAuth(message = "") {
    authPanel.classList.remove("hidden");
    statsView.classList.add("hidden");
    logoutBtn.classList.add("hidden");
    if (message) {
      authError.textContent = message;
      authError.classList.remove("hidden");
    } else {
      authError.classList.add("hidden");
    }
  }

  function renderStats(data) {
    const t = data.totals || {};
    subtitle.textContent = `التخزين السحابي: ${data.storage} · آخر تحديث: ${new Date(data.generated_at).toLocaleString("ar-EG")}`;

    const kpis = [
      ["إجمالي النقرات", t.clicks ?? 0],
      ["المبيعات المسجّلة", t.conversions ?? 0],
      ["الإيرادات", `$${Number(t.revenue_usd ?? 0).toFixed(2)}`],
      ["معدل التحويل", `${Number(t.conversion_rate_pct ?? 0)}%`],
      ["العائد لكل نقرة (EPC)", `$${Number(t.epc_usd ?? 0).toFixed(3)}`],
      ["المنتجات النشطة", `${t.catalog_active ?? 0}/${t.catalog_total ?? 0}`]
    ];
    kpiGrid.innerHTML = kpis
      .map(([label, value]) => `<div class="kpi-card"><span>${esc(label)}</span><strong>${esc(value)}</strong></div>`)
      .join("");

    const catalog = Array.isArray(data.top_catalog) ? data.top_catalog : [];
    productsBody.innerHTML = catalog.length
      ? catalog
          .map(
            (item) => `
          <tr>
            <td><strong>${esc(item.name)}</strong><br><small>${esc(item.id)}</small></td>
            <td>${esc(item.category)}</td>
            <td>${esc(item.price_display || "—")}</td>
            <td>${Number(item.dynamic_score ?? 1).toFixed(2)}</td>
            <td>${esc(item.clicks ?? 0)}</td>
          </tr>`
          )
          .join("")
      : `<tr><td colspan="5">لا توجد منتجات نشطة.</td></tr>`;

    const channelEntries = Object.entries(data.clicks_by_channel || {}).sort((a, b) => b[1] - a[1]);
    const totalClicks = Number(t.clicks ?? 0);
    channelsBody.innerHTML = channelEntries.length
      ? channelEntries
          .map(([ch, count]) => {
            const pct = totalClicks > 0 ? Math.round((count / totalClicks) * 100) : 0;
            return `
              <tr>
                <td><strong>${esc(ch)}</strong></td>
                <td>${esc(count)}</td>
                <td>
                  <div class="bar-track"><div class="bar-fill" style="width:${pct}%"></div></div>
                  <small>${pct}%</small>
                </td>
              </tr>`;
          })
          .join("")
      : `<tr><td colspan="3">لا توجد نقرات مسجّلة بعد. اربط Upstash Redis أو Cloudflare KV لبدء التتبّع التراكمي.</td></tr>`;

    authPanel.classList.add("hidden");
    statsView.classList.remove("hidden");
    logoutBtn.classList.remove("hidden");
  }

  async function fetchStats(secret) {
    try {
      const res = await fetch("/api/stats", {
        headers: { Authorization: `Bearer ${secret}` }
      });
      if (res.status === 401) {
        sessionStorage.removeItem(SESSION_KEY);
        showAuth("كلمة السر غير صحيحة.");
        return;
      }
      if (res.status === 503) {
        showAuth("المتغير ADMIN_SECRET غير مضبوط بعد في إعدادات Vercel.");
        return;
      }
      if (!res.ok) {
        showAuth(`تعذر تحميل البيانات (HTTP ${res.status}).`);
        return;
      }
      const data = await res.json();
      sessionStorage.setItem(SESSION_KEY, secret);
      renderStats(data);
    } catch {
      showAuth("تعذر الاتصال بالخادم.");
    }
  }

  authForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const secret = secretInput.value.trim();
    if (!secret) return;
    fetchStats(secret);
  });

  refreshBtn.addEventListener("click", () => {
    const secret = sessionStorage.getItem(SESSION_KEY);
    if (secret) fetchStats(secret);
  });

  logoutBtn.addEventListener("click", () => {
    sessionStorage.removeItem(SESSION_KEY);
    secretInput.value = "";
    showAuth();
  });

  const saved = sessionStorage.getItem(SESSION_KEY);
  if (saved) fetchStats(saved);
})();
