# ADR 0128 — Suppliers' goods are filed into the store's own categories

- **Status:** accepted on 2026-12-24 with the owner's order to build all four stages and release them.
- **Amends:** the categories of [ADR 0125](0125-suppliers-goods-sold-on-demand.md).

## Context

The broadcast gave a supplier's good one of ten fixed names ("Смартфоны", "Аудио"). When the store had no
category of that name, one appeared in its tree. A store that keeps "Apple → iPhone → iPhone 18 Pro" got a
second place for the same phones, and every store had to sort by hand. Suppliers group their goods each in
its own way, and 1C will bring four more trees.

## Decision

1. **The store's tree is the only tree.** A supplier's category never becomes a store's category. It is a
   hint about what the good is.
2. **A category is read as a set of demands.** Its name is read by the same rules as a product's name: type,
   brand, model line and number, "Pro" or "Max", memory, country, what an accessory is for. A good goes down
   the tree while nothing contradicts it and stays in the category that says the most about it. The order of
   the levels does not matter. A good with no exact category stays in the nearest true one above.
3. **A doubt is not a guess.** Two equal categories, or none, leave the good without a category. A category
   whose name the rules cannot read ("Новинки", "Уценка") takes nothing by itself, nor do those under it.
4. **The place is computed, not stored.** A new, renamed or moved category acts on the next read, with no job.
   The market placed in one tree is kept in the process's memory, with the tree itself as the key.
5. **A model settles only the doubts.** A task asks about each doubtful model once per tree. It may answer
   with the id of an offered category or with none. An answer that the good's own facts contradict is
   dropped. Without a model the goods stay as the rules left them.
6. **The store has the last word.** It corrects one good, one model in all its variants, or everything of the
   same type and brand. The last two are rules and act on goods that come later. The order is: a decision
   about the good, a rule for the model, a rule for the line, the tree, the model's answer.
7. **The supplier's groups are kept as they are**, in `catalog_supplier_groups`, by the id their source gives:
   a renamed or moved group in 1C stays the same group. A price list's category column is a group too. The
   group decides the type only when the name is uncertain: a model line or the first words of a name are
   certain, a word from the middle of a description ("512Gb SSD", "metal case") is not.
8. **1C comes as CommerceML 2**, one XML or a ZIP, through the same price-list import. XML entities are
   refused and the size is capped.
9. **Nothing the broadcast created earlier is deleted by itself.** No record tells such a category from the
   store's own. The store sees the candidates — top-level categories with one of the ten names, no
   subcategories and none of its own goods — and deletes them with a confirmation.

## Data

`store_supply_rules` (a correction for a model or a line), `store_supply_verdicts` (a model's answer and the
tree it was given for), `store_supply_settings.sorted_basis` (the tree and the market already settled),
`catalog_supplier_groups` and `catalog_products.supplier_group_id`. A deleted category takes its rules and
answers with it.

## Checked

On the four real price lists in `prices/` (3 056 different names) every detected type was compared with the
supplier's own group; the mismatches found were fixed and kept as tests. 680 names have no type, mostly
network equipment, UPS and tools: the model or the store files them. The model's own accuracy has not been
measured on real goods before the release.
After the release one live store's tree (157 categories) and the whole market (1 316 names) were filed: 279
names were in doubt, 190 of them Samsung phones named without their brand ("A36 B/DS"). With the brand's
column read together with the name and the SIM mark ("F/DS") no longer taken for a series, 71 are in doubt,
all 190 stand in their exact series and no good that had a category moved. Of the
model's 41 answers for that store, 35 match the goods' names; the other 6 goods are named by a bare number
and stand in "Apple", their brand's category.
1 500 goods are placed in a tree of 208 categories in about 0.13 s, once per change of the tree.

## Consequences

- A store with no categories sees the suppliers' goods without a category.
- The Telegram showcase shows a category's own goods below its subcategories: a good may now rest in a
  category that has some.
- Two categories of a store still cannot share a name, even in different branches. Lifting that is a separate
  change: goods carry their category by name.
- The types stored on suppliers' existing products do not change until their next import: a markup rule may
  depend on them.
- A live exchange with a supplier's 1C is not built; it needs a real 1C to agree on.

## Alternatives rejected

- **A mapping of each supplier's categories to each store's:** 4 × 200 tables to keep by hand, broken by every
  renamed group, and a group "Apple" does not tell a phone from a case.
- **A model for every good:** slower, paid for on every change, and wrong in a way nobody can explain where
  the name already says everything.
