import { useEffect, useMemo, useState } from "react";

const API_URL = import.meta.env.VITE_API_URL || "http://localhost:8001/api";

export default function App() {
  const [categories, setCategories] = useState([]);
  const [products, setProducts] = useState([]);
  const [selectedCat, setSelectedCat] = useState("");
  const [search, setSearch] = useState("");
  const [tab, setTab] = useState("shop"); // shop | cart | orders | auth
  const [cart, setCart] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem("novacart_cart") || "[]");
    } catch {
      return [];
    }
  });
  const [token, setToken] = useState(() => localStorage.getItem("novacart_token") || "");
  const [username, setUsername] = useState(() => localStorage.getItem("novacart_user") || "");
  const [orders, setOrders] = useState([]);
  const [authMode, setAuthMode] = useState("login");
  const [authForm, setAuthForm] = useState({ username: "", email: "", password: "" });
  const [checkoutForm, setCheckoutForm] = useState({ full_name: "", shipping_address: "" });
  const [message, setMessage] = useState(null);

  useEffect(() => {
    localStorage.setItem("novacart_cart", JSON.stringify(cart));
  }, [cart]);

  async function loadCatalog(cat = selectedCat, q = search) {
    const params = new URLSearchParams();
    if (cat) params.set("category", cat);
    if (q.trim()) params.set("q", q.trim());
    const [cats, prods] = await Promise.all([
      fetch(`${API_URL}/categories/`).then((r) => r.json()),
      fetch(`${API_URL}/products/?${params.toString()}`).then((r) => r.json()),
    ]);
    setCategories(Array.isArray(cats) ? cats : []);
    setProducts(Array.isArray(prods) ? prods : []);
  }

  async function loadOrders(activeToken = token) {
    if (!activeToken) return;
    const res = await fetch(`${API_URL}/orders/`, {
      headers: { Authorization: `Token ${activeToken}` },
    });
    if (res.ok) {
      setOrders(await res.json());
    }
  }

  useEffect(() => {
    loadCatalog("", "");
  }, []);

  useEffect(() => {
    loadCatalog(selectedCat, search);
  }, [selectedCat]);

  useEffect(() => {
    if (tab === "orders" && token) {
      loadOrders(token);
    }
  }, [tab, token]);

  const cartCount = useMemo(() => cart.reduce((acc, i) => acc + i.quantity, 0), [cart]);
  const cartTotal = useMemo(
    () => cart.reduce((acc, i) => acc + Number(i.price) * i.quantity, 0),
    [cart]
  );

  function addToCart(product) {
    setMessage(null);
    setCart((prev) => {
      const existing = prev.find((i) => i.id === product.id);
      if (existing) {
        if (existing.quantity >= product.stock) return prev;
        return prev.map((i) =>
          i.id === product.id ? { ...i, quantity: i.quantity + 1 } : i
        );
      }
      return [...prev, { ...product, quantity: 1 }];
    });
  }

  function updateQty(id, delta) {
    setCart((prev) =>
      prev
        .map((i) => (i.id === id ? { ...i, quantity: i.quantity + delta } : i))
        .filter((i) => i.quantity > 0)
    );
  }

  async function handleAuth(e) {
    e.preventDefault();
    setMessage(null);
    const endpoint = authMode === "login" ? "auth/login/" : "auth/register/";
    const res = await fetch(`${API_URL}/${endpoint}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(authForm),
    });
    const data = await res.json();
    if (!res.ok) {
      setMessage({ type: "error", text: JSON.stringify(data) });
      return;
    }
    localStorage.setItem("novacart_token", data.token);
    localStorage.setItem("novacart_user", data.username);
    setToken(data.token);
    setUsername(data.username);
    setTab("shop");
    setMessage({ type: "ok", text: `Signed in as ${data.username}` });
  }

  function logout() {
    localStorage.removeItem("novacart_token");
    localStorage.removeItem("novacart_user");
    setToken("");
    setUsername("");
    setOrders([]);
  }

  async function handleCheckout(e) {
    e.preventDefault();
    setMessage(null);
    if (!token) {
      setTab("auth");
      setMessage({ type: "error", text: "Please sign in before checking out." });
      return;
    }
    const res = await fetch(`${API_URL}/orders/checkout/`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Token ${token}`,
      },
      body: JSON.stringify({
        full_name: checkoutForm.full_name,
        shipping_address: checkoutForm.shipping_address,
        items: cart.map((i) => ({ product_id: i.id, quantity: i.quantity })),
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      setMessage({ type: "error", text: data.detail || JSON.stringify(data) });
      return;
    }
    setCart([]);
    setCheckoutForm({ full_name: "", shipping_address: "" });
    setMessage({ type: "ok", text: `Order #${data.id} confirmed! Total: $${data.total_amount}` });
    await loadCatalog(selectedCat, search);
    setTab("orders");
  }

  return (
    <div style={{ minHeight: "100vh" }}>
      <nav style={{ background: "#0f172a", color: "#fff", padding: "14px 24px", display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 12 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
          <strong style={{ fontSize: 20, cursor: "pointer" }} onClick={() => setTab("shop")}>
            NovaCart
          </strong>
          <button onClick={() => setTab("shop")} style={navBtn(tab === "shop")}>Shop</button>
          <button onClick={() => setTab("cart")} style={navBtn(tab === "cart")}>
            Cart ({cartCount})
          </button>
          {token && (
            <button onClick={() => setTab("orders")} style={navBtn(tab === "orders")}>Orders</button>
          )}
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          {token ? (
            <>
              <span style={{ fontSize: 13, color: "#cbd5e1" }}>Hi, {username}</span>
              <button onClick={logout} style={navBtn(false)}>Logout</button>
            </>
          ) : (
            <button onClick={() => setTab("auth")} style={navBtn(tab === "auth")}>Login / Register</button>
          )}
        </div>
      </nav>

      <main style={{ maxWidth: 1120, margin: "0 auto", padding: 24 }}>
        {message && (
          <div
            style={{
              padding: "10px 14px",
              borderRadius: 8,
              marginBottom: 16,
              background: message.type === "error" ? "#fee2e2" : "#dcfce7",
              color: message.type === "error" ? "#991b1b" : "#166534",
            }}
          >
            {message.text}
          </div>
        )}

        {tab === "shop" && (
          <>
            <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginBottom: 20, alignItems: "center" }}>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  loadCatalog(selectedCat, search);
                }}
                style={{ display: "flex", gap: 8, flex: 1, minWidth: 240 }}
              >
                <input
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search products..."
                  style={{ flex: 1, padding: "8px 12px", borderRadius: 8, border: "1px solid #cbd5e1" }}
                />
                <button type="submit" style={primaryBtn}>Search</button>
              </form>
              <button
                onClick={() => setSelectedCat("")}
                style={pillBtn(selectedCat === "")}
              >
                All
              </button>
              {categories.map((c) => (
                <button
                  key={c.id}
                  onClick={() => setSelectedCat(c.slug)}
                  style={pillBtn(selectedCat === c.slug)}
                >
                  {c.name}
                </button>
              ))}
            </div>

            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(250px, 1fr))", gap: 18 }}>
              {products.map((p) => (
                <div key={p.id} style={{ background: "#fff", borderRadius: 12, overflow: "hidden", border: "1px solid #e2e8f0", display: "flex", flexDirection: "column" }}>
                  {p.image_url && (
                    <img src={p.image_url} alt={p.name} style={{ width: "100%", height: 170, objectFit: "cover" }} />
                  )}
                  <div style={{ padding: 14, display: "flex", flexDirection: "column", flex: 1, gap: 6 }}>
                    <span style={{ fontSize: 11, textTransform: "uppercase", color: "#64748b", fontWeight: 600 }}>
                      {p.category_name}
                    </span>
                    <h3 style={{ margin: 0, fontSize: 16 }}>{p.name}</h3>
                    <p style={{ margin: 0, fontSize: 13, color: "#475569", flex: 1 }}>{p.description}</p>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: 8 }}>
                      <strong style={{ fontSize: 18 }}>${p.price}</strong>
                      <span style={{ fontSize: 12, color: p.stock > 0 ? "#16a34a" : "#dc2626" }}>
                        {p.stock > 0 ? `${p.stock} in stock` : "Out of stock"}
                      </span>
                    </div>
                    <button
                      disabled={p.stock <= 0}
                      onClick={() => addToCart(p)}
                      style={{ ...primaryBtn, marginTop: 8, opacity: p.stock > 0 ? 1 : 0.5 }}
                    >
                      Add to Cart
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </>
        )}

        {tab === "cart" && (
          <div style={{ display: "grid", gridTemplateColumns: "1.3fr 1fr", gap: 20 }}>
            <div style={panelStyle}>
              <h2 style={{ marginTop: 0 }}>Your Cart</h2>
              {cart.length === 0 ? (
                <p style={{ color: "#64748b" }}>Your cart is empty.</p>
              ) : (
                cart.map((item) => (
                  <div key={item.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "10px 0", borderBottom: "1px solid #e2e8f0" }}>
                    <div>
                      <strong>{item.name}</strong>
                      <div style={{ fontSize: 13, color: "#64748b" }}>${item.price} each</div>
                    </div>
                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <button onClick={() => updateQty(item.id, -1)} style={qtyBtn}>-</button>
                      <span>{item.quantity}</span>
                      <button onClick={() => updateQty(item.id, 1)} style={qtyBtn}>+</button>
                    </div>
                  </div>
                ))
              )}
              <div style={{ marginTop: 14, fontSize: 18, fontWeight: 700 }}>
                Total: ${cartTotal.toFixed(2)}
              </div>
            </div>

            <div style={panelStyle}>
              <h2 style={{ marginTop: 0 }}>Checkout</h2>
              <form onSubmit={handleCheckout} style={{ display: "grid", gap: 10 }}>
                <input
                  required
                  placeholder="Full name"
                  value={checkoutForm.full_name}
                  onChange={(e) => setCheckoutForm({ ...checkoutForm, full_name: e.target.value })}
                  style={inputStyle}
                />
                <textarea
                  required
                  rows={3}
                  placeholder="Shipping address"
                  value={checkoutForm.shipping_address}
                  onChange={(e) => setCheckoutForm({ ...checkoutForm, shipping_address: e.target.value })}
                  style={inputStyle}
                />
                <button type="submit" disabled={cart.length === 0} style={primaryBtn}>
                  Place Order
                </button>
              </form>
            </div>
          </div>
        )}

        {tab === "orders" && (
          <div style={panelStyle}>
            <h2 style={{ marginTop: 0 }}>Order History</h2>
            {orders.length === 0 ? (
              <p style={{ color: "#64748b" }}>No orders yet.</p>
            ) : (
              orders.map((o) => (
                <div key={o.id} style={{ border: "1px solid #e2e8f0", borderRadius: 8, padding: 14, marginBottom: 12 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", fontWeight: 600 }}>
                    <span>Order #{o.id} — {o.status.toUpperCase()}</span>
                    <span>${o.total_amount}</span>
                  </div>
                  <div style={{ fontSize: 12, color: "#64748b", marginTop: 4 }}>
                    Ship to: {o.full_name}, {o.shipping_address}
                  </div>
                  <ul style={{ margin: "8px 0 0", paddingLeft: 18, fontSize: 13 }}>
                    {o.items.map((it) => (
                      <li key={it.id}>{it.quantity}x {it.product_name} (${it.unit_price})</li>
                    ))}
                  </ul>
                </div>
              ))
            )}
          </div>
        )}

        {tab === "auth" && (
          <div style={{ ...panelStyle, maxWidth: 420, margin: "0 auto" }}>
            <h2 style={{ marginTop: 0 }}>{authMode === "login" ? "Sign In" : "Create Account"}</h2>
            <p style={{ fontSize: 12, color: "#64748b" }}>
              Demo customer: <code>demo</code> / <code>demo1234</code>
            </p>
            <form onSubmit={handleAuth} style={{ display: "grid", gap: 10 }}>
              <input
                required
                placeholder="Username"
                value={authForm.username}
                onChange={(e) => setAuthForm({ ...authForm, username: e.target.value })}
                style={inputStyle}
              />
              {authMode === "register" && (
                <input
                  type="email"
                  placeholder="Email"
                  value={authForm.email}
                  onChange={(e) => setAuthForm({ ...authForm, email: e.target.value })}
                  style={inputStyle}
                />
              )}
              <input
                required
                type="password"
                placeholder="Password"
                value={authForm.password}
                onChange={(e) => setAuthForm({ ...authForm, password: e.target.value })}
                style={inputStyle}
              />
              <button type="submit" style={primaryBtn}>
                {authMode === "login" ? "Login" : "Register"}
              </button>
            </form>
            <button
              onClick={() => setAuthMode(authMode === "login" ? "register" : "login")}
              style={{ marginTop: 10, background: "transparent", border: "none", color: "#2563eb", cursor: "pointer", padding: 0 }}
            >
              {authMode === "login" ? "Need an account? Register" : "Already have an account? Login"}
            </button>
          </div>
        )}
      </main>
    </div>
  );
}

const navBtn = (active) => ({
  background: active ? "#2563eb" : "transparent",
  color: "#fff",
  border: "1px solid #334155",
  borderRadius: 6,
  padding: "6px 12px",
  cursor: "pointer",
});

const pillBtn = (active) => ({
  background: active ? "#0f172a" : "#fff",
  color: active ? "#fff" : "#0f172a",
  border: "1px solid #cbd5e1",
  borderRadius: 20,
  padding: "6px 14px",
  cursor: "pointer",
});

const primaryBtn = {
  background: "#2563eb",
  color: "#fff",
  border: "none",
  borderRadius: 8,
  padding: "9px 14px",
  cursor: "pointer",
  fontWeight: 600,
};

const qtyBtn = {
  width: 28,
  height: 28,
  borderRadius: 6,
  border: "1px solid #cbd5e1",
  background: "#fff",
  cursor: "pointer",
};

const panelStyle = {
  background: "#fff",
  border: "1px solid #e2e8f0",
  borderRadius: 12,
  padding: 20,
};

const inputStyle = {
  padding: "9px 12px",
  borderRadius: 8,
  border: "1px solid #cbd5e1",
};
