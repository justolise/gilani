export interface EducationCurriculumOption {
  id: string;
  label: string;
  desc: string;
}
export interface EducationLevelOption {
  id: string;
  label: string;
  curricula: EducationCurriculumOption[];
  classSuggestions: string[];
  classPlaceholder: string;
}
export const EDUCATION_LEVELS: EducationLevelOption[];
export const ALL_PRESET_CURRICULA: EducationCurriculumOption[];
export const ALL_PRESET_CLASSES: string[];
export function inferLevelFromCurriculum(
  curriculum?: string | null,
  gradeLevel?: string | null,
): string;
export function isPresetCurriculum(value?: string | null): boolean;
export function isPresetClass(value?: string | null): boolean;
