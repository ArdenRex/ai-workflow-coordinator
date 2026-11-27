// B1: the text of the Privacy Policy and Terms of Service, as data, built from the legal config. A section is { id, title, body } where
// body is a list of paragraphs (strings) or { list: [...] } bullet lists. Statements here describe what the product really does; when a
// feature changes what is stored or shared, change the text with it. This is a working draft for a lawyer to review, not legal advice.
import { LEGAL } from "./config";

export const contactLine = (L = LEGAL) => (L.email ? `Email ${L.email}` : "Use the support contact shown on our website") + (L.website ? ` or visit ${L.website}.` : ".");

export function privacySections(L = LEGAL) {
  const s = [
    { id: "who", title: "1. Who we are and what this covers", body: [
      `${L.company} ("we", "us") provides ${L.product} (the "Service"): a workspace where a business connects its own software and asks an AI to understand, plan and carry out work under permissions, policies and human approvals. This policy explains what personal and business information we handle, why, and the choices you have.`,
      "It covers people who use the Service on behalf of a business (the usual case) and visitors to our site. The business that owns a workspace decides who is in it and what is connected to it." ] },
    { id: "collect", title: "2. Information we handle", body: [
      { list: [
        "Account details: your email address, your name if you give one, and your password, which we keep only as a one-way hash.",
        "Workspace and team details: workspace names, who belongs to each workspace and their role.",
        "Connections: the credentials you provide so the Service can reach your other tools (for example Google, Slack, HubSpot or Asana). They are stored encrypted and used only to do what you or your policies allow.",
        "Work you give the AI: goals you type, notes and documents you add as business knowledge (stored as plain text so they can be searched), and settings such as autonomy rules and recurring tasks. The text of a goal you type for a plan is not saved by us after the plan is prepared; the plan's state, timing and the output of its steps are.",
        "Information from connected tools: when a task reads from a connected tool (mail, calendar, CRM, chat, project tools), the Service fetches what that task needs and keeps the output of the run for the person who started it.",
        "Activity and security records: what was requested, approved, run or refused, by whom and when, plus sign-in events with the time and the network (IP) address they came from.",
        "AI usage counts: for each workspace and day, how many AI requests were made and how many tokens they used, so monthly limits can be applied. These are counts only; the text of requests and answers is not part of them.",
        "Operational logs: our servers keep logs such as errors and request timing. We work to keep secrets and message content out of them." ] } ] },
    { id: "use", title: "3. How we use it", body: [
      "To run the Service: authenticate you, enforce roles and approvals, carry out tasks you ask for, keep an audit trail, show you results and notifications, and fix problems. To keep the Service safe: detect abuse, protect accounts and investigate incidents. To meet legal duties. To improve reliability and usability using aggregate operational data.",
      "We do not sell your information, and we do not train our own AI models on your business data." ] },
    { id: "ai", title: "4. AI processing", body: [
      "To prepare a plan or an answer, the Service sends the text of your request and the information needed for it (for example items from your business knowledge or data read from a connected tool) to an AI model provider. A workspace administrator may supply the workspace's own provider key; in that case requests go to that provider under the workspace's own arrangement with it.",
      "AI output can be incomplete or wrong. Actions with real effects follow your permissions, policies and approvals, and you stay responsible for what you approve or authorise." ] },
    { id: "share", title: "5. Who we share it with", body: [
      { list: [
        "Service providers that host and operate the Service for us, such as hosting, database and AI model providers, who may handle information only to provide their service to us.",
        "Our email provider, which delivers account emails such as password resets and receives your email address and the message.",
        "The tools you connect: when you ask the Service to act in them, it sends them what is needed and receives their response.",
        ...(L.billing ? ["Polar (polar.sh), our payment provider, which handles subscription payments and receives your workspace identifier and the email of the person who starts checkout. We do not receive or store your card details; we keep only the plan status and renewal date."] : []),
        "Authorities or advisers where the law requires it or to protect rights and safety, limited to what is needed." ] } ] },
    { id: "google", title: "6. Data from Google and other connected services", body: [
      "Our use and transfer of information received from Google APIs adheres to the Google API Services User Data Policy, including the Limited Use requirements. We use Google data only to provide the features you ask for, do not use it for advertising, and do not allow people to read it except as you direct, for security, to comply with law, or in aggregated and anonymised form.",
      "Data from Slack, HubSpot, Asana and other connected services is likewise used only to provide the features you request." ] },
    { id: "security", title: "7. Security", body: [
      "Connection credentials are encrypted at rest. Each workspace's data is separated from every other workspace's, access is limited by role, risky actions wait for approval, and sensitive actions are recorded in an audit trail. No system is perfectly secure, so please use a strong, unique password and tell us promptly if you suspect misuse." ] },
    { id: "keep", title: "8. How long we keep it", body: [
      "We keep information while your account or workspace is active. Members can remove notes and documents they have added, and administrators can disconnect tools, which wipes the stored credential.",
      "You can delete your account yourself from the Account page. Your email, name and password are removed, your sign-in is closed everywhere, and your private notes and sign-in records are deleted. Records of work done in a workspace (such as approvals and activity) stay with that workspace's history and no longer identify you. A workspace owner can delete the whole workspace from the same page, which erases everything in it for every member. Backups age out on their normal cycle, and we may keep limited information where the law requires it or to resolve disputes." ] },
    { id: "rights", title: "9. Your choices and rights", body: [
      `Depending on where you live you may have the right to access, correct, export or delete your personal information, and to object to or restrict some uses. You can download a copy of your data and delete your account on the Account page, and workspace owners can download or delete the workspace's data there too. For anything else, or to ask a question, contact us: ${contactLine(L)}` ] },
    { id: "storage", title: "10. Cookies and browser storage", body: [
      "We do not use advertising or tracking cookies. Your browser stores a few things on your own device so the app works: your sign-in session (for the tab, or for up to 30 days if you choose Remember me), the workspace you last used, your colour theme, which notifications you have read, and which tips you have hidden." ] },
    { id: "children", title: "11. Children", body: [ "The Service is for businesses and is not directed to anyone under 18." ] },
    { id: "transfers", title: "12. Where information is processed", body: [ "Our providers may process information in countries other than yours. Where the law requires safeguards for such transfers, we use them." ] },
    { id: "changes", title: "13. Changes", body: [ "We may update this policy. We will change the date at the top and, for material changes, tell you in the app or by email." ] },
    { id: "contact", title: "14. Contact", body: [ `${L.company}. ${contactLine(L)}` ] },
  ];
  return s;
}

export function termsSections(L = LEGAL) {
  const s = [
    { id: "agree", title: "1. Agreement", body: [
      `These terms are between you and ${L.company} ("we", "us") and govern your use of ${L.product} (the "Service"). By creating an account or using the Service you agree to them and to our Privacy Policy. If you use the Service for a business, you confirm you have authority to bind that business, and "you" includes it. You must be at least 18.` ] },
    { id: "service", title: "2. The Service", body: [
      "The Service lets you connect your business software, give goals to an AI, and have authorised work carried out through controlled tools, with permissions, policies, approvals and an audit trail. Features may change, and some may be limited by your plan or role." ] },
    { id: "accounts", title: "3. Accounts and workspaces", body: [
      "Keep your sign-in details secret and tell us promptly about misuse. Workspace owners and administrators decide who joins, what role they have and what is connected, and are responsible for those choices. You are responsible for activity under your account." ] },
    { id: "connected", title: "4. Connected systems", body: [
      "You confirm you are allowed to connect each system and let the Service act in it. Those systems' own terms still apply to you. You can disconnect a system at any time." ] },
    { id: "ai", title: "5. AI output and your responsibility", body: [
      "AI output can be incomplete, outdated or wrong. Review it before relying on it. Approvals, autonomy levels and policies you set decide what the AI may do without asking; you are responsible for actions you approve and for actions you authorise through your settings. Do not use the Service as the only safeguard for decisions with legal, medical, financial or safety consequences." ] },
    { id: "use", title: "6. Acceptable use", body: [
      "You will not:",
      { list: [
        "break the law, or use the Service to harm, harass, deceive or send unwanted messages to others;",
        "try to get around permissions, approvals, limits or workspace separation, or to reach another workspace's data;",
        "probe, overload or disrupt the Service, or introduce malware;",
        "store passwords, keys or other secrets in notes or documents;",
        "resell or share access in a way that breaks these terms." ] } ] },
    { id: "data", title: "7. Your data", body: [
      "You keep ownership of your data and of what you connect. You give us the permission needed to host, process and display it to provide the Service to you, as described in the Privacy Policy. We do not claim ownership of your content." ] },
  ];
  if (L.billing) s.push({ id: "pay", title: "8. Subscriptions and payments", body: [
    "Paid plans are billed in advance through our payment provider and renew until cancelled. You can cancel any time; access continues to the end of the period already paid unless these terms say otherwise. Fees already paid are not refunded except where the law requires or we say so in writing. We may change prices with notice before your next renewal. Taxes may apply." ] });
  const n = (k) => (L.billing ? k + 1 : k);
  s.push(
    { id: "avail", title: `${n(8)}. Availability and changes`, body: [ "We aim for a reliable Service but do not promise it will always be available or error-free. We may change or retire features, giving notice where reasonable." ] },
    { id: "end", title: `${n(9)}. Suspension and ending`, body: [ "You may stop using the Service at any time. We may suspend or end access if you break these terms, put the Service or others at risk, or where the law requires. Sections that by nature should survive (such as ownership, disclaimers and liability) do." ] },
    { id: "ip", title: `${n(10)}. Our rights`, body: [ `The Service, its software and branding belong to ${L.company} and its licensors. You get a limited, non-exclusive, non-transferable right to use the Service under these terms.` ] },
    { id: "warranty", title: `${n(11)}. No warranty`, body: [ "The Service is provided \"as is\" and \"as available\". To the extent the law allows, we disclaim all warranties, including fitness for a particular purpose and non-infringement." ] },
    { id: "liability", title: `${n(12)}. Limit of liability`, body: [ "To the extent the law allows, we are not liable for indirect, incidental, special or consequential loss, or for lost profits, revenue or data, and our total liability for any claim is limited to the amount you paid us in the 12 months before it arose. Nothing here limits liability that cannot be limited by law." ] },
    { id: "law", title: `${n(13)}. Governing law`, body: [ `These terms are governed by the laws of ${L.law}, and its courts have jurisdiction, subject to any mandatory rights you have where you live.` ] },
    { id: "changes", title: `${n(14)}. Changes to these terms`, body: [ "We may update these terms. We will change the date at the top and, for material changes, tell you in the app or by email. Continuing to use the Service after a change means you accept it." ] },
    { id: "contact", title: `${n(15)}. Contact`, body: [ `${L.company}. ${contactLine(L)}` ] },
  );
  return s;
}

export const DOCS = {
  privacy: { title: "Privacy Policy", sections: privacySections },
  terms: { title: "Terms of Service", sections: termsSections },
};
