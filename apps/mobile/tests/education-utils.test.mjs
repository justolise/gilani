import assert from "node:assert/strict";
import test from "node:test";
import {
  ALL_PRESET_CLASSES,
  ALL_PRESET_CURRICULA,
  EDUCATION_LEVELS,
  inferLevelFromCurriculum,
  isPresetClass,
  isPresetCurriculum,
} from "../src/lib/education.mjs";

test("education levels expose curriculum and class choices for all learner stages", () => {
  assert.ok(EDUCATION_LEVELS.length >= 8);
  assert.ok(ALL_PRESET_CURRICULA.some((item) => item.id === "KCSE"));
  assert.ok(ALL_PRESET_CURRICULA.some((item) => item.id === "IGCSE"));
  assert.ok(ALL_PRESET_CLASSES.includes("Form 4"));
  assert.ok(ALL_PRESET_CLASSES.includes("Grade 8"));
});

test("infers education level from curriculum and stage", () => {
  assert.equal(inferLevelFromCurriculum("CBC", "Grade 5"), "primary");
  assert.equal(inferLevelFromCurriculum("CBC", "Grade 8"), "junior_secondary");
  assert.equal(inferLevelFromCurriculum("KCSE", "Form 4"), "secondary");
  assert.equal(inferLevelFromCurriculum("KNEC KCSE", "Form 4"), "secondary");
  assert.equal(inferLevelFromCurriculum("KASNEB", "Diploma Year 2"), "tvet");
  assert.equal(inferLevelFromCurriculum("University", "Year 2"), "university");
});

test("recognizes preset and custom curriculum and class values", () => {
  assert.equal(isPresetCurriculum("KCSE"), true);
  assert.equal(isPresetCurriculum("My Custom Board"), false);
  assert.equal(isPresetClass("Form 4"), true);
  assert.equal(isPresetClass("My custom year"), false);
});
