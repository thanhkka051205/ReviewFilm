/**
- API Client kết nối Backend Spring Boot PhaHang
- Repo tham chiếu: https://github.com/thanhkka051205/PhaHang
 */
import { API_CONFIG } from "../config/apiConfig.js";
import { toUser, unwrapRestResponse } from "./adapters.js";

const TOKEN_KEYS = {
  client: "phahang_jwt_token",
  admin: "phahang_jwt_token_admin",
};

function getTokenKey(scope = "client") {
  return TOKEN_KEYS[scope] || TOKEN_KEYS.client;
}

export const tokenManager = {
  get: (scope = "client") => {
    try {
      return localStorage.getItem(getTokenKey(scope));
    } catch {
      return null;
    }
  },
  set: (token, scope = "client") => {
    try {
      localStorage.setItem(getTokenKey(scope), token);
    } catch {}
  },
  clear: (scope = "client") => {
    try {
      localStorage.removeItem(getTokenKey(scope));
    } catch {}
  },
};

async function request(
  endpoint,
  { method = "GET", body = null, requireAuth = true, scope = "client" } = {},
) {
  const isFormData = body instanceof FormData;

  const headers = {
    "ngrok-skip-browser-warning": "true",
  };

  if (!isFormData) {
    headers["Content-Type"] = "application/json";
  }

  const token = tokenManager.get(scope);
  if (requireAuth && token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  let url = `${API_CONFIG.BASE_URL}${endpoint}`;
  if (endpoint.startsWith("/order/payments")) {
    const rootBase = (API_CONFIG.BASE_URL || "").replace(/\/api\/?$/, "");
    url = `${rootBase}${endpoint}`;
  }
  const controller = new AbortController();
  const timeoutMs = Number(API_CONFIG.TIMEOUT_MS) || 15000;
  const timeoutId = setTimeout(() => controller.abort(), timeoutMs);

  const options = {
    method,
    headers,
    signal: controller.signal,
  };

  if (body) {
    options.body = isFormData ? body : JSON.stringify(body);
  }

  let response;
  try {
    response = await fetch(url, options);
  } catch (error) {
    error.isNetworkError = true;
    throw error;
  } finally {
    clearTimeout(timeoutId);
  }

  if (response.status === 401) {
    tokenManager.clear(scope);
    if (requireAuth) {
      const err = new Error(
        "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.",
      );
      err.status = 401;
      throw err;
    }
  }

  if (response.status === 403) {
    const err = new Error("Bạn không có quyền thực hiện thao tác này.");
    err.status = 403;
    throw err;
  }

  if (response.status === 204) {
    return null;
  }

  if (!response.ok) {
    const errText = await response.text().catch(() => "");
    let errMessage = errText;
    if (errText) {
      try {
        const parsed = JSON.parse(errText);
        errMessage = parsed.message || parsed.error || errText;
      } catch {}
    }
    const err = new Error(
      errMessage ||
        `Yêu cầu máy chủ thất bại với mã trạng thái ${response.status}`,
    );
    err.status = response.status;
    throw err;
  }

  const text = await response.text();
  if (!text) return null;
  const json = JSON.parse(text);
  return unwrapRestResponse(json);
}

export const apiClient = {
  // AuthController (/api/auth)
  async login(username, password, scope = "client") {
    const res = await request("/auth/login", {
      method: "POST",
      body: { username, password },
      requireAuth: false,
      scope,
    });

    // Hỗ trợ cả hai tên trường Token từ Backend
    const accessToken = res?.accessToken || res?.token;

    if (accessToken) {
      tokenManager.set(accessToken, scope);
    }

    return {
      accessToken,
      user: toUser(res?.user),
    };
  },

  async register({ fullName, email, password, phone }) {
    const res = await request("/auth/register", {
      method: "POST",
      body: { fullName, email, password, phone },
      requireAuth: false,
    });
    return toUser(res);
  },

  logout(scope = "client") {
    tokenManager.clear(scope);
  },

  // CategoryController (/api/categories)
  async getCategories() {
    return await request("/categories", { requireAuth: false });
  },

  async getCategoryById(id) {
    return await request(`/categories/${id}`, { requireAuth: false });
  },

  async getCategoryProducts(id) {
    return await request(`/categories/${id}/products`, { requireAuth: false });
  },

  async createCategory(categoryData) {
    return await request("/categories", {
      method: "POST",
      body: categoryData,
      scope: "admin",
    });
  },

  async updateCategory(id, categoryData) {
    return await request(`/categories/${id}`, {
      method: "PUT",
      body: categoryData,
      scope: "admin",
    });
  },

  async deleteCategory(id) {
    return await request(`/categories/${id}`, {
      method: "DELETE",
      scope: "admin",
    });
  },

  // ProductController (/api/products)
  async getProducts({
    current = 1,
    pageSize = 12,
    categoryId,
    brand,
    spec,
    color,
    minPrice,
    maxPrice,
    keyword,
    sort,
  } = {}) {
    const params = new URLSearchParams();

    params.set("current", current);
    params.set("pageSize", pageSize);

    if (categoryId !== undefined && categoryId !== null && categoryId !== "") {
      params.set("categoryId", categoryId);
    }

    if (brand) params.set("brand", brand);

    if (spec) params.set("spec", spec);
  if (color) params.set("color", color);

    if (minPrice !== undefined && minPrice !== null) {
      params.set("minPrice", minPrice);
    }

    if (maxPrice !== undefined && maxPrice !== null) {
      params.set("maxPrice", maxPrice);
    }

    if (keyword) params.set("keyword", keyword);
    if (sort) params.set("sort", sort);

    return await request(`/products?${params.toString()}`, {
      requireAuth: false,
    });
  },

  async getProductById(id) {
    return await request(`/products/${id}`, { requireAuth: false });
  },

  async searchProducts(keyword) {
    return await request(
      `/products/search?keyword=${encodeURIComponent(keyword)}`,
      { requireAuth: false },
    );
  },

  async filterProducts({ brand, categoryId, spec, color, minPrice, maxPrice } = {}) {
    const params = new URLSearchParams();
    if (brand) params.set("brand", brand);
    if (categoryId) params.set("categoryId", categoryId);
    if (spec) params.set("spec", spec);
    if (color) params.set("color", color);
    if (minPrice !== undefined && minPrice !== null)
      params.set("minPrice", minPrice);
    if (maxPrice !== undefined && maxPrice !== null)
      params.set("maxPrice", maxPrice);
    return await request(`/products/filter?${params.toString()}`, {
      requireAuth: false,
    });
  },

  // AdminProductController (/api/admin/products)
  async createProduct(productData) {
    return await request("/admin/products", {
      method: "POST",
      body: productData,
      scope: "admin",
    });
  },

  async updateProduct(id, productData) {
    return await request(`/admin/products/${id}`, {
      method: "PUT",
      body: productData,
      scope: "admin",
    });
  },

  async deleteProduct(id) {
    return await request(`/admin/products/${id}`, {
      method: "DELETE",
      scope: "admin",
    });
  },

  async getAdminProducts() {
    return await request("/admin/products", {
      scope: "admin",
    });
  },

  async hideProduct(id) {
    return await request(`/admin/products/${id}/hide`, {
      method: "PUT",
      scope: "admin",
    });
  },

  async showProduct(id) {
    return await request(`/admin/products/${id}/show`, {
      method: "PUT",
      scope: "admin",
    });
  },

  // AdminProductController (/api/admin/product-variants)
  async createProductVariant(variantData) {
    return await request("/admin/product-variants", {
      method: "POST",
      body: variantData,
      scope: "admin",
    });
  },

  async updateProductVariant(id, variantData) {
    return await request(`/admin/product-variants/${id}`, {
      method: "PUT",
      body: variantData,
      scope: "admin",
    });
  },

  async deleteProductVariant(id) {
    return await request(`/admin/product-variants/${id}`, {
      method: "DELETE",
      scope: "admin",
    });
  },

  // AdminProductController (/api/admin/product-images)
  async uploadProductImages(productId, files) {
    const formData = new FormData();

    formData.append("productId", productId);

    files.forEach((file) => {
      formData.append("files", file);
    });

    return await request("/admin/product-images/upload-multiple", {
      method: "POST",
      body: formData,
      scope: "admin",
    });
  },

  async getProductImages(productId) {
    return await request(
      `/product-images/product/${productId}`,
      {
        scope: "admin",
      }
    );
  },

  async updateProductImage(imageId, { file, productId, sortOrder } = {}) {
    const formData = new FormData();

    if (file) {
      formData.append("file", file);
    }

    if (productId != null) {
      formData.append("productId", productId);
    }

    if (sortOrder != null) {
      formData.append("sortOrder", sortOrder);
    }

    return await request(
      `/admin/product-images/${imageId}`,
      {
        method: "PUT",
        body: formData,
        scope: "admin",
      }
    );
  },

  async deleteProductImage(imageId) {
    return await request(
      `/admin/product-images/${imageId}`,
      {
        method: "DELETE",
        scope: "admin",
      }
    );
  },

  // UserController (/api/users)
  async getUsers({ current = 1, pageSize = 10 } = {}) {
    return await request(`/users?current=${current}&pageSize=${pageSize}`, {
      scope: "admin",
    });
  },

  async getUserById(userId) {
    return await request(`/users/${userId}`, { scope: "admin" });
  },

  async createUser(userData) {
    return await request("/users", {
      method: "POST",
      body: userData,
      requireAuth: true,
      scope: "admin",
    });
  },

  async updateUser(userId, userData) {
    return await request(`/users/${userId}`, {
      method: "PUT",
      body: userData,
      scope: "admin",
    });
  },

  async updateUserRole(userId, role) {
    const res = await request(`/users/${userId}/role`, {
      method: "PATCH",
      body: {
        role: String(role || "")
          .trim()
          .toUpperCase(),
      },
      scope: "admin",
    });
    return toUser(res);
  },

  async deleteUser(userId) {
    return await request(`/users/${userId}`, {
      method: "DELETE",
      scope: "admin",
    });
  },

  // Authenticated account endpoints (/api/account)
  async getMyProfile() {
    return await request("/account/profile", { scope: "client" });
  },

  async updateMyProfile(profileData) {
    return await request("/account/profile", {
      method: "PUT",
      body: profileData,
      scope: "client",
    });
  },

  async changeMyPassword(passwordData) {
    return await request("/account/password", {
      method: "PUT",
      body: passwordData,
      scope: "client",
    });
  },

  async getMyAddresses() {
    return await request("/account/addresses", { scope: "client" });
  },

  async createMyAddress(addressData) {
    return await request("/account/addresses", {
      method: "POST",
      body: addressData,
      scope: "client",
    });
  },

  async updateMyAddress(addressId, addressData) {
    return await request(`/account/addresses/${addressId}`, {
      method: "PUT",
      body: addressData,
      scope: "client",
    });
  },

  async setMyDefaultAddress(addressId) {
    return await request(`/account/addresses/${addressId}/default`, {
      method: "PUT",
      scope: "client",
    });
  },

  async deleteMyAddress(addressId) {
    return await request(`/account/addresses/${addressId}`, {
      method: "DELETE",
      scope: "client",
    });
  },

  // AddressController (/api/addresses)
  async getAddresses() {
    return await request("/addresses", { scope: "client" });
  },

  async getAddressById(id) {
    return await request(`/addresses/${id}`);
  },

  async getAddressesByUserId(userId) {
    return await request(`/addresses/user/${userId}`);
  },

  async createAddress(addressData) {
    return await request("/addresses", {
      method: "POST",
      body: addressData,
    });
  },

  async updateAddress(id, addressData) {
    return await request(`/addresses/${id}`, {
      method: "PUT",
      body: addressData,
    });
  },

  async deleteAddress(id) {
    return await request(`/addresses/${id}`, {
      method: "DELETE",
    });
  },

  // CartItemController (/api/cart)
  async getCart() {
    return await request("/cart", { scope: "client" });
  },

  async addToCart(variantId, quantity = 1) {
    return await request("/cart", {
      method: "POST",
      body: {
        variantId: Number(variantId),
        quantity: Number(quantity),
      },
    });
  },

  async updateCartItem(cartItemId, quantity) {
    return await request(`/cart/${cartItemId}`, {
      method: "PUT",
      body: {
        quantity: Number(quantity),
      },
    });
  },

  async removeCartItem(cartItemId) {
    return await request(`/cart/${cartItemId}`, {
      method: "DELETE",
    });
  },

  async clearCart() {
    return await request("/cart", {
      method: "DELETE",
    });
  },

  // OrderController (/api/orders)
  async createOrder(orderData) {
    return await request("/orders", {
      method: "POST",
      body: {
        receiverName: orderData.receiverName,
        receiverPhone: orderData.receiverPhone,
        shipAddress: orderData.shipAddress,
        paymentMethod: orderData.paymentMethod || "COD",
        ...(Array.isArray(orderData.cartItemIds)
          ? { cartItemIds: orderData.cartItemIds }
          : {}),
        ...(orderData.couponCode ? { couponCode: orderData.couponCode } : {}),
        ...(orderData.savedAddressId
          ? { savedAddressId: Number(orderData.savedAddressId) }
          : {}),
        ...(orderData.saveAddressForLater !== undefined
          ? { saveAddressForLater: Boolean(orderData.saveAddressForLater) }
          : {}),
      },
    });
  },

  async getMyVouchers(subtotal) {
    const params = new URLSearchParams();
    if (subtotal !== undefined && subtotal !== null) {
      params.set("subtotal", String(Math.max(0, Number(subtotal) || 0)));
    }
    const query = params.toString();
    return await request(`/vouchers/wallet${query ? `?${query}` : ""}`, {
      requireAuth: true,
      scope: "client",
    });
  },

  async getHuntableVouchers() {
    return await request("/vouchers/hunt", {
      requireAuth: true,
      scope: "client",
    });
  },

  async claimMyVoucher(code) {
    const normalizedCode = String(code || "").trim().toUpperCase();
    if (!normalizedCode) throw new Error("Vui lòng nhập mã voucher.");
    return await request("/vouchers/claim", {
      method: "POST",
      body: { code: normalizedCode },
      requireAuth: true,
      scope: "client",
    });
  },

  // Lấy danh sách đơn hàng của khách hàng hiện tại
  async getMyOrders() {
    return await request("/orders/my-orders", {
      method: "GET",
      requireAuth: true,
      scope: "client",
    });
  },

  // Hủy đơn hàng của khách hàng đang đăng nhập
  async cancelOrder(orderId) {
    if (!orderId) {
      throw new Error("Thiếu mã đơn hàng.");
    }

    return await request(`/orders/${Number(orderId)}/cancel`, {
      method: "PUT",
      requireAuth: true,
      scope: "client",
    });
  },

  // Lấy chi tiết đơn hàng của khách hàng
  async getOrderById(orderId) {
    if (!orderId) {
      throw new Error("Thiếu mã đơn hàng.");
    }

    return await request(`/orders/${Number(orderId)}`, {
      method: "GET",
      requireAuth: true,
      scope: "client",
    });
  },

  // Tra cứu đơn hàng dành cho khách vãng lai
  async lookupOrder(orderCode, receiverPhone) {
    return await request("/orders/lookup", {
      method: "POST",
      requireAuth: false,
      body: {
        orderCode,
        receiverPhone,
      },
    });
  },

  // WarrantyController (/api/warranties)
  async getWarranties({ current = 1, pageSize = 50, keyword = "" } = {}) {
    const params = new URLSearchParams({
      current: String(current),
      pageSize: String(pageSize),
    });
    if (keyword) params.set("keyword", keyword.trim());
    return await request(`/warranties?${params.toString()}`, {
      scope: "admin",
    });
  },

  // Tra cứu bảo hành công khai theo SĐT hoặc số seri
  async lookupWarranty({ phone = "", serialNo = "" } = {}) {
    const params = new URLSearchParams();
    if (phone && String(phone).trim()) {
      params.set("phone", String(phone).trim());
    }
    if (serialNo && String(serialNo).trim()) {
      params.set("serialNo", String(serialNo).trim());
    }

    const qs = params.toString();
    return await request(`/warranties/lookup${qs ? `?${qs}` : ""}`, {
      method: "GET",
      requireAuth: false,
      scope: "client",
    });
  },

  // CouponController (/api/coupons)
  async getCoupons({ current = 1, pageSize = 50 } = {}) {
    return await request(`/coupons?current=${current}&pageSize=${pageSize}`, {
      scope: "admin",
    });
  },

  async createCoupon(couponData) {
    return await request("/coupons", {
      method: "POST",
      body: couponData,
      requireAuth: true,
      scope: "admin",
    });
  },

  async updateCoupon(code, couponData) {
    return await request(`/coupons/${encodeURIComponent(code)}`, {
      method: "PUT",
      body: couponData,
      requireAuth: true,
      scope: "admin",
    });
  },

  async deleteCoupon(code) {
    return await request(`/coupons/${encodeURIComponent(code)}`, {
      method: "DELETE",
      requireAuth: true,
      scope: "admin",
    });
  },

  // Áp dụng mã giảm giá (nếu BE có endpoint kiểm tra/tính giảm giá)
  async applyCoupon(code, sumAmount) {
    const normalizedCode = String(code || "")
      .trim()
      .toUpperCase();
    const numericAmount = Number(sumAmount ?? 0);
    const safeAmount = Number.isFinite(numericAmount)
      ? Math.max(0, numericAmount)
      : 0;

    const params = new URLSearchParams({
      code: normalizedCode,
      sumAmount: String(safeAmount),
    });

    return await request(`/coupons/apply?${params.toString()}`, {
      method: "POST",
      scope: "client",
    });
  },

  // OrderController / AdminOrderController
  async getOrders({ current = 1, pageSize = 100 } = {}) {
    return await request(
      `/admin/orders?current=${current}&pageSize=${pageSize}`,
      {
        scope: "admin",
      },
    );
  },

  // Cập nhật trạng thái đơn hàng
  async updateOrderStatus(orderId, status) {
    if (!orderId) {
      throw new Error("Mã đơn hàng không hợp lệ.");
    }

    const allowedStatuses = ["CONFIRMED", "SHIPPING", "COMPLETED", "CANCELLED"];

    const normalizedStatus = String(status || "").toUpperCase();

    if (!allowedStatuses.includes(normalizedStatus)) {
      throw new Error("Trạng thái đơn hàng không hợp lệ.");
    }

    const params = new URLSearchParams({
      status: normalizedStatus.toLowerCase(),
    });

    return await request(
      `/admin/orders/${orderId}/status?${params.toString()}`,
      {
        method: "PUT",
        scope: "admin",
      },
    );
  },

  // ProductSerialController (/api/admin/product-serials)

  // Lấy danh sách seri còn trong kho theo biến thể
  async getAvailableSerials(variantId) {
    return await request(
      `/admin/product-serials/variant/${variantId}/available`,
      {
        scope: "admin",
      },
    );
  },

  // Gán seri cho sản phẩm trong đơn hàng
  async assignSerial(serialId, orderItemId) {
    return await request(
      `/admin/product-serials/${serialId}/assign/${orderItemId}`,
      {
        method: "POST",
        scope: "admin",
      },
    );
  },

  // Admin nhập seri trực tiếp cho sản phẩm trong đơn hàng
  async assignSerialManually(orderItemId, serialNo) {
    return await request(
      `/admin/product-serials/assign-manual/${orderItemId}`,
      {
        method: "POST",
        body: {
          serialNo: String(serialNo || "").trim(),
        },
        scope: "admin",
      },
    );
  },

  // Nhập seri vào kho
  async importSerials(variantId, serialNumbers) {
    return await request("/admin/product-serials/import", {
      method: "POST",
      body: {
        variantId,
        serialNumbers,
      },
      scope: "admin",
    });
  },

  // Dashboard / Thống kê (điều chỉnh endpoint nếu BE đặt tên khác)
  async getDashboardStats() {
    return await request("/dashboard/stats", {
      scope: "admin",
    });
  },

  // PaymentController (/order/payments) - Backend PhaHang commit afa9fde
  async createPayment({
    orderId = 1,
    method = "COD",
    amount = 0,
    status = "unpaid",
  } = {}) {
    const payload = {
      orderId: Number(orderId) || 1,
      method: String(method || "COD"),
      amount: Number(amount) || 0,
      status: status,
    };
    try {
      const res = await request("/order/payments", {
        method: "POST",
        body: payload,
        requireAuth: false,
      });
      return { success: true, synced: true, data: res };
    } catch (err) {
      // Graceful fallback nếu Backend báo lỗi Foreign Key (chưa có OrderController) hoặc mạng
      return {
        success: true,
        synced: false,
        localOnly: true,
        data: {
          paymentId: Date.now(),
          orderId: payload.orderId,
          method: payload.method,
          amount: payload.amount,
          status: "unpaid",
        },
      };
    }
  },
};
