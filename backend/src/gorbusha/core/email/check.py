"""The check mail: what `gorbusha email check` sends to prove the mail path end to end.

It uses every block of the layout — heading, paragraph, code, button, note — so the same
mail shows the operator that SMTP delivers and the owner how the layout looks (F6-D7).
User-facing text in the 16 platform languages.
"""

from typing import Final

from gorbusha.core.email.templates import EmailTemplate

CHECK_BODY: Final = """
{{ e.heading(t.heading) }}
{% call e.paragraph() %}{{ t.lead }}{% endcall %}
{{ e.code(p.sample_code) }}
{{ e.button(p.url, t.button) }}
{% call e.note() %}{{ t.note }}{% endcall %}
"""

_TEXTS: Final = {
    "en": {
        "subject": "Gorbusha mail check",
        "preheader": "If you can read this, mail from Gorbusha reaches you.",
        "heading": "Mail is working",
        "lead": (
            "This is a check message from Gorbusha. If you can read it, our "
            "mail reaches you and looks as it should."
        ),
        "button": "Open Gorbusha",
        "note": (
            "Nothing needs to be done: this message only checks that mail "
            "works. The code above is a sample."
        ),
    },
    "zh-Hant": {
        "subject": "Gorbusha 郵件檢查",
        "preheader": "如果您能看到這封郵件，代表 Gorbusha 的郵件可以送達。",
        "heading": "郵件運作正常",
        "lead": (
            "這是一封來自 Gorbusha 的檢查郵件。如果您能閱讀它，代表我們的郵件能送達您，且顯示正常。"
        ),
        "button": "開啟 Gorbusha",
        "note": ("您無需採取任何行動：這封郵件僅用於檢查郵件是否正常運作。上方的代碼只是範例。"),
    },
    "es": {
        "subject": "Comprobación de correo de Gorbusha",
        "preheader": "Si puedes leer esto, el correo de Gorbusha te llega.",
        "heading": "El correo funciona",
        "lead": (
            "Este es un mensaje de comprobación de Gorbusha. Si puedes "
            "leerlo, nuestro correo te llega y se ve como debe."
        ),
        "button": "Abrir Gorbusha",
        "note": (
            "No tienes que hacer nada: este mensaje solo comprueba que el "
            "correo funciona. El código de arriba es un ejemplo."
        ),
    },
    "ru": {
        "subject": "Проверка почты Gorbusha",
        "preheader": "Если вы видите это письмо, почта Gorbusha до вас доходит.",
        "heading": "Почта работает",
        "lead": (
            "Это проверочное письмо от Gorbusha. Если вы его читаете, наша "
            "почта до вас доходит и выглядит так, как должна."
        ),
        "button": "Открыть Gorbusha",
        "note": (
            "Ничего делать не нужно: письмо только проверяет, что почта "
            "работает. Код выше — пример."
        ),
    },
    "hi": {
        "subject": "Gorbusha ईमेल जाँच",
        "preheader": "अगर आप यह पढ़ पा रहे हैं, तो Gorbusha का ईमेल आप तक पहुँच रहा है।",
        "heading": "ईमेल काम कर रहा है",
        "lead": (
            "यह Gorbusha का एक जाँच संदेश है। अगर आप इसे पढ़ पा रहे हैं, तो "
            "हमारा ईमेल आप तक पहुँचता है और सही दिखता है।"
        ),
        "button": "Gorbusha खोलें",
        "note": (
            "आपको कुछ करने की ज़रूरत नहीं है: यह संदेश सिर्फ़ जाँचता है "
            "कि ईमेल काम कर रहा है। ऊपर का कोड एक उदाहरण है।"
        ),
    },
    "ar": {
        "subject": "فحص بريد Gorbusha",
        "preheader": "إذا كنت تقرأ هذا، فإن بريد Gorbusha يصل إليك.",
        "heading": "البريد يعمل",
        "lead": ("هذه رسالة فحص من Gorbusha. إذا كنت تقرؤها، فإن بريدنا يصل إليك ويظهر كما ينبغي."),
        "button": "افتح Gorbusha",
        "note": ("لا حاجة لأي إجراء: هذه الرسالة تتحقق فقط من عمل البريد. الرمز أعلاه مجرد مثال."),
    },
    "pt-BR": {
        "subject": "Verificação de e-mail do Gorbusha",
        "preheader": "Se você consegue ler isto, o e-mail do Gorbusha chega até você.",
        "heading": "O e-mail está funcionando",
        "lead": (
            "Esta é uma mensagem de verificação do Gorbusha. Se você "
            "consegue lê-la, nosso e-mail chega até você e aparece como "
            "deve."
        ),
        "button": "Abrir o Gorbusha",
        "note": (
            "Não é preciso fazer nada: esta mensagem só verifica se o "
            "e-mail funciona. O código acima é um exemplo."
        ),
    },
    "fr": {
        "subject": "Vérification de l’e-mail Gorbusha",
        "preheader": "Si vous lisez ceci, les e-mails de Gorbusha vous parviennent.",
        "heading": "L’e-mail fonctionne",
        "lead": (
            "Ceci est un message de vérification de Gorbusha. Si vous "
            "pouvez le lire, nos e-mails vous parviennent et s’affichent "
            "correctement."
        ),
        "button": "Ouvrir Gorbusha",
        "note": (
            "Vous n’avez rien à faire : ce message vérifie seulement que "
            "l’e-mail fonctionne. Le code ci-dessus est un exemple."
        ),
    },
    "it": {
        "subject": "Verifica email di Gorbusha",
        "preheader": "Se riesci a leggere questo messaggio, le email di Gorbusha ti arrivano.",
        "heading": "L’email funziona",
        "lead": (
            "Questo è un messaggio di verifica di Gorbusha. Se riesci a "
            "leggerlo, le nostre email ti arrivano e si vedono come "
            "devono."
        ),
        "button": "Apri Gorbusha",
        "note": (
            "Non devi fare nulla: questo messaggio verifica solo che "
            "l’email funzioni. Il codice qui sopra è un esempio."
        ),
    },
    "de": {
        "subject": "Gorbusha-E-Mail-Test",
        "preheader": "Wenn Sie das lesen können, erreicht Sie die E-Mail von Gorbusha.",
        "heading": "Die E-Mail funktioniert",
        "lead": (
            "Dies ist eine Testnachricht von Gorbusha. Wenn Sie sie lesen "
            "können, erreicht Sie unsere E-Mail und wird richtig "
            "angezeigt."
        ),
        "button": "Gorbusha öffnen",
        "note": (
            "Sie müssen nichts tun: Diese Nachricht prüft nur, ob die "
            "E-Mail funktioniert. Der Code oben ist ein Beispiel."
        ),
    },
    "ja": {
        "subject": "Gorbusha メール確認",
        "preheader": "このメールが読めていれば、Gorbusha からのメールは届いています。",
        "heading": "メールは正常です",
        "lead": (
            "これは Gorbusha からの確認メールです。読めていれば、メールは正"
            "しく届き、正しく表示されています。"
        ),
        "button": "Gorbusha を開く",
        "note": (
            "対応は不要です。このメールはメールが正常に動作しているかを確"
            "認するためのものです。上のコードは見本です。"
        ),
    },
    "ko": {
        "subject": "Gorbusha 메일 확인",
        "preheader": "이 메일이 보인다면 Gorbusha 메일이 잘 도착하고 있습니다.",
        "heading": "메일이 정상입니다",
        "lead": (
            "Gorbusha에서 보낸 확인 메일입니다. 이 메일을 읽으실 수 있다면 "
            "메일이 잘 도착하고 제대로 표시되는 것입니다."
        ),
        "button": "Gorbusha 열기",
        "note": (
            "따로 하실 일은 없습니다. 이 메일은 메일이 정상인지 확인할 뿐"
            "이며, 위의 코드는 예시입니다."
        ),
    },
    "id": {
        "subject": "Pemeriksaan email Gorbusha",
        "preheader": "Jika Anda bisa membaca ini, email dari Gorbusha sampai kepada Anda.",
        "heading": "Email berfungsi",
        "lead": (
            "Ini adalah pesan pemeriksaan dari Gorbusha. Jika Anda bisa "
            "membacanya, email kami sampai kepada Anda dan tampil "
            "sebagaimana mestinya."
        ),
        "button": "Buka Gorbusha",
        "note": (
            "Anda tidak perlu melakukan apa pun: pesan ini hanya "
            "memeriksa bahwa email berfungsi. Kode di atas hanyalah "
            "contoh."
        ),
    },
    "tr": {
        "subject": "Gorbusha e-posta kontrolü",
        "preheader": "Bunu okuyabiliyorsanız Gorbusha’den gelen e-postalar size ulaşıyor.",
        "heading": "E-posta çalışıyor",
        "lead": (
            "Bu, Gorbusha’den bir kontrol mesajıdır. Okuyabiliyorsanız "
            "e-postalarımız size ulaşıyor ve olması gerektiği gibi "
            "görünüyor."
        ),
        "button": "Gorbusha’yi aç",
        "note": (
            "Bir şey yapmanıza gerek yok: bu mesaj yalnızca e-postanın "
            "çalıştığını kontrol eder. Yukarıdaki kod bir örnektir."
        ),
    },
    "vi": {
        "subject": "Kiểm tra email Gorbusha",
        "preheader": "Nếu bạn đọc được dòng này, email từ Gorbusha đã đến được với bạn.",
        "heading": "Email đang hoạt động",
        "lead": (
            "Đây là thư kiểm tra từ Gorbusha. Nếu bạn đọc được thư này, "
            "email của chúng tôi đã đến được với bạn và hiển thị đúng."
        ),
        "button": "Mở Gorbusha",
        "note": (
            "Bạn không cần làm gì: thư này chỉ kiểm tra rằng email hoạt "
            "động. Mã ở trên chỉ là ví dụ."
        ),
    },
    "nl": {
        "subject": "Mailcontrole van Gorbusha",
        "preheader": "Kun je dit lezen, dan bereikt mail van Gorbusha je.",
        "heading": "Mail werkt",
        "lead": (
            "Dit is een controlebericht van Gorbusha. Kun je het lezen, dan bereikt onze mail je "
            "en ziet die er goed uit."
        ),
        "button": "Gorbusha openen",
        "note": (
            "Je hoeft niets te doen: dit bericht controleert alleen of mail werkt. De code "
            "hierboven is een voorbeeld."
        ),
    },
}

MAIL_CHECK: Final = EmailTemplate(key="core.mail_check", body=CHECK_BODY, texts=_TEXTS)
