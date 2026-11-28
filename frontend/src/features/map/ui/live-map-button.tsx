import { Button } from "@mantine/core";
import { Link } from "react-router-dom";
import { routes } from "@/shared/model/routes";
import classes from "./live-map-button.module.css";

export function LiveMapButton({ runId }: { runId: string }) {
  return (
    <Button
      component={Link}
      to={routes.liveFor(runId)}
      variant="white"
      color="#172637"
      className={classes.LiveMapButton}
      leftSection={<span className={classes.Dot} aria-hidden="true" />}
    >
      Наблюдать
    </Button>
  );
}
