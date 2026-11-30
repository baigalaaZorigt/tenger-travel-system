# =====================================================
# Яриаг текст болгох: Chimege-ийн API (docs.api.chimege.com)
# Хөтөч бичлэгээ манай сервер рүү илгээнэ, сервер Chimege руу дамжуулна.
# Token зөвхөн сервер дээр үлдэнэ, хөтөч рүү хэзээ ч явахгүй.
# =====================================================

import urllib.error
import urllib.request

from config import open_https

API_URL = "https://api.chimege.com/v1.2/transcribe"
MAX_BYTES = 3 * 1024 * 1024   # Chimege-ийн дээд хэмжээ: 3MB
MIN_BYTES = 50 * 1024         # Chimege: WAV файл дор хаяж 50KB байх ёстой


class SpeechError(Exception):
    """Хэрэглэгчид харуулах ойлгомжтой алдааны мессежтэй алдаа."""


# Chimege-ийн алдааны кодыг энгийн монгол тайлбар болгоно
ERRORS = {
    "1000": "Яриа танигчийн тохиргоо буруу байна. Админд хандана уу.",
    "1001": "Яриа танигчийн тохиргоо буруу байна. Админд хандана уу.",
    "1002": "Яриа танигчийн эрх идэвхгүй байна. Админд хандана уу.",
    "1003": "Яриа танигчийн эрх түр хаагдсан байна. Админд хандана уу.",
    "2001": "Бичлэг хэт урт байна. Богино асуулт хэлээд дахин оролдоно уу.",
    "2002": "Бичлэг хэт богино байна. Арай удаан ярина уу.",
    "2003": "Бичлэг хэт богино байна. Арай удаан ярина уу.",
}


def is_wav(audio):
    return len(audio) > 44 and audio[:4] == b"RIFF" and audio[8:12] == b"WAVE"


def transcribe(audio, token):
    """WAV бичлэгийг Chimege руу илгээж, танигдсан текстийг буцаана."""
    if not is_wav(audio):
        raise SpeechError("Бичлэгийн формат буруу байна.")
    if len(audio) > MAX_BYTES:
        raise SpeechError(ERRORS["2001"])
    if len(audio) < MIN_BYTES:
        raise SpeechError(ERRORS["2002"])

    request = urllib.request.Request(API_URL, data=audio, method="POST", headers={
        "Content-Type": "application/octet-stream",
        "Token": token,
        "Punctuate": "true",   # Цэг, таслал автоматаар тавина
    })
    try:
        with open_https(request, timeout=30) as response:
            text = response.read().decode("utf-8").strip()
    except urllib.error.HTTPError as error:
        code = error.headers.get("Error-Code", "")
        print(f"Chimege алдаа: HTTP {error.code}, код {code or '-'}")
        raise SpeechError(ERRORS.get(code, "Яриаг таньж чадсангүй. Дахин оролдоно уу.")) from error

    if not text:
        raise SpeechError("Яриа сонсогдсонгүй. Микрофондоо ойртож дахин ярина уу.")
    return text
