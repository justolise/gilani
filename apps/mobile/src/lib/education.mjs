export const EDUCATION_LEVELS = [
  {
    id: "primary",
    label: "Primary / Elementary",
    curricula: [
      { id: "CBC", label: "CBC", desc: "Kenya Competency-Based Curriculum" },
      {
        id: "CBE",
        label: "CBE Framework",
        desc: "Competency-Based Education; specify the pathway and learning stage",
      },
      {
        id: "British Primary",
        label: "British Primary",
        desc: "Cambridge Primary / UK Key Stages 1–2",
      },
      { id: "American K-5", label: "American Elementary", desc: "US K-5 Common Core" },
      { id: "IB PYP", label: "IB PYP", desc: "International Baccalaureate Primary Years" },
    ],
    classSuggestions: [
      "Grade 1",
      "Grade 2",
      "Grade 3",
      "Grade 4",
      "Grade 5",
      "Grade 6",
      "Standard 7",
      "Standard 8",
    ],
    classPlaceholder: "e.g. Grade 5, Class 6, Year 4",
  },
  {
    id: "junior_secondary",
    label: "Junior / Middle School",
    curricula: [
      { id: "CBC", label: "CBC (JSS)", desc: "Junior Secondary School" },
      {
        id: "CBE",
        label: "CBE Framework",
        desc: "Competency-Based Education; specify the pathway and learning stage",
      },
      { id: "IGCSE", label: "Cambridge Lower", desc: "Lower Secondary / Checkpoint" },
      { id: "IB MYP", label: "IB MYP", desc: "Middle Years Programme" },
      { id: "American Middle", label: "American Middle", desc: "Grades 6–8" },
    ],
    classSuggestions: ["Grade 7", "Grade 8", "Grade 9", "Year 7", "Year 8", "Year 9"],
    classPlaceholder: "e.g. Grade 8, Year 8",
  },
  {
    id: "secondary",
    label: "Secondary / High School",
    curricula: [
      { id: "KCSE", label: "KCSE", desc: "Kenya Certificate of Secondary Education" },
      { id: "CBC", label: "CBC (Senior)", desc: "Senior Secondary Pathways" },
      {
        id: "CBE",
        label: "CBE Framework",
        desc: "Competency-Based Education; specify the pathway and learning stage",
      },
      { id: "IGCSE", label: "IGCSE", desc: "Cambridge / Edexcel O-Level" },
      { id: "A-Level", label: "A-Level", desc: "Cambridge International AS & A-Level" },
      { id: "IB", label: "IB Diploma", desc: "International Baccalaureate DP" },
      { id: "NECTA", label: "NECTA", desc: "Tanzania CSEE / ACSEE" },
      { id: "UNEB", label: "UNEB", desc: "Uganda UCE / UACE" },
      { id: "AP", label: "AP / SAT", desc: "US High School / College Board" },
    ],
    classSuggestions: [
      "Form 1",
      "Form 2",
      "Form 3",
      "Form 4",
      "Grade 10",
      "Grade 11",
      "Grade 12",
      "Year 10",
      "Year 11",
      "Year 12",
      "Year 13",
    ],
    classPlaceholder: "e.g. Form 3, Grade 11, Year 12",
  },
  {
    id: "tvet",
    label: "TVET / Polytechnic",
    curricula: [
      { id: "KNEC TVET", label: "KNEC (TVET)", desc: "Artisan, Craft & Diploma Courses" },
      { id: "CDACC", label: "CBET / CDACC", desc: "Competency-Based Education & Training" },
      { id: "KASNEB", label: "KASNEB", desc: "CPA, ATD, CS, CIFA" },
      {
        id: "City & Guilds",
        label: "City & Guilds",
        desc: "Technical & Vocational Qualifications",
      },
    ],
    classSuggestions: [
      "Artisan",
      "Craft Certificate",
      "Module I",
      "Module II",
      "Module III",
      "Diploma Year 1",
      "Diploma Year 2",
      "Diploma Year 3",
    ],
    classPlaceholder: "e.g. Module II, Diploma Year 1",
  },
  {
    id: "college",
    label: "College / Certificate / Diploma",
    curricula: [
      {
        id: "College",
        label: "College Programme",
        desc: "Certificate or diploma; specify institution, awarding body and course unit",
      },
    ],
    classSuggestions: [
      "Certificate Year 1",
      "Certificate Year 2",
      "Diploma Year 1",
      "Diploma Year 2",
      "Diploma Year 3",
      "Semester 1",
      "Semester 2",
    ],
    classPlaceholder: "e.g. Diploma Year 2, Business Management",
  },
  {
    id: "university",
    label: "University / Undergraduate",
    curricula: [
      { id: "University", label: "University / Degree", desc: "Bachelor's Degree Program" },
      { id: "Engineering", label: "Engineering & Tech", desc: "BSc / BEng / Computer Science" },
      {
        id: "Medicine & Health",
        label: "Medicine & Health",
        desc: "MBChB, Nursing, Pharmacy, Public Health",
      },
      {
        id: "Business & Law",
        label: "Business, Econ & Law",
        desc: "BCom, Economics, LLB, Finance",
      },
    ],
    classSuggestions: [
      "Year 1",
      "Year 2",
      "Year 3",
      "Year 4",
      "Year 5",
      "Year 6",
      "Semester 1",
      "Semester 2",
    ],
    classPlaceholder: "e.g. Year 2 Sem 1, BSc CS Year 3",
  },
  {
    id: "postgraduate",
    label: "Postgraduate & Research",
    curricula: [
      { id: "Masters", label: "Masters (MSc / MA / MBA)", desc: "Graduate Coursework & Thesis" },
      { id: "PhD", label: "Doctorate (PhD)", desc: "Doctoral Research & Seminars" },
      { id: "Postgrad Diploma", label: "Postgraduate Diploma", desc: "PGDE / Specialist Diploma" },
    ],
    classSuggestions: ["Masters Year 1", "Masters Year 2", "PhD Candidate", "Research / Thesis"],
    classPlaceholder: "e.g. MSc Data Science Year 1",
  },
  {
    id: "professional",
    label: "Professional & Lifelong Learning",
    curricula: [
      {
        id: "Professional Cert",
        label: "Professional Exam",
        desc: "CPA, ACCA, CFA, AWS, PMP, Bar",
      },
      { id: "General", label: "Self-Study / General", desc: "Independent or Open Learning" },
    ],
    classSuggestions: ["Foundation", "Intermediate", "Advanced", "Exam Prep"],
    classPlaceholder: "e.g. CPA Section 4, AWS Solutions Architect",
  },
];

export const ALL_PRESET_CURRICULA = Array.from(
  new Map(EDUCATION_LEVELS.flatMap((lvl) => lvl.curricula).map((c) => [c.id, c])).values(),
);

export function inferLevelFromCurriculum(curriculum, gradeLevel) {
  if (!curriculum) return "secondary";

  const normalizedCurriculum = curriculum.trim().toLowerCase();
  const normalizedGrade = (gradeLevel ?? "").trim().toLowerCase();

  if (normalizedCurriculum === "knec kcse") return "secondary";

  if (normalizedCurriculum === "cbc" || normalizedCurriculum === "cbe") {
    const gradeNumber = normalizedGrade.match(/(?:grade|standard|class)\s*(\d+)/)?.[1];
    const formNumber = normalizedGrade.match(/form\s*(\d+)/)?.[1];
    const stageNumber = Number(gradeNumber ?? formNumber ?? 0);
    if (stageNumber >= 7 && stageNumber <= 9) return "junior_secondary";
    if (stageNumber >= 10 || formNumber) return "secondary";
    return "primary";
  }

  const match = EDUCATION_LEVELS.find((level) =>
    level.curricula.some((option) => option.id.toLowerCase() === normalizedCurriculum),
  );
  return match?.id ?? "university";
}


export const ALL_PRESET_CLASSES = Array.from(
  new Set(EDUCATION_LEVELS.flatMap((level) => level.classSuggestions)),
);

export function isPresetCurriculum(value) {
  return !value || ALL_PRESET_CURRICULA.some((curriculum) => curriculum.id === value);
}

export function isPresetClass(value) {
  return !value || ALL_PRESET_CLASSES.includes(value);
}
