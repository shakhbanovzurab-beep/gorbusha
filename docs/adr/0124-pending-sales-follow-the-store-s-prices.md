# ADR 0124 — Pending sales follow the store's prices, and a deleted sale stays deleted

- **Status:** accepted on 2026-12-23 with the owner's order to release it.
- **Amends:** the Telegram showcase's price sync (`OrderPriceSync`, now removed) and the reading of price
  lists of [ADR 0096](0096-one-price-intake-with-a-model.md).

## Context

The owner reported three faults: a new markup did not reach the sales awaiting payment, goods stopped
following the markup after a price list was replaced, and deleted sales came back after a replacement.
They had common causes.

| Cause | Effect |
|---|---|
| Saving the markup told nobody | pending sales kept the old price |
| A new purchase price wrote its marked-up result as the good's own retail price, and so did saving a card with the price it showed | the good no longer followed the markup |
| The only, unlabelled price column of a list was read with the meaning the model guessed, usually `retail` | the purchase price stayed empty or old, and the markup had nothing to work on |
| Prices were announced in a second transaction after the import's own | a failure between them left sales at old prices with no retry |
| The showcase answered a price change by recording every open request as a sale again | a deleted sale was created anew, and a sale paid in the cabinet could return to `pending` |

## Decision

1. **The sales slice reprices its own sales.** `PendingSalePrices` is behind the sales port
   `PENDING_SALE_PRICES`. It updates existing sales whose status is `pending`, of every channel, by SKU
   regardless of case. It never creates a sale and never touches a paid or refunded one. A line whose SKU
   has no price keeps the price it was sold at; an unknown purchase price keeps the line's cost.
2. **Prices and sales commit together.** The markup, an edit of a good and an import announce prices in
   their own transaction. The markup and an import announce every good, which also mends a sale left behind.
3. **One lock per account.** `lock_account_trade` orders price writers, new requests, request statuses and
   sale deletions, so none works from a price or a sale another is replacing. A request takes the prices of
   its own transaction, not those the buyer's screen was drawn from.
4. **Deleting a sale deletes what it came from.** `SALE_ORIGINS` lets the slice that wrote a sale delete or
   reprice its own record in the same transaction. The showcase deletes the request with its lines, so
   nothing is left to write the sale again. This is a real deletion: the buyer no longer sees the request.
5. **A good keeps its own price only when it differs from the markup's.** A new purchase price returns the
   good to the markup, unless the list states a retail price itself.
6. **A lone price means what the document says.** When a sheet or a line has one price, the model's
   meaning stands only if the file name, the sheet name or the text states it; otherwise it is `base`,
   which a store reads as its purchase price. This applies to cached plans too. Several price columns keep
   the meanings the model told apart.
7. **A store's basket and favorites in the bot show current prices**, not those saved with the good.

## Consequences

- Goods misread before this change keep the wrong explicit price until their data is repaired; the code
  cannot tell them from prices the store set by hand.
- Requests whose sale was deleted before this change still exist, and a change of their status would record
  the sale again until they are deleted.
- A delivered purchase order that changes a good's cost reaches pending sales at the next change of the
  markup, of the price list or of that good, not at the delivery.
- A supplier's basket in the bot keeps its saved prices until the checkout, which reads them live.

## Alternatives rejected

- **A mark on the request that its sale was deleted:** hides the row instead of deleting it.
- **An event after the commit:** the bot and the sales would disagree until it is handled.
