# whiteboards

Boards a person or an account draws on together: Excalidraw scenes saved on the server and edited live by several people.

- Plan: [docs/gorbusha/18-WHITEBOARDS.md](../../../../../docs/gorbusha/18-WHITEBOARDS.md) (G8.13).
- Provides `ACCOUNT_DATA_HANDLERS`: a person's boards and scenes, for export and erasure.

## Tables

`whiteboards` and `whiteboard_scenes` (one scene per board, apart from the list's row so that a list never reads a scene).

## Live editing

`WS /v1/whiteboards/{board_id}/live` on the WS gateway carries patches, cursors and presence between processes over Valkey. The scene is saved with `PUT /v1/whiteboards/{id}/scene`.

## Routes

`/v1/whiteboards`: list, create, read, rename, delete, duplicate, and the scene.

## Leo

`whiteboards.list` and `whiteboards.read` read; `whiteboards.draw`, `.edit_element`, `.delete_element`, `.rename` and `.delete` act after the person approves the card.
