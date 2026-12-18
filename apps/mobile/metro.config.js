const { getDefaultConfig } = require("expo/metro-config");

const config = getDefaultConfig(__dirname);

// Support pnpm symlinked node_modules in the monorepo.
config.resolver.unstable_enableSymlinks = true;

module.exports = config;
