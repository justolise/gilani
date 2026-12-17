export interface FaqItem {
  q: string;
  a: string;
}

export interface FaqCategory {
  category: string;
  items: FaqItem[];
}

export const FAQ_CATEGORIES: FaqCategory[] = [
  {
    category: "Getting Started",
    items: [
      {
        q: "What is GilaniAI?",
        a: "GilaniAI is an AI-powered tutoring and study-support platform. It combines guided Socratic AI tutoring, personal note uploads with retrieval, quiz generation, study planning, and optional teacher escalation.",
      },
      {
        q: "Who is GilaniAI built for?",
        a: "GilaniAI is designed for learners in Kenya across CBC, CBE, KCSE, IGCSE, TVET, college, university, and professional studies. It provides general AI tutoring and can use your uploaded notes as context. The depth of curriculum- or programme-specific coverage depends on the subject and learning materials available.",
      },
      {
        q: "How do I create an account and sign in?",
        a: "Click Get Started or Sign In to open the learning application. You can sign in passwordlessly using a 6-digit one-time passcode (OTP) via email or SMS, or via Google OAuth.",
      },
      {
        q: "Can I use GilaniAI on mobile?",
        a: "Yes. The learning application is mobile-first, works as a Progressive Web App (PWA), and supports Android via Capacitor.",
      },
    ],
  },
  {
    category: "AI Tutor & Learning",
    items: [
      {
        q: "How does the AI tutor teach?",
        a: "You can customize your tutor tone, teaching style (Socratic, step-by-step explanations, or inquiry-based), and explanation depth in Settings. The tutor renders math (LaTeX), chemistry (mhchem), code, and diagrams.",
      },
      {
        q: "Can the AI make mistakes?",
        a: "Yes. Like all AI systems, responses can contain mistakes. Always verify critical calculations, definitions, and exam answers against your official textbooks or with a qualified teacher.",
      },
      {
        q: "What is Teacher Review / Escalation?",
        a: "If you get stuck or want human confirmation on a study conversation, you can escalate that session to a verified teacher for written review.",
      },
    ],
  },
  {
    category: "Notes, Quizzes & Study Planner",
    items: [
      {
        q: "How do personal notes work?",
        a: "You can upload PDF, DOCX, TXT, or Markdown study materials. Your private notes are chunked, summarized, and indexed so the AI tutor can ground answers in your own study materials.",
      },
      {
        q: "How are quizzes scored?",
        a: "Quizzes are generated with multiple-choice questions, explanations, and difficulty levels, and are scored authoritatively on the backend to identify weak topics for revision.",
      },
      {
        q: "Are my uploaded notes private?",
        a: "Yes. Personal notes are scoped strictly to your account and are not shared with other learners.",
      },
    ],
  },
  {
    category: "Pricing & Payments",
    items: [
      {
        q: "Is GilaniAI free to start?",
        a: "Yes. The Free Plan costs KES 0 and includes 10 AI tutor messages, 2 quizzes, 2 study plans, and 2 note uploads per day, resetting at midnight EAT (UTC+3).",
      },
      {
        q: "How do Pro plans and token top-ups work?",
        a: "The Pro Plan is KES 500/month with higher daily quotas (50 messages, 10 quizzes, 10 planners, 5 note summaries). You can also purchase one-time token top-ups at KES 1 = 1,000 tokens (minimum KES 10) via M-Pesa.",
      },
      {
        q: "How do I check my subscription or payment status?",
        a: "Sign in to the learning application and open Subscription & Payments to view your active plan, token balance, and payment history.",
      },
    ],
  },
  {
    category: "Privacy & Accounts",
    items: [
      {
        q: "How do I export my data or delete my account?",
        a: "Inside Settings in the learning application, you can download a JSON export of your personal data or request permanent account deletion confirmed via OTP.",
      },
    ],
  },
];
