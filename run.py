import os
import threading
import traceback
from http.server import HTTPServer, BaseHTTPRequestHandler
from pymongo import MongoClient
import telegram
from telegram import InputMediaPhoto

def load_and_fix_bot():
    with open("bot.py", "r", encoding="utf-8") as f:
        text = f.read()

    lines = text.replace("\t", "    ").splitlines()
    start_f = None
    for i, line in enumerate(lines):
        if 'if data in ("f_atk"' in line:
            start_f = i
            break

    if start_f is not None:
        orig = len(lines[start_f]) - len(lines[start_f].lstrip(" "))
        if orig > 4:
            shift = orig - 4
            for i in range(start_f, len(lines)):
                line = lines[i]
                if not line.strip():
                    continue
                cur = len(line) - len(line.lstrip(" "))
                if i > start_f and cur < orig:
                    break
                if line.startswith(" " * shift):
                    lines[i] = line[shift:]

    for i, line in enumerate(lines):
        if 'if data.startswith(("gratk:"' in line:
            lines[i] = "    " + line.lstrip(" ")
            break

    return "\n".join(lines) + "\n"

class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"OK")

def run_server():
    port = int(os.environ.get("PORT", 10000))
    HTTPServer(("0.0.0.0", port), HealthHandler).serve_forever()

threading.Thread(target=run_server, daemon=True).start()

fixed_code = load_and_fix_bot()
ns = {"__name__": "bot_module"}
exec(compile(fixed_code, "bot.py", "exec"), ns)

MONGO_URI = os.environ.get("MONGO_URI")
col = None

if MONGO_URI:
    try:
        client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
        db = client["solo_leveling_db"]
        col = db["game_data"]

        def mongo_load_data():
            data = ns["SAVE_DATA"]
            data.clear()
            doc = col.find_one({"_id": "global"})
            if doc and isinstance(doc.get("players"), dict):
                data.update(doc["players"])
            print(f"MongoDB loaded: {len(data)} players")

        def mongo_save_data():
            data = ns["SAVE_DATA"]
            col.update_one(
                {"_id": "global"},
                {"$set": {"players": data}},
                upsert=True
            )

        ns["load_data"] = mongo_load_data
        ns["save_data"] = mongo_save_data
        print("MongoDB permanent storage enabled ✅")
    except Exception as e:
        print("MongoDB connection error:", e)
else:
    print("⚠️ MONGO_URI not set, using local JSON file")

IMAGE_MAP = {
    "گرگ غار": "wolf.jpg",
    "گابلین وحشی": "goblin.jpg",
    "عنکبوت سمی": "spider.jpg",
    "سرباز زامبی": "zombie.jpg",
    "کله‌خرگوش قاتل": "rabbit.jpg",
    "مورچه غول‌پیکر": "ant.jpg",
    "اسلایم اسیدی": "slime.jpg",
    "شبح معبد": "ghost.jpg",
    "نگهبان سنگی": "stone_guardian.jpg",
    "شوالیهٔ سرگردان": "knight.jpg",
    "هیولای باتلاق": "swamp_monster.jpg",
    "کاسپا (فرمانروای مورچه‌ها)": "kasaka.jpg",
    "باروک (پادشاه گابلین‌ها)": "baruka.jpg",
    "گول (غول سنگی)": "golem.jpg",
    "شاهزادهٔ یخی": "ice_prince.jpg",
    "نگهبان برج سرخ": "red_tower_guardian.jpg",
    "مجسمهٔ خدا": "statue_of_god.jpg",
    "شوالیهٔ سرخ ایگریس": "igris.jpg",
    "آنت کینگ": "ant_king.jpg",
    "برو (فرمانده مورچه‌ها)": "beru.jpg",
    "مجسمهٔ معماری": "architect.jpg",
    "کامیش (اژدهای نابودی)": "kamish.jpg",
    "پادشاه یخ": "frost_monarch.jpg",
    "برج دوقلو: نگهبان سایه": "raid_twin_tower.jpg",
    "پرتگاه معمار": "raid_architect_abyss.jpg",
    "نبرد فرمانروایان": "raid_monarch_war.jpg",
    "سایهٔ گرگ": "shadow_wolf.jpg",
    "سایهٔ گابلین": "shadow_goblin.jpg",
    "سایهٔ سرباز آهنین": "shadow_iron_soldier.jpg",
    "توسک (جادوگر سایه)": "tusk.jpg",
}

FILE_ID_CACHE = {}

if col is not None:
    try:
        doc = col.find_one({"_id": "image_cache"})
        if doc and isinstance(doc.get("ids"), dict):
            FILE_ID_CACHE.update(doc["ids"])
            print(f"Loaded {len(FILE_ID_CACHE)} cached images ✅")
    except Exception as e:
        print("Cache load error:", e)

def save_fid(key, fid):
    FILE_ID_CACHE[key] = fid
    if col is not None:
        try:
            col.update_one(
                {"_id": "image_cache"},
                {"$set": {f"ids.{key}": fid}},
                upsert=True
            )
        except Exception as e:
            print("Cache save error:", e)

def clear_fid(key):
    FILE_ID_CACHE.pop(key, None)
    if col is not None:
        try:
            col.update_one({"_id": "image_cache"}, {"$unset": {f"ids.{key}": ""}})
        except Exception:
            pass

def find_enemy_key_path(name):
    if not name:
        return None, None
    clean = name
    for ch in ["👑", "🗿", "⚔️", "🐜", "🏛️", "🐲", "❄️", "🗼", "💀", " ", "️", "✅"]:
        clean = clean.replace(ch, "")
    for k, v in IMAGE_MAP.items():
        if k in name or k.replace(" ", "") in clean:
            p = os.path.join("images", v)
            if os.path.exists(p):
                return k, p
            return k, None
    return None, None

def get_current_enemy(query):
    try:
        p = ns["get_player"](query.from_user.id)
        f = p.get("fight")
        if f and isinstance(f, dict) and f.get("name"):
            return f["name"]
        raids = ns.get("ACTIVE_RAIDS") or ns.get("GROUP_RAIDS") or {}
        raid = raids.get(query.message.chat_id) if isinstance(raids, dict) else None
        if raid and raid.get("active") and raid.get("boss_name"):
            return raid["boss_name"]
    except Exception as e:
        print("enemy lookup error:", e)
    return None

def open_photo(path):
    return open(path, "rb")

orig_edit_text = telegram.CallbackQuery.edit_message_text

async def patched_edit_text(self, text, *args, **kwargs):
    enemy_name = get_current_enemy(self)
    parse_mode = kwargs.get("parse_mode", "HTML")
    markup = kwargs.get("reply_markup")

    key, path = find_enemy_key_path(enemy_name) if enemy_name else (None, None)
    cached_fid = FILE_ID_CACHE.get(key) if key else None
    caption = text[:1020] if len(text) > 1024 else text

    if enemy_name and (cached_fid or path):
        if self.message.photo:
            old_cap = self.message.caption or ""
            clean_enemy = enemy_name
            for ch in ["👑", "🗿", "⚔️", "🐜", "🏛️", "🐲", "❄️", "🗼", "💀"]:
                clean_enemy = clean_enemy.replace(ch, "")
            if enemy_name in old_cap or clean_enemy.strip() in old_cap:
                try:
                    return await self.edit_message_caption(
                        caption=caption,
                        parse_mode=parse_mode,
                        reply_markup=markup
                    )
                except Exception as e:
                    print("edit_caption error:", e)

            media_src = cached_fid
            f_obj = None
            if not media_src and path:
                f_obj = open_photo(path)
                media_src = f_obj
            try:
                media = InputMediaPhoto(media=media_src, caption=caption, parse_mode=parse_mode)
                res = await self.edit_message_media(media=media, reply_markup=markup)
                if not cached_fid and key and res and getattr(res, "photo", None):
                    save_fid(key, res.photo[-1].file_id)
                return res
            except Exception as e:
                print("edit_media error:", e)
                if cached_fid and key:
                    clear_fid(key)
                if path:
                    try:
                        with open(path, "rb") as f2:
                            media = InputMediaPhoto(media=f2, caption=caption, parse_mode=parse_mode)
                            res = await self.edit_message_media(media=media, reply_markup=markup)
                            if res and getattr(res, "photo", None):
                                save_fid(key, res.photo[-1].file_id)
                            return res
                    except Exception as e2:
                        print("fallback edit_media error:", e2)
                try:
                    return await self.edit_message_caption(
                        caption=caption,
                        parse_mode=parse_mode,
                        reply_markup=markup
                    )
                except Exception:
                    pass
            finally:
                if f_obj:
                    try:
                        f_obj.close()
                    except Exception:
                        pass
        else:
            chat_id = self.message.chat_id
            try:
                await self.message.delete()
            except Exception:
                pass
            bot = self.get_bot()
            if cached_fid:
                try:
                    return await bot.send_photo(
                        chat_id=chat_id,
                        photo=cached_fid,
                        caption=caption,
                        parse_mode=parse_mode,
                        reply_markup=markup
                    )
                except Exception as e:
                    print("send cached photo error:", e)
                    clear_fid(key)
            if path:
                try:
                    with open(path, "rb") as f2:
                        sent = await bot.send_photo(
                            chat_id=chat_id,
                            photo=f2,
                            caption=caption,
                            parse_mode=parse_mode,
                            reply_markup=markup
                        )
                        if key and sent and getattr(sent, "photo", None):
                            save_fid(key, sent.photo[-1].file_id)
                        return sent
                except Exception as e:
                    print("send_photo error:", e)

    if self.message.photo and not (enemy_name and (cached_fid or path)):
        chat_id = self.message.chat_id
        try:
            await self.message.delete()
        except Exception:
            pass
        try:
            bot = self.get_bot()
            return await bot.send_message(
                chat_id=chat_id,
                text=text,
                parse_mode=parse_mode,
                reply_markup=markup
            )
        except Exception as e:
            print("send_text error:", e)

    return await orig_edit_text(self, text, *args, **kwargs)

telegram.CallbackQuery.edit_message_text = patched_edit_text

try:
    ns["main"]()
except Exception:
    traceback.print_exc()
