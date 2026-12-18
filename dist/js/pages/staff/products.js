/**
 * UC-08: Quản lý sản phẩm và tồn kho (SCR-08) - Cổng Nhân viên
 * - Tên tối đa 150 ký tự, giá >= 0, tồn >= 0, bảo hành 0–60 tháng
 * - Ảnh chỉ nhận .jpg / .png, tối đa 5 ảnh
 * - Cảnh báo tồn thấp khi tồn 0–2 (FR-08.6)
 * - Sản phẩm đã có trong đơn chỉ được Ẩn/Hiện, không xóa
 */
import { mountStaffLayout } from "../../components/staff/staffLayout.js";
import { apiClient } from "../../services/apiClient.js";
import { toProduct } from "../../services/adapters.js";
import { formatVND } from "../../utils/format.js";
import { esc } from "../../utils/dom.js";
import { openModal } from "../../components/shared/modal.js";
import { toast } from "../../components/shared/toast.js";
import { renderSearchBar, bindSearchBar } from "../../components/shared/searchBar.js";

const DEFAULT_CATEGORIES = {
  1: "Ti vi",
  2: "Điều hòa",
  3: "Tủ lạnh",
  4: "Quạt",
  5: "Nồi cơm điện",
};

let allProducts = [];
let categoryMap = { ...DEFAULT_CATEGORIES };
let searchKeyword = "";
let selectedCategoryId = "";
let onlyLowStock = false;

function getStock(product) {
  if (Array.isArray(product.variants) && product.variants.length) {
    return product.variants.reduce((sum, v) => sum + Number(v.stock ?? v.stockQty ?? 0), 0);
  }
  return Number(product.stock ?? product.stockQty ?? 0);
}

function getMinPrice(product) {
  if (Array.isArray(product.variants) && product.variants.length) {
    const prices = product.variants.map((v) => Number(v.price ?? 0)).filter((p) => p >= 0);
    if (prices.length) return Math.min(...prices);
  }
  return Number(product.price ?? 0);
}

function getProductImage(product) {
  if (product.image) return product.image;
  if (product.thumbnail) return product.thumbnail;
  if (Array.isArray(product.images) && product.images.length) {
    return product.images[0]?.imageUrl || product.images[0]?.url || product.images[0];
  }
  return "";
}

function isProductActive(product) {
  if (typeof product.active === "boolean") return product.active;
  if (typeof product.isActive === "boolean") return product.isActive;
  if (String(product.status || "").toUpperCase() === "HIDDEN") return false;
  return true;
}

function getFilteredProducts() {
  const kw = searchKeyword.trim().toLowerCase();
  return allProducts.filter((p) => {
    if (selectedCategoryId && String(p.categoryId) !== String(selectedCategoryId)) return false;
    const stock = getStock(p);
    if (onlyLowStock && stock > 2) return false;
    if (!kw) return true;
    const hay = `${p.name || ""} ${p.brand || ""}`.toLowerCase();
    return hay.includes(kw);
  });
}

function stockBadge(stock) {
  if (stock <= 0) {
    return `<span class="inline-flex px-2 py-0.5 rounded-full text-[11px] font-bold bg-red-100 text-red-700 border border-red-200">Hết hàng (0)</span>`;
  }
  if (stock <= 2) {
    return `<span class="inline-flex px-2 py-0.5 rounded-full text-[11px] font-bold bg-red-50 text-red-600 border border-red-200">Tồn thấp (${stock})</span>`;
  }
  return `<span class="inline-flex px-2 py-0.5 rounded-full text-[11px] font-bold bg-emerald-50 text-emerald-700 border border-emerald-200">${stock}</span>`;
}

function renderShell() {
  const main = document.getElementById("staff-main");
  if (!main) return;

  main.innerHTML = `
    <div class="flex items-center justify-end">
      <button
        type="button"
        id="staff-prod-add"
        class="h-10 px-4 rounded-xl bg-[#DC2626] hover:bg-[#B91C1C] text-white text-xs font-bold inline-flex items-center gap-2 cursor-pointer"
      >
        <i data-lucide="plus" class="w-4 h-4"></i>
        <span>Thêm sản phẩm mới</span>
      </button>
    </div>

    <div id="staff-prod-search-wrap">
      ${renderSearchBar({
        prefix: "staff-prod",
        searchValue: searchKeyword,
        placeholder: "Tìm theo tên thiết bị hoặc thương hiệu...",
        selectPlaceholder: "Tất cả danh mục",
        selectValue: selectedCategoryId,
        selectOptions: Object.entries(categoryMap).map(([id, label]) => ({ value: id, label })),
        extraHtml: `
          <label class="inline-flex items-center gap-2 h-10 px-3 rounded-xl border border-slate-200 bg-slate-50 text-xs font-semibold text-slate-700 cursor-pointer whitespace-nowrap">
            <input id="staff-prod-low-stock" type="checkbox" ${onlyLowStock ? "checked" : ""} class="accent-[#DC2626]" />
            <span>Tồn thấp (0–2)</span>
          </label>
        `,
      })}
    </div>

    <div class="rounded-2xl border border-slate-200 bg-white shadow-xs overflow-hidden">
      <div id="staff-products-table-wrap" class="overflow-x-auto">
        <div class="py-12 text-center text-sm text-slate-400">Đang tải sản phẩm...</div>
      </div>
    </div>
  `;

  bindSearchBar({
    prefix: "staff-prod",
    onSearch: ({ keyword, selectValue }) => {
      searchKeyword = keyword;
      selectedCategoryId = selectValue;
      renderTable();
    },
    onReset: () => {
      searchKeyword = "";
      selectedCategoryId = "";
      onlyLowStock = false;
      const cb = document.getElementById("staff-prod-low-stock");
      if (cb) cb.checked = false;
      renderTable();
    },
  });
  document.getElementById("staff-prod-low-stock")?.addEventListener("change", (e) => {
    onlyLowStock = e.target.checked;
    renderTable();
  });
  document.getElementById("staff-prod-add")?.addEventListener("click", () => {
    openProductModal(null);
  });

  window.lucide?.createIcons();
}

function populateCategoryFilter() {
  const select = document.getElementById("staff-prod-select");
  if (!select) return;
  const current = selectedCategoryId;
  select.innerHTML = `<option value="">Tất cả danh mục</option>`;
  Object.entries(categoryMap).forEach(([id, name]) => {
    const opt = document.createElement("option");
    opt.value = id;
    opt.textContent = name;
    if (String(id) === String(current)) opt.selected = true;
    select.appendChild(opt);
  });
}

function renderTable() {
  const wrap = document.getElementById("staff-products-table-wrap");
  if (!wrap) return;

  const list = getFilteredProducts();
  if (!list.length) {
    wrap.innerHTML = `
      <div class="py-14 text-center text-slate-400">
        <i data-lucide="box" class="w-10 h-10 mx-auto mb-2"></i>
        <p class="text-sm font-semibold">Không tìm thấy sản phẩm phù hợp.</p>
      </div>
    `;
    window.lucide?.createIcons();
    return;
  }

  wrap.innerHTML = `
    <table class="w-full text-sm text-left min-w-[820px]">
      <thead class="bg-slate-50 text-slate-500 text-xs uppercase tracking-wide border-y border-slate-200">
        <tr>
          <th class="px-3 py-3 text-center w-12">STT</th>
          <th class="px-3.5 py-3">Sản phẩm</th>
          <th class="px-3.5 py-3">Danh mục</th>
          <th class="px-3.5 py-3">Giá thấp nhất</th>
          <th class="px-3.5 py-3">Tồn kho</th>
          <th class="px-3.5 py-3">Bảo hành</th>
          <th class="px-3.5 py-3">Trạng thái</th>
          <th class="px-3.5 py-3 text-right">Thao tác</th>
        </tr>
      </thead>
      <tbody class="divide-y divide-slate-100">
        ${list
          .map((p, idx) => {
            const img = getProductImage(p);
            const active = isProductActive(p);
            const stock = getStock(p);
            const catName = p.categoryName || categoryMap[p.categoryId] || "Khác";
            return `
              <tr data-product-row="${esc(p.id)}" class="hover:bg-slate-50/80 transition-opacity">
                <td class="px-3 py-3 text-center font-mono text-xs text-slate-500 font-semibold">${idx + 1}</td>
                <td class="px-3.5 py-3">
                  <div class="flex items-center gap-3">
                    <div class="w-12 h-12 rounded-lg border border-slate-200 bg-slate-50 overflow-hidden shrink-0 flex items-center justify-center">
                      ${
                        img
                          ? `<img src="${esc(img)}" alt="${esc(p.name)}" class="w-full h-full object-cover" />`
                          : `<i data-lucide="image" class="w-5 h-5 text-slate-300"></i>`
                      }
                    </div>
                    <div class="min-w-0">
                      <div class="font-bold text-slate-900 truncate max-w-[260px]">${esc(p.name)}</div>
                      <div class="text-xs text-slate-500">${esc(p.brand || "-")}</div>
                    </div>
                  </div>
                </td>
                <td class="px-3.5 py-3 text-slate-700">${esc(catName)}</td>
                <td class="px-3.5 py-3 font-bold text-[#DC2626] whitespace-nowrap">${formatVND(getMinPrice(p))}</td>
                <td class="px-3.5 py-3">${stockBadge(stock)}</td>
                <td class="px-3.5 py-3 text-slate-600 whitespace-nowrap">${esc(p.warrantyMonths ?? 12)} tháng</td>
                <td class="px-3.5 py-3">
                  <span class="inline-flex px-2 py-0.5 rounded-full text-[11px] font-bold ${
                    active ? "bg-emerald-50 text-emerald-700 border border-emerald-200" : "bg-slate-100 text-slate-600 border border-slate-200"
                  }">${active ? "Hiển thị" : "Đã ẩn"}</span>
                </td>
                <td class="px-3.5 py-3 text-right whitespace-nowrap">
                  <div class="inline-flex gap-1.5">
                    <button
                      type="button"
                      data-action="edit"
                      data-id="${esc(p.id)}"
                      class="px-2.5 py-1.5 rounded-lg border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer"
                    >Sửa</button>
                    <button
                      type="button"
                      data-action="variants"
                      data-id="${esc(p.id)}"
                      class="px-2.5 py-1.5 rounded-lg border border-blue-200 bg-blue-50 text-xs font-semibold text-blue-700 hover:bg-blue-100 cursor-pointer"
                    >Biến thể</button>
                    <button
                      type="button"
                      data-action="toggle-hide"
                      data-id="${esc(p.id)}"
                      class="px-2.5 py-1.5 rounded-lg border ${
                        active ? "border-amber-200 bg-amber-50 text-amber-700 hover:bg-amber-100" : "border-emerald-200 bg-emerald-50 text-emerald-700 hover:bg-emerald-100"
                      } text-xs font-semibold cursor-pointer"
                    >${active ? "Ẩn" : "Hiện"}</button>
                  </div>
                </td>
              </tr>
            `;
          })
          .join("")}
      </tbody>
    </table>
    <p class="mt-3 text-xs text-slate-500">
      Lưu ý: Theo quy định BA, sản phẩm đã có trong đơn hàng chỉ được <strong>Ẩn</strong>, không xóa.
    </p>
  `;

  wrap.querySelectorAll("button[data-action]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const action = btn.dataset.action;
      const product = allProducts.find((p) => String(p.id) === String(btn.dataset.id));
      if (!product) return;

      if (action === "edit") openProductModal(product);
      if (action === "variants") openVariantsModal(product);
      if (action === "toggle-hide") {
        const active = isProductActive(product);
        if (!confirm(`${active ? "Ẩn" : "Hiện"} sản phẩm "${product.name}"?`)) return;
        const row = wrap.querySelector(`tr[data-product-row="${CSS.escape(String(product.id))}"]`);
        if (row) { row.classList.add("opacity-50", "pointer-events-none"); }
        try {
          if (active) {
            await apiClient.hideProduct(product.id);
            product.active = false;
            product.isActive = false;
            product.status = "HIDDEN";
            toast.success("Đã ẩn sản phẩm.");
          } else {
            await apiClient.showProduct(product.id);
            product.active = true;
            product.isActive = true;
            product.status = "ACTIVE";
            toast.success("Đã hiển thị lại sản phẩm.");
          }
          renderTable();
        } catch (err) {
          if (row) { row.classList.remove("opacity-50", "pointer-events-none"); }
          toast.error(err?.message || "Không thể thay đổi trạng thái sản phẩm.");
        }
      }
    });
  });

  window.lucide?.createIcons();
}

function openProductModal(product) {
  const isEdit = Boolean(product);
  const catOptions = Object.entries(categoryMap)
    .map(
      ([id, name]) =>
        `<option value="${esc(id)}" ${String(product?.categoryId) === String(id) ? "selected" : ""}>${esc(name)}</option>`,
    )
    .join("");

  const html = `
    <form id="staff-prod-form" class="space-y-4 text-sm">
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <div class="sm:col-span-2">
          <label class="block text-xs font-bold text-slate-700 mb-1">Tên sản phẩm <span class="text-red-600">*</span></label>
          <input id="sp-name" type="text" maxlength="150" value="${esc(product?.name || "")}" class="w-full h-10 px-3 rounded-xl border border-slate-300 text-sm focus:border-[#DC2626] outline-hidden" required />
        </div>
        <div>
          <div class="h-5 flex items-center justify-between mb-1">
            <label for="sp-cat" class="block text-xs font-bold text-slate-700">Danh mục <span class="text-red-600">*</span></label>
            <button type="button" id="sp-toggle-new-cat" class="text-[11px] font-bold text-[#DC2626] hover:underline cursor-pointer">+ Tạo danh mục</button>
          </div>
          <select id="sp-cat" class="w-full h-10 px-3 rounded-xl border border-slate-300 text-sm bg-white focus:border-[#DC2626] outline-hidden" required>
            <option value="">-- Chọn danh mục --</option>
            ${catOptions}
          </select>
          <div id="sp-new-cat-box" class="hidden mt-2 flex gap-2">
            <input id="sp-new-cat-name" type="text" placeholder="Nhập tên danh mục mới..." class="flex-1 h-9 px-3 rounded-lg border border-slate-300 text-xs outline-hidden focus:border-[#DC2626]" />
            <button type="button" id="sp-save-new-cat" class="h-9 px-3 rounded-lg bg-[#DC2626] hover:bg-[#B91C1C] text-white text-xs font-bold cursor-pointer">Lưu</button>
          </div>
        </div>
        <div>
          <label class="h-5 flex items-center text-xs font-bold text-slate-700 mb-1">Thương hiệu</label>
          <input id="sp-brand" type="text" value="${esc(product?.brand || "")}" class="w-full h-10 px-3 rounded-xl border border-slate-300 text-sm focus:border-[#DC2626] outline-hidden" />
        </div>
        <div>
          <label class="block text-xs font-bold text-slate-700 mb-1">Bảo hành tháng <span class="text-red-600">*</span></label>
          <input id="sp-warranty" type="number" min="0" max="60" value="${esc(product?.warrantyMonths ?? 12)}" class="w-full h-10 px-3 rounded-xl border border-slate-300 text-sm focus:border-[#DC2626] outline-hidden" required />
        </div>
        ${
          !isEdit
            ? `
          <div>
            <label class="block text-xs font-bold text-slate-700 mb-1">Giá bán</label>
            <input id="sp-price" type="number" min="0" value="0" class="w-full h-10 px-3 rounded-xl border border-slate-300 text-sm focus:border-[#DC2626] outline-hidden" />
          </div>
          <div>
            <label class="block text-xs font-bold text-slate-700 mb-1">Tồn kho ban đầu</label>
            <input id="sp-stock" type="number" min="0" value="0" class="w-full h-10 px-3 rounded-xl border border-slate-300 text-sm focus:border-[#DC2626] outline-hidden" />
          </div>
        `
            : ""
        }
        <div class="sm:col-span-2">
          <label class="block text-xs font-bold text-slate-700 mb-1">Mô tả</label>
          <textarea id="sp-desc" rows="3" class="w-full p-3 rounded-xl border border-slate-300 text-sm focus:border-[#DC2626] outline-hidden">${esc(product?.description || "")}</textarea>
        </div>
        <div class="sm:col-span-2">
          <label class="block text-xs font-bold text-slate-700 mb-1">Ảnh sản phẩm</label>
          <input id="sp-images" type="file" accept=".jpg,.jpeg,.png,image/jpeg,image/png" multiple class="block w-full text-xs text-slate-600 file:mr-3 file:px-3 file:py-2 file:rounded-lg file:border-0 file:bg-red-50 file:text-[#DC2626] file:font-bold" />
        </div>
      </div>

      <p id="sp-error" class="hidden text-xs font-semibold text-red-600"></p>

      <div class="flex justify-end gap-2 pt-2 border-t border-slate-100">
        <button type="submit" id="sp-submit" class="px-5 py-2.5 rounded-xl bg-[#DC2626] hover:bg-red-700 text-white font-bold text-xs cursor-pointer">
          ${isEdit ? "Lưu cập nhật" : "Thêm sản phẩm"}
        </button>
      </div>
    </form>
  `;

  const modalApi = openModal({
    title: isEdit ? `Sửa sản phẩm: ${product.name}` : "Thêm sản phẩm mới",
    bodyHtml: html,
    maxWidth: "720px",
  });

  document.getElementById("sp-toggle-new-cat")?.addEventListener("click", () => {
    const box = document.getElementById("sp-new-cat-box");
    box?.classList.toggle("hidden");
    if (!box?.classList.contains("hidden")) document.getElementById("sp-new-cat-name")?.focus();
  });
  document.getElementById("sp-save-new-cat")?.addEventListener("click", async () => {
    const input = document.getElementById("sp-new-cat-name");
    const saveBtn = document.getElementById("sp-save-new-cat");
    const name = input?.value?.trim() || "";
    if (!name) {
      toast.warning("Vui lòng nhập tên danh mục.");
      input?.focus();
      return;
    }
    if (saveBtn) { saveBtn.disabled = true; saveBtn.textContent = "..."; }
    try {
      const res = await apiClient.createCategory({ name });
      const created = res?.data ?? res;
      const newId = created?.id ?? created?.categoryId;
      if (!newId) {
        toast.error("Backend không trả về mã danh mục mới.");
        return;
      }
      categoryMap[newId] = created?.name || name;
      const sel = document.getElementById("sp-cat");
      if (sel) {
        const opt = document.createElement("option");
        opt.value = String(newId);
        opt.textContent = categoryMap[newId];
        opt.selected = true;
        sel.appendChild(opt);
      }
      populateCategoryFilter();
      if (input) input.value = "";
      document.getElementById("sp-new-cat-box")?.classList.add("hidden");
      toast.success(`Đã tạo danh mục "${categoryMap[newId]}".`);
    } catch (err) {
      toast.error(err?.message || "Không thể tạo danh mục mới.");
    } finally {
      if (saveBtn) { saveBtn.disabled = false; saveBtn.textContent = "Lưu"; }
    }
  });

  const form = document.getElementById("staff-prod-form");
  const errEl = document.getElementById("sp-error");
  const showErr = (msg) => {
    if (!errEl) return;
    errEl.textContent = msg;
    errEl.classList.remove("hidden");
  };

  form?.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (errEl) errEl.classList.add("hidden");

    const name = document.getElementById("sp-name").value.trim();
    const categoryId = document.getElementById("sp-cat").value;
    const brand = document.getElementById("sp-brand").value.trim();
    const warrantyMonths = Number(document.getElementById("sp-warranty").value);
    const description = document.getElementById("sp-desc").value.trim();
    const files = [...(document.getElementById("sp-images").files || [])];

    if (!name) return showErr("Vui lòng nhập tên sản phẩm.");
    if (name.length > 150) return showErr("Tên sản phẩm không được vượt quá 150 ký tự.");
    if (!categoryId) return showErr("Vui lòng chọn danh mục.");
    if (!Number.isFinite(warrantyMonths) || warrantyMonths < 0 || warrantyMonths > 60) {
      return showErr("Thời gian bảo hành phải từ 0 đến 60 tháng.");
    }
    if (files.length > 5) return showErr("Tối đa 5 ảnh cho mỗi sản phẩm.");
    for (const f of files) {
      const okExt = /\.(jpe?g|png)$/i.test(f.name);
      if (!okExt) return showErr(`Ảnh "${f.name}" không hợp lệ. Chỉ chấp nhận file .jpg hoặc .png.`);
    }

    let price = 0;
    let stock = 0;
    if (!isEdit) {
      price = Number(document.getElementById("sp-price").value);
      stock = Number(document.getElementById("sp-stock").value);
      if (!Number.isFinite(price) || price < 0) return showErr("Giá bán không được nhỏ hơn 0.");
      if (!Number.isFinite(stock) || stock < 0) return showErr("Tồn kho không được nhỏ hơn 0.");
    }

    const submitBtn = document.getElementById("sp-submit");
    if (submitBtn) submitBtn.disabled = true;

    try {
      const payload = {
        name,
        categoryId: Number(categoryId),
        brand,
        warrantyMonths,
        description,
      };
      let savedId = product?.id;
      if (isEdit) {
        await apiClient.updateProduct(savedId, payload);
        Object.assign(product, payload, { categoryName: categoryMap[payload.categoryId] || product.categoryName });
      } else {
        const res = await apiClient.createProduct(payload);
        savedId = res?.data?.id ?? res?.data?.productId ?? res?.id ?? res?.productId;
        if (savedId) {
          await apiClient.createProductVariant({
            productId: Number(savedId),
            name: "Tiêu chuẩn",
            price,
            stock,
          });
        }
      }

      if (savedId && files.length) {
        await apiClient.uploadProductImages(savedId, files);
      }

      toast.success(isEdit ? "Đã cập nhật sản phẩm." : "Đã thêm sản phẩm mới.");
      modalApi?.close?.();
      if (isEdit) {
        renderTable();
      } else {
        await loadProducts();
      }
    } catch (err) {
      showErr(err?.message || "Không thể lưu sản phẩm.");
      if (submitBtn) submitBtn.disabled = false;
    }
  });
}

function openVariantsModal(product) {
  const variants = Array.isArray(product.variants) ? product.variants : [];
  const html = `
    <div class="space-y-4 text-sm">
      <div class="border border-slate-200 rounded-xl overflow-hidden">
        <table class="w-full text-xs text-left">
          <thead class="bg-slate-50 text-slate-500 border-b border-slate-200">
            <tr>
              <th class="px-3 py-2">Thông số / Tên</th>
              <th class="px-3 py-2">Màu</th>
              <th class="px-3 py-2">Giá bán</th>
              <th class="px-3 py-2">Tồn kho</th>
              <th class="px-3 py-2 text-right">Lưu</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-100">
            ${
              variants.length
                ? variants
                    .map(
                      (v) => `
                <tr data-variant-id="${esc(v.id ?? v.variantId)}">
                  <td class="px-3 py-2 font-semibold">${esc(v.spec || v.name || "Tiêu chuẩn")}</td>
                  <td class="px-3 py-2">${esc(v.color || "-")}</td>
                  <td class="px-3 py-2">
                    <input type="number" min="0" value="${esc(v.price ?? 0)}" class="v-price w-28 h-8 px-2 rounded-lg border border-slate-300 text-xs" />
                  </td>
                  <td class="px-3 py-2">
                    <input type="number" min="0" value="${esc(v.stock ?? v.stockQty ?? 0)}" class="v-stock w-20 h-8 px-2 rounded-lg border border-slate-300 text-xs" />
                  </td>
                  <td class="px-3 py-2 text-right">
                    <button type="button" class="v-save px-2.5 py-1 rounded-lg bg-blue-600 text-white font-bold text-xs cursor-pointer">Lưu</button>
                  </td>
                </tr>
              `,
                    )
                    .join("")
                : `<tr><td colspan="5" class="px-3 py-4 text-center text-slate-400">Chưa có biến thể nào.</td></tr>`
            }
          </tbody>
        </table>
      </div>

      <form id="staff-add-variant-form" class="p-3.5 rounded-xl bg-slate-50 border border-slate-200 space-y-3">
        <div class="text-xs font-bold text-slate-800">Thêm biến thể mới</div>
        <div class="grid grid-cols-2 sm:grid-cols-4 gap-2">
          <input id="nv-spec" type="text" placeholder="Thông số (VD: 1.5HP)" class="h-9 px-2.5 rounded-lg border border-slate-300 bg-white text-xs" required />
          <input id="nv-color" type="text" placeholder="Màu sắc" class="h-9 px-2.5 rounded-lg border border-slate-300 bg-white text-xs" />
          <input id="nv-price" type="number" min="0" placeholder="Giá >= 0" class="h-9 px-2.5 rounded-lg border border-slate-300 bg-white text-xs" required />
          <input id="nv-stock" type="number" min="0" placeholder="Tồn >= 0" class="h-9 px-2.5 rounded-lg border border-slate-300 bg-white text-xs" required />
        </div>
        <div class="flex justify-end">
          <button type="submit" class="px-3.5 py-2 rounded-lg bg-[#DC2626] text-white font-bold text-xs cursor-pointer">Thêm biến thể</button>
        </div>
      </form>
    </div>
  `;

  const modalApi = openModal({
    title: `Biến thể · ${product.name}`,
    bodyHtml: html,
    maxWidth: "720px",
  });

  document.querySelectorAll(".v-save").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const tr = btn.closest("tr");
      const variantId = tr.dataset.variantId;
      const price = Number(tr.querySelector(".v-price").value);
      const stock = Number(tr.querySelector(".v-stock").value);
      if (!Number.isFinite(price) || price < 0 || !Number.isFinite(stock) || stock < 0) {
        toast.error("Giá và tồn kho không được nhỏ hơn 0.");
        return;
      }
      btn.disabled = true;
      btn.textContent = "...";
      try {
        await apiClient.updateProductVariant(variantId, { price, stock });
        const target = (product.variants || []).find((v) => String(v.id ?? v.variantId) === String(variantId));
        if (target) { target.price = price; target.stock = stock; target.stockQty = stock; }
        toast.success("Đã cập nhật giá & tồn kho biến thể.");
        renderTable();
      } catch (err) {
        toast.error(err?.message || "Không thể cập nhật biến thể.");
      } finally {
        btn.disabled = false;
        btn.textContent = "Lưu";
      }
    });
  });

  document.getElementById("staff-add-variant-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const spec = document.getElementById("nv-spec").value.trim();
    const color = document.getElementById("nv-color").value.trim();
    const price = Number(document.getElementById("nv-price").value);
    const stock = Number(document.getElementById("nv-stock").value);
    if (!Number.isFinite(price) || price < 0 || !Number.isFinite(stock) || stock < 0) {
      toast.error("Giá và tồn kho phải >= 0.");
      return;
    }
    try {
      await apiClient.createProductVariant({
        productId: Number(product.id),
        name: spec,
        spec,
        color,
        price,
        stock,
      });
      toast.success("Đã thêm biến thể mới.");
      modalApi?.close?.();
      await loadProducts();
    } catch (err) {
      toast.error(err?.message || "Không thể thêm biến thể.");
    }
  });
}

async function loadCategories() {
  try {
    const res = await apiClient.getCategories();
    const list = Array.isArray(res) ? res : res?.data || res?.content || [];
    if (list.length) {
      const next = {};
      list.forEach((c) => {
        const id = c.id ?? c.categoryId;
        const name = c.name ?? c.categoryName;
        if (id && name) next[id] = name;
      });
      if (Object.keys(next).length) categoryMap = next;
    }
  } catch {
    categoryMap = { ...DEFAULT_CATEGORIES };
  }
  populateCategoryFilter();
}

async function loadProducts() {
  const wrap = document.getElementById("staff-products-table-wrap");
  if (wrap) {
    wrap.innerHTML = `<div class="py-12 text-center text-sm text-slate-400">Đang tải danh sách sản phẩm...</div>`;
  }

  try {
    let raw = [];
    try {
      const res = await apiClient.getAdminProducts();
      const payload = res?.data ?? res;
      raw = Array.isArray(payload) ? payload : payload?.content || payload?.result || [];
    } catch {
      const res = await apiClient.getProducts({ current: 1, pageSize: 100 });
      const payload = res?.data ?? res;
      raw = Array.isArray(payload) ? payload : payload?.content || payload?.result || [];
    }
    allProducts = raw.map((dto) => {
      try {
        return toProduct(dto);
      } catch {
        return dto;
      }
    });
    renderTable();
  } catch (err) {
    if (err?.status === 401) {
      window.location.replace("/login.html");
      return;
    }
    const msg = err?.status === 403 ? "Không có quyền truy cập" : err?.message || "Không thể tải sản phẩm.";
    if (wrap) {
      wrap.innerHTML = `<div class="py-12 text-center text-sm font-bold text-red-600">${esc(msg)}</div>`;
    }
  }
}

export async function initStaffProductsPage() {
  if (!mountStaffLayout("products", "Sản phẩm & Tồn kho")) return;
  renderShell();
  await loadCategories();
  await loadProducts();
}

initStaffProductsPage();
