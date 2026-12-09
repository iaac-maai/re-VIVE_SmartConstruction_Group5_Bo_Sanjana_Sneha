import { Link } from "react-router";
import { Wordmark } from "./Wordmark";

/** The header logo: the pixel wordmark, always horizontal, linking home. */
export function LogoSlot() {
  return (
    <Link to="/" className="logo-slot" aria-label="re:VIVE, home">
      <Wordmark />
    </Link>
  );
}
