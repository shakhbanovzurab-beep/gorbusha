import { callApi } from "../api/call-api";

/** Leaving the lobby before entering ends the owner's room, so no ghost live meeting remains. */
export const endLobbyRoom = (roomId: string): Promise<unknown> => callApi.end(roomId);
