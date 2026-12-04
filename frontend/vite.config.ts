import { resolve } from "node:path"
import { loadEnv } from "vite"
import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "HIKACHU_")

  return {
    plugins: [react(), tailwindcss()],
    server: {
      proxy: {
        "/api": env.HIKACHU_API_URL || "http://127.0.0.1:8000",
      },
    },
    resolve: {
      alias: {
        "@": resolve(import.meta.dirname, "./src"),
      },
    },
  }
})
