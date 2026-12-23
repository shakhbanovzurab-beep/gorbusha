"""The catalogue's charts as the API answers them."""

from decimal import Decimal

from pydantic import BaseModel

from gorbusha.features.catalog.application.catalog_facts import CatalogAnalyticsFacts


class SupplierStatOut(BaseModel):
    """How often a supplier wins the cheapest offer."""

    name: str
    wins: int
    offers: int


class CountryStatOut(BaseModel):
    """How many offers a country brought and how often one was the cheapest."""

    code: str
    wins: int
    offers: int


class OpportunityOut(BaseModel):
    """A product whose offers differ in price."""

    name: str
    best: Decimal
    highest: Decimal
    spread: Decimal
    margin_percent: Decimal


class CatalogAnalyticsOut(BaseModel):
    """The aggregates behind the catalogue's analytics tab."""

    products: int
    offers: int
    suppliers: int
    in_stock: int
    average_margin_percent: Decimal
    savings: Decimal
    suppliers_top: list[SupplierStatOut]
    countries_top: list[CountryStatOut]
    opportunities: list[OpportunityOut]


def analytics_out(facts: CatalogAnalyticsFacts) -> CatalogAnalyticsOut:
    return CatalogAnalyticsOut(
        products=facts.products,
        offers=facts.offers,
        suppliers=facts.suppliers,
        in_stock=facts.in_stock,
        average_margin_percent=facts.average_margin_percent,
        savings=facts.savings,
        suppliers_top=[
            SupplierStatOut(name=item.name, wins=item.wins, offers=item.offers)
            for item in facts.suppliers_top
        ],
        countries_top=[
            CountryStatOut(code=item.code, wins=item.wins, offers=item.offers)
            for item in facts.countries_top
        ],
        opportunities=[
            OpportunityOut(
                name=item.name,
                best=item.best,
                highest=item.highest,
                spread=item.spread,
                margin_percent=item.margin_percent,
            )
            for item in facts.opportunities
        ],
    )
