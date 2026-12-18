import { renderHeader } from "../../components/shared/header.js?v=11";
import { renderFooter } from "../../components/shared/footer.js?v=11";
import { showToast } from "../../components/shared/toast.js?v=11";
import { apiClient, API_BASE_URL, tokenManager } from "../../services/apiClient.js?v=11";
import { cartStore } from "../../stores/cartStore.js?v=11";

renderHeader();
renderFooter();

const CATEGORIES = [
  { id: "ALL", name: "Tất cả" },
  { id: "TIVI", name: "Ti vi" },
  { id: "DIEU_HOA", name: "Điều hòa" },
  { id: "TU_LANH", name: "Tủ lạnh" },
  { id: "QUAT_DIEN", name: "Quạt điện" },
  { id: "NOI_COM", name: "Nồi cơm điện" },
];

const PRICE_RANGES = [
  { id: "ALL", label: "Tất cả mức giá", min: 0, max: Infinity },
  { id: "UNDER_3M", label: "Dưới 3 triệu", min: 0, max: 3000000 },
  { id: "3M_8M", label: "3 - 8 triệu", min: 3000000, max: 8000000 },
  { id: "8M_15M", label: "8 - 15 triệu", min: 8000000, max: 15000000 },
  { id: "OVER_15M", label: "Trên 15 triệu", min: 15000000, max: Infinity },
];

const PAGE_BATCH_SIZE = 12;
const CACHE_KEY = "ph_products_cache_v11";

let state = {
  products: [],
  filtered: [],
  visibleCount: PAGE_BATCH_SIZE,
  loading: true,
  error: "",
  apiOrigin: API_BASE_URL.replace(/\/api$/, ""),
  category:
    new URLSearchParams(window.location.search)
      .get("category")
      ?.toUpperCase()
      .replace(/-/g, "_") || "ALL",
  brand: "ALL",
  priceRange: "ALL",
  spec: "ALL",
  color: "ALL",
  sort: "NEWEST",
  keyword: new URLSearchParams(window.location.search).get("q") || "",
};

let isFetching = false;

function formatVND(amount) {
  return Number(amount || 0).toLocaleString("vi-VN") + "₫";
}

function normalizeImageUrl(rawUrl) {
  if (!rawUrl || typeof rawUrl !== "string") return "";
  if (
    rawUrl.startsWith("http://") ||
    rawUrl.startsWith("https://") ||
    rawUrl.startsWith("data:")
  ) {
    return rawUrl;
  }
  return `${state.apiOrigin}${rawUrl.startsWith("/") ? rawUrl : "/" + rawUrl}`;
}

function getPlaceholderSvg(category) {
  const map = {
    TIVI: '<svg width="56" height="56" viewBox="0 0 24 24" fill="none" stroke="#94a3b8" stroke-width="1.6"><rect x="2" y="4" width="20" height="13" rx="2"/><path d="M8 21h8"/><path d="M12 17v4"/></svg>',
    DIEU_HOA:
      '<svg width="56" height="56" viewBox="0 0 24 24" fill="none" stroke="#94a3b8" stroke-width="1.6"><rect x="2" y="4" width="20" height="9" rx="2"/><path d="M6 13h12"/><path d="M7 17c0 1.5-1 2.5-1 3"/><path d="M12 17c0 1.5-1 2.5-1 3"/><path d="M17 17c0 1.5-1 2.5-1 3"/></svg>',
    TU_LANH:
      '<svg width="56" height="56" viewBox="0 0 24 24" fill="none" stroke="#94a3b8" stroke-width="1.6"><rect x="5" y="2" width="14" height="20" rx="2"/><line x1="5" y1="10" x2="19" y2="10"/><line x1="8" y1="6" x2="8" y2="8"/><line x1="8" y1="14" x2="8" y2="17"/></svg>',
    QUAT_DIEN:
      '<svg width="56" height="56" viewBox="0 0 24 24" fill="none" stroke="#94a3b8" stroke-width="1.6"><circle cx="12" cy="10" r="6"/><circle cx="12" cy="10" r="1.5"/><path d="M12 16v5"/><path d="M8 21h8"/></svg>',
    NOI_COM:
      '<svg width="56" height="56" viewBox="0 0 24 24" fill="none" stroke="#94a3b8" stroke-width="1.6"><path d="M4 11h16v5a4 4 0 0 1-4 4H8a4 4 0 0 1-4-4v-5z"/><path d="M5 11a7 7 0 0 1 14 0"/><path d="M10 4h4"/></svg>',
  };
  return map[category] || map.TIVI;
}

function mapProductFromApi(p) {
  const variants = Array.isArray(p.variants) ? p.variants : [];
  const availableVariant = variants.find((variant) => {
    const id = variant.variantId ?? variant.id;
    return Number.isInteger(Number(id)) && Number(variant.stockQty) > 0;
  });
  const variantId =
    p.variantId ?? availableVariant?.variantId ?? availableVariant?.id ?? null;
  const price = Number(
    p.price ?? availableVariant?.price ?? p.salePrice ?? p.sellingPrice ?? 0,
  );
  const originalPrice = Number(
    p.originalPrice ?? p.listPrice ?? p.oldPrice ?? 0,
  );
  const soldCount = Number(p.soldCount ?? p.totalSold ?? p.sold ?? 0);
  const catRaw = (
    p.categoryCode ||
    p.category?.code ||
    p.categorySlug ||
    p.categoryName ||
    ""
  ).toUpperCase();

  let normalizedCat = "OTHER";
  if (catRaw.includes("TIVI") || catRaw.includes("TV")) normalizedCat = "TIVI";
  else if (
    catRaw.includes("DIEU_HOA") ||
    catRaw.includes("ĐIỀU HÒA") ||
    catRaw.includes("AIR")
  )
    normalizedCat = "DIEU_HOA";
  else if (
    catRaw.includes("TU_LANH") ||
    catRaw.includes("TỦ LẠNH") ||
    catRaw.includes("FRIDGE")
  )
    normalizedCat = "TU_LANH";
  else if (
    catRaw.includes("QUAT") ||
    catRaw.includes("QUẠT") ||
    catRaw.includes("FAN")
  )
    normalizedCat = "QUAT_DIEN";
  else if (
    catRaw.includes("NOI_COM") ||
    catRaw.includes("NỒI CƠM") ||
    catRaw.includes("COOKER")
  )
    normalizedCat = "NOI_COM";

  const img =
    p.imageUrl ||
    p.thumbnail ||
    p.mainImage ||
    (Array.isArray(p.images) && p.images.length > 0
      ? typeof p.images[0] === "string"
        ? p.images[0]
        : p.images[0]?.url
      : "");

  return {
    id: p.id ?? p.productId,
    productId: p.productId ?? p.id,
    variantId,
    name: p.name || p.productName || "Sản phẩm",
    category: normalizedCat,
    categoryLabel: p.category?.name || p.categoryName || "",
    brand: (p.brand || p.brandName || "").trim(),
    price,
    originalPrice: originalPrice > price ? originalPrice : 0,
    soldCount,
    stock: Number(p.stock ?? p.quantity ?? availableVariant?.stockQty ?? 0),
    warrantyMonths: Number(p.warrantyMonths ?? 12),
    specs: p.shortDescription || p.specifications || p.description || "",
    variantSpecs: Array.from(new Set(variants.map((v) => String(v.spec || v.storage || "").trim()).filter(Boolean))),
    variantColors: Array.from(new Set(variants.map((v) => String(v.color || "").trim()).filter(Boolean))),
    imageUrl: normalizeImageUrl(img),
  };
}

function getProductPage(response) {
  const body = response?.data || response;
  const items = Array.isArray(body?.result)
    ? body.result
    : Array.isArray(body?.content)
      ? body.content
      : Array.isArray(body?.items)
        ? body.items
        : Array.isArray(body?.products)
          ? body.products
          : Array.isArray(body)
            ? body
            : [];
  const meta = body?.meta || body;
  const pages = Number(meta?.pages ?? meta?.totalPages ?? 1);

  return {
    items,
    pages: Number.isFinite(pages) && pages > 0 ? pages : 1,
  };
}

async function fetchAllProducts() {
  const pageSize = 100;
  const firstPage = getProductPage(
    await apiClient.getProducts({ current: 1, pageSize }),
  );
  const products = [...firstPage.items];

  for (let current = 2; current <= firstPage.pages; current++) {
    const page = getProductPage(
      await apiClient.getProducts({ current, pageSize }),
    );
    products.push(...page.items);
  }

  return products;
}

async function fetchProductsFromBackend(forceRefresh = false) {
  if (isFetching) return;
  isFetching = true;

  if (!forceRefresh) {
    try {
      const cached = sessionStorage.getItem(CACHE_KEY);
      if (cached) {
        const parsed = JSON.parse(cached);
        if (Array.isArray(parsed) && parsed.length > 0) {
          state.products = parsed;
          state.loading = false;
          applyFiltersAndRender();
        }
      }
    } catch (_) {}
  }

  try {
    const rawList = await fetchAllProducts();

    state.products = rawList.map(mapProductFromApi);
    state.error = "";
    try {
      sessionStorage.setItem(CACHE_KEY, JSON.stringify(state.products));
    } catch (_) {}
  } catch (err) {
    if (!state.products.length) {
      state.error = `Không thể tải danh sách sản phẩm từ máy chủ (${state.apiOrigin}).`;
      showToast("Lỗi kết nối máy chủ Backend", "error");
    }
  } finally {
    isFetching = false;
    state.loading = false;
    populateBrandOptions();
    applyFiltersAndRender();
  }
}

function populateBrandOptions() {
  const brandSelect = document.getElementById("ph-brand-select");
  if (brandSelect) {
    const uniqueBrands = Array.from(
      new Set(
        state.products.map((p) => p.brand).filter((b) => b && b.length > 0),
      ),
    ).sort((a, b) => a.localeCompare(b, "vi"));

    brandSelect.innerHTML = `
      <option value="ALL">Thương hiệu: Tất cả</option>
      ${uniqueBrands
        .map(
          (b) =>
            `<option value="${b}" ${state.brand === b ? "selected" : ""}>${b}</option>`,
        )
        .join("")}
    `;
  }

  const specSelect = document.getElementById("ph-spec-select");
  if (specSelect) {
    const uniqueSpecs = Array.from(
      new Set(
        state.products.flatMap((p) => (Array.isArray(p.variantSpecs) ? p.variantSpecs : [])).filter(Boolean),
      ),
    ).sort((a, b) => a.localeCompare(b, "vi"));

    specSelect.innerHTML = `
      <option value="ALL">Công suất / Thông số: Tất cả</option>
      ${uniqueSpecs
        .map(
          (s) =>
            `<option value="${s}" ${state.spec === s ? "selected" : ""}>${s}</option>`,
        )
        .join("")}
    `;
  }

  const colorSelect = document.getElementById("ph-color-select");
  if (colorSelect) {
    const uniqueColors = Array.from(
      new Set(
        state.products.flatMap((p) => (Array.isArray(p.variantColors) ? p.variantColors : [])).filter(Boolean),
      ),
    ).sort((a, b) => a.localeCompare(b, "vi"));

    colorSelect.innerHTML = `
      <option value="ALL">Màu sắc: Tất cả</option>
      ${uniqueColors
        .map(
          (c) =>
            `<option value="${c}" ${state.color === c ? "selected" : ""}>${c}</option>`,
        )
        .join("")}
    `;
  }
}

function applyFiltersAndRender(resetBatch = true) {
  if (resetBatch) {
    state.visibleCount = PAGE_BATCH_SIZE;
  }

  const priceObj =
    PRICE_RANGES.find((r) => r.id === state.priceRange) || PRICE_RANGES[0];
  const kw = state.keyword.trim().toLowerCase();

  let list = state.products.filter((p) => {
    const matchCat = state.category === "ALL" || p.category === state.category;
    const matchBrand =
      state.brand === "ALL" ||
      p.brand.toLowerCase() === state.brand.toLowerCase();
    const matchPrice = p.price >= priceObj.min && p.price <= priceObj.max;
    const matchKw =
      !kw ||
      p.name.toLowerCase().includes(kw) ||
      p.brand.toLowerCase().includes(kw) ||
      p.specs.toLowerCase().includes(kw);
    const matchSpec =
      state.spec === "ALL" ||
      (Array.isArray(p.variantSpecs) && p.variantSpecs.includes(state.spec)) ||
      (p.specs && p.specs.toLowerCase().includes(state.spec.toLowerCase()));
    const matchColor =
      state.color === "ALL" ||
      (Array.isArray(p.variantColors) &&
        p.variantColors.some((c) => c.toLowerCase() === state.color.toLowerCase()));
    return matchCat && matchBrand && matchPrice && matchKw && matchSpec && matchColor;
  });

  if (state.sort === "PRICE_ASC") {
    list.sort((a, b) => a.price - b.price);
  } else if (state.sort === "PRICE_DESC") {
    list.sort((a, b) => b.price - a.price);
  } else if (state.sort === "NEWEST") {
    list.sort((a, b) => Number(b.id) - Number(a.id));
  }

  state.filtered = list;
  updateActiveFilterUI();
  renderProductsBatch();
}

function updateActiveFilterUI() {
  document.querySelectorAll("[data-cat-chip]").forEach((btn) => {
    const active = btn.getAttribute("data-cat-chip") === state.category;
    btn.style.background = active ? "#dc2626" : "#ffffff";
    btn.style.color = active ? "#ffffff" : "#334155";
    btn.style.borderColor = active ? "#dc2626" : "#e2e8f0";
  });

  document.querySelectorAll("[data-sort-tab]").forEach((btn) => {
    const val = btn.getAttribute("data-sort-tab");
    const active =
      (val === "ALL" && state.sort === "NEWEST") ||
      (val === "PRICE_ASC" && state.sort === "PRICE_ASC") ||
      (val === "PRICE_DESC" && state.sort === "PRICE_DESC");

    btn.style.background = active ? "#dc2626" : "#ffffff";
    btn.style.color = active ? "#ffffff" : "#334155";
    btn.style.borderColor = active ? "#dc2626" : "#e2e8f0";
  });

  const countEl = document.getElementById("ph-total-count");
  if (countEl) {
    countEl.textContent = state.loading
      ? "Đang tải..."
      : `${state.filtered.length} sản phẩm`;
  }
}

function renderSkeletonCards(count = 8) {
  return Array.from({ length: count })
    .map(
      () => `
      <div style="background:#ffffff;border:1px solid #e2e8f0;border-radius:16px;overflow:hidden;padding:14px;">
        <div class="ph-skeleton" style="height:170px;border-radius:12px;margin-bottom:12px;"></div>
        <div class="ph-skeleton" style="height:12px;width:45%;border-radius:6px;margin-bottom:8px;"></div>
        <div class="ph-skeleton" style="height:16px;width:90%;border-radius:6px;margin-bottom:6px;"></div>
        <div class="ph-skeleton" style="height:22px;width:55%;border-radius:6px;margin-bottom:12px;"></div>
        <div class="ph-skeleton" style="height:36px;width:100%;border-radius:10px;"></div>
      </div>
    `,
    )
    .join("");
}

function renderProductCardHtml(p) {
  const discountPct =
    p.originalPrice > p.price
      ? Math.round(((p.originalPrice - p.price) / p.originalPrice) * 100)
      : 0;

  return `
    <article class="ph-product-card" style="background:#ffffff;border:1px solid #e2e8f0;border-radius:16px;overflow:hidden;display:flex;flex-direction:column;">
      <a href="/customer/product-detail.html?id=${p.id}" style="position:relative;display:flex;align-items:center;justify-content:center;height:185px;background:#f8fafc;padding:14px;text-decoration:none;overflow:hidden;">
        ${
          discountPct > 0
            ? `<span style="position:absolute;top:10px;right:10px;z-index:2;padding:3px 8px;border-radius:6px;background:#fef2f2;color:#dc2626;border:1px solid #fecaca;font-size:11px;font-weight:800;">
                -${discountPct}%
              </span>`
            : ""
        }

        ${
          p.imageUrl
            ? `<img
                src="${p.imageUrl}"
                alt="${p.name.replace(/"/g, "&quot;")}"
                loading="lazy"
                decoding="async"
                onerror="this.style.display='none';this.nextElementSibling.style.display='flex';"
                style="max-height:150px;max-width:100%;object-fit:contain;"
              />
              <div style="display:none;flex-direction:column;align-items:center;gap:4px;">
                ${getPlaceholderSvg(p.category)}
              </div>`
            : `<div style="display:flex;flex-direction:column;align-items:center;gap:4px;">
                ${getPlaceholderSvg(p.category)}
              </div>`
        }
      </a>

      <div style="padding:14px;flex:1;display:flex;flex-direction:column;justify-content:space-between;">
        <div>
          <div style="display:flex;align-items:center;justify-content:space-between;font-size:11.5px;color:#64748b;margin-bottom:5px;">
            <span style="font-weight:700;color:#0f172a;">${p.brand || p.categoryLabel || "Chính hãng"}</span>
            <span>BH ${p.warrantyMonths}T</span>
          </div>

          <a href="/customer/product-detail.html?id=${p.id}" style="display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;font-size:14px;font-weight:700;color:#0f172a;line-height:1.4;text-decoration:none;margin-bottom:8px;min-height:39px;">
            ${p.name}
          </a>
        </div>

        <div>
          <div style="display:flex;align-items:baseline;gap:7px;flex-wrap:wrap;margin-bottom:6px;">
            <span style="font-size:17px;font-weight:800;color:#dc2626;">${formatVND(p.price)}</span>
            ${
              p.originalPrice > p.price
                ? `<span style="font-size:12px;color:#94a3b8;text-decoration:line-through;">${formatVND(p.originalPrice)}</span>`
                : ""
            }
          </div>

          <div style="display:flex;align-items:center;justify-content:space-between;font-size:11.5px;color:#64748b;margin-bottom:10px;">
            <span>${p.stock > 0 ? "Sẵn hàng" : '<span style="color:#dc2626;font-weight:600;">Tạm hết</span>'}</span>
            <span>Đã bán <strong style="color:#0f172a;">${p.soldCount}</strong></span>
          </div>

          <button
            type="button"
            data-add-cart="${p.id}"
            ${p.stock <= 0 || !p.variantId ? "disabled" : ""}
            style="width:100%;height:36px;border-radius:10px;border:none;background:${p.stock > 0 && p.variantId ? "#0f172a" : "#cbd5e1"};color:#ffffff;font-size:12.5px;font-weight:600;cursor:${p.stock > 0 && p.variantId ? "pointer" : "not-allowed"};"
          >
            ${p.stock <= 0 ? "Hết hàng" : p.variantId ? "+ Thêm vào giỏ" : "Chưa có phiên bản"}
          </button>
        </div>
      </div>
    </article>
  `;
}

function renderProductsBatch() {
  const grid = document.getElementById("ph-products-grid");
  const loadMoreWrap = document.getElementById("ph-load-more-wrap");
  if (!grid) return;

  if (state.loading && !state.products.length) {
    grid.innerHTML = renderSkeletonCards(8);
    if (loadMoreWrap) loadMoreWrap.innerHTML = "";
    return;
  }

  if (state.error && !state.products.length) {
    grid.innerHTML = `
      <div style="grid-column:1/-1;background:#ffffff;border:1px solid #fecaca;border-radius:16px;padding:40px 20px;text-align:center;">
        <div style="font-size:15px;font-weight:700;color:#dc2626;margin-bottom:6px;">${state.error}</div>
        <button type="button" id="ph-retry-fetch" style="margin-top:10px;padding:9px 18px;border-radius:10px;border:none;background:#dc2626;color:#fff;font-size:13px;font-weight:600;cursor:pointer;">
          Thử tải lại
        </button>
      </div>
    `;
    document.getElementById("ph-retry-fetch")?.addEventListener("click", () => {
      state.loading = true;
      renderProductsBatch();
      fetchProductsFromBackend(true);
    });
    if (loadMoreWrap) loadMoreWrap.innerHTML = "";
    return;
  }

  if (!state.filtered.length) {
    grid.innerHTML = `
      <div style="grid-column:1/-1;background:#ffffff;border:1px solid #e2e8f0;border-radius:16px;padding:44px 20px;text-align:center;">
        <div style="font-size:15px;font-weight:700;color:#0f172a;margin-bottom:6px;">Không có sản phẩm nào phù hợp</div>
        <button type="button" id="ph-empty-reset" style="margin-top:10px;padding:8px 16px;border-radius:10px;border:none;background:#dc2626;color:#fff;font-size:13px;font-weight:600;cursor:pointer;">
          Đặt lại bộ lọc
        </button>
      </div>
    `;
    document
      .getElementById("ph-empty-reset")
      ?.addEventListener("click", resetFilters);
    if (loadMoreWrap) loadMoreWrap.innerHTML = "";
    return;
  }

  const slice = state.filtered.slice(0, state.visibleCount);
  grid.innerHTML = slice.map(renderProductCardHtml).join("");

  if (loadMoreWrap) {
    const remaining = state.filtered.length - slice.length;
    if (remaining > 0) {
      loadMoreWrap.innerHTML = `
        <div id="ph-lazy-sentinel" style="padding:20px 0;text-align:center;">
          <button type="button" id="ph-load-more-btn" style="padding:10px 22px;border-radius:999px;border:1px solid #cbd5e1;background:#ffffff;color:#0f172a;font-size:13px;font-weight:600;cursor:pointer;">
            Tải thêm sản phẩm (còn ${remaining})
          </button>
        </div>
      `;
      document
        .getElementById("ph-load-more-btn")
        ?.addEventListener("click", loadMoreItems);
    } else {
      loadMoreWrap.innerHTML = "";
    }
  }
}

function loadMoreItems() {
  if (state.visibleCount >= state.filtered.length) return;
  state.visibleCount += PAGE_BATCH_SIZE;
  renderProductsBatch();
}

function setupLazyScrollObserver() {
  if (sentinelObserver) {
    sentinelObserver.disconnect();
    sentinelObserver = null;
  }
  const sentinel = document.getElementById("ph-lazy-sentinel");
  if (!sentinel || !("IntersectionObserver" in window)) return;

  sentinelObserver = new IntersectionObserver(
    (entries) => {
      if (entries.some((entry) => entry.isIntersecting)) {
        sentinelObserver.disconnect();
        loadMoreItems();
      }
    },
    { rootMargin: "200px" },
  );
  sentinelObserver.observe(sentinel);
}

function resetFilters() {
  state.category = "ALL";
  state.brand = "ALL";
  state.priceRange = "ALL";
  state.spec = "ALL";
  state.color = "ALL";
  state.sort = "NEWEST";
  state.keyword = "";
  const priceEl = document.getElementById("ph-price-select");
  const brandEl = document.getElementById("ph-brand-select");
  const specEl = document.getElementById("ph-spec-select");
  const colorEl = document.getElementById("ph-color-select");
  const searchEl = document.getElementById("header-search-input");
  if (priceEl) priceEl.value = "ALL";
  if (brandEl) brandEl.value = "ALL";
  if (specEl) specEl.value = "ALL";
  if (colorEl) colorEl.value = "ALL";
  if (searchEl) searchEl.value = "";
  applyFiltersAndRender(true);
}

function renderHomeLayout() {
  const legacySidebars = document.querySelectorAll(
    "aside, .sidebar, .filter-sidebar, #filter-sidebar",
  );
  legacySidebars.forEach((el) => el.remove());

  const mainEl =
    document.querySelector("main") || document.getElementById("app-main");
  if (!mainEl) return;

  mainEl.innerHTML = `
    <style>
      .ph-skeleton {
        background: linear-gradient(90deg, #f1f5f9 25%, #e2e8f0 50%, #f1f5f9 75%);
        background-size: 200% 100%;
        animation: phShimmer 1.2s infinite linear;
      }
      @keyframes phShimmer {
        0% { background-position: 200% 0; }
        100% { background-position: -200% 0; }
      }
      .ph-product-card {
        transition: transform 0.16s ease, box-shadow 0.16s ease;
      }
      .ph-product-card:hover {
        transform: translateY(-2px);
        box-shadow: 0 10px 22px rgba(15, 23, 42, 0.08);
      }
      .ph-filter-bar {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 16px;
        padding: 12px 16px;
        margin-bottom: 18px;
        box-shadow: 0 1px 4px rgba(15, 23, 42, 0.03);
      }
      .ph-chip-row {
        display: flex;
        align-items: center;
        gap: 8px;
        overflow-x: auto;
        padding-bottom: 10px;
        border-bottom: 1px solid #f1f5f9;
        scrollbar-width: none;
      }
      .ph-chip-row::-webkit-scrollbar { display: none; }
      .ph-toolbar-row {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 10px;
        padding-top: 10px;
      }
      .ph-select {
        height: 35px;
        padding: 0 11px;
        border-radius: 9px;
        border: 1px solid #cbd5e1;
        background: #f8fafc;
        font-size: 13px;
        font-weight: 600;
        color: #0f172a;
        outline: none;
        cursor: pointer;
      }
    </style>

    <div style="max-width:1280px;margin:0 auto;padding:18px 20px 10px;">
      <div style="background:linear-gradient(115deg,#0f172a 0%,#1e293b 60%,#991b1b 100%);border-radius:18px;padding:20px 24px;color:#ffffff;display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:16px;margin-bottom:16px;">
        <div>
          <div style="font-size:11.5px;font-weight:700;color:#fca5a5;letter-spacing:0.03em;margin-bottom:4px;">
            ĐIỆN MÁY PHA HẰNG • GIA LÂM, HÀ NỘI
          </div>
          <h1 style="font-size:21px;font-weight:800;margin:0 0 4px;">
            Điện Tử • Điện Lạnh • Gia Dụng Chính Hãng
          </h1>
          <div style="font-size:13px;color:#cbd5e1;">
            Giao lắp tận nơi 2h • Bảo hành số Seri 24/7 • 1 đổi 1 trong 30 ngày
          </div>
        </div>
        <a href="/customer/voucher-hunt.html" style="padding:9px 16px;border-radius:10px;background:#ffffff;color:#0f172a;font-size:13px;font-weight:700;text-decoration:none;">
          Voucher →
        </a>
      </div>

      <div class="ph-filter-bar">
        <div class="ph-chip-row">
          <span style="font-size:12px;font-weight:700;color:#64748b;white-space:nowrap;margin-right:2px;">Danh mục:</span>
          ${CATEGORIES.map(
            (c) => `
            <button
              type="button"
              data-cat-chip="${c.id}"
              style="padding:6px 14px;border-radius:999px;border:1px solid #e2e8f0;background:#ffffff;color:#334155;font-size:13px;font-weight:600;cursor:pointer;white-space:nowrap;"
            >
              ${c.name}
            </button>
          `,
          ).join("")}
        </div>

        <div class="ph-toolbar-row">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
            <span style="font-size:12.5px;font-weight:600;color:#64748b;">Sắp xếp theo:</span>
            <button type="button" data-sort-tab="ALL" style="height:35px;padding:0 13px;border-radius:9px;border:1px solid #e2e8f0;font-size:13px;font-weight:600;cursor:pointer;">
              Mới nhất
            </button>
            <button type="button" data-sort-tab="PRICE_ASC" style="height:35px;padding:0 13px;border-radius:9px;border:1px solid #e2e8f0;font-size:13px;font-weight:600;cursor:pointer;">
              Giá thấp → cao
            </button>
            <button type="button" data-sort-tab="PRICE_DESC" style="height:35px;padding:0 13px;border-radius:9px;border:1px solid #e2e8f0;font-size:13px;font-weight:600;cursor:pointer;">
              Giá cao → thấp
            </button>
          </div>

          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
            <select id="ph-price-select" class="ph-select" aria-label="Khoảng giá">
              ${PRICE_RANGES.map((r) => `<option value="${r.id}">${r.label}</option>`).join("")}
            </select>

            <select id="ph-brand-select" class="ph-select" aria-label="Thương hiệu">
              <option value="ALL">Thương hiệu: Tất cả</option>
            </select>

            <select id="ph-spec-select" class="ph-select" aria-label="Công suất hoặc thông số">
              <option value="ALL">Công suất / Thông số: Tất cả</option>
            </select>

            <select id="ph-color-select" class="ph-select" aria-label="Màu sắc">
              <option value="ALL">Màu sắc: Tất cả</option>
            </select>

            <button type="button" id="ph-reset-btn" style="height:35px;padding:0 12px;border-radius:9px;border:1px solid #fecaca;background:#fef2f2;color:#dc2626;font-size:12.5px;font-weight:700;cursor:pointer;">
              Đặt lại
            </button>

            <span id="ph-total-count" style="font-size:12.5px;font-weight:600;color:#64748b;margin-left:4px;"></span>
          </div>
        </div>
      </div>

      <div id="ph-products-grid" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:16px;"></div>
      <div id="ph-load-more-wrap"></div>
    </div>
  `;

  bindEvents();
}

function bindEvents() {
  document.querySelectorAll("[data-cat-chip]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.category = btn.getAttribute("data-cat-chip") || "ALL";
      applyFiltersAndRender(true);
    });
  });

  document.querySelectorAll("[data-sort-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const val = btn.getAttribute("data-sort-tab") || "ALL";
      state.sort = val === "ALL" ? "NEWEST" : val;
      applyFiltersAndRender(true);
    });
  });

  document
    .getElementById("ph-price-select")
    ?.addEventListener("change", (e) => {
      state.priceRange = e.target.value;
      applyFiltersAndRender(true);
    });

  document
    .getElementById("ph-brand-select")
    ?.addEventListener("change", (e) => {
      state.brand = e.target.value;
      applyFiltersAndRender(true);
    });

  document
    .getElementById("ph-spec-select")
    ?.addEventListener("change", (e) => {
      state.spec = e.target.value;
      applyFiltersAndRender(true);
    });

  document
    .getElementById("ph-color-select")
    ?.addEventListener("change", (e) => {
      state.color = e.target.value;
      applyFiltersAndRender(true);
    });

  document
    .getElementById("ph-reset-btn")
    ?.addEventListener("click", resetFilters);

  document
    .getElementById("header-search-form")
    ?.addEventListener("submit", (e) => {
      e.preventDefault();
      state.keyword =
        document.getElementById("header-search-input")?.value || "";
      applyFiltersAndRender(true);
    });

  document
    .getElementById("ph-products-grid")
    ?.addEventListener("click", async (e) => {
      const btn = e.target.closest("[data-add-cart]");
      if (!btn) return;
      if (!tokenManager.get("client")) {
        showToast("Vui lòng đăng nhập tài khoản để thêm sản phẩm vào giỏ hàng.", "warning");
        return;
      }
      const id = btn.getAttribute("data-add-cart");
      const product = state.products.find(
        (item) => String(item.id) === String(id),
      );
      if (!product) return;

      if (typeof cartStore?.addItem === "function") {
        try {
          await cartStore.addItem({ ...product, quantity: 1 });
        } catch (error) {
          showToast(
            error.message || "Không thể thêm sản phẩm vào giỏ hàng",
            "error",
          );
          return;
        }
      }
      renderHeader();
      showToast(`Đã thêm "${product.name}" vào giỏ hàng`, "success");
    });


}

renderHomeLayout();
renderProductsBatch();
fetchProductsFromBackend(false);
