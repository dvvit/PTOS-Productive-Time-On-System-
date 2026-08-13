/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        primary: "#5B21B6",
        primaryLight: "#EDE9FE",
        dark: "#111827",
        grayText: "#6B7280",
      },
    },
  },
  plugins: [],
}