// B1: who the legal pages speak for. Everything here comes from build-time settings (REACT_APP_*) so nothing company-specific is
// hard-coded in the text. Set them in the frontend host (Vercel) and rebuild. See frontend/README.md.
const env = process.env;
export const LEGAL = {
  company: env.REACT_APP_COMPANY_NAME || "Aceden Group",
  product: env.REACT_APP_PRODUCT_NAME || "ACEDEN AI OS",
  email: env.REACT_APP_SUPPORT_EMAIL || "",
  website: env.REACT_APP_COMPANY_URL || "",
  law: env.REACT_APP_GOVERNING_LAW || "Pakistan",
  updated: env.REACT_APP_LEGAL_UPDATED || "18 November 2026",
  billing: env.REACT_APP_BILLING_ENABLED === "true",   // payment sections appear only when billing is really switched on
};

// Things a real launch must not leave empty. The pages show these only outside production, so a developer notices.
export const legalProblems = (L = LEGAL) => [!L.email && "REACT_APP_SUPPORT_EMAIL is not set: the policy has no contact address."].filter(Boolean);
