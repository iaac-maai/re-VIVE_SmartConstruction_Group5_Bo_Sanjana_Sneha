/** A file in public/, resolved against the build's base: "/" in dev, "./" in the shareable build. */
export const asset = (path: string) => import.meta.env.BASE_URL + path.replace(/^\//, "");

/** The shareable build (npm run build:share) runs in a sandboxed frame: no server, no URL routing. */
export const SHARE_BUILD = import.meta.env.VITE_SHARE === "1";
