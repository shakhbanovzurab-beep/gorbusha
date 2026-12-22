import { toast } from "sonner";

import { sendCamera, tellCallState } from "./call";
import { deviceErrorText, openCamera } from "./call-devices";
import { useCallStore } from "./call-state";

const read = useCallStore.getState;
let busy = false;

/** Показать камеру себе и собеседнику; звонок могли закончить, пока она открывалась. */
async function turnOn(front: boolean): Promise<void> {
  const { callId } = read();
  const track = await openCamera(front);
  const { callId: now, localStream } = read();
  if (now !== callId || localStream === null) {
    track.stop();
    return;
  }
  await sendCamera(track);
  useCallStore.setState({
    localStream: new MediaStream([...localStream.getAudioTracks(), track]),
    cameraOn: true,
    frontCamera: front,
  });
}

/** Выключенная камера отпускается совсем: её огонёк гаснет, а не светится впустую. */
async function turnOff(): Promise<void> {
  const { localStream } = read();
  for (const track of localStream?.getVideoTracks() ?? []) track.stop();
  useCallStore.setState({ localStream: new MediaStream(localStream?.getAudioTracks() ?? []), cameraOn: false });
  await sendCamera(null);
}

async function change(work: () => Promise<void>): Promise<void> {
  if (busy) return;
  busy = true;
  try {
    await work();
  } catch (error) {
    toast.error("Камера не включилась", { description: deviceErrorText(error) });
  } finally {
    busy = false;
    tellCallState();
  }
}

export const toggleCamera = () => change(() => (read().cameraOn ? turnOff() : turnOn(read().frontCamera)));

/** Передняя или задняя камера. Телефон не открывает вторую, пока занята первая. */
export const flipCamera = () =>
  change(async () => {
    const front = !read().frontCamera;
    await turnOff();
    await turnOn(front);
  });
