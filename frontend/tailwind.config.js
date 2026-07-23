/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        bg: '#F4F7F5', // app background (quiet market terminal)
        surface: '#FFFFFF', // cards
        surface2: '#EEF4F1', // insets / wells
        border: '#D3DDD8', // hairlines
        ink: '#171C19', // primary text
        muted: '#5D6A64', // secondary text
        signal: '#009B72', // long / positive
        amber: '#D18500', // short / shock / warning
        danger: '#D6452E', // down
        cool: '#1E70B8', // forecast / spot
      },
      fontFamily: {
        // Self-hosted via @fontsource (imported in main.tsx) — no font CDN.
        display: ['"Hanken Grotesk"', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        sans: ['"Hanken Grotesk"', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        mono: ['"IBM Plex Mono"', 'ui-monospace', 'SFMono-Regular', 'Consolas', 'monospace'],
      },
      fontSize: {
        // intentional 4-step display scale + one body step (see StoryPage)
        eyebrow: ['11px', { lineHeight: '1.3', letterSpacing: '0.04em', fontWeight: '600' }],
        body: ['14px', { lineHeight: '1.55' }],
        stat: ['24px', { lineHeight: '1.1', letterSpacing: '-0.01em' }],
        hero: ['30px', { lineHeight: '1.25', letterSpacing: '-0.02em' }],
        figure: ['40px', { lineHeight: '1', letterSpacing: '-0.02em' }],
      },
      boxShadow: {
        card: '0 1px 1px rgba(23,28,25,0.04)',
        raised: '0 8px 24px -18px rgba(23,28,25,0.36)',
      },
    },
  },
  plugins: [],
}
