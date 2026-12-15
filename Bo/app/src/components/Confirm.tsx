import { useEffect, useRef, type ReactNode } from "react";
import { createPortal } from "react-dom";

/**
 * A short confirmation after something finished (a file downloaded). No close button: a click anywhere
 * outside the card, or Escape, closes it. Used for every "done" message, so they all behave the same.
 */
export function Confirm({ title, children, onClose }: { title: string; children?: ReactNode; onClose: () => void }) {
  const card = useRef<HTMLDivElement>(null);
  useEffect(() => {
    card.current?.focus();
    const key = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [onClose]);
  return createPortal(
    <div className="confirm-back" onMouseDown={(e) => e.target === e.currentTarget && onClose()} data-no-pixel="">
      <div ref={card} className="confirm" role="alertdialog" aria-modal="true" aria-labelledby="confirm-title" tabIndex={-1}>
        <span className="tick" aria-hidden="true">
          ✓
        </span>
        <h2 id="confirm-title">{title}</h2>
        {children}
        <p className="caption">Click anywhere outside to close.</p>
      </div>
    </div>,
    document.body,
  );
}
