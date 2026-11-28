import { Alert, Button, Menu, Paper } from "@mantine/core";
import { useElementSize, useMediaQuery } from "@mantine/hooks";
import { type PropsWithChildren, useState } from "react";
import { BaseMap } from "@/shared/ui/map";
import { MapLayerContext, type MapLayerProps } from "../model/map-layers";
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
  const { ref, width, height } = useElementSize();
  const mobile = useMediaQuery("(max-width: 700px)");
  const [basemap, setBasemap] = useState<Basemap>(basemaps[0]);
  const [error, setError] = useState<string>();
  function selectBasemap(next: Basemap) {
    if (basemap.id === next.id) return;
    setError(undefined);
    setBasemap(next);
  }
  return (
    <main className={classes.MapWidget}>
      <section className={classes.Viewport} aria-label="Карта">
        <BaseMap
          {...layers}
          padding={{
            left: mobile ? 0 : width + 12,
            bottom: mobile ? height + 8 : 0,
            top: 0,
            right: 0,
          }}
          attributionControl={false}
          initialViewState={initialView}
          mapStyle={basemap.style}
          onError={(event) =>
            setError(
              event.target
                ? "Не удалось загрузить данные карты. Попробуйте другую подложку."
                : "Не удалось запустить карту. Проверьте поддержку WebGL в браузере.",
            )
          }
        />
      </section>
      <Menu position="bottom-end">
        <Menu.Target>
          <Button
            className={classes.Basemap}
            size="compact-sm"
            variant="default"
          >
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
      {error && (
        <Alert
          className={classes.Error}
          color="red"
          role="alert"
          withCloseButton
          closeButtonLabel="Закрыть"
          onClose={() => setError(undefined)}
        >
          {error}
        </Alert>
      )}
      <Paper
        ref={ref}
        className={classes.Panel}
        shadow="md"
        radius="md"
        withBorder
      >
        <MapLayerContext.Provider value={setLayers}>
          {children}
        </MapLayerContext.Provider>
      </Paper>
    </main>
  );
}
