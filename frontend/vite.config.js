import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
export default defineConfig({
    plugins: [react()],
    server: {
        proxy: {
            "/chat": "http://127.0.0.1:8000",
            "/telemetry": "http://127.0.0.1:8000",
            "/vehicles": "http://127.0.0.1:8000",
        },
    },
});
