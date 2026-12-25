import { lazy, Suspense } from "react";
import type { ComponentProps } from "react";

const MapView = lazy(() => import("./MapView"));

export default function LazyMapView(props: ComponentProps<typeof MapView>) {
  return (
    <Suspense fallback={<div className={`map-canvas map-loading ${props.className ?? ""}`} role="status">Loading map…</div>}>
      <MapView {...props} />
    </Suspense>
  );
}
