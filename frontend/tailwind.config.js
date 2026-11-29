export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        ink: { DEFAULT: "#14213D", soft: "#4A5775", faint: "#8A94AD" },
        paper: "#F7F8FC",
        accent: { DEFAULT: "#5B4DDB", soft: "#EEEBFF" },
        weak: { DEFAULT: "#D64550", soft: "#FCECEE" },
        medium: { DEFAULT: "#C98A00", soft: "#FFF5DC" },
        strong: { DEFAULT: "#2E9E6B", soft: "#E6F6EE" },
      },
      fontFamily: {
        sans: ['"Public Sans"', "system-ui", "sans-serif"],
        display: ['"Newsreader"', "Georgia", "serif"],
      },
    },
  },
  plugins: [],
};
