"""How Leo's purchase card reads, in the 16 platform languages."""

from typing import Final

from gorbusha.core.agent_tools.previews import PreviewField, PreviewWording

PURCHASE_WORDING: Final = PreviewWording(
    key="agent.orders.purchase",
    params=("orders", "units", "total", "lines"),
    title={
        "en": "Place a purchase", "ru": "Оформить закупку", "de": "Einkauf aufgeben",
        "fr": "Passer un achat", "es": "Hacer una compra", "it": "Effettua un acquisto",
        "pt-BR": "Fazer uma compra", "nl": "Inkoop plaatsen", "tr": "Satın alma ver",
        "ar": "تنفيذ عملية شراء", "hi": "खरीद ऑर्डर दें", "id": "Lakukan pembelian",
        "ja": "仕入れを発注", "ko": "구매 주문하기", "vi": "Đặt mua hàng", "zh-Hant": "下採購單",
    },
    fields=(
        PreviewField("orders", {
            "en": "Orders", "ru": "Заказов", "de": "Bestellungen", "fr": "Commandes",
            "es": "Pedidos", "it": "Ordini", "pt-BR": "Pedidos", "nl": "Bestellingen",
            "tr": "Sipariş", "ar": "الطلبات", "hi": "ऑर्डर", "id": "Pesanan", "ja": "注文数",
            "ko": "주문", "vi": "Đơn hàng", "zh-Hant": "訂單",
        }),
        PreviewField("units", {
            "en": "Units", "ru": "Штук", "de": "Stück", "fr": "Unités", "es": "Unidades",
            "it": "Pezzi", "pt-BR": "Unidades", "nl": "Stuks", "tr": "Adet", "ar": "الوحدات",
            "hi": "इकाइयाँ", "id": "Unit", "ja": "数量", "ko": "수량", "vi": "Số lượng",
            "zh-Hant": "數量",
        }),
        PreviewField("total", {
            "en": "Total", "ru": "Итого", "de": "Gesamt", "fr": "Total", "es": "Total",
            "it": "Totale", "pt-BR": "Total", "nl": "Totaal", "tr": "Toplam", "ar": "الإجمالي",
            "hi": "कुल", "id": "Total", "ja": "合計", "ko": "합계", "vi": "Tổng cộng",
            "zh-Hant": "總計",
        }),
    ),
    body="lines",
)  # fmt: skip
