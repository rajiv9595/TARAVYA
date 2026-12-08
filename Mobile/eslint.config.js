const { defineConfig, globalIgnores } = require("eslint/config");
const expoConfig = require("eslint-config-expo/flat");

module.exports = defineConfig([
  expoConfig,
  globalIgnores([".expo/**", "dist/**", "node_modules/**", "expo-env.d.ts"]),
]);
