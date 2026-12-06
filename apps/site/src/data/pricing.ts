export interface PublicPlan {
  id: "free" | "pro";
  label: string;
  priceLabel: string;
  periodLabel: string;
  description: string;
  features: string[];
  highlighted?: boolean;
}

export const PUBLIC_PLANS: PublicPlan[] = [
  {
    id: "free",
    label: "Free Plan",
    priceLabel: "KES 0",
    periodLabel: "Free to start",
    description: "Daily starter access for guided AI tutoring, quizzes, notes, and study planning.",
    features: [
      "10 AI tutor messages per day",
      "2 quiz generations per day",
      "2 study plans per day",
      "2 note uploads per day",
      "Standard PDF & Word exports",
    ],
  },
  {
    id: "pro",
    label: "Pro Plan",
    priceLabel: "KES 500",
    periodLabel: "per month",
    description: "Higher daily limits for active revision, exam prep, and document-grounded study.",
    highlighted: true,
    features: [
      "50 AI tutor messages per day",
      "10 quiz generations per day",
      "10 study plans per day",
      "5 AI note summaries per day",
      "Priority response speed",
      "Up to 15 questions per quiz (all difficulties)",
    ],
  },
];

export const TOKEN_TOPUP_INFO = {
  rateLabel: "KES 1 = 1,000 tokens",
  minTopupLabel: "Minimum top-up: KES 10",
  paymentMethod: "M-Pesa STK Push",
  resetNote: "Daily quotas reset at midnight East Africa Time (EAT, UTC+3).",
} as const;
