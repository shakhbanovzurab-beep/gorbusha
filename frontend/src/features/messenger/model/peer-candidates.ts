import type { CallLink } from "./call-link";
import type { CallFrame } from "./call-transport";

/** Адреса собеседника: чьи принимать и куда деть пришедшие раньше соединения. */
export class PeerCandidates {
  /** Устройство, с которым идёт этот звонок; до ответа неизвестно. */
  device: string | null = null;
  private link: CallLink | null = null;
  private early: RTCIceCandidateInit[] = [];

  connect(link: CallLink): void {
    this.link = link;
    for (const candidate of this.early.splice(0)) link.candidate(candidate);
  }

  take(frame: CallFrame): void {
    // Адреса второго устройства, которое ответило позже, к этому соединению не относятся.
    if (this.device !== null && frame.device !== this.device) return;
    if (typeof frame.candidate !== "object" || frame.candidate === null) return;
    const candidate = frame.candidate as RTCIceCandidateInit;
    if (this.link) this.link.candidate(candidate);
    else this.early.push(candidate);
  }
}
