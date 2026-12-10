import { motion } from "motion/react";
import type { ReactNode } from "react";

/**
 * Rises into place the first time it scrolls into view. Motion paces the reading order;
 * MotionConfig reducedMotion="user" turns it into a plain fade for anyone who asked for less motion.
 */
export function Reveal({ children, delay = 0, y = 32, className, as = "div" }: { children: ReactNode; delay?: number; y?: number; className?: string; as?: "div" | "li" | "section" }) {
  const M = motion[as];
  return (
    <M
      className={className}
      initial={{ opacity: 0, y }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "0px 0px -12% 0px" }}
      transition={{ duration: 0.8, delay, ease: [0.2, 0.7, 0.2, 1] }}
    >
      {children}
    </M>
  );
}
