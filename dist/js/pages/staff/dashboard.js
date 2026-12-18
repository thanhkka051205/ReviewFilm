/**
 * Tổng quan Nhân viên (staff/index.html)
 * Chỉ dùng menu UI-09: Tổng quan, Đơn hàng, Sản phẩm & Tồn kho, Tra cứu bảo hành, Tài khoản của tôi
 */
import { mountStaffLayout } from "../../components/staff/staffLayout.js";
import { authStore } from "../../stores/authStore.js";
import { apiClient } from "../../services/apiClient.js";
import { formatVND } from "../../utils/format.js";
import { esc } from "../../utils/dom.js";

const STATUS_BADGE = {
  PENDING: ["Chờ xác nhận", "bg-amber-50 text-amber-700 border border-amber-200"],
  CONFIRMED: ["Đã xác nhận", "bg-blue-50 text-blue-700 border border-blue-200"],
  SHIPPING: ["Đang giao & lắp", "bg-indigo-50 text-indigo-700 border border-indigo-200"],
  COMPLETED: ["Hoàn tất", "bg-emerald-50 text-emerald-700 border border-emerald-200"],
  CANCELLED: ["Đã hủy", "bg-red-50 text-red-700 border border-red-200"],
};

function renderDashboard({ pendingCount = 0, shippingCount = 0, completedCount = 0, orders = [] } = {}) {
  const main = document.getElementById("staff-main");
  if (!main) return;

  const user = authStore.getUser() || {};
  const displayName = user.fullName || user.name || "Nhân viên";

  main.innerHTML = `
    <section class="bg-gradient-to-r from-red-700 to-red-500 rounded-2xl p-6 text-white">
      <p class="text-xs font-semibold uppercase tracking-wider text-red-100">Cổng nhân viên</p>
      <h2 class="text-2xl font-black mt-1">Xin chào, ${esc(displayName)}!</h2>
      <p class="text-sm text-red-100 mt-1">Xử lý đơn hàng, quản lý sản phẩm & tồn kho và tra cứu bảo hành điện tử.</p>
    </section>

    <section class="grid grid-cols-1 sm:grid-cols-3 gap-4">
      <div class="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs">
        <p class="text-xs font-semibold text-slate-500">Đơn chờ xác nhận</p>
        <p class="text-3xl font-black text-amber-600 mt-2">${pendingCount}</p>
      </div>
      <div class="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs">
        <p class="text-xs font-semibold text-slate-500">Đơn đang giao & lắp</p>
        <p class="text-3xl font-black text-indigo-600 mt-2">${shippingCount}</p>
      </div>
      <div class="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs">
        <p class="text-xs font-semibold text-slate-500">Đơn đã hoàn tất</p>
        <p class="text-3xl font-black text-emerald-600 mt-2">${completedCount}</p>
      </div>
    </section>

    <section class="grid grid-cols-1 md:grid-cols-3 gap-4">
      <a href="/staff/orders.html" class="bg-white rounded-2xl border border-slate-200 p-5 hover:border-[#DC2626] transition shadow-xs flex items-center gap-4">
        <div class="w-11 h-11 rounded-xl bg-red-50 text-[#DC2626] flex items-center justify-center shrink-0">
          <i data-lucide="package" class="w-5 h-5"></i>
        </div>
        <div>
          <div class="font-bold text-slate-900 text-sm">Đơn hàng</div>
          <div class="text-xs text-slate-500 mt-0.5">Xác nhận, gán seri & hoàn tất</div>
        </div>
      </a>

      <a href="/staff/products.html" class="bg-white rounded-2xl border border-slate-200 p-5 hover:border-[#DC2626] transition shadow-xs flex items-center gap-4">
        <div class="w-11 h-11 rounded-xl bg-red-50 text-[#DC2626] flex items-center justify-center shrink-0">
          <i data-lucide="box" class="w-5 h-5"></i>
        </div>
        <div>
          <div class="font-bold text-slate-900 text-sm">Sản phẩm & Tồn kho</div>
          <div class="text-xs text-slate-500 mt-0.5">Thêm/sửa SP, biến thể, ẩn hiện</div>
        </div>
      </a>

      <a href="/staff/warranties.html" class="bg-white rounded-2xl border border-slate-200 p-5 hover:border-[#DC2626] transition shadow-xs flex items-center gap-4">
        <div class="w-11 h-11 rounded-xl bg-red-50 text-[#DC2626] flex items-center justify-center shrink-0">
          <i data-lucide="shield-check" class="w-5 h-5"></i>
        </div>
        <div>
          <div class="font-bold text-slate-900 text-sm">Tra cứu bảo hành</div>
          <div class="text-xs text-slate-500 mt-0.5">Theo số seri hoặc số điện thoại</div>
        </div>
      </a>
    </section>

    <section class="bg-white rounded-2xl border border-slate-200 shadow-xs overflow-hidden">
      <div class="px-5 py-4 border-b border-slate-100 flex items-center justify-between">
        <h3 class="font-bold text-slate-900">Đơn hàng gần đây</h3>
        <a href="/staff/orders.html" class="text-xs font-bold text-[#DC2626] hover:underline">Xem tất cả</a>
      </div>
      <div class="overflow-x-auto">
        <table class="w-full text-sm text-left min-w-[640px]">
          <thead class="bg-slate-50 text-slate-500 text-xs uppercase tracking-wide border-b border-slate-200">
            <tr>
              <th class="px-4 py-3">Mã đơn</th>
              <th class="px-4 py-3">Khách hàng</th>
              <th class="px-4 py-3">Tổng tiền</th>
              <th class="px-4 py-3">Trạng thái</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-100">
            ${
              orders.length
                ? orders
                    .map((o) => {
                      const code = o.orderCode || `DH${o.orderId ?? o.id}`;
                      const status = String(o.status || "PENDING").toUpperCase();
                      const [label, cls] = STATUS_BADGE[status] || STATUS_BADGE.PENDING;
                      return `
                        <tr class="hover:bg-slate-50/80">
                          <td class="px-4 py-3 font-mono font-bold text-slate-900">${esc(code)}</td>
                          <td class="px-4 py-3 text-slate-700">${esc(o.receiverName || o.customerName || "Khách hàng")}</td>
                          <td class="px-4 py-3 font-bold text-[#DC2626]">${formatVND(o.totalAmount ?? o.finalAmount ?? 0)}</td>
                          <td class="px-4 py-3"><span class="inline-flex px-2.5 py-0.5 rounded-full text-xs font-bold ${cls}">${label}</span></td>
                        </tr>
                      `;
                    })
                    .join("")
                : `<tr><td colspan="4" class="px-4 py-10 text-center text-slate-400 text-sm">Chưa có đơn hàng nào.</td></tr>`
            }
          </tbody>
        </table>
      </div>
    </section>
  `;

  window.lucide?.createIcons();
}

async function initDashboard() {
  if (!mountStaffLayout("dashboard", "Tổng quan nhân viên")) return;

  const main = document.getElementById("staff-main");
  if (main) {
    main.innerHTML = `<div class="py-16 text-center text-sm text-slate-400">Đang tải dữ liệu...</div>`;
  }

  try {
    const res = await apiClient.getOrders({ current: 1, pageSize: 20 });
    const payload = res?.data ?? res;
    const list = Array.isArray(payload)
      ? payload
      : Array.isArray(payload?.content)
        ? payload.content
        : Array.isArray(payload?.result)
          ? payload.result
          : [];

    const pendingCount = list.filter((o) => String(o.status || "").toUpperCase() === "PENDING").length;
    const shippingCount = list.filter((o) => String(o.status || "").toUpperCase() === "SHIPPING").length;
    const completedCount = list.filter((o) => String(o.status || "").toUpperCase() === "COMPLETED").length;

    renderDashboard({
      pendingCount,
      shippingCount,
      completedCount,
      orders: list.slice(0, 8),
    });
  } catch (err) {
    if (err?.status === 401) {
      authStore.logout();
      window.location.replace("/login.html");
      return;
    }
    if (main) {
      const msg = err?.status === 403 ? "Không có quyền truy cập" : err?.message || "Không thể tải dữ liệu.";
      main.innerHTML = `
        <div class="bg-white rounded-2xl border border-red-200 p-8 text-center">
          <p class="text-sm font-bold text-red-600">${esc(msg)}</p>
          <button type="button" id="staff-dash-retry" class="mt-4 px-4 py-2 rounded-xl bg-[#DC2626] text-white text-xs font-bold cursor-pointer">Thử lại</button>
        </div>
      `;
      document.getElementById("staff-dash-retry")?.addEventListener("click", initDashboard);
    }
  }
}

initDashboard();
