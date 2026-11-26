/** Whether the cabinet shows the messenger surface itself. */
export function inMessenger(pathname: string): boolean {
  return pathname === "/app/messages" || pathname === "/store/messages";
}
