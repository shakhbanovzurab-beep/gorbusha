import { LiveKitDashboard } from "./livekit-dashboard";

/** Admin › LiveKit: the page heading over the live dashboard. */
export function LiveKitScreen() {
  return (
    <div className="flex flex-col gap-4">
      <LiveKitDashboard />
    </div>
  );
}
