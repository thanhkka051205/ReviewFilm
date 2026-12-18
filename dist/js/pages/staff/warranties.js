/**
 * UC-12: Tra cứu bảo hành (SCR-09) - Cổng Nhân viên
 * - Nhập số seri hoặc số điện thoại
 * - Ô trống hoặc seri sai định dạng (6-20 ký tự chữ và số) → báo lỗi đỏ
 * - Không tìm thấy → báo đúng câu: "Không có bản ghi bảo hành phù hợp"
 * - SĐT nhiều sản phẩm → hiện danh sách
 * - Hiển thị chính sách bảo hành ở cuối kết quả (FR-12.4)
 */
import { mountStaffLayout } from "../../components/staff/staffLayout.js";
import { apiClient } from "../../services/apiClient.js";
import { formatDate } from "../../utils/format.js";
import { esc } from "../../utils/dom.js";

const SERIAL_REGEX = /^[a-zA-Z0-9]{6,20}$/;
const PHONE_REGEX = /^(0[35789][0-9]{8}|\+84[35789][0-9]{8})$/;

function isWarrantyActive(record) {
  const rawStatus = String(record.status || "").toUpperCase();
  if (rawStatus === "ACTIVE" || rawStatus === "VALID") return true;
  if (rawStatus === "EXPIRED") return false;
  const end = record.endDate || record.expiredAt || record.expiryDate;
  if (!end) return false;
  return new Date(end).getTime() >= Date.now();
}

function renderPolicyBlock() {
  return `
    <div class="rounded-2xl border border-slate-200 bg-slate-50 p-5 text-sm text-slate-700 space-y-2">
      <h3 class="font-bold text-slate-900 flex items-center gap-2">
        <i data-lucide="shield-check" class="w-4 h-4 text-[#DC2626]"></i>
        <span>Chính sách bảo hành Điện Máy Pha Hằng</span>
      </h3>
      <ul class="list-disc pl-5 space-y-1 text-xs leading-relaxed text-slate-600">
        <li>Sản phẩm được bảo hành điện tử theo số seri gắn trên đơn hàng khi giao và lắp đặt.</li>
        <li>Thời hạn bảo hành tính từ ngày hoàn tất đơn hàng (0–60 tháng tùy sản phẩm theo thông tin trên phiếu bảo hành).</li>
        <li>Không bảo hành đối với hư hỏng do rơi vỡ, vào nước, chập điện ngoài ý muốn hoặc tự ý tháo lắp.</li>
        <li>Khi hỗ trợ khách hàng tại quầy, vui lòng đối chiếu đúng số seri trên máy và mã đơn hàng.</li>
      </ul>
    </div>
  `;
}

function renderResults(records) {
  const box = document.getElementById("warranty-results");
  if (!box) return;

  if (!records.length) {
    box.innerHTML = `
      <div class="rounded-2xl border border-red-200 bg-red-50 px-5 py-8 text-center">
        <i data-lucide="search-x" class="w-9 h-9 text-red-500 mx-auto mb-2"></i>
        <p class="text-sm font-bold text-red-700">Không có bản ghi bảo hành phù hợp</p>
      </div>
      ${renderPolicyBlock()}
    `;
    window.lucide?.createIcons();
    return;
  }

  box.innerHTML = `
    <div class="rounded-2xl border border-slate-200 bg-white overflow-hidden shadow-xs">
      <div class="px-5 py-3.5 border-b border-slate-100 flex items-center justify-between">
        <h3 class="font-bold text-slate-900 text-sm">Kết quả tra cứu (${records.length} bản ghi)</h3>
      </div>
      <div class="overflow-x-auto">
        <table class="w-full text-sm text-left min-w-[780px]">
          <thead class="bg-slate-50 text-slate-500 text-xs uppercase tracking-wide border-b border-slate-200">
            <tr>
              <th class="px-4 py-3">Số seri</th>
              <th class="px-4 py-3">Sản phẩm</th>
              <th class="px-4 py-3">Người mua</th>
              <th class="px-4 py-3">Mã đơn</th>
              <th class="px-4 py-3">Ngày bắt đầu</th>
              <th class="px-4 py-3">Ngày hết hạn</th>
              <th class="px-4 py-3">Trạng thái</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-100">
            ${records
              .map((r) => {
                const active = isWarrantyActive(r);
                const startDate = r.startDate || r.activatedAt || r.createdAt || "";
                const endDate = r.endDate || r.expiredAt || r.expiryDate || "";
                return `
                  <tr class="hover:bg-slate-50/80">
                    <td class="px-4 py-3 font-mono font-bold text-slate-900">${esc(r.serialNo || r.serialNumber || "-")}</td>
                    <td class="px-4 py-3 font-semibold text-slate-800">${esc(r.productName || r.name || "-")}</td>
                    <td class="px-4 py-3">
                      <div class="font-semibold text-slate-900">${esc(r.customerName || r.buyerName || r.receiverName || "-")}</div>
                      <div class="text-xs text-slate-500 font-mono">${esc(r.phone || r.customerPhone || "")}</div>
                    </td>
                    <td class="px-4 py-3 font-mono text-slate-700">${esc(r.orderCode || (r.orderId ? `DH${r.orderId}` : "-"))}</td>
                    <td class="px-4 py-3 text-slate-600 whitespace-nowrap">${esc(formatDate(startDate) || "-")}</td>
                    <td class="px-4 py-3 text-slate-600 whitespace-nowrap">${esc(formatDate(endDate) || "-")}</td>
                    <td class="px-4 py-3">
                      <span class="inline-flex px-2.5 py-1 rounded-full text-xs font-bold whitespace-nowrap ${
                        active
                          ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                          : "bg-red-50 text-red-700 border border-red-200"
                      }">${active ? "Còn hạn" : "Hết hạn"}</span>
                    </td>
                  </tr>
                `;
              })
              .join("")}
          </tbody>
        </table>
      </div>
    </div>
    ${renderPolicyBlock()}
  `;
  window.lucide?.createIcons();
}

export function initStaffWarrantiesPage() {
  if (!mountStaffLayout("warranties", "Tra cứu bảo hành")) return;

  const main = document.getElementById("staff-main");
  if (!main) return;

  main.innerHTML = `
    <section class="max-w-4xl space-y-5">
      <div class="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-4">
        <div>
          <h2 class="text-base font-bold text-slate-900">Tra cứu bảo hành điện tử</h2>
          <p class="text-xs text-slate-500 mt-0.5">Nhập số seri (6–20 ký tự chữ và số) hoặc số điện thoại khách hàng.</p>
        </div>

        <form id="staff-warranty-form" class="space-y-3">
          <div class="flex flex-col sm:flex-row gap-3">
            <select
              id="warranty-mode"
              class="h-11 px-3 rounded-xl border border-slate-300 text-sm font-semibold text-slate-700 bg-white focus:border-[#DC2626] outline-hidden sm:w-44"
            >
              <option value="serial">Theo số seri</option>
              <option value="phone">Theo số điện thoại</option>
            </select>

            <input
              id="warranty-query"
              type="text"
              placeholder="Nhập số seri (VD: SN2026ABC123)..."
              class="flex-1 h-11 px-4 rounded-xl border border-slate-300 text-sm font-mono focus:border-[#DC2626] outline-hidden"
            />

            <button
              type="submit"
              id="warranty-submit"
              class="h-11 px-6 rounded-xl bg-[#DC2626] hover:bg-red-700 text-white text-sm font-bold inline-flex items-center justify-center gap-2 cursor-pointer"
            >
              <i data-lucide="search" class="w-4 h-4"></i>
              <span>Tra cứu</span>
            </button>
          </div>
          <p id="warranty-error" class="hidden text-xs font-semibold text-red-600"></p>
        </form>
      </div>

      <div id="warranty-results" class="space-y-4">
        ${renderPolicyBlock()}
      </div>
    </section>
  `;

  const modeEl = document.getElementById("warranty-mode");
  const queryEl = document.getElementById("warranty-query");
  const errEl = document.getElementById("warranty-error");
  const form = document.getElementById("staff-warranty-form");

  const showErr = (msg) => {
    if (!errEl) return;
    errEl.textContent = msg;
    errEl.classList.remove("hidden");
  };

  modeEl?.addEventListener("change", () => {
    if (errEl) errEl.classList.add("hidden");
    if (queryEl) {
      queryEl.placeholder =
        modeEl.value === "serial"
          ? "Nhập số seri (VD: SN2026ABC123)..."
          : "Nhập số điện thoại khách hàng (VD: 0987654321)...";
    }
  });

  form?.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (errEl) errEl.classList.add("hidden");

    const mode = modeEl?.value || "serial";
    const value = (queryEl?.value || "").trim();

    if (!value) {
      showErr("Vui lòng nhập số seri hoặc số điện thoại cần tra cứu.");
      queryEl?.focus();
      return;
    }

    if (mode === "serial" && !SERIAL_REGEX.test(value)) {
      showErr("Số seri không đúng định dạng (chỉ gồm 6–20 ký tự chữ và số).");
      queryEl?.focus();
      return;
    }

    if (mode === "phone" && !PHONE_REGEX.test(value)) {
      showErr("Số điện thoại không hợp lệ (10 số Việt Nam).");
      queryEl?.focus();
      return;
    }

    const btn = document.getElementById("warranty-submit");
    if (btn) btn.disabled = true;

    try {
      const res = await apiClient.lookupWarranty(
        mode === "serial" ? { serialNo: value } : { phone: value },
      );
      const payload = res?.data ?? res;
      const records = Array.isArray(payload)
        ? payload
        : Array.isArray(payload?.content)
          ? payload.content
          : Array.isArray(payload?.result)
            ? payload.result
            : payload && (payload.serialNo || payload.serialNumber || payload.id)
              ? [payload]
              : [];
      renderResults(records);
    } catch (err) {
      if (err?.status === 404) {
        renderResults([]);
      } else {
        showErr(err?.message || "Không thể tra cứu bảo hành lúc này.");
      }
    } finally {
      if (btn) btn.disabled = false;
    }
  });

  window.lucide?.createIcons();
}

initStaffWarrantiesPage();
