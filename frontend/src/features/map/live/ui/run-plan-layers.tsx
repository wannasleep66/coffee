import { useMemo } from "react";
import { Marker } from "react-map-gl/maplibre";
import {
  primaryRouteLayer,
  secondaryRouteLayer,
  routeFeatures,
} from "../domain/map-features";
import type { RunSchemas } from "@/shared/api/schema";
import { LivePath } from "./live-path";
import classes from "../live-traffic.module.css";

type Plan = Pick<RunSchemas["PlanSnapshot"], "route_id" | "geometry">;

export function RunPlanLayers({
  plans,
  selectRoute,
  routeNames,
  visiblePlans = plans,
  activeRoute = visiblePlans[0]?.route_id,
}: {
  plans: Plan[];
  selectRoute: (id: string) => void;
  routeNames: ReadonlyMap<string, string>;
  visiblePlans?: Plan[];
  activeRoute?: string;
}) {
  const { primary, secondary, labels } = useMemo(() => {
    const primary = routeFeatures(
      visiblePlans.filter((p) => p.route_id === activeRoute),
    );
    const otherPlans = plans.filter((p) => p.route_id !== activeRoute);
    const secondary = routeFeatures(otherPlans);
    const labels = new Map<string, number[]>();
    for (const plan of otherPlans) {
      const points = plan.geometry.coordinates;
      if (points.length && !labels.has(plan.route_id))
        labels.set(plan.route_id, points[Math.floor(points.length / 2)]);
    }
    return { primary, secondary, labels };
  }, [plans, visiblePlans, activeRoute]);
  return (
    <>
      <LivePath id={secondaryRouteLayer} data={secondary} tone="secondary" />
      <LivePath id={primaryRouteLayer} data={primary} tone="plan" />
      {Array.from(labels, ([id, [longitude, latitude]]) => (
        <Marker
          key={id}
          longitude={longitude}
          latitude={latitude}
          anchor="bottom"
          offset={[0, -6]}
        >
          <button
            type="button"
            className={classes.RouteLabel}
            aria-label={"Выбрать маршрут " + (routeNames.get(id) ?? id)}
            onClick={(e) => {
              e.stopPropagation();
              selectRoute(id);
            }}
          >
            {routeNames.get(id) ?? id}
          </button>
        </Marker>
      ))}
    </>
  );
}
