/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        navy: {
          DEFAULT: "#0b3d7a",
          dark: "#072b57",
          light: "#104f99",
        },
        pothole: "#d21e1e",
        longcrack: "#f08214",
        transcrack: "#19afeb",
        alligcrack: "#65a30d",
      },
      boxShadow: {
        card: "0 2px 10px rgba(15, 23, 42, 0.06)",
      },
    },
  },
  plugins: [],
};
