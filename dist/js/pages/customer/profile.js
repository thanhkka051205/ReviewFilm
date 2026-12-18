import { renderHeader } from '../../components/shared/header.js';
import { renderFooter } from '../../components/shared/footer.js';
import { requireCustomer } from '../../guards/roleGuard.js';
import { authStore } from '../../stores/authStore.js';
import { apiClient } from '../../services/apiClient.js';
import { esc } from '../../utils/dom.js';
import { confirmDialog } from '../../components/shared/modal.js';
import { toast } from '../../components/shared/toast.js';

const state = {
  activeTab: 'personal',
  user: null,
  profileLoading: true,
  profileError: '',
  editingProfile: false,
  profileDraft: null,
  addresses: [],
  addressesLoading: false,
  addressesLoaded: false,
  addressesError: '',
  addressDraft: null,
  lockMessage: '',
};

const tabs = [
  { id: 'personal', label: 'Thông tin cá nhân' },
  { id: 'password', label: 'Đổi mật khẩu' },
  { id: 'addresses', label: 'Sổ địa chỉ' },
];

function unwrapResponse(response) {
  if (!response || typeof response !== 'object') return response;
  if (response.data && typeof response.data === 'object') return response.data;
  if (response.result && typeof response.result === 'object') return response.result;
  return response;
}

function escapeAttribute(value) {
  return esc(value).replace(/"/g, '&quot;');
}

function showRequestError(error) {
  if (error?.status === 401) {
    authStore.logoutClient();
    window.location.replace('/login.html');
    return;
  }
  toast.error(error?.message || 'Không thể kết nối tới máy chủ. Vui lòng thử lại.');
}

async function loadProfile() {
  state.profileLoading = true;
  state.profileError = '';
  renderPage();
  try {
    const response = unwrapResponse(await apiClient.getMyProfile());
    if (!response?.email) throw new Error('Máy chủ chưa trả về thông tin tài khoản.');
    state.user = response;
    authStore.setAuth(authStore.getToken(), response);
  } catch (error) {
    state.profileError = error?.message || 'Không thể tải thông tin tài khoản.';
    if (error?.status === 401) {
      authStore.logoutClient();
      window.location.replace('/login.html');
      return;
    }
  } finally {
    state.profileLoading = false;
    renderPage();
  }
}

async function loadAddresses() {
  state.addressesLoading = true;
  state.addressesError = '';
  renderPage();
  try {
    const response = unwrapResponse(await apiClient.getMyAddresses());
    if (!Array.isArray(response)) throw new Error('Dữ liệu sổ địa chỉ không hợp lệ.');
    state.addresses = response.slice().sort((left, right) => {
      if (Boolean(left.isDefault) !== Boolean(right.isDefault)) {
        return left.isDefault ? -1 : 1;
      }
      return Number(right.addressId) - Number(left.addressId);
    });
    state.addressesLoaded = true;
  } catch (error) {
    state.addressesError = error?.message || 'Không thể tải sổ địa chỉ.';
    if (error?.status === 401) {
      authStore.logoutClient();
      window.location.replace('/login.html');
      return;
    }
  } finally {
    state.addressesLoading = false;
    renderPage();
  }
}

function renderPage() {
  const content = document.getElementById('profile-content');
  if (!content) return;

  const panel = state.profileLoading
    ? '<div class="rounded-xl border border-slate-200 bg-white p-8 text-sm text-slate-600">Đang tải tài khoản...</div>'
    : state.profileError
      ? `<div class="rounded-xl border border-red-200 bg-white p-6 text-sm text-red-700" role="alert">
          <p>Không thể tải thông tin từ Backend: ${esc(state.profileError)}</p>
          <button type="button" id="profile-retry" class="mt-4 rounded-lg border border-slate-300 px-4 py-2 font-semibold text-slate-700">Thử lại</button>
        </div>`
      : renderActivePanel();

  content.innerHTML = `
    <div class="mx-auto max-w-6xl">
      <p class="mb-2 text-sm text-slate-500"><a href="/index.html" class="hover:underline">Trang chủ</a> &gt; Tài khoản của tôi</p>
      <h1 class="mb-5 text-2xl font-bold text-slate-900">Tài khoản của tôi</h1>
      <div class="grid gap-5 md:grid-cols-[230px_minmax(0,1fr)]">
        <nav class="h-fit rounded-xl border border-slate-200 bg-slate-50 p-2" aria-label="Các mục tài khoản">
          ${tabs.map((tab) => `
            <button type="button" data-account-tab="${tab.id}" aria-current="${state.activeTab === tab.id ? 'page' : 'false'}"
              class="mb-1 w-full rounded-md border px-3 py-3 text-left text-sm ${state.activeTab === tab.id ? 'border-blue-700 bg-blue-100 font-bold text-blue-800' : 'border-slate-200 bg-white font-medium text-slate-700 hover:bg-slate-100'}">
              ${tab.label}
            </button>
          `).join('')}
        </nav>
        <section class="min-w-0">${state.lockMessage || panel}</section>
      </div>
    </div>
  `;

  content.querySelectorAll('[data-account-tab]').forEach((button) => {
    button.addEventListener('click', () => {
      state.activeTab = button.dataset.accountTab;
      renderPage();
      if (state.activeTab === 'addresses' && !state.addressesLoaded) loadAddresses();
    });
  });
  document.getElementById('profile-retry')?.addEventListener('click', loadProfile);

  if (!state.profileError && !state.profileLoading && !state.lockMessage) {
    if (state.activeTab === 'personal') bindProfileEvents();
    if (state.activeTab === 'password') bindPasswordEvents();
    if (state.activeTab === 'addresses') bindAddressEvents();
  }
}

function renderActivePanel() {
  if (state.activeTab === 'password') return renderPasswordPanel();
  if (state.activeTab === 'addresses') return renderAddressPanel();
  return renderPersonalPanel();
}

function renderPersonalPanel() {
  const user = state.user || {};
  const draft = state.profileDraft || user;
  const emailChanged = String(draft.email || '').trim() !== String(user.email || '');

  return `
    <div class="space-y-4">
      <section class="rounded-xl border border-slate-200 bg-white p-5 sm:p-6">
        <h2 class="mb-4 text-base font-bold text-slate-900">Thông tin cá nhân - chế độ xem</h2>
        <dl class="space-y-3">
          ${[
            ['Họ và tên', user.fullName],
            ['Email', user.email],
            ['Số điện thoại', user.phone],
          ].map(([label, value]) => `
            <div class="grid gap-1 sm:grid-cols-[150px_minmax(0,1fr)]">
              <dt class="text-sm text-slate-500">${label}</dt>
              <dd class="break-words text-sm font-semibold text-slate-900">${esc(value || 'Chưa có dữ liệu')}</dd>
            </div>
          `).join('')}
        </dl>
        ${state.editingProfile ? '' : `
          <div class="mt-5 flex justify-end">
            <button type="button" id="profile-edit" class="rounded-lg border border-blue-700 px-5 py-2 text-sm font-bold text-blue-800 hover:bg-blue-50">Cập nhật</button>
          </div>
        `}
      </section>

      ${state.editingProfile ? `
        <section class="rounded-xl border border-blue-700 bg-white p-5 sm:p-6">
          <h2 class="mb-4 text-base font-bold text-blue-800">Cập nhật thông tin</h2>
          <form id="profile-edit-form" novalidate>
            ${renderTextField('profile-name', 'Họ và tên', draft.fullName, 'text', 'Họ và tên', true)}
            ${renderTextField('profile-email', 'Email', draft.email, 'email', 'Email', true)}
            <div id="email-password-field">
              ${emailChanged ? renderTextField('profile-current-password', 'Mật khẩu hiện tại', draft.currentPassword, 'password', 'Nhập mật khẩu hiện tại', true) : ''}
            </div>
            ${renderTextField('profile-phone', 'Số điện thoại', draft.phone, 'tel', '10 chữ số', true)}
            <div id="profile-form-error" class="hidden mt-2 rounded-md bg-red-50 p-2 text-sm text-red-700" role="alert"></div>
            <div class="mt-5 flex flex-wrap justify-end gap-3">
              <button type="button" id="profile-cancel" class="rounded-lg border border-blue-700 px-5 py-2 text-sm font-bold text-blue-800">Hủy</button>
              <button type="submit" id="profile-save" class="rounded-lg bg-blue-800 px-5 py-2 text-sm font-bold text-white hover:bg-blue-900">Lưu</button>
            </div>
          </form>
        </section>
      ` : ''}
    </div>
  `;
}

function renderTextField(id, label, value, type, placeholder, required = false) {
  return `
    <div class="mb-3">
      <label for="${id}" class="mb-1 block text-sm font-semibold text-slate-800">${label}${required ? ' *' : ''}</label>
      <input id="${id}" name="${id}" type="${type}" value="${escapeAttribute(value || '')}" placeholder="${placeholder}"
        class="h-10 w-full max-w-xl rounded-md border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-700 focus:outline-none"
        ${required ? 'required' : ''} autocomplete="${type !== 'password' ? 'off' : id.includes('new') || id.includes('confirm') ? 'new-password' : 'current-password'}">
      <p id="${id}-error" class="mt-1 min-h-4 text-xs text-red-600" aria-live="polite"></p>
    </div>
  `;
}

function renderPasswordPanel() {
  return `
    <section class="rounded-xl border border-slate-200 bg-white p-5 sm:p-6">
      <h2 class="mb-5 text-base font-bold text-slate-900">Đổi mật khẩu</h2>
      <form id="password-form" class="max-w-xl" novalidate>
        ${renderTextField('password-current', 'Mật khẩu hiện tại', '', 'password', 'Nhập mật khẩu hiện tại', true)}
        ${renderTextField('password-new', 'Mật khẩu mới (tối thiểu 8 ký tự, gồm chữ và số)', '', 'password', 'Nhập mật khẩu mới', true)}
        ${renderTextField('password-confirm', 'Nhập lại mật khẩu mới', '', 'password', 'Nhập lại mật khẩu mới', true)}
        <p class="mb-4 text-xs text-slate-500">Mật khẩu hiện tại sai 5 lần liên tiếp sẽ khóa tạm 15 phút và đăng xuất tài khoản.</p>
        <div id="password-form-error" class="hidden mb-3 rounded-md bg-red-50 p-2 text-sm text-red-700" role="alert"></div>
        <div class="flex justify-end gap-3">
          <button type="button" id="password-cancel" class="rounded-lg border border-blue-700 px-5 py-2 text-sm font-bold text-blue-800">Hủy</button>
          <button type="submit" id="password-save" class="rounded-lg bg-blue-800 px-5 py-2 text-sm font-bold text-white hover:bg-blue-900">Lưu</button>
        </div>
      </form>
    </section>
  `;
}

function renderAddressPanel() {
  if (state.addressesLoading) {
    return '<section class="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600">Đang tải sổ địa chỉ...</section>';
  }
  if (state.addressesError) {
    return `<section class="rounded-xl border border-red-200 bg-white p-6 text-sm text-red-700" role="alert">
      <p>Không thể tải sổ địa chỉ từ Backend: ${esc(state.addressesError)}</p>
      <button type="button" id="addresses-retry" class="mt-4 rounded-lg border border-slate-300 px-4 py-2 font-semibold text-slate-700">Thử lại</button>
    </section>`;
  }

  const draft = state.addressDraft;
  return `
    <div class="space-y-4">
      <section class="rounded-xl border border-slate-200 bg-white p-5 sm:p-6">
        <div class="mb-4 flex flex-wrap items-center justify-between gap-3">
          <h2 class="text-base font-bold text-slate-900">Sổ địa chỉ</h2>
          <button type="button" id="address-add" class="rounded-lg bg-blue-800 px-4 py-2 text-sm font-bold text-white hover:bg-blue-900">Thêm địa chỉ</button>
        </div>
        ${state.addresses.length ? state.addresses.map((address) => `
          <article class="mb-3 rounded-lg border border-slate-300 p-4">
            <div class="flex flex-wrap items-start justify-between gap-2">
              <p class="text-sm font-bold text-slate-900">${esc(address.receiverName)} | ${esc(address.receiverPhone)}</p>
              ${address.isDefault
                ? '<span class="rounded-md border border-emerald-500 bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-700">Mặc định</span>'
                : `<button type="button" data-address-default="${address.addressId}" class="rounded-md border border-blue-700 px-3 py-1 text-xs font-semibold text-blue-800">Đặt làm mặc định</button>`}
            </div>
            <p class="my-3 text-sm text-slate-700">${esc(address.addressDetail)}</p>
            <div class="flex gap-2">
              <button type="button" data-address-edit="${address.addressId}" class="rounded-md border border-blue-700 px-4 py-1.5 text-xs font-bold text-blue-800">Cập nhật</button>
              <button type="button" data-address-delete="${address.addressId}" class="rounded-md border border-red-600 px-4 py-1.5 text-xs font-bold text-red-700">Xóa</button>
            </div>
          </article>
        `).join('') : '<p class="rounded-lg border border-dashed border-slate-300 p-6 text-center text-sm text-slate-500">Bạn chưa lưu địa chỉ giao hàng nào.</p>'}
      </section>

      ${draft ? `
        <section class="rounded-xl border border-blue-700 bg-white p-5 sm:p-6">
          <h2 class="mb-4 text-base font-bold text-blue-800">${draft.addressId ? 'Cập nhật địa chỉ' : 'Thêm địa chỉ'}</h2>
          <form id="address-form" novalidate>
            ${renderTextField('address-name', 'Họ tên người nhận', draft.receiverName, 'text', 'Họ và tên', true)}
            ${renderTextField('address-phone', 'Số điện thoại', draft.receiverPhone, 'tel', '10 chữ số', true)}
            <div class="mb-3">
              <label for="address-detail" class="mb-1 block text-sm font-semibold text-slate-800">Địa chỉ chi tiết *</label>
              <textarea id="address-detail" rows="3" placeholder="Số nhà, đường, xã/phường, huyện, tỉnh"
                class="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-700 focus:outline-none" required>${esc(draft.addressDetail || '')}</textarea>
              <p id="address-detail-error" class="mt-1 min-h-4 text-xs text-red-600" aria-live="polite"></p>
            </div>
            <label class="mb-4 flex items-center gap-2 text-sm text-slate-700">
              <input id="address-default" type="checkbox" ${draft.isDefault ? 'checked' : ''} ${state.addresses.length === 0 && !draft.addressId ? 'disabled' : ''}>
              Đặt làm địa chỉ mặc định
            </label>
            ${state.addresses.length === 0 && !draft.addressId ? '<p class="mb-3 text-xs text-slate-500">Địa chỉ đầu tiên luôn được đặt làm mặc định.</p>' : ''}
            <div id="address-form-error" class="hidden mb-3 rounded-md bg-red-50 p-2 text-sm text-red-700" role="alert"></div>
            <div class="flex justify-end gap-3">
              <button type="button" id="address-cancel" class="rounded-lg border border-blue-700 px-5 py-2 text-sm font-bold text-blue-800">Hủy</button>
              <button type="submit" id="address-save" class="rounded-lg bg-blue-800 px-5 py-2 text-sm font-bold text-white hover:bg-blue-900">Lưu</button>
            </div>
          </form>
        </section>
      ` : ''}
    </div>
  `;
}

function setFieldError(id, message) {
  const input = document.getElementById(id);
  const error = document.getElementById(`${id}-error`);
  if (error) error.textContent = message || '';
  if (input) input.setAttribute('aria-invalid', message ? 'true' : 'false');
}

function validateTenDigitPhone(value) {
  return /^\d{10}$/.test(value);
}

function bindProfileEvents() {
  document.getElementById('profile-edit')?.addEventListener('click', () => {
    state.profileDraft = {
      fullName: state.user.fullName || '',
      email: state.user.email || '',
      phone: state.user.phone || '',
      currentPassword: '',
    };
    state.editingProfile = true;
    renderPage();
  });

  const form = document.getElementById('profile-edit-form');
  if (!form) return;

  ['profile-name', 'profile-email', 'profile-current-password', 'profile-phone'].forEach((id) => {
    document.getElementById(id)?.addEventListener('input', (event) => {
      const property = id === 'profile-name' ? 'fullName'
        : id === 'profile-email' ? 'email'
          : id === 'profile-phone' ? 'phone' : 'currentPassword';
      state.profileDraft[property] = event.target.value;
      if (id === 'profile-email') syncEmailPasswordField();
      setFieldError(id, '');
    });
  });

  document.getElementById('profile-cancel')?.addEventListener('click', async () => {
    const dirty = ['fullName', 'email', 'phone'].some(
      (key) => String(state.profileDraft[key] || '').trim() !== String(state.user[key] || ''),
    ) || Boolean(state.profileDraft.currentPassword);
    if (dirty && !await confirmDialog({
      title: 'Hủy cập nhật',
      message: 'Các thay đổi chưa lưu sẽ bị bỏ. Bạn có muốn tiếp tục?',
      confirmText: 'Bỏ thay đổi',
      cancelText: 'Tiếp tục chỉnh sửa',
    })) return;

    state.editingProfile = false;
    state.profileDraft = null;
    renderPage();
  });

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const fullName = document.getElementById('profile-name').value.trim();
    const email = document.getElementById('profile-email').value.trim();
    const phone = document.getElementById('profile-phone').value.trim();
    const currentPassword = document.getElementById('profile-current-password')?.value || '';
    let valid = true;

    if (!fullName) {
      setFieldError('profile-name', 'Vui lòng nhập họ và tên.');
      valid = false;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
      setFieldError('profile-email', 'Email không hợp lệ.');
      valid = false;
    }
    if (!validateTenDigitPhone(phone)) {
      setFieldError('profile-phone', 'Số điện thoại phải gồm đúng 10 chữ số.');
      valid = false;
    }
    if (email.toLowerCase() !== String(state.user.email || '').toLowerCase() && !currentPassword) {
      setFieldError('profile-current-password', 'Nhập mật khẩu hiện tại để đổi email.');
      valid = false;
    }
    if (!valid) return;

    const saveButton = document.getElementById('profile-save');
    saveButton.disabled = true;
    try {
      const response = unwrapResponse(await apiClient.updateMyProfile({
        fullName,
        email,
        phone,
        ...(email.toLowerCase() !== String(state.user.email || '').toLowerCase()
          ? { currentPassword }
          : {}),
      }));
      const user = response?.user || response;
      if (!user?.email) throw new Error('Máy chủ chưa xác nhận thông tin tài khoản mới.');
      state.user = user;
      authStore.setAuth(response.accessToken || authStore.getToken(), user);
      state.editingProfile = false;
      state.profileDraft = null;
      renderHeader();
      renderPage();
      toast.success('Đã cập nhật thông tin');
    } catch (error) {
      if (error?.status === 401) {
        showRequestError(error);
        return;
      }
      const message = error?.message || 'Không thể cập nhật thông tin.';
      if (/email/i.test(message) && error?.status === 409) {
        setFieldError('profile-email', message);
      } else if (/điện thoại/i.test(message) && error?.status === 409) {
        setFieldError('profile-phone', message);
      } else if (/mật khẩu hiện tại/i.test(message)) {
        setFieldError('profile-current-password', message);
      } else {
        document.getElementById('profile-form-error').textContent = message;
        document.getElementById('profile-form-error').classList.remove('hidden');
      }
      saveButton.disabled = false;
    }
  });
}

function syncEmailPasswordField() {
  const host = document.getElementById('email-password-field');
  if (!host) return;
  const changed = document.getElementById('profile-email').value.trim().toLowerCase()
    !== String(state.user.email || '').toLowerCase();
  const existingField = document.getElementById('profile-current-password');
  if (changed && !existingField) {
    host.innerHTML = renderTextField(
      'profile-current-password',
      'Mật khẩu hiện tại',
      state.profileDraft.currentPassword,
      'password',
      'Nhập mật khẩu hiện tại',
      true,
    );
    document.getElementById('profile-current-password').addEventListener('input', (event) => {
      state.profileDraft.currentPassword = event.target.value;
      setFieldError('profile-current-password', '');
    });
  } else if (!changed && existingField) {
    state.profileDraft.currentPassword = '';
    host.innerHTML = '';
  }
}

function bindPasswordEvents() {
  const form = document.getElementById('password-form');
  document.getElementById('password-cancel')?.addEventListener('click', () => {
    form?.reset();
    ['password-current', 'password-new', 'password-confirm'].forEach((id) => setFieldError(id, ''));
    const error = document.getElementById('password-form-error');
    if (error) {
      error.textContent = '';
      error.classList.add('hidden');
    }
  });
  if (!form) return;

  ['password-current', 'password-new', 'password-confirm'].forEach((id) => {
    document.getElementById(id)?.addEventListener('input', () => setFieldError(id, ''));
  });

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const currentPassword = document.getElementById('password-current').value;
    const newPassword = document.getElementById('password-new').value;
    const confirmNewPassword = document.getElementById('password-confirm').value;
    let valid = true;

    if (!currentPassword) {
      setFieldError('password-current', 'Vui lòng nhập mật khẩu hiện tại.');
      valid = false;
    }
    if (newPassword.length < 8 || !/\p{L}/u.test(newPassword) || !/\d/.test(newPassword)) {
      setFieldError('password-new', 'Mật khẩu cần ít nhất 8 ký tự, gồm chữ và số.');
      valid = false;
    } else if (newPassword === currentPassword) {
      setFieldError('password-new', 'Mật khẩu mới phải khác mật khẩu hiện tại.');
      valid = false;
    }
    if (confirmNewPassword !== newPassword) {
      setFieldError('password-confirm', 'Mật khẩu nhập lại không khớp.');
      valid = false;
    }
    if (!valid) return;

    const button = document.getElementById('password-save');
    button.disabled = true;
    const generalError = document.getElementById('password-form-error');
    try {
      await apiClient.changeMyPassword({ currentPassword, newPassword, confirmNewPassword });
      form.reset();
      toast.success('Đổi mật khẩu thành công');
    } catch (error) {
      if (error?.status === 423) {
        state.lockMessage = `
          <div class="rounded-xl border border-red-300 bg-red-50 p-6 text-sm text-red-800" role="alert">
            ${esc(error.message || 'Tài khoản bị khóa tạm 15 phút.')}
            <p class="mt-2">Bạn đã được đăng xuất; đang chuyển về trang đăng nhập...</p>
          </div>
        `;
        authStore.logoutClient();
        renderHeader();
        renderPage();
        window.setTimeout(() => window.location.replace('/login.html?reason=password-locked'), 1800);
        return;
      }
      if (/mật khẩu hiện tại/i.test(error?.message || '')) {
        setFieldError('password-current', error.message);
      } else if (/khác mật khẩu/i.test(error?.message || '')) {
        setFieldError('password-new', error.message);
      } else if (/nhập lại/i.test(error?.message || '')) {
        setFieldError('password-confirm', error.message);
      } else {
        generalError.textContent = error?.message || 'Không thể đổi mật khẩu.';
        generalError.classList.remove('hidden');
      }
      button.disabled = false;
    }
  });
}

function bindAddressEvents() {
  document.getElementById('addresses-retry')?.addEventListener('click', loadAddresses);
  document.getElementById('address-add')?.addEventListener('click', () => {
    state.addressDraft = { receiverName: '', receiverPhone: '', addressDetail: '', isDefault: state.addresses.length === 0 };
    renderPage();
  });

  document.querySelectorAll('[data-address-edit]').forEach((button) => {
    button.addEventListener('click', () => {
      const address = state.addresses.find((item) => String(item.addressId) === button.dataset.addressEdit);
      if (!address) return;
      state.addressDraft = { ...address };
      renderPage();
    });
  });

  document.querySelectorAll('[data-address-default]').forEach((button) => {
    button.addEventListener('click', async () => {
      try {
        await apiClient.setMyDefaultAddress(button.dataset.addressDefault);
        await loadAddresses();
        toast.success('Đã đặt làm địa chỉ mặc định');
      } catch (error) {
        showRequestError(error);
      }
    });
  });

  document.querySelectorAll('[data-address-delete]').forEach((button) => {
    button.addEventListener('click', async () => {
      const address = state.addresses.find((item) => String(item.addressId) === button.dataset.addressDelete);
      if (!address || !await confirmDialog({
        title: 'Xóa địa chỉ',
        message: `Bạn có chắc muốn xóa địa chỉ của ${address.receiverName}?`,
        confirmText: 'Xóa địa chỉ',
        cancelText: 'Hủy',
        danger: true,
      })) return;
      try {
        await apiClient.deleteMyAddress(address.addressId);
        await loadAddresses();
        toast.success('Đã xóa địa chỉ');
      } catch (error) {
        showRequestError(error);
      }
    });
  });

  document.getElementById('address-cancel')?.addEventListener('click', () => {
    state.addressDraft = null;
    renderPage();
  });

  const form = document.getElementById('address-form');
  if (!form) return;
  ['address-name', 'address-phone', 'address-detail'].forEach((id) => {
    document.getElementById(id)?.addEventListener('input', () => setFieldError(id, ''));
  });
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const receiverName = document.getElementById('address-name').value.trim();
    const receiverPhone = document.getElementById('address-phone').value.trim();
    const addressDetail = document.getElementById('address-detail').value.trim();
    const isDefault = document.getElementById('address-default').checked;
    let valid = true;
    if (!receiverName) {
      setFieldError('address-name', 'Vui lòng nhập họ tên người nhận.');
      valid = false;
    }
    if (!validateTenDigitPhone(receiverPhone)) {
      setFieldError('address-phone', 'Số điện thoại phải gồm đúng 10 chữ số.');
      valid = false;
    }
    if (!addressDetail) {
      setFieldError('address-detail', 'Vui lòng nhập địa chỉ chi tiết.');
      valid = false;
    }
    if (!valid) return;

    const button = document.getElementById('address-save');
    button.disabled = true;
    try {
      const payload = { receiverName, receiverPhone, addressDetail, isDefault };
      if (state.addressDraft.addressId) {
        await apiClient.updateMyAddress(state.addressDraft.addressId, payload);
      } else {
        await apiClient.createMyAddress(payload);
      }
      state.addressDraft = null;
      await loadAddresses();
      toast.success('Đã lưu địa chỉ');
    } catch (error) {
      if (error?.status === 401) {
        showRequestError(error);
        return;
      }
      const message = error?.message || 'Không thể lưu địa chỉ.';
      document.getElementById('address-form-error').textContent = message;
      document.getElementById('address-form-error').classList.remove('hidden');
      button.disabled = false;
    }
  });
}

if (requireCustomer()) {
  renderHeader();
  renderFooter();
  renderPage();
  loadProfile();
}
