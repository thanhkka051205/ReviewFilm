import { createStore } from '../utils/store.js';
import { API_CONFIG } from '../config/apiConfig.js';
import { apiClient, tokenManager } from '../services/apiClient.js';
import { mockService } from '../services/mockService.js';
import { cartStore } from './cartStore.js';

const TOKEN_KEY = 'token';
const USER_KEY = 'user';
const clientAuthStore = createStore('phh_client_session', { user: null });
const adminAuthStore = createStore('phh_admin_session', { user: null });

function normalizedRole(user) {
  return String(user?.role || '').toUpperCase().replace(/^ROLE_/, '');
}

function shouldUseAuthApi() {
  return Boolean(API_CONFIG.USE_API && API_CONFIG.DOMAINS?.auth !== 'local');
}

function shouldFallbackToMock(error) {
  return Boolean(error?.isNetworkError && API_CONFIG.FALLBACK_TO_MOCK);
}

function storeSession(user, store) {
  store.set({ user });
}

export const authStore = {
  getToken() {
    return localStorage.getItem(TOKEN_KEY) || localStorage.getItem('accessToken') || '';
  },
  getUser() {
    try {
      const raw = localStorage.getItem(USER_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch (_) {
      return null;
    }
  },
  setAuth(token, user) {
    if (token) {
      localStorage.setItem(TOKEN_KEY, token);
      localStorage.setItem('accessToken', token);
      tokenManager.set(token, 'client');
    }
    if (user) {
      localStorage.setItem(USER_KEY, JSON.stringify(user));
      const role = normalizedRole(user);
      if (role === 'ADMIN' || role === 'STAFF') {
        storeSession(user, adminAuthStore);
        if (token) tokenManager.set(token, 'admin');
      } else {
        storeSession(user, clientAuthStore);
      }
    }
  },
  logout() {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem('accessToken');
    localStorage.removeItem(USER_KEY);
    tokenManager.clear('client');
    tokenManager.clear('admin');
    clientAuthStore.set({ user: null });
    adminAuthStore.set({ user: null });
    cartStore.reset();
  },
  getClientUser() {
    const user = clientAuthStore.get().user;
    if (user) return user;
    const currentUser = this.getUser();
    return normalizedRole(currentUser) === 'ADMIN' ||
      normalizedRole(currentUser) === 'STAFF'
      ? null
      : currentUser;
  },
  async loginClient(email, password) {
    if (!email || !password) {
      throw new Error('Vui lòng nhập đầy đủ email và mật khẩu.');
    }

    if (shouldUseAuthApi()) {
      try {
        const { accessToken, user } = await apiClient.login(
          email.trim(),
          password,
          'client',
        );
        if (!user) {
          apiClient.logout('client');
          throw new Error('Không nhận được thông tin tài khoản từ máy chủ.');
        }
        if (!user.isActive) {
          apiClient.logout('client');
          throw new Error('Tài khoản đã bị tạm khóa. Vui lòng liên hệ hotline.');
        }
        this.setAuth(accessToken, user);
        const role = normalizedRole(user);
        if (role === 'ADMIN' || role === 'STAFF') {
          tokenManager.set(accessToken, 'admin');
          storeSession(user, adminAuthStore);
        }
        return user;
      } catch (error) {
        if (!shouldFallbackToMock(error)) throw error;
      }
    }

    const users = await mockService.getUsers();
    const user = users.find(
      (candidate) =>
        candidate.email.toLowerCase() === email.trim().toLowerCase(),
    );
    if (!user || (user.password && user.password !== password)) {
      throw new Error('Email hoặc mật khẩu không chính xác.');
    }
    if (!user.isActive) {
      throw new Error('Tài khoản đã bị tạm khóa. Vui lòng liên hệ hotline.');
    }
    this.setAuth('', user);
    return user;
  },
  async registerClient(userData) {
    let user;
    if (shouldUseAuthApi()) {
      try {
        user = await apiClient.register({
          fullName: userData.fullName,
          email: userData.email,
          password: userData.password,
          phone: userData.phone,
        });
      } catch (error) {
        if (!shouldFallbackToMock(error)) throw error;
      }
    }
    if (!user) user = await mockService.registerUser(userData);
    user = {
      ...user,
      phone: userData.phone || user.phone || '',
      agreedPrivacyPolicy: Boolean(userData.agreedPrivacyPolicy),
    };
    this.setAuth('', user);
    return user;
  },
  logoutClient() {
    apiClient.logout('client');
    tokenManager.clear('client');
    clientAuthStore.set({ user: null });
    cartStore.reset();
    const currentUser = this.getUser();
    if (normalizedRole(currentUser) !== 'ADMIN' &&
        normalizedRole(currentUser) !== 'STAFF') {
      localStorage.removeItem(USER_KEY);
      localStorage.removeItem(TOKEN_KEY);
      localStorage.removeItem('accessToken');
    }
  },
  subscribeClient(fn) {
    return clientAuthStore.subscribe(fn);
  },
  getAdminUser() {
    return adminAuthStore.get().user;
  },
  async loginAdmin(email, password) {
    if (!email || !password) {
      throw new Error('Vui lòng nhập đầy đủ email và mật khẩu.');
    }

    if (shouldUseAuthApi()) {
      try {
        const { accessToken, user } = await apiClient.login(
          email.trim(),
          password,
          'admin',
        );
        const role = normalizedRole(user);
        if (!user || (role !== 'ADMIN' && role !== 'STAFF')) {
          apiClient.logout('admin');
          throw new Error('Bạn không có quyền truy cập cổng Quản trị.');
        }
        if (!user.isActive) {
          apiClient.logout('admin');
          throw new Error('Tài khoản quản trị đang bị khóa.');
        }
        this.setAuth(accessToken, user);
        tokenManager.set(accessToken, 'admin');
        return user;
      } catch (error) {
        if (!shouldFallbackToMock(error)) throw error;
      }
    }

    const users = await mockService.getUsers();
    const user = users.find(
      (candidate) =>
        candidate.email.toLowerCase() === email.trim().toLowerCase(),
    );
    const role = normalizedRole(user);
    if (!user || (role !== 'ADMIN' && role !== 'STAFF')) {
      throw new Error('Bạn không có quyền truy cập cổng Quản trị.');
    }
    if (user.password && user.password !== password) {
      throw new Error('Email hoặc mật khẩu quản trị không chính xác.');
    }
    if (!user.isActive) {
      throw new Error('Tài khoản quản trị đang bị khóa.');
    }
    this.setAuth('', user);
    return user;
  },
  logoutAdmin() {
    apiClient.logout('admin');
    tokenManager.clear('admin');
    adminAuthStore.set({ user: null });
    const currentUser = this.getUser();
    if (normalizedRole(currentUser) === 'ADMIN' ||
        normalizedRole(currentUser) === 'STAFF') {
      localStorage.removeItem(USER_KEY);
      localStorage.removeItem(TOKEN_KEY);
      localStorage.removeItem('accessToken');
    }
  },
  subscribeAdmin(fn) {
    return adminAuthStore.subscribe(fn);
  },
};

export default authStore;
