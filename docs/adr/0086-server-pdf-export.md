# 0086 — PDF catalogues are rendered on the server with a bundled font

- **Status:** accepted by the owner on 2026-12-05.
- **Context:** the store's export offered PDF through the browser's print dialog. That is not
  a file, depends on the client's fonts and fails for Cyrillic in some browsers.

## Decision

1. `POST /v1/store/export/pdf` accepts the visible rows (at most 1000) and returns an A4
   landscape PDF file.
2. The backend renders it with `fpdf2` and the bundled `DejaVuSans.ttf`; the font travels in
   the image under `gorbusha/assets`, with its licence. No host font is assumed.
3. The endpoint is store-only and uses the same session as the catalogue. The file name is
   RFC 5987 encoded so Russian titles survive.
4. CSV, Markdown and XLSX stay client-built; PDF is the only format that needs a server
   generator.

## Consequences

- `fpdf2` and `fonttools` are runtime dependencies; the image grows by the font (about 740 KB).
- The store export dialog uploads the visible rows and downloads the returned blob.
