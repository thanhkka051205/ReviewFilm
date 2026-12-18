import { authStore } from '../../stores/authStore.js?v=11';
import { cartStore } from '../../stores/cartStore.js?v=11';

function ensureBrandFavicon() {
  if (document.getElementById('ph-brand-favicon')) return;
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#ef4444"/><stop offset="100%" stop-color="#b91c1c"/></linearGradient></defs><rect width="64" height="64" rx="16" fill="url(#g)"/><rect x="14" y="22" width="36" height="26" rx="4" fill="none" stroke="#ffffff" stroke-width="4"/><polyline points="40 13 32 22 24 13" fill="none" stroke="#ffffff" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/><circle cx="32" cy="35" r="3" fill="#ffffff"/></svg>`;
  const link = document.createElement('link');
  link.id = 'ph-brand-favicon';
  link.rel = 'icon';
  link.type = 'image/svg+xml';
  link.href = 'data:image/svg+xml,' + encodeURIComponent(svg);
  document.head.appendChild(link);
}

export function renderHeader(targetOrOptions) {
  ensureBrandFavicon();

  const user = authStore?.getUser?.() || null;
  const cartItems = cartStore?.getItems?.() || [];
  const cartCount = Array.isArray(cartItems)
    ? cartItems.reduce((sum, item) => sum + (Number(item.quantity) || 1), 0)
    : 0;

  const displayName = user?.fullName || user?.name || 'Khách hàng';
  const displayEmail = user?.email || '';
  const initial = displayName.trim().charAt(0).toUpperCase() || 'U';
  const role = String(user?.role || '').toUpperCase().replace(/^ROLE_/, '');
  const isStaffOrAdmin = role === 'ADMIN' || role === 'STAFF';
  const dashboardPath = role === 'STAFF' ? '/staff/index.html' : '/admin/index.html';
  const currentQ = new URLSearchParams(window.location.search).get('q') || '';

  const html = `
    <header style="position:sticky;top:0;z-index:40;background:#ffffff;border-bottom:1px solid #e2e8f0;box-shadow:0 1px 3px rgba(15,23,42,0.04);">
      <div style="max-width:1280px;margin:0 auto;padding:0 20px;height:66px;display:flex;align-items:center;justify-content:space-between;gap:16px;">
        <a href="/index.html" style="display:flex;align-items:center;gap:10px;text-decoration:none;flex-shrink:0;">
          <div style="width:40px;height:40px;border-radius:11px;background:linear-gradient(135deg,#ef4444 0%,#b91c1c 100%);color:#ffffff;display:flex;align-items:center;justify-content:center;box-shadow:0 4px 10px rgba(220,38,38,0.25);flex-shrink:0;">
            <svg xmlns="http://www.w3.org/2000/svg" width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
              <rect width="20" height="15" x="2" y="7" rx="2.5" ry="2.5"/>
              <polyline points="17 2 12 7 7 2"/>
              <line x1="8" y1="12" x2="16" y2="12"/>
            </svg>
          </div>
          <div style="line-height:1.2;">
            <div style="font-weight:800;font-size:16.5px;letter-spacing:-0.02em;color:#0f172a;">
              ĐIỆN MÁY <span style="color:#dc2626;">PHA HẰNG</span>
            </div>
            <div style="font-size:11px;font-weight:500;color:#64748b;margin-top:2px;">
              Chuyên thiết bị điện tử • điện lạnh • gia dụng
            </div>
          </div>
        </a>

        <form id="header-search-form" action="/index.html" method="get" style="flex:1;max-width:460px;position:relative;display:flex;align-items:center;">
          <input
            type="text"
            id="header-search-input"
            name="q"
            value="${currentQ.replace(/"/g, '&quot;')}"
            placeholder="Bạn cần tìm tivi, tủ lạnh, điều hòa..."
            style="width:100%;height:40px;padding:0 42px 0 16px;font-size:14px;color:#0f172a;background:#f8fafc;border:1px solid #cbd5e1;border-radius:999px;outline:none;box-sizing:border-box;"
          />
          <button type="submit" aria-label="Tìm kiếm" style="position:absolute;right:4px;top:50%;transform:translateY(-50%);width:32px;height:32px;border:none;border-radius:999px;background:transparent;color:#64748b;display:flex;align-items:center;justify-content:center;cursor:pointer;">
            <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/></svg>
          </button>
        </form>

        <div style="display:flex;align-items:center;gap:10px;flex-shrink:0;">
          <a href="/customer/warranty.html" style="display:inline-flex;align-items:center;gap:6px;height:38px;padding:0 13px;border-radius:11px;border:1px solid #e2e8f0;background:#ffffff;color:#334155;font-size:14px;font-weight:600;text-decoration:none;white-space:nowrap;">
            <svg xmlns="http://www.w3.org/2000/svg" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#dc2626" stroke-width="2"><path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/><path d="m9 12 2 2 4-4"/></svg>
            <span>Tra cứu bảo hành</span>
          </a>

          <a href="/customer/cart.html" style="display:inline-flex;align-items:center;gap:6px;height:38px;padding:0 13px;border-radius:11px;border:1px solid #e2e8f0;background:#ffffff;color:#0f172a;font-size:14px;font-weight:600;text-decoration:none;white-space:nowrap;">
            <svg xmlns="http://www.w3.org/2000/svg" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#dc2626" stroke-width="2"><circle cx="8" cy="21" r="1"/><circle cx="19" cy="21" r="1"/><path d="M2.05 2.05h2l2.66 12.42a2 2 0 0 0 2 1.58h9.78a2 2 0 0 0 1.95-1.57l1.65-7.43H5.12"/></svg>
            <span>Giỏ hàng (<span id="header-cart-count">${cartCount}</span>)</span>
          </a>

          ${
            user
              ? `
            <div style="position:relative;">
              <button type="button" id="user-menu-trigger" style="display:inline-flex;align-items:center;gap:7px;height:40px;padding:0 12px 0 8px;border-radius:11px;border:1px solid #e2e8f0;background:#ffffff;cursor:pointer;">
                <span style="width:30px;height:30px;border-radius:999px;background:#fef2f2;color:#dc2626;font-weight:700;font-size:14px;display:flex;align-items:center;justify-content:center;">${initial}</span>
                <span style="font-size:15px;font-weight:600;color:#0f172a;max-width:120px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${displayName}</span>
              </button>
              <div id="user-menu-dropdown" style="display:none;position:absolute;right:0;margin-top:8px;width:250px;background:#ffffff;border-radius:14px;border:1px solid #e2e8f0;box-shadow:0 10px 25px rgba(15,23,42,0.1);padding:6px 0;z-index:50;">
                <div style="padding:10px 14px;border-bottom:1px solid #f1f5f9;">
                  <div style="font-size:15px;font-weight:700;color:#0f172a;">${displayName}</div>
                  <div style="font-size:13px;color:#64748b;margin-top:3px;">${displayEmail}</div>
                </div>
                <div style="padding:4px 0;">
                  ${isStaffOrAdmin ? `<a href="${dashboardPath}" style="display:block;padding:10px 16px;font-size:15px;font-weight:600;color:#b45309;text-decoration:none;">${role === 'STAFF' ? 'Trang nhân viên' : 'Trang quản trị'}</a>` : ''}
                  ${!isStaffOrAdmin ? `
                    <a href="/customer/profile.html" style="display:block;padding:10px 16px;font-size:15px;color:#334155;text-decoration:none;">Tài khoản của tôi</a>
                    <a href="/customer/my-orders.html" style="display:block;padding:10px 16px;font-size:15px;color:#334155;text-decoration:none;">Đơn hàng của tôi</a>
                    <a href="/customer/vouchers.html" style="display:block;padding:10px 16px;font-size:15px;color:#334155;text-decoration:none;">Ví voucher của tôi</a>
                  ` : ''}
                </div>
                <div style="padding-top:4px;border-top:1px solid #f1f5f9;">
                  <button type="button" id="header-logout-btn" style="width:100%;text-align:left;padding:10px 16px;border:none;background:transparent;font-size:15px;font-weight:600;color:#dc2626;cursor:pointer;">Đăng xuất</button>
                </div>
              </div>
            </div>
          `
              : `
            <a href="/login.html" style="display:inline-flex;align-items:center;gap:6px;height:38px;padding:0 14px;border-radius:11px;border:1px solid #e2e8f0;background:#ffffff;color:#0f172a;font-size:14px;font-weight:600;text-decoration:none;white-space:nowrap;">
              <span>Đăng nhập</span>
            </a>
          `
          }
        </div>
      </div>
    </header>
  `;

  let container =
    (typeof targetOrOptions === 'string' ? document.querySelector(targetOrOptions) : targetOrOptions) ||
    document.getElementById('app-header') ||
    document.getElementById('header') ||
    document.querySelector('[data-header]');

  if (!container) {
    container = document.createElement('div');
    container.id = 'app-header';
    document.body.prepend(container);
  }
  container.innerHTML = html;

  const trigger = document.getElementById('user-menu-trigger');
  const dropdown = document.getElementById('user-menu-dropdown');
  if (trigger && dropdown) {
    trigger.addEventListener('click', (e) => {
      e.stopPropagation();
      dropdown.style.display = dropdown.style.display === 'block' ? 'none' : 'block';
    });
    document.addEventListener('click', () => {
      dropdown.style.display = 'none';
    });
  }

  document.getElementById('header-logout-btn')?.addEventListener('click', () => {
    authStore?.logout?.();
    window.location.href = '/login.html';
  });
}

export const mountHeader = renderHeader;
export const initHeader = renderHeader;
export default renderHeader;
