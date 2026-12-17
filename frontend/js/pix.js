(function () {
  "use strict";

  let selectedGift = null;

  const backdrop = document.getElementById("pixModalBackdrop");
  const closeBtn = document.getElementById("pixModalClose");
  const titleEl = document.getElementById("pixModalTitle");
  const priceEl = document.getElementById("pixModalPrice");

  const choiceStep = document.getElementById("giftChoiceStep");
  const choosePhysicalBtn = document.getElementById("choosePhysicalBtn");
  const chooseVirtualBtn = document.getElementById("chooseVirtualBtn");

  // Etapa Presente Físico
  const physicalForm = document.getElementById("physicalGiftForm");
  const physicalBackBtn = document.getElementById("physicalBackBtn");
  const physicalFormError = document.getElementById("physicalFormError");
  const physicalSubmitBtn = document.getElementById("physicalSubmitBtn");

  // Etapa Presente Virtual (Pix Manual)
  const virtualView = document.getElementById("virtualPixView");
  const virtualBackBtn = document.getElementById("virtualBackBtn");
  const pixQrImg = document.getElementById("pixQrImg");
  const pixBeneficiaryInfo = document.getElementById("pixBeneficiaryInfo");
  const pixCodeText = document.getElementById("pixCodeText");
  const pixCopyBtn = document.getElementById("pixCopyBtn");
  const virtualForm = document.getElementById("virtualPixForm");
  const virtualFormError = document.getElementById("virtualFormError");
  const virtualSubmitBtn = document.getElementById("virtualSubmitBtn");

  // Etapa Sucesso
  const successView = document.getElementById("pixSuccessView");
  const successDesc = document.getElementById("pixSuccessDesc");
  const doneBtn = document.getElementById("pixDoneBtn");

  function getPixConfig() {
    return (
      (window.WeddingApp && window.WeddingApp.config && window.WeddingApp.config.pixConfig) || {
        beneficiaryName: "Evelyn Maria Marinho Campos",
        bankName: "PIC PAY",
        pixKey: "04158074258",
        pixCopiaECola: "00020126330014BR.GOV.BCB.PIX0111041580742585204000053039865802BR5901N6001C62070503***6304BEC8",
        qrCodeImage: "/assets/qrcode-pix.png",
      }
    );
  }

  function hideAllSteps() {
    if (choiceStep) choiceStep.hidden = true;
    if (physicalForm) physicalForm.hidden = true;
    if (virtualView) virtualView.hidden = true;
    if (successView) successView.hidden = true;
  }

  function showChoiceStep() {
    hideAllSteps();
    if (choiceStep) choiceStep.hidden = false;
  }

  function showPhysicalStep() {
    hideAllSteps();
    if (physicalFormError) {
      physicalFormError.className = "form-feedback";
      physicalFormError.textContent = "";
    }
    if (physicalForm) physicalForm.hidden = false;
  }

  function showVirtualStep() {
    hideAllSteps();
    const pixCfg = getPixConfig();

    if (pixQrImg) {
      pixQrImg.src = pixCfg.qrCodeImage || "/assets/qrcode-pix.png";
    }
    if (pixBeneficiaryInfo) {
      const bank = pixCfg.bankName ? ` • Instituição: ${pixCfg.bankName}` : "";
      pixBeneficiaryInfo.textContent = `Favorecido: ${pixCfg.beneficiaryName}${bank}`;
    }
    if (pixCodeText) {
      pixCodeText.textContent = pixCfg.pixCopiaECola || pixCfg.pixKey || "";
    }
    if (pixCopyBtn) {
      pixCopyBtn.textContent = "Copiar código Pix";
    }
    if (virtualFormError) {
      virtualFormError.className = "form-feedback";
      virtualFormError.textContent = "";
    }
    if (virtualView) virtualView.hidden = false;
  }

  function resetModal() {
    if (physicalForm) {
      physicalForm.reset();
      const chk = document.getElementById("physicalPublishMessage");
      if (chk) chk.checked = true;
    }
    if (virtualForm) {
      virtualForm.reset();
      const chk = document.getElementById("virtualPublishMessage");
      if (chk) chk.checked = true;
    }
    showChoiceStep();
  }

  function openModal(gift) {
    selectedGift = gift;
    resetModal();

    if (titleEl) titleEl.textContent = gift.title;
    if (priceEl) priceEl.textContent = window.WeddingApp.formatBRL(gift.price);

    if (backdrop) {
      backdrop.classList.add("is-open");
      backdrop.setAttribute("aria-hidden", "false");
      document.body.style.overflow = "hidden";
    }
  }

  function closeModal() {
    if (backdrop) {
      backdrop.classList.remove("is-open");
      backdrop.setAttribute("aria-hidden", "true");
      document.body.style.overflow = "";
    }
  }

  function showSuccessState(data) {
    hideAllSteps();
    if (successView) successView.hidden = false;

    if (successDesc) {
      const extraMsg = data.message_published
        ? " Sua mensagem também já foi publicada no mural de recados!"
        : "";
      const statusText = data.is_gifted
        ? " e marcado como Presenteado na lista!"
        : " e continuará disponível para outros convidados.";

      if (data.gift_type === "fisico") {
        successDesc.textContent = `O presente "${data.present_title}" foi confirmado${statusText}${extraMsg}`;
      } else {
        successDesc.textContent = `Seu presente via Pix (${window.WeddingApp.formatBRL(
          data.amount
        )}) para "${data.present_title}" foi registrado${statusText}${extraMsg}`;
      }
    }

    if (window.WeddingApp) {
      window.WeddingApp.loadPresents();
      window.WeddingApp.loadMessages();
      window.WeddingApp.showToast("Presente confirmado com carinho!");
    }
  }

  async function submitGiftChoice(payload, errorEl, submitBtn, defaultLabel) {
    if (!selectedGift) return;

    if (errorEl) {
      errorEl.className = "form-feedback";
      errorEl.textContent = "";
    }

    submitBtn.disabled = true;
    submitBtn.textContent = "Registrando...";

    try {
      const response = await fetch(`/api/presentes/${selectedGift.id}/escolher`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Não foi possível registrar o presente.");
      }

      showSuccessState(data);
    } catch (err) {
      if (errorEl) {
        errorEl.className = "form-feedback is-visible form-feedback--error";
        errorEl.textContent = err.message || "Erro ao registrar presente.";
      }
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = defaultLabel;
    }
  }

  async function copyManualPix() {
    const pixCfg = getPixConfig();
    const code = pixCfg.pixCopiaECola || pixCfg.pixKey || "";
    if (!code) return;

    let copied = false;
    if (navigator.clipboard && window.isSecureContext) {
      try {
        await navigator.clipboard.writeText(code);
        copied = true;
      } catch (_err) {
        copied = false;
      }
    }

    if (!copied) {
      const temp = document.createElement("textarea");
      temp.value = code;
      temp.style.position = "fixed";
      temp.style.opacity = "0";
      document.body.appendChild(temp);
      temp.select();
      try {
        copied = document.execCommand("copy");
      } catch (_err) {
        copied = false;
      }
      document.body.removeChild(temp);
    }

    if (copied && pixCopyBtn) {
      pixCopyBtn.textContent = "Copiado!";
      window.WeddingApp.showToast("Código Pix copiado!");
      window.setTimeout(() => {
        if (pixCopyBtn) pixCopyBtn.textContent = "Copiar código Pix";
      }, 2600);
    } else {
      window.WeddingApp.showToast("Selecione e copie o código Pix manualmente.");
    }
  }

  if (choosePhysicalBtn) choosePhysicalBtn.addEventListener("click", showPhysicalStep);
  if (chooseVirtualBtn) chooseVirtualBtn.addEventListener("click", showVirtualStep);
  if (physicalBackBtn) physicalBackBtn.addEventListener("click", showChoiceStep);
  if (virtualBackBtn) virtualBackBtn.addEventListener("click", showChoiceStep);
  if (pixCopyBtn) pixCopyBtn.addEventListener("click", copyManualPix);

  if (physicalForm) {
    physicalForm.addEventListener("submit", (event) => {
      event.preventDefault();
      submitGiftChoice(
        {
          gift_type: "fisico",
          guest_name: document.getElementById("physicalGuestName").value.trim(),
          guest_whatsapp: document.getElementById("physicalGuestWhatsapp").value.trim() || null,
          message: document.getElementById("physicalGuestMessage").value.trim() || null,
          publish_message: document.getElementById("physicalPublishMessage").checked,
        },
        physicalFormError,
        physicalSubmitBtn,
        "Confirmar Presente Físico"
      );
    });
  }

  if (virtualForm) {
    virtualForm.addEventListener("submit", (event) => {
      event.preventDefault();
      submitGiftChoice(
        {
          gift_type: "virtual_pix",
          guest_name: document.getElementById("virtualGuestName").value.trim(),
          guest_whatsapp: document.getElementById("virtualGuestWhatsapp").value.trim() || null,
          message: document.getElementById("virtualGuestMessage").value.trim() || null,
          publish_message: document.getElementById("virtualPublishMessage").checked,
        },
        virtualFormError,
        virtualSubmitBtn,
        "Já fiz o Pix, confirmar presente"
      );
    });
  }

  if (closeBtn) closeBtn.addEventListener("click", closeModal);
  if (doneBtn) doneBtn.addEventListener("click", closeModal);

  if (backdrop) {
    backdrop.addEventListener("click", (event) => {
      if (event.target === backdrop) {
        closeModal();
      }
    });
  }

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && backdrop && backdrop.classList.contains("is-open")) {
      closeModal();
    }
  });

  window.PixModal = {
    open: openModal,
    close: closeModal,
  };
})();
