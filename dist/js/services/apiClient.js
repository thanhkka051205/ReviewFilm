import { API_CONFIG } from '../config/apiConfig.js?v=11';
import {
  apiClient as compatibleApiClient,
  tokenManager,
} from './apiClientCompat.js';

const ENV_API_URL =
  window.__API_BASE_URL__ ||
  (typeof import.meta !== 'undefined' && import.meta.env && import.meta.env.VITE_API_BASE_URL) ||
  '';

export const API_BASE_URL = (ENV_API_URL || API_CONFIG.BASE_URL).replace(/\/$/, '');

export function getApiBaseUrl() {
  return API_BASE_URL;
}

export async function apiRequest(endpoint, options = {}) {
  const path = endpoint.startsWith('/') ? endpoint : `/${endpoint}`;
  const token =
    tokenManager.get('client') ||
    tokenManager.get('admin') ||
    localStorage.getItem('token') ||
    localStorage.getItem('accessToken');

  const headers = {
    'Content-Type': 'application/json',
    'ngrok-skip-browser-warning': 'true',
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...(options.headers || {}),
  };

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const err = new Error(data?.message || `HTTP ${response.status}`);
    err.status = response.status;
    err.data = data;
    throw err;
  }
  return data;
}

export { tokenManager };

export const apiClient = {
  ...compatibleApiClient,
  get: (url, config = {}) => {
    const query = config.params
      ? '?' + new URLSearchParams(config.params).toString()
      : '';
    return apiRequest(`${url}${query}`, { method: 'GET' });
  },
  post: (url, body) =>
    apiRequest(url, { method: 'POST', body: JSON.stringify(body) }),
  put: (url, body) =>
    apiRequest(url, { method: 'PUT', body: JSON.stringify(body) }),
  delete: (url) => apiRequest(url, { method: 'DELETE' }),
};

export default apiClient;
