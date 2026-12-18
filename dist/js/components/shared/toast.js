let toastContainer = null;

function ensureToastContainer() {
  if (toastContainer && document.body.contains(toastContainer)) return toastContainer;
  toastContainer = document.getElementById('ph-toast-container');
  if (!toastContainer) {
    toastContainer = document.createElement('div');
    toastContainer.id = 'ph-toast-container';
    Object.assign(toastContainer.style, {
      position: 'fixed',
      top: '20px',
      right: '20px',
      zIndex: '99999',
      display: 'flex',
      flexDirection: 'column',
      gap: '10px',
      maxWidth: '380px',
      width: 'calc(100vw - 40px)',
      pointerEvents: 'none',
    });
    document.body.appendChild(toastContainer);
  }
  return toastContainer;
}

const STYLES = {
  success: {
    bg: '#ecfdf5',
    border: '#6ee7b7',
    accent: '#059669',
    iconBg: '#d1fae5',
    titleColor: '#065f46',
    msgColor: '#064e3b',
    title: 'Thành công',
    svg: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#059669" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M20 6 9 17l-5-5"/></svg>',
  },
  error: {
    bg: '#fef2f2',
    border: '#f87171',
    accent: '#dc2626',
    iconBg: '#fee2e2',
    titleColor: '#991b1b',
    msgColor: '#7f1d1d',
    title: 'Có lỗi xảy ra',
    svg: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#dc2626" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="15" y1="9" x2="9" y2="15"/><line x1="9" y1="9" x2="15" y2="15"/></svg>',
  },
  warning: {
    bg: '#fef2f2',
    border: '#f87171',
    accent: '#dc2626',
    iconBg: '#fee2e2',
    titleColor: '#991b1b',
    msgColor: '#7f1d1d',
    title: 'Cảnh báo',
    svg: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#dc2626" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>',
  },
  info: {
    bg: '#ffffff',
    border: '#bfdbfe',
    accent: '#2563eb',
    iconBg: '#eff6ff',
    titleColor: '#1e3a8a',
    msgColor: '#334155',
    title: 'Thông báo',
    svg: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#2563eb" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>',
  },
};

export function showToast(arg1, arg2 = 'info', duration = 3200) {
  let message = '';
  let type = 'info';

  if (arg1 && typeof arg1 === 'object') {
    message = arg1.message || arg1.text || arg1.title || '';
    type = arg1.type || arg1.variant || arg2 || 'info';
    duration = arg1.duration || duration;
  } else {
    const validTypes = ['success', 'error', 'warning', 'info', 'danger'];
    if (validTypes.includes(String(arg1).toLowerCase()) && arg2 && !validTypes.includes(String(arg2).toLowerCase())) {
      type = String(arg1).toLowerCase();
      message = String(arg2);
    } else {
      message = String(arg1 || '');
      type = String(arg2 || 'info').toLowerCase();
    }
  }

  if (type === 'danger') type = 'error';
  if (!STYLES[type]) type = 'info';

  const cleanMsg = message.trim();
  if (!cleanMsg) return;

  const container = ensureToastContainer();
  const cfg = STYLES[type];

  const toast = document.createElement('div');
  Object.assign(toast.style, {
    pointerEvents: 'auto',
    background: cfg.bg,
    color: cfg.msgColor || '#0f172a',
    border: `1px solid ${cfg.border}`,
    borderLeft: `4px solid ${cfg.accent}`,
    borderRadius: '14px',
    padding: '12px 14px',
    boxShadow: '0 10px 28px rgba(15, 23, 42, 0.14)',
    display: 'flex',
    alignItems: 'flex-start',
    gap: '10px',
    fontFamily: 'system-ui, -apple-system, sans-serif',
    opacity: '0',
    transform: 'translateX(20px)',
    transition: 'opacity 0.2s ease, transform 0.2s ease',
  });

  toast.innerHTML = `
    <div style="width:28px;height:28px;border-radius:8px;background:${cfg.iconBg};display:flex;align-items:center;justify-content:center;flex-shrink:0;margin-top:1px;">
      ${cfg.svg}
    </div>
    <div style="flex:1;min-width:0;">
      <div style="font-size:13px;font-weight:700;color:${cfg.titleColor || '#0f172a'};line-height:1.3;">${cfg.title}</div>
      <div style="font-size:13px;color:${cfg.msgColor || '#334155'};line-height:1.45;margin-top:2px;word-break:break-word;">${cleanMsg}</div>
    </div>
    <button type="button" aria-label="Đóng" style="border:none;background:transparent;color:#94a3b8;cursor:pointer;padding:2px;line-height:1;font-size:16px;">✕</button>
  `;

  const removeToast = () => {
    toast.style.opacity = '0';
    toast.style.transform = 'translateX(20px)';
    setTimeout(() => toast.remove(), 200);
  };

  toast.querySelector('button').addEventListener('click', removeToast);
  container.appendChild(toast);

  requestAnimationFrame(() => {
    toast.style.opacity = '1';
    toast.style.transform = 'translateX(0)';
  });

  if (duration > 0) {
    setTimeout(removeToast, duration);
  }
}

export const toast = {
  success: (msg, ms) => showToast(msg, 'success', ms),
  error: (msg, ms) => showToast(msg, 'error', ms),
  warning: (msg, ms) => showToast(msg, 'warning', ms),
  info: (msg, ms) => showToast(msg, 'info', ms),
};

export default showToast;
