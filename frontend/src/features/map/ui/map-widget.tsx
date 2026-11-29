import { Alert, Button, useComputedColorScheme } from "@mantine/core";
import { useLocalStorage, useViewportSize } from "@mantine/hooks";
import {
  type PropsWithChildren,
  useEffect,
  useEffectEvent,
  useMemo,
  useState,
} from "react";
import { BaseMap } from "@/shared/ui/map";
import { MapLayerContext, type MapLayerProps } from "../model/map-layers";
import {
  basemapStyles,
  cityView,
  neutralStyle,
  type Basemap,
} from "../model/basemaps";
import { useMapColors } from "../model/use-map-colors";
import { MapPreferences } from "./map-preferences";
import { TrafficSignals } from "./traffic-signals";
import classes from "./map-widget.module.css";

export function MapWidget({
  children,
  planning = false,
  live = false,
  archiveDetail = false,
  showLegend = !planning,
}: PropsWithChildren<{
  planning?: boolean;
  live?: boolean;
  archiveDetail?: boolean;
  showLegend?: boolean;
}>) {
  const [layers, setLayers] = useState<MapLayerProps | null>(null);
  const { width, height } = useViewportSize();
  const mobile = width <= 700;
  // Fit a direction into the map area above the schedule and the bottom navigation.
  const sidePanel = archiveDetail
    ? 108 + Math.min(714, width * 0.55)
    : planning || live
      ? 108 + Math.min(410, width * 0.44)
      : Math.min(480, width * 0.45);
  const bottomPanel = live
    ? Math.min(height - 155, 222 + height * 0.4)
    : planning || archiveDetail
      ? Math.min(height * 0.5 + 80, height * 0.72)
      : height * 0.45;
  const focusInsets = useMemo(
    () => ({
      left: mobile ? 0 : sidePanel,
      bottom: mobile
        ? Math.max(0, bottomPanel)
        : live
          ? Math.min(height * 0.22, 185)
          : 0,
      top: mobile && (planning || live) ? Math.min(94, height * 0.12) : 0,
      right: 0,
    }),
    [mobile, sidePanel, bottomPanel, live, height, planning],
  );
  const theme = useComputedColorScheme("light");
  const colors = useMapColors();
  const [basemap, setBasemap] = useLocalStorage<Basemap>({
    key: "coffee-map-basemap",
    defaultValue: "streets",
    getInitialValueInEffect: false,
    serialize: (value) => value,
    deserialize: (value) => (value === "scheme" ? "scheme" : "streets"),
  });
  const [mapError, setMapError] = useState<string>();
  const [tiles, setTiles] = useState<{ style: string; retrying: boolean }>();
  const styleKey = theme + "/" + basemap;
  const failed = tiles?.style === styleKey;
  const neutral = useMemo(() => neutralStyle(theme === "dark"), [theme]);
  function retryTiles() {
    setTiles({ style: styleKey, retrying: true });
  }
  const reconnect = useEffectEvent(() => {
    if (failed) retryTiles();
  });
  useEffect(() => {
    const handleOnline = () => reconnect();
    window.addEventListener("online", handleOnline);
    return () => window.removeEventListener("online", handleOnline);
  }, []);
  return (
    <main className={classes.MapWidget}>
      <section className={classes.Viewport} aria-label="Карта">
        <BaseMap
          {...layers}
          focusInsets={focusInsets}
          attributionControl={false}
          initialViewState={cityView}
          mapStyle={
            failed && !tiles.retrying ? neutral : basemapStyles[theme][basemap]
          }
          styleDiffing={!failed || tiles.retrying}
          onRender={
            failed && tiles.retrying
              ? ({ target }) => {
                  if (
                    target.isStyleLoaded() &&
                    target.areTilesLoaded() &&
                    !target.getLayer("offline-background")
                  )
                    setTiles(undefined);
                }
              : undefined
          }
          onError={(event) => {
            if (!event.target) {
              setMapError(
                "Не удалось запустить карту. Проверьте поддержку WebGL в браузере.",
              );
              return;
            }
            const source =
              "sourceId" in event && typeof event.sourceId === "string"
                ? event.target.getSource(event.sourceId)
                : undefined;
            if (source?.type === "geojson" || (failed && !tiles.retrying))
              return;
            // Style and glyph requests may fail before MapLibre has a source ID.
            if (
              source ||
              !event.target.getStyle()?.layers.length ||
              /fetch|network|load failed|ajax|https?:/i.test(
                event.error.message,
              )
            ) {
              setTiles({ style: styleKey, retrying: false });
            }
          }}
        >
          <TrafficSignals />
          {layers?.children}
        </BaseMap>
      </section>
      <MapPreferences
        value={basemap}
        dark={theme === "dark"}
        onChange={(value) => {
          if (value !== basemap) setTiles(undefined);
          setBasemap(value);
        }}
      />
      {showLegend && (
        <ul className={classes.Legend} aria-label="Легенда движения">
          {(
            [
              ["План", colors.plan],
              ["GPS-трек", colors.track],
              ["Сход", colors.deviation],
              ["Нет GPS", colors.gap],
            ] as const
          ).map(([label, color]) => (
            <li key={label}>
              <span style={{ backgroundColor: color }} />
              {label}
            </li>
          ))}
        </ul>
      )}
      {(mapError || failed) && (
        <Alert
          className={classes.Error}
          color={mapError ? "red" : "gray"}
          role="status"
        >
          {mapError ?? "Картографическая подложка недоступна."}
          {!mapError && (
            <Button
              ms="xs"
              size="compact-xs"
              variant="subtle"
              loading={tiles?.retrying}
              onClick={retryTiles}
            >
              Повторить загрузку подложки
            </Button>
          )}
        </Alert>
      )}
      <MapLayerContext.Provider value={setLayers}>
        {children}
      </MapLayerContext.Provider>
    </main>
  );
}
