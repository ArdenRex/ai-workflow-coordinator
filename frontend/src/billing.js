// B4: display helpers for the Billing page. The server decides the plan; these only turn its answer into plain words and guard the redirect.
export const BILLING_ERRORS = {
  billing_off: "Billing is not turned on for this service.",
  billing_not_configured: "Billing is not set up yet. Please contact support.",
  billing_provider_error: "The payment provider could not complete that. Please try again shortly.",
  billing_provider_unreachable: "The payment provider could not be reached. Please try again shortly.",
  already_subscribed: "This workspace already has a paid plan. Use Manage billing to change it.",
  no_subscription: "There is nothing to manage yet. Choose a plan first.",
};

export function dateText(iso) {
  const d = new Date(String(iso || ""));
  return Number.isNaN(d.getTime()) ? "" : d.toLocaleDateString("en-US", { year: "numeric", month: "long", day: "numeric", timeZone: "UTC" });
}

// Only an https link on a polar.sh host may take the browser away from this app.
export function safePaymentUrl(value) {
  try {
    const u = new URL(String(value));
    return u.protocol === "https:" && (u.hostname === "polar.sh" || u.hostname.endsWith(".polar.sh")) ? u.toString() : null;
  } catch { return null; }
}

// Plain words for what the server reported. Unknown answers are not guessed into a plan.
export function planState(view) {
  if (!view) return null;
  if (!view.enabled) return { tone: "ok", label: "Billing is off", detail: "This service does not charge for plans. Nothing to pay.", paid: false };
  if (view.plan === "paid") {
    const end = dateText(view.current_period_end);
    if (view.payment_problem) return { tone: "warn", label: "Paid plan: payment problem", detail: "The last payment did not go through. Update your card under Manage billing so the plan is not lost.", paid: true };
    if (view.cancel_at_period_end) return { tone: "warn", label: "Paid plan: ending", detail: end ? `It will not renew. You keep it until ${end}.` : "It will not renew.", paid: true };
    return { tone: "ok", label: "Paid plan", detail: end ? `Renews on ${end}.` : "Active.", paid: true };
  }
  if (view.plan === "free") return { tone: "ok", label: "Free plan", detail: "Upgrade for a larger monthly AI allowance.", paid: false };
  return null;
}

// One place that leaves the app, so tests can observe it.
export const navigate = (url) => window.location.assign(url);
