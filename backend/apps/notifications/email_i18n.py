"""Verification-code emails in the user's chosen language (hand-written for the languages shipped with the app; English otherwise)."""
EN = {
    "subject": "{code} is your HAKIO verification code", "label": "Your verification code", "expires": "This code expires in {m} minutes and can be used once.",
    "ignore": "If you didn't request this, you can ignore this email. Someone may have typed your address by mistake.",
    "never": "HAKIO will never ask you for your password or code by email, phone or chat.",
    "footer": "You received this email because of activity on a HAKIO account.",
}
STRINGS = {
    "en": EN,
    "sw": {"subject": "{code} ni msimbo wako wa uthibitisho wa HAKIO", "title": "Msimbo wako wa uthibitisho", "intro": "Tumia msimbo huu kuendelea na HAKIO.", "label": "Msimbo wako wa uthibitisho",
           "expires": "Msimbo huu unaisha baada ya dakika {m} na unaweza kutumika mara moja tu.", "ignore": "Kama hukuomba hili, puuza barua pepe hii. Huenda mtu aliandika anwani yako kimakosa.",
           "never": "HAKIO haitawahi kuomba nenosiri lako wala msimbo kwa barua pepe, simu au gumzo.", "footer": "Umepokea barua pepe hii kwa sababu ya shughuli kwenye akaunti ya HAKIO."},
    "fr": {"subject": "{code} est votre code de vérification HAKIO", "title": "Votre code de vérification", "intro": "Utilisez ce code pour continuer sur HAKIO.", "label": "Votre code de vérification",
           "expires": "Ce code expire dans {m} minutes et ne peut être utilisé qu'une fois.", "ignore": "Si vous n'êtes pas à l'origine de cette demande, ignorez cet e-mail. Quelqu'un a peut-être saisi votre adresse par erreur.",
           "never": "HAKIO ne vous demandera jamais votre mot de passe ni votre code par e-mail, téléphone ou chat.", "footer": "Vous recevez cet e-mail en raison d'une activité sur un compte HAKIO."},
    "es": {"subject": "{code} es su código de verificación de HAKIO", "title": "Su código de verificación", "intro": "Use este código para continuar en HAKIO.", "label": "Su código de verificación",
           "expires": "Este código caduca en {m} minutos y solo puede usarse una vez.", "ignore": "Si no lo solicitó, ignore este correo. Puede que alguien haya escrito su dirección por error.",
           "never": "HAKIO nunca le pedirá su contraseña ni su código por correo, teléfono o chat.", "footer": "Recibe este correo por actividad en una cuenta de HAKIO."},
    "pt": {"subject": "{code} é o seu código de verificação do HAKIO", "title": "Seu código de verificação", "intro": "Use este código para continuar no HAKIO.", "label": "Seu código de verificação",
           "expires": "Este código expira em {m} minutos e só pode ser usado uma vez.", "ignore": "Se você não solicitou, ignore este e-mail. Alguém pode ter digitado seu endereço por engano.",
           "never": "O HAKIO nunca pedirá sua senha ou código por e-mail, telefone ou chat.", "footer": "Você recebeu este e-mail por causa de atividade em uma conta HAKIO."},
    "ar": {"subject": "{code} هو رمز التحقق الخاص بك في HAKIO", "title": "رمز التحقق الخاص بك", "intro": "استخدم هذا الرمز للمتابعة في HAKIO.", "label": "رمز التحقق الخاص بك",
           "expires": "تنتهي صلاحية هذا الرمز خلال {m} دقيقة ويمكن استخدامه مرة واحدة فقط.", "ignore": "إذا لم تطلب ذلك فتجاهل هذا البريد. ربما كتب شخص عنوانك عن طريق الخطأ.",
           "never": "لن يطلب منك HAKIO أبدًا كلمة المرور أو الرمز عبر البريد الإلكتروني أو الهاتف أو الدردشة.", "footer": "وصلك هذا البريد بسبب نشاط على حساب HAKIO."},
    "hi": {"subject": "{code} आपका HAKIO सत्यापन कोड है", "title": "आपका सत्यापन कोड", "intro": "HAKIO पर आगे बढ़ने के लिए इस कोड का उपयोग करें।", "label": "आपका सत्यापन कोड",
           "expires": "यह कोड {m} मिनट में समाप्त हो जाएगा और केवल एक बार उपयोग हो सकता है।", "ignore": "अगर आपने यह अनुरोध नहीं किया तो इस ईमेल को अनदेखा करें। हो सकता है किसी ने गलती से आपका पता डाल दिया हो।",
           "never": "HAKIO कभी ईमेल, फ़ोन या चैट पर आपका पासवर्ड या कोड नहीं माँगेगा।", "footer": "आपको यह ईमेल HAKIO खाते की गतिविधि के कारण मिला है।"},
}
RTL = {"ar"}


def strings_for(lang: str) -> dict:
    return {**EN, **STRINGS.get(lang, {})} if lang in STRINGS else EN
