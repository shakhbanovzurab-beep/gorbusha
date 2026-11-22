"""The invitation mail: a one-time link into a supplier or store account (G0.5c)."""

from typing import Final

from gorbusha.core.email.templates import EmailTemplate

INVITATION_MAIL_KEY: Final = "accounts.invitation"

BODY: Final = """
{{ e.heading(t.heading) }}
{% call e.paragraph() %}{{ t.lead }}{% endcall %}
{{ e.button(p.link, t.button) }}
{% call e.note() %}{{ t.note }}{% endcall %}
"""

_TEXTS: Final = {
    "en": {
        "subject": "Invitation to {account} on Gorbusha",
        "preheader": "Join {account} on Gorbusha.",
        "heading": "You are invited",
        "lead": "You have been invited to join {account} as {job_title}.",
        "button": "Accept invitation",
        "note": (
            "The link works once and expires in {days} days. If you were not expecting it,"
            "ignore this email."
        ),
    },
    "zh-Hant": {
        "subject": "邀請加入 Gorbusha 的 {account}",
        "preheader": "加入 Gorbusha 上的 {account}。",
        "heading": "您受邀加入",
        "lead": "您受邀以 {job_title} 身分加入 {account}。",
        "button": "接受邀請",
        "note": "此連結僅能使用一次，{days} 天後失效。若您不預期收到，請忽略此郵件。",
    },
    "es": {
        "subject": "Invitación a {account} en Gorbusha",
        "preheader": "Únete a {account} en Gorbusha.",
        "heading": "Tienes una invitación",
        "lead": "Te han invitado a unirte a {account} como {job_title}.",
        "button": "Aceptar invitación",
        "note": (
            "El enlace funciona una vez y caduca en {days} días. Si no lo esperabas, ignora"
            "este correo."
        ),
    },
    "ru": {
        "subject": "Приглашение в {account} на Gorbusha",
        "preheader": "Присоединяйтесь к {account} на Gorbusha.",
        "heading": "Вас пригласили",
        "lead": "Вас пригласили в {account} на должность «{job_title}».",
        "button": "Принять приглашение",
        "note": (
            "Ссылка работает один раз и действует {days} дней. Если вы не ждали"
            "приглашения, проигнорируйте письмо."
        ),
    },
    "hi": {
        "subject": "Gorbusha पर {account} का निमंत्रण",
        "preheader": "Gorbusha पर {account} से जुड़ें।",
        "heading": "आपको निमंत्रण है",
        "lead": "आपको {account} में {job_title} के रूप में शामिल होने का निमंत्रण है।",
        "button": "निमंत्रण स्वीकार करें",
        "note": (
            "लिंक एक बार काम करता है और {days} दिनों में समाप्त होता है। अगर आप इसकी"
            "अपेक्षा नहीं कर रहे थे, तो यह ईमेल अनदेखा करें।"
        ),
    },
    "ar": {
        "subject": "دعوة إلى {account} على Gorbusha",
        "preheader": "انضم إلى {account} على Gorbusha.",
        "heading": "لديك دعوة",
        "lead": "تمت دعوتك للانضمام إلى {account} بصفة {job_title}.",
        "button": "قبول الدعوة",
        "note": (
            "يعمل الرابط مرة واحدة وتنتهي صلاحيته خلال {days} يومًا. إذا لم تكن تتوقع ذلك،"
            "فتجاهل هذه الرسالة."
        ),
    },
    "pt-BR": {
        "subject": "Convite para {account} no Gorbusha",
        "preheader": "Entre em {account} no Gorbusha.",
        "heading": "Você foi convidado",
        "lead": "Você foi convidado a entrar em {account} como {job_title}.",
        "button": "Aceitar convite",
        "note": (
            "O link funciona uma vez e expira em {days} dias. Se você não esperava, ignore"
            "este e-mail."
        ),
    },
    "fr": {
        "subject": "Invitation à {account} sur Gorbusha",
        "preheader": "Rejoignez {account} sur Gorbusha.",
        "heading": "Vous êtes invité",
        "lead": "Vous êtes invité à rejoindre {account} en tant que {job_title}.",
        "button": "Accepter l’invitation",
        "note": (
            "Le lien fonctionne une fois et expire dans {days} jours. Si vous ne"
            "l’attendiez pas, ignorez cet e-mail."
        ),
    },
    "it": {
        "subject": "Invito a {account} su Gorbusha",
        "preheader": "Unisciti a {account} su Gorbusha.",
        "heading": "Hai un invito",
        "lead": "Sei stato invitato a unirti a {account} come {job_title}.",
        "button": "Accetta invito",
        "note": (
            "Il link funziona una volta e scade tra {days} giorni. Se non lo aspettavi,"
            "ignora questa email."
        ),
    },
    "de": {
        "subject": "Einladung zu {account} auf Gorbusha",
        "preheader": "Tritt {account} auf Gorbusha bei.",
        "heading": "Du bist eingeladen",
        "lead": "Du wurdest eingeladen, {account} als {job_title} beizutreten.",
        "button": "Einladung annehmen",
        "note": (
            "Der Link funktioniert einmal und läuft in {days} Tagen ab. Wenn du ihn nicht"
            "erwartet hast, ignoriere diese E-Mail."
        ),
    },
    "ja": {
        "subject": "Gorbusha の {account} への招待",
        "preheader": "Gorbusha の {account} に参加しましょう。",
        "heading": "招待が届いています",
        "lead": "{account} に {job_title} として参加するよう招待されています。",
        "button": "招待を承認",
        "note": (
            "リンクは一度だけ有効で、{days} 日後に失効します。"
            "心当たりがない場合は、このメールを無視してください。"
        ),
    },
    "ko": {
        "subject": "Gorbusha의 {account} 초대",
        "preheader": "Gorbusha의 {account}에 참여하세요.",
        "heading": "초대를 받았습니다",
        "lead": "{account}에 {job_title}(으)로 참여하도록 초대받았습니다.",
        "button": "초대 수락",
        "note": (
            "링크는 한 번만 작동하며 {days}일 후 만료됩니다. "
            "예상하지 못한 초대라면 이 이메일을 무시하세요."
        ),
    },
    "tr": {
        "subject": "Gorbusha'da {account} daveti",
        "preheader": "Gorbusha'da {account} hesabına katılın.",
        "heading": "Davet edildiniz",
        "lead": "{account} hesabına {job_title} olarak katılmaya davet edildiniz.",
        "button": "Daveti kabul et",
        "note": (
            "Bağlantı bir kez çalışır ve {days} gün içinde sona erer. Beklemiyorsanız bu"
            "e-postayı yok sayın."
        ),
    },
    "vi": {
        "subject": "Lời mời tham gia {account} trên Gorbusha",
        "preheader": "Tham gia {account} trên Gorbusha.",
        "heading": "Bạn được mời",
        "lead": "Bạn được mời tham gia {account} với vai trò {job_title}.",
        "button": "Chấp nhận lời mời",
        "note": (
            "Liên kết chỉ dùng một lần và hết hạn sau {days} ngày. Nếu bạn không mong đợi,"
            "hãy bỏ qua email này."
        ),
    },
    "id": {
        "subject": "Undangan ke {account} di Gorbusha",
        "preheader": "Bergabunglah dengan {account} di Gorbusha.",
        "heading": "Anda diundang",
        "lead": "Anda diundang untuk bergabung dengan {account} sebagai {job_title}.",
        "button": "Terima undangan",
        "note": (
            "Tautan hanya berfungsi sekali dan kedaluwarsa dalam {days} hari. Jika tidak"
            "mengharapkannya, abaikan email ini."
        ),
    },
    "nl": {
        "subject": "Uitnodiging voor {account} op Gorbusha",
        "preheader": "Word lid van {account} op Gorbusha.",
        "heading": "Je bent uitgenodigd",
        "lead": "Je bent uitgenodigd om lid te worden van {account} als {job_title}.",
        "button": "Uitnodiging accepteren",
        "note": (
            "De link werkt één keer en verloopt over {days} dagen. Als je dit niet"
            "verwachtte, negeer deze e-mail."
        ),
    },
}

INVITATION_MAIL: Final = EmailTemplate(
    key=INVITATION_MAIL_KEY,
    body=BODY,
    texts=_TEXTS,
)
