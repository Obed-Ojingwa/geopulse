import { useEffect, useRef, useState } from "react";
import { GeoJSONSource, LngLatBounds, Map as MapLibreMap, NavigationControl, setWorkerUrl } from "maplibre-gl";
import { TerraDraw, TerraDrawPolygonMode, TerraDrawSelectMode } from "terra-draw";
import { TerraDrawMapLibreGLAdapter } from "terra-draw-maplibre-gl-adapter";
import type { Feature, FeatureCollection, Polygon, Position } from "geojson";
import mapLibreWorkerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";
import type { Aoi } from "../lib/types";

setWorkerUrl(mapLibreWorkerUrl);

interface MapViewProps {
  aois?: Aoi[];
  selectedId?: string;
  drawing?: boolean;
  onSelect?: (aoiId: string) => void;
  onDraw?: (polygon: Polygon) => void;
  className?: string;
}

const EMPTY_COLLECTION: FeatureCollection<Polygon> = { type: "FeatureCollection", features: [] };

function allPositions(value: unknown, result: Position[] = []): Position[] {
  if (Array.isArray(value) && value.length >= 2 && typeof value[0] === "number" && typeof value[1] === "number") {
    result.push(value as Position);
  } else if (Array.isArray(value)) {
    for (const child of value) allPositions(child, result);
  }
  return result;
}

function fitGeometry(map: MapLibreMap, geometry: Polygon) {
  const positions = allPositions(geometry.coordinates);
  if (!positions.length) return;
  const bounds = new LngLatBounds();
  positions.forEach(([longitude, latitude]) => bounds.extend([longitude, latitude]));
  map.fitBounds(bounds, { padding: 72, maxZoom: 14, duration: 450 });
}

export default function MapView({
  aois = [],
  selectedId,
  drawing = false,
  onSelect,
  onDraw,
  className,
}: MapViewProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const drawRef = useRef<TerraDraw | null>(null);
  const [mapReady, setMapReady] = useState(false);
  const onSelectRef = useRef(onSelect);
  const onDrawRef = useRef(onDraw);
  onSelectRef.current = onSelect;
  onDrawRef.current = onDraw;

  useEffect(() => {
    if (!containerRef.current) return;
    const map = new MapLibreMap({
      container: containerRef.current,
      style: {
        version: 8,
        sources: {
          osm: {
            type: "raster",
            tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
            tileSize: 256,
            attribution: "© OpenStreetMap contributors",
          },
        },
        layers: [{ id: "osm", type: "raster", source: "osm" }],
      },
      center: [3.3515, 6.6018],
      zoom: 10.5,
    });
    mapRef.current = map;
    map.addControl(new NavigationControl({ showCompass: false }), "top-right");

    const handleLoad = () => {
      map.addSource("geopulse-aois", { type: "geojson", data: EMPTY_COLLECTION });
      map.addLayer({
        id: "geopulse-fill",
        type: "fill",
        source: "geopulse-aois",
        paint: {
          "fill-color": ["case", ["==", ["get", "id"], selectedId ?? ""], "#168263", "#3c9c80"],
          "fill-opacity": ["case", ["==", ["get", "id"], selectedId ?? ""], 0.32, 0.15],
        },
      });
      map.addLayer({
        id: "geopulse-outline",
        type: "line",
        source: "geopulse-aois",
        paint: {
          "line-color": ["case", ["==", ["get", "id"], selectedId ?? ""], "#116b52", "#247d66"],
          "line-width": ["case", ["==", ["get", "id"], selectedId ?? ""], 3, 2],
        },
      });
      map.on("click", "geopulse-fill", (event) => {
        const feature = event.features?.[0];
        const id = feature?.properties?.id;
        if (typeof id === "string") onSelectRef.current?.(id);
      });
      map.on("mouseenter", "geopulse-fill", () => {
        map.getCanvas().style.cursor = "pointer";
      });
      map.on("mouseleave", "geopulse-fill", () => {
        map.getCanvas().style.cursor = "";
      });

      const draw = new TerraDraw({
        adapter: new TerraDrawMapLibreGLAdapter({ map }),
        modes: [
          new TerraDrawPolygonMode({
            styles: {
              fillColor: "#168263",
              fillOpacity: 0.2,
              outlineColor: "#116b52",
              outlineWidth: 2,
            },
          }),
          new TerraDrawSelectMode(),
        ],
      });
      draw.on("finish", (id) => {
        const feature = draw.getSnapshotFeature(id);
        if (feature?.geometry.type === "Polygon") onDrawRef.current?.(feature.geometry);
      });
      draw.start();
      draw.setMode("select");
      drawRef.current = draw;
      setMapReady(true);
    };
    map.on("load", handleLoad);

    return () => {
      setMapReady(false);
      drawRef.current?.stop();
      drawRef.current = null;
      map.remove();
      mapRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!mapReady || !map) return;
    const source = map.getSource("geopulse-aois") as GeoJSONSource | undefined;
    if (!source) return;
    const features: Feature<Polygon>[] = aois.map((aoi) => ({
      type: "Feature",
      id: aoi.id,
      properties: { id: aoi.id, name: aoi.name },
      geometry: aoi.geometry,
    }));
    source.setData({ type: "FeatureCollection", features });
    if (selectedId) {
      const selected = aois.find((aoi) => aoi.id === selectedId);
      if (selected) fitGeometry(map, selected.geometry);
    } else if (aois.length) {
      const positions = aois.flatMap((aoi) => allPositions(aoi.geometry.coordinates));
      if (positions.length) {
        const bounds = new LngLatBounds();
        positions.forEach(([longitude, latitude]) => bounds.extend([longitude, latitude]));
        map.fitBounds(bounds, { padding: 64, maxZoom: 10, duration: 450 });
      }
    }
  }, [aois, mapReady, selectedId]);

  useEffect(() => {
    if (!mapReady) return;
    drawRef.current?.setMode(drawing ? "polygon" : "select");
    if (drawing) mapRef.current?.easeTo({ zoom: Math.max(mapRef.current.getZoom(), 11), duration: 350 });
  }, [drawing, mapReady]);

  useEffect(() => {
    const map = mapRef.current;
    if (!mapReady || !map) return;
    if (map.getLayer("geopulse-fill")) {
      map.setPaintProperty("geopulse-fill", "fill-color", [
        "case",
        ["==", ["get", "id"], selectedId ?? ""],
        "#168263",
        "#3c9c80",
      ]);
      map.setPaintProperty("geopulse-fill", "fill-opacity", [
        "case",
        ["==", ["get", "id"], selectedId ?? ""],
        0.32,
        0.15,
      ]);
    }
    if (map.getLayer("geopulse-outline")) {
      map.setPaintProperty("geopulse-outline", "line-color", [
        "case",
        ["==", ["get", "id"], selectedId ?? ""],
        "#116b52",
        "#247d66",
      ]);
    }
  }, [mapReady, selectedId]);

  return <div ref={containerRef} className={`map-canvas ${className ?? ""}`} aria-label="Map of areas of interest" />;
}
