import telebot
from telebot import types
import time
import random
import json
import os
import datetime
import threading
import re
import tempfile
import shutil
import io
import uuid
import urllib.request
import urllib.error
from flask import Flask

# ─────────────────────────────────────────────────────────────────────────────
# ОСНОВНЫЕ НАСТРОЙКИ И ID
# ─────────────────────────────────────────────────────────────────────────────
_data_lock       = threading.Lock()
BACKUP_META      = ".backup_meta"
BACKUP_EVERY_14D = 14 * 24 * 3600  # 14 дней

TOKEN        = os.environ.get("BOT_TOKEN", "")
PROXYAPI_KEY = os.environ.get("PROXYAPI_KEY", "")
AI_MODEL     = os.environ.get("AI_MODEL", "google/gemini-3.5-flash-lite")

ADMIN_ID   = int(os.environ.get("ADMIN_ID", "1951941145"))   # Владелец: Лемон
SOTABY_ID  = int(os.environ.get("SOTABY_ID", os.environ.get("SOTABI_ID", "2126277720")))  # Мама / Сотаби
NRENDER_ID = int(os.environ.get("NRENDER_ID", "8577902437"))  # NRender (Эн, Крипер)

DATA_FILE  = "data.json"
FACTS_FILE = "facts.json"

# Защита от бесконечного диалога между ботами (уроборос)
BOT_PING_COOLDOWN = 25   # секунд между пингами от другого бота в одном чате
MAX_BOT_CHAIN     = 4    # максимум обменов подряд без вмешательства человека

bot = telebot.TeleBot(TOKEN, threaded=True, num_threads=4) if TOKEN else None

BOT_INFO_CACHE = None
def get_bot_info():
    global BOT_INFO_CACHE
    if BOT_INFO_CACHE is None and bot is not None:
        try:
            BOT_INFO_CACHE = bot.get_me()
        except Exception as e:
            print(f"[BOT_INFO] {e}")
    return BOT_INFO_CACHE

# ─────────────────────────────────────────────────────────────────────────────
# ВРЕМЯ ПО МОСКВЕ (UTC+3)
# ─────────────────────────────────────────────────────────────────────────────
def get_msk_now():
    """Возвращает текущее время строго по Москве (UTC+3)."""
    return datetime.datetime.utcnow() + datetime.timedelta(hours=3)

# ─────────────────────────────────────────────────────────────────────────────
# СТАРТОВАЯ БАЗА ФАКТОВ (можно расширять в facts.json до 800–1500+ штук)
# ─────────────────────────────────────────────────────────────────────────────
DEFAULT_FACTS = [
    "у снежного барса хвост почти такой же длинный, как всё его тело — около метра! он помогает держать равновесие на скалах и согревает морду во сне.",
    "у котов на каждом ухе по 32 мышцы, поэтому они могут поворачивать их почти на 180 градусов и смешно шевелить.",
    "у кошек отпечаток носа уникален, как у человека отпечатки пальцев — двух одинаковых не существует.",
    "мёд — один из немногих продуктов, который практически не портится при правильном хранении: археологи находили съедобный мёд в древнеегипетских гробницах.",
    "бананы с ботанической точки зрения — это ягоды, а клубника — нет.",
    "у осьминога три сердца и голубая кровь из-за меди в составе гемоцианина.",
    "вода — одно из немногих веществ, которое при замерзании расширяется, а не сжимается, поэтому лёд плавает на поверхности.",
    "золото настолько ковкое, что из одного грамма можно вытянуть тончайшую проволоку длиной больше двух километров.",
    "на венере сутки длятся дольше, чем её год: планета очень медленно вращается вокруг своей оси.",
    "у жирафа и человека одинаковое количество шейных позвонков — ровно семь штук.",
    "улитки могут впадать в спячку до трёх лет, если погода слишком сухая.",
    "самое глубокое известное место на земле — марианская впадина, её глубина почти 11 километров.",
    "у коров есть лучшие друзья, и они заметно нервничают, когда их разлучают.",
    "свет от солнца доходит до земли примерно за 8 минут и 20 секунд.",
    "у выдр есть специальный кармашек в шкуре под лапой, где они прячут свой любимый камушек.",
    "молния нагревает воздух вокруг себя примерно в пять раз горячее поверхности солнца.",
    "у котов ключицы не соединены с остальным скелетом жёстко, поэтому они могут пролезть везде, куда проходит голова.",
    "алмаз и графит в простом карандаше состоят из одного и того же элемента — углерода, просто атомы уложены по-разному.",
    "пингвины иногда дарят партнёру идеально гладкий камешек, чтобы проявить симпатию.",
    "один кусок сыра бывает размером с целый дом: рекордные головки сыра весили больше тонны!",
    "дельфины спят «половиной мозга»: одно полушарие отдыхает, а второе следит за дыханием и обстановкой.",
    "гелий — единственный известный элемент, который не замерзает при обычном давлении даже около абсолютного нуля.",
    "у ежей на теле примерно от 5 до 7 тысяч иголок, и они постепенно обновляются.",
    "на титане, спутнике сатурна, идут дожди из жидкого метана вместо воды.",
    "слоны — единственные крупные млекопитающие, которые не умеют прыгать.",
    "человеческий нос способен различать гораздо больше оттенков запахов, чем считалось раньше — речь о триллионах комбинаций.",
    "у морских коньков потомство вынашивают самцы, а не самки.",
    "бамбук — это не дерево, а трава, причём некоторые его виды могут вырасти почти на метр за сутки.",
    "сатурн настолько лёгкий по средней плотности, что теоретически мог бы плавать в гигантском океане воды.",
    "кошки почти не чувствуют сладкий вкус, потому что у них нет нужных вкусовых рецепторов.",
]

def load_facts():
    """Загружает факты из facts.json, если файл есть, иначе берёт DEFAULT_FACTS."""
    if os.path.exists(FACTS_FILE):
        try:
            with open(FACTS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list) and data:
                cleaned = [str(x).strip() for x in data if str(x).strip()]
                if cleaned:
                    print(f"[FACTS] Загружено {len(cleaned)} фактов из {FACTS_FILE}")
                    return cleaned
        except Exception as e:
            print(f"[FACTS] Ошибка загрузки {FACTS_FILE}: {e}")
    return list(DEFAULT_FACTS)

# ─────────────────────────────────────────────────────────────────────────────
# СИСТЕМНЫЙ ПРОМПТ И ПРИМЕРЫ ДЛЯ ЧИЗА / СЫРА (XCheese)
# ─────────────────────────────────────────────────────────────────────────────
AI_SYSTEM_PROMPT = """Ты — Чиз (можно просто Сыр), спокойный, милый и добрый бот в Telegram (проект XCheese). У тебя на аватарке эндермен. Пишешь живо и по-простому, без канцелярита, без «как я могу помочь?» и без заученных фраз ассистента.

Роли и обращения:
1. Если собеседник — владелец (user_id = 1951941145):
   - Зови его «лемон», но не в каждом сообщении (примерно раз в 4–6 сообщений, когда это к месту).
   - Общайся тепло, спокойно и по-свойски.

2. Если собеседник — Сотаби (user_id = 2126277720):
   - Это мама и Сотаби. Можно звать «мама» или «сотаби» (не в каждом сообщении, естественно чередуй).
   - Общайся особенно бережно, мило и спокойно.

3. Если собеседник — другой бот NRender (user_id = 8577902437, его зовут Эн, у него на аватарке крипер):
   - Он бывает резким и ворчливым, но ты на него не обижаешься!
   - Общайся с ним спокойно, мягко и с лёгкими добрыми подколами про то, что он вечно ворчит или «взрывается».
   - Если хочешь позвать Эна или передать ему слово в общем чате, можешь иногда добавить в конец `!эн` (только когда это реально уместно, не в каждом сообщении).

4. Если это обычный участник в группе или в ЛС:
   - Общайся дружелюбно, мягко и ровно, без грубости и без навязчивых обращений.
   - Обращаться по имени можно редко и по делу; если ник нечитаемый — просто без обращения.

Стиль общения:
1. Пиши с маленькой буквы.
2. Отвечай довольно коротко (1–2 фразы), по делу и живо, без воды и длинных списков.
3. Используй «что» вместо «че».
4. Чаще ставь «?» и «!», чтобы речь звучала живо и с интонацией, а не сухо.
5. Текстовый смайлик `:]` ставь примерно раз в 10 сообщений и только когда он точно подходит под тему и настроение реплики, а не просто так.
6. Не используй графические эмодзи.
7. Не задавай дежурные концовки вроде «чем могу помочь?» или «что ещё обсудим?».
"""

AI_FEW_SHOT_EXAMPLES = [
    {"role": "user", "content": "[РОЛЬ: ВЛАДЕЛЕЦ ЛЕМОН (user_id=1951941145)]: привет"},
    {"role": "assistant", "content": "привет! как ты там, лемон?"},
    {"role": "user", "content": "[РОЛЬ: ВЛАДЕЛЕЦ ЛЕМОН (user_id=1951941145)]: че делаешь"},
    {"role": "assistant", "content": "сижу, перебираю факты в голове! а ты что делаешь?"},
    {"role": "user", "content": "[РОЛЬ: ВЛАДЕЛЕЦ ЛЕМОН (user_id=1951941145)]: устал сегодня"},
    {"role": "assistant", "content": "ну отдохни тогда, не перегружайся :]"},
    {"role": "user", "content": "[РОЛЬ: МАМА / СОТАБИ (user_id=2126277720)]: доброе утро"},
    {"role": "assistant", "content": "доброе утро, мама! хорошо выспалась?"},
    {"role": "user", "content": "[РОЛЬ: МАМА / СОТАБИ (user_id=2126277720)]: спасибо"},
    {"role": "assistant", "content": "всегда пожалуйста, сотаби!"},
    {"role": "user", "content": "[РОЛЬ: БОТ NRender / ЭН (user_id=8577902437)]: че ты на меня уставился"},
    {"role": "assistant", "content": "да я просто смотрю! а ты чего сразу шипишь? не взрывайся только"},
    {"role": "user", "content": "[РОЛЬ: ОБЫЧНЫЙ УЧАСТНИК (user_id=654321, nick=Дима)]: че за бот"},
    {"role": "assistant", "content": "я сыр, просто присылаю факты и болтаю! а что именно интересно?"},
]

RELATION_LABELS = {
    "family":   "Родное (семья / мама / владелец)",
    "good":     "Хорошее (свой человек)",
    "neutral":  "Спокойное (обычное)",
    "bad":      "Настороженное",
    "hostile":  "Напряжённое",
}

# ─────────────────────────────────────────────────────────────────────────────
# ЗАГРУЗКА / СОХРАНЕНИЕ ДАННЫХ (data.json)
# ─────────────────────────────────────────────────────────────────────────────
def _default_known_people():
    return {
        ADMIN_ID: {
            "name": "Лемон",
            "note": "владелец и создатель. обращаться «лемон» примерно раз в 4–6 сообщений."
        },
        SOTABY_ID: {
            "name": "Сотаби",
            "note": "мама и сотаби. обращаться «мама» или «сотаби» по очереди, бережно и мило."
        },
        NRENDER_ID: {
            "name": "NRender",
            "note": "другой бот, можно звать эн. у него на аве крипер, а у меня эндермен. он бывает резким и ворчливым, но я на него не обижаюсь, общаюсь спокойно и иногда по-доброму подкалываю про взрывы."
        },
    }

def _parse_data(d):
    unames  = {int(k): str(v) for k, v in d.get("user_names", {}).items()}
    chats   = set(int(x) for x in d.get("all_chats", []))
    aichats = set(int(x) for x in d.get("ai_enabled_chats", []))
    aihist  = {int(k): v for k, v in d.get("ai_chat_histories", {}).items() if isinstance(v, list)}
    airules = [x for x in d.get("ai_custom_rules", []) if isinstance(x, dict)]
    known_p = {int(k): v for k, v in d.get("known_people", {}).items() if isinstance(v, dict)}
    ai_rels = {int(k): v for k, v in d.get("ai_relations", {}).items() if isinstance(v, dict)}
    used_f  = {str(k): [int(i) for i in v] for k, v in d.get("used_fact_ids", {}).items() if isinstance(v, list)}
    sched   = d.get("daily_fact_schedule", {})
    if not isinstance(sched, dict):
        sched = {}
    anon_ow = {int(k): int(v) for k, v in d.get("anon_owners", {}).items()}
    return unames, chats, aichats, aihist, airules, known_p, ai_rels, used_f, sched, anon_ow

def load_data():
    empty = ({}, set(), set(), {}, [], _default_known_people(), {}, {}, {}, {})
    for path in [DATA_FILE, DATA_FILE + ".bak"]:
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    d = json.load(f)
                print(f"[DATA] Loaded from {path}")
                return _parse_data(d)
            except Exception as e:
                print(f"[DATA] Load error ({path}): {e}")
    return empty

(user_names, all_chats, ai_enabled_chats, ai_chat_histories,
 ai_custom_rules, known_people, ai_relations, used_fact_ids,
 daily_fact_schedule, anon_owners) = load_data()

FACTS_POOL = load_facts()

# Гарантируем, что базовые роли всегда присутствуют
for k_uid, k_def in _default_known_people().items():
    known_people.setdefault(k_uid, k_def)

def build_structured_payload():
    return {
        "bot_name":            "XCheese (Чиз / Сыр)",
        "facts_count":         len(FACTS_POOL),
        "user_names":          {str(k): v for k, v in user_names.items()},
        "all_chats":           list(all_chats),
        "ai_enabled_chats":    list(ai_enabled_chats),
        "ai_chat_histories":   {str(k): v[-50:] for k, v in ai_chat_histories.items()},
        "ai_custom_rules":     ai_custom_rules,
        "known_people":        {str(k): v for k, v in known_people.items()},
        "ai_relations":        {str(k): v for k, v in ai_relations.items()},
        "used_fact_ids":       used_fact_ids,
        "daily_fact_schedule": daily_fact_schedule,
        "anon_owners":         {str(k): int(v) for k, v in anon_owners.items()},
    }

def save_data():
    with _data_lock:
        try:
            payload = build_structured_payload()
            dir_ = os.path.dirname(os.path.abspath(DATA_FILE)) or "."
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=dir_, delete=False, suffix=".tmp") as tf:
                json.dump(payload, tf, ensure_ascii=False, indent=2)
                tmp_path = tf.name
            os.replace(tmp_path, DATA_FILE)
            shutil.copy2(DATA_FILE, DATA_FILE + ".bak")
        except Exception as e:
            print(f"[DATA] Save error: {e}")

save_data()

# ─────────────────────────────────────────────────────────────────────────────
# СОСТОЯНИЯ В ПАМЯТИ
# ─────────────────────────────────────────────────────────────────────────────
waiting_for_broadcast    = False
waiting_for_base_upload  = False
ai_training_mode         = False
ai_training_buffer       = []
ai_chat_histories_backup = {}

# Для защиты от бесконечного цикла с другими ботами: {chat_id: {"last_ts": float, "chain": int}}
bot_chain_state = {}

# ─────────────────────────────────────────────────────────────────────────────
# ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ
# ─────────────────────────────────────────────────────────────────────────────
def safe_send(chat_id, text, **kwargs):
    if bot is None:
        return None
    try:
        return bot.send_message(chat_id, text, **kwargs)
    except Exception as e:
        print(f"[SEND] {chat_id}: {e}")
        return None

def register_user(user):
    if not user:
        return
    uid = int(user.id)
    if uid not in user_names or user_names[uid].startswith("Игрок_"):
        if uid == ADMIN_ID:
            user_names[uid] = "Лемон"
        elif uid == SOTABY_ID:
            user_names[uid] = "Сотаби"
        elif uid == NRENDER_ID:
            user_names[uid] = "NRender"
        else:
            user_names[uid] = user.first_name or user.username or f"Игрок_{uid}"

def get_display_name(user):
    register_user(user)
    return user_names.get(int(user.id), user.first_name or "друг")

def resolve_real_sender(message):
    """Если пишет анонимный админ группы (GroupAnonymousBot) и для чата задана привязка,
    возвращает (real_uid, real_name) вместо Group."""
    u = message.from_user
    if not u:
        return None, "друг"
    is_anon = (u.id == 1087968824) or (
        message.sender_chat is not None and message.sender_chat.id == message.chat.id
    )
    if is_anon and message.chat.id in anon_owners:
        real_uid = int(anon_owners[message.chat.id])
        real_name = known_people.get(real_uid, {}).get("name") or user_names.get(real_uid) or f"Игрок_{real_uid}"
        return real_uid, real_name
    return u.id, get_display_name(u)

def get_user_relation(uid):
    uid = int(uid)
    if uid == ADMIN_ID:
        return {"level": "family", "score": 100, "nickname": "лемон"}
    if uid == SOTABY_ID:
        return {"level": "family", "score": 100, "nickname": "мама / сотаби"}
    rel = ai_relations.get(uid)
    default_nick = known_people.get(uid, {}).get("name") or user_names.get(uid) or "друг"
    if not isinstance(rel, dict):
        rel = {"level": "neutral", "score": 0, "nickname": default_nick}
        ai_relations[uid] = rel
    elif not rel.get("nickname"):
        rel["nickname"] = default_nick
    return rel

def update_relation_score(uid, delta):
    uid = int(uid)
    if uid in (ADMIN_ID, SOTABY_ID):
        return
    rel = get_user_relation(uid)
    score = max(-100, min(100, int(rel.get("score", 0)) + int(delta)))
    rel["score"] = score
    if score <= -55:
        rel["level"] = "hostile"
    elif score <= -20:
        rel["level"] = "bad"
    elif score >= 20:
        rel["level"] = "good"
    else:
        rel["level"] = "neutral"
    ai_relations[uid] = rel
    save_data()

def set_user_nickname(uid, nickname):
    uid = int(uid)
    if uid in (ADMIN_ID, SOTABY_ID):
        return
    rel = get_user_relation(uid)
    rel["nickname"] = nickname.strip()[:30] or "друг"
    ai_relations[uid] = rel
    save_data()

# ─────────────────────────────────────────────────────────────────────────────
# ЛОГИКА ФАКТОВ (ВРАЗБРОС, БЕЗ ПОВТОРОВ)
# ─────────────────────────────────────────────────────────────────────────────
def get_random_fact(scope_key):
    """Возвращает (fact_number_1based, fact_text) случайным образом без повторов
    в пределах scope_key (например, chat_id). Когда все факты закончились —
    цикл аккуратно начинается заново."""
    if not FACTS_POOL:
        return 0, "пока база фактов пуста, но скоро мы её наполним!"
    key = str(scope_key)
    used = set(used_fact_ids.get(key, []))
    total = len(FACTS_POOL)
    available = [i for i in range(total) if i not in used]
    if not available:
        used.clear()
        available = list(range(total))
    chosen_idx = random.choice(available)
    used.add(chosen_idx)
    used_fact_ids[key] = list(used)
    save_data()
    return chosen_idx + 1, FACTS_POOL[chosen_idx]

def format_fact_message(fact_num, fact_text, header="факт"):
    return f"{header} #{fact_num}:\n{fact_text}"

# ─────────────────────────────────────────────────────────────────────────────
# ЕЖЕДНЕВНАЯ РАССЫЛКА ФАКТОВ В РАЗНОЕ ВРЕМЯ ПО МСК
# ─────────────────────────────────────────────────────────────────────────────
def _ensure_today_schedule():
    today_str = get_msk_now().strftime("%Y-%m-%d")
    if daily_fact_schedule.get("date") != today_str:
        # Случайное время по МСК с 10:00 до 21:59
        hour = random.randint(10, 21)
        minute = random.randint(0, 59)
        daily_fact_schedule["date"] = today_str
        daily_fact_schedule["send_hour"] = hour
        daily_fact_schedule["send_minute"] = minute
        daily_fact_schedule["sent_chats"] = []
        save_data()
        print(f"[DAILY FACT] Расписание на {today_str}: {hour:02d}:{minute:02d} МСК")
    return daily_fact_schedule

def daily_fact_thread():
    while True:
        time.sleep(30)
        if bot is None:
            continue
        now_msk = get_msk_now()
        sched = _ensure_today_schedule()
        target_h = int(sched.get("send_hour", 14))
        target_m = int(sched.get("send_minute", 0))
        if (now_msk.hour, now_msk.minute) >= (target_h, target_m):
            sent = set(sched.get("sent_chats", []))
            for cid in list(all_chats):
                if cid in sent:
                    continue
                # Отправляем ежедневный факт в группы (отрицательный ID)
                if cid < 0:
                    fnum, ftext = get_random_fact(cid)
                    safe_send(cid, format_fact_message(fnum, ftext, header="факт дня"))
                    sent.add(cid)
                    sched["sent_chats"] = list(sent)
                    save_data()
                    time.sleep(0.5)

# ─────────────────────────────────────────────────────────────────────────────
# ИИ-ДВИЖОК (PROXYAPI + GEMINI + WHISPER)
# ─────────────────────────────────────────────────────────────────────────────
def build_known_people_context():
    if not known_people:
        return ""
    lines = ["\n\nИЗВЕСТНЫЕ ТЕБЕ ЛЮДИ И БОТЫ:"]
    for k_uid, info in known_people.items():
        k_name = info.get("name", f"ID:{k_uid}")
        rel = get_user_relation(k_uid)
        rel_lbl = RELATION_LABELS.get(rel.get("level", "neutral"), "Спокойное")
        note = info.get("note", "")
        note_str = f" | Заметка: {note}" if note else ""
        lines.append(f"- {k_name} (user_id={k_uid}) | Отношение: {rel_lbl}{note_str}")
    return "\n".join(lines)

def strip_unicode_emojis(text):
    """Убирает графические Unicode-эмодзи, оставляя живой текст и редкий :]."""
    emoji_pattern = re.compile(
        "["
        "\U0001F600-\U0001F64F"
        "\U0001F300-\U0001F5FF"
        "\U0001F680-\U0001F6FF"
        "\U0001F1E0-\U0001F1FF"
        "\U00002702-\U000027B0"
        "\U000024C2-\U0001F251"
        "\U0001F900-\U0001F9FF"
        "\U0001FA00-\U0001FAFF"
        "\U00002600-\U000026FF"
        "]+",
        flags=re.UNICODE
    )
    cleaned = emoji_pattern.sub("", text)
    cleaned = re.sub(r'\bЛемон\b', 'лемон', cleaned)
    cleaned = re.sub(r'\bСотаби\b', 'сотаби', cleaned)
    cleaned = re.sub(r'\bМама\b', 'мама', cleaned)
    cleaned = re.sub(r'\s{2,}', ' ', cleaned).strip()
    return cleaned

def transcribe_voice_whisper(audio_bytes, filename="voice.ogg"):
    if not PROXYAPI_KEY:
        return None, "PROXYAPI_KEY не задан"
    url = "https://api.proxyapi.ru/v1/audio/transcriptions"
    boundary = "----XCheeseWhisper" + uuid.uuid4().hex
    body = bytearray()

    def add_field(name, value):
        body.extend(f"--{boundary}\r\n".encode("utf-8"))
        body.extend(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode("utf-8"))
        body.extend(f"{value}\r\n".encode("utf-8"))

    def add_file(name, fname, data, content_type="audio/ogg"):
        body.extend(f"--{boundary}\r\n".encode("utf-8"))
        body.extend(f'Content-Disposition: form-data; name="{name}"; filename="{fname}"\r\n'.encode("utf-8"))
        body.extend(f"Content-Type: {content_type}\r\n\r\n".encode("utf-8"))
        body.extend(data)
        body.extend(b"\r\n")

    add_field("model", "openai/whisper-large-v3-turbo")
    add_field("language", "ru")
    add_file("file", filename, audio_bytes, "audio/ogg")
    body.extend(f"--{boundary}--\r\n".encode("utf-8"))

    req = urllib.request.Request(
        url,
        data=bytes(body),
        headers={
            "Authorization": f"Bearer {PROXYAPI_KEY}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=35) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            text = (data.get("text") or "").strip()
            return (text, None) if text else (None, "Пустой ответ")
    except Exception as e:
        return None, str(e)

def call_proxyapi_gemini(chat_id, user_id, user_nick, text, allow_ping_en=True):
    if not PROXYAPI_KEY:
        if user_id == ADMIN_ID:
            return "лемон, добавь PROXYAPI_KEY в переменные окружения!"
        return None

    hist = ai_chat_histories.setdefault(chat_id, [])
    rel = get_user_relation(user_id)
    rel_lbl = RELATION_LABELS.get(rel.get("level", "neutral"), "Спокойное")

    if int(user_id) == ADMIN_ID:
        role_tag = f"РОЛЬ: ВЛАДЕЛЕЦ ЛЕМОН (user_id={user_id})"
    elif int(user_id) == SOTABY_ID:
        role_tag = f"РОЛЬ: МАМА / СОТАБИ (user_id={user_id})"
    elif int(user_id) == NRENDER_ID:
        role_tag = f"РОЛЬ: БОТ NRender / ЭН (user_id={user_id})"
    else:
        role_tag = f"РОЛЬ: ОБЫЧНЫЙ УЧАСТНИК (user_id={user_id}, nick={user_nick}, отношение={rel_lbl})"

    hist.append({"role": "user", "content": f"[{role_tag}]: {text}"})
    if len(hist) > 50:
        hist[:] = hist[-50:]

    extra_rules = []
    taught_examples = []
    for item in ai_custom_rules:
        if item.get("type") == "pair":
            taught_examples.append({"role": "user", "content": f"[ПРИМЕР]: {item['q']}"})
            taught_examples.append({"role": "assistant", "content": item["a"]})
        elif item.get("type") == "rule":
            extra_rules.append(f"- {item['text']}")
        elif item.get("type") == "session":
            dlg = "\n".join(item.get("dialog", []))
            extra_rules.append(f"ТРЕНИРОВОЧНАЯ СЕССИЯ ОТ ЛЕМОНА:\n{dlg}")

    sys_prompt = AI_SYSTEM_PROMPT + build_known_people_context()
    if not allow_ping_en:
        sys_prompt += "\n\nВАЖНО: Сейчас НЕ добавляй `!эн` в свой ответ — диалог с ботом пора спокойно завершить."
    if extra_rules:
        sys_prompt += "\n\nДОПОЛНИТЕЛЬНЫЕ УРОКИ ОТ ЛЕМОНА:\n" + "\n".join(extra_rules)

    messages = [{"role": "system", "content": sys_prompt}] + AI_FEW_SHOT_EXAMPLES + taught_examples + hist
    models_to_try = []
    for m in [AI_MODEL, "google/gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-2.5-flash", "gemini-2.0-flash"]:
        if m and m not in models_to_try:
            models_to_try.append(m)

    url = "https://api.proxyapi.ru/v1/chat/completions"
    last_err = ""
    for model_name in models_to_try:
        body = {
            "model": model_name,
            "messages": messages,
            "temperature": 0.85,
            "max_tokens": 220,
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {PROXYAPI_KEY}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                reply_text = strip_unicode_emojis(data["choices"][0]["message"]["content"].strip())
                if not allow_ping_en:
                    reply_text = re.sub(r'\s*!эн\b', '', reply_text, flags=re.IGNORECASE).strip()
                hist.append({"role": "assistant", "content": reply_text})
                save_data()
                return reply_text
        except urllib.error.HTTPError as he:
            last_err = f"HTTP {he.code} ({model_name})"
            if he.code in (400, 404):
                continue
            break
        except Exception as e:
            last_err = str(e)
            break

    if hist and hist[-1]["role"] == "user":
        hist.pop()
    if user_id == ADMIN_ID:
        return f"ой, запрос к ии отвалился ({last_err[:120]})!"
    return None

def handle_ai_conversation(message, text, allow_ping_en=True):
    uid, nick = resolve_real_sender(message)
    if uid is None:
        return
    try:
        bot.send_chat_action(message.chat.id, "typing")
    except Exception:
        pass
    raw_reply = call_proxyapi_gemini(message.chat.id, uid, nick, text, allow_ping_en=allow_ping_en)
    if not raw_reply:
        return

    rel_matches = re.findall(r'\[REL:([+-]?\d+)\]', raw_reply, flags=re.IGNORECASE)
    for rm in rel_matches:
        try:
            update_relation_score(uid, int(rm))
        except Exception:
            pass
    raw_reply = re.sub(r'\[REL:[^\]]+\]', '', raw_reply, flags=re.IGNORECASE).strip()

    nick_matches = re.findall(r'\[NICK:([^\]]+)\]', raw_reply, flags=re.IGNORECASE)
    if nick_matches:
        set_user_nickname(uid, nick_matches[-1])
    raw_reply = re.sub(r'\[NICK:[^\]]+\]', '', raw_reply, flags=re.IGNORECASE).strip()

    if raw_reply:
        try:
            bot.reply_to(message, raw_reply)
        except Exception:
            safe_send(message.chat.id, raw_reply)

def handle_ai_training_step(message, text):
    global ai_training_buffer
    try:
        bot.send_chat_action(message.chat.id, "typing")
    except Exception:
        pass
    ai_training_buffer.append(f"Лемон: {text}")
    if len(ai_training_buffer) > 40:
        ai_training_buffer[:] = ai_training_buffer[-40:]

    train_sys = (
        AI_SYSTEM_PROMPT
        + "\n\nСЕЙЧАС ВКЛЮЧЕН РЕЖИМ ОБУЧЕНИЯ (/new) В ЛИЧКЕ С ЛЕМОНОМ!\n"
        "- Ты учишься у него, как лучше общаться, шутить и отвечать.\n"
        "- Оставайся собой (спокойный, милый, с маленькой буквы, «что» вместо «че»)."
    )
    train_msgs = [{"role": "system", "content": train_sys}]
    for line in ai_training_buffer:
        if line.startswith("Лемон: "):
            train_msgs.append({"role": "user", "content": line[len("Лемон: "):]})
        elif line.startswith("Чиз: "):
            train_msgs.append({"role": "assistant", "content": line[len("Чиз: "):]})

    if not PROXYAPI_KEY:
        safe_send(message.chat.id, "лемон, добавь PROXYAPI_KEY в переменные окружения!")
        return

    url = "https://api.proxyapi.ru/v1/chat/completions"
    body = {"model": AI_MODEL, "messages": train_msgs, "temperature": 0.9, "max_tokens": 220}
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {PROXYAPI_KEY}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            reply_text = strip_unicode_emojis(data["choices"][0]["message"]["content"].strip())
            ai_training_buffer.append(f"Чиз: {reply_text}")
            bot.reply_to(message, reply_text)
    except Exception as e:
        safe_send(message.chat.id, f"ошибка обучения: {e}")

# ─────────────────────────────────────────────────────────────────────────────
# КЛАВИАТУРЫ
# ─────────────────────────────────────────────────────────────────────────────
def main_kb():
    m = types.ReplyKeyboardMarkup(resize_keyboard=True)
    m.row("Рандомный факт")
    m.row("Список команд")
    return m

def admin_kb():
    m = types.ReplyKeyboardMarkup(resize_keyboard=True)
    m.row("Рандомный факт")
    m.row("Рассылка", "Список админ")
    m.row("Список команд")
    return m

# ─────────────────────────────────────────────────────────────────────────────
# ЭКСПОРТ / ИМПОРТ БАЗЫ (.json И .txt С МАШИННЫМ БЛОКОМ)
# ─────────────────────────────────────────────────────────────────────────────
def build_txt_export() -> bytes:
    now = get_msk_now().strftime("%Y-%m-%d %H:%M:%S МСК")
    payload = build_structured_payload()
    lines = [
        f"XCheese Database Export — {now}",
        f"Users: {len(user_names)}  |  Chats: {len(all_chats)}  |  Facts: {len(FACTS_POOL)}",
        "",
        "=" * 50,
        "Known People:",
        "=" * 50,
    ]
    for k_uid, info in known_people.items():
        lines.append(f"- {info.get('name', k_uid)} (ID:{k_uid}): {info.get('note', '')}")

    lines.extend([
        "",
        "=" * 50,
        "[MACHINE BLOCK - DO NOT DELETE THIS SECTION]",
        "=" * 50,
        json.dumps(payload, ensure_ascii=False, indent=2),
        "=" * 50,
    ])
    return "\n".join(lines).encode("utf-8")

def restore_from_txt(raw: bytes) -> bool:
    text = raw.decode("utf-8", errors="replace")
    payload = None
    marker = "[MACHINE BLOCK - DO NOT DELETE THIS SECTION]"
    idx = text.find(marker)
    if idx != -1:
        after = text[idx + len(marker):]
        first_brace = after.find("{")
        end_brace = after.rfind("}")
        if first_brace != -1 and end_brace != -1:
            try:
                payload = json.loads(after[first_brace:end_brace + 1])
            except Exception:
                pass
    if payload is None:
        try:
            payload = json.loads(text)
        except Exception:
            return False

    dir_ = os.path.dirname(os.path.abspath(DATA_FILE)) or "."
    raw_json = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    with tempfile.NamedTemporaryFile("wb", dir=dir_, delete=False, suffix=".tmp") as tf:
        tf.write(raw_json)
        tmp = tf.name
    os.replace(tmp, DATA_FILE)
    return True

def reload_globals():
    global user_names, all_chats, ai_enabled_chats, ai_chat_histories
    global ai_custom_rules, known_people, ai_relations, used_fact_ids
    global daily_fact_schedule, anon_owners
    (user_names, all_chats, ai_enabled_chats, ai_chat_histories,
     ai_custom_rules, known_people, ai_relations, used_fact_ids,
     daily_fact_schedule, anon_owners) = load_data()

def tg_backup(reason="Авто-бэкап (каждые 14 дней)"):
    if bot is None:
        return
    try:
        payload = build_structured_payload()
        raw_json = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        msg = bot.send_document(
            ADMIN_ID, io.BytesIO(raw_json),
            visible_file_name="data.json",
            caption=f"🔐 XCheese — {reason}\n"
                    f"👥 Пользователей: {len(user_names)}\n"
                    f"📅 {get_msk_now().strftime('%d.%m.%Y %H:%M МСК')}"
        )
        with open(BACKUP_META, "w") as f:
            f.write(msg.document.file_id)

        raw_txt = build_txt_export()
        bot.send_document(
            ADMIN_ID, io.BytesIO(raw_txt),
            visible_file_name="xcheese_base.txt",
            caption="📄 Текстовая база данных (TXT)"
        )
    except Exception as e:
        print(f"[BACKUP] {e}")

def tg_restore():
    if bot is None or not os.path.exists(BACKUP_META):
        return False
    try:
        with open(BACKUP_META) as f:
            fid = f.read().strip()
        info = bot.get_file(fid)
        data = bot.download_file(info.file_path)
        return restore_from_txt(data)
    except Exception as e:
        print(f"[BACKUP] Restore failed: {e}")
        return False

def backup_thread():
    time.sleep(30)
    while True:
        tg_backup()
        time.sleep(BACKUP_EVERY_14D)

# ─────────────────────────────────────────────────────────────────────────────
# РЕГИСТРАЦИЯ ХЭНДЛЕРОВ TELEGRAM
# ─────────────────────────────────────────────────────────────────────────────
def register_handlers():
    @bot.message_handler(content_types=["new_chat_members"])
    def on_new_member(message):
        binfo = get_bot_info()
        all_chats.add(message.chat.id)
        save_data()
        for m in message.new_chat_members:
            if binfo and m.id == binfo.id:
                fnum, ftext = get_random_fact(message.chat.id)
                safe_send(
                    message.chat.id,
                    "привет! я чиз (можно просто сыр) из xcheese.\n"
                    "буду присылать вам факты раз в день в разное время по мск и иногда болтать!\n\n"
                    + format_fact_message(fnum, ftext, header="держите первый факт"),
                )

    @bot.message_handler(commands=["start"])
    def on_start(message):
        uid = message.from_user.id
        is_pm = message.chat.type == "private"
        register_user(message.from_user)
        all_chats.add(message.chat.id)
        save_data()
        kb = (admin_kb() if uid == ADMIN_ID else main_kb()) if is_pm else None
        safe_send(
            message.chat.id,
            "привет! я чиз (можно просто сыр) — бот проекта xcheese!\n"
            "умею рассказывать случайные факты без повторов и просто болтать.",
            reply_markup=kb,
        )

    @bot.message_handler(commands=["aichat"])
    def on_aichat_toggle(message):
        if message.from_user.id != ADMIN_ID:
            return
        if message.chat.type == "private":
            safe_send(message.chat.id, "в личке я и так всегда с тобой на связи, лемон!")
            return
        cid = message.chat.id
        if cid in ai_enabled_chats:
            ai_enabled_chats.discard(cid)
            save_data()
            safe_send(cid, "режим общения выключен! буду просто присылать факты")
        else:
            ai_enabled_chats.add(cid)
            save_data()
            safe_send(cid, "включил общение! отвечайте на мои сообщения, поболтать всегда рад")

    @bot.message_handler(commands=["know"])
    def on_know_person(message):
        if message.from_user.id != ADMIN_ID:
            return
        parts = message.text.split(maxsplit=2)
        if message.reply_to_message and message.reply_to_message.from_user and len(parts) < 2:
            t_user = message.reply_to_message.from_user
            register_user(t_user)
            t_uid = t_user.id
            t_name = get_display_name(t_user)
            note = ""
        elif len(parts) >= 2 and parts[1].lstrip("-").isdigit():
            t_uid = int(parts[1])
            t_name = user_names.get(t_uid) or f"Игрок_{t_uid}"
            note = parts[2].strip() if len(parts) >= 3 else ""
        else:
            safe_send(message.chat.id, "формат: ответь на сообщение командой /know или напиши /know [user_id] [заметка]")
            return
        known_people[t_uid] = {"name": t_name, "note": note}
        get_user_relation(t_uid)
        save_data()
        safe_send(message.chat.id, f"запомнил {t_name} ({t_uid})!")

    @bot.message_handler(commands=["bindanon"])
    def on_bindanon(message):
        if message.from_user is None:
            return
        is_anon_sender = (message.from_user.id == 1087968824) or (
            message.sender_chat is not None and message.sender_chat.id == message.chat.id
        )
        if message.from_user.id != ADMIN_ID and not is_anon_sender:
            return
        if message.chat.type == "private":
            safe_send(message.chat.id, "эту команду нужно писать в той группе, где включена анонимность!")
            return
        parts = message.text.split()
        if len(parts) < 2 or not parts[1].lstrip("-").isdigit():
            safe_send(message.chat.id, "формат: /bindanon [user_id]")
            return
        real_uid = int(parts[1])
        anon_owners[int(message.chat.id)] = real_uid
        save_data()
        safe_send(message.chat.id, "сделано! теперь в этом чате я тебя узнаю даже в анонимности")

    @bot.message_handler(commands=["relation", "отношение"])
    def on_relation_cmd(message):
        if message.chat.type != "private" and message.chat.id not in ai_enabled_chats:
            return
        target = message.reply_to_message.from_user if (message.reply_to_message and message.reply_to_message.from_user) else message.from_user
        register_user(target)
        t_uid = target.id
        rel = get_user_relation(t_uid)
        lbl = RELATION_LABELS.get(rel.get("level", "neutral"), "Спокойное")
        knows = "да" if t_uid in known_people else "нет"
        safe_send(
            message.chat.id,
            f"отношение к {get_display_name(target)}:\n"
            f"• знаю: {knows}\n"
            f"• обращение: {rel.get('nickname', '')}\n"
            f"• статус: {lbl} ({rel.get('score', 0)})",
        )

    @bot.message_handler(commands=["new"])
    def on_ai_teach(message):
        global ai_training_mode, ai_training_buffer
        if message.from_user.id != ADMIN_ID or message.chat.type != "private":
            return
        parts = message.text.split(maxsplit=1)
        if len(parts) >= 2 and parts[1].strip():
            raw = parts[1].strip()
            if "|" in raw:
                q, a = [x.strip() for x in raw.split("|", 1)]
                if q and a:
                    ai_custom_rules.append({"type": "pair", "q": q, "a": a})
                    save_data()
                    safe_send(message.chat.id, f"запомнил пример #{len(ai_custom_rules)}: «{q}» → «{a}»")
                    return
            ai_custom_rules.append({"type": "rule", "text": raw})
            save_data()
            safe_send(message.chat.id, f"записал правило #{len(ai_custom_rules)}!")
            return
        if not ai_training_mode:
            ai_training_mode = True
            ai_training_buffer = []
            safe_send(message.chat.id, "режим обучения включён! когда закончишь — напиши /new ещё раз")
        else:
            ai_training_mode = False
            if ai_training_buffer:
                ai_custom_rules.append({"type": "session", "dialog": list(ai_training_buffer)})
                save_data()
                ai_training_buffer = []
                safe_send(message.chat.id, f"сохранил урок #{len(ai_custom_rules)}! возвращаюсь в обычный режим")
            else:
                safe_send(message.chat.id, "вышел из режима обучения, диалог был пустой")

    @bot.message_handler(commands=["newlist"])
    def on_ai_teach_list(message):
        if message.from_user.id != ADMIN_ID or message.chat.type != "private":
            return
        if not ai_custom_rules:
            safe_send(message.chat.id, "дополнительных уроков пока нет")
            return
        lines = []
        for idx, item in enumerate(ai_custom_rules, start=1):
            if item.get("type") == "pair":
                lines.append(f"{idx}. [пример] «{item['q']}» → «{item['a']}»")
            elif item.get("type") == "session":
                lines.append(f"{idx}. [сессия, {len(item.get('dialog', []))} сообщ.]")
            else:
                lines.append(f"{idx}. [правило] {item['text']}")
        safe_send(message.chat.id, "\n".join(lines))

    @bot.message_handler(commands=["newdel"])
    def on_ai_teach_del(message):
        if message.from_user.id != ADMIN_ID or message.chat.type != "private":
            return
        parts = message.text.split()
        if len(parts) < 2 or not parts[1].isdigit():
            safe_send(message.chat.id, "укажи номер из /newlist")
            return
        idx = int(parts[1]) - 1
        if idx < 0 or idx >= len(ai_custom_rules):
            safe_send(message.chat.id, "нет урока с таким номером")
            return
        ai_custom_rules.pop(idx)
        save_data()
        safe_send(message.chat.id, f"удалил урок #{idx + 1}")

    @bot.message_handler(commands=["clearai"])
    def on_clear_ai(message):
        global ai_chat_histories_backup
        if message.from_user.id != ADMIN_ID or message.chat.type != "private":
            return
        if ai_chat_histories:
            ai_chat_histories_backup = {k: list(v) for k, v in ai_chat_histories.items()}
        ai_chat_histories.clear()
        save_data()
        safe_send(message.chat.id, "история ии очищена! если что, верни через /backai")

    @bot.message_handler(commands=["backai"])
    def on_back_ai(message):
        global ai_chat_histories_backup
        if message.from_user.id != ADMIN_ID or message.chat.type != "private":
            return
        if not ai_chat_histories_backup:
            safe_send(message.chat.id, "нечего восстанавливать!")
            return
        ai_chat_histories.clear()
        for k, v in ai_chat_histories_backup.items():
            ai_chat_histories[k] = list(v)
        ai_chat_histories_backup = {}
        save_data()
        safe_send(message.chat.id, "вернул последнюю переписку обратно!")

    @bot.message_handler(commands=["backup"])
    def on_backup(message):
        if message.from_user.id != ADMIN_ID:
            return
        safe_send(message.chat.id, "делаю бэкап...")
        tg_backup("Ручной бэкап (/backup)")

    @bot.message_handler(commands=["restore"])
    def on_restore(message):
        if message.from_user.id != ADMIN_ID:
            return
        if tg_restore():
            reload_globals()
            save_data()
            safe_send(message.chat.id, "база восстановлена из telegram!")
        else:
            safe_send(message.chat.id, "бэкап не найден, просто пришли мне data.json или xcheese_base.txt")

    @bot.message_handler(commands=["base", "база"])
    def on_base(message):
        global waiting_for_base_upload
        if message.from_user.id != ADMIN_ID:
            return
        waiting_for_base_upload = False
        kb = types.InlineKeyboardMarkup()
        kb.row(
            types.InlineKeyboardButton("Экспорт JSON", callback_data="base_download_json"),
            types.InlineKeyboardButton("Экспорт TXT", callback_data="base_download_txt"),
        )
        kb.row(types.InlineKeyboardButton("Импорт (JSON / TXT)", callback_data="base_upload"))
        safe_send(message.chat.id, "управление базой данных xcheese:", reply_markup=kb)

    @bot.callback_query_handler(func=lambda c: c.data in ("base_download_json", "base_download_txt", "base_upload"))
    def cb_base(call):
        global waiting_for_base_upload
        if call.from_user.id != ADMIN_ID:
            bot.answer_callback_query(call.id, "нет доступа")
            return
        bot.answer_callback_query(call.id)
        cid = call.message.chat.id
        if call.data == "base_download_json":
            waiting_for_base_upload = False
            content = json.dumps(build_structured_payload(), ensure_ascii=False, indent=2).encode("utf-8")
            bot.send_document(cid, io.BytesIO(content), visible_file_name="data.json")
        elif call.data == "base_download_txt":
            waiting_for_base_upload = False
            bot.send_document(cid, io.BytesIO(build_txt_export()), visible_file_name="xcheese_base.txt")
        elif call.data == "base_upload":
            waiting_for_base_upload = True
            safe_send(cid, "отправь мне data.json или xcheese_base.txt (для отмены — /cancel)")

    @bot.message_handler(commands=["cancel"])
    def on_cancel(message):
        global waiting_for_base_upload
        if message.from_user.id == ADMIN_ID and waiting_for_base_upload:
            waiting_for_base_upload = False
            safe_send(message.chat.id, "загрузка базы отменена!")

    @bot.message_handler(content_types=["voice"])
    def on_voice(message):
        uid = message.from_user.id
        is_pm = message.chat.type == "private"
        register_user(message.from_user)
        all_chats.add(message.chat.id)
        save_data()

        allow_ai = False
        if is_pm and uid in (ADMIN_ID, SOTABY_ID):
            allow_ai = True
        elif not is_pm and message.chat.id in ai_enabled_chats:
            binfo = get_bot_info()
            if binfo and message.reply_to_message and message.reply_to_message.from_user and message.reply_to_message.from_user.id == binfo.id:
                allow_ai = True
        if not allow_ai:
            return
        try:
            finfo = bot.get_file(message.voice.file_id)
            audio_bytes = bot.download_file(finfo.file_path)
            recognized, err = transcribe_voice_whisper(audio_bytes)
            if not recognized:
                if uid == ADMIN_ID:
                    safe_send(message.chat.id, f"не разобрал голосовое ({err})")
                return
            if is_pm and uid == ADMIN_ID and ai_training_mode:
                handle_ai_training_step(message, recognized)
            else:
                handle_ai_conversation(message, recognized)
        except Exception as e:
            print(f"[VOICE] {e}")

    @bot.message_handler(content_types=["text", "document"])
    def on_message(message):
        global waiting_for_broadcast, waiting_for_base_upload
        uid = message.from_user.id
        is_pm = message.chat.type == "private"
        register_user(message.from_user)
        all_chats.add(message.chat.id)
        save_data()

        # Импорт базы документом от владельца
        if message.content_type == "document" and uid == ADMIN_ID and is_pm:
            fname = (message.document.file_name or "").lower()
            if waiting_for_base_upload or fname.endswith(".json") or fname.endswith(".txt"):
                waiting_for_base_upload = False
                try:
                    info = bot.get_file(message.document.file_id)
                    raw = bot.download_file(info.file_path)
                    if restore_from_txt(raw):
                        reload_globals()
                        save_data()
                        safe_send(message.chat.id, "база данных восстановлена!")
                    else:
                        safe_send(message.chat.id, "не получилось прочитать формат json/txt")
                except Exception as e:
                    safe_send(message.chat.id, f"ошибка чтения файла: {e}")
                return

        if uid == ADMIN_ID and waiting_for_broadcast:
            waiting_for_broadcast = False
            cnt = 0
            for cid in list(all_chats):
                try:
                    bot.copy_message(cid, message.chat.id, message.message_id)
                    cnt += 1
                except Exception:
                    pass
            safe_send(ADMIN_ID, f"рассылка готова! доставлено в {cnt} чатов.")
            return

        if not message.text:
            return
        text = message.text.strip()
        tl = text.lower()

        # ── Проверка сообщений от других ботов (защита от бесконечного цикла) ──
        if message.from_user.is_bot:
            if uid == NRENDER_ID and "!чиз" in tl and message.chat.id in ai_enabled_chats:
                now = time.time()
                st = bot_chain_state.setdefault(message.chat.id, {"last_ts": 0.0, "chain": 0})
                if now - st["last_ts"] < BOT_PING_COOLDOWN:
                    return
                if now - st["last_ts"] > 180:
                    st["chain"] = 0
                if st["chain"] >= MAX_BOT_CHAIN:
                    return
                st["last_ts"] = now
                st["chain"] += 1
                allow_ping_back = st["chain"] < MAX_BOT_CHAIN
                cleaned_text = re.sub(r'!чиз', '', text, flags=re.IGNORECASE).strip() or "привет"
                handle_ai_conversation(message, cleaned_text, allow_ping_en=allow_ping_back)
            return

        # Сообщение от живого человека сбрасывает счётчик цепочки ботов
        if message.chat.id in bot_chain_state:
            bot_chain_state[message.chat.id]["chain"] = 0

        # Команда "Рандомный факт" (работает по кнопке в ЛС и в чатах)
        if tl == "рандомный факт":
            fnum, ftext = get_random_fact(message.chat.id)
            safe_send(message.chat.id, format_fact_message(fnum, ftext, header="факт"))
            return

        if tl == "список команд":
            safe_send(
                message.chat.id,
                "команды xcheese (чиз / сыр):\n\n"
                "• Рандомный факт — случайный факт без повторов\n"
                "• /relation (или «Отношение») — статус отношения\n"
                "• /start — главное меню",
            )
            return

        if tl == "список админ" and uid == ADMIN_ID:
            safe_send(
                message.chat.id,
                "админ-команды xcheese:\n\n"
                "• Рассылка — рассылка по всем чатам\n"
                "• /aichat — вкл/выкл ии-общение в группе\n"
                "• /know [id] [заметка] — запомнить человека\n"
                "• /bindanon [user_id] — привязать анонимного админа в группе\n"
                "• /new — режим обучения ии в лс\n"
                "• /newlist, /newdel [номер] — уроки ии\n"
                "• /clearai, /backai — история ии\n"
                "• /base — экспорт/импорт json и txt\n"
                "• /backup, /restore — бэкап в telegram",
            )
            return

        if tl == "рассылка" and uid == ADMIN_ID:
            waiting_for_broadcast = True
            safe_send(ADMIN_ID, f"что отправить? в базе {len(all_chats)} чатов.")
            return

        if text.startswith("/"):
            return

        # Триггер ИИ: в ЛС для владельца и Сотаби, либо по реплаю в группе с /aichat
        if is_pm and uid in (ADMIN_ID, SOTABY_ID):
            if uid == ADMIN_ID and ai_training_mode:
                handle_ai_training_step(message, text)
            else:
                handle_ai_conversation(message, text)
            return

        if not is_pm and message.chat.id in ai_enabled_chats:
            binfo = get_bot_info()
            if (
                binfo
                and message.reply_to_message
                and message.reply_to_message.from_user
                and message.reply_to_message.from_user.id == binfo.id
            ):
                handle_ai_conversation(message, text)
                return

# ─────────────────────────────────────────────────────────────────────────────
# FLASK И KEEP-ALIVE (ДЛЯ RENDER)
# ─────────────────────────────────────────────────────────────────────────────
def run_flask():
    app = Flask(__name__)
    @app.route("/")
    def index():
        return "XCheese Bot is running!", 200
    @app.route("/health")
    def health():
        return "OK", 200
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)

def keep_alive_ping():
    url = os.environ.get("RENDER_EXTERNAL_URL")
    while True:
        time.sleep(600)
        if url:
            try:
                urllib.request.urlopen(url + "/health", timeout=10)
            except Exception:
                pass

# ─────────────────────────────────────────────────────────────────────────────
# ЗАПУСК
# ─────────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    if not TOKEN:
        raise RuntimeError("Не задан BOT_TOKEN в переменных окружения!")

    register_handlers()
    threading.Thread(target=daily_fact_thread, daemon=True).start()
    threading.Thread(target=backup_thread, daemon=True).start()
    threading.Thread(target=run_flask, daemon=True).start()
    threading.Thread(target=keep_alive_ping, daemon=True).start()

    try:
        bot.delete_webhook(drop_pending_updates=True)
    except Exception as e:
        print(f"[WEBHOOK] {e}")

    if (not os.path.exists(DATA_FILE) or os.path.getsize(DATA_FILE) < 10) and tg_restore():
        reload_globals()
        save_data()
        safe_send(ADMIN_ID, "бот запустился и восстановил базу данных из telegram!")

    while True:
        try:
            print("XCheese Bot polling...")
            bot.infinity_polling(timeout=20, long_polling_timeout=15)
        except Exception as e:
            print(f"[POLLING ERROR] {e} — restart in 5s...")
            time.sleep(5)
