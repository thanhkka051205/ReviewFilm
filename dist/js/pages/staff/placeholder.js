import { authStore } from '../../stores/authStore.js';
import { apiClient } from '../../services/apiClient.js';
import { requireStaff } from '../../guards/roleGuard.js';
import { esc } from '../../utils/dom.js';
import { validateEmail, validatePhone } from '../../utils/validate.js';
import { toast } from '../../components/shared/toast.js';

const menu = [
  ['Tổng quan', '/staff/index.html', 'dashboard', 'layout-dashboard'],
  ['Đơn hàng', '/staff/orders.html', 'orders', 'package'],
  ['Sản phẩm & Tồn kho', '/staff/products.html', 'products', 'box'],
  ['Tra cứu bảo hành', '/staff/warranties.html', 'warranties', 'shield-check'],
  ['Tài khoản của tôi', '/staff/profile.html', 'profile', 'user-round'],
];

function unwrapResponse(res) {
  if (!res || typeof res !== 'object') return res;
  if ('data' in res && res.data && typeof res.data === 'object') return res.data;
  return res;
}

function refreshIcons() {
  window.lucide?.createIcons();
}

function handleLogout() {
  authStore.logout();
  window.location.replace('/login.html');
}

function renderShell({ page, title, user, mainHtml }) {
  const root = document.getElementById('staff-page');
  if (!root) return;
  const displayName = user.fullName || user.name || 'Nhân viên';

  root.innerHTML = `
    <div class="flex min-h-screen bg-slate-50 text-slate-900">
      <aside class="hidden md:flex md:sticky top-0 left-0 h-screen w-64 shrink-0 flex-col border-r border-slate-200 bg-white">
        <div class="p-6 border-b border-slate-100">
          <a class="block text-xl font-black text-red-600" href="/staff/index.html">ĐIỆN MÁY PHA HẰNG</a>
          <p class="mt-1 text-xs text-slate-500">CỔNG THÔNG TIN NHÂN VIÊN</p>
        </div>
        <nav class="flex-1 overflow-y-auto p-3 space-y-1">
          ${menu.map(([label, href, key, icon]) => `
            <a class="flex items-center gap-3 rounded-xl px-4 py-3 text-sm font-semibold transition ${key === page ? 'bg-red-50 text-red-600' : 'text-slate-600 hover:bg-slate-100'}" href="${href}">
              <i data-lucide="${icon}" class="w-5 h-5 shrink-0"></i>
              <span>${label}</span>
            </a>
          `).join('')}
        </nav>
        <div class="p-4 border-t border-slate-100">
          <button type="button" id="staff-sidebar-logout" class="flex items-center gap-3 w-full rounded-xl px-4 py-3 text-sm font-semibold text-red-600 hover:bg-red-50 cursor-pointer">
            <i data-lucide="log-out" class="w-5 h-5 shrink-0"></i>
            <span>Đăng xuất</span>
          </button>
        </div>
      </aside>

      <div class="flex min-w-0 flex-1 flex-col">
        <header class="sticky top-0 z-30 flex items-center justify-between border-b border-slate-200 bg-white px-5 py-4">
          <div>
            <p class="text-xs font-semibold text-slate-500">Khu vực nhân viên</p>
            <h1 class="text-lg font-bold">${esc(title)}</h1>
          </div>
          <div class="flex items-center gap-3">
            <a href="/staff/profile.html" class="flex items-center gap-2.5 text-sm font-semibold text-slate-700 hover:text-red-600 transition-colors">
              <div class="w-9 h-9 rounded-full bg-red-100 text-red-600 flex items-center justify-center shrink-0">
                <i data-lucide="user-round" class="w-4 h-4"></i>
              </div>
              <span class="hidden sm:inline">${esc(displayName)}</span>
            </a>
            <button type="button" id="staff-logout" class="inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-semibold text-red-600 hover:bg-red-50 cursor-pointer">
              <i data-lucide="log-out" class="w-4 h-4"></i>
              <span class="hidden sm:inline">Đăng xuất</span>
            </button>
          </div>
        </header>

        <nav class="flex gap-2 overflow-x-auto border-b border-slate-200 bg-white p-3 md:hidden">
          ${menu.map(([label, href, key, icon]) => `
            <a class="inline-flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-2 text-xs font-semibold ${key === page ? 'bg-red-50 text-red-600' : 'text-slate-600'}" href="${href}">
              <i data-lucide="${icon}" class="w-4 h-4 shrink-0"></i>
              <span>${label}</span>
            </a>
          `).join('')}
        </nav>

        <main class="flex-1 p-5 md:p-8">${mainHtml}</main>
      </div>
    </div>
  `;

  document.getElementById('staff-logout')?.addEventListener('click', handleLogout);
  document.getElementById('staff-sidebar-logout')?.addEventListener('click', handleLogout);
  refreshIcons();
}

function buildProfileHtml(user, status = {}, addressRecord = null) {
  const fullName = user.fullName || user.name || '';
  const email = user.email || '';
  const phone = user.phone || '';
  const role = user.role || 'STAFF';
  const rawId = user.userId ?? user.id ?? '';
  const staffCode = rawId ? `NV${String(rawId).padStart(4, '0')}` : 'Chưa có';
  const addressDetail = addressRecord?.addressDetail || '';

  return `
    <section class="mx-auto max-w-2xl rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-5">
      <div class="flex items-center justify-between border-b border-slate-100 pb-4">
        <div class="flex items-center gap-3">
          <div class="w-12 h-12 rounded-full bg-red-100 text-red-600 flex items-center justify-center shrink-0">
            <i data-lucide="user-round" class="w-6 h-6"></i>
          </div>
          <div>
            <h2 class="text-xl font-black text-slate-900">Hồ sơ nhân viên</h2>
            <p class="text-xs text-slate-500">Xem và cập nhật thông tin tài khoản nhân viên</p>
          </div>
        </div>
        <span class="px-3 py-1 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 text-xs font-bold">
          ${esc(role)}
        </span>
      </div>

      ${status.error ? `<div class="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs font-semibold text-red-700" role="alert">${esc(status.error)}</div>` : ''}
      ${status.success ? `<div class="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-semibold text-emerald-700" role="status">${esc(status.success)}</div>` : ''}

      <form id="staff-profile-form" class="space-y-4 text-sm">
        <div class="space-y-1.5">
          <label class="block text-xs font-bold text-slate-700">Mã nhân viên</label>
          <input
            type="text"
            value="${esc(staffCode)}"
            readonly
            class="w-full h-11 rounded-xl border border-slate-200 bg-slate-50 px-3.5 font-mono text-sm font-bold text-slate-600 cursor-not-allowed"
          />
        </div>

        <div class="space-y-1.5">
          <label for="staff-profile-name" class="block text-xs font-bold text-slate-700">
            Họ và tên <span class="text-red-600">*</span>
          </label>
          <input
            id="staff-profile-name"
            type="text"
            value="${esc(fullName)}"
            placeholder="Nhập họ và tên..."
            class="w-full h-11 rounded-xl border border-slate-200 px-3.5 text-sm font-semibold focus:border-red-600 outline-hidden"
            required
          />
          <p id="err-staff-name" class="hidden text-xs font-medium text-red-600"></p>
        </div>

        <div class="space-y-1.5">
          <label for="staff-profile-email" class="block text-xs font-bold text-slate-700">
            Email <span class="text-red-600">*</span>
          </label>
          <input
            id="staff-profile-email"
            type="email"
            value="${esc(email)}"
            placeholder="nhanvien@phahang.vn"
            class="w-full h-11 rounded-xl border border-slate-200 px-3.5 text-sm font-semibold focus:border-red-600 outline-hidden"
            required
          />
          <p id="err-staff-email" class="hidden text-xs font-medium text-red-600"></p>
        </div>

        <div class="space-y-1.5">
          <label for="staff-profile-phone" class="block text-xs font-bold text-slate-700">
            Số điện thoại
          </label>
          <input
            id="staff-profile-phone"
            type="tel"
            value="${esc(phone)}"
            placeholder="Ví dụ: 0988123456"
            class="w-full h-11 rounded-xl border border-slate-200 px-3.5 font-mono text-sm font-semibold focus:border-red-600 outline-hidden"
          />
          <p id="err-staff-phone" class="hidden text-xs font-medium text-red-600"></p>
        </div>

        <div class="space-y-1.5">
          <label for="staff-profile-address" class="block text-xs font-bold text-slate-700">
            Địa chỉ liên hệ
          </label>
          <input
            id="staff-profile-address"
            type="text"
            value="${esc(addressDetail)}"
            placeholder="Chưa có địa chỉ (nhập nếu muốn lưu)"
            class="w-full h-11 rounded-xl border border-slate-200 px-3.5 text-sm font-semibold focus:border-red-600 outline-hidden"
          />
          <p id="err-staff-address" class="hidden text-xs font-medium text-red-600"></p>
        </div>

        <div id="staff-current-password-wrap" class="hidden space-y-1.5">
          <label for="staff-current-password" class="block text-xs font-bold text-slate-700">
            Mật khẩu hiện tại <span class="text-red-600">*</span> <span class="font-normal text-slate-500">(bắt buộc khi đổi email)</span>
          </label>
          <input
            id="staff-current-password"
            type="password"
            placeholder="Nhập mật khẩu hiện tại..."
            class="w-full h-11 rounded-xl border border-slate-200 px-3.5 text-sm font-semibold focus:border-red-600 outline-hidden"
          />
          <p id="err-staff-current-password" class="hidden text-xs font-medium text-red-600"></p>
        </div>

        <div class="flex flex-wrap items-center justify-end gap-3 pt-2 border-t border-slate-100">
          <button
            type="submit"
            id="staff-profile-save"
            class="inline-flex items-center gap-2 rounded-xl bg-red-600 hover:bg-red-700 px-5 py-2.5 text-sm font-bold text-white transition cursor-pointer disabled:opacity-60"
          >
            <i data-lucide="save" class="w-4 h-4"></i>
            <span>Lưu thay đổi</span>
          </button>
        </div>
      </form>
    </section>
  `;
}

function setErr(id, msg) {
  const el = document.getElementById(id);
  if (!el) return;
  el.textContent = msg || '';
  el.classList.toggle('hidden', !msg);
}

function pickDefaultAddress(res) {
  const payload = res?.data ?? res;
  const list = Array.isArray(payload)
    ? payload
    : Array.isArray(payload?.content)
      ? payload.content
      : Array.isArray(payload?.result)
        ? payload.result
        : [];
  if (!list.length) return null;
  return list.find((a) => a.isDefault) || list[0];
}

async function initProfilePage({ page, title }) {
  let user = authStore.getUser() || {};
  let addressRecord = null;
  renderShell({ page, title, user, mainHtml: buildProfileHtml(user, {}, addressRecord) });

  try {
    const [freshRes, addrRes] = await Promise.all([
      apiClient.getMyProfile(),
      apiClient.getMyAddresses().catch(() => null),
    ]);
    const fresh = unwrapResponse(freshRes);
    if (fresh?.email) {
      user = fresh;
      authStore.setAuth(authStore.getToken(), fresh);
    }
    addressRecord = addrRes ? pickDefaultAddress(addrRes) : null;
    renderShell({ page, title, user, mainHtml: buildProfileHtml(user, {}, addressRecord) });
  } catch (error) {
    if (error?.status === 401) {
      handleLogout();
      return;
    }
    console.warn('Không thể tải hồ sơ mới nhất:', error);
  }

  bindProfileForm(page, title, user, addressRecord);
}

function bindProfileForm(page, title, currentUser, addressRecord = null) {
  const form = document.getElementById('staff-profile-form');
  const emailInput = document.getElementById('staff-profile-email');
  const pwWrap = document.getElementById('staff-current-password-wrap');

  const syncPwField = () => {
    const nextEmail = emailInput?.value?.trim().toLowerCase() || '';
    const origEmail = String(currentUser.email || '').trim().toLowerCase();
    pwWrap?.classList.toggle('hidden', !nextEmail || nextEmail === origEmail);
  };
  emailInput?.addEventListener('input', syncPwField);

  form?.addEventListener('submit', async (event) => {
    event.preventDefault();
    setErr('err-staff-name', '');
    setErr('err-staff-email', '');
    setErr('err-staff-phone', '');
    setErr('err-staff-current-password', '');

    const fullName = document.getElementById('staff-profile-name')?.value?.trim() || '';
    const email = emailInput?.value?.trim() || '';
    const phone = document.getElementById('staff-profile-phone')?.value?.trim() || '';
    const addressDetail = document.getElementById('staff-profile-address')?.value?.trim() || '';
    const currentPassword = document.getElementById('staff-current-password')?.value || '';
    setErr('err-staff-address', '');
    const emailChanged = email.toLowerCase() !== String(currentUser.email || '').toLowerCase();

    let valid = true;
    if (!fullName) {
      setErr('err-staff-name', 'Vui lòng nhập họ và tên.');
      valid = false;
    }
    if (!email || !validateEmail(email)) {
      setErr('err-staff-email', 'Vui lòng nhập email hợp lệ.');
      valid = false;
    }
    if (phone && !validatePhone(phone)) {
      setErr('err-staff-phone', 'Số điện thoại không hợp lệ (10 số VN).');
      valid = false;
    }
    if (emailChanged && !currentPassword) {
      setErr('err-staff-current-password', 'Nhập mật khẩu hiện tại để đổi email.');
      valid = false;
    }
    if (!valid) return;

    const saveBtn = document.getElementById('staff-profile-save');
    if (saveBtn) saveBtn.disabled = true;

    try {
      const response = unwrapResponse(await apiClient.updateMyProfile({
        fullName,
        email,
        phone,
        ...(emailChanged ? { currentPassword } : {}),
      }));
      const updatedUser = response?.user || response || { ...currentUser, fullName, email, phone };
      let nextAddressRecord = addressRecord;
      if (addressDetail) {
        const addrPayload = {
          receiverName: fullName,
          receiverPhone: phone || currentUser.phone || '0000000000',
          addressDetail,
          isDefault: true,
        };
        if (addressRecord?.addressId) {
          await apiClient.updateMyAddress(addressRecord.addressId, addrPayload);
          nextAddressRecord = { ...addressRecord, ...addrPayload };
        } else {
          const created = unwrapResponse(await apiClient.createMyAddress(addrPayload));
          nextAddressRecord = created?.addressId ? created : { ...addrPayload };
        }
      }
      authStore.setAuth(authStore.getToken(), updatedUser);
      toast.success('Đã cập nhật hồ sơ nhân viên thành công!');
      renderShell({
        page,
        title,
        user: updatedUser,
        mainHtml: buildProfileHtml(updatedUser, { success: 'Đã lưu thay đổi thông tin nhân viên.' }, nextAddressRecord),
      });
      bindProfileForm(page, title, updatedUser, nextAddressRecord);
    } catch (error) {
      if (error?.status === 401) {
        handleLogout();
        return;
      }
      const message = error?.message || 'Không thể cập nhật hồ sơ nhân viên.';
      toast.error(message);
      renderShell({
        page,
        title,
        user: { ...currentUser, fullName, email, phone },
        mainHtml: buildProfileHtml({ ...currentUser, fullName, email, phone }, { error: message }, addressRecord),
      });
      bindProfileForm(page, title, currentUser, addressRecord);
    }
  });
}

if (requireStaff()) {
  const page = document.body.dataset.staffPage;
  const title = document.body.dataset.staffTitle || 'Khu vực nhân viên';
  const user = authStore.getUser() || {};

  if (page === 'profile') {
    initProfilePage({ page, title });
  } else {
    renderShell({
      page,
      title,
      user,
      mainHtml: `
        <section class="mx-auto max-w-3xl rounded-2xl border border-slate-200 bg-white p-8 text-center">
          <div class="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-full bg-slate-100 text-slate-500">
            <i data-lucide="database" class="w-6 h-6"></i>
          </div>
          <h2 class="text-xl font-black">Chưa có dữ liệu để hiển thị</h2>
          <p class="mt-3 text-sm leading-6 text-slate-600">
            Trang ${esc(title)} đã có đường dẫn, nhưng Backend hiện chưa cung cấp dữ liệu/chức năng tương ứng. Không có dữ liệu mẫu được hiển thị.
          </p>
          <a class="mt-6 inline-flex items-center gap-2 rounded-xl bg-red-600 px-5 py-3 text-sm font-bold text-white" href="/staff/index.html">
            <i data-lucide="layout-dashboard" class="w-4 h-4"></i>
            <span>Về tổng quan</span>
          </a>
        </section>
      `,
    });
  }
}
