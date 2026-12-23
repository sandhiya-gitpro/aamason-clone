// AAMASON frontend: hash-based single page app that talks to the Flask REST API.
const app = document.getElementById('app');
let user = null, cartCount = 0, sortBy = '';
const money = n => '$' + Number(n).toFixed(2);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const stars = r => '★'.repeat(Math.round(r)) + '☆'.repeat(5 - Math.round(r)) + ` <small>${r}</small>`;

async function api(path, method = 'GET', body) {
  const r = await fetch('/api' + path, {method, credentials: 'same-origin',
    headers: {'Content-Type': 'application/json'}, body: body ? JSON.stringify(body) : undefined});
  let data = {}; try { data = await r.json(); } catch (e) {}
  return {ok: r.ok, status: r.status, data};
}
let toastTimer;
function toast(msg, type = 'success') {
  const t = document.getElementById('toast'); t.textContent = msg; t.className = 'show ' + type;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.className = '', 3500);
}
const go = h => { location.hash = h; };

async function refreshHeader() {
  user = (await api('/me')).data.user; cartCount = 0;
  if (user) cartCount = (await api('/cart')).data.item_count || 0;
  document.getElementById('nav-links').innerHTML = (user
    ? `<span id="greeting">Hello, ${esc(user.name.split(' ')[0])}</span><a href="#/orders" id="nav-orders">Orders</a><button id="logout-btn">Logout</button>`
    : `<a href="#/login" id="nav-login">Login</a><a href="#/register" id="nav-register">Sign Up</a>`)
    + `<a href="#/cart" id="nav-cart" aria-label="Cart">🛒<span class="badge" id="cart-count">${cartCount}</span></a>`;
}
async function renderCats(active) {
  const cats = (await api('/categories')).data.categories || [];
  document.getElementById('cats').innerHTML = `<a href="#/" class="${active ? '' : 'on'}">All</a>` +
    cats.map(c => `<a href="#/category/${encodeURIComponent(c)}" class="${c === active ? 'on' : ''}">${esc(c)}</a>`).join('');
}

const card = p => `<article class="card" data-testid="product-card">
  <div class="pic">${p.emoji}</div><span class="cat">${esc(p.category)}</span>
  <a class="name" href="#/product/${p.id}">${esc(p.name)}</a>
  <span class="stars">${stars(p.rating)}</span><span class="price">${money(p.price)}</span>
  <span class="${p.in_stock ? 'ok' : 'bad'}">${p.in_stock ? 'In stock' : 'Out of stock'}</span>
  <button class="btn" data-add="${p.id}" id="add-${p.id}" ${p.in_stock ? '' : 'disabled'}>Add to Cart</button></article>`;
const section = (title, list) => `<h2>${title}</h2><div class="grid">${list.map(card).join('')}</div>`;

async function home(arg, route) {
  const q = route === 'search' ? arg : '', cat = route === 'category' ? arg : '';
  await renderCats(cat);
  const qs = new URLSearchParams(); if (sortBy) qs.set('sort', sortBy); if (cat) qs.set('category', cat);
  let res;
  if (q) { qs.set('q', q); res = await api('/products/search?' + qs); } else res = await api('/products?' + qs);
  let top = '';
  if (!q && !cat) {
    const [f, b] = await Promise.all([api('/products?featured=1'), api('/products?sort=best&limit=4')]);
    top = `<section class="banner"><h1>Year-end deals on everything you need</h1>
      <p>Electronics, fashion, home and books, delivered to your door. Pay when it arrives.</p>
      <a class="btn" href="#/category/Electronics">Shop electronics</a></section>`
      + section('Featured products', f.data.products) + section('Best sellers', b.data.products);
  }
  const list = res.data.products || [];
  const title = q ? `Results for "${esc(q)}"` : cat ? esc(cat) : 'All products';
  app.innerHTML = top + `<div class="bar"><h2 id="results-title">${title} (${list.length})</h2>
    <select id="sort" style="width:auto" aria-label="Sort by"><option value="">Sort: Featured</option>
    <option value="price_asc">Price: Low to High</option><option value="price_desc">Price: High to Low</option></select></div>
    <div class="grid" id="product-grid">${list.map(card).join('') || '<p id="no-results">No products found. Try a different search or category.</p>'}</div>`;
  const s = document.getElementById('sort'); s.value = sortBy; s.onchange = () => { sortBy = s.value; route_(); };
}

async function productPage(id) {
  await renderCats('');
  const r = await api('/products/' + id);
  if (!r.ok) { app.innerHTML = `<p id="not-found">Product not found.</p><a href="#/">Back to shop</a>`; return; }
  const p = r.data.product;
  app.innerHTML = `<div class="detail"><div class="pic">${p.emoji}</div><div>
    <h1 id="product-name">${esc(p.name)}</h1><span class="cat">${esc(p.category)}</span>
    <p class="stars">${stars(p.rating)}</p><p class="price" id="product-price">${money(p.price)}</p>
    <p>${esc(p.description)}</p>
    <p id="availability" class="${p.in_stock ? 'ok' : 'bad'}">${p.in_stock ? `In stock (${p.stock} available)` : 'Out of stock'}</p>
    <label for="qty">Quantity</label><input id="qty" type="number" min="1" max="10" value="1" style="width:90px">
    <p><button class="btn" id="add-to-cart" data-add="${p.id}" ${p.in_stock ? '' : 'disabled'}>Add to Cart</button></p></div></div>`;
}

async function addToCart(id) {
  if (!user) { toast('Please log in to add items to your cart.', 'error'); return go('#/login'); }
  const q = document.getElementById('qty'); const quantity = q ? Number(q.value) : 1;
  const r = await api('/cart/add', 'POST', {product_id: id, quantity});
  if (r.ok) { toast('Added to cart'); await refreshHeader(); } else toast(r.data.error || 'Could not add item', 'error');
}

async function cartPage() {
  if (!user) return go('#/login');
  await renderCats('');
  const c = (await api('/cart')).data;
  if (!c.items.length) { app.innerHTML = `<h1>Your cart</h1><p id="cart-empty">Your cart is empty.</p><a class="btn" href="#/">Continue shopping</a>`; return; }
  app.innerHTML = `<h1>Your cart</h1><table><thead><tr><th>Product</th><th>Price</th><th>Qty</th><th>Total</th><th></th></tr></thead><tbody>` +
    c.items.map(i => `<tr data-testid="cart-row"><td>${i.emoji} ${esc(i.name)}</td><td>${money(i.price)}</td>
    <td><input class="qty" type="number" min="0" max="10" value="${i.quantity}" data-qty="${i.product_id}" aria-label="Quantity for ${esc(i.name)}"></td>
    <td class="line-total">${money(i.line_total)}</td><td><button class="btn alt" data-remove="${i.product_id}">Remove</button></td></tr>`).join('') +
    `</tbody></table><h2>Subtotal (<span id="cart-items">${c.item_count}</span> items): <span id="cart-subtotal">${money(c.subtotal)}</span></h2>
    <a class="btn" id="checkout-btn" href="#/checkout">Proceed to Checkout</a>`;
}

async function checkoutPage() {
  if (!user) return go('#/login');
  const c = (await api('/cart')).data;
  if (!c.items.length) return go('#/cart');
  const f = (id, label, ph = '') => `<label for="${id}">${label}</label><input id="${id}" placeholder="${ph}">`;
  app.innerHTML = `<h1>Checkout</h1><div class="two"><form class="panel wide" id="checkout-form"><h2>Delivery address</h2>
    ${f('full_name', 'Full name')}${f('phone', 'Phone (digits only)', '9876543210')}${f('street', 'Street address')}${f('city', 'City')}${f('postal_code', 'Postal code')}
    <h2 style="margin-top:1rem">Payment</h2><label><input type="radio" checked disabled style="width:auto"> Cash on Delivery</label>
    <div class="form-error" id="form-error"></div><button class="btn" id="place-order" type="submit">Place Order</button></form>
    <aside class="panel wide"><h2>Order summary</h2>${c.items.map(i => `<p>${esc(i.name)} × ${i.quantity}<br><b>${money(i.line_total)}</b></p>`).join('')}
    <h3>Total: <span id="order-total">${money(c.subtotal)}</span></h3></aside></div>`;
  document.getElementById('checkout-form').onsubmit = async e => {
    e.preventDefault();
    const body = {payment_method: 'COD'};
    ['full_name', 'phone', 'street', 'city', 'postal_code'].forEach(k => body[k] = document.getElementById(k).value.trim());
    const r = await api('/orders', 'POST', body);
    if (r.ok) { await refreshHeader(); go('#/order/' + r.data.order.id + '/new'); }
    else document.getElementById('form-error').textContent = r.data.error;
  };
}

const orderRows = o => o.items.map(i => `<tr><td>${esc(i.name)}</td><td>${i.quantity}</td><td>${money(i.price)}</td></tr>`).join('');
async function orderPage(arg) {
  if (!user) return go('#/login');
  const [id, fresh] = arg.split('/'); const r = await api('/orders/' + id);
  if (!r.ok) { app.innerHTML = `<p id="not-found">Order not found.</p>`; return; }
  const o = r.data.order;
  app.innerHTML = (fresh ? `<h1 id="order-confirmation">✅ Thank you! Your order is placed.</h1>` : `<h1>Order details</h1>`) +
    `<p>Order number: <b id="order-id">#${o.id}</b> · Status: <span class="status" id="order-status">${esc(o.status)}</span> · Payment: ${esc(o.payment_method)}</p>
    <p>Deliver to: ${esc(o.full_name)}, ${esc(o.street)}, ${esc(o.city)} ${esc(o.postal_code)} · ${esc(o.phone)}</p>
    <table><thead><tr><th>Item</th><th>Qty</th><th>Price</th></tr></thead><tbody>${orderRows(o)}</tbody></table>
    <h2>Total: ${money(o.total)}</h2><a class="btn" href="#/orders">View all orders</a>`;
}
async function ordersPage() {
  if (!user) return go('#/login');
  const list = (await api('/orders')).data.orders;
  app.innerHTML = `<h1>Your orders</h1>` + (list.length ? `<table id="orders-table"><thead><tr><th>Order</th><th>Date</th><th>Total</th><th>Status</th><th></th></tr></thead><tbody>` +
    list.map(o => `<tr data-testid="order-row"><td>#${o.id}</td><td>${esc(o.created_at)}</td><td>${money(o.total)}</td><td><span class="status">${esc(o.status)}</span></td><td><a href="#/order/${o.id}">Details</a></td></tr>`).join('') + `</tbody></table>`
    : `<p id="no-orders">You have no orders yet.</p>`);
}

function authPage(mode) {
  const reg = mode === 'register';
  app.innerHTML = `<form class="panel" id="${mode}-form"><h1>${reg ? 'Create account' : 'Log in'}</h1>
    ${reg ? '<label for="name">Your name</label><input id="name" autocomplete="name">' : ''}
    <label for="email">Email</label><input id="email" autocomplete="email">
    <label for="password">Password</label><input id="password" type="password" autocomplete="${reg ? 'new-password' : 'current-password'}">
    ${reg ? '<small>At least 8 characters, with a letter and a number.</small><label for="confirm">Re-enter password</label><input id="confirm" type="password">' : ''}
    <div class="form-error" id="form-error"></div><button class="btn" id="${reg ? 'register-btn' : 'login-btn'}" type="submit">${reg ? 'Create account' : 'Log in'}</button>
    <p>${reg ? 'Already a customer? <a href="#/login">Log in</a>' : 'New to AAMASON? <a href="#/register">Create your account</a>'}</p></form>`;
  document.getElementById(mode + '-form').onsubmit = async e => {
    e.preventDefault(); const v = id => (document.getElementById(id) || {}).value || '';
    const errBox = document.getElementById('form-error');
    if (reg && v('password') !== v('confirm')) { errBox.textContent = 'Passwords do not match.'; return; }
    const r = await api(reg ? '/register' : '/login', 'POST', reg ? {name: v('name'), email: v('email'), password: v('password')} : {email: v('email'), password: v('password')});
    if (!r.ok) { errBox.textContent = r.data.error; return; }
    if (reg) { toast('Account created. Please log in.'); go('#/login'); } else { await refreshHeader(); toast('Welcome back, ' + r.data.user.name); go('#/'); }
  };
}

document.addEventListener('click', async e => {
  const t = e.target;
  if (t.dataset.add) addToCart(Number(t.dataset.add));
  if (t.dataset.remove) { const r = await api('/cart/remove/' + t.dataset.remove, 'DELETE'); if (!r.ok) toast(r.data.error, 'error'); await refreshHeader(); cartPage(); }
  if (t.id === 'logout-btn') { await api('/logout', 'POST'); await refreshHeader(); go('#/login'); }
});
document.addEventListener('change', async e => {
  if (!e.target.dataset.qty) return;
  const r = await api('/cart/update', 'PUT', {product_id: Number(e.target.dataset.qty), quantity: Number(e.target.value)});
  if (!r.ok) toast(r.data.error, 'error');
  await refreshHeader(); cartPage();
});
document.getElementById('search-form').onsubmit = e => {
  e.preventDefault(); const q = document.getElementById('search-input').value.trim();
  go(q ? '#/search/' + encodeURIComponent(q) : '#/');
};

async function route_() {
  const [p = '', ...rest] = (location.hash.slice(2) || '').split('/');
  const a = decodeURIComponent(rest.join('/'));
  await refreshHeader();
  const pages = {'': home, search: home, category: home, product: productPage, cart: cartPage, checkout: checkoutPage,
    orders: ordersPage, order: orderPage, login: () => authPage('login'), register: () => authPage('register')};
  await (pages[p] || home)(a, p);
}
window.addEventListener('hashchange', route_);
route_();
