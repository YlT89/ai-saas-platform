import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// https://vite.dev/config/
export default defineConfig({
  devtools: {
    // Remove this `apply` property to enable devtools for build as well
    apply: "serve",
  },
  plugins: [react()],
  // 预览打包产物：端口 3000；/api 转发到后端（效果等同生产环境的同源相对路径）
  preview: {
    port: 3000,
    proxy: {
      "/api": "http://localhost:8000",
    },
  },
});
