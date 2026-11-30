# Тэнгэр Трайвэл вэб сайт

Аяллын жагсаалт (Supabase), «AI туслах» чат (OpenAI), админ хэсэгтэй вэб сайт.
Зөвхөн Python-ий стандарт сан ашигладаг: нэмэлт сан суулгах шаардлагагүй.

## Өөрийн компьютер дээр ажиллуулах

1. `.env.example` файлыг хуулж `.env` гэж нэрлээд утгуудаа бөглөнө.
2. Терминалд: `python3 server.py`
3. Хөтчөөр: http://localhost:3000 (админ: http://localhost:3000/admin)

## Интернетэд байршуулах (deploy)

- **Build Command:** `pip install -r requirements.txt` (нэмэлт сан байхгүй тул хоосон ажиллана)
- **Start Command:** `python server.py` (`Procfile` дотор ч бий)
- Python хувилбар: `.python-version` файлд `3.12` гэж заасан.
- Сервер платформын өгсөн `PORT` дээр, бүх хаягаас (`0.0.0.0`) хүсэлт хүлээн авна.
  `PORT` байхгүй үед (өөрийн компьютер) зөвхөн `127.0.0.1:3000` дээр ажиллана.
- Зочны IP-г `X-Forwarded-For`-оос авдаг тул чат, нэвтрэлтийн хязгаар хүн бүрд тусдаа тоологдоно.
- `.env` файл GitHub руу ордоггүй. Тиймээс платформын **Environment variables** хэсэгт дараах 4 утгыг нэмнэ:
  - `SUPABASE_URL`
  - `SUPABASE_ANON_KEY`: `sb_publishable_...` түлхүүр
  - `SUPABASE_SECRET_KEY`: `sb_secret_...` түлхүүр
  - `OPENAI_API_KEY`
  - `CHIMEGE_TOKEN` (заавал биш): чатын 🎤 товчоор дуугаар асуух боломж. Хоосон бол товч харагдахгүй.

## Анх удаа тохируулах

1. Supabase → SQL Editor дээр `supabase_trips.sql`, `supabase_admins.sql` файлуудыг ажиллуулна.
2. Админ нэмэх: `python3 create_admin.py`
