import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";

export default defineConfig({
  base: "/assets/sales_oms/oms/",
  plugins: [vue()],
  build: { outDir: "../sales_oms/public/oms", emptyOutDir: true },
});
