import js from "@eslint/js";
import ts from "typescript-eslint";
import hooks from "eslint-plugin-react-hooks";

export default ts.config(
    { ignores: ["src/learnontheroad_desktop/web/**"] },
    js.configs.recommended,
    ...ts.configs.recommended,
    {
        files: ["src/ui/**/*.{ts,tsx}"],
        plugins: { "react-hooks": hooks },
        rules: hooks.configs.recommended.rules,
    },
);
