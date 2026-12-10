(function () {
  const overlay = document.getElementById("modal-overlay");
  const titleEl = document.getElementById("modal-title");
  const bodyEl = document.getElementById("modal-body");
  const closeBtn = document.getElementById("modal-close");

  let reloadOnClose = false;

  function openModal(title) {
    titleEl.textContent = title;
    bodyEl.innerHTML = "";
    bodyEl.appendChild(el("p", { class: "loading" }, "Loading…"));
    overlay.classList.remove("hidden");
  }

  function closeModal() {
    overlay.classList.add("hidden");
    if (reloadOnClose) {
      reloadOnClose = false;
      location.reload();
    }
  }

  function el(tag, attrs, text) {
    const node = document.createElement(tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
    }
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function renderUploadResult(data) {
    titleEl.textContent = "Bulk upload";
    bodyEl.innerHTML = "";
    bodyEl.appendChild(el("p", { class: data.ok ? "flash-text success" : "flash-text error" }, data.message));
  }

  function renderRunResult(data) {
    titleEl.textContent = data.dry_run ? "Dry-run preview" : "Send results";
    bodyEl.innerHTML = "";

    if (data.error) {
      bodyEl.appendChild(el("p", { class: "error" }, data.error));
      return;
    }

    if (data.results.length === 0) {
      bodyEl.appendChild(el("p", { class: "empty" }, "Nothing to do — no pending leads."));
      return;
    }

    const shown = data.results.filter((r) => r.outcome !== "skipped");
    if (shown.length === 0) {
      bodyEl.appendChild(el("p", { class: "empty" }, "All pending leads were already sent."));
      return;
    }

    for (const r of shown) {
      const div = el("div", { class: "result result-" + r.outcome });

      const header = el("p");
      header.appendChild(el("strong", {}, r["Org Name"]));
      header.appendChild(document.createTextNode(` <${r["Email Address"]}> — ${r.outcome}`));
      div.appendChild(header);

      if (r.error) {
        div.appendChild(el("p", { class: "error" }, r.error));
      }
      if (r.subject) {
        div.appendChild(el("p", { class: "subject" }, "Subject: " + r.subject));
        div.appendChild(el("pre", { class: "body-preview" }, r.body || ""));
      }

      bodyEl.appendChild(div);
    }
  }

  function showConfirm(message, onYes) {
    titleEl.textContent = "Please confirm";
    bodyEl.innerHTML = "";
    bodyEl.appendChild(el("p", {}, message));

    const actions = el("div", { class: "modal-actions" });
    const cancelBtn = el("button", { type: "button", class: "secondary" }, "Cancel");
    const yesBtn = el("button", { type: "button", class: "primary" }, "Yes, continue");
    actions.appendChild(cancelBtn);
    actions.appendChild(yesBtn);
    bodyEl.appendChild(actions);

    overlay.classList.remove("hidden");
    cancelBtn.addEventListener("click", closeModal, { once: true });
    yesBtn.addEventListener("click", onYes, { once: true });
  }

  async function submitAsyncForm(form) {
    const kind = form.dataset.kind;
    const mode = form.querySelector("input[name=mode]");
    const label =
      kind === "upload" ? "Uploading…" : mode && mode.value === "dry_run" ? "Running dry-run…" : "Sending emails…";
    openModal(label);

    try {
      const res = await fetch(form.action, { method: "POST", body: new FormData(form) });
      const data = await res.json();

      if (kind === "upload") {
        renderUploadResult(data);
        reloadOnClose = Boolean(data.ok);
      } else {
        renderRunResult(data);
        reloadOnClose = !data.dry_run && !data.error;
      }
    } catch (err) {
      bodyEl.innerHTML = "";
      bodyEl.appendChild(el("p", { class: "error" }, "Something went wrong: " + err));
    }
  }

  function handleAsyncForm(form) {
    const confirmMsg = form.dataset.confirm;
    if (confirmMsg) {
      showConfirm(confirmMsg, () => submitAsyncForm(form));
    } else {
      submitAsyncForm(form);
    }
  }

  const tabsContainer = document.querySelector(".tabs");
  const campaignSlug = tabsContainer ? tabsContainer.dataset.campaign || "default" : "default";
  const TAB_STORAGE_KEY = "leads-tab:" + campaignSlug;

  function activateTab(tab) {
    const btn = document.querySelector(`.tab-btn[data-tab="${tab}"]`);
    if (!btn) return;
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b === btn));
    document.querySelectorAll(".tab-panel").forEach((panel) => {
      panel.classList.toggle("hidden", panel.dataset.tabPanel !== tab);
    });
  }

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const tab = btn.dataset.tab;
      activateTab(tab);
      localStorage.setItem(TAB_STORAGE_KEY, tab);
    });
  });

  const savedTab = localStorage.getItem(TAB_STORAGE_KEY);
  if (savedTab) activateTab(savedTab);

  document.querySelectorAll("form.js-async").forEach((form) => {
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      handleAsyncForm(form);
    });
  });

  closeBtn.addEventListener("click", closeModal);
  overlay.addEventListener("click", (e) => {
    if (e.target === overlay) closeModal();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !overlay.classList.contains("hidden")) closeModal();
  });
})();
