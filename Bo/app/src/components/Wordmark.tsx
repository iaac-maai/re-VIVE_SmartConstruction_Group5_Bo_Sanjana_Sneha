import logo from "../assets/wordmark.svg?raw";

/**
 * The re:VIVE logo (src/assets/wordmark.svg, the team's own drawing: "Re" turned on its side beside
 * "Vive"). Inlined as SVG, so it needs no separate request and takes the colour of where it sits
 * (fill = currentColor): the header turns it blue, white or neon with the section under the bar.
 */
export function Wordmark({ className = "" }: { className?: string }) {
  return <span className={`wordmark ${className}`.trim()} role="img" aria-label="re:VIVE" dangerouslySetInnerHTML={{ __html: logo }} />;
}
