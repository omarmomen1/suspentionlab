import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";

/**
 * ESLint 9 flat config, on the same major as Next itself.
 *
 * The eslintrc form this replaces could not load eslint-config-next 16 at all: the
 * config is a flat-config export now, and `extends: "next/core-web-vitals"` failed
 * schema validation. The rules below are the ones the old file carried - the Next
 * core-web-vitals set, plus this repo's ban on raw fetch - and the ignore list is the
 * old .eslintignore, moved in here because flat config has no separate ignore file.
 */
export default defineConfig([
  ...nextVitals,
  {
    rules: {
      // eslint-config-next 16 turns on the React Compiler rules and reports them as errors.
      // On this codebase they find 71 real problems (45 setState-in-effect, 11 immutability,
      // 8 refs, 4 static-components, 3 purity) that were written before the rules existed.
      // They are downgraded to warnings so the dependency fix can land without pretending
      // the findings are gone; fixing them is its own piece of work with its own date.
      "react-hooks/set-state-in-effect": "warn",
      "react-hooks/immutability": "warn",
      "react-hooks/refs": "warn",
      "react-hooks/static-components": "warn",
      "react-hooks/purity": "warn",
      "no-restricted-syntax": [
        "warn",
        {
          selector: "CallExpression[callee.name='fetch']",
          message: "Use apiFetch()/apiJson() from @/lib/api instead of raw fetch.",
        },
      ],
    },
  },
  globalIgnores([".next/**", "node_modules/**", "coverage/**", "public/**", "next-env.d.ts"]),
]);
