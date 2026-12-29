/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        // Stitch design palette
        'canvas-bg': '#F5F5F5',
        'panel-sage': '#A1BC98',
        'sage-soft': '#EBF2E8',
        'sage-hover': '#8AA880',
        'sage-deep': '#1E3317',

        'nav-bg': '#222222',
        'nav-hover': '#2F3131',
        'nav-border': '#464747',
        'nav-muted': '#ABABAB',
        'on-nav-bg': '#FFFFFF',

        'olive-action': '#313E17',
        'olive-hover': '#263212',
        'on-olive-action': '#FFFFFF',
        'olive-soft': '#EBF2E8',

        'input-bg': '#FFFFFF',
        'on-input-bg': '#000000',
        'border-muted': '#999999',
        'surface-elevated': '#E3E2E2',
        'surface-soft': '#F1F0F0',

        success: '#006C46',
        warning: '#9C6F00',
        error: '#BA1A1A',

        // Backwards-compatible names used by existing components
        primary: '#F5F5F5',
        coral: '#EBF2E8',
        gold: '#313E17',
        dark: '#000000',
        secondary: '#333333',
        cream: '#FFFFFF',
        card: '#A1BC98',
        teal: '#006C46',
      },

      fontFamily: {
        head: ['Alata', 'sans-serif'],
        landing: ['Outfit', 'sans-serif'],
        headline: ['Alata', 'sans-serif'],
        kpi: ['Alata', 'sans-serif'],
        body: ['Instrument Sans', 'sans-serif'],
        label: ['Instrument Sans', 'sans-serif'],
        mono: ['Spline Sans Mono', 'monospace'],
      },

      fontSize: {
        'kpi-value': ['2rem', { lineHeight: '1.1', fontWeight: '400' }],
        'headline-lg': ['2rem', { lineHeight: '1.2' }],
        'headline-md': ['1.5rem', { lineHeight: '1.3' }],
        'headline-sm': ['1.125rem', { lineHeight: '1.4' }],
        'body-md': ['0.9375rem', { lineHeight: '1.5' }],
        'body-sm': ['0.8125rem', { lineHeight: '1.45' }],
        'label-lg': ['0.875rem', { lineHeight: '1.4' }],
        'label-md': ['0.75rem', { lineHeight: '1.4' }],
        'label-sm': ['0.6875rem', { lineHeight: '1.4' }],
        'mono-sm': ['0.75rem', { lineHeight: '1.5' }],
      },

      spacing: {
        'gutter-xs': '4px',
        'gutter-sm': '8px',
        'gutter-md': '12px',
        'gutter-lg': '16px',
        'gutter-xl': '24px',
        'page-margin': '16px',
        sidebar: '200px',
        topbar: '48px',
      },

      borderRadius: {
        compact: '6px',
        panel: '8px',
      },

      boxShadow: {
        subtle: '0 1px 3px rgba(0, 0, 0, 0.08)',
      },
    },
  },
  plugins: [],
}
