/**
 * Motion tokens for the 21st "Animated Tabs" component (kuratlielia/tabs).
 * The published component imports this helper; its registry file needs a 21st API key,
 * so these values are written locally to match the names the component uses.
 */
export const motionTokens = {
  duration: { instant: 0.12, standard: 0.22 },
  ease: {
    enter: [0.22, 1, 0.36, 1] as const,
    standard: [0.4, 0, 0.2, 1] as const,
  },
  spring: {
    morph: { type: 'spring' as const, bounce: 0.15, duration: 0.4 },
    smooth: { type: 'spring' as const, bounce: 0, duration: 0.35 },
  },
}
