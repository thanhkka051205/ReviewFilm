import { apiClient, tokenManager } from '../services/apiClient.js';
import { mockService } from '../services/mockService.js';

const CART_KEY = 'ph_cart_items';
const subscribers = new Set();
let isLoaded = false;

function itemKey(item) {
  return String(item.variantId ?? item.id ?? item.cartItemId ?? item.productId);
}

function normalizeItem(product, quantity) {
  const variantId =
    product.variantId ??
    product.variant?.variantId ??
    product.variant?.id ??
    null;
  const productId = product.productId ?? product.product?.productId ?? product.id ?? variantId;
  const name = product.productName ?? product.name ?? product.product?.name ?? 'Sản phẩm';
  const image = product.thumbnail ?? product.imageUrl ?? product.image ?? '';
  const price = Number(
    product.price ??
      product.salePrice ??
      product.listPrice ??
      product.variant?.price ??
      0,
  );

  return {
    ...product,
    id: product.cartItemId ?? product.id ?? variantId ?? productId,
    variantId,
    productId,
    productName: name,
    name,
    thumbnail: image,
    image,
    price,
    quantity: Number(quantity ?? product.quantity) || 1,
  };
}

function notify(items) {
  subscribers.forEach((subscriber) => subscriber(items));
}

export const cartStore = {
  getItems() {
    try {
      const raw = localStorage.getItem(CART_KEY);
      const parsed = raw ? JSON.parse(raw) : [];
      return Array.isArray(parsed) ? parsed : [];
    } catch (_) {
      return [];
    }
  },
  saveItems(items) {
    localStorage.setItem(CART_KEY, JSON.stringify(items));
    notify(items);
  },
  async ensureLoaded(force = false) {
    if (!force && isLoaded) return this.getItems();
    if (tokenManager.get('client')) {
      const response = await apiClient.getCart();
      const items = Array.isArray(response?.items)
        ? response.items
        : Array.isArray(response)
          ? response
          : [];
      this.saveItems(items);
    }
    isLoaded = true;
    return this.getItems();
  },
  count() {
    return this.getItems().reduce(
      (total, item) => total + (Number(item.quantity) || 0),
      0,
    );
  },
  totalAmount() {
    return this.getItems().reduce(
      (total, item) =>
        total +
        (Number(item.price ?? item.unitPrice) || 0) *
          (Number(item.quantity) || 0),
      0,
    );
  },
  async addItem(productOrVariantId, quantity = 1) {
    if (typeof productOrVariantId !== 'object' || productOrVariantId === null) {
      const variantId = Number(productOrVariantId);
      if (tokenManager.get('client')) {
        await apiClient.addToCart(variantId, quantity);
        return this.ensureLoaded(true);
      }

      const items = await mockService.addToCart(variantId, Number(quantity) || 1);
      this.saveItems(items.map((item) => normalizeItem(item, item.quantity)));
      isLoaded = true;
      return this.getItems();
    }

    const product = normalizeItem(productOrVariantId, quantity);
    if (tokenManager.get('client')) {
      const variantId = Number(product.variantId);
      if (!Number.isInteger(variantId) || variantId <= 0) {
        throw new Error('Không tìm thấy biến thể hợp lệ để thêm vào giỏ hàng.');
      }
      await apiClient.addToCart(variantId, product.quantity);
      return this.ensureLoaded(true);
    }

    const items = this.getItems();
    const idx = items.findIndex((item) => itemKey(item) === itemKey(product));
    if (idx >= 0) {
      items[idx].quantity =
        (Number(items[idx].quantity) || 1) + (Number(product.quantity) || 1);
    } else {
      items.push(product);
    }
    this.saveItems(items);
    isLoaded = true;
    return items;
  },
  async updateQuantity(id, quantity) {
    const items = this.getItems();
    const item = items.find((entry) => itemKey(entry) === String(id));
    if (!item) throw new Error('Không tìm thấy sản phẩm trong giỏ hàng.');

    if (tokenManager.get('client') && item.cartItemId) {
      await apiClient.updateCartItem(item.cartItemId, quantity);
      return this.ensureLoaded(true);
    }
    if (Number(quantity) <= 0) return this.removeItem(id);
    if (Number(item.variantId) !== Number(item.productId)) {
      const updatedItems = await mockService.updateCartQuantity(
        item.variantId,
        Number(quantity),
      );
      this.saveItems(
        updatedItems.map((entry) => normalizeItem(entry, entry.quantity)),
      );
      return this.getItems();
    }
    item.quantity = Number(quantity);
    this.saveItems(items);
    return items;
  },
  async removeItem(id) {
    const items = this.getItems();
    const item = items.find((entry) => itemKey(entry) === String(id));
    if (!item) throw new Error('Không tìm thấy sản phẩm trong giỏ hàng.');

    if (tokenManager.get('client') && item.cartItemId) {
      await apiClient.removeCartItem(item.cartItemId);
      return this.ensureLoaded(true);
    }
    if (Number(item.variantId) !== Number(item.productId)) {
      const updatedItems = await mockService.removeFromCart(item.variantId);
      this.saveItems(
        updatedItems.map((entry) => normalizeItem(entry, entry.quantity)),
      );
      return this.getItems();
    }
    const nextItems = items.filter((entry) => itemKey(entry) !== String(id));
    this.saveItems(nextItems);
    return nextItems;
  },
  async clear() {
    if (tokenManager.get('client')) {
      await apiClient.clearCart();
    } else {
      await mockService.clearCart();
    }
    this.saveItems([]);
    isLoaded = true;
    return [];
  },
  reset() {
    isLoaded = false;
    this.saveItems([]);
  },
  subscribe(fn) {
    subscribers.add(fn);
    return () => subscribers.delete(fn);
  },
};

export default cartStore;
