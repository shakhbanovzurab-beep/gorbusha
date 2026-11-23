# Whiteboards

**Goal:** a Miro-like section of the cabinet: an infinite canvas per board, shared by an
account, edited by several people at once, saved by the server.

## Where it lives

- `/app/whiteboards` and `/store/whiteboards`: the account's boards.
- `/app/whiteboards/:id` and `/store/whiteboards/:id`: the canvas.
- Personal boards exist for a person without a panel account; account boards carry the
  organization and are visible to every active member.

## Data and API

`whiteboards` (owner, optional `org_id`, title, timestamps) and `whiteboard_scenes` (one row
per board: elements, images, version, last editor). The policy `whiteboard_scope` admits a
personal board to its owner and an account board to its account's members.

- New boards start blank or from a flowchart/retro template.
- `GET/POST /v1/whiteboards`
- `GET/PATCH/DELETE /v1/whiteboards/{id}`
- `POST /v1/whiteboards/{id}/duplicate`
- `GET/PUT /v1/whiteboards/{id}/scene` — optimistic `version`; a stale save is `409
  scene_stale` with the current version; limits are 20 000 elements, 4 MiB of elements and
  8 MiB of images.
- `WS /v1/whiteboards/{id}/live` — patches, cursors and presence through Valkey; routed to
  the `ws` role by the edge and the Vite `api` proxy.

The editor saves after 900 ms of inactivity, retries a network failure, and on a version
conflict reloads, merges remote elements and saves again. Other editors receive changed
elements only; `reconcileElements` keeps their own undo stack separate.

## The canvas

The canvas uses the excalidraw engine under the cabinet's theme tokens: Gorbusha name,
grid, radii and colours; no library tab, help link, logo or promotion. The top-right tools
export PNG and JSON. The engine's MIT notice is in [NOTICE.md](../../NOTICE.md); no
user-facing mention of it is shown.

## Not in this release

Comments, version history snapshots, public share links, offline mode and server-side PDF
export are later packages. The board itself, account sharing, live cursors and presence,
autosave and PNG/JSON export are live.
