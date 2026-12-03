/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'sans-serif'],
      },
      colors: {
        canvas: '#F8FAFC',
        surface: '#FFFFFF',
        ink: '#0F172A',
        muted: '#64748B',
        accent: {
          DEFAULT: '#4F46E5',
          soft: '#EEF2FF',
        },
        sage: {
          DEFAULT: '#0D9488',
          soft: '#F0FDFA',
        },
      },
    },
  },
  plugins: [],
}
