"""What a product's name and a store's category name say, read into one shape.

A store files the suppliers' goods into its own categories by comparing the two (ADR 0128).
"""

from gorbusha.features.catalog.domain.traits import GoodTraits, category_traits

__all__ = ["GoodTraits", "category_traits"]
