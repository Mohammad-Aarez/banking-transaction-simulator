const currency = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
let state = { accounts: [], transactions: [] };
let action = "transfer";
let toastTimer;
const $ = (selector) => document.querySelector(selector);
const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (character) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[character]));
const formatMoney = (cents) => currency.format((Number(cents) || 0) / 100);

function toast(message, error = false) {
  const element = $("#toast");
  element.textContent = message;
  element.classList.toggle("error", error);
  element.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => element.classList.remove("show"), 3200);
}

async function request(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "The request could not be completed.");
  return data;
}

async function refresh() {
  state = await request("/api/dashboard");
  render();
}

function renderAccounts() {
  $("#account-list").innerHTML = state.accounts.map((account, index) =>
    '<article class="account-card">' +
      '<div class="account-card-top"><span class="account-symbol" aria-hidden="true">' +
      (account.kind === "Savings" ? "◒" : "▤") + '</span><span>' + escapeHtml(account.kind) + '</span></div>' +
      '<h3 class="account-name" title="' + escapeHtml(account.name) + '">' + escapeHtml(account.name) + '</h3>' +
      '<div class="account-number">DEMO •••• ' + String(index + 1).padStart(4, "0") + '</div>' +
      '<div class="account-balance">' + formatMoney(account.balanceCents) + '</div></article>'
  ).join("");

  const previousSource = $("#account-select").value;
  const previousTarget = $("#to-account-select").value;
  const options = state.accounts.map((account) =>
    '<option value="' + escapeHtml(account.id) + '">' + escapeHtml(account.name) + ' · ' +
    escapeHtml(account.kind) + ' · ' + formatMoney(account.balanceCents) + '</option>'
  ).join("");
  $("#account-select").innerHTML = options;
  $("#to-account-select").innerHTML = options;
  if (state.accounts.some((account) => account.id === previousSource)) $("#account-select").value = previousSource;
  if (state.accounts.some((account) => account.id === previousTarget)) $("#to-account-select").value = previousTarget;
  $("#account-count").textContent = String(state.accounts.length).padStart(2, "0");
  $("#total-balance").textContent = formatMoney(state.accounts.reduce((sum, account) => sum + account.balanceCents, 0));
}

function transactionSummary(transaction) {
  if (transaction.kind === "deposit") return { title: "Deposit", account: transaction.toName, sign: "+", icon: "↓", outflow: false };
  if (transaction.kind === "withdrawal") return { title: "Withdrawal", account: transaction.fromName, sign: "−", icon: "↑", outflow: true };
  return { title: "Account transfer", account: transaction.fromName + " → " + transaction.toName, sign: "↔", icon: "⇄", outflow: false };
}

function renderTransactions() {
  const query = $("#activity-search").value.trim().toLowerCase();
  const filtered = state.transactions.filter((transaction) =>
    [transaction.kind, transaction.fromName, transaction.toName, transaction.note]
      .filter(Boolean).join(" ").toLowerCase().includes(query)
  );
  $("#activity-count").textContent = String(state.transactions.length).padStart(2, "0");
  $("#empty-state").classList.toggle("hidden", filtered.length > 0);
  $("#transaction-list").classList.toggle("hidden", filtered.length === 0);
  $("#transaction-list").innerHTML = filtered.map((transaction) => {
    const summary = transactionSummary(transaction);
    const date = new Date(transaction.createdAt);
    const dateText = Number.isNaN(date.valueOf()) ? "Just now" : date.toLocaleString([], {
      month: "short", day: "numeric", hour: "numeric", minute: "2-digit",
    });
    const note = transaction.note ? " · " + escapeHtml(transaction.note) : "";
    return '<article class="transaction-row">' +
      '<div class="transaction-main"><span class="transaction-icon ' + transaction.kind + '" aria-hidden="true">' +
      summary.icon + '</span><span><strong class="transaction-title">' + summary.title + note +
      '</strong><small class="transaction-date">' + dateText + '</small></span></div>' +
      '<span class="transaction-account">' + escapeHtml(summary.account || "—") + '</span>' +
      '<span class="transaction-amount ' + (summary.outflow ? "outflow" : "") + '">' +
      summary.sign + " " + formatMoney(transaction.amountCents) + '</span></article>';
  }).join("");
}

function updateActionFields() {
  const transfer = action === "transfer";
  $("#to-account-row").classList.toggle("hidden", !transfer);
  $("#account-label").textContent = transfer ? "From account" : "Account";
  const target = $("#to-account-select");
  const sourceId = $("#account-select").value;
  for (const option of target.options) option.disabled = transfer && option.value === sourceId;
  if (transfer && target.value === sourceId) {
    const next = [...target.options].find((option) => !option.disabled);
    if (next) target.value = next.value;
  }
  document.querySelectorAll(".action-tab").forEach((tab) => {
    const selected = tab.dataset.action === action;
    tab.classList.toggle("active", selected);
    tab.setAttribute("aria-selected", String(selected));
  });
}

function render() {
  renderAccounts();
  renderTransactions();
  const hasAccounts = state.accounts.length > 0;
  $("#transaction-form").querySelectorAll("select, input, button").forEach((control) => {
    control.disabled = !hasAccounts;
  });
  updateActionFields();
}

document.querySelectorAll(".action-tab").forEach((tab) => {
  tab.addEventListener("click", () => {
    action = tab.dataset.action;
    updateActionFields();
    const button = $("#submit-button");
    const label = action === "transfer" ? "Review transfer" : action === "deposit" ? "Record deposit" : "Record withdrawal";
    button.innerHTML = label + ' <span aria-hidden="true">→</span>';
  });
});

$("#account-select").addEventListener("change", updateActionFields);
$("#activity-search").addEventListener("input", renderTransactions);

$("#transaction-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const accountId = $("#account-select").value;
  const amount = $("#amount-input").value;
  const note = $("#note-input").value.trim();
  const body = action === "transfer"
    ? { fromAccountId: accountId, toAccountId: $("#to-account-select").value, amount, note }
    : { accountId, amount, note };
  const submit = $("#submit-button");
  submit.disabled = true;
  try {
    await request("/api/" + action, { method: "POST", body: JSON.stringify(body) });
    $("#transaction-form").reset();
    toast(action === "transfer" ? "Transfer completed and recorded." :
      (action === "deposit" ? "Deposit recorded." : "Withdrawal recorded."));
    await refresh();
  } catch (error) {
    toast(error.message, true);
  } finally {
    submit.disabled = false;
  }
});

$("#new-account-toggle").addEventListener("click", () => {
  const form = $("#new-account-form");
  form.classList.toggle("hidden");
  if (!form.classList.contains("hidden")) $("#new-account-name").focus();
});

$("#new-account-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const name = $("#new-account-name").value.trim();
  const kind = $("#new-account-kind").value;
  try {
    await request("/api/accounts", { method: "POST", body: JSON.stringify({ name, kind }) });
    $("#new-account-form").reset();
    $("#new-account-form").classList.add("hidden");
    toast(kind + " account opened for " + name + ".");
    await refresh();
  } catch (error) {
    toast(error.message, true);
  }
});

refresh().catch((error) => toast("Could not load the demo ledger: " + error.message, true));