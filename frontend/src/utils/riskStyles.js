export const RISK_STYLES = {
  Low: {
    badge: "bg-emerald-500/15 text-emerald-300 ring-1 ring-inset ring-emerald-400/30",
    dot: "bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.75)]",
    bar: "bg-gradient-to-r from-emerald-500 to-teal-400",
    hex: "#34d399",
    hoverBorderAccent: "hover:border-l-emerald-400",
    pillActive: "bg-emerald-500/20 text-emerald-200 ring-1 ring-emerald-400/50 shadow-sm",
  },
  Medium: {
    badge: "bg-amber-500/15 text-amber-300 ring-1 ring-inset ring-amber-400/30",
    dot: "bg-amber-400 shadow-[0_0_8px_rgba(251,191,36,0.75)]",
    bar: "bg-gradient-to-r from-amber-500 to-yellow-400",
    hex: "#fbbf24",
    hoverBorderAccent: "hover:border-l-amber-400",
    pillActive: "bg-amber-500/20 text-amber-200 ring-1 ring-amber-400/50 shadow-sm",
  },
  High: {
    badge: "bg-orange-500/15 text-orange-300 ring-1 ring-inset ring-orange-400/30",
    dot: "bg-orange-400 shadow-[0_0_8px_rgba(251,146,60,0.75)]",
    bar: "bg-gradient-to-r from-orange-500 to-amber-400",
    hex: "#fb923c",
    hoverBorderAccent: "hover:border-l-orange-400",
    pillActive: "bg-orange-500/20 text-orange-200 ring-1 ring-orange-400/50 shadow-sm",
  },
  Critical: {
    badge: "bg-rose-500/15 text-rose-300 ring-1 ring-inset ring-rose-400/30",
    dot: "bg-rose-500 shadow-[0_0_10px_rgba(244,63,94,0.85)]",
    bar: "bg-gradient-to-r from-rose-600 to-pink-500",
    hex: "#fb7185",
    hoverBorderAccent: "hover:border-l-rose-500",
    pillActive: "bg-rose-500/20 text-rose-200 ring-1 ring-rose-400/50 shadow-sm",
  },
};

export const ACTION_META = {
  auto_approve: {
    label: "Auto Approve",
    style: "bg-emerald-500/10 text-emerald-300 ring-1 ring-inset ring-emerald-500/25",
  },
  otp_verification: {
    label: "OTP Verification",
    style: "bg-amber-500/10 text-amber-300 ring-1 ring-inset ring-amber-500/25",
  },
  analyst_review: {
    label: "Analyst Review",
    style: "bg-orange-500/10 text-orange-300 ring-1 ring-inset ring-orange-500/25",
  },
  freeze_account: {
    label: "Freeze Account",
    style: "bg-rose-500/10 text-rose-300 ring-1 ring-inset ring-rose-500/25",
  },
};

// Amounts are in US dollars (the model was trained on a USD dataset).
export function formatAmount(value) {
  return Number(value || 0).toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
  });
}

export function getRiskStyle(level) {
  return (
    RISK_STYLES[level] || {
      badge: "bg-slate-800 text-slate-300 ring-1 ring-inset ring-slate-700",
      dot: "bg-slate-400",
      bar: "bg-slate-500",
      hex: "#94a3b8",
      hoverBorderAccent: "hover:border-l-slate-400",
      pillActive: "bg-slate-800 text-white ring-1 ring-slate-600",
    }
  );
}

export const REVIEW_META = {
  fraud: {
    label: "Fraud",
    style: "bg-rose-500/15 text-rose-300 ring-1 ring-inset ring-rose-400/30",
    dot: "bg-rose-400",
  },
  genuine: {
    label: "Genuine",
    style: "bg-emerald-500/15 text-emerald-300 ring-1 ring-inset ring-emerald-400/30",
    dot: "bg-emerald-400",
  },
};

export function getReviewMeta(reviewLabel) {
  return (
    REVIEW_META[reviewLabel] || {
      label: "Pending",
      style: "bg-slate-800/90 text-slate-300 ring-1 ring-inset ring-slate-700",
      dot: "bg-slate-400",
    }
  );
}

export function getActionMeta(action) {
  return (
    ACTION_META[action] || {
      label: action || "Unknown",
      style: "bg-slate-800 text-slate-300 ring-1 ring-inset ring-slate-700",
    }
  );
}
