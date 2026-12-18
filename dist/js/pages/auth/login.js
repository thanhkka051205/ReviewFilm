import { renderHeader } from "../../components/shared/header.js?v=11";
import { renderFooter } from "../../components/shared/footer.js?v=11";
import { authStore } from "../../stores/authStore.js?v=11";
import { showToast } from "../../components/shared/toast.js?v=11";
import { apiClient } from "../../services/apiClient.js?v=11";

renderHeader();
renderFooter();

const EYE_OPEN_SVG = `<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M2.062 12.348a1 1 0 0 1 0-.696 10.75 10.75 0 0 1 19.876 0 1 1 0 0 1 0 .696 10.75 10.75 0 0 1-19.876 0"/><circle cx="12" cy="12" r="3"/></svg>`;
const EYE_OFF_SVG = `<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10.733 5.076a10.744 10.744 0 0 1 11.205 6.575 1 1 0 0 1 0 .696 10.747 10.747 0 0 1-1.444 2.49"/><path d="M14.084 14.158a3 3 0 0 1-4.242-4.242"/><path d="M17.479 17.499a10.75 10.75 0 0 1-15.417-5.151 1 1 0 0 1 0-.696 10.75 10.75 0 0 1 4.446-5.143"/><path d="m2 2 20 20"/></svg>`;

function renderLoginPage() {
  const container =
    document.getElementById("app-login") ||
    document.querySelector("main") ||
    document.body;

  container.innerHTML = `
    <div style="display:flex;align-items:center;justify-content:center;padding:44px 20px;">
      <div style="width:100%;max-width:420px;background:#ffffff;border:1px solid #e2e8f0;border-radius:20px;padding:32px 28px;box-shadow:0 12px 32px rgba(15,23,42,0.06);">
        <div style="text-align:center;margin-bottom:24px;">
          <a href="./index.html" style="display:inline-flex;align-items:center;gap:10px;text-decoration:none;margin-bottom:14px;">
            <div style="width:42px;height:42px;border-radius:12px;background:linear-gradient(135deg,#ef4444 0%,#b91c1c 100%);color:#ffffff;display:flex;align-items:center;justify-content:center;box-shadow:0 4px 10px rgba(220,38,38,0.25);">
              <svg xmlns="http://www.w3.org/2000/svg" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                <rect width="20" height="15" x="2" y="7" rx="2.5" ry="2.5"/>
                <polyline points="17 2 12 7 7 2"/>
                <line x1="8" y1="12" x2="16" y2="12"/>
              </svg>
            </div>
            <span style="font-weight:800;font-size:18px;letter-spacing:-0.02em;color:#0f172a;">
              ĐIỆN MÁY <span style="color:#dc2626;">PHA HẰNG</span>
            </span>
          </a>
          <h1 style="font-size:21px;font-weight:800;color:#0f172a;margin:0 0 4px;">Đăng nhập tài khoản</h1>
          <p style="font-size:13px;color:#64748b;margin:0;">Chào mừng bạn quay lại mua sắm và tra cứu bảo hành</p>
        </div>

        <form id="ph-login-form" novalidate>
          <div style="margin-bottom:16px;">
            <label for="login-email" style="display:block;font-size:13px;font-weight:700;color:#0f172a;margin-bottom:6px;">
              Email
            </label>
            <input
              type="email"
              id="login-email"
              name="email"
              autocomplete="email"
              placeholder="nhapemail@gmail.com"
              style="width:100%;height:42px;padding:0 14px;border-radius:11px;border:1px solid #cbd5e1;font-size:14px;color:#0f172a;outline:none;box-sizing:border-box;"
            />
            <div id="err-login-email" style="display:none;font-size:12px;font-weight:600;color:#dc2626;margin-top:5px;"></div>
          </div>

          <div style="margin-bottom:18px;">
            <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:6px;">
              <label for="login-password" style="font-size:13px;font-weight:700;color:#0f172a;">
                Mật khẩu
              </label>
              <a href="./forgot-password.html" style="font-size:12px;font-weight:600;color:#dc2626;text-decoration:none;">
                Quên mật khẩu?
              </a>
            </div>
            <div style="position:relative;">
              <input
                type="password"
                id="login-password"
                name="password"
                autocomplete="current-password"
                placeholder="Nhập mật khẩu"
                style="width:100%;height:42px;padding:0 42px 0 14px;border-radius:11px;border:1px solid #cbd5e1;font-size:14px;color:#0f172a;outline:none;box-sizing:border-box;"
              />
              <button
                type="button"
                id="toggle-pwd-btn"
                aria-label="Hiện hoặc ẩn mật khẩu"
                style="position:absolute;right:8px;top:50%;transform:translateY(-50%);width:32px;height:32px;border:none;background:transparent;color:#64748b;cursor:pointer;display:flex;align-items:center;justify-content:center;padding:0;"
              >
                ${EYE_OPEN_SVG}
              </button>
            </div>
            <div id="err-login-password" style="display:none;font-size:12px;font-weight:600;color:#dc2626;margin-top:5px;"></div>
          </div>

          <button
            type="submit"
            id="login-submit-btn"
            style="width:100%;height:44px;border-radius:12px;border:none;background:#dc2626;color:#ffffff;font-size:14px;font-weight:700;cursor:pointer;box-shadow:0 4px 12px rgba(220,38,38,0.22);"
          >
            Đăng nhập
          </button>

          <div id="login-general-error" style="display:none;margin-top:14px;padding:11px 14px;border-radius:11px;background:#fef2f2;border:1px solid #fecaca;color:#991b1b;font-size:13px;font-weight:600;text-align:center;"></div>
        </form>

        <div style="text-align:center;margin-top:20px;font-size:13px;color:#64748b;">
          Chưa có tài khoản?
          <a href="./register.html" style="font-weight:700;color:#dc2626;text-decoration:none;">Đăng ký ngay</a>
        </div>
      </div>
    </div>
  `;

  bindLoginEvents();
}

function setFieldError(field, message) {
  const input = document.getElementById(`login-${field}`);
  const errEl = document.getElementById(`err-login-${field}`);
  if (!input || !errEl) return;

  if (message) {
    input.style.borderColor = "#dc2626";
    input.style.background = "#fef2f2";
    errEl.textContent = message;
    errEl.style.display = "block";
  } else {
    input.style.borderColor = "#cbd5e1";
    input.style.background = "#ffffff";
    errEl.textContent = "";
    errEl.style.display = "none";
  }
}

function setGeneralError(message) {
  const box = document.getElementById("login-general-error");
  if (!box) return;
  box.textContent = message || "";
  box.style.display = message ? "block" : "none";
}

function bindLoginEvents() {
  const form = document.getElementById("ph-login-form");
  const emailInput = document.getElementById("login-email");
  const passwordInput = document.getElementById("login-password");
  const toggleBtn = document.getElementById("toggle-pwd-btn");
  const submitBtn = document.getElementById("login-submit-btn");

  emailInput?.addEventListener("input", () => {
    setFieldError("email", "");
    setGeneralError("");
  });

  passwordInput?.addEventListener("input", () => {
    setFieldError("password", "");
    setGeneralError("");
  });

  toggleBtn?.addEventListener("click", () => {
    const isPwd = passwordInput.type === "password";
    passwordInput.type = isPwd ? "text" : "password";
    toggleBtn.innerHTML = isPwd ? EYE_OFF_SVG : EYE_OPEN_SVG;
  });

  form?.addEventListener("submit", async (e) => {
    e.preventDefault();
    setFieldError("email", "");
    setFieldError("password", "");
    setGeneralError("");

    const email = (emailInput?.value || "").trim();
    const password = passwordInput?.value || "";

    let hasError = false;
    if (!email) {
      setFieldError("email", "Vui lòng nhập email");
      hasError = true;
    } else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
      setFieldError("email", "Email không đúng định dạng");
      hasError = true;
    }
    if (!password) {
      setFieldError("password", "Vui lòng nhập mật khẩu");
      hasError = true;
    }
    if (hasError) return;

    submitBtn.disabled = true;
    submitBtn.textContent = "Đang đăng nhập...";

    try {
      const { accessToken: token, user } = await apiClient.login(
        email,
        password,
        "client",
      );
      if (!token || !user) {
        throw new Error("Máy chủ không trả về phiên đăng nhập hợp lệ.");
      }

      const role = String(user?.role || "").toUpperCase().replace(/^ROLE_/, "");
      const destinations = {
        ADMIN: "./admin/index.html",
        STAFF: "./staff/index.html",
        CUSTOMER: "./index.html",
        CUSTOM: "./index.html",
      };
      const destination = destinations[role];
      if (!destination) {
        apiClient.logout("client");
        const error = new Error("Tài khoản không có vai trò được hỗ trợ.");
        error.status = 403;
        throw error;
      }

      if (typeof authStore?.setAuth === "function") {
        authStore.setAuth(token, user);
      } else {
        if (token) localStorage.setItem("token", token);
        if (user) localStorage.setItem("user", JSON.stringify(user));
      }

      showToast("Đăng nhập thành công!", "success");
      setTimeout(() => {
        window.location.href = destination;
      }, 400);
    } catch (err) {
      const rawMsg = (err?.data?.message || err?.message || "").toLowerCase();
      const errorCode = (err?.data?.code || "").toUpperCase();
      const emailNotFound =
        errorCode === "EMAIL_NOT_FOUND" ||
        rawMsg.includes("user not found") ||
        rawMsg.includes("email not found");
      const wrongPassword =
        errorCode === "WRONG_PASSWORD" ||
        rawMsg.includes("wrong password") ||
        rawMsg.includes("mật khẩu không chính xác");
      const invalidCredentials =
        rawMsg.includes("bad credentials") ||
        rawMsg.includes("email or password") ||
        rawMsg.includes("email hoặc mật khẩu");

      if (!err?.status) {
        setGeneralError("Không thể kết nối máy chủ Backend.");
      } else if (emailNotFound) {
        setFieldError("email", "Sai email");
      } else if (wrongPassword) {
        setFieldError("password", "Sai mật khẩu");
      } else if (invalidCredentials || err?.status === 401 || err?.status === 400) {
        setFieldError("email", "Sai email hoặc mật khẩu");
        setFieldError("password", "Sai email hoặc mật khẩu");
      } else {
        setGeneralError(err?.data?.message || "Đăng nhập thất bại");
      }
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = "Đăng nhập";
    }
  });
}

renderLoginPage();
