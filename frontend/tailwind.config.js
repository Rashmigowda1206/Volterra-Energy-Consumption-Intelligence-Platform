/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        voltedge: {
          bg: '#090B14',
          sidebar: '#0D101B',
          card: '#131827',
          secondary: '#191F31',
          purple: '#8B5CF6',
          blue: '#3B82F6',
          cyan: '#22D3EE',
          mint: '#34D399',
          orange: '#F59E0B',
          red: '#F43F5E',
          text: '#F8FAFC',
          muted: '#94A3B8',
          border: '#252D40',
        },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'sans-serif'],
        display: ['Space Grotesk', 'Inter', 'system-ui', 'sans-serif'],
      },
    },
  },
  plugins: [],
};
