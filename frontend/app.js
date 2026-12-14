/* Presentation tier logic: talks to the JSON API, renders results, runs the booking flow. */
"use strict";

const API = "/api";
const INR = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 });
const catalog = new Map(); // "flight:12" -> item, so the booking dialog knows what was clicked

const $ = (selector) => document.querySelector(selector);
const esc = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[c]);

const todayISO = () => new Date().toLocaleDateString("en-CA"); // YYYY-MM-DD in local time
function addDaysISO(iso, days) {
  if (!iso) return "";
  const d = new Date(iso + "T00:00");
  d.setDate(d.getDate() + days);
  return d.toLocaleDateString("en-CA");
}
const formatDateTime = (s) =>
  new Date(s.replace(" ", "T")).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const formatDate = (s) =>
  new Date(s + "T00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });

async function api(path, options = {}) {
  const response = await fetch(API + path, {
    ...options,
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
  return data;
}

function toast(message, type = "success") {
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = message;
  $("#toasts").append(el);
  setTimeout(() => el.classList.add("hide"), 3500);
  setTimeout(() => el.remove(), 4000);
}

function queryString(form) {
  const params = new URLSearchParams();
  for (const [key, value] of new FormData(form)) {
    const clean = String(value).trim();
    if (clean) params.append(key, clean);
  }
  return params.toString();
}

function renderResults(items, renderCard, emptyMessage) {
  if (!items.length) return `<div class="empty">${esc(emptyMessage)}</div>`;
  return `<p class="muted count">${items.length} result${items.length === 1 ? "" : "s"}</p>
          <div class="cards">${items.map(renderCard).join("")}</div>`;
}

/* ---------- tabs ---------- */
function showTab(name) {
  document.querySelectorAll(".tab").forEach((btn) => {
    const on = btn.dataset.tab === name;
    btn.classList.toggle("active", on);
    btn.setAttribute("aria-selected", String(on));
  });
  document.querySelectorAll(".panel").forEach((panel) => {
    panel.classList.toggle("active", panel.id === `tab-${name}`);
  });
  if (name === "bookings") loadBookings();
}

/* ---------- flights ---------- */
function renderFlightCard(f) {
  const lowSeats = f.seats_available < 10;
  return `
    <article class="card">
      <div class="card-head">
        <span class="badge">${esc(f.airline)} · ${esc(f.flight_number)}</span>
        <span class="seats ${lowSeats ? "low" : ""}">${f.seats_available} seats left</span>
      </div>
      <div class="route">
        <div><strong>${esc(f.origin)}</strong><small>${formatDateTime(f.departure)}</small></div>
        <div class="arrow">✈</div>
        <div><strong>${esc(f.destination)}</strong><small>${formatDateTime(f.arrival)}</small></div>
      </div>
      <div class="card-foot">
        <span class="price">${INR.format(f.price)} <small>/ seat</small></span>
        <button class="btn primary" data-book="flight" data-id="${f.id}">Book</button>
      </div>
    </article>`;
}

async function searchFlights() {
  const box = $("#flight-results");
  box.innerHTML = `<p class="muted">Searching flights…</p>`;
  try {
    const data = await api(`/flights?${queryString($("#flight-search"))}`);
    data.results.forEach((f) => catalog.set(`flight:${f.id}`, f));
    box.innerHTML = renderResults(data.results, renderFlightCard,
      "No flights match these filters. Try another date or route.");
  } catch (err) {
    box.innerHTML = `<p class="error">${esc(err.message)}</p>`;
  }
}

/* ---------- hotels ---------- */
function renderHotelCard(h) {
  const stars = "★".repeat(h.stars) + "☆".repeat(5 - h.stars);
  const amenities = h.amenities.split(",").map((a) => a.trim()).filter(Boolean);
  return `
    <article class="card">
      <div class="card-head">
        <span class="badge">${esc(h.city)}, ${esc(h.country)}</span>
        <span class="stars" aria-label="${h.stars} stars">${stars}</span>
      </div>
      <h3>${esc(h.name)}</h3>
      <p class="muted">${esc(h.description)}</p>
      <div class="chips">${amenities.map((a) => `<span class="chip">${esc(a)}</span>`).join("")}</div>
      <div class="card-foot">
        <span class="price">${INR.format(h.price_per_night)} <small>/ night</small></span>
        <button class="btn primary" data-book="hotel" data-id="${h.id}">Book</button>
      </div>
    </article>`;
}

async function searchHotels() {
  const box = $("#hotel-results");
  box.innerHTML = `<p class="muted">Searching hotels…</p>`;
  try {
    const data = await api(`/hotels?${queryString($("#hotel-search"))}`);
    data.results.forEach((h) => catalog.set(`hotel:${h.id}`, h));
    box.innerHTML = renderResults(data.results, renderHotelCard,
      "No hotels match these filters. Try another city or relax a filter.");
  } catch (err) {
    box.innerHTML = `<p class="error">${esc(err.message)}</p>`;
  }
}

/* ---------- booking dialog ---------- */
const dialog = $("#booking-dialog");
const form = $("#booking-form");
let current = null; // { kind, item }

function nightsBetween() {
  const a = form.start_date.value;
  const b = form.end_date.value;
  if (!a || !b) return 0;
  return Math.round((new Date(b) - new Date(a)) / 86400000);
}

function updateSummary() {
  if (!current) return;
  const qty = Math.max(1, parseInt(form.quantity.value, 10) || 1);
  const { kind, item } = current;
  let total = 0;
  let text;
  let valid = true;

  if (kind === "flight") {
    total = item.price * qty;
    text = `${qty} × ${INR.format(item.price)}`;
  } else {
    const nights = nightsBetween();
    valid = nights >= 1 && nights <= 30;
    if (valid) {
      total = item.price_per_night * nights * qty;
      text = `${qty} room(s) × ${nights} night(s) × ${INR.format(item.price_per_night)}`;
    } else {
      text = "Choose check-in and check-out dates (1 to 30 nights)";
    }
  }
  $("#summary-text").textContent = text;
  $("#summary-total").textContent = valid ? INR.format(total) : "—";
  $("#booking-submit").disabled = !valid;
}

function openBooking(kind, id) {
  const item = catalog.get(`${kind}:${id}`);
  if (!item) return;
  current = { kind, item };
  const isHotel = kind === "hotel";

  $("#booking-title").textContent = isHotel ? item.name : `${item.airline} ${item.flight_number}`;
  $("#booking-subtitle").textContent = isHotel
    ? `${item.city}, ${item.country} · ${INR.format(item.price_per_night)} per night`
    : `${item.origin} → ${item.destination} · departs ${formatDateTime(item.departure)}`;
  $("#qty-label").textContent = isHotel ? "Rooms" : "Passengers";
  form.quantity.max = isHotel ? 5 : 9;
  form.quantity.value = 1;
  document.querySelector(".hotel-only").hidden = !isHotel;
  form.start_date.required = isHotel;
  form.end_date.required = isHotel;

  const checkIn = addDaysISO(todayISO(), 1);
  form.start_date.min = todayISO();
  form.start_date.value = isHotel ? checkIn : "";
  form.end_date.min = checkIn;
  form.end_date.value = isHotel ? addDaysISO(checkIn, 2) : "";

  form.customer_email.value = localStorage.getItem("wl_email") || "";
  form.customer_name.value = localStorage.getItem("wl_name") || "";
  $("#booking-error").hidden = true;
  updateSummary();
  dialog.showModal();
  form.customer_name.focus();
}

form.addEventListener("input", (event) => {
  if (event.target === form.start_date && current?.kind === "hotel") {
    // Keep check-out after check-in automatically.
    const minOut = addDaysISO(form.start_date.value, 1);
    form.end_date.min = minOut;
    if (!form.end_date.value || form.end_date.value < minOut) form.end_date.value = minOut;
  }
  updateSummary();
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!current) return;
  const errorBox = $("#booking-error");
  const submit = $("#booking-submit");
  errorBox.hidden = true;

  const body = {
    kind: current.kind,
    item_id: current.item.id,
    customer_name: form.customer_name.value.trim(),
    customer_email: form.customer_email.value.trim(),
    quantity: parseInt(form.quantity.value, 10),
  };
  if (current.kind === "hotel") {
    body.start_date = form.start_date.value;
    body.end_date = form.end_date.value;
  }

  submit.disabled = true;
  submit.textContent = "Booking…";
  try {
    const booking = await api("/bookings", { method: "POST", body: JSON.stringify(body) });
    localStorage.setItem("wl_email", booking.customer_email);
    localStorage.setItem("wl_name", booking.customer_name);
    dialog.close();
    toast(`Booked! Reference ${booking.reference}`);
    $("#lookup-form").email.value = booking.customer_email;
    // Refresh the list the user booked from so availability is current.
    if (current.kind === "flight") searchFlights(); else searchHotels();
    showTab("bookings");
  } catch (err) {
    errorBox.textContent = err.message;
    errorBox.hidden = false;
  } finally {
    submit.textContent = "Confirm booking";
    updateSummary();
  }
});

$("#booking-cancel").addEventListener("click", () => dialog.close());

/* ---------- my bookings ---------- */
function renderBookingCard(b) {
  const isFlight = b.kind === "flight";
  const title = isFlight
    ? `${b.airline} ${b.flight_number}: ${b.origin} → ${b.destination}`
    : `${b.hotel_name}, ${b.hotel_city}`;
  const when = isFlight
    ? `Departs ${formatDateTime(b.departure)}`
    : `${formatDate(b.start_date)} → ${formatDate(b.end_date)}`;
  const qty = isFlight ? `${b.quantity} passenger(s)` : `${b.quantity} room(s)`;
  const cancelled = b.status === "cancelled";
  return `
    <article class="card ${cancelled ? "is-cancelled" : ""}">
      <div class="card-head">
        <span class="badge">${isFlight ? "Flight" : "Hotel"}</span>
        <span class="status ${esc(b.status)}">${esc(b.status)}</span>
      </div>
      <h3>${esc(title)}</h3>
      <p class="muted">${esc(when)} · ${esc(qty)}</p>
      <div class="card-foot">
        <span class="price">${INR.format(b.total_price)}</span>
        <span class="ref">Ref <strong>${esc(b.reference)}</strong></span>
        ${cancelled ? "" : `<button class="btn danger" data-cancel="${esc(b.reference)}">Cancel</button>`}
      </div>
    </article>`;
}

async function loadBookings() {
  const email = $("#lookup-form").email.value.trim();
  const box = $("#booking-results");
  if (!email) {
    box.innerHTML = `<div class="empty">Enter the email you booked with to see your trips.</div>`;
    return;
  }
  box.innerHTML = `<p class="muted">Loading your bookings…</p>`;
  try {
    const data = await api(`/bookings?email=${encodeURIComponent(email)}`);
    localStorage.setItem("wl_email", email);
    box.innerHTML = data.results.length
      ? `<div class="cards">${data.results.map(renderBookingCard).join("")}</div>`
      : `<div class="empty">No bookings found for ${esc(email)} yet.</div>`;
  } catch (err) {
    box.innerHTML = `<p class="error">${esc(err.message)}</p>`;
  }
}

$("#booking-results").addEventListener("click", async (event) => {
  const btn = event.target.closest("[data-cancel]");
  if (!btn) return;
  const reference = btn.dataset.cancel;
  if (!confirm(`Cancel booking ${reference}? Its seats or rooms will be released.`)) return;

  btn.disabled = true;
  try {
    await api(`/bookings/${encodeURIComponent(reference)}/cancel`, {
      method: "POST",
      body: JSON.stringify({ email: $("#lookup-form").email.value.trim() }),
    });
    toast(`Booking ${reference} cancelled`);
    loadBookings();
  } catch (err) {
    toast(err.message, "error");
    btn.disabled = false;
  }
});

$("#lookup-form").addEventListener("submit", (event) => {
  event.preventDefault();
  loadBookings();
});

/* ---------- wiring ---------- */
// "Book" buttons are rendered dynamically, so listen at the document level.
document.addEventListener("click", (event) => {
  const btn = event.target.closest("[data-book]");
  if (btn) openBooking(btn.dataset.book, btn.dataset.id);
});

document.querySelectorAll(".tab").forEach((btn) =>
  btn.addEventListener("click", () => showTab(btn.dataset.tab)));

$("#flight-search").addEventListener("submit", (event) => {
  event.preventDefault();
  searchFlights();
});
$("#hotel-search").addEventListener("submit", (event) => {
  event.preventDefault();
  searchHotels();
});
// Reset fires before the inputs clear, so re-run the search on the next tick.
$("#flight-search").addEventListener("reset", () => setTimeout(searchFlights, 0));
$("#hotel-search").addEventListener("reset", () => setTimeout(searchHotels, 0));

async function loadDestinations() {
  try {
    const data = await api("/destinations");
    $("#airports").innerHTML = data.airports.map((c) => `<option value="${esc(c)}">`).join("");
    $("#cities").innerHTML = data.cities.map((c) => `<option value="${esc(c)}">`).join("");
  } catch {
    // Autocomplete is optional; the search still works without it.
  }
}

document.querySelectorAll('input[type="date"]').forEach((input) => (input.min = todayISO()));
$("#lookup-form").email.value = localStorage.getItem("wl_email") || "";
loadDestinations();
searchFlights();
searchHotels();
