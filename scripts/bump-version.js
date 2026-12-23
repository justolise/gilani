import fs from "fs";
import path from "path";
import { fileURLToPath } from "url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const rootDir = path.join(__dirname, "..");

const rootPkgPath = path.join(rootDir, "package.json");
const rootPkg = JSON.parse(fs.readFileSync(rootPkgPath, "utf8"));

if (!rootPkg.version) {
  console.error("Error: Version not found in root package.json");
  process.exit(1);
}

if (
  process.argv.includes("--major") ||
  process.argv.includes("--minor") ||
  process.argv.includes("--patch")
) {
  const parts = String(rootPkg.version).split(".").map(Number);
  if (parts.length !== 3 || parts.some(Number.isNaN)) {
    console.error(`Invalid semver version in package.json: ${rootPkg.version}`);
    process.exit(1);
  }
  if (process.argv.includes("--major")) {
    parts[0] += 1;
    parts[1] = 0;
    parts[2] = 0;
  } else if (process.argv.includes("--minor")) {
    parts[1] += 1;
    parts[2] = 0;
  } else {
    parts[2] += 1;
  }
  rootPkg.version = parts.join(".");
  fs.writeFileSync(rootPkgPath, `${JSON.stringify(rootPkg, null, 2)}\n`, "utf8");
}

const version = rootPkg.version;

// 1. Sync apps/site/package.json and apps/web/package.json
for (const rel of ["apps/site/package.json", "apps/web/package.json"]) {
  const pkgPath = path.join(rootDir, rel);
  if (fs.existsSync(pkgPath)) {
    const pkg = JSON.parse(fs.readFileSync(pkgPath, "utf8"));
    pkg.version = version;
    fs.writeFileSync(pkgPath, `${JSON.stringify(pkg, null, 2)}\n`, "utf8");
  }
}

// 2. Sync apps/api/pyproject.toml and apps/api/uv.lock
const pyprojectPath = path.join(rootDir, "apps/api/pyproject.toml");
if (fs.existsSync(pyprojectPath)) {
  const content = fs.readFileSync(pyprojectPath, "utf8");
  const updated = content.replace(/^version\s*=\s*"[^"]*"/m, `version = "${version}"`);
  fs.writeFileSync(pyprojectPath, updated, "utf8");
}

const uvLockPath = path.join(rootDir, "apps/api/uv.lock");
if (fs.existsSync(uvLockPath)) {
  const lockContent = fs.readFileSync(uvLockPath, "utf8");
  const updatedLock = lockContent.replace(
    /(\[\[package\]\]\s*\nname = "api"\s*\nversion = )"[^"]*"/,
    `$1"${version}"`,
  );
  fs.writeFileSync(uvLockPath, updatedLock, "utf8");
}

// 3. Sync apps/web/public/sw.js if present
const swPath = path.join(rootDir, "apps/web/public/sw.js");
if (fs.existsSync(swPath)) {
  let swContent = fs.readFileSync(swPath, "utf8");
  swContent = swContent.replace(
    /\/\/ GilaniAI Service Worker — v\d+\.\d+\.\d+/,
    `// GilaniAI Service Worker — v${version}`,
  );
  swContent = swContent.replace(
    /const CACHE_NAME = ["']gilaniai-v\d+\.\d+\.\d+["'];/,
    `const CACHE_NAME = "gilaniai-v${version}";`,
  );
  fs.writeFileSync(swPath, swContent, "utf8");
}

// 4. Sync apps/mobile/package.json and apps/mobile/app.json version
const mobilePkgPath = path.join(rootDir, "apps/mobile/package.json");
if (fs.existsSync(mobilePkgPath)) {
  const mobilePkg = JSON.parse(fs.readFileSync(mobilePkgPath, "utf8"));
  mobilePkg.version = version;
  fs.writeFileSync(mobilePkgPath, JSON.stringify(mobilePkg, null, 2) + "\n", "utf8");
}

const mobileAppJsonPath = path.join(rootDir, "apps/mobile/app.json");
if (fs.existsSync(mobileAppJsonPath)) {
  const mobileApp = JSON.parse(fs.readFileSync(mobileAppJsonPath, "utf8"));
  if (mobileApp.expo) {
    mobileApp.expo.version = version;
    fs.writeFileSync(mobileAppJsonPath, JSON.stringify(mobileApp, null, 2) + "\n", "utf8");
  }
}

console.log(`Synced monorepo version to v${version}`);
