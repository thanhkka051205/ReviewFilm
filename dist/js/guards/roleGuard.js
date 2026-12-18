/**
 * Bảo vệ route và phân quyền Client vs Admin (DEC-001, UI-09)
 */
import { authStore } from '../stores/authStore.js';

/**
 * Yêu cầu quyền Quản trị (ADMIN hoặc STAFF) để vào trang quản trị
 */
export function requireAdmin() {
  const user = authStore.getUser();
  const role = String(user?.role || '').toUpperCase().replace(/^ROLE_/, '');
  if (!user || (role !== 'ADMIN' && role !== 'STAFF')) {
    window.location.replace('/login.html');
    return false;
  }
  return true;
}

export function requireStaff() {
  const user = authStore.getUser();
  const role = String(user?.role || '').toUpperCase().replace(/^ROLE_/, '');
  if (role === 'STAFF') return true;

  if (role === 'ADMIN') {
    window.location.replace('/admin/index.html');
  } else {
    window.location.replace('/login.html');
  }
  return false;
}

/**
 * Yêu cầu quyền Khách hàng đã đăng nhập để vào xem đơn hàng cá nhân
 */
export function requireCustomer() {
  const user = authStore.getUser();
  const role = String(user?.role || '').toUpperCase().replace(/^ROLE_/, '');
  if (!user || role === 'ADMIN' || role === 'STAFF') {
    window.location.replace('/login.html?redirect=' + encodeURIComponent(window.location.pathname + window.location.search));
    return false;
  }
  return true;
}
