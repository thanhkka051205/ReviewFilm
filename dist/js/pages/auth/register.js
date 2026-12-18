import { renderHeader } from "../../components/shared/header.js?v=11";
import { renderFooter } from "../../components/shared/footer.js?v=11";
import { showToast } from "../../components/shared/toast.js?v=11";
import { apiClient } from "../../services/apiClient.js?v=11";

renderHeader();
renderFooter();

const EYE_OPEN_SVG = `<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M2.062 12.348a1 1 0 0 1 0-.696 10.75 10.75 0 0 1 19.876 0 1 1 0 0 1 0 .696 10.75 10.75 0 0 1-19.876 0"/><circle cx="12" cy="12" r="3"/></svg>`;
const EYE_OFF_SVG = `<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10.733 5.076a10.744 10.744 0 0 1 11.205 6.575 1 1 0 0 1 0 .696 10.747 10.747 0 0 1-1.444 2.49"/><path d="M14.084 14.158a3 3 0 0 1-4.242-4.242"/><path d="M17.479 17.499a10.75 10.75 0 0 1-15.417-5.151 1 1 0 0 1 0-.696 10.75 10.75 0 0 1 4.446-5.143"/><path d="m2 2 20 20"/></svg>`;

function renderRegisterPage() {
  const container =
    document.getElementById("app-register") ||
    document.querySelector("main") ||
    document.body;

  container.innerHTML = `
    <div style="display:flex;align-items:center;justify-content:center;padding:40px 20px;">
      <div style="width:100%;max-width:450px;background:#ffffff;border:1px solid #e2e8f0;border-radius:20px;padding:32px 28px;box-shadow:0 12px 32px rgba(15,23,42,0.06);">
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
          <h1 style="font-size:21px;font-weight:800;color:#0f172a;margin:0 0 4px;">Đăng ký tài khoản</h1>
          <p style="font-size:13px;color:#64748b;margin:0;">Tạo tài khoản mới để đặt hàng và quản lý bảo hành điện tử</p>
        </div>

        <form id="ph-register-form" novalidate>
          <div style="margin-bottom:14px;">
            <label for="reg-fullName" style="display:block;font-size:13px;font-weight:700;color:#0f172a;margin-bottom:6px;">
              Họ và tên <span style="color:#dc2626;">*</span>
            </label>
            <input
              type="text"
              id="reg-fullName"
              name="fullName"
              placeholder="Nguyễn Văn A"
              style="width:100%;height:42px;padding:0 14px;border-radius:11px;border:1px solid #cbd5e1;font-size:14px;color:#0f172a;outline:none;box-sizing:border-box;"
            />
            <div id="err-reg-fullName" style="display:none;font-size:12px;font-weight:600;color:#dc2626;margin-top:5px;"></div>
          </div>

          <div style="margin-bottom:14px;">
            <label for="reg-email" style="display:block;font-size:13px;font-weight:700;color:#0f172a;margin-bottom:6px;">
              Email <span style="color:#dc2626;">*</span>
            </label>
            <input
              type="email"
              id="reg-email"
              name="email"
              placeholder="Nhập email"
              style="width:100%;height:42px;padding:0 14px;border-radius:11px;border:1px solid #cbd5e1;font-size:14px;color:#0f172a;outline:none;box-sizing:border-box;"
            />
            <div id="err-reg-email" style="display:none;font-size:12px;font-weight:600;color:#dc2626;margin-top:5px;"></div>
          </div>

          <div style="margin-bottom:14px;">
            <label for="reg-phone" style="display:block;font-size:13px;font-weight:700;color:#0f172a;margin-bottom:6px;">
              Số điện thoại <span style="color:#dc2626;">*</span>
            </label>
            <input
              type="tel"
              id="reg-phone"
              name="phone"
              placeholder="0912345678"
              style="width:100%;height:42px;padding:0 14px;border-radius:11px;border:1px solid #cbd5e1;font-size:14px;color:#0f172a;outline:none;box-sizing:border-box;"
            />
            <div id="err-reg-phone" style="display:none;font-size:12px;font-weight:600;color:#dc2626;margin-top:5px;"></div>
          </div>

          <div style="margin-bottom:14px;">
            <label for="reg-password" style="display:block;font-size:13px;font-weight:700;color:#0f172a;margin-bottom:6px;">
              Mật khẩu <span style="color:#dc2626;">*</span>
            </label>
            <div style="position:relative;">
              <input
                type="password"
                id="reg-password"
                name="password"
                placeholder="Tối thiểu 8 ký tự (hoa, thường, số, ký tự đặc biệt)"
                style="width:100%;height:42px;padding:0 42px 0 14px;border-radius:11px;border:1px solid #cbd5e1;font-size:14px;color:#0f172a;outline:none;box-sizing:border-box;"
              />
              <button
                type="button"
                data-toggle-pwd="reg-password"
                aria-label="Hiện hoặc ẩn mật khẩu"
                style="position:absolute;right:8px;top:50%;transform:translateY(-50%);width:32px;height:32px;border:none;background:transparent;color:#64748b;cursor:pointer;display:flex;align-items:center;justify-content:center;padding:0;"
              >
                ${EYE_OPEN_SVG}
              </button>
            </div>
            <div id="err-reg-password" style="display:none;font-size:12px;font-weight:600;color:#dc2626;margin-top:5px;"></div>
          </div>

          <div style="margin-bottom:18px;">
            <label for="reg-confirmPassword" style="display:block;font-size:13px;font-weight:700;color:#0f172a;margin-bottom:6px;">
              Xác nhận mật khẩu <span style="color:#dc2626;">*</span>
            </label>
            <div style="position:relative;">
              <input
                type="password"
                id="reg-confirmPassword"
                name="confirmPassword"
                placeholder="Nhập lại mật khẩu"
                style="width:100%;height:42px;padding:0 42px 0 14px;border-radius:11px;border:1px solid #cbd5e1;font-size:14px;color:#0f172a;outline:none;box-sizing:border-box;"
              />
              <button
                type="button"
                data-toggle-pwd="reg-confirmPassword"
                aria-label="Hiện hoặc ẩn mật khẩu"
                style="position:absolute;right:8px;top:50%;transform:translateY(-50%);width:32px;height:32px;border:none;background:transparent;color:#64748b;cursor:pointer;display:flex;align-items:center;justify-content:center;padding:0;"
              >
                ${EYE_OPEN_SVG}
              </button>
            </div>
            <div id="err-reg-confirmPassword" style="display:none;font-size:12px;font-weight:600;color:#dc2626;margin-top:5px;"></div>
          </div>

          <button
            type="submit"
            id="reg-submit-btn"
            style="width:100%;height:44px;border-radius:12px;border:none;background:#dc2626;color:#ffffff;font-size:14px;font-weight:700;cursor:pointer;box-shadow:0 4px 12px rgba(220,38,38,0.22);"
          >
            Đăng ký tài khoản
          </button>

          <div id="reg-general-error" style="display:none;margin-top:14px;padding:11px 14px;border-radius:11px;background:#fef2f2;border:1px solid #fecaca;color:#991b1b;font-size:13px;font-weight:600;text-align:center;"></div>
        </form>

        <div style="text-align:center;margin-top:20px;font-size:13px;color:#64748b;">
          Đã có tài khoản?
          <a href="./login.html" style="font-weight:700;color:#dc2626;text-decoration:none;">Đăng nhập</a>
        </div>
      </div>
    </div>
  `;

  bindRegisterEvents();
}

function setRegError(field, message) {
  const input = document.getElementById(`reg-${field}`);
  const errEl = document.getElementById(`err-reg-${field}`);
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

function setRegGeneralError(message) {
  const box = document.getElementById("reg-general-error");
  if (!box) return;
  box.textContent = message || "";
  box.style.display = message ? "block" : "none";
}

function bindRegisterEvents() {
  const form = document.getElementById("ph-register-form");
  const submitBtn = document.getElementById("reg-submit-btn");

  ["fullName", "email", "phone", "password", "confirmPassword"].forEach(
    (field) => {
      document.getElementById(`reg-${field}`)?.addEventListener("input", () => {
        setRegError(field, "");
        setRegGeneralError("");
      });
    },
  );

  const phoneInput = document.getElementById("reg-phone");
  const validatePhoneLive = () => {
    const val = (phoneInput?.value || "").trim();
    if (!val) return;
    if (!/^(0[35789][0-9]{8}|\+84[35789][0-9]{8})$/.test(val)) {
      setRegError(
        "phone",
        "Số điện thoại phải gồm đúng 10 số, bắt đầu bằng 03, 05, 07, 08 hoặc 09 (không chứa khoảng trắng, dấu gạch ngang)",
      );
    }
  };
  phoneInput?.addEventListener("blur", validatePhoneLive);
  phoneInput?.addEventListener("input", () => {
    const val = (phoneInput.value || "").trim();
    if (val.length > 10 && !val.startsWith("+84")) {
      setRegError("phone", "Số điện thoại chỉ được phép gồm 10 chữ số");
    } else if (val.length === 10 && !/^0[35789][0-9]{8}$/.test(val)) {
      setRegError(
        "phone",
        "Số điện thoại không hợp lệ (bắt đầu bằng 03, 05, 07, 08 hoặc 09)",
      );
    }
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

  form?.addEventListener("submit", async (e) => {
    e.preventDefault();
    ["fullName", "email", "phone", "password", "confirmPassword"].forEach((f) =>
      setRegError(f, ""),
    );
    setRegGeneralError("");

    const fullName = (
      document.getElementById("reg-fullName")?.value || ""
    ).trim();
    const email = (document.getElementById("reg-email")?.value || "").trim();
    const phone = (document.getElementById("reg-phone")?.value || "").trim();
    const password = document.getElementById("reg-password")?.value || "";
    const confirmPassword =
      document.getElementById("reg-confirmPassword")?.value || "";

    let hasError = false;
    if (!fullName) {
      setRegError("fullName", "Vui lòng nhập họ và tên");
      hasError = true;
    } else if (!/^[\p{L}\s]+$/u.test(fullName)) {
      setRegError("fullName", "Họ và tên không được chứa số hoặc ký tự đặc biệt");
      hasError = true;
    }
    if (!email) {
      setRegError("email", "Vui lòng nhập email");
      hasError = true;
    } else if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email)) {
      setRegError("email", "Email không đúng định dạng");
      hasError = true;
    }
    const phoneRegex = /^(0[35789][0-9]{8}|\+84[35789][0-9]{8})$/;
    if (!phone) {
      setRegError("phone", "Vui lòng nhập số điện thoại");
      hasError = true;
    } else if (!phoneRegex.test(phone)) {
      setRegError(
        "phone",
        "Số điện thoại phải gồm đúng 10 số, bắt đầu bằng 03, 05, 07, 08 hoặc 09 (không chứa khoảng trắng, dấu gạch ngang)",
      );
      hasError = true;
    }
    const pwdRegex = /^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[^A-Za-z0-9]).{8,}$/;
    if (!password) {
      setRegError("password", "Vui lòng nhập mật khẩu");
      hasError = true;
    } else if (!pwdRegex.test(password)) {
      setRegError("password", "Mật khẩu cần ít nhất 8 ký tự, gồm chữ hoa, chữ thường, số và ký tự đặc biệt");
      hasError = true;
    }
    if (confirmPassword !== password) {
      setRegError("confirmPassword", "Mật khẩu xác nhận không khớp");
      hasError = true;
    }
    if (hasError) return;

    submitBtn.disabled = true;
    submitBtn.textContent = "Đang đăng ký...";

    try {
      await apiClient.post("/auth/register", {
        fullName,
        email,
        phone,
        password,
      });
      showToast("Đăng ký thành công! Vui lòng đăng nhập.", "success");
      setTimeout(() => {
        window.location.href = "./login.html";
      }, 600);
    } catch (err) {
      const msg = err?.data?.message || err?.message || "";
      if (!err?.status) {
        setRegGeneralError("Không thể kết nối máy chủ Backend.");
      } else if (msg.toLowerCase().includes("email")) {
        setRegError("email", msg);
      } else if (
        msg.toLowerCase().includes("phone") ||
        msg.toLowerCase().includes("điện thoại")
      ) {
        setRegError("phone", msg);
      } else {
        setRegGeneralError(msg || "Đăng ký thất bại");
      }
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = "Đăng ký tài khoản";
    }
  });
}

renderRegisterPage();
