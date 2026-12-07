/**
 * Animated Marquee Hero - from 21st.dev: ravikatiyar162/hero-3
 * https://21st.dev/ravikatiyar162/hero-3
 * Kiosk adaptation: motion/react instead of framer-motion (same API), portrait layout with the
 * marquee in the lower half, display-size type, a 96px CTA in the theme's accent colour,
 * pressed state instead of hover. The whole hero is one tap target (attract loop).
 */
import React from 'react'
import { motion } from 'motion/react'

import { cn } from '@/lib/utils'

interface AnimatedMarqueeHeroProps {
  tagline: React.ReactNode
  title: React.ReactNode
  description: string
  ctaText: string
  images: string[]
  onStart?: () => void
  className?: string
}

const FADE_IN = {
  hidden: { opacity: 0, y: 10 },
  show: { opacity: 1, y: 0, transition: { type: 'spring' as const, stiffness: 100, damping: 20 } },
}

export const AnimatedMarqueeHero: React.FC<AnimatedMarqueeHeroProps> = ({
  tagline,
  title,
  description,
  ctaText,
  images,
  onStart,
  className,
}) => {
  const duplicated = [...images, ...images]

  return (
    <section
      onClick={onStart}
      className={cn('relative flex h-full w-full flex-col items-center overflow-hidden bg-background px-gap-xl text-center', className)}
    >
      <div className="z-10 flex flex-col items-center pt-[260px]">
        <motion.div
          initial="hidden"
          animate="show"
          variants={FADE_IN}
          className="mb-gap inline-block rounded-full border bg-card/60 px-gap py-2 text-caption font-medium text-muted-foreground backdrop-blur-sm"
        >
          {tagline}
        </motion.div>

        <motion.h1
          initial="hidden"
          animate="show"
          variants={{ hidden: {}, show: { transition: { staggerChildren: 0.1 } } }}
          className="text-display font-semibold tracking-tighter text-foreground"
        >
          {typeof title === 'string'
            ? title.split(' ').map((word, i) => (
                <motion.span key={i} variants={FADE_IN} className="inline-block">
                  {word}&nbsp;
                </motion.span>
              ))
            : title}
        </motion.h1>

        <motion.p
          initial="hidden"
          animate="show"
          variants={FADE_IN}
          transition={{ delay: 0.5 }}
          className="mt-gap max-w-[820px] text-lead text-muted-foreground"
        >
          {description}
        </motion.p>

        <motion.div initial="hidden" animate="show" variants={FADE_IN} transition={{ delay: 0.6 }}>
          <motion.button
            type="button"
            whileTap={{ scale: 0.95 }}
            animate={{ scale: [1, 1.04, 1] }}
            transition={{ duration: 2.4, repeat: Infinity, ease: 'easeInOut' }}
            className="mt-gap-xl h-touch-lg rounded-full bg-accent px-gap-xl text-lead font-semibold text-accent-foreground shadow-lg"
          >
            {ctaText}
          </motion.button>
        </motion.div>
      </div>

      <div className="absolute bottom-0 left-0 h-[46%] w-full [mask-image:linear-gradient(to_bottom,transparent,black_18%,black_85%,transparent)]">
        <motion.div
          className="flex gap-gap pt-gap-lg"
          animate={{ x: ['-50%', '0%'], transition: { ease: 'linear', duration: 60, repeat: Infinity } }}
        >
          {duplicated.map((src, index) => (
            <div
              key={index}
              className="relative aspect-[3/4] h-[560px] flex-shrink-0 rounded-2xl bg-card shadow-md"
              style={{ rotate: `${index % 2 === 0 ? -2 : 4}deg` }}
            >
              <img src={src} alt="" draggable={false} className="h-full w-full rounded-2xl object-contain p-gap" />
            </div>
          ))}
        </motion.div>
      </div>
    </section>
  )
}

export default AnimatedMarqueeHero
