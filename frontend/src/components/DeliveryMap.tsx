"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import maplibregl from "maplibre-gl";
import { WifiOff } from "lucide-react";
import type { Cluster, ConsolidatedStop, Hub, RiderRoute } from "@/lib/types";

// Distinct color per dispatch wave (Item 7: one polyline per trip, colored by wave)
const WAVE_COLORS: Record<number, string> = {
  1: "#0B3D91", // Wave 1 Morning (09:00–12:00)
  2: "#e67e00", // Wave 2 Afternoon (12:00–15:00)
  3: "#138808", // Wave 3 Evening (15:00–18:00)
};

function makeStyle(dark: boolean): maplibregl.StyleSpecification {
  return {
    version: 8,
    sources: {
      basemap: {
        type: "raster",
        tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
        tileSize: 256,
        attribution: "© OpenStreetMap contributors",
      },
    },
    layers: [
      {
        id: "bg",
        type: "background",
        paint: { "background-color": dark ? "#0f172a" : "#e8eef6" },
      },
      {
        id: "basemap-layer",
        type: "raster",
        source: "basemap",
        paint: dark
          ? { "raster-brightness-max": 0.42, "raster-contrast": 0.18, "raster-saturation": -0.55 }
          : { "raster-brightness-max": 0.98, "raster-saturation": -0.15 },
      },
    ],
  };
}

/** Emit one GeoJSON LineString per trip, colored by wave number (1, 2, or 3). */
function routesToGeoJson(hub: Hub, routes: RiderRoute[], selectedRider: string | null) {
  const features: {
    type: "Feature";
    properties: { rider_id: string; trip: number; color: string; width: number; opacity: number };
    geometry: { type: "LineString"; coordinates: number[][] };
  }[] = [];

  for (const r of routes) {
    const dim = selectedRider !== null && selectedRider !== r.rider_id;
    const byTrip = new Map<number, typeof r.stops>();
    for (const s of r.stops) {
      const t = s.trip ?? 1;
      const list = byTrip.get(t) ?? [];
      list.push(s);
      byTrip.set(t, list);
    }
    for (const [trip, tripStops] of byTrip.entries()) {
      features.push({
        type: "Feature",
        properties: {
          rider_id: r.rider_id,
          trip,
          color: WAVE_COLORS[trip] ?? "#0B3D91",
          width: selectedRider === r.rider_id ? 4.2 : dim ? 1.1 : 2.5,
          opacity: dim ? 0.14 : 0.85,
        },
        geometry: {
          type: "LineString",
          coordinates: [
            [hub.lng, hub.lat],
            ...tripStops.map((s) => [s.lng, s.lat]),
            [hub.lng, hub.lat],
          ],
        },
      });
    }
  }
  return { type: "FeatureCollection" as const, features };
}

export function DeliveryMap({
  dark,
  hub,
  stops,
  clusters,
  routes,
  baselineRoutes,
  beforeRoutes,
  afterRoutes,
  changedRiders,
  selectedPincode,
  onClearPincode,
  onSelectStop,
}: {
  dark: boolean;
  hub: Hub | null;
  stops: ConsolidatedStop[];
  clusters: Cluster[];
  routes: RiderRoute[];
  baselineRoutes: RiderRoute[];
  beforeRoutes: RiderRoute[] | null;
  afterRoutes: RiderRoute[] | null;
  changedRiders: string[];
  selectedPincode: string | null;
  onClearPincode: () => void;
  onSelectStop: (stop: ConsolidatedStop) => void;
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const [mapReady, setMapReady] = useState(false);
  const [tilesFailed, setTilesFailed] = useState(false);
  const [showStopList, setShowStopList] = useState(false);
  const [showClusters, setShowClusters] = useState(true);
  const [mode, setMode] = useState<"optimised" | "baseline" | "diff">("optimised");
  const [selectedRider, setSelectedRider] = useState<string | null>(null);

  useEffect(() => {
    if (beforeRoutes && afterRoutes) setMode("diff");
  }, [beforeRoutes, afterRoutes]);

  useEffect(() => {
    if (typeof navigator !== "undefined" && !navigator.onLine) {
      setTilesFailed(true);
    }
    const goOffline = () => setTilesFailed(true);
    const goOnline = () => setTilesFailed(false);
    window.addEventListener("offline", goOffline);
    window.addEventListener("online", goOnline);
    return () => {
      window.removeEventListener("offline", goOffline);
      window.removeEventListener("online", goOnline);
    };
  }, []);

  const visibleStops = useMemo(() => {
    if (selectedPincode) return stops.filter((s) => s.pincode === selectedPincode);
    if (selectedRider) {
      const r = routes.find((x) => x.rider_id === selectedRider);
      if (r) {
        const ids = new Set(r.stops.map((s) => s.id));
        return stops.filter((s) => ids.has(s.stop_id));
      }
    }
    return stops;
  }, [stops, selectedPincode, selectedRider, routes]);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = new maplibregl.Map({
      container: containerRef.current,
      style: makeStyle(dark),
      center: [hub?.lng ?? 77.634, hub?.lat ?? 12.936],
      zoom: 12.2,
      attributionControl: { compact: true },
    });
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    map.on("load", () => setMapReady(true));
    map.on("error", (ev) => {
      if (ev?.error) setTilesFailed(true);
    });
    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
      setMapReady(false);
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    if (map.getLayer("bg")) {
      map.setPaintProperty("bg", "background-color", dark ? "#0f172a" : "#e8eef6");
    }
    if (map.getLayer("basemap-layer")) {
      map.setPaintProperty("basemap-layer", "raster-brightness-max", dark ? 0.42 : 0.98);
      map.setPaintProperty("basemap-layer", "raster-contrast", dark ? 0.18 : 0.0);
      map.setPaintProperty("basemap-layer", "raster-saturation", dark ? -0.55 : -0.15);
    }
  }, [dark, mapReady]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady || !hub) return;

    const rmL = (id: string) => {
      if (map.getLayer(id)) map.removeLayer(id);
    };
    const rmS = (id: string) => {
      if (map.getSource(id)) map.removeSource(id);
    };

    ["stops-layer", "clusters-layer", "routes-after", "routes-before", "routes-main", "hub-layer"].forEach(rmL);
    ["stops-src", "clusters-src", "routes-after-src", "routes-before-src", "routes-main-src", "hub-src"].forEach(rmS);

    if (showClusters && clusters.length > 0 && !selectedRider) {
      map.addSource("clusters-src", {
        type: "geojson",
        data: {
          type: "FeatureCollection",
          features: clusters.map((c) => ({
            type: "Feature",
            properties: { parcel_count: c.parcel_count },
            geometry: { type: "Point", coordinates: [c.lng, c.lat] },
          })),
        },
      });
      map.addLayer({
        id: "clusters-layer",
        type: "circle",
        source: "clusters-src",
        paint: {
          "circle-radius": ["interpolate", ["linear"], ["get", "parcel_count"], 2, 16, 40, 36],
          "circle-color": "#0B3D91",
          "circle-opacity": 0.1,
          "circle-stroke-color": "#0B3D91",
          "circle-stroke-width": 1.2,
          "circle-stroke-opacity": 0.35,
        },
      });
    }

    if (mode === "diff" && beforeRoutes && afterRoutes) {
      map.addSource("routes-before-src", {
        type: "geojson",
        data: routesToGeoJson(hub, beforeRoutes, selectedRider),
      });
      map.addLayer({
        id: "routes-before",
        type: "line",
        source: "routes-before-src",
        paint: {
          "line-color": "#64748b",
          "line-width": 1.8,
          "line-opacity": 0.5,
          "line-dasharray": [2, 2],
        },
      });
      const changedSet = new Set(changedRiders);
      const afterGeo = routesToGeoJson(hub, afterRoutes, selectedRider);
      afterGeo.features = afterGeo.features.map((f) => ({
        ...f,
        properties: {
          ...f.properties,
          color: changedSet.has(f.properties.rider_id) ? "#dc2626" : f.properties.color,
          width: changedSet.has(f.properties.rider_id) ? 3.4 : 1.8,
          opacity: changedSet.has(f.properties.rider_id) ? 0.92 : 0.4,
        },
      }));
      map.addSource("routes-after-src", { type: "geojson", data: afterGeo });
      map.addLayer({
        id: "routes-after",
        type: "line",
        source: "routes-after-src",
        paint: {
          "line-color": ["get", "color"],
          "line-width": ["get", "width"],
          "line-opacity": ["get", "opacity"],
        },
      });
    } else {
      const chosen = mode === "baseline" ? baselineRoutes : routes;
      if (chosen.length > 0) {
        map.addSource("routes-main-src", {
          type: "geojson",
          data: routesToGeoJson(hub, chosen, selectedRider),
        });
        map.addLayer({
          id: "routes-main",
          type: "line",
          source: "routes-main-src",
          paint: {
            "line-color": mode === "baseline" ? "#64748b" : ["get", "color"],
            "line-width": mode === "baseline" ? 1.6 : ["get", "width"],
            "line-opacity": mode === "baseline" ? 0.55 : ["get", "opacity"],
          },
        });
      }
    }

    if (visibleStops.length > 0) {
      map.addSource("stops-src", {
        type: "geojson",
        data: {
          type: "FeatureCollection",
          features: visibleStops.map((s) => ({
            type: "Feature",
            properties: {
              stop_id: s.stop_id,
              p_fail: s.p_fail_avg,
              parcels: s.parcel_count,
            },
            geometry: { type: "Point", coordinates: [s.lng, s.lat] },
          })),
        },
      });
      map.addLayer({
        id: "stops-layer",
        type: "circle",
        source: "stops-src",
        paint: {
          "circle-radius": ["interpolate", ["linear"], ["get", "parcels"], 1, 5.2, 6, 8.5, 25, 14],
          "circle-color": [
            "interpolate",
            ["linear"],
            ["get", "p_fail"],
            0.05, "#138808",
            0.22, "#e67e00",
            0.38, "#dc2626",
          ],
          "circle-opacity": 0.94,
          "circle-stroke-color": "#ffffff",
          "circle-stroke-width": 1.6,
        },
      });

      const clickHandler = (e: maplibregl.MapMouseEvent & { features?: maplibregl.MapGeoJSONFeature[] }) => {
        const sid = e.features?.[0]?.properties?.stop_id;
        const found = stops.find((x) => x.stop_id === sid);
        if (found) onSelectStop(found);
      };
      map.on("click", "stops-layer", clickHandler);
      map.on("mouseenter", "stops-layer", () => {
        map.getCanvas().style.cursor = "pointer";
      });
      map.on("mouseleave", "stops-layer", () => {
        map.getCanvas().style.cursor = "";
      });
    }

    map.addSource("hub-src", {
      type: "geojson",
      data: {
        type: "FeatureCollection",
        features: [
          {
            type: "Feature",
            properties: { name: hub.name },
            geometry: { type: "Point", coordinates: [hub.lng, hub.lat] },
          },
        ],
      },
    });
    map.addLayer({
      id: "hub-layer",
      type: "circle",
      source: "hub-src",
      paint: {
        "circle-radius": 10,
        "circle-color": "#0B3D91",
        "circle-stroke-color": "#ffffff",
        "circle-stroke-width": 3.5,
      },
    });
  }, [mapReady, hub, stops, visibleStops, clusters, routes, baselineRoutes, beforeRoutes, afterRoutes, changedRiders, mode, showClusters, dark, selectedRider, onSelectStop]);

  return (
    <div className="rounded-2xl border-2 border-border bg-surface overflow-hidden shadow-sm flex flex-col">
      <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 border-b-2 border-border bg-surface-2">
        <div>
          <h3 className="text-sm font-extrabold text-[#0B3D91] dark:text-sky-400">
            Bengaluru Dispatch Map (One Polyline per Trip, Colored by Wave)
          </h3>
          <p className="text-xs text-muted">
            Click any stop dot to view SHAP failure reasons &amp; DIGIPIN suggestion
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <button
            onClick={() => setMode("optimised")}
            className={`px-3 py-1.5 rounded-xl border-2 font-bold transition ${
              mode === "optimised"
                ? "bg-[#0B3D91] border-[#0B3D91] text-white shadow"
                : "bg-surface border-border text-ink hover:border-[#0B3D91]"
            }`}
          >
            DropWise Waves
          </button>
          <button
            onClick={() => setMode("baseline")}
            disabled={baselineRoutes.length === 0}
            className={`px-3 py-1.5 rounded-xl border-2 font-bold transition disabled:opacity-40 ${
              mode === "baseline"
                ? "bg-slate-700 border-slate-700 text-white shadow"
                : "bg-surface border-border text-ink hover:border-slate-600"
            }`}
          >
            Today (a)
          </button>
          {beforeRoutes && afterRoutes && (
            <button
              onClick={() => setMode("diff")}
              className={`px-3 py-1.5 rounded-xl border-2 font-bold transition ${
                mode === "diff"
                  ? "bg-rose-600 border-rose-600 text-white shadow"
                  : "bg-surface border-rose-300 text-rose-700"
              }`}
            >
              Before / After Diff
            </button>
          )}
          <label className="ml-1 inline-flex items-center gap-1.5 font-semibold text-ink cursor-pointer">
            <input
              type="checkbox"
              checked={showClusters}
              onChange={(e) => setShowClusters(e.target.checked)}
              className="accent-[#0B3D91] h-4 w-4"
            />
            Clusters
          </label>
          <label className="inline-flex items-center gap-1.5 font-semibold text-ink cursor-pointer">
            <input
              type="checkbox"
              checked={showStopList || tilesFailed}
              onChange={(e) => setShowStopList(e.target.checked)}
              className="accent-[#0B3D91] h-4 w-4"
            />
            Stop list
          </label>
        </div>
      </div>

      {routes.length > 0 && (
        <div className="px-3 py-2 border-b border-border bg-surface flex items-center gap-1.5 overflow-x-auto text-[11px]">
          <button
            onClick={() => {
              setSelectedRider(null);
              onClearPincode();
            }}
            className={`shrink-0 rounded-lg border px-2.5 py-1 font-bold transition ${
              !selectedRider && !selectedPincode
                ? "bg-[#0B3D91] border-[#0B3D91] text-white"
                : "bg-surface-2 border-border text-ink hover:border-[#0B3D91]"
            }`}
          >
            All ({routes.length})
          </button>
          {selectedPincode && (
            <button
              onClick={onClearPincode}
              className="shrink-0 rounded-lg border-2 border-amber-500 bg-amber-100 px-2.5 py-1 font-bold text-amber-900"
            >
              Pincode: {selectedPincode} ×
            </button>
          )}
          {routes.map((r) => {
            const active = selectedRider === r.rider_id;
            return (
              <button
                key={r.rider_id}
                onClick={() => setSelectedRider(active ? null : r.rider_id)}
                className={`shrink-0 inline-flex items-center gap-1.5 rounded-lg border px-2 py-1 font-mono font-semibold transition ${
                  active
                    ? "bg-[#0B3D91] border-[#0B3D91] text-white shadow"
                    : "bg-surface-2 border-border text-ink hover:border-[#0B3D91]"
                }`}
              >
                {r.rider_id.replace("RDR-", "R")}
                <span className="opacity-70">{r.trips_count ?? 1}w</span>
                <span className="opacity-70">{r.distance_km.toFixed(1)}k</span>
              </button>
            );
          })}
        </div>
      )}

      {tilesFailed && (
        <div className="px-4 py-2 bg-amber-50 dark:bg-amber-500/15 border-b border-amber-300 text-xs font-semibold text-amber-900 dark:text-amber-200 flex items-center gap-2">
          <WifiOff className="w-4 h-4 shrink-0" />
          Map tiles could not load (offline or blocked). Routes and stop coordinates are drawn on a plain grid, and all stops are listed below.
        </div>
      )}

      <div className="relative h-[440px] w-full">
        <div ref={containerRef} className="h-full w-full" />
        <div className="absolute bottom-3 left-3 rounded-xl bg-white/95 dark:bg-slate-900/90 border-2 border-border px-3.5 py-2 text-[11px] font-semibold flex flex-wrap items-center gap-3 shadow-lg">
          <span className="inline-flex items-center gap-1.5 text-ink">
            <span className="w-4 h-1 rounded bg-[#0B3D91]" /> Wave 1 (09:00)
          </span>
          <span className="inline-flex items-center gap-1.5 text-ink">
            <span className="w-4 h-1 rounded bg-[#e67e00]" /> Wave 2 (12:00)
          </span>
          <span className="inline-flex items-center gap-1.5 text-ink">
            <span className="w-4 h-1 rounded bg-[#138808]" /> Wave 3 (15:00)
          </span>
          <span className="text-muted">|</span>
          <span className="inline-flex items-center gap-1 text-ink">
            <span className="w-2.5 h-2.5 rounded-full bg-[#138808]" /> Low
          </span>
          <span className="inline-flex items-center gap-1 text-ink">
            <span className="w-2.5 h-2.5 rounded-full bg-[#e67e00]" /> Med
          </span>
          <span className="inline-flex items-center gap-1 text-ink">
            <span className="w-2.5 h-2.5 rounded-full bg-[#dc2626]" /> High risk
          </span>
          {mode === "diff" && (
            <span className="text-rose-600 font-bold">Red = Re-planned · Dashed = Prior</span>
          )}
        </div>
      </div>

      {/* Offline / accessible Stops List */}
      {(showStopList || tilesFailed) && visibleStops.length > 0 && (
        <div className="border-t-2 border-border p-3 max-h-64 overflow-y-auto bg-surface">
          <div className="text-xs font-bold text-ink mb-2">
            Stops List ({visibleStops.length} stops)
          </div>
          <table className="w-full text-[11px]">
            <thead>
              <tr className="border-b border-border text-muted text-left">
                <th className="py-1 pr-2">Stop</th>
                <th className="py-1 px-2">Area / Pincode</th>
                <th className="py-1 px-2">DIGIPIN</th>
                <th className="py-1 px-2 text-right">Parcels</th>
                <th className="py-1 pl-2 text-right">Avg Risk</th>
              </tr>
            </thead>
            <tbody className="font-mono">
              {visibleStops.slice(0, 100).map((s) => (
                <tr
                  key={s.stop_id}
                  onClick={() => onSelectStop(s)}
                  className="border-b border-border/50 hover:bg-surface-2 cursor-pointer"
                >
                  <td className="py-1 pr-2 font-bold text-ink">{s.stop_id}</td>
                  <td className="py-1 px-2 font-sans text-muted">{s.society_name} ({s.pincode})</td>
                  <td className="py-1 px-2">{s.digipin}</td>
                  <td className="py-1 px-2 text-right">{s.parcel_count}</td>
                  <td className="py-1 pl-2 text-right">{(s.p_fail_avg * 100).toFixed(1)}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
