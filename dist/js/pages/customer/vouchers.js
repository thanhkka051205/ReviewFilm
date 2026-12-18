import { renderHeader } from '../../components/shared/header.js';
import { renderFooter } from '../../components/shared/footer.js';
import { requireCustomer } from '../../guards/roleGuard.js';

if (requireCustomer()) {
  renderHeader();
  renderFooter();

  const content = document.getElementById('voucher-content');
  if (content) {
    content.innerHTML = `
      <section class="mx-auto max-w-3xl rounded-xl border border-slate-200 bg-white p-8 text-center">
        <h1 class="text-2xl font-bold text-slate-900">Ví voucher của tôi</h1>
        <p class="mt-4 text-sm text-slate-600" role="status">
          Backend hiện chưa cung cấp danh sách voucher riêng cho tài khoản. Trang không hiển thị dữ liệu mẫu.
        </p>
        <a href="/customer/profile.html" class="mt-6 inline-flex rounded-lg bg-blue-800 px-5 py-2 text-sm font-bold text-white">
          Quay lại tài khoản của tôi
        </a>
      </section>
    `;
  }
}
