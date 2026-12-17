// ============================================================================
// CONFIGURAÇÃO CENTRAL DO CASAMENTO (altere aqui em um único lugar)
// ============================================================================
const WEDDING_CONFIG = {
  coupleNames: "Evelyn & Ramon",
  weddingDateISO: "2027-03-06T19:00:00-03:00",
  weddingDateDisplay: "06 de Março de 2027 • 19h00",

  // Configuração única do Pix Manual (substitua pela sua chave aleatória / Copia e Cola e QR Code reais)
  pixConfig: {
    beneficiaryName: "Evelyn & Ramon",
    bankName: "Banco / Instituição dos Noivos",
    pixKey: "00000000-0000-4000-8000-000000000000",
    pixCopiaECola: "00000000-0000-4000-8000-000000000000",
    qrCodeImage: "/assets/pix-qrcode.svg",
  },
};

(function () {
  "use strict";

  const state = {
    activeCategory: "Todos",
    activeSort: "featured",
    presents: [],
  };

  function formatBRL(value) {
    return Number(value || 0).toLocaleString("pt-BR", {
      style: "currency",
      currency: "BRL",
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

  function formatDateTimeBR(isoString) {
    if (!isoString) return "";
    const dt = new Date(isoString);
    if (Number.isNaN(dt.getTime())) return "";
    return dt.toLocaleDateString("pt-BR", {
      day: "2-digit",
      month: "short",
      year: "numeric",
    });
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

  function initMobileNav() {
    const toggle = document.getElementById("navToggle");
    const links = document.getElementById("navLinks");
    if (!toggle || !links) return;

    toggle.addEventListener("click", () => {
      const open = links.classList.toggle("is-open");
      toggle.setAttribute("aria-expanded", String(open));
    });

    links.querySelectorAll("a").forEach((anchor) => {
      anchor.addEventListener("click", () => {
        links.classList.remove("is-open");
        toggle.setAttribute("aria-expanded", "false");
      });
    });
  }

  function initCountdown() {
    const dateEl = document.getElementById("heroWeddingDate");
    if (dateEl) {
      dateEl.textContent = WEDDING_CONFIG.weddingDateDisplay;
    }

    const daysEl = document.getElementById("cdDays");
    const hoursEl = document.getElementById("cdHours");
    const minsEl = document.getElementById("cdMinutes");
    const secsEl = document.getElementById("cdSeconds");
    if (!daysEl || !hoursEl || !minsEl || !secsEl) return;

    const targetTime = new Date(WEDDING_CONFIG.weddingDateISO).getTime();

    function tick() {
      const now = Date.now();
      const diff = Math.max(0, targetTime - now);
      const totalSeconds = Math.floor(diff / 1000);
      const days = Math.floor(totalSeconds / 86400);
      const hours = Math.floor((totalSeconds % 86400) / 3600);
      const minutes = Math.floor((totalSeconds % 3600) / 60);
      const seconds = totalSeconds % 60;

      daysEl.textContent = String(days).padStart(2, "0");
      hoursEl.textContent = String(hours).padStart(2, "0");
      minsEl.textContent = String(minutes).padStart(2, "0");
      secsEl.textContent = String(seconds).padStart(2, "0");
    }

    tick();
    window.setInterval(tick, 1000);
  }

  function renderPresents(presents) {
    const grid = document.getElementById("giftsGrid");
    if (!grid) return;

    if (!presents.length) {
      grid.innerHTML =
        '<p style="grid-column: 1 / -1; text-align: center; color: var(--text-muted);">Nenhum presente encontrado nesta categoria no momento.</p>';
      return;
    }

    grid.innerHTML = presents
      .map((item) => {
        const isAlwaysAvailable = Boolean(item.always_available);
        const isGifted = Boolean(item.is_gifted) && !isAlwaysAvailable;
        const countLabel = isGifted
          ? item.gifted_by
            ? `Presenteado por ${escapeHtml(item.gifted_by)}`
            : "Já foi escolhido"
          : isAlwaysAvailable
          ? item.purchased_count > 0
            ? `${item.purchased_count}x recebido • Sempre disponível`
            : "Sempre disponível (cotas ilimitadas)"
          : "Disponível para presentear";

        const giftedBadge = isGifted
          ? '<span class="gift-card__gifted-badge">Presenteado</span>'
          : "";

        const actionBtn = isGifted
          ? `<button type="button" class="btn btn--ghost btn--sm" disabled>Presenteado</button>`
          : `<button type="button" class="btn btn--primary btn--sm js-gift-btn" data-id="${item.id}">Presentear</button>`;

        return `
          <article class="gift-card${isGifted ? " gift-card--gifted" : ""}">
            <div class="gift-card__media">
              <img src="${escapeHtml(item.image_url)}" alt="${escapeHtml(item.title)}" loading="lazy">
              <span class="gift-card__category">${escapeHtml(item.category)}</span>
              ${giftedBadge}
            </div>
            <div class="gift-card__body">
              <h3 class="gift-card__title">${escapeHtml(item.title)}</h3>
              <p class="gift-card__desc">${escapeHtml(item.description)}</p>
              <div class="gift-card__footer">
                <div class="gift-card__price">
                  ${formatBRL(item.price)}
                  <span class="gift-card__count">${countLabel}</span>
                </div>
                ${actionBtn}
              </div>
            </div>
          </article>
        `;
      })
      .join("");

    grid.querySelectorAll(".js-gift-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const presentId = Number(btn.getAttribute("data-id"));
        const gift = state.presents.find((p) => p.id === presentId);
        const canGift = gift && (Boolean(gift.always_available) || !gift.is_gifted);
        if (canGift && window.PixModal && typeof window.PixModal.open === "function") {
          window.PixModal.open(gift);
        }
      });
    });
  }

  async function loadPresents() {
    const grid = document.getElementById("giftsGrid");
    if (!grid) return;

    const params = new URLSearchParams();
    if (state.activeCategory && state.activeCategory !== "Todos") {
      params.set("category", state.activeCategory);
    }
    params.set("sort", state.activeSort);

    try {
      const response = await fetch(`/api/presentes?${params.toString()}`);
      if (!response.ok) throw new Error("Falha ao buscar presentes.");
      const data = await response.json();
      state.presents = data;
      renderPresents(data);
    } catch (_err) {
      grid.innerHTML =
        '<p style="grid-column: 1 / -1; text-align: center; color: var(--danger);">Não foi possível carregar a lista de presentes. Tente atualizar a página.</p>';
    }
  }

  function initGiftControls() {
    const filters = document.getElementById("giftFilters");
    const sortSelect = document.getElementById("giftSort");

    if (filters) {
      filters.querySelectorAll(".filter-pill").forEach((pill) => {
        pill.addEventListener("click", () => {
          filters.querySelectorAll(".filter-pill").forEach((p) => p.classList.remove("is-active"));
          pill.classList.add("is-active");
          state.activeCategory = pill.getAttribute("data-category") || "Todos";
          loadPresents();
        });
      });
    }

    if (sortSelect) {
      sortSelect.addEventListener("change", () => {
        state.activeSort = sortSelect.value;
        loadPresents();
      });
    }
  }

  function showFeedback(el, type, text) {
    if (!el) return;
    el.className = `form-feedback is-visible form-feedback--${type}`;
    el.textContent = text;
  }

  function initRsvpForm() {
    const form = document.getElementById("rsvpForm");
    const attendanceFields = document.getElementById("rsvpAttendanceFields");
    const feedback = document.getElementById("rsvpFeedback");
    const submitBtn = document.getElementById("rsvpSubmitBtn");
    if (!form) return;

    form.querySelectorAll('input[name="attending"]').forEach((radio) => {
      radio.addEventListener("change", () => {
        const isAttending = radio.value === "true" && radio.checked;
        if (attendanceFields) {
          attendanceFields.style.display = isAttending ? "block" : "none";
        }
      });
    });

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (feedback) feedback.className = "form-feedback";

      const attending = form.querySelector('input[name="attending"]:checked')?.value === "true";
      const payload = {
        guest_name: document.getElementById("rsvpName").value.trim(),
        whatsapp: document.getElementById("rsvpWhatsapp").value.trim(),
        attending,
        adults_count: attending ? Number(document.getElementById("rsvpAdults").value || 1) : 0,
        children_count: attending ? Number(document.getElementById("rsvpChildren").value || 0) : 0,
        companions: attending ? document.getElementById("rsvpCompanions").value.trim() : null,
        notes: document.getElementById("rsvpNotes").value.trim() || null,
      };

      submitBtn.disabled = true;
      submitBtn.textContent = "Enviando...";

      try {
        const response = await fetch("/api/rsvp", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const data = await response.json();
        if (!response.ok) {
          throw new Error(data.detail || "Verifique os dados informados.");
        }

        const msg = attending
          ? `Presença confirmada para ${data.guest_name}! Ficaremos muito felizes em celebrar com você.`
          : `Confirmação registrada para ${data.guest_name}. Sentiremos sua falta, mas agradecemos por avisar com carinho!`;
        showFeedback(feedback, "success", msg);
        form.reset();
        if (attendanceFields) attendanceFields.style.display = "block";
        showToast("RSVP enviado com sucesso!");
      } catch (err) {
        showFeedback(feedback, "error", err.message || "Não foi possível enviar sua confirmação.");
      } finally {
        submitBtn.disabled = false;
        submitBtn.textContent = "Enviar Confirmação";
      }
    });
  }

  async function loadMessages() {
    const list = document.getElementById("messagesList");
    if (!list) return;

    try {
      const response = await fetch("/api/recados");
      if (!response.ok) throw new Error("Falha ao buscar recados.");
      const messages = await response.json();

      if (!messages.length) {
        list.innerHTML =
          '<div class="message-card"><p class="message-card__content">Ainda não há recados. Seja o primeiro a deixar uma mensagem para os noivos!</p></div>';
        return;
      }

      list.innerHTML = messages
        .map((m) => {
          const badge =
            m.source === "presente" && m.present_title
              ? `<span class="message-card__badge">Presente: ${escapeHtml(m.present_title)}</span>`
              : '<span class="message-card__badge">Mural de Carinho</span>';
          return `
            <article class="message-card">
              <div class="message-card__header">
                <span class="message-card__author">${escapeHtml(m.author_name)}</span>
                ${badge}
              </div>
              <p class="message-card__content">${escapeHtml(m.content)}</p>
              <span class="message-card__date">${formatDateTimeBR(m.created_at)}</span>
            </article>
          `;
        })
        .join("");
    } catch (_err) {
      list.innerHTML =
        '<div class="message-card"><p class="message-card__content">Não foi possível carregar o mural de recados no momento.</p></div>';
    }
  }

  function initMessageForm() {
    const form = document.getElementById("messageForm");
    const feedback = document.getElementById("msgFeedback");
    const submitBtn = document.getElementById("msgSubmitBtn");
    if (!form) return;

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (feedback) feedback.className = "form-feedback";

      const payload = {
        author_name: document.getElementById("msgAuthor").value.trim(),
        content: document.getElementById("msgContent").value.trim(),
      };

      submitBtn.disabled = true;
      submitBtn.textContent = "Publicando...";

      try {
        const response = await fetch("/api/recados", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const data = await response.json();
        if (!response.ok) {
          throw new Error(data.detail || "Não foi possível publicar o recado.");
        }

        showFeedback(feedback, "success", "Recado publicado no mural com sucesso!");
        form.reset();
        await loadMessages();
        showToast("Recado publicado!");
      } catch (err) {
        showFeedback(feedback, "error", err.message || "Erro ao publicar recado.");
      } finally {
        submitBtn.disabled = false;
        submitBtn.textContent = "Publicar Recado no Mural";
      }
    });
  }

  window.WeddingApp = {
    config: WEDDING_CONFIG,
    formatBRL,
    escapeHtml,
    showToast,
    loadPresents,
    loadMessages,
  };

  document.addEventListener("DOMContentLoaded", () => {
    initMobileNav();
    initCountdown();
    initGiftControls();
    initRsvpForm();
    initMessageForm();
    loadPresents();
    loadMessages();
  });
})();
