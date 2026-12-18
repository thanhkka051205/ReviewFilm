import { renderHeader } from "../../components/shared/header.js?v=11";
import { renderFooter } from "../../components/shared/footer.js?v=11";
import { showToast } from "../../components/shared/toast.js?v=11";
import { apiClient } from "../../services/apiClient.js?v=11";

renderHeader();
renderFooter();

const EYE_OPEN_SVG = `<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M2.062 12.348a1 1 0 0 1 0-.696 10.75 10.75 0 0 1 19.876 0 1 1 0 0 1 0 .696 10.75 10.75 0 0 1-19.876 0"/><circle cx="12" cy="12" r="3"/></svg>`;
const EYE_OFF_SVG = `<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10.733 5.076a10.744 10.744 0 0 1 11.205 6.575 1 1 0 0 1 0 .696 10.747 10.747 0 0 1-1.444 2.49"/><path d="M14.084 14.158a3 3 0 0 1-4.242-4.242"/><path d="M17.479 17.499a10.75 10.75 0 0 1-15.417-5.151 1 1 0 0 1 0-.696 10.75 10.75 0 0 1 4.446-5.143"/><path d="m2 2 20 20"/></svg>`;

let verifiedEmail = "";

function renderForgotPasswordPage() {
  const container =
    document.getElementById("app-forgot-password") ||
    document.querySelector("main") ||
    document.body;

  container.innerHTML = `
    <div style="display:flex;align-items:center;justify-content:center;padding:48px 20px;">
      <div style="width:100%;max-width:440px;background:#ffffff;border:1px solid #e2e8f0;border-radius:20px;padding:32px 28px;box-shadow:0 12px 32px rgba(15,23,42,0.06);">
        <div style="text-align:center;margin-bottom:22px;">
          <a href="./index.html" style="display:inline-flex;align-items:center;gap:10px;text-decoration:none;margin-bottom:12px;">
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
          <h1 style="font-size:21px;font-weight:800;color:#0f172a;margin:0 0 4px;">Quên mật khẩu</h1>
          <p id="fp-subtitle" style="font-size:13px;color:#64748b;margin:0;">Nhập email đã đăng ký để đặt lại mật khẩu mới</p>
        </div>

        <!-- Bước 1: Kiểm tra email -->
        <form id="ph-forgot-email-form" novalidate>
          <div style="margin-bottom:16px;">
            <label for="fp-email" style="display:block;font-size:13px;font-weight:700;color:#0f172a;margin-bottom:6px;">
              Email <span style="color:#dc2626;">*</span>
            </label>
            <input
              type="email"
              id="fp-email"
              name="email"
              placeholder="Nhập email"
              style="width:100%;height:42px;padding:0 14px;border-radius:11px;border:1px solid #cbd5e1;font-size:14px;color:#0f172a;outline:none;box-sizing:border-box;"
            />
            <div id="err-fp-email" style="display:none;font-size:12px;font-weight:600;color:#dc2626;margin-top:5px;"></div>
          </div>

          <button
            type="submit"
            id="fp-check-btn"
            style="width:100%;height:44px;border-radius:12px;border:none;background:#dc2626;color:#ffffff;font-size:14px;font-weight:700;cursor:pointer;box-shadow:0 4px 12px rgba(220,38,38,0.22);"
          >
            Kiểm tra email
          </button>
        </form>

        <!-- Bước 2: Nhập mật khẩu mới & xác nhận mật khẩu mới -->
        <form id="ph-forgot-reset-form" novalidate style="display:none;">
          <div style="margin-bottom:14px;padding:10px 12px;border-radius:10px;background:#f8fafc;border:1px solid #e2e8f0;font-size:13px;color:#334155;">
            Tài khoản: <strong id="fp-verified-email" style="color:#0f172a;"></strong>
            <button type="button" id="fp-change-email-btn" style="float:right;border:none;background:transparent;color:#dc2626;font-size:12px;font-weight:700;cursor:pointer;">Đổi email</button>
          </div>

          <div style="margin-bottom:14px;">
            <label for="fp-newPassword" style="display:block;font-size:13px;font-weight:700;color:#0f172a;margin-bottom:6px;">
              Mật khẩu mới <span style="color:#dc2626;">*</span>
            </label>
            <div style="position:relative;">
              <input
                type="password"
                id="fp-newPassword"
                name="newPassword"
                placeholder="Tối thiểu 8 ký tự (hoa, thường, số, ký tự đặc biệt)"
                style="width:100%;height:42px;padding:0 42px 0 14px;border-radius:11px;border:1px solid #cbd5e1;font-size:14px;color:#0f172a;outline:none;box-sizing:border-box;"
              />
              <button
                type="button"
                data-toggle-pwd="fp-newPassword"
                aria-label="Hiện hoặc ẩn mật khẩu"
                style="position:absolute;right:8px;top:50%;transform:translateY(-50%);width:32px;height:32px;border:none;background:transparent;color:#64748b;cursor:pointer;display:flex;align-items:center;justify-content:center;padding:0;"
              >
                ${EYE_OPEN_SVG}
              </button>
            </div>
            <div id="err-fp-newPassword" style="display:none;font-size:12px;font-weight:600;color:#dc2626;margin-top:5px;"></div>
          </div>

          <div style="margin-bottom:18px;">
            <label for="fp-confirmPassword" style="display:block;font-size:13px;font-weight:700;color:#0f172a;margin-bottom:6px;">
              Xác nhận mật khẩu mới <span style="color:#dc2626;">*</span>
            </label>
            <div style="position:relative;">
              <input
                type="password"
                id="fp-confirmPassword"
                name="confirmPassword"
                placeholder="Nhập lại mật khẩu mới"
                style="width:100%;height:42px;padding:0 42px 0 14px;border-radius:11px;border:1px solid #cbd5e1;font-size:14px;color:#0f172a;outline:none;box-sizing:border-box;"
              />
              <button
                type="button"
                data-toggle-pwd="fp-confirmPassword"
                aria-label="Hiện hoặc ẩn mật khẩu"
                style="position:absolute;right:8px;top:50%;transform:translateY(-50%);width:32px;height:32px;border:none;background:transparent;color:#64748b;cursor:pointer;display:flex;align-items:center;justify-content:center;padding:0;"
              >
                ${EYE_OPEN_SVG}
              </button>
            </div>
            <div id="err-fp-confirmPassword" style="display:none;font-size:12px;font-weight:600;color:#dc2626;margin-top:5px;"></div>
          </div>

          <button
            type="submit"
            id="fp-reset-btn"
            style="width:100%;height:44px;border-radius:12px;border:none;background:#dc2626;color:#ffffff;font-size:14px;font-weight:700;cursor:pointer;box-shadow:0 4px 12px rgba(220,38,38,0.22);"
          >
            Đổi mật khẩu
          </button>
        </form>

        <div id="fp-message" style="display:none;margin-top:14px;padding:11px 14px;border-radius:11px;font-size:13px;font-weight:600;line-height:1.45;"></div>

        <div style="text-align:center;margin-top:20px;font-size:13px;color:#64748b;">
          <a href="./login.html" style="font-weight:700;color:#dc2626;text-decoration:none;">← Quay lại đăng nhập</a>
        </div>
      </div>
    </div>
  `;

  bindEvents();
}

function setFieldError(id, msg) {
  const input = document.getElementById(`fp-${id}`);
  const errEl = document.getElementById(`err-fp-${id}`);
  if (!input || !errEl) return;
  if (msg) {
    input.style.borderColor = "#dc2626";
    input.style.background = "#fef2f2";
    errEl.textContent = msg;
    errEl.style.display = "block";
  } else {
    input.style.borderColor = "#cbd5e1";
    input.style.background = "#ffffff";
    errEl.textContent = "";
    errEl.style.display = "none";
  }
}

function showMessage(text, isError = false) {
  const box = document.getElementById("fp-message");
  if (!box) return;
  if (!text) {
    box.style.display = "none";
    box.textContent = "";
    return;
  }
  box.textContent = text;
  box.style.display = "block";
  if (isError) {
    box.style.background = "#fef2f2";
    box.style.border = "1px solid #f87171";
    box.style.color = "#991b1b";
  } else {
    box.style.background = "#ecfdf5";
    box.style.border = "1px solid #6ee7b7";
    box.style.color = "#065f46";
  }
}

function goToStep(step) {
  const emailForm = document.getElementById("ph-forgot-email-form");
  const resetForm = document.getElementById("ph-forgot-reset-form");
  const subtitle = document.getElementById("fp-subtitle");
  const verifiedEl = document.getElementById("fp-verified-email");

  if (step === 2) {
    if (emailForm) emailForm.style.display = "none";
    if (resetForm) resetForm.style.display = "block";
    if (subtitle) subtitle.textContent = "Nhập mật khẩu mới cho tài khoản của bạn";
    if (verifiedEl) verifiedEl.textContent = verifiedEmail;
  } else {
    if (emailForm) emailForm.style.display = "block";
    if (resetForm) resetForm.style.display = "none";
    if (subtitle) subtitle.textContent = "Nhập email đã đăng ký để đặt lại mật khẩu mới";
  }
}

function bindEvents() {
  const emailForm = document.getElementById("ph-forgot-email-form");
  const resetForm = document.getElementById("ph-forgot-reset-form");
  const emailInput = document.getElementById("fp-email");
  const checkBtn = document.getElementById("fp-check-btn");
  const resetBtn = document.getElementById("fp-reset-btn");

  ["email", "newPassword", "confirmPassword"].forEach((field) => {
    document.getElementById(`fp-${field}`)?.addEventListener("input", () => {
      setFieldError(field, "");
      showMessage("");
    });
  });

  document.querySelectorAll("[data-toggle-pwd]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const targetId = btn.getAttribute("data-toggle-pwd");
      const input = document.getElementById(targetId);
      if (!input) return;
      const isPwd = input.type === "password";
      input.type = isPwd ? "text" : "password";
      btn.innerHTML = isPwd ? EYE_OFF_SVG : EYE_OPEN_SVG;
    });
  });

  document.getElementById("fp-change-email-btn")?.addEventListener("click", () => {
    verifiedEmail = "";
    showMessage("");
    goToStep(1);
  });

  // Bước 1: Kiểm tra email qua API thật
  emailForm?.addEventListener("submit", async (e) => {
    e.preventDefault();
    setFieldError("email", "");
    showMessage("");

    const email = (emailInput?.value || "").trim();
    if (!email) {
      setFieldError("email", "Vui lòng nhập email");
      return;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email)) {
      setFieldError("email", "Email không đúng định dạng");
      return;
    }

    checkBtn.disabled = true;
    checkBtn.textContent = "Đang kiểm tra...";

    try {
      await apiClient.post("/auth/forgot-password", { email });
      verifiedEmail = email;
      goToStep(2);
      showMessage("Email hợp lệ. Vui lòng nhập mật khẩu mới.", false);
    } catch (err) {
      if (err?.status === 404 || err?.status === 405 || err?.status === 501) {
        const msg = err?.data?.message || "";
        if (msg && msg.toLowerCase().includes("email")) {
          setFieldError("email", msg);
        } else {
          showMessage(
            "Backend hiện chưa mở API kiểm tra email khôi phục mật khẩu (POST /api/auth/forgot-password).",
            true,
          );
        }
      } else if (err?.status === 400) {
        setFieldError("email", err?.data?.message || "Email không tồn tại trong hệ thống.");
      } else {
        showMessage(
          err?.data?.message || err?.message || "Không thể kiểm tra email.",
          true,
        );
      }
    } finally {
      checkBtn.disabled = false;
      checkBtn.textContent = "Kiểm tra email";
    }
  });

  // Bước 2: Đổi mật khẩu qua API thật
  resetForm?.addEventListener("submit", async (e) => {
    e.preventDefault();
    setFieldError("newPassword", "");
    setFieldError("confirmPassword", "");
    showMessage("");

    const newPassword = document.getElementById("fp-newPassword")?.value || "";
    const confirmPassword =
      document.getElementById("fp-confirmPassword")?.value || "";

    const pwdRegex = /^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[^A-Za-z0-9]).{8,}$/;
    let hasError = false;
    if (!newPassword) {
      setFieldError("newPassword", "Vui lòng nhập mật khẩu mới");
      hasError = true;
    } else if (!pwdRegex.test(newPassword)) {
      setFieldError(
        "newPassword",
        "Mật khẩu cần ít nhất 8 ký tự, gồm chữ hoa, chữ thường, số và ký tự đặc biệt",
      );
      hasError = true;
    }
    if (!confirmPassword) {
      setFieldError("confirmPassword", "Vui lòng xác nhận mật khẩu mới");
      hasError = true;
    } else if (confirmPassword !== newPassword) {
      setFieldError("confirmPassword", "Mật khẩu xác nhận không khớp");
      hasError = true;
    }
    if (hasError) return;

    resetBtn.disabled = true;
    resetBtn.textContent = "Đang đổi mật khẩu...";

    try {
      await apiClient.post("/auth/reset-password", {
        email: verifiedEmail,
        newPassword,
        confirmPassword,
      });
      showToast("Đổi mật khẩu thành công! Vui lòng đăng nhập lại.", "success");
      showMessage("Đổi mật khẩu thành công. Đang chuyển về trang đăng nhập...", false);
      setTimeout(() => {
        window.location.href = "./login.html";
      }, 700);
    } catch (err) {
      if (err?.status === 404 || err?.status === 405 || err?.status === 501) {
        showMessage(
          "Backend hiện chưa mở API đổi mật khẩu (POST /api/auth/reset-password).",
          true,
        );
      } else {
        showMessage(
          err?.data?.message || err?.message || "Không thể đổi mật khẩu.",
          true,
        );
      }
    } finally {
      resetBtn.disabled = false;
      resetBtn.textContent = "Đổi mật khẩu";
    }
  });
}

renderForgotPasswordPage();
