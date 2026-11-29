"""How Leo's store-order write cards read, in the 16 platform languages."""

from typing import Final

from gorbusha.core.agent_tools.previews import PreviewField, PreviewWording

ACTION: Final = {
    "draft": {
        "en": "Change the order draft", "ru": "Изменить черновик заказа",
        "de": "Bestellentwurf ändern", "fr": "Modifier le brouillon de commande",
        "es": "Cambiar el borrador del pedido", "it": "Modifica la bozza d’ordine",
        "pt-BR": "Alterar o rascunho do pedido", "nl": "Bestelontwerp wijzigen",
        "tr": "Sipariş taslağını değiştir", "ar": "تعديل مسودة الطلب",
        "hi": "ऑर्डर ड्राफ़्ट बदलें", "id": "Ubah draf pesanan",
        "ja": "注文の下書きを変更", "ko": "주문 초안 변경",
        "vi": "Sửa bản nháp đơn hàng", "zh-Hant": "修改訂單草稿",
    },
    "send": {
        "en": "Send the order draft", "ru": "Отправить черновик заказа",
        "de": "Bestellentwurf senden", "fr": "Envoyer le brouillon de commande",
        "es": "Enviar el borrador del pedido", "it": "Invia la bozza d’ordine",
        "pt-BR": "Enviar o rascunho do pedido", "nl": "Bestelontwerp versturen",
        "tr": "Sipariş taslağını gönder", "ar": "إرسال مسودة الطلب",
        "hi": "ऑर्डर ड्राफ़्ट भेजें", "id": "Kirim draf pesanan",
        "ja": "注文の下書きを送信", "ko": "주문 초안 보내기",
        "vi": "Gửi bản nháp đơn hàng", "zh-Hant": "傳送訂單草稿",
    },
    "status": {
        "en": "Change the order status", "ru": "Изменить статус заказа",
        "de": "Bestellstatus ändern", "fr": "Modifier le statut de la commande",
        "es": "Cambiar el estado del pedido", "it": "Cambia lo stato dell’ordine",
        "pt-BR": "Alterar o status do pedido", "nl": "Bestelstatus wijzigen",
        "tr": "Sipariş durumunu değiştir", "ar": "تعديل حالة الطلب",
        "hi": "ऑर्डर की स्थिति बदलें", "id": "Ubah status pesanan",
        "ja": "注文のステータスを変更", "ko": "주문 상태 변경",
        "vi": "Đổi trạng thái đơn hàng", "zh-Hant": "修改訂單狀態",
    },
}  # fmt: skip

ORDER: Final = PreviewWording(
    key="agent.orders.action",
    params=("action", "count", "number"),
    title={code: "{action}" for code in ACTION["draft"]},
    fields=(
        PreviewField("action", {
            "en": "Action", "ru": "Действие", "de": "Aktion", "fr": "Action", "es": "Acción",
            "it": "Azione", "pt-BR": "Ação", "nl": "Actie", "tr": "İşlem", "ar": "الإجراء",
            "hi": "क्रिया", "id": "Tindakan", "ja": "操作", "ko": "작업", "vi": "Hành động",
            "zh-Hant": "動作",
        }, ACTION),
        PreviewField("count", {
            "en": "Items", "ru": "Позиций", "de": "Positionen", "fr": "Lignes",
            "es": "Líneas", "it": "Righe", "pt-BR": "Itens", "nl": "Regels",
            "tr": "Kalem", "ar": "البنود", "hi": "आइटम", "id": "Item", "ja": "明細",
            "ko": "항목", "vi": "Mục", "zh-Hant": "項目",
        }),
        PreviewField("number", {
            "en": "Order", "ru": "Заказ", "de": "Bestellung", "fr": "Commande",
            "es": "Pedido", "it": "Ordine", "pt-BR": "Pedido", "nl": "Bestelling",
            "tr": "Sipariş", "ar": "الطلب", "hi": "ऑर्डर", "id": "Pesanan",
            "ja": "注文", "ko": "주문", "vi": "Đơn hàng", "zh-Hant": "訂單",
        }),
    ),
)  # fmt: skip
