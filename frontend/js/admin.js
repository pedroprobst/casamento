(function () {
  "use strict";

  const TOKEN_KEY = "evelyn_ramon_admin_token";
  let dashboardData = null;

  const loginView = document.getElementById("adminLoginView");
  const appView = document.getElementById("adminAppView");
  const loginForm = document.getElementById("adminLoginForm");
  const loginError = document.getElementById("adminLoginError");
  const loginBtn = document.getElementById("adminLoginBtn");

  const presentModalBackdrop = document.getElementById("presentModalBackdrop");
  const presentModalClose = document.getElementById("presentModalClose");
  const presentModalTitle = document.getElementById("presentModalTitle");
  const presentForm = document.getElementById("presentForm");
  const presentFormError = document.getElementById("presentFormError");

  function getToken() {
    return window.sessionStorage.getItem(TOKEN_KEY) || "";
  }

  function setToken(token) {
    window.sessionStorage.setItem(TOKEN_KEY, token);
  }

  function clearToken() {
    window.sessionStorage.removeItem(TOKEN_KEY);
  }

  function formatBRL(value) {
    return Number(value || 0).toLocaleString("pt-BR", {
      style: "currency",
      currency: "BRL",
    });
  }

  function formatDateBR(iso) {
    if (!iso) return "-";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return "-";
    return d.toLocaleString("pt-BR", {
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  }

  function escapeHtml(str) {
    if (str === null || str === undefined) return "";
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function showToast(message) {
    const toast = document.getElementById("toast");
    if (!toast) return;
    toast.textContent = message;
    toast.classList.add("is-visible");
    window.clearTimeout(showToast._timer);
    showToast._timer = window.setTimeout(() => {
      toast.classList.remove("is-visible");
    }, 3000);
  }

  async function apiFetch(url, options = {}) {
    const headers = Object.assign(
      { "Content-Type": "application/json" },
      options.headers || {}
    );
    const token = getToken();
    if (token) {
      headers.Authorization = `Bearer ${token}`;
    }

    const response = await fetch(url, Object.assign({}, options, { headers }));
    if (response.status === 401) {
      clearToken();
      showLogin();
      throw new Error("Sessão expirada. Entre novamente.");
    }
    return response;
  }

  function showLogin() {
    if (loginView) {
      loginView.hidden = false;
      loginView.style.display = "flex";
    }
    if (appView) {
      appView.hidden = true;
      appView.style.display = "none";
    }
    window.scrollTo({ top: 0, behavior: "instant" });
  }

  function showApp() {
    if (loginView) {
      loginView.hidden = true;
      loginView.style.display = "none";
    }
    if (appView) {
      appView.hidden = false;
      appView.style.display = "block";
    }
    window.scrollTo({ top: 0, behavior: "instant" });
    const heading = document.getElementById("adminAppHeading");
    if (heading) {
      heading.focus({ preventScroll: true });
    }
  }

  function renderSummary(summary) {
    document.getElementById("kpiConfirmedPeople").textContent = summary.confirmed_total_people;
    document.getElementById("kpiConfirmedBreakdown").textContent = `${summary.confirmed_adults} adultos • ${summary.confirmed_children} crianças`;

    document.getElementById("kpiRsvpCount").textContent = summary.rsvp_responses;
    document.getElementById("kpiRsvpBreakdown").textContent = `${summary.confirmed_rsvps} sim • ${summary.declined_rsvps} não`;

    document.getElementById("kpiTotalRaised").textContent = formatBRL(summary.total_raised);
    document.getElementById("kpiOrdersBreakdown").textContent = `${summary.paid_orders} Pix • ${summary.physical_gifts || 0} físicos`;

    document.getElementById("kpiMessagesCount").textContent = summary.total_messages;
    document.getElementById("adminModeIndicator").textContent = "Gestão de Presenças, Presentes Físicos/Pix e Recados";
  }

  function renderRsvps(rsvps) {
    const tbody = document.getElementById("rsvpsTableBody");
    if (!rsvps.length) {
      tbody.innerHTML = '<tr><td colspan="8">Nenhuma confirmação recebida ainda.</td></tr>';
      return;
    }

    tbody.innerHTML = rsvps
      .map((r) => {
        const badge = r.attending
          ? '<span class="badge badge--paid">Confirmado</span>'
          : '<span class="badge badge--cancelled">Não irá</span>';
        const extras = [
          r.companions ? `<strong>Acomp.:</strong> ${escapeHtml(r.companions)}` : "",
          r.notes ? `<strong>Obs.:</strong> ${escapeHtml(r.notes)}` : "",
        ]
          .filter(Boolean)
          .join("<br>");

        return `
          <tr>
            <td><strong>${escapeHtml(r.guest_name)}</strong></td>
            <td>${escapeHtml(r.whatsapp)}</td>
            <td>${badge}</td>
            <td>${r.adults_count}</td>
            <td>${r.children_count}</td>
            <td>${extras || "-"}</td>
            <td>${formatDateBR(r.created_at)}</td>
            <td style="white-space: nowrap;">
              <button type="button" class="btn btn--ghost btn--sm js-delete-rsvp" data-id="${r.id}" data-name="${escapeHtml(r.guest_name)}">Excluir</button>
            </td>
          </tr>
        `;
      })
      .join("");

    tbody.querySelectorAll(".js-delete-rsvp").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const rsvpId = btn.getAttribute("data-id");
        const guestName = btn.getAttribute("data-name") || `#${rsvpId}`;
        if (!window.confirm(`Deseja excluir a confirmação de "${guestName}"?`)) {
          return;
        }
        btn.disabled = true;
        try {
          const resp = await apiFetch(`/api/admin/rsvps/${rsvpId}`, {
            method: "DELETE",
          });
          const data = await resp.json();
          if (!resp.ok) throw new Error(data.detail || "Falha ao excluir convidado.");
          showToast(`Confirmação de ${guestName} excluída!`);
          await loadDashboard();
        } catch (err) {
          showToast(err.message);
          btn.disabled = false;
        }
      });
    });
  }

  function renderOrders(orders) {
    const tbody = document.getElementById("ordersTableBody");
    if (!orders.length) {
      tbody.innerHTML = '<tr><td colspan="9">Nenhum presente registrado ainda.</td></tr>';
      return;
    }

    tbody.innerHTML = orders
      .map((o) => {
        const isPhysical = o.gift_type === "fisico";
        const modeLabel = isPhysical ? "Presente Físico" : "Virtual (Pix)";

        const statusMap = {
          pago: { cls: "badge--paid", label: "Pix Confirmado" },
          presenteado: { cls: "badge--paid", label: "Presenteado" },
          pix_informado: { cls: "badge--pending", label: "Pix Informado" },
          pendente: { cls: "badge--pending", label: "Pendente" },
          cancelado: { cls: "badge--cancelled", label: "Cancelado" },
        };
        const statusInfo = statusMap[o.status] || { cls: "badge--pending", label: o.status };

        const contactParts = [o.guest_whatsapp, o.guest_email].filter(Boolean).map(escapeHtml);
        const contactHtml = contactParts.length
          ? contactParts.map((part, idx) => (idx === 0 ? part : `<small>${part}</small>`)).join("<br>")
          : "-";

        const confirmAction =
          o.status === "pendente" || o.status === "pix_informado"
            ? `<button type="button" class="btn btn--outline btn--sm js-confirm-order" data-id="${o.id}">Confirmar</button>`
            : "";
        const removeAction = `<button type="button" class="btn btn--ghost btn--sm js-delete-order" data-id="${o.id}">Remover</button>`;

        return `
          <tr>
            <td>#${o.id}</td>
            <td><strong>${escapeHtml(o.present_title)}</strong></td>
            <td>${modeLabel}</td>
            <td>${escapeHtml(o.guest_name)}</td>
            <td>${contactHtml}</td>
            <td>${formatBRL(o.amount)}</td>
            <td><span class="badge ${statusInfo.cls}">${escapeHtml(statusInfo.label)}</span></td>
            <td>${escapeHtml(o.message || "-")}</td>
            <td style="white-space: nowrap;">${confirmAction} ${removeAction}</td>
          </tr>
        `;
      })
      .join("");

    tbody.querySelectorAll(".js-confirm-order").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const orderId = btn.getAttribute("data-id");
        btn.disabled = true;
        try {
          const resp = await apiFetch(`/api/admin/pedidos/${orderId}/confirmar`, {
            method: "POST",
          });
          if (!resp.ok) throw new Error("Falha ao confirmar pedido.");
          showToast(`Pedido #${orderId} confirmado!`);
          await loadDashboard();
        } catch (err) {
          showToast(err.message);
          btn.disabled = false;
        }
      });
    });

    tbody.querySelectorAll(".js-delete-order").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const orderId = btn.getAttribute("data-id");
        if (
          !window.confirm(
            `Deseja remover o presente recebido #${orderId}? Se for um presente único, ele voltará a ficar disponível na lista.`
          )
        ) {
          return;
        }
        btn.disabled = true;
        try {
          const resp = await apiFetch(`/api/admin/pedidos/${orderId}`, {
            method: "DELETE",
          });
          const data = await resp.json();
          if (!resp.ok) throw new Error(data.detail || "Falha ao remover presente recebido.");
          showToast(`Presente recebido #${orderId} removido!`);
          await loadDashboard();
        } catch (err) {
          showToast(err.message);
          btn.disabled = false;
        }
      });
    });
  }

  function openPresentModal(present = null) {
    if (presentFormError) presentFormError.className = "form-feedback";
    if (present) {
      presentModalTitle.textContent = "Editar Presente";
      document.getElementById("presentEditId").value = present.id;
      document.getElementById("presentTitle").value = present.title;
      document.getElementById("presentCategory").value = present.category;
      document.getElementById("presentPrice").value = present.price;
      document.getElementById("presentImage").value = present.image_url;
      document.getElementById("presentDesc").value = present.description;
      document.getElementById("presentActive").checked = Boolean(present.is_active);
      const alwaysEl = document.getElementById("presentAlwaysAvailable");
      if (alwaysEl) alwaysEl.checked = Boolean(present.always_available);
      const giftedEl = document.getElementById("presentGifted");
      if (giftedEl) giftedEl.checked = Boolean(present.is_gifted);
    } else {
      presentModalTitle.textContent = "Novo Presente";
      presentForm.reset();
      document.getElementById("presentEditId").value = "";
      document.getElementById("presentImage").value = "/assets/gift-casa-jantar.svg";
      document.getElementById("presentActive").checked = true;
      const alwaysEl = document.getElementById("presentAlwaysAvailable");
      if (alwaysEl) alwaysEl.checked = false;
      const giftedEl = document.getElementById("presentGifted");
      if (giftedEl) giftedEl.checked = false;
    }

    presentModalBackdrop.classList.add("is-open");
    presentModalBackdrop.setAttribute("aria-hidden", "false");
  }

  function closePresentModal() {
    presentModalBackdrop.classList.remove("is-open");
    presentModalBackdrop.setAttribute("aria-hidden", "true");
  }

  function renderPresents(presents) {
    const tbody = document.getElementById("presentsTableBody");
    if (!presents.length) {
      tbody.innerHTML = '<tr><td colspan="9">Nenhum presente cadastrado.</td></tr>';
      return;
    }

    tbody.innerHTML = presents
      .map((p) => {
        const visBadge = p.is_active
          ? '<span class="badge badge--paid">Ativo</span>'
          : '<span class="badge badge--cancelled">Oculto</span>';
        const ruleBadge = p.always_available
          ? '<span class="badge badge--paid">Sempre disponível</span>'
          : '<span class="badge badge--pending">Presente único</span>';
        const giftedBadge = p.always_available
          ? `<span class="badge badge--paid">Contínuo</span>${
              p.purchased_count > 0 ? `<br><small>${p.purchased_count} recebidos</small>` : ""
            }`
          : p.is_gifted
          ? `<span class="badge badge--paid">Presenteado</span>${
              p.gifted_by ? `<br><small>${escapeHtml(p.gifted_by)}</small>` : ""
            }`
          : '<span class="badge badge--pending">Disponível</span>';

        return `
          <tr>
            <td>#${p.id}</td>
            <td><strong>${escapeHtml(p.title)}</strong></td>
            <td>${escapeHtml(p.category)}</td>
            <td>${formatBRL(p.price)}</td>
            <td>${p.purchased_count}x</td>
            <td>${ruleBadge}</td>
            <td>${giftedBadge}</td>
            <td>${visBadge}</td>
            <td>
              <button type="button" class="btn btn--ghost btn--sm js-edit-present" data-id="${p.id}">Editar</button>
            </td>
          </tr>
        `;
      })
      .join("");

    tbody.querySelectorAll(".js-edit-present").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = Number(btn.getAttribute("data-id"));
        const item = presents.find((p) => p.id === id);
        if (item) openPresentModal(item);
      });
    });
  }

  function renderMessages(messages) {
    const tbody = document.getElementById("messagesTableBody");
    if (!messages.length) {
      tbody.innerHTML = '<tr><td colspan="6">Nenhum recado registrado.</td></tr>';
      return;
    }

    tbody.innerHTML = messages
      .map((m) => {
        const visBadge = m.is_visible
          ? '<span class="badge badge--paid">Visível</span>'
          : '<span class="badge badge--pending">Oculto</span>';
        const toggleLabel = m.is_visible ? "Ocultar" : "Exibir";
        const origin = m.source === "presente" ? `Presente (${escapeHtml(m.present_title || "")})` : "Mural";

        return `
          <tr>
            <td><strong>${escapeHtml(m.author_name)}</strong></td>
            <td>${origin}</td>
            <td>${escapeHtml(m.content)}</td>
            <td>${visBadge}</td>
            <td>${formatDateBR(m.created_at)}</td>
            <td style="white-space: nowrap;">
              <button type="button" class="btn btn--ghost btn--sm js-toggle-msg" data-id="${m.id}">${toggleLabel}</button>
              <button type="button" class="btn btn--outline btn--sm js-del-msg" data-id="${m.id}">Excluir</button>
            </td>
          </tr>
        `;
      })
      .join("");

    tbody.querySelectorAll(".js-toggle-msg").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.getAttribute("data-id");
        const resp = await apiFetch(`/api/admin/recados/${id}/toggle`, { method: "PATCH" });
        if (resp.ok) {
          showToast("Visibilidade atualizada!");
          await loadDashboard();
        }
      });
    });

    tbody.querySelectorAll(".js-del-msg").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.getAttribute("data-id");
        if (!window.confirm("Deseja excluir este recado permanentemente?")) return;
        const resp = await apiFetch(`/api/admin/recados/${id}`, { method: "DELETE" });
        if (resp.ok) {
          showToast("Recado excluído!");
          await loadDashboard();
        }
      });
    });
  }

  async function loadDashboard() {
    try {
      const resp = await apiFetch("/api/admin/dashboard");
      if (!resp.ok) throw new Error("Erro ao carregar dados do painel.");
      dashboardData = await resp.json();

      showApp();
      renderSummary(dashboardData.summary);
      renderRsvps(dashboardData.rsvps);
      renderOrders(dashboardData.orders);
      renderPresents(dashboardData.presents);
      renderMessages(dashboardData.messages);
    } catch (err) {
      if (getToken()) {
        showToast(err.message);
      }
    }
  }

  function initTabs() {
    const buttons = document.querySelectorAll(".admin-tabs .filter-pill");
    const panels = document.querySelectorAll(".admin-panel");
    buttons.forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = btn.getAttribute("data-tab");
        buttons.forEach((b) => b.classList.remove("is-active"));
        panels.forEach((p) => p.classList.remove("is-active"));
        btn.classList.add("is-active");
        const panel = document.getElementById(`tab-${target}`);
        if (panel) panel.classList.add("is-active");
      });
    });
  }

  async function handleExportCsv() {
    try {
      const resp = await apiFetch("/api/admin/rsvps/csv", { headers: {} });
      if (!resp.ok) throw new Error("Não foi possível exportar o CSV.");
      const blob = await resp.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "rsvps_evelyn_ramon.csv";
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      showToast(err.message);
    }
  }

  if (loginForm) {
    loginForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      loginError.className = "form-feedback";
      loginBtn.disabled = true;
      loginBtn.textContent = "Verificando...";

      try {
        const password = document.getElementById("adminPassword").value;
        const resp = await fetch("/api/admin/login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ password }),
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || "Senha inválida.");

        setToken(data.token);
        loginForm.reset();
        await loadDashboard();
      } catch (err) {
        loginError.className = "form-feedback is-visible form-feedback--error";
        loginError.textContent = err.message || "Falha no login.";
      } finally {
        loginBtn.disabled = false;
        loginBtn.textContent = "Entrar no Painel";
      }
    });
  }

  if (presentForm) {
    presentForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      presentFormError.className = "form-feedback";

      const editId = document.getElementById("presentEditId").value;
      const payload = {
        title: document.getElementById("presentTitle").value.trim(),
        category: document.getElementById("presentCategory").value,
        price: Number(document.getElementById("presentPrice").value),
        image_url: document.getElementById("presentImage").value.trim(),
        description: document.getElementById("presentDesc").value.trim(),
        is_active: document.getElementById("presentActive").checked,
        always_available: Boolean(document.getElementById("presentAlwaysAvailable")?.checked),
      };
      if (editId) {
        const giftedEl = document.getElementById("presentGifted");
        if (giftedEl) payload.is_gifted = giftedEl.checked;
      }

      const url = editId ? `/api/admin/presentes/${editId}` : "/api/admin/presentes";
      const method = editId ? "PUT" : "POST";

      try {
        const resp = await apiFetch(url, {
          method,
          body: JSON.stringify(payload),
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || "Erro ao salvar presente.");

        closePresentModal();
        showToast(editId ? "Presente atualizado!" : "Presente adicionado!");
        await loadDashboard();
      } catch (err) {
        presentFormError.className = "form-feedback is-visible form-feedback--error";
        presentFormError.textContent = err.message;
      }
    });
  }

  document.getElementById("newPresentBtn")?.addEventListener("click", () => openPresentModal());
  presentModalClose?.addEventListener("click", closePresentModal);
  presentModalBackdrop?.addEventListener("click", (e) => {
    if (e.target === presentModalBackdrop) closePresentModal();
  });

  document.getElementById("exportCsvBtn")?.addEventListener("click", handleExportCsv);
  document.getElementById("adminRefreshBtn")?.addEventListener("click", loadDashboard);
  document.getElementById("adminLogoutBtn")?.addEventListener("click", () => {
    clearToken();
    showLogin();
  });

  document.addEventListener("DOMContentLoaded", () => {
    initTabs();
    if (getToken()) {
      loadDashboard();
    } else {
      showLogin();
    }
  });
})();
