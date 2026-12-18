export function renderFooter(target) {
  const html = `
    <footer style="background:#0f172a;color:#cbd5e1;margin-top:48px;border-top:1px solid #1e293b;">
      <div style="max-width:1280px;margin:0 auto;padding:40px 20px 28px;display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:28px;">
        <div>
          <div style="font-weight:800;font-size:17px;color:#ffffff;margin-bottom:10px;">
            ĐIỆN MÁY <span style="color:#ef4444;">PHA HẰNG</span>
          </div>
          <p style="font-size:13px;line-height:1.6;color:#94a3b8;margin:0 0 12px;">
            Hệ thống bán lẻ thiết bị điện tử, điện lạnh và gia dụng chính hãng. Giao lắp nhanh trong ngày, tra cứu bảo hành điện tử minh bạch theo số Seri.
          </p>
          <div style="font-size:13px;color:#e2e8f0;font-weight:600;">
            Địa chỉ: Gia Lâm, Hà Nội
          </div>
        </div>

        <div>
          <div style="font-size:13.5px;font-weight:700;color:#ffffff;margin-bottom:12px;">Danh mục sản phẩm</div>
          <ul style="list-style:none;padding:0;margin:0;display:flex;flex-direction:column;gap:8px;font-size:13px;">
            <li><a href="/index.html?category=TIVI" style="color:#94a3b8;text-decoration:none;">Ti vi Smart 4K</a></li>
            <li><a href="/index.html?category=DIEU_HOA" style="color:#94a3b8;text-decoration:none;">Điều hòa Inverter</a></li>
            <li><a href="/index.html?category=TU_LANH" style="color:#94a3b8;text-decoration:none;">Tủ lạnh</a></li>
            <li><a href="/index.html?category=QUAT_DIEN" style="color:#94a3b8;text-decoration:none;">Quạt điện</a></li>
            <li><a href="/index.html?category=NOI_COM" style="color:#94a3b8;text-decoration:none;">Nồi cơm điện</a></li>
          </ul>
        </div>

        <div>
          <div style="font-size:13.5px;font-weight:700;color:#ffffff;margin-bottom:12px;">Hỗ trợ khách hàng</div>
          <ul style="list-style:none;padding:0;margin:0;display:flex;flex-direction:column;gap:8px;font-size:13px;">
            <li><a href="/customer/warranty.html" style="color:#94a3b8;text-decoration:none;">Tra cứu bảo hành điện tử</a></li>
            <li><a href="/customer/my-orders.html" style="color:#94a3b8;text-decoration:none;">Theo dõi đơn hàng</a></li>
            <li><a href="/customer/cart.html" style="color:#94a3b8;text-decoration:none;">Giỏ hàng & Thanh toán</a></li>
          </ul>
        </div>
      </div>
      <div style="border-top:1px solid #1e293b;padding:16px 20px;text-align:center;font-size:12px;color:#64748b;">
        © 2026 Điện Máy Pha Hằng. Bảo lưu mọi quyền.
      </div>
    </footer>
  `;

  let container =
    (typeof target === 'string' ? document.querySelector(target) : target) ||
    document.getElementById('app-footer') ||
    document.getElementById('footer');

  if (!container) {
    container = document.createElement('div');
    container.id = 'app-footer';
    document.body.appendChild(container);
  }
  container.innerHTML = html;
}

export default renderFooter;
export const mountFooter = renderFooter;
