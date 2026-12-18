/**
 * Script Quản Lý Voucher Khuyến Mãi (admin/coupons.html)
 * Tái tạo 100% diện mạo và class Tailwind từ CouponListView.vue (commit 1a9e3c2)
 */
import { mountAdminLayout } from "../../components/admin/adminLayout.js";
import { apiClient } from "../../services/apiClient.js";
import { toCoupon } from "../../services/adapters.js";
import { formatVND, formatDate } from "../../utils/format.js";
import { esc } from "../../utils/dom.js";
import { openModal } from "../../components/shared/modal.js";
import { toast } from "../../components/shared/toast.js";

let coupons = [];
let loadError = "";

function dateTimeLocalValue(value) {
  return value ? String(value).slice(0, 19) : "";
}

function dateTimeLocalPayload(value) {
  if (!value) return null;
  return value.length === 16 ? `${value}:00` : value;
}

function unwrapList(res) {
  if (!res) return [];
  if (Array.isArray(res)) return res;
  if (Array.isArray(res.data)) return res.data;
  if (Array.isArray(res.result)) return res.result;
  if (Array.isArray(res.content)) return res.content;
  if (Array.isArray(res.items)) return res.items;
  return [];
}

function formatDiscountLabel(c) {
  const val = Number(c.discountValue ?? c.discountAmount ?? 0);
  if (String(c.discountType || "").toUpperCase() === "PERCENT") {
    return `${val}%`;
  }
  return formatVND(val);
}

export async function initAdminCouponsPage() {
  const allowed = mountAdminLayout("coupons");
  if (!allowed) return;

  await loadCoupons();
}

async function loadCoupons() {
  try {
    const res = await apiClient.getCoupons({ current: 1, pageSize: 100 });
    const list = unwrapList(res);
    coupons = list.map(toCoupon).filter(Boolean);
    loadError = "";
  } catch (err) {
    coupons = [];
    loadError = err?.message || "Không thể tải danh sách mã khuyến mãi.";
    toast.error(loadError);
  }
  renderCouponsTable();
}

function renderCouponsTable() {
  const content = document.getElementById("coupons-content");
  if (!content) return;

  content.innerHTML = `
    <!-- Header -->
    <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-slate-200 pb-4">
      <div>
        <h1 class="text-xl sm:text-2xl font-black text-slate-900 tracking-tight flex items-center gap-2.5">
          <i data-lucide="tag" class="w-6 h-6 text-[#DC2626]"></i>
          <span>Quản Lý Mã Khuyến Mãi & Voucher (<span id="coupon-count">${coupons.length}</span>)</span>
        </h1>
        <p class="text-xs text-slate-500 mt-1">
          Thiết lập mã giảm giá trực tiếp cho khách hàng mua hàng tại website hoặc showroom Pha Hằng
        </p>
      </div>

      <button
        type="button"
        id="btn-add-coupon"
        class="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-[#DC2626] hover:bg-[#B91C1C] text-white font-bold text-xs shadow-btn-brand transition-all cursor-pointer"
      >
        <i data-lucide="plus" class="w-4 h-4"></i>
        <span>Tạo Voucher Mới</span>
      </button>
    </div>

    <div class="flex flex-col sm:flex-row sm:items-center gap-3">
      <label class="relative block w-full sm:max-w-md">
        <i data-lucide="search" class="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400"></i>
        <input
          type="search"
          id="coupon-search"
          aria-label="Tìm mã voucher"
          placeholder="Tìm theo mã, loại giảm giá hoặc trạng thái..."
          class="w-full h-10 pl-9 pr-3 border border-slate-200 rounded-xl text-sm outline-hidden focus:border-[#DC2626] focus:ring-2 focus:ring-red-100"
        />
      </label>
      <span id="coupon-search-count" class="text-xs text-slate-500">
        Hiển thị ${coupons.length} / ${coupons.length} mã
      </span>
    </div>

    <!-- Bảng danh sách voucher -->
    <div class="bg-white rounded-2xl border border-slate-200 shadow-xs overflow-hidden">
      <div class="overflow-x-auto">
        <table class="w-full text-left text-xs border-collapse">
          <thead>
            <tr class="bg-slate-50 border-b border-slate-200 font-bold text-slate-500 uppercase tracking-wider text-[11px]">
              <th class="p-3.5">Mã Voucher</th>
              <th class="p-3.5">Mức Giảm Giá</th>
              <th class="p-3.5">Đơn Hàng Tối Thiểu</th>
              <th class="p-3.5 text-center">Giới Hạn Lượt</th>
              <th class="p-3.5 text-center">Hạn Sử Dụng</th>
              <th class="p-3.5 text-center">Trạng Thái</th>
              <th class="p-3.5 text-right">Thao Tác</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-100">
            ${
              coupons.length === 0
                ? `<tr>
                    <td colspan="7" class="p-8 text-center text-slate-400">
                      ${loadError ? `Không thể tải voucher: ${esc(loadError)}` : "Chưa có mã khuyến mãi nào trong hệ thống."}
                    </td>
                  </tr>`
                : coupons
                    .map((c) => {
                      const minOrder = c.minOrderAmount ?? c.minOrderValue ?? 0;
                      const limit = c.usageLimit ?? c.maxUsage ?? 100;
                      const expiry = c.endDate ?? c.expiryDate ?? null;
                      const active = c.isActive ?? Boolean(c.status);

                      return `
              <tr data-coupon-row class="hover:bg-slate-50/60 transition-colors ${!active ? "opacity-75 bg-slate-50/40" : ""}">
                <td class="p-3.5">
                  <span class="px-2.5 py-1 rounded-lg bg-red-50 text-[#DC2626] font-mono font-black border border-red-200 text-xs">
                    ${esc(c.code)}
                  </span>
                </td>
                <td class="p-3.5 font-bold text-slate-900 font-mono">
                  ${esc(formatDiscountLabel(c))}
                </td>
                <td class="p-3.5 text-slate-600 font-mono">
                  ${formatVND(minOrder)}
                </td>
                <td class="p-3.5 text-center font-mono font-semibold text-slate-700">
                  ${limit} lượt
                </td>
                <td class="p-3.5 text-center font-mono text-slate-600">
                  ${expiry ? formatDate(expiry) : "—"}
                </td>
                <td class="p-3.5 text-center">
                  <span class="px-2.5 py-1 rounded-full text-[10px] font-bold ${
                    active
                      ? "bg-emerald-100 text-emerald-800 border border-emerald-200"
                      : "bg-slate-200 text-slate-600 border border-slate-300"
                  }">
                    ${active ? "ĐANG KÍCH HOẠT" : "ĐÃ KHÓA"}
                  </span>
                </td>
                <td class="p-3.5 text-right">
                  <div class="inline-flex items-center justify-end gap-1.5">
                    <button
                      type="button"
                      data-action="edit-coupon"
                      data-code="${esc(c.code)}"
                      title="Sửa mã khuyến mãi này"
                      class="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 border border-slate-200 font-bold text-[11px] transition-colors cursor-pointer"
                    >
                      <i data-lucide="pencil" class="w-3.5 h-3.5"></i>
                      <span>Sửa</span>
                    </button>

                    <button
                      type="button"
                      data-action="toggle-coupon"
                      data-code="${esc(c.code)}"
                      title="${active ? "Khóa mã khuyến mãi này" : "Mở khóa mã khuyến mãi này"}"
                      class="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg font-bold text-[11px] transition-colors cursor-pointer ${
                        active
                          ? "bg-amber-50 hover:bg-amber-100 text-amber-700 border border-amber-200"
                          : "bg-emerald-50 hover:bg-emerald-100 text-emerald-700 border border-emerald-200"
                      }"
                    >
                      <i data-lucide="${active ? "lock" : "unlock"}" class="w-3.5 h-3.5"></i>
                      <span>${active ? "Khóa" : "Mở"}</span>
                    </button>

                    <button
                      type="button"
                      data-action="delete-coupon"
                      data-code="${esc(c.code)}"
                      title="Xóa vĩnh viễn mã khuyến mãi"
                      class="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-red-50 hover:bg-red-100 text-[#DC2626] border border-red-200 font-bold text-[11px] transition-colors cursor-pointer"
                    >
                      <i data-lucide="trash-2" class="w-3.5 h-3.5"></i>
                      <span>Xóa</span>
                    </button>
                  </div>
                </td>
              </tr>
            `;
                    })
                    .join("")
            }
            <tr id="coupon-no-search-results" hidden>
              <td colspan="7" class="p-8 text-center text-slate-400">
                Không tìm thấy mã khuyến mãi phù hợp.
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  `;

  bindCouponEvents();
  window.lucide?.createIcons();
}

function filterCouponRows() {
  const query = document
    .getElementById("coupon-search")
    ?.value?.trim()
    .toLocaleLowerCase();
  const rows = [...document.querySelectorAll("[data-coupon-row]")];
  let visibleCount = 0;

  rows.forEach((row) => {
    const matches = !query || row.textContent.toLocaleLowerCase().includes(query);
    row.hidden = !matches;
    if (matches) visibleCount += 1;
  });

  const noResults = document.getElementById("coupon-no-search-results");
  if (noResults) noResults.hidden = visibleCount > 0 || coupons.length === 0;

  const count = document.getElementById("coupon-count");
  if (count) count.textContent = String(visibleCount);

  const summary = document.getElementById("coupon-search-count");
  if (summary) {
    summary.textContent = `Hiển thị ${visibleCount} / ${coupons.length} mã`;
  }
}

function bindCouponEvents() {
  document
    .getElementById("coupon-search")
    ?.addEventListener("input", filterCouponRows);

  // 1. Sự kiện Tạo Voucher Mới
  document.getElementById("btn-add-coupon")?.addEventListener("click", () => {
    const modal = openModal({
      title: "Tạo Mã Giảm Giá Voucher Mới",
      bodyHtml: `
        <form id="new-coupon-form" class="space-y-3.5 text-xs">
          <div>
            <label class="block font-bold text-slate-700 mb-1">Mã Voucher (In hoa) <span class="text-[#DC2626]">*</span>:</label>
            <input type="text" id="cp-code" placeholder="Ví dụ: TRIAN100K" class="w-full h-10 px-3.5 border border-slate-200 rounded-xl font-mono font-bold uppercase focus:border-[#DC2626] outline-hidden" required />
          </div>
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label class="block font-bold text-slate-700 mb-1">Loại giảm giá:</label>
              <select id="cp-type" class="w-full h-10 px-3 border border-slate-200 rounded-xl font-semibold bg-white focus:border-[#DC2626] outline-hidden">
                <option value="AMOUNT">Số tiền cố định (VND)</option>
                <option value="FIXED">FIXED (VND)</option>
                <option value="PERCENT">Phần trăm (%)</option>
              </select>
            </div>
            <div>
              <label class="block font-bold text-slate-700 mb-1">Giá trị giảm <span class="text-[#DC2626]">*</span>:</label>
              <input type="number" id="cp-amount" value="50000" class="w-full h-10 px-3.5 border border-slate-200 rounded-xl font-mono font-bold focus:border-[#DC2626] outline-hidden" required />
            </div>
          </div>
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label class="block font-bold text-slate-700 mb-1">Đơn hàng tối thiểu (VND):</label>
              <input type="number" id="cp-min" value="500000" class="w-full h-10 px-3.5 border border-slate-200 rounded-xl font-mono font-bold focus:border-[#DC2626] outline-hidden" />
            </div>
            <div>
              <label class="block font-bold text-slate-700 mb-1">Giới hạn lượt dùng:</label>
              <input type="number" id="cp-limit" value="100" class="w-full h-10 px-3.5 border border-slate-200 rounded-xl font-mono font-bold focus:border-[#DC2626] outline-hidden" />
            </div>
          </div>
        </form>
      `,
      footerHtml: `
        <button type="button" id="btn-save-coupon" class="px-5 py-2.5 rounded-xl bg-[#DC2626] hover:bg-[#B91C1C] text-white font-bold text-xs shadow-xs transition-colors cursor-pointer">
          Lưu & Phát Hành Voucher
        </button>
      `,
      maxWidth: "480px",
    });

    const saveBtn =
      document.getElementById("btn-save-coupon") ||
      modal?.element?.querySelector("#btn-save-coupon");
    if (!saveBtn) return;

    saveBtn.onclick = async () => {
      const code = document
        .getElementById("cp-code")
        ?.value?.trim()
        .toUpperCase();
      const discountType =
        document.getElementById("cp-type")?.value || "AMOUNT";
      const discountValue =
        Number(document.getElementById("cp-amount")?.value) || 0;
      const minOrderAmount =
        Number(document.getElementById("cp-min")?.value) || 0;
      const usageLimit =
        Number(document.getElementById("cp-limit")?.value) || 100;

      if (!code || discountValue <= 0) {
        toast.warning("Vui lòng nhập mã và giá trị giảm hợp lệ!");
        return;
      }

      if (discountType === "PERCENT" && discountValue > 100) {
        toast.warning("Giảm theo phần trăm không được vượt quá 100%!");
        return;
      }

      const nowIso = new Date().toISOString().slice(0, 19);
      const payload = {
        code,
        discountType,
        discountValue,
        minOrderAmount,
        usageLimit,
        startDate: nowIso,
        endDate: "2026-12-31T23:59:59",
        status: true,
      };

      saveBtn.disabled = true;
      try {
        await apiClient.createCoupon(payload);
        toast.success(`Đã tạo và kích hoạt mã giảm giá ${code} thành công!`);
        modal?.close?.();
        await loadCoupons();
      } catch (err) {
        toast.error(
          err?.message ||
            "Tạo voucher thất bại. Vui lòng kiểm tra quyền ADMIN/STAFF hoặc mã trùng.",
        );
      } finally {
        saveBtn.disabled = false;
      }
    };
  });

  document.querySelectorAll('[data-action="edit-coupon"]').forEach((btn) => {
    btn.addEventListener("click", () => {
      const code = btn.getAttribute("data-code");
      const coupon = coupons.find((item) => item.code === code);
      if (!coupon) return;

      const modal = openModal({
        title: `Sửa voucher ${coupon.code}`,
        bodyHtml: `
          <form id="edit-coupon-form" class="space-y-3.5 text-xs">
            <div>
              <label class="block font-bold text-slate-700 mb-1">Mã voucher</label>
              <input type="text" value="${esc(coupon.code)}" readonly class="w-full h-10 px-3.5 border border-slate-200 rounded-xl bg-slate-50 font-mono font-bold" />
            </div>
            <div>
              <label class="block font-bold text-slate-700 mb-1">Loại giảm giá</label>
              <input type="text" value="${esc(coupon.discountType)}" readonly class="w-full h-10 px-3.5 border border-slate-200 rounded-xl bg-slate-50 font-semibold" />
            </div>
            <div>
              <label for="cp-edit-amount" class="block font-bold text-slate-700 mb-1">Giá trị giảm</label>
              <input type="number" id="cp-edit-amount" min="1" step="any" value="${esc(coupon.discountValue)}" class="w-full h-10 px-3.5 border border-slate-200 rounded-xl font-mono font-bold" required />
            </div>
            <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label for="cp-edit-min" class="block font-bold text-slate-700 mb-1">Đơn hàng tối thiểu (VND)</label>
                <input type="number" id="cp-edit-min" min="0" step="any" value="${esc(coupon.minOrderAmount)}" class="w-full h-10 px-3.5 border border-slate-200 rounded-xl font-mono" required />
              </div>
              <div>
                <label for="cp-edit-limit" class="block font-bold text-slate-700 mb-1">Giới hạn lượt dùng</label>
                <input type="number" id="cp-edit-limit" min="1" step="1" value="${esc(coupon.usageLimit ?? "")}" class="w-full h-10 px-3.5 border border-slate-200 rounded-xl font-mono" />
              </div>
            </div>
            <div>
              <label for="cp-edit-end-date" class="block font-bold text-slate-700 mb-1">Hạn sử dụng</label>
              <input type="datetime-local" id="cp-edit-end-date" step="1" value="${esc(dateTimeLocalValue(coupon.endDate))}" class="w-full h-10 px-3.5 border border-slate-200 rounded-xl" />
            </div>
          </form>
        `,
        footerHtml: `
          <button type="button" id="btn-save-coupon-edit" class="px-5 py-2.5 rounded-xl bg-[#DC2626] hover:bg-[#B91C1C] text-white font-bold text-xs shadow-xs transition-colors cursor-pointer">
            Lưu thay đổi
          </button>
        `,
        maxWidth: "480px",
      });

      const saveBtn = modal.element.querySelector("#btn-save-coupon-edit");
      saveBtn.addEventListener("click", async () => {
        const discountValue = Number(
          modal.element.querySelector("#cp-edit-amount")?.value,
        );
        const minOrderAmount = Number(
          modal.element.querySelector("#cp-edit-min")?.value,
        );
        const usageLimitValue = modal.element.querySelector("#cp-edit-limit")?.value;
        const endDateValue = modal.element.querySelector("#cp-edit-end-date")?.value;
        const isPercent = coupon.discountType === "PERCENT";

        if (
          !Number.isFinite(discountValue) ||
          discountValue <= 0 ||
          !Number.isFinite(minOrderAmount) ||
          minOrderAmount < 0 ||
          (isPercent && discountValue > 100)
        ) {
          toast.warning("Vui lòng kiểm tra giá trị giảm và đơn hàng tối thiểu.");
          return;
        }

        const usageLimit = usageLimitValue ? Number(usageLimitValue) : null;
        if (
          usageLimit !== null &&
          (!Number.isInteger(usageLimit) || usageLimit <= 0)
        ) {
          toast.warning("Giới hạn lượt dùng phải là số nguyên lớn hơn 0.");
          return;
        }

        const payload = {
          code: coupon.code,
          discountType: coupon.discountType,
          discountValue,
          minOrderAmount,
          usageLimit,
          startDate: coupon.startDate ?? null,
          endDate: dateTimeLocalPayload(endDateValue),
          status: coupon.isActive,
        };

        saveBtn.disabled = true;
        try {
          await apiClient.updateCoupon(coupon.code, payload);
          toast.success(`Đã cập nhật voucher ${coupon.code}.`);
          modal.close();
          await loadCoupons();
        } catch (err) {
          toast.error(
            err?.message || `Không thể cập nhật voucher ${coupon.code}.`,
          );
        } finally {
          saveBtn.disabled = false;
        }
      });
    });
  });

  // 2. Sự kiện Khóa / Mở khóa Voucher (PUT /api/coupons/{code})
  document.querySelectorAll('[data-action="toggle-coupon"]').forEach((btn) => {
    btn.addEventListener("click", async () => {
      const code = btn.getAttribute("data-code");
      const coupon = coupons.find((item) => item.code === code);
      if (!coupon) return;

      const currentActive = coupon.isActive ?? Boolean(coupon.status);
      const nextStatus = !currentActive;

      const payload = {
        code: coupon.code,
        discountType: coupon.discountType || "AMOUNT",
        discountValue: Number(
          coupon.discountValue ?? coupon.discountAmount ?? 0,
        ),
        minOrderAmount: Number(
          coupon.minOrderAmount ?? coupon.minOrderValue ?? 0,
        ),
        usageLimit: coupon.usageLimit ?? coupon.maxUsage ?? null,
        startDate: coupon.startDate ?? null,
        endDate: coupon.endDate ?? coupon.expiryDate ?? null,
        status: nextStatus,
        isActive: nextStatus,
      };

      btn.disabled = true;
      try {
        await apiClient.updateCoupon(code, payload);
        toast.success(
          nextStatus
            ? `Đã mở khóa voucher ${code}!`
            : `Đã khóa voucher ${code} thành công!`,
        );
        await loadCoupons();
      } catch (err) {
        toast.error(
          err?.message || `Không thể cập nhật trạng thái mã ${code}.`,
        );
      } finally {
        btn.disabled = false;
      }
    });
  });

  // 3. Sự kiện Xóa Voucher (DELETE /api/coupons/{code})
  document.querySelectorAll('[data-action="delete-coupon"]').forEach((btn) => {
    btn.addEventListener("click", async () => {
      const code = btn.getAttribute("data-code");
      if (!code) return;

      const confirmed = window.confirm(
        `Bạn có chắc chắn muốn xóa vĩnh viễn mã khuyến mãi "${code}" không?`,
      );
      if (!confirmed) return;

      btn.disabled = true;
      try {
        await apiClient.deleteCoupon(code);
        toast.success(`Đã xóa mã khuyến mãi ${code}!`);
        await loadCoupons();
      } catch (err) {
        toast.error(
          err?.message ||
            `Không thể xóa mã ${code}. Nếu mã đã từng áp dụng cho đơn hàng, vui lòng bấm "Khóa" thay vì xóa.`,
        );
      } finally {
        btn.disabled = false;
      }
    });
  });
}

initAdminCouponsPage();
