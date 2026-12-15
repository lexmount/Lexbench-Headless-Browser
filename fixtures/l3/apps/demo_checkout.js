"use strict";

// This browser-native production asset is also the source: no dependency,
// bundler, generated clock or network source can change the frozen scene.
const scope = new URLSearchParams(location.search).get("session");
const app = document.getElementById("app");
const error = document.getElementById("error");
window.demo = { reward: 0 };

async function record(collection, payload) {
  const response = await fetch(`/__l3__/${collection}?session=${encodeURIComponent(scope)}`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || "Request failed");
  return result;
}

async function transition(button, fn) {
  button.disabled = true;
  error.textContent = "";
  try { await fn(); }
  catch (err) { error.textContent = err.message; }
  finally { button.disabled = false; }
}

document.getElementById("login").addEventListener("submit", event => {
  event.preventDefault();
  const form = event.currentTarget;
  transition(form.querySelector("button"), async () => {
    await record("events", { action: "login", user: form.elements.user.value });
    app.innerHTML = `<h2>Welcome, demo</h2><form id="search">
      <label for="query">Search products</label><input id="query" type="search" name="query" required>
      <button type="submit">Search</button></form><section id="results" aria-label="Results"></section>`;
    document.getElementById("search").addEventListener("submit", search);
  });
});

function search(event) {
  event.preventDefault();
  const form = event.currentTarget;
  transition(form.querySelector("button"), async () => {
    await record("events", { action: "search", query: form.elements.query.value });
    const results = document.getElementById("results");
    results.innerHTML = `<h2>Green tea</h2><p>One box · $7.00</p><button id="add">Add tea to cart</button><section id="cart" aria-label="Cart"></section>`;
    document.getElementById("add").addEventListener("click", event => transition(event.currentTarget, async () => {
      await record("events", { action: "add", sku: "tea-001" });
      document.getElementById("cart").innerHTML = `<p>Cart: 1 box of green tea · $7.00</p><button id="checkout">Checkout</button>`;
      document.getElementById("checkout").addEventListener("click", event => transition(event.currentTarget, async () => {
        const order = await record("orders", { action: "checkout" });
        app.innerHTML = `<h2>Order confirmed</h2><p id="receipt"></p>`;
        document.getElementById("receipt").textContent = `${order.order_id}: 1 box of green tea, $7.00`;
        window.demo.reward = 1;
      }));
    }));
  });
}
