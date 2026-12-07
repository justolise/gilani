import rootPackage from "../../../../package.json";

export const SITE_CONFIG = {
  name: "GilaniAI",
  version: rootPackage.version,
  tagline: "AI-Powered Tutoring & Study Support",
  description:
    "GilaniAI is an AI tutor for learners in Kenya across CBC, KCSE, IGCSE, TVET, college, university, and professional studies. Learners can explore concepts, study from personal notes, practise with quizzes, and organise their learning.",
  url: "https://gilaniai.site",
  appUrl: "https://app.gilaniai.site",
  loginUrl: "https://app.gilaniai.site/login",
  getStartedUrl: "https://app.gilaniai.site/login",
  apiBaseUrl: import.meta.env.PUBLIC_API_BASE_URL || "",
  defaultOgImage: "/icons/icon-512.png",
  business: {
    name: "GilaniAI",
    legalName: "Olise Studios",
    address: "Kahawa Wendani, Nairobi, Kenya",
    supportEmail: "support@gilaniai.site",
  },
} as const;
