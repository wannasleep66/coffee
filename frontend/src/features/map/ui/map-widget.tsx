import { Alert, Button, Menu } from "@mantine/core";
import { useViewportSize } from "@mantine/hooks";
import {
  type PropsWithChildren,
  useEffect,
  useEffectEvent,
  useMemo,
  useState,
} from "react";
import { BaseMap } from "@/shared/ui/map";
import { MapLayerContext, type MapLayerProps } from "../model/map-layers";
import { neutralStyle } from "../model/basemaps";
import classes from "./map-widget.module.css";

const basemaps = [
  {
    id: "positron",
    label: "Светлая",
    style: "https://tiles.openfreemap.org/styles/positron",
  },
  {
    id: "liberty",
    label: "Уличная",
    style: "https://tiles.openfreemap.org/styles/liberty",
  },
  {
    id: "dark",
    label: "Тёмная",
    style: "https://tiles.openfreemap.org/styles/dark",
  },
] as const;

type Basemap = (typeof basemaps)[number];

const initialView = { longitude: 65.54, latitude: 57.15, zoom: 13 };

export function MapWidget({ children }: PropsWithChildren) {
  const [layers, setLayers] = useState<MapLayerProps | null>(null);
  const { width, height } = useViewportSize();
  const mobile = width <= 700;
  const [basemap, setBasemap] = useState<Basemap>(basemaps[0]);
  const [mapError, setMapError] = useState<string>();
  const [tiles, setTiles] = useState<{ style: string; retrying: boolean }>();
  const styleKey = basemap.id;
  const failed = tiles?.style === styleKey;
  const neutral = useMemo(
    () => neutralStyle(basemap.id === "dark"),
    [basemap.id],
  );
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
  function selectBasemap(next: Basemap) {
    if (basemap.id === next.id) return;
    setTiles(undefined);
    setBasemap(next);
  }
  return (
    <main className={classes.MapWidget}>
      <section className={classes.Viewport} aria-label="Карта">
        <BaseMap
          {...layers}
          padding={{
            left: mobile ? 0 : Math.min(480, width * 0.45),
            bottom: mobile ? height * 0.45 : 0,
            top: 0,
            right: 0,
          }}
          attributionControl={false}
          initialViewState={initialView}
          mapStyle={failed && !tiles.retrying ? neutral : basemap.style}
          styleDiffing={failed && tiles.retrying}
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
        />
      </section>
      <div className={classes.Basemap}>
        <Menu position="bottom-end">
          <Menu.Target>
            <Button size="sm" variant="default">
              Подложка · {basemap.label}
            </Button>
          </Menu.Target>
          <Menu.Dropdown>
            {basemaps.map((item) => (
              <Menu.Item
                key={item.id}
                role="menuitemradio"
                aria-checked={basemap.id === item.id}
                onClick={() => selectBasemap(item)}
              >
                {item.label}
              </Menu.Item>
            ))}
            <Menu.Divider />
            <Menu.Label>Источники карты</Menu.Label>
            <Menu.Item component="a" href="https://openmaptiles.org/">
              © OpenMapTiles
            </Menu.Item>
            <Menu.Item
              component="a"
              href="https://www.openstreetmap.org/copyright"
            >
              © OpenStreetMap contributors
            </Menu.Item>
          </Menu.Dropdown>
        </Menu>
      </div>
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
