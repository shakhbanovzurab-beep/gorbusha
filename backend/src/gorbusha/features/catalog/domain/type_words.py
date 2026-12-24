"""What a kind of goods is called in the platform's languages.

One vocabulary reads a supplier's product name and a store's category name alike, so
"Phones" means one type in every one of them. The terms follow the platform's 16
languages in one order: en, fr, de, ru, nl, it, es, pt, ar, tr, ko, hi, vi, zh, ja, id. A term with
`*` matches a word that starts with it; a term in a script without spaces matches anywhere.
"""

from typing import Final

# Тип → более широкие типы, в которые он входит.
BROADER: Final[dict[str, frozenset[str]]] = {
    "watch": frozenset({"wearables"}),
    "band": frozenset({"wearables"}),
    "headphones": frozenset({"audio"}),
    "speaker": frozenset({"audio"}),
    "vacuum": frozenset({"home", "smart_home"}),
    "climate": frozenset({"home", "smart_home"}),
    "kitchen": frozenset({"home", "smart_home"}),
    "hair": frozenset({"home"}),
    **dict.fromkeys(
        (
            "case", "glass", "charger", "cable", "powerbank", "strap", "stylus", "keyboard",
            "mouse", "storage", "tracker", "power_strip",
        ),
        frozenset({"accessories"}),
    ),
}  # fmt: skip
ACCESSORY_TYPES: Final = frozenset(
    {"accessories", *(name for name, wider in BROADER.items() if "accessories" in wider)}
)

DEVICE_WORDS: Final[dict[str, str]] = {
    "phone": "phone*|smartphone*|cell phone*|mobile phone*|telephone*|handy|handys|telefon*"
    "|téléphone*|смартфон*|телефон*|telefoon*|telefoni|telefono|cellulare|"
    "cellulari|telefonos|teléfono*|móvil*|celular*|telefone*"
    "|هاتف|هواتف|جوال|akıllı telefon*|휴대폰|스마트폰|फोन|स्मार्टफोन|điện thoại|手机|手機"
    "|スマートフォン|スマホ|ponsel|telepon*",
    "tablet": "tablet*|tablette*|планшет*|tableta*|لوحي|لوحية|تابلت|태블릿|टैबलेट|máy tính bảng"
    "|平板|タブレット",
    "laptop": "laptop*|notebook*|ordinateur portable|ordinateurs portables|ноутбук*|portatile"
    "|portatili|portátil|portátiles|portáteis|لابتوب|محمول|محمولة|dizüstü*|노트북|लैपटॉप"
    "|máy tính xách tay|笔记本|ノートパソコン|ノートpc",
    "desktop": "desktop*|ordinateur de bureau|"
    "ordinateurs de bureau|tischrechner|настольн* компьютер*"
    "|моноблок*|системн* блок*|десктоп*|computer fissi|computer fisso|ordenador* de sobremesa"
    "|computador* de mesa|مكتبي|masaüstü*|데스크톱|데스크탑|डेस्कटॉप|máy tính để bàn|台式"
    "|デスクトップ",
    "monitor": "monitor*|moniteur*|bildschirm*|монитор*|beeldscherm*|شاشة|شاشات|모니터|मॉनिटर"
    "|màn hình|显示器|モニター",
    "watch": "watch|watches|smartwatch*|montre*|uhr|uhren|smartuhr*|часы|часов|смарт часы|horloge*"
    "|orologi*|reloj*|relógio*|ساعة|ساعات|saat*|워치|시계|घड़ी|घड़ियाँ|đồng hồ|手表|腕時計"
    "|スマートウォッチ|jam tangan",
    "band": "fitness band*|fitness tracker*|smart band*|bracelet* connecté*|fitnessarmband*"
    "|фитнес браслет*|браслет*|activity tracker*|braccialett* fitness|pulsera*|pulseira*"
    "|سوار|أساور|akıllı bileklik*|스마트밴드|फिटनेस बैंड|vòng đeo tay|手环|スマートバンド"
    "|gelang pintar",
    "wearables": "wearable*|носимы* устройств*|носимая электроника|웨어러블|可穿戴|ウェアラブル",
    "headphones": "headphone*|earphone*|earbud*|headset*|casque*|écouteur*|kopfhörer*|ohrhörer*"
    "|наушник*|гарнитур*|koptelefoon*|oordop*|oortje*|cuffie|auricolar*|auricular*|fone* de ouvido"
    "|سماعات|سماعة|kulaklık*|이어폰|헤드폰|हेडफोन|ईयरफोन|tai nghe|耳机|イヤホン|ヘッドホン"
    "|earphone|headset",
    "speaker": "speaker*|soundbar*|enceinte*|haut parleur*|lautsprecher*|колонк*|саундбар*"
    "|акустик*|luidspreker*|altoparlant*|casse bluetooth|altavo*|parlante*|alto falante*"
    "|caixa* de som|مكبر|مكبرات|hoparlör*|스피커|स्पीकर|loa|loa bluetooth|音箱|スピーカー"
    "|pengeras suara",
    "audio": "audio*|аудио*|son|ton|sound|صوتيات|ses sistemleri|오디오|ऑडियो|âm thanh|音频|音響"
    "|オーディオ",
    "glasses": "glasses|smart glasses|lunettes|brille*|"
    "smartbrille*|очки|очков|bril|brillen|occhiali"
    "|gafas|óculos|نظارات|نظارة|gözlük*|안경|글래스|चश्मा|चश्मे|kính thông minh|眼镜|メガネ"
    "|スマートグラス"
    "|kacamata",
    "vr": "vr|virtual reality|réalité virtuelle|virtuelle realität|виртуальн* реальност*"
    "|шлем* виртуальн*|realtà virtuale|realidad virtual|realidade virtual|واقع افتراضي"
    "|sanal gerçeklik|가상현실|वीआर|thực tế ảo|虚拟现实|realitas virtual",
    "console": "console*|konsole*|spielkonsole*|приставк*|игров* консол*|consola*|أجهزة ألعاب"
    "|oyun konsol*|콘솔|게임기|कंसोल|máy chơi game|游戏机|ゲーム機|konsol game",
    "camera": "camera*|action cam*|caméra*|appareil* photo|kamera*|камер*|фотоаппарат*|fotocamer*"
    "|telecamer*|cámara*|câmera*|كاميرا|كاميرات|카메라|कैमरा|कैमरे|máy ảnh|相机|カメラ",
    "drone": "drone*|drohne*|дрон*|квадрокоптер*|درون|드론|ड्रोन|máy bay không người lái|无人机"
    "|ドローン",
    "tv": "tv|tvs|television*|télévis*|téléviseur*|fernseher*|телевизор*|тв приставк*|televisie*"
    "|televisor*|televisão|televisões|تلفزيون|تلفزيونات|televizyon*|텔레비전|टीवी|tivi|电视|テレビ"
    "|televisi",
    "vacuum": "vacuum*|robot vacuum*|aspirateur*|staubsauger*|saugroboter*|пылесос*|stofzuiger*"
    "|aspirapolver*|aspirador*|مكنسة|مكانس|süpürge*|청소기|वैक्यूम|máy hút bụi|吸尘器|掃除機"
    "|penyedot debu",
    "hair": "hair dryer*|hairdryer*|hair styler*|hair straightener*|hair care|styler*|sèche cheveux"
    "|haartrockner*|föhn*|haarstyler*|haarpflege|фен|фены|фенов|фен стайлер*|стайлер*"
    "|выпрямител* для волос|уход за волосами|haardroger*|asciugacapelli|phon|secador*|مجفف|مجففات"
    "|saç kurutma*|드라이기|드라이어|हेयर ड्रायर|máy sấy tóc|吹风机|ドライヤー|pengering rambut",
    "climate": "purifier*|air purifier*|humidifier*|fan|fans|purificateur*|humidificateur*"
    "|heater*|chauffage*|heizlüfter*|heizgerät*|обогревател*|тепловентилятор*|kachel*|stufa|stufe"
    "|termoventilator*|calefactor*|aquecedor*|مدفأة|ısıtıcı*|히터|हीटर|máy sưởi|取暖器|ヒーター"
    "|pemanas ruangan|air conditioner*|climatiseur*|klimaanlage*|кондиционер*"
    "|сплит систем*|конвектор*|воздухоочистител*|airco|condizionator*"
    "|aire acondicionado|ar condicionado|مكيف|klima|에어컨"
    "|एयर कंडीशनर|điều hòa|空调|エアコン|pendingin ruangan"
    "|ventilateur*|luftreiniger*|luftbefeuchter*|ventilator*|очистител* воздуха|увлажнител*"
    "|вентилятор*|климатическ* техник*|luchtreiniger*|luchtbevochtiger*|purificator*|umidificator*"
    "|ventilatori|purificador*|humidificador*|ventilador*|umidificador*|منقي|منقيات|مروحة"
    "|hava temizleyici*|공기청정기|가습기|선풍기|एयर प्यूरीफायर|máy lọc không khí|空气净化器|加湿器"
    "|空気清浄機|pembersih udara",
    "kitchen": "fryer*|air fryer*|kitchen*|coffee machine*|friteuse*|cuisine|machine* à café"
    "|heißluftfritteuse*|küche|küchengeräte|kaffeemaschine*|аэрогрил*|фритюрниц*|кухн*|кухонн*"
    "|кофемашин*|мультиварк*|keuken*|airfryer*|"
    "koffiezetapparat*|friggitric*|cucina|freidora*|cocina"
    "|fritadeira*|cozinha|مقلاة|مطبخ|fritöz*|mutfak*|에어프라이어|주방|एयर फ्रायर|रसोई"
    "|nồi chiên*|nhà bếp|空气炸锅|厨房|エアフライヤー|キッチン|penggoreng*|dapur",
    "home": "home appliance*|household appliance*|for home|"
    "home|électroménager|maison|haushaltsgeräte"
    "|haushalt|бытов* техник*|техник* для дома|для дома|товары для дома|дом|huishoud*"
    "|elettrodomestici|casa|electrodoméstic*|hogar|eletrodoméstic*|أجهزة منزلية|منزل|ev aletleri"
    "|가전|घरेलू उपकरण|đồ gia dụng|gia dụng|家电|家電|peralatan rumah*",
    "smart_home": "smart home|maison connectée|smarthome|умный дом|умного дома|slim huis"
    "|casa intelligente|casa inteligente|hogar inteligente|منزل ذكي|akıllı ev|스마트홈|स्मार्ट होम"
    "|nhà thông minh|智能家居|スマートホーム|rumah pintar",
    "component": "pc component*|computer component*|graphics card*|video card*|motherboard*"
    "|composant*|carte* graphique*|carte* mère*|pc komponente*|grafikkarte*|mainboard*"
    "|комплектующ*|видеокарт*|материнск* плат*|модул* памяти|оперативн* памят*|охлаждение cpu"
    "|computeronderde*|videokaart*|moederbord*|componenti pc|sched* video|sched* madre"
    "|componentes de pc|tarjeta* gráfica*|placa* base|placa* de vídeo|placa* mãe|قطع الكمبيوتر"
    "|كرت شاشة|bilgisayar parça*|ekran kart*|anakart*|그래픽카드|메인보드|ग्राफिक्स कार्ड|मदरबोर्ड"
    "|linh kiện|card đồ họa|bo mạch chủ|显卡|主板|グラフィックボード|マザーボード|komponen pc"
    "|kartu grafis",
}

ACCESSORY_WORDS: Final[dict[str, str]] = {
    "accessories": "accessor*|zubehör*|аксессуар*|accessoire*|"
    "accesorio*|acessório*|ملحقات|إكسسوارات"
    "|اكسسوارات|aksesuar*|액세서리|악세사리|सहायक उपकरण|एक्सेसरीज|phụ kiện|配件|アクセサリー"
    "|aksesori*",
    "power_strip": "power strip*|extension cord*|surge protector*|multiprise*|rallonge*"
    "|steckdosenleiste*|verlängerungskabel*|удлинител*|сетев* фильтр*|stekkerdoos*|verlengsnoer*"
    "|ciabatta elettrica|prolunga*|regleta*|alargador*|filtro* de linha|مشترك كهربائي|grup priz*"
    "|uzatma kablo*|멀티탭|एक्सटेंशन बोर्ड|ổ cắm điện|插线板|電源タップ|stop kontak*",
    "case": "case|cases|cover|covers|bumper*|coque*|étui*|hülle*|schutzhülle*|чехол|чехл*|накладк*"
    "|бампер*|hoesje*|hoes|custodi*|funda*|capa|capas|capinha*|كفر|كفرات|جراب|جرابات|kılıf*|케이스"
    "|कवर|ốp lưng|bao da|手机壳|保护壳|ケース|casing",
    "glass": "screen protector*|tempered glass|protection* d écran|verre trempé|displayschutz*"
    "|panzerglas|schutzglas|schutzfolie*|защитн* стекл*|"
    "защитн* пленк*|стекла|стекло|screenprotector*"
    "|pellicol* protettiv*|vetro temperato|protector* de pantalla|cristal templado|película*"
    "|واقي شاشة|ekran koruyucu*|보호필름|강화유리|स्क्रीन प्रोटेक्टर|kính cường lực|miếng dán*|钢化膜"
    "|保护膜|保護フィルム|pelindung layar",
    "charger": "charger*|wireless charg*|power adapter*|adapter|"
    "adapters|chargeur*|ladegerät*|netzteil*"
    "|зарядн* устройств*|зарядк*|беспроводн* зарядн*|блок* питания|адаптер*|oplader*"
    "|caricabatteri*|caricator*|cargador*|carregador*|شاحن|شواحن|şarj cihaz*|şarj alet*|충전기"
    "|चार्जर"
    "|bộ sạc|củ sạc|sạc|充电器|充電器|pengisi daya",
    "cable": "cable|cables|câble*|kabel*|кабел*|провода|cavo|cavi|cabo|cabos|كابل|كابلات|kablo*"
    "|케이블|केबल|cáp|cáp sạc|数据线|ケーブル",
    "powerbank": "powerbank*|power bank*|portable charger*|batterie* externe*|внешн* аккумулятор*"
    "|повербанк*|пауэрбанк*|batteria esterna|batería* externa*|bateria* externa*|باور بانك"
    "|taşınabilir şarj*|보조배터리|पावर बैंक|sạc dự phòng|充电宝|モバイルバッテリー",
    "strap": "strap*|watch band*|watchband*|sport band*|sport loop*|ocean band*|alpine loop*"
    "|trail loop*|milanese loop*|solo loop*|"
    "braided loop*|bracelet* de montre|uhrenarmband*|armband*"
    "|ремеш*|ремн*|horlogeband*|cinturin*|correa*|pulseira* de relógio|حزام ساعة|أحزمة|kordon*"
    "|시계줄|스트랩|पट्टा|dây đeo|表带|バンド交換|tali jam",
    "stylus": "stylus*|pencil*|stylet*|eingabestift*|стилус*|penna digitale|lápiz óptico|caneta*"
    "|قلم|kalem*|펜슬|स्टाइलस|bút cảm ứng|手写笔|スタイラス",
    "keyboard": "keyboard*|clavier*|tastatur*|клавиатур*|toetsenbord*|tastier*|teclado*|لوحة مفاتيح"
    "|klavye*|키보드|कीबोर्ड|bàn phím|键盘|キーボード|papan ketik",
    "mouse": "mouse|mice|trackpad*|souris|maus|mäuse|мышь|мыши|мышк*|трекпад*|muis|muizen|ratón"
    "|ratones|ماوس|fare|마우스|माउस|chuột|鼠标|マウス",
    "storage": "ssd*|hdd|flash drive*|phone drive*|usb drive*|memory card*|microsd*|clé usb"
    "|carte* mémoire|speicherkarte*|usb stick*|festplatte*|накопитель|накопители|накопителя"
    "|накопителей|флешк*|карт* памяти|жестк* диск*|geheugenkaart*"
    "|scheda di memoria|schede di memoria|chiavett*|memoria usb|tarjeta* de memoria|pendrive*"
    "|cartão de memória|cartões de memória|بطاقة ذاكرة|bellek kart*|메모리카드|मेमोरी कार्ड|thẻ nhớ"
    "|存储卡|硬盘|メモリーカード|kartu memori",
    "tracker": "airtag*|smarttag*|smart tag*|bluetooth tracker*|traceur*|schlüsselfinder*"
    "|трекер* для вещей|метк*|sleutelvinder*|localizzator*|localizador*|rastreador*|متعقب"
    "|takip cihaz*|위치추적기|ट्रैकर|thiết bị định vị|定位器|追踪器|紛失防止|pelacak",
}

# Категория «всё остальное»: в неё идёт то, чему не нашлось точного места.
OTHER_WORDS: Final = (
    "other|others|misc*|miscellaneous|autre*|divers|sonstige*|andere|прочее|прочие|другое|другие"
    "|остальное|разное|overig*|altro|altri|varie|otro|otros|otras|varios|outro|outros|outras"
    "|diversos|أخرى|غير ذلك|diğer*|기타|अन्य|khác|其他|其它|その他|lainnya|lain lain"
)
# Слова, по которым категорию не выбрать: обёртки вроде «Каталог» и предлоги.
EMPTY_WORDS: Final = (
    "price*|прайс*|sheet|лист|smart|умн*|mobile|mobiles|mobil|mobiele|mobili|мобильн*|intelligent*|inteligente*|connecté*"
    "|akıllı|pintar|thông minh|ذكي|스마트|स्मार्ट|智能|スマート"
    "|all|catalog*|catalogue*|products|goods|items|shop|store|electronics|devices|gadgets|equipment"
    "|for|with|the|of|tous|toutes|tout|produits|catalogue|"
    "boutique|électronique|appareils|pour|avec|de"
    "|des|du|la|le|les|alle|alles|produkte|waren|katalog*|elektronik|geräte|für|mit|der|die|das|все"
    "|весь|вся|каталог*|товар*|магазин*|ассортимент|электроник*|техник*|устройств*|гаджет*|для|с|со"
    "|от|к|на|producten|winkel|elektronica|apparaten|voor|met|van|het|tutti|tutto|prodotti|catalogo"
    "|negozio|elettronica|dispositivi|per|con|di|il|lo|i|gli|todos|todo|productos|catálogo|tienda"
    "|electrónica|dispositivos|para|el|los|las|del|produtos|loja|eletrônicos|eletrônica|com|do|da"
    "|الكل|منتجات|كتالوج|متجر|إلكترونيات|أجهزة|tüm|ürünler|mağaza|cihazlar|için|ile|전체|상품|제품|카탈로그"
    "|전자제품|전자기기|सभी|उत्पाद|कैटलॉग|इलेक्ट्रॉनिक्स|के लिए|tất cả|sản phẩm|danh mục|cửa hàng|điện tử"
    "|thiết bị|cho|全部|商品|目录|电子产品|数码|すべて|カタログ|電子機器|semua|produk|toko"
    "|perangkat"
    "|elektronik|untuk|dengan"
)
# «Сумка для ноутбука» — не ноутбук: предлоги стоят до устройства, послелоги после него.
FOR_BEFORE: Final = "for|pour|für|для|voor|per|para|cho|untuk"
FOR_AFTER: Final = "için|용|के लिए|用|対応"
# Союзы: «Часы и браслеты» — две категории в одном названии.
JOINING_WORDS: Final = "and|et|und|и|en|e|ed|y|o|ou|or|или|و|ve|및|और|và|和|と|dan"
