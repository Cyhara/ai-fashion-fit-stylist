// ============================================================================
// 1. CONFIGURATION & DOM REFERENCES
// ============================================================================
const API_BASE = window.location.origin.startsWith("http")
  ? window.location.origin
  : "http://127.0.0.1:8000";

const WHATSAPP_PHONE = "";

// Studio form & output
const form = document.getElementById("stylist-form");
const submitBtn = document.getElementById("submit-btn");
const clearBtn = document.getElementById("clear-btn");
const userRequestInput = document.getElementById("user_request");
const budgetInput = document.getElementById("total_budget");
const imageInput = document.getElementById("image");
const photoPreview = document.getElementById("photo-preview");
const dropzoneEl = document.getElementById("dropzone");
const dropzoneCopyEl = document.getElementById("dropzone-copy");
const emptyState = document.getElementById("empty-state");
const output = document.getElementById("output");

// Theme & Size Guide modal
const themeToggleBtn = document.getElementById("theme-toggle");
const sizeGuideBtn = document.getElementById("size-guide-btn");
const sizeModal = document.getElementById("size-modal");
const sizeModalClose = document.getElementById("size-modal-close");

// Saved Edit / Wishlist drawer
const savedItemsMap = new Map();
const wishlistDrawer = document.getElementById("wishlist-drawer");
const drawerBackdrop = document.getElementById("drawer-backdrop");
const wishlistToggle = document.getElementById("wishlist-toggle");
const wishlistClose = document.getElementById("wishlist-close");
const wishlistCount = document.getElementById("wishlist-count");
const wishlistItemsEl = document.getElementById("wishlist-items");
const wishlistTotalEl = document.getElementById("wishlist-total");
const wishlistWaBtn = document.getElementById("wishlist-wa-btn");

// Catalog grid & filters
const catalogCategoriesEl = document.getElementById("catalog-categories");
const catalogSearchInput = document.getElementById("catalog-search");
const catalogMaxPriceInput = document.getElementById("catalog-max-price");
const catalogResetBtn = document.getElementById("catalog-reset-btn");
const catalogStatusEl = document.getElementById("catalog-status");
const catalogGridEl = document.getElementById("catalog-grid");

// Style DNA quiz
const quizStageEl = document.getElementById("quiz-stage");
const quizStepEl = document.getElementById("quiz-step-indicator");

let activeCatalogCategory = "all";
let allCatalogItems = [];
let quizIndex = 0;
let quizVotes = [];

// ============================================================================
// 2. THEME SWITCHER
// ============================================================================
function applyTheme(mode) {
  const rootEl = document.documentElement;
  if (mode === "dark" || mode === "light") {
    rootEl.setAttribute("data-theme", mode);
    localStorage.setItem("cyhara_theme", mode);
  } else {
    rootEl.removeAttribute("data-theme");
    localStorage.removeItem("cyhara_theme");
  }

  const isDark =
    rootEl.getAttribute("data-theme") === "dark" ||
    (!rootEl.hasAttribute("data-theme") &&
      window.matchMedia &&
      window.matchMedia("(prefers-color-scheme: dark)").matches);

  if (themeToggleBtn) {
    themeToggleBtn.textContent = isDark ? "Light Mode" : "Dark Mode";
  }
}

themeToggleBtn?.addEventListener("click", () => {
  const rootEl = document.documentElement;
  const currentDark =
    rootEl.getAttribute("data-theme") === "dark" ||
    (!rootEl.hasAttribute("data-theme") &&
      window.matchMedia &&
      window.matchMedia("(prefers-color-scheme: dark)").matches);
  applyTheme(currentDark ? "light" : "dark");
});

// ============================================================================
// 3. SHARED FORMATTERS, CLIPBOARD & WHATSAPP HELPERS
// ============================================================================
function resolveImageUrl(imagePath) {
  if (!imagePath) return "";
  if (imagePath.startsWith("http://") || imagePath.startsWith("https://")) {
    return imagePath;
  }
  const normalized = imagePath.replace(/^\/+/, "");
  return `${API_BASE}/${normalized}`;
}

function formatDeltas(deltas) {
  if (!deltas || Object.keys(deltas).length === 0) return "Standard / One-Size";
  return Object.entries(deltas)
    .map(([dim, val]) => `${dim}: ${val > 0 ? `+${val}` : val} cm`)
    .join(" · ");
}

function renderFitBadge(status) {
  if (!status) return "";
  const isGood = status === "optimal_fit" || status === "fit_verified";
  const label = status.replace(/_/g, " ");
  return `<span class="fit-badge ${isGood ? "ok" : "warn"}">${label}</span>`;
}

function buildOrderSummaryText(data) {
  const items = data.selected_items || [];
  const totalFormatted = `₦${Number(data.total_price || 0).toLocaleString()} ${data.currency || "NGN"}`;

  const lines = [
    "Hello Cyhara Fashion! I would like to order this curated outfit:",
    "",
    ...items.map((item) => {
      const size = item.fit_evaluation?.recommended_size || "N/A";
      const price = `₦${Number(item.price || 0).toLocaleString()}`;
      return `- ${item.name} (${item.id}) | Size: ${size} | ${price}`;
    }),
    "",
    `Total: ${totalFormatted}`,
  ];

  if (data.custom_fit_note) {
    lines.push(`Fit Note: ${data.custom_fit_note}`);
  }

  return lines.join("\n");
}

function buildWhatsAppOrderUrl(data) {
  const encodedText = encodeURIComponent(buildOrderSummaryText(data));
  if (WHATSAPP_PHONE) {
    return `https://wa.me/${WHATSAPP_PHONE}?text=${encodedText}`;
  }
  return `https://api.whatsapp.com/send?text=${encodedText}`;
}

async function copyTextToClipboard(text) {
  if (navigator.clipboard && window.isSecureContext) {
    await navigator.clipboard.writeText(text);
    return;
  }
  const helper = document.createElement("textarea");
  helper.value = text;
  helper.setAttribute("readonly", "");
  helper.style.position = "fixed";
  helper.style.opacity = "0";
  document.body.appendChild(helper);
  helper.select();
  document.execCommand("copy");
  document.body.removeChild(helper);
}

function getWhatsAppWrap() {
  let wrap = document.getElementById("whatsapp-order-wrap");
  if (!wrap) {
    wrap = document.createElement("div");
    wrap.id = "whatsapp-order-wrap";
    output.appendChild(wrap);
  }
  return wrap;
}

function renderWhatsAppOrderButton(data) {
  const wrap = getWhatsAppWrap();
  const items = data.selected_items || [];

  if (items.length === 0) {
    wrap.innerHTML = "";
    return;
  }

  const summaryText = buildOrderSummaryText(data);
  const waUrl = buildWhatsAppOrderUrl(data);

  wrap.innerHTML = `
    <div class="whatsapp-actions">
      <a href="${waUrl}" target="_blank" rel="noopener noreferrer" class="btn-whatsapp">
        Order Curated Outfit on WhatsApp
      </a>
      <button type="button" id="copy-summary-btn" class="btn-copy">
        Copy Order Summary
      </button>
    </div>
  `;

  const copyBtn = document.getElementById("copy-summary-btn");
  if (copyBtn) {
    copyBtn.addEventListener("click", async () => {
      try {
        await copyTextToClipboard(summaryText);
        copyBtn.textContent = "Copied Summary!";
        copyBtn.classList.add("copied");
        setTimeout(() => {
          copyBtn.textContent = "Copy Order Summary";
          copyBtn.classList.remove("copied");
        }, 2000);
      } catch (err) {
        copyBtn.textContent = "Copy Failed";
        setTimeout(() => {
          copyBtn.textContent = "Copy Order Summary";
        }, 2000);
      }
    });
  }
}

// ============================================================================
// 4. SAVED EDIT / WISHLIST DRAWER
// ============================================================================
function openWishlist() {
  wishlistDrawer?.classList.add("open");
  drawerBackdrop?.classList.add("open");
  wishlistDrawer?.setAttribute("aria-hidden", "false");
}

function closeWishlist() {
  wishlistDrawer?.classList.remove("open");
  drawerBackdrop?.classList.remove("open");
  wishlistDrawer?.setAttribute("aria-hidden", "true");
}

wishlistToggle?.addEventListener("click", openWishlist);
wishlistClose?.addEventListener("click", closeWishlist);
drawerBackdrop?.addEventListener("click", closeWishlist);

function syncSaveButtons() {
  document.querySelectorAll("[data-save-id]").forEach((btn) => {
    const isSaved = savedItemsMap.has(btn.dataset.saveId);
    btn.textContent = isSaved ? "Saved ✓" : "+ Save to Edit";
    btn.classList.toggle("saved", isSaved);
  });
}

function refreshWishlistUI() {
  const items = Array.from(savedItemsMap.values());
  if (wishlistCount) wishlistCount.textContent = String(items.length);

  const total = items.reduce((sum, item) => sum + Number(item.price || 0), 0);
  if (wishlistTotalEl) wishlistTotalEl.textContent = `₦${total.toLocaleString()} NGN`;

  if (!wishlistItemsEl || !wishlistWaBtn) return;

  if (items.length === 0) {
    wishlistItemsEl.innerHTML = `<p class="catalog-status">No pieces saved yet. Click "+ Save to Edit" on any garment.</p>`;
    wishlistWaBtn.style.display = "none";
    return;
  }

  wishlistItemsEl.innerHTML = items
    .map(
      (item) => `
      <div class="saved-row">
        <div>
          <strong>${item.name} (${item.id})</strong>
          <span>Size: ${item.fit_evaluation?.recommended_size || "N/A"} &bull; ₦${Number(item.price).toLocaleString()}</span>
        </div>
        <button type="button" class="btn-remove-saved" data-remove-id="${item.id}">Remove</button>
      </div>
    `
    )
    .join("");

  wishlistItemsEl.querySelectorAll("[data-remove-id]").forEach((btn) => {
    btn.addEventListener("click", () => {
      savedItemsMap.delete(btn.dataset.removeId);
      refreshWishlistUI();
      syncSaveButtons();
    });
  });

  wishlistWaBtn.href = buildWhatsAppOrderUrl({
    selected_items: items,
    total_price: total,
    currency: "NGN",
  });
  wishlistWaBtn.style.display = "inline-flex";
}

// ============================================================================
// 5. SIZE GUIDE MODAL, DRAG-AND-DROP PHOTO & KEYBOARD SHORTCUTS
// ============================================================================
function openSizeModal() {
  sizeModal?.classList.add("open");
}

function closeSizeModal() {
  sizeModal?.classList.remove("open");
}

sizeGuideBtn?.addEventListener("click", openSizeModal);
sizeModalClose?.addEventListener("click", closeSizeModal);
sizeModal?.addEventListener("click", (e) => {
  if (e.target === sizeModal) closeSizeModal();
});

function renderSelectedFileBadge(file) {
  if (!dropzoneCopyEl) return;
  const existing = dropzoneCopyEl.querySelector(".file-chip");
  if (existing) existing.remove();
  if (!file) return;

  const badge = document.createElement("span");
  badge.className = "file-chip";
  badge.textContent = `${file.name} (${Math.max(1, Math.round(file.size / 1024))} KB)`;
  dropzoneCopyEl.lastElementChild?.appendChild(badge);
}

function applyPhotoPreview(file) {
  if (!photoPreview) return;
  if (file) {
    photoPreview.src = URL.createObjectURL(file);
    photoPreview.style.display = "block";
    renderSelectedFileBadge(file);
  } else {
    photoPreview.style.display = "none";
    photoPreview.removeAttribute("src");
    renderSelectedFileBadge(null);
  }
}

imageInput?.addEventListener("change", () => {
  applyPhotoPreview(imageInput.files[0] || null);
});

if (dropzoneEl) {
  ["dragenter", "dragover"].forEach((evtName) => {
    dropzoneEl.addEventListener(evtName, (e) => {
      e.preventDefault();
      e.stopPropagation();
      dropzoneEl.classList.add("drag-over");
    });
  });

  ["dragleave", "drop"].forEach((evtName) => {
    dropzoneEl.addEventListener(evtName, (e) => {
      e.preventDefault();
      e.stopPropagation();
      dropzoneEl.classList.remove("drag-over");
    });
  });

  dropzoneEl.addEventListener("drop", (e) => {
    const droppedFile = e.dataTransfer?.files?.[0];
    if (!droppedFile || !droppedFile.type.startsWith("image/") || !imageInput) return;
    const transfer = new DataTransfer();
    transfer.items.add(droppedFile);
    imageInput.files = transfer.files;
    applyPhotoPreview(droppedFile);
  });
}

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    closeSizeModal();
    closeWishlist();
  } else if (e.altKey && e.key.toLowerCase() === "s") {
    e.preventDefault();
    userRequestInput?.scrollIntoView({ behavior: "smooth", block: "center" });
    userRequestInput?.focus();
  } else if (e.altKey && e.key.toLowerCase() === "w") {
    e.preventDefault();
    if (wishlistDrawer?.classList.contains("open")) {
      closeWishlist();
    } else {
      openWishlist();
    }
  }
});

// ============================================================================
// 6. LOOKBOOK PRESETS & STYLE DNA QUIZ
// ============================================================================
document.querySelectorAll(".btn-load-look").forEach((btn) => {
  btn.addEventListener("click", () => {
    if (userRequestInput) userRequestInput.value = btn.dataset.prompt || "";
    if (btn.dataset.budget && budgetInput) budgetInput.value = btn.dataset.budget;
    document.getElementById("studio")?.scrollIntoView({ behavior: "smooth" });
    userRequestInput?.focus();
  });
});

document.querySelectorAll(".preset-chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    if (userRequestInput) userRequestInput.value = chip.dataset.prompt || "";
    userRequestInput?.focus();
  });
});

const QUIZ_QUESTIONS = [
  {
    question: "1. Pick your ideal Saturday destination:",
    options: [
      { label: "Sunlit Garden Wedding", desc: "Outdoor vows, floral arches & champagne", vibe: "garden" },
      { label: "Candlelit Maitama Dinner", desc: "Evening glamour & architectural silhouettes", vibe: "evening" },
      { label: "Abuja Gallery & Terrace Brunch", desc: "Effortless tailoring & crisp layering", vibe: "brunch" },
    ],
  },
  {
    question: "2. Which fabric texture speaks to you most?",
    options: [
      { label: "Bold Structured Ankara", desc: "Vibrant heritage print that holds shape", vibe: "garden" },
      { label: "Luminous Sheer Organza", desc: "Soft movement with romantic volume", vibe: "evening" },
      { label: "Crisp Breathable Poplin", desc: "Clean lines with all-day comfort", vibe: "brunch" },
    ],
  },
  {
    question: "3. Choose your target outfit investment:",
    options: [
      { label: "Smart Edit (~₦45,000)", desc: "Focused statement piece under ₦45k", vibe: "brunch" },
      { label: "Balanced Look (~₦60,000)", desc: "Complete occasion pairing under ₦60k", vibe: "garden" },
      { label: "Full Atelier Edit (~₦80,000)", desc: "Layered luxury ensemble under ₦80k", vibe: "evening" },
    ],
  },
];

const STYLE_PERSONAS = {
  garden: {
    title: "The Abuja Garden Muse",
    summary: "You gravitate toward joyful print storytelling, structured waists, and daytime celebration pieces.",
    prompt: "Vibrant outfit for an outdoor garden wedding guest with structured waist tailoring",
    budget: "60000",
  },
  evening: {
    title: "The Maitama Evening Icon",
    summary: "You love fluid organza movement, dramatic proportions, and refined after-dark silhouettes.",
    prompt: "Elegant evening dinner reception outfit featuring flowing organza or statement dress",
    budget: "80000",
  },
  brunch: {
    title: "The Crisp Poplin Architect",
    summary: "You favor clean layering, breathable weaves, and modern day-to-night versatility.",
    prompt: "Chic smart-casual outfit for an afternoon brunch and gallery visit with structured layering",
    budget: "45000",
  },
};

function renderQuizStep() {
  if (!quizStageEl || !quizStepEl) return;

  if (quizIndex >= QUIZ_QUESTIONS.length) {
    const counts = { garden: 0, evening: 0, brunch: 0 };
    quizVotes.forEach((v) => {
      counts[v] = (counts[v] || 0) + 1;
    });
    const winnerKey = Object.entries(counts).sort((a, b) => b[1] - a[1])[0][0];
    const persona = STYLE_PERSONAS[winnerKey];

    quizStepEl.textContent = "Result Unlocked";
    quizStageEl.innerHTML = `
      <div class="quiz-result-box">
        <div style="max-width:560px;">
          <span class="eyebrow" style="margin-bottom:0.2rem;">YOUR STYLE ARCHETYPE</span>
          <h3 class="persona-title">${persona.title}</h3>
          <p style="margin:0;font-size:0.9rem;color:var(--ink-secondary);">${persona.summary}</p>
        </div>
        <div class="quiz-result-actions">
          <button type="button" id="apply-persona-btn" class="btn-primary">
            Style My "${persona.title}" Look
          </button>
          <button type="button" id="retake-quiz-btn" class="btn-secondary">
            Retake Quiz
          </button>
        </div>
      </div>
    `;

    document.getElementById("apply-persona-btn")?.addEventListener("click", () => {
      if (userRequestInput) userRequestInput.value = persona.prompt;
      if (budgetInput) budgetInput.value = persona.budget;
      document.getElementById("studio")?.scrollIntoView({ behavior: "smooth" });
      userRequestInput?.focus();
    });

    document.getElementById("retake-quiz-btn")?.addEventListener("click", () => {
      quizIndex = 0;
      quizVotes = [];
      renderQuizStep();
    });
    return;
  }

  const current = QUIZ_QUESTIONS[quizIndex];
  quizStepEl.textContent = `Question ${quizIndex + 1} of ${QUIZ_QUESTIONS.length}`;
  quizStageEl.innerHTML = `
    <p class="quiz-question">${current.question}</p>
    <div class="quiz-options">
      ${current.options
        .map(
          (opt) => `
          <button type="button" class="quiz-option-btn" data-vibe="${opt.vibe}">
            <strong>${opt.label}</strong>
            <span>${opt.desc}</span>
          </button>
        `
        )
        .join("")}
    </div>
  `;

  quizStageEl.querySelectorAll("[data-vibe]").forEach((btn) => {
    btn.addEventListener("click", () => {
      quizVotes.push(btn.dataset.vibe);
      quizIndex += 1;
      renderQuizStep();
    });
  });
}

// ============================================================================
// 7. FILTERABLE CATALOG GRID
// ============================================================================
function buildCategoryPills(items) {
  if (!catalogCategoriesEl) return;
  const categories = Array.from(
    new Set(
      items
        .map((item) => String(item.category || "").trim())
        .filter(Boolean)
    )
  ).sort((a, b) => a.localeCompare(b));

  catalogCategoriesEl.innerHTML = [
    `<button type="button" class="filter-pill ${activeCatalogCategory === "all" ? "active" : ""}" data-category="all">All Pieces</button>`,
    ...categories.map(
      (cat) =>
        `<button type="button" class="filter-pill ${activeCatalogCategory.toLowerCase() === cat.toLowerCase() ? "active" : ""}" data-category="${cat}">${cat}</button>`
    ),
  ].join("");

  catalogCategoriesEl.querySelectorAll("[data-category]").forEach((btn) => {
    btn.addEventListener("click", () => {
      activeCatalogCategory = btn.dataset.category || "all";
      catalogCategoriesEl
        .querySelectorAll(".filter-pill")
        .forEach((p) => p.classList.toggle("active", p === btn));
      loadCatalog();
    });
  });
}

function renderCatalogGrid(items) {
  if (!catalogGridEl) return;

  if (!items || items.length === 0) {
    catalogGridEl.innerHTML = `<p class="catalog-status">No catalog pieces match your current filters.</p>`;
    return;
  }

  const catalogMap = new Map(items.map((it) => [it.id, it]));

  catalogGridEl.innerHTML = items
    .map((item) => {
      const imgSrc = resolveImageUrl(item.image_path);
      const isSaved = savedItemsMap.has(item.id);
      const sizesText = Array.isArray(item.sizes)
        ? item.sizes.join(", ")
        : item.recommended_size || "Standard";

      return `
        <article class="catalog-card">
          ${imgSrc ? `<img src="${imgSrc}" alt="${item.name}" onerror="this.style.display='none'" />` : ""}
          <div class="catalog-card-body">
            <div class="catalog-card-top">
              <h3 class="catalog-card-title">${item.name}</h3>
              <span class="catalog-card-price">₦${Number(item.price || 0).toLocaleString()}</span>
            </div>
            <div class="catalog-card-meta">
              <strong>${item.id}</strong> &bull; ${item.category || "Atelier"} &bull; ${item.fabric || "Quality weave"}
            </div>
            <div class="catalog-card-meta">Sizes: ${sizesText}</div>
            <div class="catalog-card-actions">
              <button
                type="button"
                class="btn-save-item ${isSaved ? "saved" : ""}"
                data-catalog-save-id="${item.id}"
              >
                ${isSaved ? "Saved ✓" : "+ Save to Edit"}
              </button>
              <button
                type="button"
                class="btn-style-item"
                data-style-item-name="${item.name}"
                data-style-item-price="${item.price || 60000}"
              >
                Style Around Piece
              </button>
            </div>
          </div>
        </article>
      `;
    })
    .join("");

  catalogGridEl.querySelectorAll("[data-catalog-save-id]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = btn.dataset.catalogSaveId;
      const found = catalogMap.get(id);
      if (!found) return;
      if (savedItemsMap.has(id)) {
        savedItemsMap.delete(id);
      } else {
        savedItemsMap.set(id, found);
      }
      refreshWishlistUI();
      syncSaveButtons();
      renderCatalogGrid(items);
    });
  });

  catalogGridEl.querySelectorAll("[data-style-item-name]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const itemName = btn.dataset.styleItemName || "";
      const itemPrice = Number(btn.dataset.styleItemPrice || 60000);
      if (userRequestInput) {
        userRequestInput.value = `Style an outfit featuring ${itemName}`;
      }
      if (budgetInput) {
        const currentBudget = Number(budgetInput.value || 0);
        if (currentBudget < itemPrice) {
          budgetInput.value = String(itemPrice + 25000);
        }
      }
      document.getElementById("studio")?.scrollIntoView({ behavior: "smooth" });
      userRequestInput?.focus();
    });
  });
}

async function loadCatalog() {
  if (!catalogGridEl || !catalogStatusEl) return;
  const params = new URLSearchParams();
  if (activeCatalogCategory && activeCatalogCategory !== "all") {
    params.set("category", activeCatalogCategory);
  }
  const searchVal = catalogSearchInput?.value?.trim();
  if (searchVal) params.set("search", searchVal);

  const maxPriceVal = catalogMaxPriceInput?.value?.trim();
  if (maxPriceVal) params.set("max_price", maxPriceVal);

  const queryString = params.toString();
  const url = `${API_BASE}/api/catalog${queryString ? `?${queryString}` : ""}`;
  catalogStatusEl.textContent = "Updating catalog...";

  try {
    const res = await fetch(url);
    const data = await res.json();
    if (!res.ok) {
      catalogStatusEl.textContent = data.detail || "Could not load catalog.";
      return;
    }

    const items = data.items || [];
    if (allCatalogItems.length === 0 && !queryString) {
      allCatalogItems = items;
      buildCategoryPills(items);
    }

    catalogStatusEl.textContent = `Showing ${items.length} ${items.length === 1 ? "piece" : "pieces"} in NGN (₦)`;
    renderCatalogGrid(items);
  } catch (err) {
    catalogStatusEl.textContent = `Failed to reach /api/catalog: ${err.message}`;
  }
}

catalogSearchInput?.addEventListener("input", () => loadCatalog());
catalogMaxPriceInput?.addEventListener("input", () => loadCatalog());
catalogResetBtn?.addEventListener("click", () => {
  activeCatalogCategory = "all";
  if (catalogSearchInput) catalogSearchInput.value = "";
  if (catalogMaxPriceInput) catalogMaxPriceInput.value = "";
  catalogCategoriesEl?.querySelectorAll(".filter-pill").forEach((pill) => {
    pill.classList.toggle("active", pill.dataset.category === "all");
  });
  loadCatalog();
});

// ============================================================================
// 8. AI FIT STUDIO FORM SUBMISSION & RESET
// ============================================================================
clearBtn?.addEventListener("click", () => {
  form?.reset();
  applyPhotoPreview(null);
  const wrap = document.getElementById("whatsapp-order-wrap");
  if (wrap) wrap.innerHTML = "";
  if (output) {
    output.innerHTML = "";
    output.style.display = "none";
  }
  if (emptyState) emptyState.style.display = "block";
});

form?.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (submitBtn) {
    submitBtn.disabled = true;
    submitBtn.textContent = "Curating Look...";
  }
  if (emptyState) emptyState.style.display = "none";
  if (output) {
    output.style.display = "block";
    output.innerHTML = `
      <div class="loading-card">
        <div class="spinner"></div>
        <p><strong>Analyzing proportions &amp; fabric tolerances...</strong></p>
        <p style="font-size:0.84rem;">Matching pieces strictly within your Naira budget.</p>
      </div>
      <div id="whatsapp-order-wrap"></div>
    `;
  }

  const formData = new FormData();
  formData.append("user_request", userRequestInput?.value || "");
  formData.append("total_budget", budgetInput?.value || "60000");

  const heightVal = document.getElementById("height_cm")?.value;
  const imageFile = imageInput?.files?.[0];

  if (heightVal) formData.append("height_cm", heightVal);
  if (imageFile) formData.append("image", imageFile);

  try {
    const res = await fetch(`${API_BASE}/api/outfit-recommendation`, {
      method: "POST",
      body: formData,
    });
    const data = await res.json();

    if (!res.ok) {
      output.innerHTML = `
        <div class="error-banner">
          <strong>Unable to generate look:</strong> ${data.detail || "Request failed"}
        </div>
        <div id="whatsapp-order-wrap"></div>
      `;
      return;
    }

    const meas = data.fit_profile?.measurements_cm;
    const measHtml = meas
      ? `
        <div class="measurements-grid">
          <div class="meas-tile"><span>Chest</span><strong>${meas.chest} cm</strong></div>
          <div class="meas-tile"><span>Waist</span><strong>${meas.waist} cm</strong></div>
          <div class="meas-tile"><span>Hip</span><strong>${meas.hip} cm</strong></div>
          <div class="meas-tile"><span>Shoulder</span><strong>${meas.shoulder_width} cm</strong></div>
        </div>
      `
      : `
        <div class="no-photo-banner">
          No full-body photo supplied — displaying catalog recommendations using general size guidance.
        </div>
      `;

    const items = data.selected_items || [];
    const itemsHtml = items
      .map((item) => {
        const fe = item.fit_evaluation || {};
        const imgSrc = resolveImageUrl(item.image_path);
        const imgTag = imgSrc
          ? `<img src="${imgSrc}" alt="${item.name}" onerror="this.style.display='none'" />`
          : "";
        const isSaved = savedItemsMap.has(item.id);

        return `
          <article class="item-card">
            ${imgTag}
            <div class="item-body">
              <div class="item-header">
                <div>
                  <span class="item-name">${item.name}</span>
                  <span class="item-sku">&bull; ${item.id}</span>
                </div>
                <span class="item-price">₦${Number(item.price).toLocaleString()}</span>
              </div>
              <div class="item-tags">
                ${renderFitBadge(fe.fit_status)}
                <span class="size-pill">Size: <strong>${fe.recommended_size || "N/A"}</strong></span>
                <button type="button" class="btn-save-item ${isSaved ? "saved" : ""}" data-save-id="${item.id}">
                  ${isSaved ? "Saved ✓" : "+ Save to Edit"}
                </button>
              </div>
              <div class="item-specs">
                <div><strong>Fabric:</strong> ${item.fabric || "N/A"}</div>
                <div><strong>Fit Deltas:</strong> ${formatDeltas(fe.dimension_deltas)}</div>
              </div>
            </div>
          </article>
        `;
      })
      .join("");

    output.innerHTML = `
      <div class="summary-banner">
        <div>
          <span class="summary-label">Atelier Recommendation</span>
          <h3 class="summary-title">Your Curated Edit</h3>
        </div>
        <div class="total-badge">
          <span>Verified Total</span>
          <strong>₦${Number(data.total_price || 0).toLocaleString()} ${data.currency || "NGN"}</strong>
        </div>
      </div>

      ${measHtml}

      <div class="notes-grid">
        <div class="note-card">
          <h4>Tailoring &amp; Fit Note</h4>
          <p>${data.custom_fit_note || "Standard catalog sizing applies."}</p>
        </div>
        <div class="note-card">
          <h4>Stylist Direction</h4>
          <p>${data.styling_advice || ""}</p>
        </div>
      </div>

      <div id="whatsapp-order-wrap"></div>

      <h4 class="section-heading">Selected Pieces (${items.length})</h4>
      <div class="items-list">
        ${itemsHtml || "<p>No items matched within your budget.</p>"}
      </div>
    `;

    const itemLookup = new Map(items.map((it) => [it.id, it]));
    output.querySelectorAll("[data-save-id]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.dataset.saveId;
        if (savedItemsMap.has(id)) {
          savedItemsMap.delete(id);
        } else if (itemLookup.has(id)) {
          savedItemsMap.set(id, itemLookup.get(id));
        }
        refreshWishlistUI();
        syncSaveButtons();
      });
    });

    renderWhatsAppOrderButton(data);
  } catch (err) {
    output.innerHTML = `
      <div class="error-banner">
        <strong>Network error:</strong> ${err.message}
      </div>
      <div id="whatsapp-order-wrap"></div>
    `;
  } finally {
    if (submitBtn) {
      submitBtn.disabled = false;
      submitBtn.textContent = "Curate My Look";
    }
  }
});

// ============================================================================
// 9. INITIALIZATION
// ============================================================================
applyTheme(localStorage.getItem("cyhara_theme"));
refreshWishlistUI();
renderQuizStep();
loadCatalog();