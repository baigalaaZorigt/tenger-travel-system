# =====================================================
# Тэнгэр Трайвэл: энгийн вэб сервер (Python)
# Ажиллуулах: терминалд  python3 server.py  гэж бичнэ.
# Нэмэлт сан суулгах шаардлагагүй.
# =====================================================

import html
import json
import os
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

import admin
import ai_assistant
import speech
from config import BASE_DIR, BEHIND_PROXY, CHIMEGE_TOKEN, OPENAI_API_KEY as OPENAI_KEY, client_ip, supabase  # 1. .env-ээс тохиргоо уншина

PUBLIC_DIR = BASE_DIR / "public"
# Өөрийн компьютер дээр: http://localhost:3000
# Интернетийн сервер дээр: платформ PORT-ыг өөрөө өгнө, тэгээд гаднаас хандах боломжтой болгоно
PORT = int(os.environ.get("PORT", 3000))
# Сервер дээр гаднаас хандах ёстой тул 0.0.0.0 (бүх хаяг), өөрийн компьютер дээр зөвхөн localhost
HOST = "0.0.0.0" if BEHIND_PROXY else "127.0.0.1"


# 2. Supabase-ээс аяллын жагсаалт авах (түлхүүр зөвхөн сервер дээр үлдэнэ)
def get_trips():
    return supabase("GET", "trips?select=id,name,days,price,description&order=id")


# 3. Нэг аяллыг карт болгох
def trip_card(trip):
    price = f"{int(float(trip['price'])):,}".replace(",", " ")
    return f"""
          <article class="card trip-card">
            <div class="band"></div>
            <div class="body">
              <span class="pill">{int(trip['days'])} хоног</span>
              <h3>{html.escape(trip['name'])}</h3>
              <p class="desc">{html.escape(trip.get('description') or '')}</p>
              <div class="foot">
                <div class="price"><small>Үнэ</small><strong>{price}₮</strong></div>
                <a class="btn btn-primary" href="#contact">Захиалах</a>
              </div>
            </div>
          </article>"""


def render_home():
    try:
        trips = get_trips()
        cards = "".join(trip_card(t) for t in trips) or \
            '<p class="status">Одоогоор аялал бүртгэгдээгүй байна.</p>'
    except Exception as error:
        print("Supabase алдаа:", error)
        cards = '<p class="status">Аяллын мэдээллийг ачаалж чадсангүй. Түр хүлээгээд дахин оролдоно уу.</p>'
    page = (PUBLIC_DIR / "index.html").read_text(encoding="utf-8")
    return page.replace("{{TRIPS}}", cards)


# 4. «AI туслах» чатын хуудас (баруун доод буланд цонх дотор харагдана)
WELCOME = "Сайн байна уу! Би Тэнгэр Трайвэлийн AI туслах. Аяллын үнэ, хугацаа, хөтөлбөрийн талаар асуугаарай."
MAX_HISTORY_KEEP = 20  # Чатад хадгалах мессежийн дээд тоо


def render_message(msg):
    css = "msg-user" if msg["role"] == "user" else "msg-bot"
    sources = ""
    if msg.get("sources"):
        pills = "".join(f'<span class="pill">{html.escape(s)}</span>' for s in msg["sources"])
        sources = f'<div class="sources">Эх сурвалж: {pills}</div>'
    return f'<div class="msg {css}"><p>{html.escape(msg["text"])}</p>{sources}</div>'


def render_chat(history):
    messages = [{"role": "assistant", "text": WELCOME}] + history
    # Шинэ мессеж доор харагдахын тулд урвуу дарааллаар зурна (CSS: column-reverse)
    items = "".join(render_message(m) for m in reversed(messages))
    history_json = html.escape(json.dumps(history, ensure_ascii=False))
    # Микрофон товч: CHIMEGE_TOKEN тохируулсан үед л харагдана
    mic = ""
    if CHIMEGE_TOKEN:
        mic = """<button class="btn btn-mic" type="button" id="mic" hidden
            aria-label="Дуугаар асуух" title="Дуугаар асуух">🎤</button>"""
    return f"""<!doctype html>
<html lang="mn"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="/styles/brand.css">
<link rel="stylesheet" href="/styles/chat.css">
</head><body class="chat-page">
  <div class="messages">{items}</div>
  <form method="post" action="/chat" class="chat-form">
    <input type="hidden" name="history" value="{history_json}">
    <input type="text" name="question" maxlength="{ai_assistant.MAX_QUESTION}" required
           placeholder="Асуултаа бичнэ үү…" autocomplete="off" aria-label="Асуулт" autofocus>
    {mic}
    <button class="btn btn-primary" type="submit">Илгээх</button>
  </form>
  <p class="mic-status" id="mic-status" role="status" aria-live="polite" hidden></p>
  {'<script src="/scripts/voice.js" defer></script>' if mic else ''}
</body></html>"""


def read_history(raw):
    """Хуудаснаас ирсэн чатын түүхийг шалгаж уншина."""
    try:
        items = json.loads(raw or "[]")
        clean = [
            {"role": m["role"], "text": str(m["text"])[:2000],
             "sources": [str(s) for s in m.get("sources", [])][:5]}
            for m in items if m.get("role") in ("user", "assistant")
        ]
        return clean[-MAX_HISTORY_KEEP:]
    except (ValueError, TypeError, KeyError, AttributeError):
        return []


def content_length(handler, limit):
    """Хүсэлтийн хэмжээг аюулгүйгээр уншина (буруу утга ирвэл 0)."""
    try:
        return max(0, min(int(handler.headers.get("Content-Length") or 0), limit))
    except ValueError:
        return 0


# OpenAI-ийн зардлыг хамгаалах: нэг хүн 10 минутад 20-оос олон асуулт асууж болохгүй
CHAT_LIMIT, CHAT_WINDOW = 20, 10 * 60
CHAT_LOG = {}  # ip -> асуусан цагуудын жагсаалт


VOICE_LOG = {}  # Дуут бичлэгийн тоолуур (Chimege-ийн зардлыг хамгаална)


def too_many(log, ip):
    now = time.time()
    recent = [t for t in log.get(ip, []) if now - t < CHAT_WINDOW]
    if len(recent) >= CHAT_LIMIT:
        log[ip] = recent
        return True
    log[ip] = recent + [now]
    return False


def too_many_questions(ip):
    return too_many(CHAT_LOG, ip)


def answer_question(question, history):
    try:
        trips = get_trips()
        text, sources = ai_assistant.ask(question, history, trips, OPENAI_KEY)
    except Exception as error:
        print("AI туслахын алдаа:", error)
        text, sources = "Уучлаарай, түр алдаа гарлаа. Хэсэг хугацааны дараа дахин оролдоно уу.", []
    return {"role": "assistant", "text": text, "sources": sources}


# 5. Хүсэлт хүлээн авч хариулах.
# Зөвхөн public хавтасны файлуудыг үзүүлнэ (.env хэзээ ч гарахгүй).
class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(PUBLIC_DIR), **kwargs)

    def send_html(self, text):
        body = text.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def handle_transcribe(self):
        """Хөтчөөс ирсэн WAV бичлэгийг Chimege-ээр текст болгож JSON-оор буцаана."""
        if not CHIMEGE_TOKEN:
            return self.send_json({"error": "Дуут асуулт одоогоор идэвхгүй байна."}, 503)
        # audio/wav төрөл шаардсанаар өөр сайтаас манай токеныг ашиглуулахаас сэргийлнэ
        if self.headers.get("Content-Type", "").split(";")[0].strip() != "audio/wav":
            return self.send_json({"error": "Бичлэгийн формат буруу байна."}, 415)
        try:
            size = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            size = 0
        if not 0 < size <= speech.MAX_BYTES:
            self.close_connection = True  # Хэт том биеийг уншихгүйгээр холболтыг хаана
            return self.send_json({"error": "Бичлэг хэт урт байна. Богино асуулт хэлээд дахин оролдоно уу."}, 413)
        audio = self.rfile.read(size)
        if too_many(VOICE_LOG, client_ip(self)):
            return self.send_json({"error": "Та богино хугацаанд олон бичлэг илгээлээ. Хэдэн минутын дараа дахин оролдоорой."}, 429)
        try:
            return self.send_json({"text": speech.transcribe(audio, CHIMEGE_TOKEN)})
        except speech.SpeechError as error:
            return self.send_json({"error": str(error)}, 400)
        except Exception as error:
            print("Яриа танихад алдаа:", error)
            return self.send_json({"error": "Яриа танигчтай холбогдож чадсангүй. Дахин оролдоно уу."}, 502)

    def list_directory(self, path):
        # Хавтасны доторх файлын жагсаалтыг гаднаас харуулахгүй
        self.send_error(404)
        return None

    @staticmethod
    def is_admin(path):
        return path == "/admin" or path.startswith("/admin/")

    def do_GET(self):
        path = self.path.split("?")[0]
        if self.is_admin(path):
            admin.handle(self, "GET")
        elif path in ("/", "/index.html"):
            self.send_html(render_home())
        elif path == "/chat":
            self.send_html(render_chat([]))
        else:
            super().do_GET()

    def do_POST(self):
        if self.is_admin(self.path.split("?")[0]):
            admin.handle(self, "POST")
            return
        if self.path.split("?")[0] == "/transcribe":
            self.handle_transcribe()
            return
        if self.path.split("?")[0] != "/chat":
            self.send_error(404)
            return
        form = parse_qs(self.rfile.read(content_length(self, 100_000)).decode("utf-8", "replace"))
        history = read_history(form.get("history", [""])[0])
        question = form.get("question", [""])[0].strip()[:ai_assistant.MAX_QUESTION]
        if question and too_many_questions(client_ip(self)):
            history.append({"role": "user", "text": question, "sources": []})
            history.append({"role": "assistant", "sources": [],
                            "text": "Та богино хугацаанд олон асуулт илгээлээ. Хэдэн минутын дараа дахин асуугаарай."})
        elif question:
            history.append({"role": "user", "text": question, "sources": []})
            history.append(answer_question(question, history[:-1]))
        self.send_html(render_chat(history[-MAX_HISTORY_KEEP:]))


if __name__ == "__main__":
    print(f"Сайт ажиллаж байна: http://{HOST}:{PORT}  (зогсоох: Ctrl+C)")
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
