/**
 * UC-07: Xử lý đơn hàng (SCR-07) - Cổng Nhân viên
 * - Tối đa 20 đơn / trang (FR-07.1)
 * - 5 nhãn trạng thái theo BR-13, chỉ hiện nút hợp lệ (FR-07.10)
 * - Gán số seri 6-20 ký tự chữ/số không trùng khi Giao hàng (FR-07.5)
 * - Đơn chuyển khoản (VIETQR) phải xác nhận "Đã nhận tiền" trước khi Hoàn tất
 */
import { mountStaffLayout } from "../../components/staff/staffLayout.js";
import { apiClient } from "../../services/apiClient.js";
import { formatVND, formatDateTime } from "../../utils/format.js";
import { esc } from "../../utils/dom.js";
import { openModal } from "../../components/shared/modal.js";
import { toast } from "../../components/shared/toast.js";
import { renderSearchBar, bindSearchBar } from "../../components/shared/searchBar.js";

const PAGE_SIZE = 20;
const SERIAL_REGEX = /^[a-zA-Z0-9]{6,20}$/;

let orders = [];
let currentPage = 1;
let totalPages = 1;
let totalOrders = 0;
let filterStatus = "ALL";
let searchKeyword = "";

const STATUS_META = {
  PENDING: {
    label: "Chờ xác nhận",
    cls: "bg-amber-50 text-amber-700 border border-amber-200",
  },
  CONFIRMED: {
    label: "Đã xác nhận",
    cls: "bg-blue-50 text-blue-700 border border-blue-200",
  },
  SHIPPING: {
    label: "Đang giao & lắp",
    cls: "bg-indigo-50 text-indigo-700 border border-indigo-200",
  },
  COMPLETED: {
    label: "Hoàn tất",
    cls: "bg-emerald-50 text-emerald-700 border border-emerald-200",
  },
  CANCELLED: {
    label: "Đã hủy",
    cls: "bg-red-50 text-red-700 border border-red-200",
  },
};

function normalizeStatus(status) {
  const s = String(status || "PENDING").trim().toUpperCase();
  return STATUS_META[s] ? s : "PENDING";
}

function getOrderId(order) {
  return order.orderId ?? order.id;
}

function getOrderCode(order) {
  return order.orderCode || `DH${getOrderId(order) ?? ""}`;
}

function getOrderItems(order) {
  if (Array.isArray(order.items)) return order.items;
  if (Array.isArray(order.orderItems)) return order.orderItems;
  if (Array.isArray(order.orderDetails)) return order.orderDetails;
  return [];
}

function getOrderItemId(item) {
  return item.orderItemId ?? item.orderDetailId ?? item.id;
}

function isVietQrOrder(order) {
  const method = String(order.paymentMethod || "").toUpperCase();
  return method.includes("VIETQR") || method.includes("TRANSFER") || method.includes("BANK") || method.includes("CHUYEN");
}

function isOrderPaid(order) {
  const payStatus = String(order.paymentStatus || "").toUpperCase();
  return payStatus === "PAID" || payStatus === "COMPLETED" || order.paid === true;
}

function statusBadge(status) {
  const key = normalizeStatus(status);
  const meta = STATUS_META[key];
  return `<span class="inline-flex items-center px-2.5 py-1 rounded-full text-xs font-bold whitespace-nowrap ${meta.cls}">${esc(meta.label)}</span>`;
}

function paymentBadge(order) {
  const isTransfer = isVietQrOrder(order);
  const paid = isOrderPaid(order);
  const methodLabel = isTransfer ? "Chuyển khoản" : "COD";
  const stateCls = paid
    ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
    : "bg-slate-100 text-slate-600 border border-slate-200";
  const stateLabel = paid ? "Đã thanh toán" : "Chưa thanh toán";
  return `
    <div class="space-y-1">
      <div class="text-xs font-semibold text-slate-700">${esc(methodLabel)}</div>
      <span class="inline-flex px-2 py-0.5 rounded-full text-[11px] font-bold ${stateCls}">${esc(stateLabel)}</span>
    </div>
  `;
}

function parseOrdersResponse(res) {
  const payload = res?.data ?? res;
  let list = [];
  if (Array.isArray(payload)) {
    list = payload;
  } else if (Array.isArray(payload?.content)) {
    list = payload.content;
  } else if (Array.isArray(payload?.result)) {
    list = payload.result;
  } else if (Array.isArray(payload?.items)) {
    list = payload.items;
  }

  const total =
    Number(payload?.totalElements ?? payload?.total ?? payload?.meta?.total ?? list.length) || list.length;
  const pages =
    Number(payload?.totalPages ?? payload?.meta?.pages ?? Math.max(1, Math.ceil(total / PAGE_SIZE))) || 1;

  return { list, total, pages: Math.max(1, pages) };
}

function getFilteredOrders() {
  const kw = searchKeyword.trim().toLowerCase();
  return orders.filter((order) => {
    const status = normalizeStatus(order.status);
    if (filterStatus !== "ALL" && status !== filterStatus) return false;
    if (!kw) return true;
    const hay = [
      getOrderCode(order),
      order.receiverName,
      order.customerName,
      order.receiverPhone,
      order.phone,
      order.shippingAddress,
    ]
      .filter(Boolean)
      .join(" ")
      .toLowerCase();
    return hay.includes(kw);
  });
}

function renderShell() {
  const main = document.getElementById("staff-main");
  if (!main) return;

  main.innerHTML = `
    ${renderSearchBar({
      prefix: "staff-order",
      searchValue: searchKeyword,
      placeholder: "Tìm theo mã đơn, tên khách, số điện thoại...",
      selectPlaceholder: "Tất cả trạng thái",
      selectValue: filterStatus === "ALL" ? "" : filterStatus,
      selectOptions: [
        { value: "PENDING", label: "Chờ xác nhận" },
        { value: "CONFIRMED", label: "Đã xác nhận" },
        { value: "SHIPPING", label: "Đang giao & lắp" },
        { value: "COMPLETED", label: "Hoàn tất" },
        { value: "CANCELLED", label: "Đã hủy" },
      ],
    })}

    <section class="bg-white rounded-2xl border border-slate-200 shadow-xs overflow-hidden">
      <div class="px-4 py-3 border-b border-slate-100 flex items-center justify-between text-xs text-slate-500 font-semibold">
        <span>Tổng đơn: <strong class="text-slate-900" id="staff-order-total">${totalOrders}</strong> đơn (tối đa ${PAGE_SIZE} đơn/trang)</span>
      </div>

      <div id="staff-orders-table-wrap" class="overflow-x-auto">
        <div class="py-12 text-center text-sm text-slate-400">Đang tải danh sách đơn hàng...</div>
      </div>

      <div id="staff-orders-pagination" class="flex items-center justify-between px-4 py-3 border-t border-slate-100 text-sm"></div>
    </section>
  `;

  bindSearchBar({
    prefix: "staff-order",
    onSearch: ({ keyword, selectValue }) => {
      searchKeyword = keyword;
      filterStatus = selectValue || "ALL";
      renderTable();
    },
    onReset: () => {
      searchKeyword = "";
      filterStatus = "ALL";
      renderTable();
    },
  });

  window.lucide?.createIcons();
}

function buildActionButtons(order) {
  const id = getOrderId(order);
  const status = normalizeStatus(order.status);
  const isTransfer = isVietQrOrder(order);
  const paid = isOrderPaid(order);

  const detailBtn = `
    <button
      type="button"
      data-action="detail"
      data-id="${esc(id)}"
      class="px-2.5 py-1.5 rounded-lg border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer"
    >Chi tiết</button>
  `;

  if (status === "PENDING") {
    return `
      <div class="flex flex-wrap gap-1.5">
        <button
          type="button"
          data-action="confirm"
          data-id="${esc(id)}"
          class="px-2.5 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-xs font-bold text-white cursor-pointer"
        >Xác nhận</button>
        <button
          type="button"
          data-action="cancel"
          data-id="${esc(id)}"
          class="px-2.5 py-1.5 rounded-lg bg-red-50 hover:bg-red-100 text-xs font-bold text-red-600 border border-red-200 cursor-pointer"
        >Hủy đơn</button>
        ${detailBtn}
      </div>
    `;
  }

  if (status === "CONFIRMED") {
    return `
      <div class="flex flex-wrap gap-1.5">
        <button
          type="button"
          data-action="ship"
          data-id="${esc(id)}"
          class="px-2.5 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-xs font-bold text-white cursor-pointer"
        >Gán Seri & Giao hàng</button>
        <button
          type="button"
          data-action="cancel"
          data-id="${esc(id)}"
          class="px-2.5 py-1.5 rounded-lg bg-red-50 hover:bg-red-100 text-xs font-bold text-red-600 border border-red-200 cursor-pointer"
        >Hủy đơn</button>
        ${detailBtn}
      </div>
    `;
  }

  if (status === "SHIPPING") {
    const needMarkPaid = isTransfer && !paid;
    return `
      <div class="flex flex-wrap gap-1.5">
        ${
          needMarkPaid
            ? `<button
                type="button"
                data-action="mark-paid"
                data-id="${esc(id)}"
                class="px-2.5 py-1.5 rounded-lg bg-amber-500 hover:bg-amber-600 text-xs font-bold text-white cursor-pointer"
              >Đã nhận tiền</button>`
            : ""
        }
        <button
          type="button"
          data-action="complete"
          data-id="${esc(id)}"
          ${needMarkPaid ? "disabled title='Cần xác nhận Đã nhận tiền trước khi hoàn tất'" : ""}
          class="px-2.5 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-xs font-bold text-white cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed"
        >Hoàn tất</button>
        <button
          type="button"
          data-action="cancel"
          data-id="${esc(id)}"
          class="px-2.5 py-1.5 rounded-lg bg-red-50 hover:bg-red-100 text-xs font-bold text-red-600 border border-red-200 cursor-pointer"
        >Hủy đơn</button>
        ${detailBtn}
      </div>
    `;
  }

  return `<div class="flex flex-wrap gap-1.5">${detailBtn}</div>`;
}

function renderTable() {
  const wrap = document.getElementById("staff-orders-table-wrap");
  const pager = document.getElementById("staff-orders-pagination");
  const totalEl = document.getElementById("staff-order-total");
  if (!wrap) return;
  if (totalEl) totalEl.textContent = String(totalOrders);

  const filtered = getFilteredOrders();
  if (!filtered.length) {
    wrap.innerHTML = `
      <div class="py-14 text-center text-slate-400">
        <i data-lucide="inbox" class="w-10 h-10 mx-auto mb-2"></i>
        <p class="text-sm font-semibold">Không có đơn hàng phù hợp.</p>
      </div>
    `;
    window.lucide?.createIcons();
    renderPagination(pager);
    return;
  }

  wrap.innerHTML = `
    <table class="w-full text-sm text-left min-w-[900px]">
      <thead class="bg-slate-50 text-slate-500 text-xs uppercase tracking-wide border-y border-slate-200">
        <tr>
          <th class="px-3 py-3 text-center w-12">STT</th>
          <th class="px-3.5 py-3">Mã đơn</th>
          <th class="px-3.5 py-3">Khách hàng</th>
          <th class="px-3.5 py-3">Tổng tiền</th>
          <th class="px-3.5 py-3">Thanh toán</th>
          <th class="px-3.5 py-3">Trạng thái</th>
          <th class="px-3.5 py-3">Thao tác</th>
        </tr>
      </thead>
      <tbody class="divide-y divide-slate-100">
        ${filtered
          .map((order, idx) => {
            const stt = (currentPage - 1) * PAGE_SIZE + idx + 1;
            const id = getOrderId(order);
            const name = order.receiverName || order.customerName || "Khách hàng";
            const phone = order.receiverPhone || order.phone || "";
            const created = order.createdAt || order.orderDate || "";
            return `
              <tr data-order-row="${esc(id)}" class="hover:bg-slate-50/80 align-top transition-opacity">
                <td class="px-3 py-3.5 text-center font-mono text-xs text-slate-500 font-semibold">${stt}</td>
                <td class="px-3.5 py-3.5">
                  <div class="font-bold text-slate-900 font-mono">${esc(getOrderCode(order))}</div>
                  <div class="text-[11px] text-slate-500 mt-0.5">${esc(formatDateTime(created) || "-")}</div>
                </td>
                <td class="px-3.5 py-3.5">
                  <div class="font-semibold text-slate-900">${esc(name)}</div>
                  <div class="text-xs text-slate-500 font-mono">${esc(phone)}</div>
                </td>
                <td class="px-3.5 py-3.5 font-bold text-[#DC2626] whitespace-nowrap">
                  ${formatVND(order.totalAmount ?? order.finalAmount ?? 0)}
                </td>
                <td class="px-3.5 py-3.5">${paymentBadge(order)}</td>
                <td class="px-3.5 py-3.5">${statusBadge(order.status)}</td>
                <td class="px-3.5 py-3.5">${buildActionButtons(order)}</td>
              </tr>
            `;
          })
          .join("")}
      </tbody>
    </table>
  `;

  wrap.querySelectorAll("button[data-action]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const action = btn.dataset.action;
      const id = btn.dataset.id;
      const order = orders.find((o) => String(getOrderId(o)) === String(id));
      if (!order) return;

      if (action === "detail") openDetailModal(order);
      if (action === "confirm") handleStatusChange(order, "CONFIRMED", "Xác nhận đơn hàng này? Hệ thống sẽ kiểm tra và trừ tồn kho.");
      if (action === "cancel") handleStatusChange(order, "CANCELLED", "Hủy đơn hàng này? Tồn kho đã trừ (nếu có) sẽ được cộng lại.");
      if (action === "mark-paid") handleMarkPaid(order);
      if (action === "complete") handleCompleteOrder(order);
      if (action === "ship") openSerialAndShipModal(order);
    });
  });

  renderPagination(pager);
  window.lucide?.createIcons();
}

function renderPagination(pager) {
  if (!pager) return;
  pager.innerHTML = `
    <span class="text-xs text-slate-500">Trang <strong>${currentPage}</strong> / <strong>${totalPages}</strong></span>
    <div class="flex gap-2">
      <button
        type="button"
        id="staff-page-prev"
        ${currentPage <= 1 ? "disabled" : ""}
        class="px-3 py-1.5 rounded-lg border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-40 cursor-pointer"
      >Trang trước</button>
      <button
        type="button"
        id="staff-page-next"
        ${currentPage >= totalPages ? "disabled" : ""}
        class="px-3 py-1.5 rounded-lg border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-40 cursor-pointer"
      >Trang sau</button>
    </div>
  `;

  document.getElementById("staff-page-prev")?.addEventListener("click", () => {
    if (currentPage > 1) {
      currentPage -= 1;
      loadOrders();
    }
  });
  document.getElementById("staff-page-next")?.addEventListener("click", () => {
    if (currentPage < totalPages) {
      currentPage += 1;
      loadOrders();
    }
  });
}

function openDetailModal(order) {
  const items = getOrderItems(order);
  const bodyHtml = `
    <div class="space-y-4 text-sm">
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-3 bg-slate-50 rounded-xl p-4 border border-slate-200">
        <div><span class="text-slate-500">Mã đơn:</span> <strong class="font-mono">${esc(getOrderCode(order))}</strong></div>
        <div><span class="text-slate-500">Trạng thái:</span> ${statusBadge(order.status)}</div>
        <div><span class="text-slate-500">Người nhận:</span> <strong>${esc(order.receiverName || order.customerName || "-")}</strong></div>
        <div><span class="text-slate-500">SĐT:</span> <strong class="font-mono">${esc(order.receiverPhone || order.phone || "-")}</strong></div>
        <div class="sm:col-span-2"><span class="text-slate-500">Địa chỉ:</span> <span>${esc(order.shippingAddress || order.address || "-")}</span></div>
      </div>

      <div>
        <h4 class="font-bold text-slate-900 mb-2">Danh sách sản phẩm</h4>
        <div class="border border-slate-200 rounded-xl overflow-hidden">
          <table class="w-full text-xs text-left">
            <thead class="bg-slate-50 text-slate-500 border-b border-slate-200">
              <tr>
                <th class="px-3 py-2">Sản phẩm</th>
                <th class="px-3 py-2 text-center">SL</th>
                <th class="px-3 py-2">Số seri</th>
                <th class="px-3 py-2 text-right">Đơn giá</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-slate-100">
              ${
                items.length
                  ? items
                      .map(
                        (item) => `
                  <tr>
                    <td class="px-3 py-2.5 font-semibold text-slate-900">
                      ${esc(item.productName || item.name || "Sản phẩm")}
                      ${item.variantName ? `<div class="text-[11px] font-normal text-slate-500">${esc(item.variantName)}</div>` : ""}
                    </td>
                    <td class="px-3 py-2.5 text-center font-bold">${esc(item.quantity ?? 1)}</td>
                    <td class="px-3 py-2.5 font-mono text-slate-700">${esc(item.serialNo || item.serialNumber || "Chưa gán")}</td>
                    <td class="px-3 py-2.5 text-right font-bold text-[#DC2626]">${formatVND(item.unitPrice ?? item.price ?? 0)}</td>
                  </tr>
                `,
                      )
                      .join("")
                  : `<tr><td colspan="4" class="px-3 py-4 text-center text-slate-400">Không có chi tiết sản phẩm.</td></tr>`
              }
            </tbody>
          </table>
        </div>
      </div>

      <div class="flex justify-between items-center pt-2 border-t border-slate-200">
        <span class="text-slate-600 font-semibold">Tổng thanh toán</span>
        <span class="text-lg font-black text-[#DC2626]">${formatVND(order.totalAmount ?? order.finalAmount ?? 0)}</span>
      </div>
    </div>
  `;

  openModal({
    title: `Chi tiết đơn hàng ${getOrderCode(order)}`,
    bodyHtml,
    maxWidth: "760px",
  });
}

function setOrderRowLoading(orderId, loading) {
  const row = document.querySelector(`tr[data-order-row="${CSS.escape(String(orderId))}"]`);
  if (!row) return;
  row.classList.toggle("opacity-50", loading);
  row.classList.toggle("pointer-events-none", loading);
}

async function handleStatusChange(order, nextStatus, confirmText) {
  if (!confirm(confirmText)) return;
  const orderId = getOrderId(order);
  setOrderRowLoading(orderId, true);
  try {
    await apiClient.updateOrderStatus(orderId, nextStatus);
    order.status = nextStatus;
    if (nextStatus === "COMPLETED") {
      order.paymentStatus = "PAID";
      order.paid = true;
    }
    toast.success(`Đã cập nhật trạng thái đơn ${getOrderCode(order)} → ${STATUS_META[nextStatus].label}`);
    renderTable();
  } catch (err) {
    setOrderRowLoading(orderId, false);
    toast.error(err?.message || "Không thể cập nhật trạng thái đơn hàng (kiểm tra tồn kho hoặc quyền truy cập).");
  }
}

async function handleMarkPaid(order) {
  if (!confirm(`Xác nhận đã nhận tiền chuyển khoản cho đơn ${getOrderCode(order)}?`)) return;
  try {
    const res = await apiClient.createPayment({
      orderId: getOrderId(order),
      method: "VIETQR",
      amount: Number(order.totalAmount ?? order.finalAmount ?? 0),
      status: "paid",
    });
    if (!res?.synced || res?.localOnly) {
      toast.error("Backend chưa lưu được trạng thái Đã nhận tiền (không lưu tạm local).");
      return;
    }
    order.paymentStatus = "PAID";
    order.paid = true;
    toast.success(`Đã ghi nhận thanh toán đơn ${getOrderCode(order)} lên hệ thống.`);
    renderTable();
  } catch (err) {
    toast.error(err?.message || "Không thể ghi nhận thanh toán lên hệ thống.");
  }
}

async function handleCompleteOrder(order) {
  if (isVietQrOrder(order) && !isOrderPaid(order)) {
    toast.error("Đơn chuyển khoản phải bấm 'Đã nhận tiền' trước khi hoàn tất.");
    return;
  }
  await handleStatusChange(
    order,
    "COMPLETED",
    "Hoàn tất đơn hàng này? Đơn sẽ chuyển sang Đã thanh toán và tạo bản ghi bảo hành.",
  );
}

function openSerialAndShipModal(order) {
  const items = getOrderItems(order);
  const needsSerial = items.filter((item) => !item.serialNo && !item.serialNumber);

  const formHtml = `
    <form id="staff-serial-ship-form" class="space-y-4 text-sm">
      <div class="rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-900">
        Số seri bắt buộc gồm <strong>6 đến 20 ký tự chữ và số</strong> (không dấu, không khoảng trắng) và <strong>không được trùng</strong>.
      </div>

      ${
        needsSerial.length
          ? needsSerial
              .map(
                (item, idx) => `
            <div class="space-y-1">
              <label class="block text-xs font-bold text-slate-700">
                ${esc(item.productName || item.name || `Sản phẩm ${idx + 1}`)}
                <span class="text-red-600">*</span>
              </label>
              <input
                type="text"
                data-order-item-id="${esc(getOrderItemId(item))}"
                placeholder="VD: SN2026ABC123"
                class="staff-serial-input w-full h-10 px-3 rounded-xl border border-slate-300 font-mono text-sm focus:border-[#DC2626] outline-hidden"
                required
              />
            </div>
          `,
              )
              .join("")
          : `<p class="text-sm text-slate-600">Tất cả sản phẩm trong đơn đã được gán seri. Bạn có thể chuyển sang trạng thái <strong>Đang giao & lắp</strong>.</p>`
      }

      <p id="staff-serial-err" class="hidden text-xs font-semibold text-red-600"></p>

      <div class="flex justify-end gap-2 pt-2 border-t border-slate-100">
        <button type="submit" id="staff-serial-submit" class="px-4 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white font-bold text-xs cursor-pointer">
          Lưu seri & Giao hàng
        </button>
      </div>
    </form>
  `;

  const modalApi = openModal({
    title: `Gán seri & Giao hàng · ${getOrderCode(order)}`,
    bodyHtml: formHtml,
    maxWidth: "520px",
  });

  const form = document.getElementById("staff-serial-ship-form");
  const errEl = document.getElementById("staff-serial-err");
  const showErr = (msg) => {
    if (!errEl) return;
    errEl.textContent = msg;
    errEl.classList.remove("hidden");
  };

  form?.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (errEl) errEl.classList.add("hidden");

    const inputs = [...form.querySelectorAll(".staff-serial-input")];
    const used = new Set();
    const assignments = [];

    for (const input of inputs) {
      const val = input.value.trim();
      const itemId = input.dataset.orderItemId;
      if (!SERIAL_REGEX.test(val)) {
        showErr(`Số seri "${val}" không hợp lệ. Chỉ nhập 6–20 ký tự chữ và số.`);
        input.focus();
        return;
      }
      if (used.has(val.toUpperCase())) {
        showErr(`Số seri "${val}" bị trùng trong đơn hàng.`);
        input.focus();
        return;
      }
      used.add(val.toUpperCase());
      assignments.push({ itemId, serialNo: val });
    }

    const btn = document.getElementById("staff-serial-submit");
    if (btn) btn.disabled = true;

    try {
      for (const pair of assignments) {
        await apiClient.assignSerialManually(pair.itemId, pair.serialNo);
      }
      await apiClient.updateOrderStatus(getOrderId(order), "SHIPPING");
      assignments.forEach((pair) => {
        const it = getOrderItems(order).find((i) => String(getOrderItemId(i)) === String(pair.itemId));
        if (it) it.serialNo = pair.serialNo;
      });
      order.status = "SHIPPING";
      toast.success(`Đã gán seri và chuyển đơn ${getOrderCode(order)} sang Đang giao & lắp.`);
      modalApi?.close?.();
      renderTable();
    } catch (err) {
      showErr(err?.message || "Số seri đã tồn tại hoặc không thể chuyển trạng thái.");
      toast.error(err?.message || "Không thể gán seri & giao hàng.");
      if (btn) btn.disabled = false;
    }
  });
}

async function loadOrders() {
  const wrap = document.getElementById("staff-orders-table-wrap");
  if (wrap) {
    wrap.innerHTML = `<div class="py-12 text-center text-sm text-slate-400">Đang tải danh sách đơn hàng...</div>`;
  }

  try {
    const res = await apiClient.getOrders({ current: currentPage, pageSize: PAGE_SIZE });
    const parsed = parseOrdersResponse(res);
    orders = parsed.list;
    totalOrders = parsed.total;
    totalPages = parsed.pages;
    renderTable();
  } catch (err) {
    if (err?.status === 401) {
      window.location.replace("/login.html");
      return;
    }
    const msg = err?.status === 403 ? "Không có quyền truy cập" : err?.message || "Không thể tải danh sách đơn hàng.";
    if (wrap) {
      wrap.innerHTML = `
        <div class="py-12 text-center">
          <p class="text-sm font-bold text-red-600">${esc(msg)}</p>
          <button type="button" id="staff-order-retry" class="mt-3 px-4 py-2 rounded-xl bg-[#DC2626] text-white text-xs font-bold cursor-pointer">Thử lại</button>
        </div>
      `;
      document.getElementById("staff-order-retry")?.addEventListener("click", loadOrders);
    }
  }
}

export async function initStaffOrdersPage() {
  if (!mountStaffLayout("orders", "Xử lý đơn hàng")) return;
  renderShell();
  await loadOrders();
}

initStaffOrdersPage();
