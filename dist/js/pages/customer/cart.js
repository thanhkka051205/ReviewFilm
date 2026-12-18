import { mountHeader } from '../../components/shared/header.js';
import { mountFooter } from '../../components/shared/footer.js';
import { cartStore } from '../../stores/cartStore.js';
import { formatVND } from '../../utils/format.js';
import { esc } from '../../utils/dom.js';
import { confirmDialog } from '../../components/shared/modal.js';
import { toast } from '../../components/shared/toast.js';
import { API_BASE_URL } from '../../services/apiClient.js';

const CHECKOUT_SELECTION_KEY = 'ph_selected_cart_item_ids';
const FALLBACK_IMAGE =
  'https://storage.googleapis.com/teko-gae.appspot.com/media/image/2024/9/6/7c2a0825-271d-44ea-ab30-f8ac235548c5/image.png';

export async function initCartPage() {
  mountHeader();
  mountFooter();

  try {
    await cartStore.ensureLoaded();
    renderCart();
  } catch (error) {
    console.error('Lỗi tải giỏ hàng:', error);
    const container = document.getElementById('cart-page-container');
    if (container) {
      container.innerHTML = `
        <div class="text-center py-16">
          <p class="text-red-600 font-bold">Không thể tải giỏ hàng.</p>
          <p class="text-sm text-slate-500 mt-2">${esc(error.message || 'Vui lòng thử lại sau.')}</p>
          <button onclick="location.reload()" class="mt-4 px-5 py-2 bg-red-600 text-white rounded-xl">
            Thử lại
          </button>
        </div>
      `;
    }
  }

  cartStore.subscribe(renderCart);
}

function getItemSelectionKey(item) {
  return String(item.cartItemId ?? item.variantId ?? item.id ?? item.productId);
}

function getSelectedKeys(items) {
  const validKeys = new Set(items.map(getItemSelectionKey));
  const storedSelection = sessionStorage.getItem(CHECKOUT_SELECTION_KEY);
  if (storedSelection === null) return validKeys;

  try {
    const parsedSelection = JSON.parse(storedSelection);
    if (!Array.isArray(parsedSelection)) throw new Error('Dữ liệu chọn sản phẩm không hợp lệ.');
    const selectedKeys = new Set(parsedSelection.map(String));
    const validSelection = new Set(
      [...selectedKeys].filter((key) => validKeys.has(key)),
    );
    if (validSelection.size !== selectedKeys.size) {
      sessionStorage.setItem(CHECKOUT_SELECTION_KEY, JSON.stringify([...validSelection]));
    }
    return validSelection;
  } catch (error) {
    console.error('Không thể đọc lựa chọn sản phẩm trong giỏ hàng:', error);
    sessionStorage.removeItem(CHECKOUT_SELECTION_KEY);
    return validKeys;
  }
}

function getImageUrl(item) {
  const image = item.image ?? item.thumbnail ?? item.imageUrl ?? item.product?.images?.[0];
  const imageUrl = typeof image === 'string' ? image : image?.url ?? image?.imageUrl ?? '';
  if (!imageUrl) return FALLBACK_IMAGE;
  if (/^https?:\/\//i.test(imageUrl)) return imageUrl;
  if (imageUrl.startsWith('//')) return `https:${imageUrl}`;

  const backendOrigin = new URL(API_BASE_URL, window.location.origin).origin;
  return `${backendOrigin}/${imageUrl.replace(/^\/+/, '')}`;
}

function getUnavailableMessage(item) {
  if (item.isVisible === false) return 'Sản phẩm hiện không kinh doanh';
  const stock = item.stockQty ?? item.variant?.stockQty;
  if (stock != null && Number(stock) < Number(item.quantity)) {
    return `Chỉ còn ${Number(stock)} sản phẩm trong kho`;
  }
  return '';
}

function renderCart() {
  const container = document.getElementById('cart-page-container');
  if (!container) return;

  const items = cartStore.getItems();
  if (items.length === 0) {
    sessionStorage.removeItem(CHECKOUT_SELECTION_KEY);
    container.innerHTML = `
      <div class="text-center py-20 bg-white rounded-2xl border border-slate-200 shadow-xs max-w-2xl mx-auto my-8 p-8">
        <div class="w-16 h-16 mx-auto rounded-2xl bg-red-50 text-[#DC2626] flex items-center justify-center mb-4 border border-red-100">
          <i data-lucide="shopping-bag" class="w-8 h-8 text-[#DC2626]"></i>
        </div>
        <h3 class="text-lg font-bold text-slate-900">Giỏ hàng của bạn đang trống</h3>
        <p class="text-xs text-slate-500 mt-1.5 max-w-sm mx-auto">
          Khám phá các thiết bị điện tử, điện lạnh và đồ gia dụng chính hãng tại Cửa hàng Pha Hằng.
        </p>
        <div class="mt-6">
          <a href="/index.html" class="inline-flex items-center gap-2 px-6 py-2.5 rounded-xl bg-[#DC2626] text-white font-bold text-xs shadow-xs hover:bg-[#B91C1C] transition-colors">
            <i data-lucide="sparkles" class="w-4 h-4"></i>
            <span>Xem Danh Sách Sản Phẩm</span>
          </a>
        </div>
      </div>
    `;
    window.lucide?.createIcons();
    return;
  }

  const selectedKeys = getSelectedKeys(items);
  const selectedItems = items.filter((item) => selectedKeys.has(getItemSelectionKey(item)));
  const selectedSubtotal = selectedItems.reduce(
    (total, item) =>
      total +
      (Number(item.price ?? item.unitPrice) || 0) *
        (Number(item.quantity) || 0),
    0,
  );
  const unavailableSelected = selectedItems.filter(getUnavailableMessage);
  const totalQuantity = items.reduce(
    (total, item) => total + (Number(item.quantity) || 0),
    0,
  );
  const allSelected = selectedKeys.size === items.length;

  container.innerHTML = `
    <div class="space-y-6 pb-16">
      <div class="flex items-center justify-between border-b border-slate-200 pb-4">
        <div>
          <h1 class="text-xl sm:text-2xl font-black text-slate-900 tracking-tight flex items-center gap-2.5">
            <i data-lucide="shopping-bag" class="w-6 h-6 text-[#DC2626]"></i>
            <span>Giỏ Hàng Của Bạn</span>
            <span class="text-xs font-bold text-[#DC2626] bg-red-50 px-2.5 py-0.5 rounded-full border border-red-200">${totalQuantity} sản phẩm</span>
          </h1>
          <p class="text-xs text-slate-500 mt-1">Chọn sản phẩm muốn thanh toán; các sản phẩm chưa chọn vẫn được giữ trong giỏ.</p>
        </div>
        <a href="/index.html" class="inline-flex items-center gap-1.5 text-xs font-bold text-slate-600 hover:text-[#DC2626] transition-colors">
          <i data-lucide="arrow-left" class="w-4 h-4"></i>
          <span class="hidden sm:inline">Tiếp tục chọn mua</span>
        </a>
      </div>

      <div class="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        <div class="lg:col-span-8 space-y-4">
          <div class="bg-white rounded-2xl border border-slate-200 shadow-xs overflow-x-auto">
            <table class="w-full text-left text-xs">
              <thead class="bg-slate-50 text-slate-600">
                <tr>
                  <th class="p-3 border-b border-slate-200">
                    <input type="checkbox" id="cart-select-all" aria-label="Chọn tất cả sản phẩm" ${allSelected ? 'checked' : ''}>
                  </th>
                  <th class="p-3 border-b border-slate-200">Sản phẩm</th>
                  <th class="p-3 border-b border-slate-200">Đơn giá</th>
                  <th class="p-3 border-b border-slate-200">Số lượng</th>
                  <th class="p-3 border-b border-slate-200">Thành tiền</th>
                  <th class="p-3 border-b border-slate-200">Thao tác</th>
                </tr>
              </thead>
              <tbody>
                ${items.map((item) => {
                  const key = getItemSelectionKey(item);
                  const itemId = item.variantId ?? item.id ?? item.cartItemId;
                  const name = item.productName ?? item.name ?? item.product?.name ?? 'Thiết bị điện máy';
                  const price = Number(item.price ?? item.unitPrice ?? item.variant?.price) || 0;
                  const quantity = Number(item.quantity) || 1;
                  const stock = item.stockQty ?? item.variant?.stockQty;
                  const unavailableMessage = getUnavailableMessage(item);
                  const spec = [
                    item.variantSpec ?? item.variant?.spec ?? item.variant?.storage,
                    item.variantColor ?? item.variant?.color,
                  ].filter(Boolean).join(' • ');

                  return `
                    <tr class="border-b border-slate-100">
                      <td class="p-3 align-middle">
                        <input type="checkbox" class="cart-item-select" data-cart-key="${esc(key)}" aria-label="Chọn ${esc(name)}" ${selectedKeys.has(key) ? 'checked' : ''}>
                      </td>
                      <td class="p-3">
                        <div class="flex items-center gap-3 min-w-0">
                          <img src="${esc(getImageUrl(item))}" alt="${esc(name)}" class="w-16 h-16 rounded-lg object-contain border border-slate-200 bg-white p-1" onerror="this.src='${FALLBACK_IMAGE}'">
                          <div>
                            <a href="/customer/product-detail.html?id=${encodeURIComponent(item.productId ?? item.product?.id ?? '')}" class="font-bold text-slate-900 hover:text-[#DC2626]">${esc(name)}</a>
                            ${spec ? `<p class="text-slate-500 mt-1">${esc(spec)}</p>` : ''}
                            ${unavailableMessage ? `<p class="text-red-600 mt-1">${esc(unavailableMessage)}</p>` : ''}
                          </div>
                        </div>
                      </td>
                      <td class="p-3 whitespace-nowrap font-mono">${formatVND(price)}</td>
                      <td class="p-3">
                        <div class="flex items-center border border-slate-200 rounded-lg overflow-hidden w-max">
                          <button type="button" class="btn-cart-dec w-8 h-8 hover:bg-slate-100" data-cart-id="${esc(itemId)}" data-qty="${quantity}" aria-label="Giảm số lượng">-</button>
                          <span class="w-9 text-center font-mono">${quantity}</span>
                          <button type="button" class="btn-cart-inc w-8 h-8 hover:bg-slate-100" data-cart-id="${esc(itemId)}" data-qty="${quantity}" data-max="${stock == null ? '' : Number(stock)}" aria-label="Tăng số lượng">+</button>
                        </div>
                      </td>
                      <td class="p-3 whitespace-nowrap font-mono font-bold">${formatVND(price * quantity)}</td>
                      <td class="p-3">
                        <button type="button" class="btn-cart-del p-2 text-slate-500 hover:text-[#DC2626]" data-cart-id="${esc(itemId)}" data-name="${esc(name)}" title="Xóa sản phẩm" aria-label="Xóa ${esc(name)}">
                          <i data-lucide="trash-2" class="w-4 h-4"></i>
                        </button>
                      </td>
                    </tr>
                  `;
                }).join('')}
              </tbody>
            </table>
          </div>

          <div class="flex justify-between items-center text-xs px-2">
            <button type="button" id="btn-clear-cart" class="text-slate-500 hover:text-[#DC2626] font-semibold flex items-center gap-1">
              <i data-lucide="trash-2" class="w-3.5 h-3.5"></i>
              <span>Xóa toàn bộ giỏ hàng</span>
            </button>
            <span class="text-slate-400">Giao hàng và lắp đặt miễn phí tại Gia Lâm</span>
          </div>
        </div>

        <div class="lg:col-span-4 bg-white rounded-2xl border border-slate-200 p-5 sm:p-6 shadow-xs space-y-5 sticky top-24">
          <h3 class="text-sm font-bold text-slate-900 uppercase tracking-wider pb-3 border-b border-slate-100 flex items-center justify-between">
            <span>Tóm Tắt Đơn Hàng</span>
            <i data-lucide="receipt" class="w-4 h-4 text-slate-400"></i>
          </h3>
          <div class="space-y-3 text-xs">
            <div class="flex justify-between text-slate-600">
              <span>Sản phẩm đã chọn:</span>
              <span class="font-bold text-slate-900">${selectedItems.length}</span>
            </div>
            <div class="flex justify-between text-slate-600">
              <span>Tạm tính:</span>
              <span class="font-bold font-mono text-slate-900">${formatVND(selectedSubtotal)}</span>
            </div>
            <div class="flex justify-between text-slate-600">
              <span>Phí vận chuyển & lắp đặt:</span>
              <span class="font-bold text-emerald-600">Miễn phí 100%</span>
            </div>
            <div class="pt-3 border-t border-slate-100 flex justify-between items-baseline">
              <span class="text-xs sm:text-sm font-bold text-slate-900">Tổng thanh toán:</span>
              <span class="text-xl sm:text-2xl font-black font-mono text-[#DC2626]">${formatVND(selectedSubtotal)}</span>
            </div>
          </div>
          ${unavailableSelected.length ? `
            <p class="text-xs text-red-600" role="alert">Có sản phẩm đã chọn không đủ điều kiện đặt hàng. Vui lòng bỏ chọn hoặc điều chỉnh số lượng.</p>
          ` : ''}
          <button
            type="button"
            id="btn-cart-checkout"
            class="w-full py-3.5 bg-[#DC2626] hover:bg-[#B91C1C] text-white font-black text-sm rounded-2xl shadow-btn-brand flex items-center justify-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed"
            ${selectedItems.length === 0 || unavailableSelected.length > 0 ? 'disabled' : ''}
          >
            <span>TIẾN HÀNH ĐẶT HÀNG</span>
            <i data-lucide="arrow-right" class="w-4 h-4"></i>
          </button>
          <div class="pt-3 border-t border-slate-100 space-y-2 text-[11px] text-slate-500 font-medium">
            <div class="flex items-center gap-2">
              <i data-lucide="shield-check" class="w-4 h-4 text-emerald-600 shrink-0"></i>
              <span>Kiểm tra hàng và chạy thử trước khi thanh toán</span>
            </div>
            <div class="flex items-center gap-2">
              <i data-lucide="rotate-ccw" class="w-4 h-4 text-[#DC2626] shrink-0"></i>
              <span>Lỗi 1 đổi 1 trong 30 ngày tận nhà nếu có lỗi NSX</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  `;

  bindCartEvents(items);
  window.lucide?.createIcons();
}

function bindCartEvents(items) {
  document.querySelectorAll('.cart-item-select').forEach((checkbox) => {
    checkbox.onchange = () => {
      const selectedKeys = getSelectedKeys(items);
      if (checkbox.checked) selectedKeys.add(checkbox.dataset.cartKey);
      else selectedKeys.delete(checkbox.dataset.cartKey);
      sessionStorage.setItem(CHECKOUT_SELECTION_KEY, JSON.stringify([...selectedKeys]));
      renderCart();
    };
  });

  document.getElementById('cart-select-all')?.addEventListener('change', (event) => {
    const selectedKeys = event.target.checked ? items.map(getItemSelectionKey) : [];
    sessionStorage.setItem(CHECKOUT_SELECTION_KEY, JSON.stringify(selectedKeys));
    renderCart();
  });

  document.querySelectorAll('.btn-cart-inc').forEach((button) => {
    button.onclick = async () => {
      const id = button.dataset.cartId;
      const quantity = Number(button.dataset.qty);
      const max = Number(button.dataset.max);
      if (Number.isFinite(max) && max > 0 && quantity >= max) {
        toast.warning(`Kho chỉ còn sẵn ${max} sản phẩm!`);
        return;
      }
      try {
        await cartStore.updateQuantity(id, quantity + 1);
      } catch (error) {
        toast.error(error.message || 'Không thể cập nhật số lượng');
      }
    };
  });

  document.querySelectorAll('.btn-cart-dec').forEach((button) => {
    button.onclick = async () => {
      const id = button.dataset.cartId;
      const quantity = Number(button.dataset.qty);
      if (quantity <= 1) {
        const confirmed = await confirmDialog({
          title: 'Xóa khỏi giỏ hàng',
          message: 'Bạn có chắc chắn muốn bỏ sản phẩm này ra khỏi giỏ hàng?',
          confirmText: 'Xác nhận xóa',
          cancelText: 'Giữ lại',
          danger: true,
        });
        if (!confirmed) return;
        try {
          await cartStore.removeItem(id);
          toast.info('Đã xóa sản phẩm khỏi giỏ hàng');
        } catch (error) {
          toast.error(error.message || 'Không thể xóa sản phẩm');
        }
        return;
      }

      try {
        await cartStore.updateQuantity(id, quantity - 1);
      } catch (error) {
        toast.error(error.message || 'Không thể cập nhật số lượng');
      }
    };
  });

  document.querySelectorAll('.btn-cart-del').forEach((button) => {
    button.onclick = async () => {
      const confirmed = await confirmDialog({
        title: 'Xác nhận xóa sản phẩm',
        message: `Bạn có muốn bỏ sản phẩm "${button.dataset.name}" khỏi giỏ hàng?`,
        confirmText: 'Xóa',
        cancelText: 'Hủy',
        danger: true,
      });
      if (!confirmed) return;
      try {
        await cartStore.removeItem(button.dataset.cartId);
        toast.info('Đã xóa sản phẩm');
      } catch (error) {
        toast.error(error.message || 'Không thể xóa sản phẩm');
      }
    };
  });

  document.getElementById('btn-clear-cart')?.addEventListener('click', async () => {
    const confirmed = await confirmDialog({
      title: 'Xóa toàn bộ giỏ hàng',
      message: 'Bạn có chắc chắn muốn dọn sạch tất cả sản phẩm trong giỏ hàng không?',
      confirmText: 'Làm rỗng giỏ',
      cancelText: 'Giữ lại',
      danger: true,
    });
    if (!confirmed) return;
    try {
      await cartStore.clear();
      sessionStorage.removeItem(CHECKOUT_SELECTION_KEY);
      toast.info('Đã xóa toàn bộ sản phẩm');
    } catch (error) {
      toast.error(error.message || 'Không thể xóa giỏ hàng');
    }
  });

  document.getElementById('btn-cart-checkout')?.addEventListener('click', () => {
    const selectedKeys = getSelectedKeys(items);
    if (selectedKeys.size === 0) {
      toast.warning('Vui lòng chọn ít nhất một sản phẩm để thanh toán.');
      return;
    }
    sessionStorage.setItem(CHECKOUT_SELECTION_KEY, JSON.stringify([...selectedKeys]));
    window.location.href = '/customer/checkout.html';
  });
}

initCartPage();
