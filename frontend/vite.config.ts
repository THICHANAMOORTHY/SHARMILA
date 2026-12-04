import { fileURLToPath, URL } from "node:url";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { VitePWA } from "vite-plugin-pwa";

export default defineConfig({
  plugins: [
    react(),
    VitePWA({
      registerType: "prompt",
      includeAssets: ["icons/icon-192.svg", "icons/icon-512.svg"],
      manifest: {
        name: "BatteryChain AI — Intelligent Battery Lifecycle Management",
        short_name: "BatteryChain AI",
        description:
          "AI-Enabled EV Battery Lifecycle Tracking and Secure Monitoring System Using IoT and Blockchain",
        theme_color: "#0B1120",
        background_color: "#0B1120",
        display: "standalone",
        start_url: "/",
        icons: [
          {
            src: "/icons/icon-192.svg",
            sizes: "192x192",
            type: "image/svg+xml",
            purpose: "any"
          },
          {
            src: "/icons/icon-512.svg",
            sizes: "512x512",
            type: "image/svg+xml",
            purpose: "any maskable"
          }
        ]
      },
      workbox: {
        globPatterns: ["**/*.{js,css,html,svg,png,ico,woff2}"],
        navigateFallback: "/index.html",
        navigateFallbackDenylist: [/^\/api\//, /^\/ws\//],
        runtimeCaching: [
          {
            // Never cache authenticated or live telemetry/auth endpoints
            urlPattern: ({ url }) =>
              url.pathname.startsWith("/api/v1/public/passport"),
            handler: "NetworkFirst",
            options: {
              cacheName: "public-passport-cache",
              expiration: {
                maxEntries: 20,
                maxAgeSeconds: 300
              }
            }
          }
        ]
      }
    })
  ],
  resolve: {
    alias: {
      "@": fileURLToPath(new URL("./src", import.meta.url))
    }
  },
  server: {
    port: 5173,
    host: true
  }
});
