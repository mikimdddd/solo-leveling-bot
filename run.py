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

# ================== سیستم کامل فروشگاه، مهارت‌ها، تجهیزات و توضیحات ==================
SKILL_BASE_INFO = {
    "f_skill":  {"name": "🗡️ مهارت سایه", "req_lv": 1, "mp": (12, 0.9), "buy": 0, "up_cost": 500, "max_lv": 6, "start_lv": 1},
    "f_shield": {"name": "🛡️ سپر سایه", "req_lv": 10, "mp": (15, 1.0), "buy": 1500, "up_cost": 1000, "max_lv": 6, "start_lv": 0},
    "f_heal":   {"name": "🌿 هیل گروهی", "req_lv": 15, "mp": (60, 2.5), "buy": 2500, "up_cost": 0, "max_lv": 1, "start_lv": 0},
    "f_bind":   {"name": "❄️ زنجیر سایه", "req_lv": 25, "mp": (30, 1.8), "buy": 4000, "up_cost": 1500, "max_lv": 6, "start_lv": 0},
    "f_domain": {"name": "🌌 قلمرو پادشاه", "req_lv": 40, "mp": (45, 2.4), "buy": 8000, "up_cost": 2500, "max_lv": 6, "start_lv": 0},
    "f_arise":  {"name": "👑 رستاخیز (Arise)", "req_lv": 50, "mp": (30, 1.6), "buy": 0, "up_cost": 0, "max_lv": 0, "start_lv": 0},
}

def s_lvl(p, sid):
    if sid in ("f_rush", "f_leech"):
        return 0
    if not isinstance(p.get("skill_lvls"), dict):
        p["skill_lvls"] = {}
    sl = p["skill_lvls"]
    sl.pop("f_rush", None)
    sl.pop("f_leech", None)
    info = SKILL_BASE_INFO.get(sid)
    if not info:
        return 0
    if sid not in sl:
        sl[sid] = info["start_lv"]
    return int(sl[sid])

def set_s_lvl(p, sid, val):
    if not isinstance(p.get("skill_lvls"), dict):
        p["skill_lvls"] = {}
    p["skill_lvls"][sid] = val
    p["skill_lvls"].pop("f_rush", None)
    p["skill_lvls"].pop("f_leech", None)

def s_cost(sid, lvl):
    b, m = SKILL_BASE_INFO[sid]["mp"]
    return int(b + lvl * m)

def get_eq_skill(p):
    eq = p.get("equipped_skill")
    if eq in ("f_rush", "f_leech") or eq not in SKILL_BASE_INFO:
        eq = "f_skill"
        p["equipped_skill"] = eq
    if eq == "f_arise":
        if p.get("level", 1) < 50:
            eq = "f_skill"
            p["equipped_skill"] = eq
    else:
        if s_lvl(p, eq) < 1:
            eq = "f_skill"
            p["equipped_skill"] = eq
    return eq

def skill_effect_desc(sid, sl):
    if sid == "f_skill":
        mult = 1.0 + max(0, sl - 1) * 0.18
        txt = f"ضربهٔ سنگین بر اساس حملهٔ مهارتی ({mult:.2f}x)"
        if sl < 6:
            txt += f" | لول بعد: {1.0 + sl * 0.18:.2f}x"
        return txt
    if sid == "f_shield":
        red = 30 + max(0, sl - 1) * 10
        ref = 20 + max(0, sl - 1) * 5
        txt = f"تضعیف {red}% حملهٔ بعدی دشمن + بازتاب {ref}% آسیب (بدون هیل)"
        if sl < 6:
            txt += f" | لول بعد: {red + 10}% / {ref + 5}%"
        return txt
    if sid == "f_heal":
        return "درمان ۲۰٪ جان خودت و اعضای زندهٔ رید (مرده‌ها را زنده نمی‌کند، بدون لول‌آپ)"
    if sid == "f_bind":
        mult = 1.0 + max(0, sl - 1) * 0.25
        ch = 25 + max(0, sl - 1) * 10
        txt = f"دمیج {mult:.2f}x مهارت + {ch}% شانس فلج کردن دشمن"
        if sl < 6:
            txt += f" | لول بعد: {mult + 0.25:.2f}x و {ch + 10}%"
        return txt
    if sid == "f_domain":
        mult = 1.0 + max(0, sl - 1) * 0.25
        txt = f"ضربهٔ نهایی {mult:.2f}x مهارت + بونوس سایه‌ها (بدون تضعیف حملهٔ دشمن و بدون هیل)"
        if sl < 6:
            txt += f" | لول بعد: {mult + 0.25:.2f}x"
        return txt
    if sid == "f_arise":
        return "احضار ۵ سایهٔ جوخه برای ضربهٔ سنگین + بازیابی ۱۸٪ جان (از لول ۵۰، بدون نیاز به لول‌آپ)"
    return ""

# ---------- منوی اصلی ----------
orig_main_menu_kb_final = ns["main_menu_kb"]

def main_menu_kb_final(p):
    kb = orig_main_menu_kb_final(p)
    rows = list(kb.inline_keyboard)
    new_row = [InlineKeyboardButton("🎒 تجهیزات و مهارت فعال", callback_data="loadout")]
    if rows:
        rows.insert(-1, new_row)
    else:
        rows.append(new_row)
    return InlineKeyboardMarkup(rows)

ns["main_menu_kb"] = main_menu_kb_final

# ---------- فروشگاه ۳ قسمتی ----------
def shop_home_text(p):
    return (
        f"🛒 <b>فروشگاه شکارچی</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"💰 طلا: <b>{p['gold']}</b> | 🧪 HP: {p['hp_potions']} | 💧 MP: {p['mp_potions']}\n\n"
        f"یک بخش را انتخاب کن:"
    )

def shop_home_kb(p):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🗡️ سلاح‌ها و آرتیفکت‌ها", callback_data="shop_cat:weapons")],
        [
            InlineKeyboardButton("🧪 معجون‌ها", callback_data="shop_cat:potions"),
            InlineKeyboardButton("📜 مهارت‌ها", callback_data="shop_cat:skills"),
        ],
        [InlineKeyboardButton("🔙 بازگشت به منو", callback_data="menu")],
    ])

def shop_weapons_text(p):
    return (
        f"🗡️ <b>فروشگاه سلاح‌ها و آرتیفکت‌ها</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"💰 طلا: <b>{p['gold']}</b>\n"
        f"سلاح‌های افسانه‌ای قدرت بسیار بالایی دارند:"
    )

def shop_weapons_kb(p):
    owned_art = {a["id"] for a in p.get("artifacts", [])}
    owned_wpn = {w["id"] for w in p.get("weapons", []) if w.get("id")}
    rows = []
    for w in ns["SPECIAL_WEAPONS"]:
        if w["id"] in owned_wpn:
            rows.append([InlineKeyboardButton(f"✅ {w['name']} (دارید)", callback_data="noop")])
        else:
            lock = "" if p["level"] >= w["req_lv"] else f" 🔒Lv{w['req_lv']}"
            rows.append([InlineKeyboardButton(f"{w['name']} - {w['price']}💰{lock}", callback_data=f"buy_wpn:{w['id']}")])
    for art in ns["ARTIFACTS"]:
        if art["id"] in owned_art:
            rows.append([InlineKeyboardButton(f"✅ {art['name']} (دارید)", callback_data="noop")])
        else:
            lock = "" if p["level"] >= art["req_lv"] else f" 🔒Lv{art['req_lv']}"
            rows.append([InlineKeyboardButton(f"{art['name']} - {art['price']}💰{lock}", callback_data=f"buy_art:{art['id']}")])
    rows.append([InlineKeyboardButton("🔙 بازگشت به فروشگاه", callback_data="shop")])
    return InlineKeyboardMarkup(rows)

def shop_potions_text(p):
    return (
        f"🧪 <b>فروشگاه معجون‌ها</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"💰 طلا: <b>{p['gold']}</b>\n"
        f"🧪 معجون جان: {p['hp_potions']} | 💧 معجون مانا: {p['mp_potions']}"
    )

def shop_potions_kb(p):
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🧪 معجون جان (۸۰💰)", callback_data="buy_hp_pot"),
            InlineKeyboardButton("💧 معجون مانا (۷۰💰)", callback_data="buy_mp_pot"),
        ],
        [InlineKeyboardButton("🔙 بازگشت به فروشگاه", callback_data="shop")],
    ])

def shop_skills_text(p):
    lines = [
        "📜 <b>فروشگاه مهارت‌ها (خرید و لول‌آپ)</b>",
        "━━━━━━━━━━━━━━━━━━",
        f"💰 طلا: <b>{p['gold']}</b> | 👤 لول: <b>{p['level']}</b>",
        "روی ℹ️ هر مهارت بزن تا جزئیات کاملش را ببینی:",
        "━━━━━━━━━━━━━━━━━━",
    ]
    for sid in ("f_skill", "f_shield", "f_heal", "f_bind", "f_domain"):
        info = SKILL_BASE_INFO[sid]
        lv = s_lvl(p, sid)
        if p["level"] < info["req_lv"]:
            lines.append(
                f"🔒 <b>{info['name']}</b> — نیاز لول {info['req_lv']}\n"
                f"   ℹ️ {skill_effect_desc(sid, 1)}"
            )
        elif lv == 0:
            lines.append(
                f"🛒 <b>{info['name']}</b> — قیمت خرید: <b>{info['buy']}💰</b> (لول ۰)\n"
                f"   ℹ️ {skill_effect_desc(sid, 1)}"
            )
        else:
            max_s = f"Lv.{lv}/{info['max_lv']}" if info["max_lv"] > 1 else f"Lv.{lv} (حداکثر)"
            lines.append(
                f"✅ <b>{info['name']}</b> — <b>{max_s}</b> | {s_cost(sid, p['level'])} MP\n"
                f"   ℹ️ {skill_effect_desc(sid, lv)}"
            )
    return "\n".join(lines)

def shop_skills_kb(p):
    rows = []
    for sid in ("f_skill", "f_shield", "f_heal", "f_bind", "f_domain"):
        info = SKILL_BASE_INFO[sid]
        lv = s_lvl(p, sid)
        if p["level"] < info["req_lv"]:
            rows.append([InlineKeyboardButton(f"ℹ️ {info['name']} (نیاز لول {info['req_lv']})", callback_data=f"skill_info:{sid}")])
        elif lv == 0:
            rows.append([
                InlineKeyboardButton(f"ℹ️ {info['name']}", callback_data=f"skill_info:{sid}"),
                InlineKeyboardButton(f"🛒 خرید ({info['buy']}💰)", callback_data=f"buy_skill:{sid}"),
            ])
        else:
            if info["max_lv"] > 1 and lv < info["max_lv"]:
                cost_g = info["up_cost"] * lv
                rows.append([
                    InlineKeyboardButton(f"ℹ️ {info['name']} Lv.{lv}", callback_data=f"skill_info:{sid}"),
                    InlineKeyboardButton(f"⬆️ ارتقا ({cost_g}💰)", callback_data=f"up_skill:{sid}"),
                ])
            else:
                rows.append([
                    InlineKeyboardButton(f"ℹ️ {info['name']} (حداکثر Lv.{lv})", callback_data=f"skill_info:{sid}"),
                ])
    rows.append([InlineKeyboardButton("🔙 بازگشت به فروشگاه", callback_data="shop")])
    return InlineKeyboardMarkup(rows)

def skill_info_text(p, sid):
    info = SKILL_BASE_INFO[sid]
    lv = s_lvl(p, sid)
    cost = s_cost(sid, p["level"])
    lines = [
        f"ℹ️ <b>جزئیات مهارت: {info['name']}</b>",
        "━━━━━━━━━━━━━━━━━━",
        f"🔒 نیاز لول: <b>{info['req_lv']}</b> | 👤 لول شما: <b>{p['level']}</b>",
        f"💧 هزینهٔ مانا (در لول شما): <b>{cost} MP</b>",
        "━━━━━━━━━━━━━━━━━━",
    ]
    if sid == "f_skill":
        lines.append("🗡️ از ابتدای بازی در اختیار داری (شروع از Lv.1).")
        lines.append("📈 تا ۵ بار قابل ارتقا است (Lv.1 تا Lv.6).")
    elif sid == "f_shield":
        lines.append("🛒 قیمت خرید: <b>۱,۵۰۰ طلا</b> (شروع از لول ۰)")
        lines.append("🛡️ حملهٔ بعدی دشمن را تضعیف کرده و بخشی را بازتاب می‌دهد (بدون بازیابی جان).")
    elif sid == "f_heal":
        lines.append("🛒 قیمت خرید: <b>۲,۵۰۰ طلا</b> (شروع از لول ۰)")
        lines.append("🌿 درمان ۲۰٪ جان خودت و اعضای زندهٔ رید. مرده‌ها را زنده نمی‌کند و لول‌آپ ندارد.")
    elif sid == "f_bind":
        lines.append("🛒 قیمت خرید: <b>۴,۰۰۰ طلا</b> (شروع از لول ۰)")
        lines.append("❄️ آسیب سنگین + شانس فلج کردن دشمن برای یک نوبت.")
    elif sid == "f_domain":
        lines.append("🛒 قیمت خرید: <b>۸,۰۰۰ طلا</b> (شروع از لول ۰)")
        lines.append("🌌 ضربهٔ نهایی عظیم با کمک سایه‌ها (بدون تضعیف حملهٔ دشمن و بدون بازیابی جان).")
    lines.append("━━━━━━━━━━━━━━━━━━")
    if lv == 0 and sid != "f_skill":
        lines.append("وضعیت فعلی: <b>خریداری نشده (Lv.0)</b>")
        lines.append(f"اثر در لول ۱: {skill_effect_desc(sid, 1)}")
    else:
        lines.append(f"وضعیت فعلی: <b>Lv.{lv}</b>")
        lines.append(f"اثر فعلی: {skill_effect_desc(sid, lv)}")
    return "\n".join(lines)

ns["shop_text"] = shop_home_text
ns["shop_kb"] = shop_home_kb

# ---------- منوی تجهیزات و مهارت فعال ----------
def loadout_text(p):
    eq = get_eq_skill(p)
    info = SKILL_BASE_INFO[eq]
    cost = s_cost(eq, p["level"])
    w = ns["equipped_weapon_obj"](p)
    w_txt = f"{w['name']} (⚔{w.get('p_atk', 0)} | 🗡{w.get('s_atk', 0)})" if w else "بدون سلاح (دست خالی)"
    lv = s_lvl(p, eq)
    lv_txt = f"Lv.{lv}" if eq != "f_arise" else "Lv.Max"
    return (
        f"🎒 <b>تجهیزات و انتخاب مهارت فعال</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"👤 {p['name']} | لول: <b>{p['level']}</b>\n"
        f"🗡️ سلاح فعلی: <b>{w_txt}</b>\n"
        f"📜 مهارت فعال: <b>{info['name']}</b> ({lv_txt}) — {cost} MP\n"
        f"ℹ️ {skill_effect_desc(eq, max(1, lv))}\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"⚠️ در هر نبرد فقط از همین یک مهارت فعال استفاده می‌شود."
    )

def loadout_kb(p):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🗡️ انتخاب و تجهیز سلاح", callback_data="loadout_weapons")],
        [InlineKeyboardButton("📜 انتخاب مهارت فعال", callback_data="loadout_skills")],
        [InlineKeyboardButton("🔙 بازگشت", callback_data="menu")],
    ])

def loadout_weapons_text(p):
    w = ns["equipped_weapon_obj"](p)
    cur = w["name"] if w else "بدون سلاح"
    return (
        f"🗡️ <b>سلاح‌های شما</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"سلاح فعلی: <b>{cur}</b>\n"
        f"روی هر سلاح بزن تا آن را تجهیز کنی:"
    )

def loadout_weapons_kb(p):
    weapons = list(p.get("weapons", []))
    weapons.sort(key=lambda x: (x.get("p_atk", 0) + x.get("s_atk", 0)), reverse=True)
    eq = p.get("equipped_weapon")
    rows = []
    for w in weapons[:20]:
        key = w.get("uid") or w.get("id")
        if not key:
            continue
        mark = "✅" if (eq == key or eq == w.get("id")) else "⚔️"
        label = f"{mark} {w.get('name', 'سلاح')} (⚔{w.get('p_atk', 0)} | 🗡{w.get('s_atk', 0)})"
        rows.append([InlineKeyboardButton(label[:60], callback_data=f"equip_wpn:{key}")])
    rows.append([InlineKeyboardButton("🚫 بدون سلاح (مشت)", callback_data="equip_wpn:none")])
    rows.append([InlineKeyboardButton("🔙 بازگشت", callback_data="loadout")])
    return InlineKeyboardMarkup(rows)

def loadout_skills_text(p):
    return (
        f"📜 <b>انتخاب مهارت فعال</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"👤 لول شما: <b>{p['level']}</b>\n"
        f"فقط مهارت‌های خریداری‌شده/باز شده قابل انتخاب هستند (یک مهارت در هر نبرد):\n"
        f"━━━━━━━━━━━━━━━━━━"
    )

def loadout_skills_kb(p):
    eq = get_eq_skill(p)
    rows = []
    for sid in ("f_skill", "f_shield", "f_heal", "f_bind", "f_domain"):
        info = SKILL_BASE_INFO[sid]
        lv = s_lvl(p, sid)
        if lv >= 1 and p["level"] >= info["req_lv"]:
            cost = s_cost(sid, p["level"])
            mark = "✅" if eq == sid else "⚔️"
            lv_txt = f"Lv.{lv}" if info["max_lv"] > 1 else "Lv.1"
            rows.append([InlineKeyboardButton(f"{mark} {info['name']} {lv_txt} ({cost}MP)", callback_data=f"equip_skill:{sid}")])
    if p["level"] >= 50:
        cost = s_cost("f_arise", p["level"])
        mark = "✅" if eq == "f_arise" else "⚔️"
        rows.append([InlineKeyboardButton(f"{mark} 👑 رستاخیز (Arise) ({cost}MP)", callback_data="equip_skill:f_arise")])
    rows.append([InlineKeyboardButton("🔙 بازگشت", callback_data="loadout")])
    return InlineKeyboardMarkup(rows)

# ---------- کیبورد مبارزه با یک مهارت فعال ----------
def fight_kb_final(p):
    eq = get_eq_skill(p)
    info = SKILL_BASE_INFO[eq]
    cost = s_cost(eq, p["level"])
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("⚔️ حمله عادی", callback_data="f_atk"),
            InlineKeyboardButton(f"{info['name']} ({cost}MP)", callback_data=eq),
        ],
        [
            InlineKeyboardButton("🧪 معجون جان", callback_data="f_hp_pot"),
            InlineKeyboardButton("💧 معجون مانا", callback_data="f_mp_pot"),
        ],
        [InlineKeyboardButton("🏃 فرار", callback_data="f_flee")],
    ])

def raid_fight_kb_final(chat_id):
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("⚔️ حمله فیزیکی", callback_data=f"gratk:{chat_id}"),
            InlineKeyboardButton("🗡️ مهارت فعال من", callback_data=f"grskl:{chat_id}"),
        ],
        [
            InlineKeyboardButton("🧪 معجون جان", callback_data=f"grhp:{chat_id}"),
            InlineKeyboardButton("💧 معجون مانا", callback_data=f"grmp:{chat_id}"),
        ],
    ])

ns["fight_kb"] = fight_kb_final
ns["raid_fight_kb"] = raid_fight_kb_final

prev_cb_final = ns["callback_handler"]

async def final_callback_handler(update, context):
    query = update.callback_query
    data = query.data
    u = query.from_user
    p = ns["get_player"](u.id, u.first_name or "شکارچی")

    if data in ("f_rush", "grheal", "f_leech"):
        await query.answer("این مهارت حذف شده است!", show_alert=True)
        return

    if data == "shop":
        await query.answer()
        await query.edit_message_text(shop_home_text(p), parse_mode="HTML", reply_markup=shop_home_kb(p))
        return

    if data == "shop_cat:weapons":
        await query.answer()
        await query.edit_message_text(shop_weapons_text(p), parse_mode="HTML", reply_markup=shop_weapons_kb(p))
        return

    if data == "shop_cat:potions":
        await query.answer()
        await query.edit_message_text(shop_potions_text(p), parse_mode="HTML", reply_markup=shop_potions_kb(p))
        return

    if data == "shop_cat:skills":
        await query.answer()
        await query.edit_message_text(shop_skills_text(p), parse_mode="HTML", reply_markup=shop_skills_kb(p))
        return

    if data.startswith("skill_info:"):
        sid = data.split(":", 1)[1]
        if sid not in SKILL_BASE_INFO:
            await query.answer()
            return
        await query.answer()
        kb_rows = [[InlineKeyboardButton("🔙 بازگشت به مهارت‌ها", callback_data="shop_cat:skills")]]
        lv = s_lvl(p, sid)
        info = SKILL_BASE_INFO[sid]
        if p["level"] >= info["req_lv"]:
            if lv == 0 and sid != "f_skill":
                kb_rows.insert(0, [InlineKeyboardButton(f"🛒 خرید ({info['buy']}💰)", callback_data=f"buy_skill:{sid}")])
            elif info["max_lv"] > 1 and lv < info["max_lv"]:
                cost_g = info["up_cost"] * lv
                kb_rows.insert(0, [InlineKeyboardButton(f"⬆️ ارتقا به Lv.{lv+1} ({cost_g}💰)", callback_data=f"up_skill:{sid}")])
        await query.edit_message_text(
            skill_info_text(p, sid),
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(kb_rows)
        )
        return

    if data == "loadout":
        await query.answer()
        await query.edit_message_text(loadout_text(p), parse_mode="HTML", reply_markup=loadout_kb(p))
        return

    if data == "loadout_weapons":
        await query.answer()
        await query.edit_message_text(loadout_weapons_text(p), parse_mode="HTML", reply_markup=loadout_weapons_kb(p))
        return

    if data == "loadout_skills":
        await query.answer()
        await query.edit_message_text(loadout_skills_text(p), parse_mode="HTML", reply_markup=loadout_skills_kb(p))
        return

    if data.startswith("equip_wpn:"):
        key = data.split(":", 1)[1]
        if key == "none":
            p["equipped_weapon"] = None
            ns["save_data"]()
            await query.answer("🚫 سلاح برداشته شد (مشت)!")
        else:
            found = None
            for w in p.get("weapons", []):
                if w.get("uid") == key or w.get("id") == key:
                    found = w
                    break
            if not found:
                await query.answer("این سلاح را نداری!", show_alert=True)
                return
            p["equipped_weapon"] = found.get("uid") or found.get("id")
            ns["save_data"]()
            await query.answer(f"✅ سلاح تجهیز شد: {found.get('name', 'سلاح')}")
        await query.edit_message_text(loadout_weapons_text(p), parse_mode="HTML", reply_markup=loadout_weapons_kb(p))
        return

    if data.startswith("equip_skill:"):
        sid = data.split(":", 1)[1]
        if sid not in SKILL_BASE_INFO:
            await query.answer("مهارت نامعتبر!", show_alert=True)
            return
        info = SKILL_BASE_INFO[sid]
        if sid == "f_arise":
            if p["level"] < 50:
                await query.answer("🔒 رستاخیز از لول ۵۰ فعال می‌شود!", show_alert=True)
                return
        else:
            if s_lvl(p, sid) < 1:
                await query.answer("🛒 اول این مهارت را از فروشگاه بخر!", show_alert=True)
                return
            if p["level"] < info["req_lv"]:
                await query.answer(f"🔒 نیاز لول {info['req_lv']}!", show_alert=True)
                return
        p["equipped_skill"] = sid
        ns["save_data"]()
        await query.answer(f"✅ مهارت فعال: {info['name']}")
        await query.edit_message_text(loadout_skills_text(p), parse_mode="HTML", reply_markup=loadout_skills_kb(p))
        return

    if data.startswith("buy_skill:"):
        sid = data.split(":", 1)[1]
        info = SKILL_BASE_INFO.get(sid)
        if not info or sid in ("f_skill", "f_arise"):
            await query.answer("این مهارت قابل خرید نیست!", show_alert=True)
            return
        if p["level"] < info["req_lv"]:
            await query.answer(f"🔒 نیاز لول {info['req_lv']}!", show_alert=True)
            return  
        await query.answer("این مهارت را از قبل داری!", show_alert=True)
        return
    if p["gold"] < info["buy"]:
        await query.answer(f"💰 نیاز به {info['buy']} طلا!", show_alert=True)
        return
    p["gold"] -= info["buy"]
    set_s_lvl(p, sid, 1)
    ns["save_data"]()
    await query.answer(f"✅ {info['name']} خریداری شد (Lv.1)!")
    await query.edit_message_text(shop_skills_text(p), parse_mode="HTML", reply_markup=shop_skills_kb(p))
    return

if data.startswith("up_skill:"):
    sid = data.split(":", 1)[1]
    info = SKILL_BASE_INFO.get(sid)
    if not info or sid in ("f_heal", "f_arise") or info["max_lv"] <= 1:
        await query.answer("این مهارت لول‌آپ ندارد!", show_alert=True)
        return
    lv = s_lvl(p, sid)
    if lv < 1:
        await query.answer("اول این مهارت را بخر!", show_alert=True)
        return
    if lv >= info["max_lv"]:
        await query.answer("به حداکثر لول رسیده!", show_alert=True)
        return
    cost_g = info["up_cost"] * lv
    if p["gold"] < cost_g:
        await query.answer(f"💰 نیاز به {cost_g} طلا!", show_alert=True)
        return
    p["gold"] -= cost_g
    set_s_lvl(p, sid, lv + 1)
    ns["save_data"]()
    await query.answer(f"✅ {info['name']} به لول {lv+1} ارتقا یافت!")
    await query.edit_message_text(shop_skills_text(p), parse_mode="HTML", reply_markup=shop_skills_kb(p))
    return
# ---------- اجرای مهارت فعال در نبرد انفرادی ----------
if data in ("f_skill", "f_shield", "f_heal", "f_bind", "f_domain", "f_arise"):
    eq = get_eq_skill(p)
    if data != eq:
        eq_name = SKILL_BASE_INFO[eq]["name"]
        await query.answer(f"⚠️ مهارت فعال تو «{eq_name}» است! برای تغییر به منوی تجهیزات برو.", show_alert=True)
        return
    await query.answer()
    f = p.get("fight")
    if not f:
        await query.edit_message_text("نبردی در جریان نیست.", reply_markup=ns["main_menu_kb"](p))
        return
    info = SKILL_BASE_INFO[data]
    lvl = p["level"]
    if lvl < info["req_lv"]:
        await query.answer(f"🔒 نیاز لول {info['req_lv']}!", show_alert=True)
        return
    if data == "f_arise":
        if f.get("arise_used") or not p.get("arise_squad"):
            await query.answer("رستاخیز قابل استفاده نیست!", show_alert=True)
            return
    else:
        sl = s_lvl(p, data)
        if sl < 1:
            await query.answer("ابتدا این مهارت را بخر!", show_alert=True)
            return
    cost = s_cost(data, lvl)
    if p["mp"] < cost:
        await query.answer(f"💧 مانا کافی نداری! نیاز: {cost} MP", show_alert=True)
        return
    p["mp"] -= cost
    logs = []

    if data == "f_skill":
        sl = s_lvl(p, data)
        mult = 1 + (sl - 1) * 0.18
        dmg = int((ns["total_skill_atk"](p) * 1.85 + random.randint(5, 12)) * mult)
        f["hp"] -= dmg
        logs.append(f"🗡️ مهارت سایه Lv.{sl} ({cost} MP): {dmg} آسیب سنگین!")
    elif data == "f_shield":
        sl = s_lvl(p, data)
        red = 0.30 + (sl - 1) * 0.10
        ref = 0.20 + (sl - 1) * 0.05
        f["shield"] = {"reduce": red, "reflect": ref}
        logs.append(f"🛡️ سپر سایه Lv.{sl} ({cost} MP): تضعیف {int(red*100)}% حمله بعدی + بازتاب {int(ref*100)}%")
    elif data == "f_heal":
        heal = int(ns["total_max_hp"](p) * 0.20)
        p["hp"] = min(ns["total_max_hp"](p), p["hp"] + heal)
        logs.append(f"🌿 هیل گروهی ({cost} MP): +{heal} جان (۲۰٪)")
    elif data == "f_bind":
        sl = s_lvl(p, data)
        mult = 1 + (sl - 1) * 0.25
        dmg = int((ns["total_skill_atk"](p) * 2.15 + random.randint(10, 25)) * mult)
        f["hp"] -= dmg
        chance = 0.25 + (sl - 1) * 0.10
        if f["hp"] > 0 and random.random() < chance:
            f["stunned"] = True
            logs.append(f"❄️ زنجیر سایه Lv.{sl} ({cost} MP): {dmg} آسیب | دشمن فلج شد! (شانس {int(chance*100)}%)")
        else:
            logs.append(f"❄️ زنجیر سایه Lv.{sl} ({cost} MP): {dmg} آسیب")
    elif data == "f_domain":
        sl = s_lvl(p, data)
        mult = 1 + (sl - 1) * 0.25
        sh_b = ns["shadow_bonus"](p)
        dmg = int((ns["total_skill_atk"](p) * 3.0 + sh_b * 1.8 + random.randint(15, 35)) * mult)
        f["hp"] -= dmg
        logs.append(f"🌌 قلمرو پادشاه Lv.{sl} ({cost} MP): {dmg} آسیب!")
    elif data == "f_arise":
        f["arise_used"] = True
        sum_atk = sum(s["atk"] for s in p["arise_squad"])
        dmg = int((sum_atk * 2.2) + ns["total_skill_atk"](p) * 1.25)
        f["hp"] -= dmg
        heal = int(ns["total_max_hp"](p) * 0.18)
        p["hp"] = min(ns["total_max_hp"](p), p["hp"] + heal)
        names = "، ".join(s["name"] for s in p["arise_squad"])
        logs.append(f"👑🌑 <b>Arise!</b> ({names}) ({cost} MP)\n⚔️ آسیب: {dmg} | ❤️ +{heal} جان")

    if f["hp"] > 0:
        if f.get("stunned"):
            f["stunned"] = False
            logs.append(f"❄️ {f['name']} فلج است و حمله نمی‌کند!")
        else:
            raw_edmg = max(2, f["atk"] - int(ns["total_def"](p) * 0.55) + random.randint(-1, 3))
            if f.get("shield"):
                sh = f.pop("shield")
                edmg = max(1, int(raw_edmg * (1 - sh["reduce"])))
                reflect = int(raw_edmg * sh["reflect"])
                f["hp"] -= reflect
                logs.append(f"🛡️ سپر سایه: {edmg} آسیب جذب شد | {reflect} بازتاب!")
            else:
                edmg = raw_edmg
                logs.append(f"💥 {f['name']} زد: {edmg} آسیب.")
            p["hp"] -= edmg
if p["hp"] <= 0:
    lost = int(p["gold"] * 0.12)
    p["gold"] -= lost
    p["hp"] = max(25, ns["total_max_hp"](p) // 2)
    p["fight"] = None
    ns["save_data"]()
    await query.edit_message_text(
        "\n".join(logs) + f"\n\n💀 شکست خوردی! -{lost} طلا.",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 منوی اصلی", callback_data="menu")]])
    )
    return

if f["hp"] <= 0:
    p["kills"] += 1
    if f.get("is_special"):
        exp_g = int((f["reward_exp"] + p["level"] * 15) * ns["premium_mult"](p))
        gold_g = int((f["reward_gold"] + p["level"] * 10) * ns["premium_mult"](p))
        p["special_kills"] += 1
        boss_shadow = {"name": f"سایهٔ {f['name']}", "atk": f.get("shadow_atk", 30), "tier": f.get("tier", "A")}
        p["defeated"].append(boss_shadow)
        p["defeated"] = p["defeated"][-30:]
        p["exp"] += exp_g
        p["gold"] += gold_g
        logs.append(f"👑 باس نابود شد! +{exp_g} EXP | +{gold_g}💰")
        logs.append(f"🌑 روح اضافه شد (⚔{boss_shadow['atk']})")
    else:
        exp_g = int(((75 if f["is_boss"] else 30) + p["level"] * (15 if f["is_boss"] else 6)) * ns["premium_mult"](p))
        gold_g = int(((160 if f["is_boss"] else 50) + p["level"] * (16 if f["is_boss"] else 5)) * ns["premium_mult"](p))
        p["exp"] += exp_g
        p["gold"] += gold_g
        logs.append(f"🏆 {f['name']} شکست خورد! +{exp_g} EXP | +{gold_g}💰")
        e_shadow = {"name": f"سایهٔ {f['name']}", "atk": max(3, int((6 if f["is_boss"] else 3) + p["level"] * 0.5)), "tier": "B" if f["is_boss"] else "D"}
        p["defeated"].append(e_shadow)
        p["defeated"] = p["defeated"][-30:]
        if random.random() < (0.65 if f["is_boss"] else 0.22):
            idx_max = min(len(ns["SHADOW_POOL"]) - 1, max(1, p["level"] // 10 + (2 if f["is_boss"] else 0)))
            s = random.choice(ns["SHADOW_POOL"][:idx_max + 1])
            p["shadows"].append(s)
            logs.append(f"👥✨ سایه: {s['name']} (+{s['atk']} حمله)")
        if random.random() < (0.35 if f["is_boss"] else 0.08):
            rar = random.choice(["معمولی", "نادر", "کمیاب", "حماسی"])
            rmult = {"معمولی": 1.0, "نادر": 1.4, "کمیاب": 1.9, "حماسی": 2.5}[rar]
            wp = int((6 + p["level"] * 0.9) * rmult)
            ws = int((5 + p["level"] * 0.8) * rmult)
            wname = f"⚔️ سلاح {rar} {f['name']}"
            _, equipped = ns["give_weapon"](p, wname, wp, ws, rar, "C")
            logs.append(f"🎁 سلاح دراپ شد: {wname} (⚔{wp} | 🗡{ws})" + (" ✅ تجهیز شد!" if equipped else ""))

    lv_msg = ns["check_level_up"](p)
    if lv_msg:
        logs.append(lv_msg)

    if f.get("is_special"):
        p["fight"] = None
        ns["save_data"]()
        await query.edit_message_text("\n".join(logs) + "\n\n" + ns["main_menu_text"](p), parse_mode="HTML", reply_markup=ns["main_menu_kb"](p))
        return

    if f["room"] < 4:
        p["fight"] = new_spawn_enemy(p, f["room"] + 1)
        ns["save_data"]()
        await query.edit_message_text("\n".join(logs) + "\n\n🚪 اتاق بعدی!\n\n" + ns["fight_text"](p), parse_mode="HTML", reply_markup=fight_kb_final(p))
        return
    else:
        p["gates_cleared"] += 1
        p["fight"] = None
        ns["save_data"]()
        await query.edit_message_text("\n".join(logs) + "\n\n🎉 گیت پاکسازی شد!\n\n" + ns["main_menu_text"](p), parse_mode="HTML", reply_markup=ns["main_menu_kb"](p))
        return

ns["save_data"]()
await query.edit_message_text("\n".join(logs) + "\n\n" + ns["fight_text"](p), parse_mode="HTML", reply_markup=fight_kb_final(p))
return
if data.startswith("grskl:"):
    chat_id = int(data.split(":")[1])
    raids = ns.get("ACTIVE_RAIDS") or ns.get("GROUP_RAIDS") or {}
    raid = raids.get(chat_id)
    if not raid or not raid.get("active") or raid.get("finished"):
        await query.answer("نبردی در جریان نیست!", show_alert=True)
        return
    uid = str(u.id)
    if uid not in raid["members"]:
        await query.answer("شما عضو این رید نیستید!", show_alert=True)
        return
    eq = get_eq_skill(p)
    info = SKILL_BASE_INFO[eq]
    if p["level"] < info["req_lv"]:
        await query.answer(f"🔒 {info['name']} نیاز به لول {info['req_lv']} دارد!", show_alert=True)
        return
    if eq == "f_arise":
        if not p.get("arise_squad"):
            await query.answer("👑 جوخهٔ رستاخیز خالی است!", show_alert=True)
            return
        if uid in raid.get("arise_used", set()):
            await query.answer("👑 رستاخیز در این رید قبلاً استفاده شده!", show_alert=True)
            return
    else:
        if s_lvl(p, eq) < 1:
            await query.answer("🛒 اول این مهارت را از فروشگاه بخر!", show_alert=True)
            return
    if uid in raid["dead"]:
        await query.answer("💀 شما ناک‌داون شده‌اید! فقط با معجون جان می‌توانید برگردید.", show_alert=True)
        return
    now = time.time()
    if now - raid["members"][uid].get("last_action", 0) < 2:
        await query.answer("⏳ ۲ ثانیه صبر کن!", show_alert=True)
        return
    cost = s_cost(eq, p["level"])
    if p["mp"] < cost:
        await query.answer(f"💧 مانا کافی نداری! نیاز: {cost} MP", show_alert=True)
        return
    await query.answer()
    p["mp"] -= cost
    logs = []
    skip_counter = False

    if eq == "f_heal":
        healed = []
        for m_uid in list(raid["members"].keys()):
            if m_uid in raid["dead"]:
                continue
            mp = ns["SAVE_DATA"].get(m_uid)
            if not mp:
                continue
            m_max = ns["total_max_hp"](mp)
            h = int(m_max * 0.20)
            mp["hp"] = min(m_max, mp["hp"] + h)
            healed.append(f"{mp['name']}(+{h})")
        logs.append(f"🌿 {p['name']} هیل گروهی ۲۰٪ ({cost} MP): " + "، ".join(healed))
        skip_counter = True
    elif eq == "f_shield":
        sl = s_lvl(p, eq)
        red = 0.30 + (sl - 1) * 0.10
        ref = 0.20 + (sl - 1) * 0.05
        raid.setdefault("shields", {})[uid] = {"reduce": red, "reflect": ref}
        logs.append(f"🛡️ {p['name']} سپر سایه Lv.{sl} ({cost} MP)")
    elif eq == "f_bind":
        sl = s_lvl(p, eq)
        mult = 1 + (sl - 1) * 0.25
        dmg = max(40, int((ns["total_skill_atk"](p) * 2.15 + random.randint(10, 25)) * mult))
        raid["boss_hp"] -= dmg
        chance = 0.25 + (sl - 1) * 0.10
        if raid["boss_hp"] > 0 and random.random() < chance:
            skip_counter = True
            logs.append(f"❄️ {p['name']} زنجیر سایه Lv.{sl} ({cost} MP): {dmg} | فلج!")
        else:
            logs.append(f"❄️ {p['name']} زنجیر سایه Lv.{sl} ({cost} MP): {dmg}")
    elif eq == "f_domain":
        sl = s_lvl(p, eq)
        mult = 1 + (sl - 1) * 0.25
        sh_b = ns["shadow_bonus"](p)
        dmg = max(50, int((ns["total_skill_atk"](p) * 3.0 + sh_b * 1.8 + random.randint(15, 35)) * mult))
        raid["boss_hp"] -= dmg
        logs.append(f"🌌 {p['name']} قرم پادشاه Lv.{sl} ({cost} MP): {dmg}")
    elif eq == "f_arise":
        raid.setdefault("arise_used", set()).add(uid)
        sum_atk = sum(s["atk"] for s in p["arise_squad"])
        dmg = max(60, int((sum_atk * 2.2) + ns["total_skill_atk"](p) * 1.25))
        raid["boss_hp"] -= dmg
        logs.append(f"👑 {p['name']} Arise ({cost} MP): {dmg}")
    else:
        sl = s_lvl(p, eq)
        mult = 1 + (sl - 1) * 0.18
        dmg = max(25, int((ns["total_skill_atk"](p) * 1.85 + random.randint(5, 12)) * mult))
        raid["boss_hp"] -= dmg
        logs.append(f"🗡️ {p['name']} مهارت سایه Lv.{sl} ({cost} MP): {dmg}")

    raid["members"][uid]["last_action"] = now

    if raid["boss_hp"] > 0 and not skip_counter:
        edmg = max(15, raid["boss_atk"] - int(ns["total_def"](p) * 0.6) + random.randint(-10, 30))
        if uid in raid.get("shields", {}):
            sh = raid["shields"].pop(uid)
            reflect = int(edmg * sh["reflect"])
            edmg = max(1, int(edmg * (1 - sh["reduce"])))
            raid["boss_hp"] -= reflect
            logs.append(f"🛡️ سپر: {edmg} جذب | {reflect} بازتاب")
        p["hp"] -= edmg
        logs.append(f"💥 باس زد به {p['name']}: {edmg}")
        if p["hp"] <= 0:
            p["hp"] = 1
            raid["dead"].add(uid)
            logs.append(f"💀 {p['name']} ناک‌داون شد!")
        if raid["boss_hp"] <= 0:
            raid["finished"] = True
            raid["active"] = False
            raid["boss_hp"] = 0
            reward_lines = []
            for m_uid, m_info in raid["members"].items():
                mp = ns["SAVE_DATA"].get(m_uid)
                if not mp:
                    continue
                ex = int((raid["exp"] + m_info["level"] * 100) * ns["premium_mult"](mp))
                gd = int((raid["gold"] + m_info["level"] * 80) * ns["premium_mult"](mp))
                mp["exp"] += ex
                mp["gold"] += gd
                mp["special_kills"] += 1
                wp = int((20 + raid["weapon_lv"] * 2.2) * random.uniform(1.0, 1.5))
                ws = int((18 + raid["weapon_lv"] * 2.0) * random.uniform(1.0, 1.5))
                _, eqd = ns["give_weapon"](mp, f"🐉 سلاح رید {raid['boss_name']}", wp, ws, "رید-حماسی", "S")
                lv_m = ns["check_level_up"](mp)
                reward_lines.append(f"🎁 {m_info['name']}: +{ex}EXP, +{gd}💰, سلاح(⚔{wp}|🗡{ws})" + (" ✅" if eqd else ""))
                if lv_m:
                    reward_lines.append("   " + lv_m.replace("\n", " | "))
            ns["save_data"]()
            await query.edit_message_text(
                "\n".join(logs) + f"\n\n🎉🎉 <b>باس رید {raid['boss_name']} شکست خورد!</b>\n" + "\n".join(reward_lines),
                parse_mode="HTML"
            )
            return

        if len(raid["dead"]) >= len(raid["members"]):
            raid["active"] = False
            raid["finished"] = True
            ns["save_data"]()
            await query.edit_message_text("\n".join(logs) + "\n\n💀 تمام اعضا ناک‌داون شدند! رید شکست خورد.", parse_mode="HTML")
            return

        ns["save_data"]()
        await query.edit_message_text(
            "\n".join(logs[-8:]) + "\n\n" + ns["raid_fight_text"](raid),
            parse_mode="HTML", reply_markup=raid_fight_kb_final(chat_id)
        )
        return

    return await prev_cb_final(update, context)

ns["callback_handler"] = final_callback_handler

try:
    ns["main"]()
except Exception:
    traceback.print_exc()
