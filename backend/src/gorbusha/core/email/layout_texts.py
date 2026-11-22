"""The words of the layout around every mail: why it came, how to leave, where to ask.

User-facing text in the 16 platform languages (CLAUDE.md "Language"), not model-facing.
"""

from types import MappingProxyType
from typing import Final

type LayoutTexts = MappingProxyType[str, str]

_TEXTS: Final = {
    "en": {
        "account": "You received this email because it concerns your Gorbusha account.",
        "notification": (
            "You received this email because notifications are on in your Gorbusha settings."
        ),
        "newsletter": "You received this email because you subscribed to Gorbusha news.",
        "unsubscribe": "Unsubscribe",
        "questions": "Questions? Write to",
    },
    "zh-Hant": {
        "account": "您收到這封郵件，是因為它與您的 Gorbusha 帳戶有關。",
        "notification": "您收到這封郵件，是因為您在 Gorbusha 設定中開啟了通知。",
        "newsletter": "您收到這封郵件，是因為您訂閱了 Gorbusha 的消息。",
        "unsubscribe": "取消訂閱",
        "questions": "有問題嗎？請寫信至",
    },
    "es": {
        "account": "Recibes este correo porque se refiere a tu cuenta de Gorbusha.",
        "notification": (
            "Recibes este correo porque tienes las notificaciones activadas en la "
            "configuración de Gorbusha."
        ),
        "newsletter": "Recibes este correo porque te suscribiste a las novedades de Gorbusha.",
        "unsubscribe": "Cancelar suscripción",
        "questions": "¿Preguntas? Escribe a",
    },
    "ru": {
        "account": "Вы получили это письмо, потому что оно касается вашего аккаунта Gorbusha.",
        "notification": (
            "Вы получили это письмо, потому что в настройках Gorbusha включены уведомления."
        ),
        "newsletter": "Вы получили это письмо, потому что подписались на новости Gorbusha.",
        "unsubscribe": "Отписаться",
        "questions": "Есть вопросы? Пишите на",
    },
    "hi": {
        "account": "आपको यह ईमेल इसलिए मिला है क्योंकि यह आपके Gorbusha खाते से जुड़ा है।",
        "notification": ("आपको यह ईमेल इसलिए मिला है क्योंकि आपकी Gorbusha सेटिंग्स में सूचनाएँ चालू हैं।"),
        "newsletter": "आपको यह ईमेल इसलिए मिला है क्योंकि आपने Gorbusha की ख़बरों की सदस्यता ली है।",
        "unsubscribe": "सदस्यता रद्द करें",
        "questions": "कोई सवाल? लिखें",
    },
    "ar": {
        "account": "تلقيت هذه الرسالة لأنها تتعلق بحسابك في Gorbusha.",
        "notification": "تلقيت هذه الرسالة لأن الإشعارات مفعّلة في إعدادات Gorbusha.",
        "newsletter": "تلقيت هذه الرسالة لأنك اشتركت في أخبار Gorbusha.",
        "unsubscribe": "إلغاء الاشتراك",
        "questions": "لديك أسئلة؟ راسلنا على",
    },
    "pt-BR": {
        "account": "Você recebeu este e-mail porque ele diz respeito à sua conta Gorbusha.",
        "notification": (
            "Você recebeu este e-mail porque as notificações estão ativadas nas "
            "configurações do Gorbusha."
        ),
        "newsletter": "Você recebeu este e-mail porque assinou as novidades do Gorbusha.",
        "unsubscribe": "Cancelar inscrição",
        "questions": "Dúvidas? Escreva para",
    },
    "fr": {
        "account": "Vous recevez cet e-mail car il concerne votre compte Gorbusha.",
        "notification": (
            "Vous recevez cet e-mail car les notifications sont activées dans vos "
            "paramètres Gorbusha."
        ),
        "newsletter": "Vous recevez cet e-mail car vous êtes abonné aux actualités de Gorbusha.",
        "unsubscribe": "Se désabonner",
        "questions": "Des questions ? Écrivez à",
    },
    "it": {
        "account": "Hai ricevuto questa email perché riguarda il tuo account Gorbusha.",
        "notification": (
            "Hai ricevuto questa email perché le notifiche sono attive nelle "
            "impostazioni di Gorbusha."
        ),
        "newsletter": "Hai ricevuto questa email perché sei iscritto alle novità di Gorbusha.",
        "unsubscribe": "Annulla l’iscrizione",
        "questions": "Domande? Scrivi a",
    },
    "de": {
        "account": "Sie erhalten diese E-Mail, weil sie Ihr Gorbusha-Konto betrifft.",
        "notification": (
            "Sie erhalten diese E-Mail, weil Benachrichtigungen in Ihren "
            "Gorbusha-Einstellungen aktiviert sind."
        ),
        "newsletter": (
            "Sie erhalten diese E-Mail, weil Sie die Gorbusha-Neuigkeiten abonniert haben."
        ),
        "unsubscribe": "Abmelden",
        "questions": "Fragen? Schreiben Sie an",
    },
    "ja": {
        "account": "このメールは、お客様の Gorbusha アカウントに関するものとしてお送りしています。",
        "notification": (
            "このメールは、Gorbusha の設定で通知がオンになっているためお送りしています。"
        ),
        "newsletter": "このメールは、Gorbusha のお知らせを購読されているためお送りしています。",
        "unsubscribe": "配信を停止",
        "questions": "ご質問は次の宛先へ：",
    },
    "ko": {
        "account": "Gorbusha 계정과 관련된 메일이라 이 메일을 받으셨습니다.",
        "notification": "Gorbusha 설정에서 알림이 켜져 있어 이 메일을 받으셨습니다.",
        "newsletter": "Gorbusha 소식을 구독하셔서 이 메일을 받으셨습니다.",
        "unsubscribe": "수신 거부",
        "questions": "문의 사항은 다음 주소로 보내 주세요:",
    },
    "id": {
        "account": "Anda menerima email ini karena berkaitan dengan akun Gorbusha Anda.",
        "notification": (
            "Anda menerima email ini karena notifikasi aktif di pengaturan Gorbusha Anda."
        ),
        "newsletter": "Anda menerima email ini karena berlangganan kabar dari Gorbusha.",
        "unsubscribe": "Berhenti berlangganan",
        "questions": "Ada pertanyaan? Tulis ke",
    },
    "tr": {
        "account": "Bu e-postayı Gorbusha hesabınızla ilgili olduğu için aldınız.",
        "notification": "Bu e-postayı Gorbusha ayarlarınızda bildirimler açık olduğu için aldınız.",
        "newsletter": "Bu e-postayı Gorbusha haberlerine abone olduğunuz için aldınız.",
        "unsubscribe": "Abonelikten çık",
        "questions": "Sorularınız mı var? Yazın:",
    },
    "vi": {
        "account": "Bạn nhận được email này vì nó liên quan đến tài khoản Gorbusha của bạn.",
        "notification": (
            "Bạn nhận được email này vì thông báo đang bật trong cài đặt Gorbusha của bạn."
        ),
        "newsletter": "Bạn nhận được email này vì bạn đã đăng ký nhận tin từ Gorbusha.",
        "unsubscribe": "Hủy đăng ký",
        "questions": "Có câu hỏi? Hãy viết đến",
    },
    "nl": {
        "account": "Je ontvangt deze e-mail omdat hij over je Gorbusha-account gaat.",
        "notification": (
            "Je ontvangt deze e-mail omdat meldingen aanstaan in je Gorbusha-instellingen."
        ),
        "newsletter": (
            "Je ontvangt deze e-mail omdat je je hebt aangemeld voor nieuws van Gorbusha."
        ),
        "unsubscribe": "Uitschrijven",
        "questions": "Vragen? Schrijf naar",
    },
}
LAYOUT_TEXTS: Final = MappingProxyType(
    {locale: MappingProxyType(texts) for locale, texts in _TEXTS.items()}
)
