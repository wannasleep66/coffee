import classes from "./brand.module.css";

export function Brand() {
  return (
    <span className={classes.Brand} aria-label="coffee" role="img">
      <svg aria-hidden="true" viewBox="0 0 24 24">
        <rect x="2" y="5" width="20" height="13" rx="3" />
        <path d="M3 11h18 M8 6v5 M15 6v5 M5 15h2 M17 15h2 M5 18v2h3v-2 M16 18v2h3v-2" />
      </svg>
    </span>
  );
}
