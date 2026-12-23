const PENDING_CART_KEY = "aamason_pending_cart_item";

function savePendingCartItem(productId, quantity = 1) {
  sessionStorage.setItem(PENDING_CART_KEY, JSON.stringify({ product_id: productId, quantity }));
}

function consumePendingCartItem() {
  const raw = sessionStorage.getItem(PENDING_CART_KEY);
  if (!raw) return null;
  sessionStorage.removeItem(PENDING_CART_KEY);
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

async function apiFetch(url, options = {}) {
  return fetch(url, {
    credentials: "include",
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
}

async function addToCart(productId, quantity = 1) {
  const res = await apiFetch("/api/cart/add", {
    method: "POST",
    body: JSON.stringify({ product_id: productId, quantity }),
  });

  if (res.status === 401) {
    savePendingCartItem(productId, quantity);
    openLoginModal(); // or navigate to the login screen
    return;
  }

  const data = await res.json();
  if (!res.ok) {
    showToast(data.error || "Could not add item to cart.");
    return;
  }
  renderCart(data);
}

async function handleLoginSubmit(email, password) {
  const res = await apiFetch("/api/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  const data = await res.json();
  if (!res.ok) {
    showLoginError(data.error || "Invalid email or password.");
    return;
  }

  // Confirm session cookie is active, then replay any queued cart item
  const meRes = await apiFetch("/api/me");
  const meData = await meRes.json();
  if (!meData.user) {
    showLoginError("Session could not be saved. Check cookie/host settings.");
    return;
  }

  const pending = consumePendingCartItem();
  if (pending) {
    await addToCart(pending.product_id, pending.quantity || 1);
  } else {
    await refreshCart();
  }
}