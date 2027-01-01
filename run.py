import os
import random
import threading
import traceback
from http.server import HTTPServer, BaseHTTPRequestHandler
from pymongo import MongoClient
import telegram
from telegram import InputMediaPhoto, InlineKeyboardButton, InlineKeyboardMarkup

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

# ================== سیستم عکس با کش file_id تلگرام ==================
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

# ================== سیستم دانجن‌های طبقه‌بندی‌شده (سختی بالا) ==================
GATE_TIERS = [
    {
        "tier": 1, "name": "گیت رتبه E", "emblem": "⚪", "req_lv": 1,
        "exp_bonus": 30, "gold_bonus": 40,
        "enemies": ["گرگ غار", "گابلین وحشی", "کله‌خرگوش قاتل", "اسلایم اسیدی"],
        "bosses": ["کاسپا (فرمانروای مورچه‌ها)", "باروک (پادشاه گابلین‌ها)"],
    },
    {
        "tier": 2, "name": "گیت رتبه D", "emblem": "🟢", "req_lv": 5,
        "exp_bonus": 60, "gold_bonus": 80,
        "enemies": ["عنکبوت سمی", "سرباز زامبی", "مورچه غول‌پیکر", "هیولای باتلاق"],
        "bosses": ["گول (غول سنگی)", "باروک (پادشاه گابلین‌ها)"],
    },
    {
        "tier": 3, "name": "گیت رتبه C", "emblem": "🟡", "req_lv": 10,
        "exp_bonus": 100, "gold_bonus": 130,
        "enemies": ["شبح معبد", "نگهبان سنگی", "مورچه غول‌پیکر", "هیولای باتلاق"],
        "bosses": ["شاهزادهٔ یخی", "نگهبان برج سرخ"],
    },
    {
        "tier": 4, "name": "گیت رتبه B", "emblem": "🟠", "req_lv": 20,
        "exp_bonus": 180, "gold_bonus": 240,
        "enemies": ["شوالیهٔ سرگردان", "نگهبان سنگی", "شبح معبد", "هیولای باتلاق"],
        "bosses": ["نگهبان برج سرخ", "شاهزادهٔ یخی"],
    },
    {
        "tier": 5, "name": "گیت رتبه A", "emblem": "🔴", "req_lv": 35,
        "exp_bonus": 320, "gold_bonus": 450,
        "enemies": ["شوالیهٔ سرگردان", "شبح معبد", "نگهبان سنگی"],
        "bosses": ["کاسپا (فرمانروای مورچه‌ها)", "گول (غول سنگی)"],
    },
    {
        "tier": 6, "name": "گیت رتبه S", "emblem": "🟣", "req_lv": 50,
        "exp_bonus": 550, "gold_bonus": 800,
        "enemies": ["شوالیهٔ سرگردان", "هیولای باتلاق"],
        "bosses": ["نگهبان برج سرخ", "شاهزادهٔ یخی"],
    },
    {
        "tier": 7, "name": "گیت سطح ملی", "emblem": "🌟", "req_lv": 70,
        "exp_bonus": 900, "gold_bonus": 1300,
        "enemies": ["شوالیهٔ سرگردان", "شبح معبد"],
        "bosses": ["کاسپا (فرمانروای مورچه‌ها)", "نگهبان برج سرخ"],
    },
    {
        "tier": 8, "name": "گیت پادشاهان", "emblem": "👑", "req_lv": 100,
        "exp_bonus": 1500, "gold_bonus": 2200,
        "enemies": ["شوالیهٔ سرگردان", "هیولای باتلاق"],
        "bosses": ["گول (غول سنگی)", "شاهزادهٔ یخی"],
    },
    {
        "tier": 9, "name": "گیت بی‌نهایت", "emblem": "🌌", "req_lv": 140,
        "exp_bonus": 2600, "gold_bonus": 3800,
        "enemies": ["شوالیهٔ سرگردان", "شبح معبد"],
        "bosses": ["نگهبان برج سرخ", "کاسپا (فرمانروای مورچه‌ها)"],
    },
]

def new_spawn_enemy(p, room):
    is_boss = (room == 4)
    tier_num = p.get("gate_tier", 1)
    tier = next((x for x in GATE_TIERS if x["tier"] == tier_num), GATE_TIERS[0])
    L = tier["req_lv"]

    if room == 1:
        p["tier_boss_reward_done"] = False

    if is_boss:
        name = "👑 " + random.choice(tier["bosses"])
        hp = int(220 + L * 260)
        atk = int(24 + L * 17)
        df = int(6 + L * 4.2)
    else:
        name = random.choice(tier["enemies"])
        hp = int((90 + L * 85) * (0.85 + room * 0.15))
        atk = int(15 + L * 10.5)
        df = int(4 + L * 3)

    return {
        "room": room,
        "is_boss": is_boss,
        "is_special": False,
        "name": name,
        "hp": hp,
        "max_hp": hp,
        "atk": atk,
        "def": df,
        "arise_used": False,
    }

orig_check_level_up = ns["check_level_up"]

def tiered_check_level_up(p):
    f = p.get("fight")
    extra_msg = ""
    if f and isinstance(f, dict) and f.get("room") == 4 and f.get("is_boss") and not f.get("is_special"):
        tier_num = p.get("gate_tier", 1)
        t = next((x for x in GATE_TIERS if x["tier"] == tier_num), GATE_TIERS[0])
        if not p.get("tier_boss_reward_done"):
            p["tier_boss_reward_done"] = True
            mult = 1 + (p["level"] // 15)
            bonus_exp = t["exp_bonus"] * mult
            bonus_gold = t["gold_bonus"] * mult
            p["exp"] += bonus_exp
            p["gold"] += bonus_gold
            extra_msg += f"\n👑 جایزهٔ پاکسازی {t['emblem']} {t['name']}: +{bonus_exp} EXP | +{bonus_gold}💰"
            if t["tier"] >= 2:
                wp = int((10 + p["level"] * 1.1 + t["tier"] * 15) * random.uniform(1.1, 1.5))
                ws = int((8 + p["level"] * 1.0 + t["tier"] * 15) * random.uniform(1.1, 1.5))
                rar = "افسانه‌ای" if t["tier"] >= 6 else ("حماسی" if t["tier"] >= 4 else "کمیاب")
                w_name = f"⚔️ سلاح {t['emblem']} {t['name']}"
                _, equipped = ns["give_weapon"](p, w_name, wp, ws, rar, "B")
                extra_msg += f"\n🎁 غنیمت تضمینی دروازه: {w_name} (⚔{wp} | 🗡{ws})" + (" ✅ تجهیز شد!" if equipped else "")
    base_msg = orig_check_level_up(p)
    if extra_msg:
        return (base_msg + "\n" if base_msg else "") + extra_msg.strip()
    return base_msg

def gate_menu_text(p):
    lines = [
        "🏰 <b>دروازه‌های دانجن (Gate Selection)</b>",
        "━━━━━━━━━━━━━━━━━━",
        f"👤 شکارچی: {p['name']} | لول: <b>{p['level']}</b>",
        "دروازه‌های بالاتر خیلی سخت‌ترن، ولی تجربه، طلا و سلاح بهتری می‌دن!",
        "━━━━━━━━━━━━━━━━━━"
    ]
    for t in GATE_TIERS:
        st = "✅ باز" if p["level"] >= t["req_lv"] else f"🔒 نیاز لول {t['req_lv']}"
        lines.append(f"{t['emblem']} <b>{t['name']}</b> — {st}")
    lines.append("\nیک دروازه را انتخاب کن:")
    return "\n".join(lines)

def gate_menu_kb(p):
    rows = []
    for t in GATE_TIERS:
        if p["level"] >= t["req_lv"]:
            rows.append([InlineKeyboardButton(f"{t['emblem']} {t['name']} (Lv {t['req_lv']}+)", callback_data=f"gate_tier:{t['tier']}")])
        else:
            rows.append([InlineKeyboardButton(f"🔒 {t['emblem']} {t['name']} (Lv {t['req_lv']})", callback_data=f"gate_locked:{t['tier']}")])
    rows.append([InlineKeyboardButton("🔙 بازگشت", callback_data="menu")])
    return InlineKeyboardMarkup(rows)

# ================== تقویت باس‌های خاص انفرادی ==================
def new_spawn_special_boss(p, boss):
    L = boss["req_lv"]
    over_lv = max(0, p["level"] - L)
    scale = 1.0 + over_lv * 0.05

    base_hp = 260 + L * 320
    base_atk = 28 + L * 20
    base_def = 8 + L * 5

    hp = int(base_hp * boss["mult_hp"] * scale)
    atk = int(base_atk * boss["mult_atk"] * scale)
    df = int(base_def * scale)

    return {
        "room": 4,
        "is_boss": True,
        "is_special": True,
        "special_id": boss["id"],
        "name": boss["name"],
        "hp": hp,
        "max_hp": hp,
        "atk": atk,
        "def": df,
        "arise_used": False,
        "reward_exp": int(boss["exp"] * 1.5),
        "reward_gold": int(boss["gold"] * 1.5),
        "shadow_atk": int(boss["shadow_atk"] * 1.4),
        "tier": boss["tier"],
    }

ns["spawn_special_boss"] = new_spawn_special_boss

# ================== تقویت باس‌های رید گروهی ==================
RAID_BUFFS = {
    "twin_tower": {
        "base_hp": 260000, "base_atk": 2900, "def": 650,
        "exp": 45000, "gold": 60000, "weapon_lv": 115
    },
    "architect_abyss": {
        "base_hp": 520000, "base_atk": 3400, "def": 850,
        "exp": 95000, "gold": 130000, "weapon_lv": 125
    },
    "monarch_war": {
        "base_hp": 1100000, "base_atk": 4500, "def": 1200,
        "exp": 220000, "gold": 300000, "weapon_lv": 150
    },
}

if isinstance(ns.get("GROUP_RAIDS"), list):
    for r in ns["GROUP_RAIDS"]:
        if r.get("id") in RAID_BUFFS:
            r.update(RAID_BUFFS[r["id"]])
    print("Group Raid bosses buffed ✅")

orig_callback_handler = ns["callback_handler"]

async def wrapped_callback(update, context):
    query = update.callback_query
    data = query.data

    if data.startswith("gate_locked:"):
        t_num = int(data.split(":")[1])
        t = next((x for x in GATE_TIERS if x["tier"] == t_num), GATE_TIERS[0])
        await query.answer(f"🔒 برای ورود به {t['name']} به لول {t['req_lv']} نیاز داری!", show_alert=True)
        return

    if data == "enter_gate":
        p = ns["get_player"](query.from_user.id, query.from_user.first_name or "شکارچی")
        if p.get("fight"):
            await query.answer("⚠️ اول نبرد فعلی را تموم کن یا فرار کن!", show_alert=True)
            return
        await query.answer()
        await query.edit_message_text(
            gate_menu_text(p),
            parse_mode="HTML",
            reply_markup=gate_menu_kb(p)
        )
        return

    if data.startswith("gate_tier:"):
        p = ns["get_player"](query.from_user.id, query.from_user.first_name or "شکارچی")
        if p.get("fight"):
            await query.answer("⚠️ اول نبرد فعلی را تموم کن یا فرار کن!", show_alert=True)
            return
        t_num = int(data.split(":")[1])
        t = next((x for x in GATE_TIERS if x["tier"] == t_num), None)
        if not t:
            await query.answer()
            return
        if p["level"] < t["req_lv"]:
            await query.answer(f"🔒 نیاز به لول {t['req_lv']}!", show_alert=True)
            return
        await query.answer()
        if p["hp"] < 20:
            p["hp"] = ns["total_max_hp"](p) // 2
        p["gate_tier"] = t_num
        p["fight"] = new_spawn_enemy(p, 1)
        ns["save_data"]()
        await query.edit_message_text(
            f"🌀 وارد {t['emblem']} {t['name']} شدی!\n\n" + ns["fight_text"](p),
            parse_mode="HTML",
            reply_markup=ns["fight_kb"](p)
        )
        return

    return await orig_callback_handler(update, context)

ns["spawn_enemy"] = new_spawn_enemy
ns["check_level_up"] = tiered_check_level_up
ns["callback_handler"] = wrapped_callback

try:
    ns["main"]()
except Exception:
    traceback.print_exc()
