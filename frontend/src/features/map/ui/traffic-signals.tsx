import { useEffect } from "react";
import { Layer, Source, useMap } from "react-map-gl/maplibre";

const iconId = "coffee-traffic-signal";

export function TrafficSignals() {
  const { current } = useMap();
  const map = current?.getMap();

  useEffect(() => {
    if (!map) return;
    // A basemap change replaces the sprite atlas. Supply the icon to each style.
    const supplyIcon = ({ id }: { id: string }) => {
      if (id !== iconId || map.hasImage(id)) return;
      const canvas = document.createElement("canvas");
      canvas.width = 22;
      canvas.height = 42;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      ctx.beginPath();
      ctx.roundRect(1, 1, canvas.width - 2, 40, 6);
      ctx.fillStyle = "#26323b";
      ctx.fill();
      ctx.lineWidth = 2;
      ctx.strokeStyle = "#fff";
      ctx.stroke();
      ["#ff7878", "#ffcf66", "#67d997"].forEach((color, index) => {
        ctx.beginPath();
        ctx.arc(11, 10 + 11 * index, 4, 0, 2 * Math.PI);
        ctx.fillStyle = color;
        ctx.fill();
      });
      map.addImage(id, ctx.getImageData(0, 0, canvas.width, canvas.height), {
        pixelRatio: 2,
      });
    };
    map.on("styleimagemissing", supplyIcon);
    return () => {
      map.off("styleimagemissing", supplyIcon);
    };
  }, [map]);

  return (
    <Source
      id="traffic-signals"
      type="geojson"
      data="/traffic-signals.geojson"
      cluster
      clusterRadius={40}
      clusterMaxZoom={15}
    >
      <Layer
        id="traffic-signals"
        type="symbol"
        layout={{
          "icon-image": iconId,
          "icon-anchor": "bottom",
          "icon-allow-overlap": true,
          "icon-ignore-placement": true,
        }}
      />
    </Source>
  );
}
