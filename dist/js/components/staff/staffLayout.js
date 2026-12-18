import { authStore } from "../../stores/authStore.js";
import { requireStaff } from "../../guards/roleGuard.js";
import { esc } from "../../utils/dom.js";

const STAFF_MENUS = [
  { key: "dashboard", label: "Tổng quan", icon: "layout-dashboard", href: "/staff/index.html" },
  { key: "orders", label: "Đơn hàng", icon: "package", href: "/staff/orders.html" },
  { key: "products", label: "Sản phẩm & Tồn kho", icon: "box", href: "/staff/products.html" },
  { key: "warranties", label: "Tra cứu bảo hành", icon: "shield-check", href: "/staff/warranties.html" },
  { key: "profile", label: "Tài khoản của tôi", icon: "user-round", href: "/staff/profile.html" },
];

export function getStaffMenus() {
  return STAFF_MENUS;
}

export function mountStaffLayout(activeKey = "dashboard", pageTitle = "") {
  if (!requireStaff()) return false;

  const user = authStore.getUser() || {};
  const displayName = user.fullName || user.name || "Nhân viên";
  const initial = displayName.trim().charAt(0).toUpperCase() || "N";
  const resolvedTitle =
    pageTitle ||
    STAFF_MENUS.find((m) => m.key === activeKey)?.label ||
    "Cổng thông tin nhân viên";

  const root = document.getElementById("staff-page");
  if (!root) return true;

  root.innerHTML = `
    <div class="flex min-h-screen bg-slate-50 text-slate-900">
      <!-- Sidebar Nhân viên (UI-09: chỉ Đơn hàng, Sản phẩm, Tra cứu bảo hành, Tài khoản) -->
      <aside class="hidden md:flex md:sticky top-0 left-0 h-screen w-64 shrink-0 flex-col border-r border-slate-200 bg-white">
        <div class="p-5 border-b border-slate-100">
          <a href="/staff/index.html" class="block text-lg font-black text-[#DC2626]">
            ĐIỆN MÁY PHA HẰNG
          </a>
          <p class="mt-1 text-[11px] font-semibold text-slate-500 uppercase tracking-wider">
            Cổng nhân viên
          </p>
        </div>

        <nav class="flex-1 overflow-y-auto p-3 space-y-1">
          ${STAFF_MENUS.map((m) => {
            const active = m.key === activeKey;
            return `
              <a
                href="${m.href}"
                class="flex items-center gap-3 rounded-xl px-4 py-3 text-sm font-semibold transition ${
                  active
                    ? "bg-red-50 text-[#DC2626]"
                    : "text-slate-600 hover:bg-slate-100"
                }"
              >
                <i data-lucide="${m.icon}" class="w-4 h-4 shrink-0"></i>
                <span>${esc(m.label)}</span>
              </a>
            `;
          }).join("")}
        </nav>

        <div class="p-4 border-t border-slate-100">
          <button
            type="button"
            id="staff-sidebar-logout"
            class="flex items-center gap-3 w-full rounded-xl px-4 py-3 text-sm font-semibold text-[#DC2626] hover:bg-red-50 cursor-pointer"
          >
            <i data-lucide="log-out" class="w-4 h-4 shrink-0"></i>
            <span>Đăng xuất</span>
          </button>
        </div>
      </aside>

      <!-- Nội dung chính -->
      <div class="flex min-w-0 flex-1 flex-col">
        <header class="sticky top-0 z-30 flex items-center justify-between border-b border-slate-200 bg-white px-5 py-3.5">
          <div>
            <p class="text-[11px] font-semibold text-slate-500">Khu vực nhân viên</p>
            <h1 class="text-lg font-bold text-slate-900">${esc(resolvedTitle)}</h1>
          </div>

          <div class="flex items-center gap-3">
            <a href="/staff/profile.html" class="flex items-center gap-2.5 text-sm font-semibold text-slate-700 hover:text-[#DC2626]">
              <span class="w-9 h-9 rounded-full bg-red-50 text-[#DC2626] font-bold flex items-center justify-center shrink-0">
                ${esc(initial)}
              </span>
              <span class="hidden sm:inline">${esc(displayName)}</span>
            </a>
            <button
              type="button"
              id="staff-topbar-logout"
              class="inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-xs font-bold text-[#DC2626] hover:bg-red-50 cursor-pointer"
            >
              <i data-lucide="log-out" class="w-4 h-4"></i>
              <span class="hidden sm:inline">Đăng xuất</span>
            </button>
          </div>
        </header>

        <!-- Menu mobile -->
        <nav class="flex gap-2 overflow-x-auto border-b border-slate-200 bg-white p-2.5 md:hidden">
          ${STAFF_MENUS.map((m) => `
            <a
              href="${m.href}"
              class="inline-flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-2 text-xs font-semibold ${
                m.key === activeKey ? "bg-red-50 text-[#DC2626]" : "text-slate-600"
              }"
            >
              <i data-lucide="${m.icon}" class="w-3.5 h-3.5 shrink-0"></i>
              <span>${esc(m.label)}</span>
            </a>
          `).join("")}
        </nav>

        <main id="staff-main" class="flex-1 p-5 md:p-7 space-y-6"></main>

        <footer class="text-center text-xs text-slate-400 py-4 border-t border-slate-100">
          © 2026 Điện Máy Pha Hằng · Cổng nhân viên
        </footer>
      </div>
    </div>
  `;

  const doLogout = () => {
    authStore.logout();
    window.location.replace("/login.html");
  };
  document.getElementById("staff-sidebar-logout")?.addEventListener("click", doLogout);
  document.getElementById("staff-topbar-logout")?.addEventListener("click", doLogout);

  window.lucide?.createIcons();
  return true;
}

export default mountStaffLayout;
