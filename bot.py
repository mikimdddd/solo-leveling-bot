import os
import random
import json
import time
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, LabeledPrice
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler, ContextTypes,
    PreCheckoutQueryHandler, MessageHandler, filters
)

# ⚠️ توکن ربات خودت را اینجا بگذار:
TOKEN = os.environ.get("BOT_TOKEN")

SAVE_FILE = "solo_save.json"
SAVE_DATA = {}
GROUP_RAIDS = {}  # {chat_id: raid_dict}

# ================== رنک‌ها (بدون سقف لول) ==================
RANK_TABLE = [
    (300, "Transcendent", "🌌 فراتر از پادشاه"),
    (200, "Sovereign", "🔥 فرمانروای مطلق"),
    (120, "Monarch+", "👑 پادشاه سایه‌های اعظم"),
    (90, "Monarch", "👑 پادشاه سایه‌ها"),
    (70, "National", "🌟 سطح ملی"),
    (50, "S", "🟣 رنک S"),
    (38, "A", "🔴 رنک A"),
    (26, "B", "🟠 رنک B"),
    (15, "C", "🟡 رنک C"),
    (7,  "D", "🟢 رنک D"),
    (1,  "E", "⚪ رنک E"),
]

RANK_MULT = {
    "E": 1.0, "D": 1.18, "C": 1.38, "B": 1.62,
    "A": 1.90, "S": 2.25, "National": 2.65,
    "Monarch": 3.10, "Monarch+": 3.65,
    "Sovereign": 4.30, "Transcendent": 5.20
}

def get_rank_info(level):
    for lv, code, title in RANK_TABLE:
        if level >= lv:
            return code, title
    return "E", "⚪ رنک E"

def exp_needed_for(level):
    return int(100 + level * 50 + (level ** 1.45) * 12)

# ================== آیتم‌های خاص (آرتیفکت) ==================
ARTIFACTS = [
    {"id": "dagger_kamish", "name": "🗡️ خنجر کاسپا", "price": 1500, "req_lv": 20,
     "p_atk": 15, "s_atk": 10, "def": 0, "hp": 0, "mp": 0,
     "desc": "+۱۵ حمله فیزیکی، +۱۰ مهارت"},
    {"id": "igris_armor", "name": "🛡️ زره شوالیهٔ سرخ", "price": 1800, "req_lv": 25,
     "p_atk": 0, "s_atk": 0, "def": 10, "hp": 60, "mp": 10,
     "desc": "+۱۰ دفاع، +۶۰ جان، +۱۰ مانا"},
    {"id": "monarch_ring", "name": "💍 انگشتر پادشاه سایه", "price": 3500, "req_lv": 50,
     "p_atk": 25, "s_atk": 30, "def": 15, "hp": 120, "mp": 30,
     "desc": "+۲۵ فیزیکی، +۳۰ مهارت، +۱۵ دفاع، +۱۲۰ جان"},
    {"id": "dragon_heart", "name": "🐉 قلب اژدها", "price": 5500, "req_lv": 70,
     "p_atk": 30, "s_atk": 40, "def": 20, "hp": 250, "mp": 60,
     "desc": "+۳۰ فیزیکی، +۴۰ مهارت، +۲۰ دفاع، +۲۵۰ جان"},
]

# ================== سلاح‌های خاص فروشگاه ==================
SPECIAL_WEAPONS = [
    {"id": "demon_sword", "name": "⚔️ شمشیر پادشاه شیاطین", "price": 8000, "req_lv": 40,
     "p_atk": 60, "s_atk": 45, "desc": "+۶۰ حمله فیزیکی، +۴۵ مهارت"},
    {"id": "kamish_wrath", "name": "🐲 خشم کامیش", "price": 15000, "req_lv": 70,
     "p_atk": 95, "s_atk": 80, "desc": "+۹۵ حمله فیزیکی، +۸۰ مهارت"},
    {"id": "ruler_spear", "name": "🔱 نیزهٔ فرمانروا", "price": 30000, "req_lv": 100,
     "p_atk": 150, "s_atk": 160, "desc": "+۱۵۰ فیزیکی، +۱۶۰ مهارت"},
    {"id": "monarch_claw", "name": "👑 پنجهٔ پادشاه سایه‌ها", "price": 75000, "req_lv": 150,
     "p_atk": 240, "s_atk": 280, "desc": "+۲۴۰ فیزیکی، +۲۸۰ مهارت"},
]

# ================== باس‌های خاص انفرادی ==================
SPECIAL_BOSSES = [
    {"id": "statue", "name": "🗿 مجسمهٔ خدا", "req_lv": 10, "mult_hp": 3.2, "mult_atk": 1.25, "exp": 350, "gold": 400, "shadow_atk": 10, "tier": "C"},
    {"id": "igris", "name": "⚔️ شوالیهٔ سرخ ایگریس", "req_lv": 20, "mult_hp": 4.0, "mult_atk": 1.35, "exp": 700, "gold": 800, "shadow_atk": 18, "tier": "B"},
    {"id": "ant_king", "name": "🐜 آنت کینگ", "req_lv": 30, "mult_hp": 4.8, "mult_atk": 1.45, "exp": 1200, "gold": 1400, "shadow_atk": 28, "tier": "A"},
    {"id": "beru", "name": "👑 برو (فرمانده مورچه‌ها)", "req_lv": 40, "mult_hp": 5.5, "mult_atk": 1.55, "exp": 2000, "gold": 2200, "shadow_atk": 40, "tier": "A"},
    {"id": "architect", "name": "🏛️ مجسمهٔ معماری", "req_lv": 50, "mult_hp": 6.5, "mult_atk": 1.65, "exp": 3200, "gold": 3500, "shadow_atk": 55, "tier": "S"},
    {"id": "kamish", "name": "🐲 کامیش (اژدهای نابودی)", "req_lv": 60, "mult_hp": 7.8, "mult_atk": 1.80, "exp": 5000, "gold": 5500, "shadow_atk": 75, "tier": "S"},
    {"id": "monarch_frost", "name": "❄️ پادشاه یخ", "req_lv": 75, "mult_hp": 9.0, "mult_atk": 1.95, "exp": 8000, "gold": 9000, "shadow_atk": 100, "tier": "S+"},
]

# ================== ریدهای گروهی (لول ۱۰۰+) ==================
GROUP_RAIDS = [
    {"id": "twin_tower", "name": "🗼 برج دوقلو: نگهبان سایه", "req_lv": 100,
     "min_p": 2, "max_p": 2, "base_hp": 50000, "base_atk": 520, "def": 80,
     "exp": 15000, "gold": 20000, "weapon_lv": 105},
    {"id": "architect_abyss", "name": "🏛️ پرتگاه معمار", "req_lv": 100,
     "min_p": 4, "max_p": 4, "base_hp": 95000, "base_atk": 680, "def": 120,
     "exp": 35000, "gold": 45000, "weapon_lv": 110},
    {"id": "monarch_war", "name": "👑 نبرد فرمانروایان", "req_lv": 130,
     "min_p": 4, "max_p": 4, "base_hp": 210000, "base_atk": 1150, "def": 200,
     "exp": 90000, "gold": 120000, "weapon_lv": 140},
]

ENEMY_NAMES = [
    "گرگ غار", "گابلین وحشی", "عنکبوت سمی", "سرباز زامبی",
    "کله‌خرگوش قاتل", "مورچه غول‌پیکر", "اسلایم اسیدی",
    "شبح معبد", "نگهبان سنگی", "شوالیهٔ سرگردان", "هیولای باتلاق"
]

NORMAL_BOSS_NAMES = [
    "کاسپا (فرمانروای مورچه‌ها)", "باروک (پادشاه گابلین‌ها)",
    "گول (غول سنگی)", "شاهزادهٔ یخی", "نگهبان برج سرخ"
]

SHADOW_POOL = [
    {"name": "سایهٔ گرگ", "atk": 2, "tier": "E"},
    {"name": "سایهٔ گابلین", "atk": 4, "tier": "D"},
    {"name": "سایهٔ سرباز آهنین", "atk": 6, "tier": "C"},
    {"name": "توسک (جادوگر سایه)", "atk": 10, "tier": "B"},
    {"name": "ایگریس (شوالیهٔ وفادار)", "atk": 16, "tier": "A"},
    {"name": "برو (مورچهٔ سایه)", "atk": 25, "tier": "S"},
    {"name": "کامیش (اژدهای نابودی)", "atk": 40, "tier": "S+"},
]

# ================== ذخیره‌سازی ==================
def save_data():
    try:
        with open(SAVE_FILE, "w", encoding="utf-8") as f:
            json.dump(SAVE_DATA, f, ensure_ascii=False)
    except Exception:
        pass

def load_data():
    global SAVE_DATA
    if os.path.exists(SAVE_FILE):
        try:
            with open(SAVE_FILE, "r", encoding="utf-8") as f:
                SAVE_DATA = json.load(f)
        except Exception:
            SAVE_DATA = {}

def new_player(name="شکارچی"):
    return {
        "name": name,
        "level": 1,
        "exp": 0,
        "exp_needed": exp_needed_for(1),
        "hp": 120,
        "max_hp": 120,
        "mp": 60,
        "max_mp": 60,
        "def": 6,
        "gold": 200,
        "stat_points": 0,
        "stats": {"int": 0, "end": 0, "str": 0, "skill": 0},
        "hp_potions": 3,
        "mp_potions": 2,
        "potions": 3,  # سازگاری با سیو قدیمی
        "shadows": [],
        "artifacts": [],
        "weapons": [],
        "equipped_weapon": None,
        "defeated": [],
        "arise_squad": [],
        "kills": 0,
        "gates_cleared": 0,
        "special_kills": 0,
        "last_train": 0,
        "last_pvp": 0,
        "fight": None,
        "pvp_shield": 0,
        "is_premium": False,
        "premium_since": 0,
        "arise_notified": False,
    }

def get_player(user_id, fallback_name="شکارچی"):
    uid = str(user_id)
    if uid not in SAVE_DATA:
        SAVE_DATA[uid] = new_player(fallback_name)
        save_data()
    else:
        default = new_player()
        for k, v in default.items():
            if k not in SAVE_DATA[uid]:
                SAVE_DATA[uid][k] = v
        if "stats" not in SAVE_DATA[uid] or not isinstance(SAVE_DATA[uid]["stats"], dict):
            SAVE_DATA[uid]["stats"] = {"int": 0, "end": 0, "str": 0, "skill": 0}
        else:
            for sk in ("int", "end", "str", "skill"):
                if sk not in SAVE_DATA[uid]["stats"]:
                    SAVE_DATA[uid]["stats"][sk] = 0
    return SAVE_DATA[uid]

def premium_mult(p):
    return 1.5 if p.get("is_premium") else 1.0

def artifact_bonus(p):
    p_atk = sum(a.get("p_atk", 0) for a in p.get("artifacts", []))
    s_atk = sum(a.get("s_atk", 0) for a in p.get("artifacts", []))
    df = sum(a.get("def", 0) for a in p.get("artifacts", []))
    hp = sum(a.get("hp", 0) for a in p.get("artifacts", []))
    mp = sum(a.get("mp", 0) for a in p.get("artifacts", []))
    return p_atk, s_atk, df, hp, mp

def equipped_weapon_obj(p):
    wid = p.get("equipped_weapon")
    if not wid:
        return None
    for w in p.get("weapons", []):
        if w.get("uid") == wid or w.get("id") == wid:
            return w
    return None

def weapon_bonus(p):
    w = equipped_weapon_obj(p)
    if not w:
        return 0, 0
    return w.get("p_atk", 0), w.get("s_atk", 0)

def shadow_bonus(p):
    return sum(s.get("atk", 0) for s in p.get("shadows", []))

def total_max_hp(p):
    _, _, _, a_hp, _ = artifact_bonus(p)
    return p["max_hp"] + p["stats"]["end"] * 25 + a_hp

def total_max_mp(p):
    _, _, _, _, a_mp = artifact_bonus(p)
    return p["max_mp"] + p["stats"]["int"] * 15 + a_mp

def total_def(p):
    _, _, a_def, _, _ = artifact_bonus(p)
    return p["def"] + a_def

def total_phys_atk(p):
    a_p, _, _, _, _ = artifact_bonus(p)
    w_p, _ = weapon_bonus(p)
    base = 12 + p["level"] * 4 + p["stats"]["str"] * 4
    return base + a_p + w_p + int(shadow_bonus(p) * 0.8)

def total_skill_atk(p):
    _, a_s, _, _, _ = artifact_bonus(p)
    _, w_s = weapon_bonus(p)
    base = 15 + p["level"] * 5 + p["stats"]["skill"] * 6 + p["stats"]["int"] * 2
    return base + a_s + w_s + shadow_bonus(p)

def combat_power(p):
    hp = total_max_hp(p)
    mp = total_max_mp(p)
    patk = total_phys_atk(p)
    satk = total_skill_atk(p)
    df = total_def(p)
    sq_bonus = sum(s.get("atk", 0) for s in p.get("arise_squad", []))
    return int(hp * 1.5 + mp * 1.0 + patk * 25 + satk * 25 + df * 15 + sq_bonus * 40)

def is_arise_unlocked(p):
    return p["level"] >= 50

def check_level_up(p):
    msgs = []
    old_code, _ = get_rank_info(p["level"])
    while p["exp"] >= p["exp_needed"]:
        p["exp"] -= p["exp_needed"]
        p["level"] += 1
        p["exp_needed"] = exp_needed_for(p["level"])
        p["max_hp"] += 28
        p["max_mp"] += 12
        p["def"] += 2
        p["stat_points"] += 3
        p["hp"] = total_max_hp(p)
        p["mp"] = total_max_mp(p)
        msgs.append(f"⬆️ لول آپ! لول {p['level']} | +۳ امتیاز ویژگی (+۲۸ جان، +۱۲ مانا، +۲ دفاع)")
    new_code, new_title = get_rank_info(p["level"])
    if new_code != old_code:
        msgs.append(f"👑🎉 رتبه‌ات ارتقا یافت: {new_title}!")
        if p["level"] >= 50 and not p.get("arise_notified"):
            p["arise_notified"] = True
            msgs.append("🌑✨ قابلیت رستاخیز (Arise) فعال شد!")
        if p["level"] >= 100 and old_code != "S" and p["level"] >= 100:
            pass
    return "\n".join(msgs)

def give_weapon(p, name, p_atk, s_atk, rarity, tier="D"):
    # پیدا کردن uid یکتا
    uid = f"w_{len(p['weapons'])}_{int(time.time() * 1000) % 1000000}"
    w = {"uid": uid, "id": uid, "name": name, "p_atk": int(p_atk), "s_atk": int(s_atk), "rarity": rarity, "tier": tier}
    p["weapons"].append(w)
    if len(p["weapons"]) > 25:
        p["weapons"] = p["weapons"][-25:]
    # مقایسه با سلاح فعلی
    cur = equipped_weapon_obj(p)
    cur_score = (cur["p_atk"] + cur["s_atk"]) if cur else -1
    new_score = w["p_atk"] + w["s_atk"]
    if new_score > cur_score:
        p["equipped_weapon"] = uid
        return w, True
    return w, False

# ================== منوها ==================
def main_menu_text(p):
    _, title = get_rank_info(p["level"])
    return (
        f"⚔️ <b>Solo Leveling: Shadow Monarch</b> ⚔️\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"👤 {p['name']} | لول: <b>{p['level']}</b> | {title}\n"
        f"💎 {'پریمیوم فعال ⚡' if p.get('is_premium') else 'عادی'}\n"
        f"✨ تجربه: {p['exp']} / {p['exp_needed']}\n"
        f"❤️ جان: {p['hp']}/{total_max_hp(p)} | 💧 مانا: {p['mp']}/{total_max_mp(p)}\n"
        f"⚔️ فیزیکی: {total_phys_atk(p)} | 🗡️ مهارت: {total_skill_atk(p)} | 🛡 دفاع: {total_def(p)}\n"
        f"🌟 قدرت کل: <b>{combat_power(p)}</b>\n"
        f"💰 طلا: {p['gold']} | 🎯 امتیاز ویژگی: <b>{p['stat_points']}</b>\n"
        f"🧪 HP: {p['hp_potions']} | 💧 MP: {p['mp_potions']}\n"
        f"🏰 گیت‌ها: {p['gates_cleared']} | 💀 کشته‌ها: {p['kills']} | 👑 باس خاص: {p['special_kills']}\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"یک گزینه را انتخاب کن:"
    )

def main_menu_kb(p):
    arise_btn = "👑 رستاخیز (Arise)" if is_arise_unlocked(p) else "🔒 رستاخیز (Lv 50)"
    stat_btn = f"📊 ویژگی‌ها ({p['stat_points']} امتیاز)" if p["stat_points"] > 0 else "📊 ویژگی‌ها"
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("⚔️ گیت معمولی", callback_data="enter_gate"),
            InlineKeyboardButton("👑 باس خاص", callback_data="special_menu"),
        ],
        [
            InlineKeyboardButton("🤝 نبرد PvP", callback_data="pvp_menu"),
            InlineKeyboardButton(arise_btn, callback_data="arise_menu"),
        ],
        [
            InlineKeyboardButton(stat_btn, callback_data="stats_menu"),
            InlineKeyboardButton("🏆 لیدربورد Top 10", callback_data="leaderboard"),
        ],
        [
            InlineKeyboardButton("🏋️ تمرین روزانه", callback_data="train"),
            InlineKeyboardButton("🛒 فروشگاه", callback_data="shop"),
        ],
        [
            InlineKeyboardButton("👤 وضعیت کامل", callback_data="status"),
            InlineKeyboardButton("👥 سایه‌ها", callback_data="shadows"),
        ],
        [
            InlineKeyboardButton("💎 پریمیوم (استارز)", callback_data="premium_menu"),
            InlineKeyboardButton("🐉 رید گروهی (گروه)", callback_data="raid_info"),
        ],
        [InlineKeyboardButton("🔄 به‌روزرسانی", callback_data="menu")],
    ])

def status_text(p):
    _, title = get_rank_info(p["level"])
    st = p["stats"]
    w = equipped_weapon_obj(p)
    w_txt = f"{w['name']} (⚔{w['p_atk']} | 🗡{w['s_atk']})" if w else "هیچ سلاحی تجهیز نکرده"
    art_lines = "\n".join([f"  • {a['name']}" for a in p["artifacts"]]) or "  خالی"
    sh_lines = "\n".join([f"  • {s['name']} (+{s['atk']})" for s in p["shadows"]]) or "  خالی"
    sq_lines = "\n".join([f"  {i+1}. {s['name']} (⚔{s['atk']} | {s['tier']})" for i, s in enumerate(p["arise_squad"])]) or "  خالی (۵ سایه انتخاب کن)"
    return (
        f"👤 <b>وضعیت کامل {p['name']}</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"🏆 لول: {p['level']} | {title}\n"
        f"🧠 هوش: {st['int']} | 🛡 استقامت: {st['end']}\n"
        f"💪 قدرت بدنی: {st['str']} | 🗡 مهارت: {st['skill']}\n"
        f"❤️ جان: {p['hp']}/{total_max_hp(p)} | 💧 مانا: {p['mp']}/{total_max_mp(p)}\n"
        f"⚔️ حملهٔ فیزیکی: {total_phys_atk(p)} | 🗡️ دمیج مهارت: {total_skill_atk(p)}\n"
        f"🛡 دفاع: {total_def(p)} | 🌟 قدرت کل: {combat_power(p)}\n"
        f"💰 طلا: {p['gold']} | 🎯 امتیاز باقی‌مانده: {p['stat_points']}\n"
        f"🧪 معجون جان: {p['hp_potions']} | 💧 معجون مانا: {p['mp_potions']}\n"
        f"🗡️ سلاح تجهیز‌شده: {w_txt}\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"🗡️ <b>آرتیفکت‌ها:</b>\n{art_lines}\n\n"
        f"👥 <b>سایه‌های پسیو:</b>\n{sh_lines}\n\n"
        f"👑 <b>جوخهٔ رستاخیز:</b>\n{sq_lines}"
    )

# ================== منوی ویژگی‌ها ==================
def stats_menu_text(p):
    st = p["stats"]
    return (
        f"📊 <b>سیستم تخصیص ویژگی‌ها</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"🎯 امتیاز قابل استفاده: <b>{p['stat_points']}</b>\n\n"
        f"🧠 هوش (INT): {st['int']}  →  +{st['int']*15} مانا اضافه\n"
        f"🛡 استقامت (END): {st['end']}  →  +{st['end']*25} جان اضافه\n"
        f"💪 قدرت بدنی (STR): {st['str']}  →  +{st['str']*4} دمیج فیزیکی\n"
        f"🗡 مهارت (SKL): {st['skill']}  →  +{st['skill']*6} دمیج مهارت\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"هر لول‌آپ ۳ امتیاز می‌دهد. روی دکمه‌ها بزن:"
    )

def stats_menu_kb(p):
    st = p["stats"]
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(f"🧠 هوش +۱ ({st['int']})", callback_data="add_stat:int"),
            InlineKeyboardButton(f"🛡 استقامت +۱ ({st['end']})", callback_data="add_stat:end"),
        ],
        [
            InlineKeyboardButton(f"💪 قدرت بدنی +۱ ({st['str']})", callback_data="add_stat:str"),
            InlineKeyboardButton(f"🗡 مهارت +۱ ({st['skill']})", callback_data="add_stat:skill"),
        ],
        [InlineKeyboardButton("🔙 بازگشت", callback_data="menu")],
    ])

# ================== فروشگاه ==================
def shop_text(p):
    return (
        f"🛒 <b>فروشگاه شکارچی</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"💰 طلا: <b>{p['gold']}</b> | 🧪 HP: {p['hp_potions']} | 💧 MP: {p['mp_potions']}\n\n"
        f"• 🧪 معجون جان: ۸۰ طلا\n"
        f"• 💧 معجون مانا: ۷۰ طلا\n"
        f"• ❤️ ارتقای حداکثر جان (+۳۰): ۱۲۰ طلا\n"
        f"• 💧 ارتقای حداکثر مانا (+۱۵): ۱۰۰ طلا\n"
        f"• 🛡 ارتقای دفاع (+۲): ۱۲۰ طلا\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"🗡️ <b>سلاح‌های افسانه‌ای و آرتیفکت‌ها:</b>"
    )

def shop_kb(p):
    owned_art = {a["id"] for a in p["artifacts"]}
    owned_wpn = {w["id"] for w in p["weapons"] if w.get("id")}
    rows = [
        [
            InlineKeyboardButton("🧪 معجون جان (۸۰💰)", callback_data="buy_hp_pot"),
            InlineKeyboardButton("💧 معجون مانا (۷۰💰)", callback_data="buy_mp_pot"),
        ],
        [
            InlineKeyboardButton("❤️ جان+۳۰ (۱۲۰💰)", callback_data="up_hp"),
            InlineKeyboardButton("💧 مانا+۱۵ (۱۰۰💰)", callback_data="up_mp"),
        ],
        [
            InlineKeyboardButton("🛡 دفاع+۲ (۱۲۰💰)", callback_data="up_def"),
        ],
    ]
    for w in SPECIAL_WEAPONS:
        if w["id"] in owned_wpn:
            rows.append([InlineKeyboardButton(f"✅ {w['name']} (دارید)", callback_data="noop")])
        else:
            lock = "" if p["level"] >= w["req_lv"] else f" 🔒Lv{w['req_lv']}"
            rows.append([InlineKeyboardButton(f"{w['name']} - {w['price']}💰{lock}", callback_data=f"buy_wpn:{w['id']}")])
    for art in ARTIFACTS:
        if art["id"] in owned_art:
            rows.append([InlineKeyboardButton(f"✅ {art['name']} (دارید)", callback_data="noop")])
        else:
            lock = "" if p["level"] >= art["req_lv"] else f" 🔒Lv{art['req_lv']}"
            rows.append([InlineKeyboardButton(f"{art['name']} - {art['price']}💰{lock}", callback_data=f"buy_art:{art['id']}")])
    rows.append([InlineKeyboardButton("🔙 بازگشت", callback_data="menu")])
    return InlineKeyboardMarkup(rows)

# ================== لیدربورد ==================
def leaderboard_text():
    items = []
    for uid, p in SAVE_DATA.items():
        items.append((combat_power(p), uid, p))
    items.sort(key=lambda x: x[0], reverse=True)
    top10 = items[:10]
    lines = ["🏆 <b>لیدربورد ۱۰ شکارچی برتر</b> 🏆", "━━━━━━━━━━━━━━━━━━"]
    medals = ["🥇", "🥈", "🥉", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"]
    if not top10:
        lines.append("هنوز هیچ بازیکنی ثبت نشده!")
    else:
        for i, (pw, uid, p) in enumerate(top10):
            _, title = get_rank_info(p["level"])
            lines.append(f"{medals[i]} <b>{p['name']}</b> | Lv {p['level']} ({title})\n   🌟 قدرت: <b>{pw}</b>")
    return "\n".join(lines)

# ================== باس‌های خاص ==================
def special_boss_text(p):
    lines = ["👑 <b>شکار باس‌های خاص</b>", "━━━━━━━━━━━━━━━━━━"]
    for b in SPECIAL_BOSSES:
        status = "✅ قابل شکار" if p["level"] >= b["req_lv"] else f"🔒 نیاز لول {b['req_lv']}"
        lines.append(f"• {b['name']} — {status} | {b['exp']}EXP, {b['gold']}💰")
    lines.append("\nیک باس انتخاب کن:")
    return "\n".join(lines)

def special_boss_kb(p):
    rows = []
    for b in SPECIAL_BOSSES:
        if p["level"] >= b["req_lv"]:
            rows.append([InlineKeyboardButton(f"⚔️ {b['name']}", callback_data=f"sboss:{b['id']}")])
        else:
            rows.append([InlineKeyboardButton(f"🔒 {b['name']} (Lv {b['req_lv']})", callback_data="noop")])
    rows.append([InlineKeyboardButton("🔙 بازگشت", callback_data="menu")])
    return InlineKeyboardMarkup(rows)

# ================== مبارزه انفرادی ==================
def spawn_enemy(p, room):
    is_boss = (room == 4)
    code, _ = get_rank_info(p["level"])    
    mult = RANK_MULT.get(code, 1.0)
    if is_boss:
        name = "👑 " + random.choice(NORMAL_BOSS_NAMES)
        hp = int((110 + p["level"] * 26) * mult)
        atk = int((14 + p["level"] * 2.7) * mult)
        df = int(3 + p["level"] * 0.5)
    else:
        name = random.choice(ENEMY_NAMES)
        hp = int((50 + p["level"] * 14) * mult * (0.85 + room * 0.15))
        atk = int((8 + p["level"] * 1.9) * mult)
        df = int(2 + p["level"] * 0.3)
    return {
        "room": room, "is_boss": is_boss, "is_special": False,
        "name": name, "hp": hp, "max_hp": hp,
        "atk": atk, "def": df, "arise_used": False,
    }

def spawn_special_boss(p, boss):
    code, _ = get_rank_info(p["level"])
    mult = RANK_MULT.get(code, 1.0)
    base_hp = 70 + p["level"] * 16
    base_atk = 10 + p["level"] * 2.1
    hp = int(base_hp * boss["mult_hp"] * mult)
    atk = int(base_atk * boss["mult_atk"] * mult)
    df = int(4 + p["level"] * 0.7)
    return {
        "room": 4, "is_boss": True, "is_special": True,
        "special_id": boss["id"], "name": boss["name"],
        "hp": hp, "max_hp": hp, "atk": atk, "def": df,
        "arise_used": False,
        "reward_exp": boss["exp"], "reward_gold": boss["gold"],
        "shadow_atk": boss["shadow_atk"], "tier": boss["tier"],
    }

def fight_text(p):
    f = p["fight"]
    title = "باس خاص" if f.get("is_special") else f"گیت - اتاق {f['room']}/4"
    arise_note = ""
    if is_arise_unlocked(p) and not f.get("arise_used") and p["arise_squad"]:
        arise_note = f"\n👑 جوخهٔ رستاخیز آماده ({len(p['arise_squad'])}/5)"
    return (
        f"🏰 <b>{title}</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"👹 دشمن: <b>{f['name']}</b>\n"
        f"❤️ جان: {max(0, f['hp'])}/{f['max_hp']} | 🛡 دفاع: {f['def']}\n"
        f"⚔️ حمله: {f['atk']}\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"👤 {p['name']}: ❤️ {p['hp']}/{total_max_hp(p)} | 💧 {p['mp']}/{total_max_mp(p)}\n"
        f"⚔️ فیزیکی: {total_phys_atk(p)} | 🗡 مهارت: {total_skill_atk(p)} | 🛡 {total_def(p)}\n"
        f"🧪 HP: {p['hp_potions']} | 💧 MP: {p['mp_potions']}{arise_note}\n\n"
        f"چه کاری انجام می‌دی؟"
    )

def fight_kb(p):
    f = p["fight"]
    rows = [
        [
            InlineKeyboardButton("⚔️ حمله عادی", callback_data="f_atk"),
            InlineKeyboardButton("🗡️ مهارت سایه (۱۵MP)", callback_data="f_skill"),
        ],
        [
            InlineKeyboardButton("🧪 معجون جان", callback_data="f_hp_pot"),
            InlineKeyboardButton("💧 معجون مانا", callback_data="f_mp_pot"),
        ],
        [
            InlineKeyboardButton("🏃 فرار", callback_data="f_flee"),
        ],
    ]
    if is_arise_unlocked(p) and not f.get("arise_used") and p["arise_squad"]:
        rows.insert(2, [InlineKeyboardButton("👑 احضار سایه‌ها (Arise - ۲۵MP)", callback_data="f_arise")])
    return InlineKeyboardMarkup(rows)

def pvp_menu_text(p, user_id):
    lines = [
        "🤝⚔️ <b>میدان نبرد PvP</b>",
        "━━━━━━━━━━━━━━━━━━",
        f"🛡 سپر تو: {'فعال' if time.time() < p.get('pvp_shield', 0) else 'غیرفعال'}",
        "فایت دوستانه بدون ضرر | فایت واقعی: غارت ۱۲٪ طلا + ۱ معجون",
        "━━━━━━━━━━━━━━━━━━",
        "شکارچیان:"
    ]
    others = [(uid, d) for uid, d in SAVE_DATA.items() if uid != str(user_id)]
    if not others:
        lines.append("هنوز بازیکن دیگری ثبت نشده!")
    else:
        for i, (uid, d) in enumerate(others[:8], start=1):
            _, title = get_rank_info(d.get("level", 1))
            lines.append(f"{i}. {d.get('name', 'شکارچی')} | Lv {d.get('level', 1)} | {title}")
    return "\n".join(lines), others[:8]

def pvp_menu_kb(others):
    rows = []
    for uid, d in others:
        sn = (d.get("name") or "شکارچی")[:10]
        rows.append([
            InlineKeyboardButton(f"🤝 {sn}", callback_data=f"pvp_f:{uid}"),
            InlineKeyboardButton(f"🔥 {sn}", callback_data=f"pvp_r:{uid}"),
        ])
    rows.append([InlineKeyboardButton("🔙 بازگشت", callback_data="menu")])
    return InlineKeyboardMarkup(rows)

def simulate_pvp(attacker, defender):
    atk_p = total_phys_atk(attacker) * 0.7 + total_skill_atk(attacker) * 0.5
    def_p = total_phys_atk(defender) * 0.7 + total_skill_atk(defender) * 0.5
    hp_a = attacker["hp"] if attacker["hp"] > 0 else total_max_hp(attacker)
    hp_d = defender["hp"] if defender["hp"] > 0 else total_max_hp(defender)
    def_a = total_def(attacker)
    def_d = total_def(defender)
    log = []
    r = 1
    while hp_a > 0 and hp_d > 0 and r <= 12:
        d1 = max(4, int(atk_p * random.uniform(0.85, 1.15) - def_d * 0.55))
        hp_d -= d1
        log.append(f"راند {r} | ⚔️ {attacker['name']} زد {d1} (جان حریف: {max(0, hp_d)})")
        if hp_d <= 0:
            break
        d2 = max(4, int(def_p * random.uniform(0.85, 1.15) - def_a * 0.55))
        hp_a -= d2
        log.append(f"راند {r} | 💥 {defender['name']} زد {d2} (جان تو: {max(0, hp_a)})")
        r += 1
    winner = "attacker" if (hp_d <= 0 and hp_a > 0) or (hp_a >= hp_d) else "defender"
    return winner, "\n".join(log[-8:])

def arise_menu_text(p):
    if not is_arise_unlocked(p):
        return ("🔒 <b>رستاخیز (Arise)</b>\nفقط از رنک S (لول ۵۰) فعال می‌شود!")
    squad = p.get("arise_squad", [])
    defeated = p.get("defeated", [])
    lines = [
        "👑 <b>رستاخیز پادشاه سایه (Arise)</b>",
        "━━━━━━━━━━━━━━━━━━",
        f"👥 جوخه فعلی ({len(squad)}/5):",
    ]
    if squad:
        for i, s in enumerate(squad, start=1):
            lines.append(f"  {i}. {s['name']} | ⚔{s['atk']} | {s['tier']}")
    else:
        lines.append("  خالی است.")
    lines.append("━━━━━━━━━━━━━━━━━━")
    lines.append("روح‌های کشته‌شده (برای انتخاب کلیک کن):")
    if not defeated:
        lines.append("هنوز روحی نداری!")
    return "\n".join(lines)

def arise_menu_kb(p):
    if not is_arise_unlocked(p):
        return InlineKeyboardMarkup([[InlineKeyboardButton("🔙 بازگشت", callback_data="menu")]])
    rows = []
    if p["arise_squad"]:
        rows.append([InlineKeyboardButton("🗑️ پاک کردن جوخه", callback_data="arise_clear")])
    last10 = p["defeated"][-10:]
    base_idx = len(p["defeated"]) - len(last10)
    for i, s in enumerate(last10):
        in_sq = any(x["name"] == s["name"] and x["atk"] == s["atk"] for x in p["arise_squad"])
        mark = "✅" if in_sq else "➕"
        rows.append([InlineKeyboardButton(f"{mark} {s['name']} (⚔{s['atk']} | {s['tier']})", callback_data=f"arise_tog:{base_idx + i}")])
    rows.append([InlineKeyboardButton("🔙 بازگشت", callback_data="menu")])
    return InlineKeyboardMarkup(rows)
def raid_info_text():
    return (
        "🐉 <b>دانجن‌های گروهی (لول ۱۰۰+)</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "این دانجن‌ها بسیار سخت هستند و فقط به‌صورت گروهی (۲ یا ۴ نفره) قابل شکست هستند.\n\n"
        "۱) برای استفاده، ربات را به یک <b>گروه تلگرام</b> اضافه کن.\n"
        "۲) در گروه دستور <code>/raid</code> را بفرست.\n"
        "۳) سازنده لابی می‌سازد، بقیه با دکمه «پیوستن» جوین می‌شوند.\n"
        "۴) وقتی تعداد نفرات کامل شد، هر بازیکن جداگانه با دکمه‌های حمله به باس ضربه می‌زند.\n\n"
        "⚠️ حداقل لول برای ریدهای ۲ نفره و ۴ نفره: <b>۱۰۰</b> (و رید نهایی: ۱۳۰)"
    )

def group_raid_menu_kb():
    rows = []
    for r in GROUP_RAIDS:
        rows.append([InlineKeyboardButton(f"{r['name']} ({r['min_p']} نفره - Lv {r['req_lv']})", callback_data=f"gcreate:{r['id']}")])
    rows.append([InlineKeyboardButton("🔙 بستن", callback_data="noop")])
    return InlineKeyboardMarkup(rows)

def raid_lobby_text(raid):
    members = raid["members"]
    names = "\n".join([f"  {i+1}. {m['name']} (Lv {m['level']})" for i, m in enumerate(members.values())]) or "  هنوز کسی جوین نشده!"
    return (
        f"🐉 <b>لابی رید گروهی</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"👹 باس: <b>{raid['boss_name']}</b>\n"
        f"👥 ظرفیت: {len(members)}/{raid['max_p']} (حداقل {raid['min_p']} نفر)\n"
        f"❤️ جان باس: {raid['boss_hp']} | ⚔️ حمله: {raid['boss_atk']} | 🛡 {raid['boss_def']}\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"اعضا:\n{names}\n\n"
        f"برای پیوستن روی دکمه بزن (فقط سازنده می‌تواند شروع کند):"
    )

def raid_lobby_kb(chat_id):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("➕ پیوستن به رید", callback_data=f"gjoin:{chat_id}")],
        [
            InlineKeyboardButton("🚀 شروع نبرد", callback_data=f"gstart:{chat_id}"),
            InlineKeyboardButton("❌ لغو رید", callback_data=f"gcancel:{chat_id}"),
        ],
    ])

def raid_fight_text(raid):
    members_lines = []
    for uid, m in raid["members"].items():
        p = SAVE_DATA.get(uid, {})
        dead = "💀" if uid in raid["dead"] else "🟢"
        members_lines.append(f"  {dead} {m['name']} (Lv {m['level']}) | ❤️ {p.get('hp', 0)}/{total_max_hp(p) if p else 0}")
    return (
        f"🐉 <b>{raid['boss_name']}</b> (رید گروهی)\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"❤️ جان باس: <b>{max(0, raid['boss_hp'])}</b> / {raid['boss_max_hp']}\n"
        f"⚔️ حمله باس: {raid['boss_atk']} | 🛡 دفاع: {raid['boss_def']}\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"👥 اعضا:\n" + "\n".join(members_lines) + "\n\n"
        f"هر بازیکن با دکمه‌های زیر حمله می‌کند (کول‌داون ۲ ثانیه):"
    )

def raid_fight_kb(chat_id):
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("⚔️ حمله فیزیکی", callback_data=f"gratk:{chat_id}"),
            InlineKeyboardButton("🗡️ مهارت (۱۵MP)", callback_data=f"grskl:{chat_id}"),
        ],
        [
            InlineKeyboardButton("🧪 معجون جان", callback_data=f"grhp:{chat_id}"),
            InlineKeyboardButton("💧 معجون مانا", callback_data=f"grmp:{chat_id}"),
        ],
    ])

ACTIVE_RAIDS = {}
PREMIUM_PRICE_STARS = 50

async def premium_menu_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    p = get_player(query.from_user.id, query.from_user.first_name or "شکارچی")
    if p.get("is_premium"):
        await query.edit_message_text(
            "💎 <b>حالت پریمیوم فعال است!</b>\nمزایا: ۱.۵ برابر تجربه و طلا\n\nاز منوی اصلی بازی کن.",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 بازگشت", callback_data="menu")]])
        )
        return
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton(f"⭐ خرید پریمیوم ({PREMIUM_PRICE_STARS} استارز)", callback_data="buy_premium")],
        [InlineKeyboardButton("🔙 بازگشت", callback_data="menu")]
    ])
    await query.edit_message_text(
        "💎 <b>حالت پریمیوم Solo Leveling</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "• ⚡ ۱.۵ برابر EXP\n• 💰 ۱.۵ برابر طلا\n• 💎 نشان ویژه\n\n"
        f"قیمت: <b>{PREMIUM_PRICE_STARS} استارز</b> (پرداخت خودکار)",
        parse_mode="HTML", reply_markup=kb
    )

async def buy_premium_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    p = get_player(query.from_user.id)
    if p.get("is_premium"):
        await query.answer("شما از قبل پریمیوم دارید!", show_alert=True)
        return
    await context.bot.send_invoice(
        chat_id=query.message.chat_id,
        title="💎 حالت پریمیوم Solo Leveling",
        description="فعال‌سازی دائمی پریمیوم: ۱.۵ برابر EXP و طلا",
        payload="premium_unlock",
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(label="پریمیوم دائمی", amount=PREMIUM_PRICE_STARS)],
    )

async def precheckout_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.pre_checkout_query
    if q.invoice_payload == "premium_unlock":
        await q.answer(ok=True)
    else:
        await q.answer(ok=False, error_message="فاکتور نامعتبر است.")

async def successful_payment_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    if msg.successful_payment.invoice_payload != "premium_unlock":
        return
    p = get_player(msg.from_user.id, msg.from_user.first_name or "شکارچی")
    p["is_premium"] = True
    p["premium_since"] = int(time.time())
    save_data()
    await msg.reply_text(
        "🎉💎 <b>پرداخت موفق! پریمیوم فعال شد.</b>\n\n" + main_menu_text(p),
        parse_mode="HTML", reply_markup=main_menu_kb(p)
    )

async def paysupport_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("💬 پشتیبانی پرداخت استارز فعال است. اگر پرداخت انجام شد ولی پریمیوم فعال نشد پیام بده.")

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u = update.effective_user
    p = get_player(u.id, u.first_name or "شکارچی")
    if not p.get("name") or p["name"] == "شکارچی":
        p["name"] = u.first_name or "شکارچی"
    p["fight"] = None
    if p["hp"] <= 0:
        p["hp"] = total_max_hp(p) // 2
    if p["hp"] > total_max_hp(p):
        p["hp"] = total_max_hp(p)
    save_data()
    await update.message.reply_text(
        "⚔️ به دنیای <b>Solo Leveling</b> خوش اومدی!\n"
        "با لول‌آپ ۳ امتیاز ویژگی بگیر و بین هوش/استقامت/قدرت/مهارت پخش کن.\n"
        "برای تغییر نام: <code>/name نام_جدید</code>\n"
        "برای رید گروهی در گروه: <code>/raid</code>\n\n" + main_menu_text(p),
        parse_mode="HTML", reply_markup=main_menu_kb(p),
    )

async def name_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    p = get_player(update.effective_user.id, update.effective_user.first_name or "شکارچی")
    if not context.args:
        await update.message.reply_text("فرمت: /name علی")
        return
    new_name = " ".join(context.args)[:16]
    p["name"] = new_name
    save_data()
    await update.message.reply_text(f"✅ نامت به «{new_name}» تغییر کرد.")

async def top_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(leaderboard_text(), parse_mode="HTML")

async def raid_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    if chat.type not in ("group", "supergroup"):
        await update.message.reply_text(
            "⚠️ این دستور مخصوص گروه‌هاست!\n"
            "ابتدا ربات را به یک گروه اضافه کن و آنجا /raid را بفرست.\n\n" + raid_info_text(),
            parse_mode="HTML"
        )
        return
    if chat.id in ACTIVE_RAIDS and ACTIVE_RAIDS[chat.id].get("active"):
        await update.message.reply_text("یک رید در این گروه فعال است!")
        return
    await update.message.reply_text(
        "🐉 <b>انتخاب رید گروهی (لول ۱۰۰+)</b>\nیک باس را انتخاب کن تا لابی ساخته شود:",
        parse_mode="HTML", reply_markup=group_raid_menu_kb()
    )

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📜 <b>راهنمای Solo Leveling</b>\n"
        "• هر لول‌آپ ۳ امتیاز ویژگی می‌دهد (هوش/استقامت/قدرت بدنی/مهارت).\n"
        "• دو نوع معجون داری: جان و مانا.\n"
        "• از گیت‌های معمولی سلاح دراپ می‌شود و در فروشگاه سلاح‌های افسانه‌ای گران‌قیمت هست.\n"
        "• ریدهای گروهی لول ۱۰۰+: در گروه دستور <code>/raid</code> را بزن.\n"
        "• بدون سقف لول!\n"
        "• لیدربورد: /top یا دکمه لیدربورد.\n"
        "• دستورها: /start /name /top /raid /reset /paysupport",
        parse_mode="HTML"
    )

async def reset_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = str(update.effective_user.id)
    SAVE_DATA[uid] = new_player(update.effective_user.first_name or "شکارچی")
    save_data()
    await update.message.reply_text("🔄 پیشرفتت کامل ریست شد! /start بزن.")
async def callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    u = query.from_user
    p = get_player(u.id, u.first_name or "شکارچی")
    data = query.data

    if data == "noop":
        return

    if data == "menu":
        if p["fight"]:
            await query.edit_message_text("⚠️ وسط نبردی! اول تمومش کن یا فرار کن.", reply_markup=fight_kb(p))
            return
        await query.edit_message_text(main_menu_text(p), parse_mode="HTML", reply_markup=main_menu_kb(p))
        return

    if data in ("status", "shadows"):
        await query.edit_message_text(status_text(p), parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 بازگشت", callback_data="menu")]]))
        return

    if data == "leaderboard":
        await query.edit_message_text(leaderboard_text(), parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 بازگشت", callback_data="menu")]]))
        return

    if data == "raid_info":
        await query.edit_message_text(raid_info_text(), parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 بازگشت", callback_data="menu")]]))
        return

    if data == "premium_menu":
        await premium_menu_handler(update, context)
        return

    if data == "buy_premium":
        await buy_premium_callback(update, context)
        return

    # ---------- ویژگی‌ها ----------
    if data == "stats_menu":
        await query.edit_message_text(stats_menu_text(p), parse_mode="HTML", reply_markup=stats_menu_kb(p))
        return

    if data.startswith("add_stat:"):
        stat_key = data.split(":")[1]
        if stat_key not in ("int", "end", "str", "skill"):
            return
        if p["stat_points"] <= 0:
            await query.answer("امتیاز ویژگی نداری! لول آپ کن.", show_alert=True)
            return
        p["stat_points"] -= 1
        p["stats"][stat_key] += 1
        if stat_key == "end":
            p["hp"] += 25
        elif stat_key == "int":
            p["mp"] += 15
        save_data()
        await query.edit_message_text(stats_menu_text(p), parse_mode="HTML", reply_markup=stats_menu_kb(p))
        return

    # ---------- فروشگاه ----------
    if data == "shop":
        await query.edit_message_text(shop_text(p), parse_mode="HTML", reply_markup=shop_kb(p))
        return

    if data == "buy_hp_pot":
        if p["gold"] < 80:
            await query.answer("طلا کافی نداری!", show_alert=True); return
        p["gold"] -= 80; p["hp_potions"] += 1; save_data()
        await query.edit_message_text(f"🧪 معجون جان خریدی! ({p['hp_potions']})\n\n" + shop_text(p),
            parse_mode="HTML", reply_markup=shop_kb(p))
        return

    if data == "buy_mp_pot":
        if p["gold"] < 70:
            await query.answer("طلا کافی نداری!", show_alert=True); return
        p["gold"] -= 70; p["mp_potions"] += 1; save_data()
        await query.edit_message_text(f"💧 معجون مانا خریدی! ({p['mp_potions']})\n\n" + shop_text(p),
            parse_mode="HTML", reply_markup=shop_kb(p))
        return

    if data == "up_def":
        if p["gold"] < 120:
            await query.answer("طلا کافی نداری!", show_alert=True); return
        p["gold"] -= 120; p["def"] += 2; save_data()
        await query.edit_message_text("🛡 دفاعت +۲ شد!\n\n" + shop_text(p),
            parse_mode="HTML", reply_markup=shop_kb(p))
        return

    if data == "up_hp":
        if p["gold"] < 120:
            await query.answer("طلا کافی نداری!", show_alert=True); return
        p["gold"] -= 120; p["max_hp"] += 30; p["hp"] += 30; save_data()
        await query.edit_message_text("❤️ حداکثر جان +۳۰ شد!\n\n" + shop_text(p),
            parse_mode="HTML", reply_markup=shop_kb(p))
        return

    if data == "up_mp":
        if p["gold"] < 100:
            await query.answer("طلا کافی نداری!", show_alert=True); return
        p["gold"] -= 100; p["max_mp"] += 15; p["mp"] += 15; save_data()
        await query.edit_message_text("💧 حداکثر مانا +۱۵ شد!\n\n" + shop_text(p),
            parse_mode="HTML", reply_markup=shop_kb(p))
        return

    if data.startswith("buy_wpn:"):
        wid = data.split(":")[1]
        w = next((x for x in SPECIAL_WEAPONS if x["id"] == wid), None)
        if not w: return
        if any(x["id"] == wid for x in p["weapons"]):
            await query.answer("این سلاح را داری!", show_alert=True); return
        if p["level"] < w["req_lv"]:
            await query.answer(f"نیاز لول {w['req_lv']}!", show_alert=True); return
        if p["gold"] < w["price"]:
            await query.answer("طلا کافی نداری!", show_alert=True); return
        p["gold"] -= w["price"]
        uid = f"sp_{wid}"
        p["weapons"].append({"uid": uid, "id": wid, "name": w["name"], "p_atk": w["p_atk"], "s_atk": w["s_atk"], "rarity": "افسانه‌ای", "tier": "S+"})
        p["equipped_weapon"] = uid
        save_data()
        await query.edit_message_text(f"🗡️✨ سلاح افسانه‌ای {w['name']} را خریدی و تجهیز کردی!\n{w['desc']}\n\n" + shop_text(p),
            parse_mode="HTML", reply_markup=shop_kb(p))
        return

    if data.startswith("buy_art:"):
        aid = data.split(":")[1]
        art = next((a for a in ARTIFACTS if a["id"] == aid), None)
        if not art: return
        if any(a["id"] == aid for a in p["artifacts"]):
            await query.answer("این آیتم را داری!", show_alert=True); return
        if p["level"] < art["req_lv"]:
            await query.answer(f"نیاز لول {art['req_lv']}!", show_alert=True); return
        if p["gold"] < art["price"]:
            await query.answer("طلا کافی نداری!", show_alert=True); return
        p["gold"] -= art["price"]; p["artifacts"].append(art)
        p["hp"] += art["hp"]; p["mp"] += art["mp"]; save_data()
        await query.edit_message_text(f"🗡️✨ {art['name']} خریدی!\n{art['desc']}\n\n" + shop_text(p),
            parse_mode="HTML", reply_markup=shop_kb(p))
        return

    # ---------- تمرین ----------
    if data == "train":
        now = time.time()
        if now - p.get("last_train", 0) < 30:
            rem = int(30 - (now - p.get("last_train", 0)))
            await query.answer(f"⏳ {rem} ثانیه دیگه!", show_alert=True); return
        p["last_train"] = now
        exp_g = int((40 + p["level"] * 10) * premium_mult(p))
        gold_g = int((30 + p["level"] * 6) * premium_mult(p))
        p["exp"] += exp_g; p["gold"] += gold_g
        lv_msg = check_level_up(p)
        p["hp"] = min(total_max_hp(p), p["hp"] + 20)
        p["mp"] = min(total_max_mp(p), p["mp"] + 15)
        save_data()
        msg = f"🏋️ تمرین انجام شد!\n+{exp_g} ✨ تجربه | +{gold_g} 💰 طلا"
        if lv_msg: msg += f"\n\n{lv_msg}"
        await query.edit_message_text(msg + "\n\n" + main_menu_text(p), parse_mode="HTML", reply_markup=main_menu_kb(p))
        return

    # ---------- گیت معمولی ----------
    if data == "enter_gate":
        if p["fight"]:
            await query.answer("تو داخل نبردی!", show_alert=True); return
        if p["hp"] < 20: p["hp"] = total_max_hp(p) // 2
        p["fight"] = spawn_enemy(p, 1); save_data()
        await query.edit_message_text("🌀 وارد گیت شدی!\n\n" + fight_text(p), parse_mode="HTML", reply_markup=fight_kb(p))
        return

    # ---------- باس خاص ----------
    if data == "special_menu":
        if p["fight"]:
            await query.answer("اول نبرد فعلی را تموم کن!", show_alert=True); return
        await query.edit_message_text(special_boss_text(p), parse_mode="HTML", reply_markup=special_boss_kb(p))
        return

    if data.startswith("sboss:"):
        bid = data.split(":")[1]
        b = next((x for x in SPECIAL_BOSSES if x["id"] == bid), None)
        if not b: return
        if p["level"] < b["req_lv"]:
            await query.answer(f"نیاز لول {b['req_lv']}!", show_alert=True); return
        if p["fight"]:
            await query.answer("تو داخل نبردی!", show_alert=True); return
        if p["hp"] < 25: p["hp"] = total_max_hp(p) // 2
        p["fight"] = spawn_special_boss(p, b); save_data()
        await query.edit_message_text(f"🔥 باس خاص ظاهر شد: {b['name']}!\n\n" + fight_text(p),
            parse_mode="HTML", reply_markup=fight_kb(p))
        return

    # ---------- PvP ----------
    if data == "pvp_menu":
        if p["fight"]:
            await query.answer("اول نبرد فعلی را تموم کن!", show_alert=True); return
        txt, others = pvp_menu_text(p, u.id)
        await query.edit_message_text(txt, parse_mode="HTML", reply_markup=pvp_menu_kb(others))
        return

    if data.startswith("pvp_f:") or data.startswith("pvp_r:"):
        mode, target_uid = data.split(":")
        if mode == "pvp_r" and time.time() - p.get("last_pvp", 0) < 60:
            rem = int(60 - (time.time() - p.get("last_pvp", 0)))
            await query.answer(f"⏳ کول‌داون: {rem} ثانیه!", show_alert=True); return
        if target_uid not in SAVE_DATA:
            await query.answer("بازیکن پیدا نشد!", show_alert=True); return
        target = SAVE_DATA[target_uid]
        if mode == "pvp_r" and time.time() < target.get("pvp_shield", 0):
            await query.answer("🛡 حریف سپر دارد!", show_alert=True); return
        winner, battle_log = simulate_pvp(p, target)
        is_real = (mode == "pvp_r")
        if winner == "attacker":
            exp_gain = int((60 + target["level"] * 10) * premium_mult(p))
            p["exp"] += exp_gain
            extra = f"🎉 بردی! +{exp_gain} EXP"
            if is_real:
                stolen_gold = max(10, int(target["gold"] * 0.12))
                target["gold"] -= stolen_gold; p["gold"] += stolen_gold
                stolen_pot = 0
                if target["hp_potions"] > 0:
                    target["hp_potions"] -= 1; p["hp_potions"] += 1; stolen_pot = 1
                p["last_pvp"] = time.time(); target["pvp_shield"] = time.time() + 120
                extra += f"\n💰 غارت: {stolen_gold} طلا" + (" | 🧪 ۱ معجون جان" if stolen_pot else "")
            lv_msg = check_level_up(p)
            if lv_msg: extra += "\n" + lv_msg
        else:
            extra = "💀 شکست خوردی!"
            if is_real:
                lost_gold = max(10, int(p["gold"] * 0.10))
                p["gold"] -= lost_gold; target["gold"] += lost_gold
                extra += f"\n-{lost_gold} طلا."
                p["pvp_shield"] = time.time() + 120
        save_data()
        msg = (f"⚔️ <b>نبرد {'واقعی 🔥' if is_real else 'دوستانه 🤝'}</b>\n"
               f"حریف: {target['name']} (Lv {target['level']})\n"
               f"━━━━━━━━━━━━━━━━━━\n{battle_log}\n━━━━━━━━━━━━━━━━━━\n{extra}")
        await query.edit_message_text(msg, parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 بازگشت", callback_data="menu")]]))
        return

    # ---------- Arise ----------
    if data == "arise_menu":
        if not is_arise_unlocked(p):
            await query.answer("فقط از لول ۵۰!", show_alert=True); return
        await query.edit_message_text(arise_menu_text(p), parse_mode="HTML", reply_markup=arise_menu_kb(p))
        return

    if data == "arise_clear":
        p["arise_squad"] = []; save_data()
        await query.edit_message_text(arise_menu_text(p), parse_mode="HTML", reply_markup=arise_menu_kb(p))
        return

    if data.startswith("arise_tog:"):
        idx = int(data.split(":")[1])
        if idx < 0 or idx >= len(p["defeated"]): return
        s = p["defeated"][idx]
        exists = any(x["name"] == s["name"] and x["atk"] == s["atk"] for x in p["arise_squad"])
        if exists:
            p["arise_squad"] = [x for x in p["arise_squad"] if not (x["name"] == s["name"] and x["atk"] == s["atk"])]
        else:
            if len(p["arise_squad"]) >= 5:
                await query.answer("حداکثر ۵ سایه!", show_alert=True); return
            p["arise_squad"].append(s)
        save_data()
        await query.edit_message_text(arise_menu_text(p), parse_mode="HTML", reply_markup=arise_menu_kb(p))
        return

    # ---------- مبارزه انفرادی ----------
        if data in ("f_atk", "f_skill", "f_hp_pot", "f_mp_pot", "f_flee", "f_arise"):
            f = p["fight"]
            if not f:
                await query.edit_message_text("نبردی نیست.", reply_markup=main_menu_kb(p)); return
            logs = []

            if data == "f_flee":
                if random.random() < 0.65:
                    p["fight"] = None; save_data()
                    await query.edit_message_text("🏃 فرار کردی!\n\n" + main_menu_text(p), parse_mode="HTML", reply_markup=main_menu_kb(p))
                    return
                else:
                    dmg = max(3, f["atk"] - int(total_def(p) * 0.5))
                    p["hp"] -= dmg; logs.append(f"❌ فرار ناموفق! {f['name']} {dmg} آسیب زد.")

            elif data == "f_atk":
                dmg = max(4, total_phys_atk(p) - random.randint(0, max(1, f["def"] // 2)))
                f["hp"] -= dmg; logs.append(f"⚔️ حمله فیزیکی: {dmg} آسیب.")

            elif data == "f_skill":
                if p["mp"] < 15:
                    await query.answer("مانا کافی نداری (۱۵ MP)!", show_alert=True); return
                p["mp"] -= 15
                dmg = int(total_skill_atk(p) * 1.8) + random.randint(3, 8)
                f["hp"] -= dmg; logs.append(f"🗡️ مهارت سایه: {dmg} آسیب سنگین!")

            elif data == "f_hp_pot":
                if p["hp_potions"] <= 0:
                    await query.answer("معجون جان نداری!", show_alert=True); return
                p["hp_potions"] -= 1
                heal = int(total_max_hp(p) * 0.55) + 30
                p["hp"] = min(total_max_hp(p), p["hp"] + heal)
                logs.append(f"🧪 معجون جان: +{heal} جان.")

            elif data == "f_mp_pot":
                if p["mp_potions"] <= 0:
                    await query.answer("معجون مانا نداری!", show_alert=True); return
                p["mp_potions"] -= 1
                rest = int(total_max_mp(p) * 0.55) + 20
                p["mp"] = min(total_max_mp(p), p["mp"] + rest)
                logs.append(f"💧 معجون مانا: +{rest} مانا.")

            elif data == "f_arise":
                if not is_arise_unlocked(p) or f.get("arise_used") or not p["arise_squad"]:
                    await query.answer("رستاخیز قابل استفاده نیست!", show_alert=True); return
                if p["mp"] < 25:
                    await query.answer("نیاز ۲۵ MP!", show_alert=True); return
                p["mp"] -= 25; f["arise_used"] = True
                sum_atk = sum(s["atk"] for s in p["arise_squad"])
                dmg = int((sum_atk * 2.2) + total_skill_atk(p) * 1.2)
                f["hp"] -= dmg
                heal = int(total_max_hp(p) * 0.15)
                p["hp"] = min(total_max_hp(p), p["hp"] + heal)
                names = "، ".join(s["name"] for s in p["arise_squad"])
                logs.append(f"👑🌑 <b>Arise!</b> ({names})\n⚔️ آسیب: {dmg} | ❤️ +{heal} جان")

            if f["hp"] > 0:
                edmg = max(2, f["atk"] - int(total_def(p) * 0.55) + random.randint(-1, 3))
                p["hp"] -= edmg; logs.append(f"💥 {f['name']} زد: {edmg} آسیب.")

            if p["hp"] <= 0:
                lost = int(p["gold"] * 0.12); p["gold"] -= lost
                p["hp"] = max(25, total_max_hp(p) // 2); p["fight"] = None; save_data()
                await query.edit_message_text(
                    "\n".join(logs) + f"\n\n💀 شکست خوردی! -{lost} طلا.",
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 منوی اصلی", callback_data="menu")]]))
                return

            if f["hp"] <= 0:
                p["kills"] += 1
                if f.get("is_special"):
                    exp_g = int((f["reward_exp"] + p["level"] * 15) * premium_mult(p))
                    gold_g = int((f["reward_gold"] + p["level"] * 10) * premium_mult(p))
                    p["special_kills"] += 1
                    boss_shadow = {"name": f"سایهٔ {f['name']}", "atk": f.get("shadow_atk", 30), "tier": f.get("tier", "A")}
                    p["defeated"].append(boss_shadow); p["defeated"] = p["defeated"][-30:]
                    p["exp"] += exp_g; p["gold"] += gold_g
                    logs.append(f"👑 باس نابود شد! +{exp_g} EXP | +{gold_g}💰")
                    logs.append(f"🌑 روح اضافه شد (⚔{boss_shadow['atk']})")
                else:
                    exp_g = int(((75 if f["is_boss"] else 30) + p["level"] * (15 if f["is_boss"] else 6)) * premium_mult(p))
                    gold_g = int(((160 if f["is_boss"] else 50) + p["level"] * (16 if f["is_boss"] else 5)) * premium_mult(p))
                    p["exp"] += exp_g; p["gold"] += gold_g
                    logs.append(f"🏆 {f['name']} شکست خورد! +{exp_g} EXP | +{gold_g}💰")
                    e_shadow = {"name": f"سایهٔ {f['name']}", "atk": max(3, int((6 if f["is_boss"] else 3) + p["level"] * 0.5)), "tier": "B" if f["is_boss"] else "D"}
                    p["defeated"].append(e_shadow); p["defeated"] = p["defeated"][-30:]
                    if random.random() < (0.65 if f["is_boss"] else 0.22):
                        idx_max = min(len(SHADOW_POOL) - 1, max(1, p["level"] // 10 + (2 if f["is_boss"] else 0)))
                        s = random.choice(SHADOW_POOL[:idx_max + 1])
                        p["shadows"].append(s)
                        logs.append(f"👥✨ سایه: {s['name']} (+{s['atk']} حمله)")
                    drop_chance = 0.35 if f["is_boss"] else 0.08
                    if random.random() < drop_chance:
                        rar = random.choice(["معمولی", "نادر", "کمیاب", "حماسی"])
                        rmult = {"معمولی": 1.0, "نادر": 1.4, "کمیاب": 1.9, "حماسی": 2.5}[rar]
                        wp = int((6 + p["level"] * 0.9) * rmult)
                        ws = int((5 + p["level"] * 0.8) * rmult)
                        wname = f"⚔️ سلاح {rar} {f['name']}"
                        _, equipped = give_weapon(p, wname, wp, ws, rar, "C")
                        logs.append(f"🎁 سلاح دراپ شد: {wname} (⚔{wp} | 🗡{ws})" + (" ✅ تجهیز شد!" if equipped else ""))

                lv_msg = check_level_up(p)
                if lv_msg: logs.append(lv_msg)

                if f.get("is_special"):
                    p["fight"] = None; save_data()
                    await query.edit_message_text("\n".join(logs) + "\n\n" + main_menu_text(p), parse_mode="HTML", reply_markup=main_menu_kb(p))
                    return

                if f["room"] < 4:
                    p["fight"] = spawn_enemy(p, f["room"] + 1); save_data()
                    await query.edit_message_text("\n".join(logs) + "\n\n🚪 اتاق بعدی!\n\n" + fight_text(p), parse_mode="HTML", reply_markup=fight_kb(p))
                    return
                else:
                    p["gates_cleared"] += 1; p["fight"] = None; save_data()
                    await query.edit_message_text("\n".join(logs) + "\n\n🎉 گیت پاکسازی شد!\n\n" + main_menu_text(p), parse_mode="HTML", reply_markup=main_menu_kb(p))
                    return

            save_data()
            await query.edit_message_text("\n".join(logs) + "\n\n" + fight_text(p), parse_mode="HTML", reply_markup=fight_kb(p))
            return

        # ---------- ریدهای گروهی ----------
        if data.startswith("gcreate:"):
            chat_id = query.message.chat_id
            if query.message.chat.type not in ("group", "supergroup"):
                await query.answer("فقط در گروه!", show_alert=True); return
            if chat_id in ACTIVE_RAIDS and ACTIVE_RAIDS[chat_id].get("active"):
                await query.answer("یک رید فعال است!", show_alert=True); return
            rid = data.split(":")[1]
            rdef = next((x for x in GROUP_RAIDS if x["id"] == rid), None)
            if not rdef: return
            if p["level"] < rdef["req_lv"]:
                await query.answer(f"نیاز لول {rdef['req_lv']}!", show_alert=True); return
            avg_lv = p["level"]
            scale = max(1.0, 1.0 + (avg_lv - rdef["req_lv"]) * 0.03)
            boss_hp = int(rdef["base_hp"] * scale)
            boss_atk = int(rdef["base_atk"] * (1 + (avg_lv - rdef["req_lv"]) * 0.015))
            raid = {
                "chat_id": chat_id,
                "raid_id": rdef["id"],
                "boss_name": rdef["name"],
                "boss_hp": boss_hp, "boss_max_hp": boss_hp,
                "boss_atk": boss_atk, "boss_def": rdef["def"],        "req_lv": rdef["req_lv"],
            "min_p": rdef["min_p"], "max_p": rdef["max_p"],
            "exp": rdef["exp"], "gold": rdef["gold"], "weapon_lv": rdef["weapon_lv"],
            "host": str(u.id),
            "members": {
                str(u.id): {"name": p["name"], "level": p["level"], "last_action": 0}
            },
            "active": False,
            "lobby": True,
            "dead": set(),
            "finished": False,
        }
        ACTIVE_RAIDS[chat_id] = raid
        await query.edit_message_text(raid_lobby_text(raid), parse_mode="HTML", reply_markup=raid_lobby_kb(chat_id))
        return

    if data.startswith("gjoin:"):
        chat_id = int(data.split(":")[1])
        raid = ACTIVE_RAIDS.get(chat_id)
        if not raid or not raid.get("lobby"):
            await query.answer("لابی فعال نیست!", show_alert=True); return
        if p["level"] < raid["req_lv"]:
            await query.answer(f"نیاز لول {raid['req_lv']}!", show_alert=True); return
        uid = str(u.id)
        if uid in raid["members"]:
            await query.answer("شما از قبل عضو هستید!", show_alert=True); return
        if len(raid["members"]) >= raid["max_p"]:
            await query.answer("ظرفیت لابی پر است!", show_alert=True); return
        raid["members"][uid] = {"name": p["name"], "level": p["level"], "last_action": 0}
        await query.edit_message_text(raid_lobby_text(raid), parse_mode="HTML", reply_markup=raid_lobby_kb(chat_id))
        return

    if data.startswith("gstart:"):
        chat_id = int(data.split(":")[1])
        raid = ACTIVE_RAIDS.get(chat_id)
        if not raid or not raid.get("lobby"):
            await query.answer("لابی فعال نیست!", show_alert=True); return
        if str(u.id) != raid["host"]:
            await query.answer("فقط سازنده می‌تواند شروع کند!", show_alert=True); return
        if len(raid["members"]) < raid["min_p"]:
            await query.answer(f"حداقل {raid['min_p']} نفر لازم است!", show_alert=True); return
        raid["lobby"] = False
        raid["active"] = True
        raid["dead"] = set()
        await query.edit_message_text(raid_fight_text(raid), parse_mode="HTML", reply_markup=raid_fight_kb(chat_id))
        return

    if data.startswith("gcancel:"):
        chat_id = int(data.split(":")[1])
        raid = ACTIVE_RAIDS.get(chat_id)
        if not raid:
            await query.answer("ریدی نیست!", show_alert=True); return
        if raid["host"] != str(u.id) and not raid["active"]:
            await query.answer("فقط سازنده!", show_alert=True); return
        ACTIVE_RAIDS.pop(chat_id, None)
        await query.edit_message_text("❌ رید گروهی لغو شد.")
        return
        if data.startswith(("gratk:", "grskl:", "grhp:", "grmp:")):
            chat_id = int(data.split(":")[1])
            raid = ACTIVE_RAIDS.get(chat_id)
            if not raid or not raid.get("active") or raid.get("finished"):
                await query.answer("نبردی در جریان نیست!", show_alert=True); return
            uid = str(u.id)
            if uid not in raid["members"]:
                await query.answer("شما عضو این رید نیستید!", show_alert=True); return
            if uid in raid["dead"] and not data.startswith(("grhp:", "grmp:")):
                await query.answer("💀 شما ناک‌داون شده‌اید! از معجون جان استفاده کنید.", show_alert=True); return
            now = time.time()
            if now - raid["members"][uid].get("last_action", 0) < 2:
                await query.answer("⏳ ۲ ثانیه صبر کن!", show_alert=True); return

            logs = []
            if data.startswith("gratk:"):
                dmg = max(20, int(total_phys_atk(p) * random.uniform(0.9, 1.15)) - raid["boss_def"])
                raid["boss_hp"] -= dmg
                logs.append(f"⚔️ {p['name']} حمله فیزیکی زد: {dmg} آسیب!")
                raid["members"][uid]["last_action"] = now

            elif data.startswith("grskl:"):
                if p["mp"] < 15:
                    await query.answer("مانا کافی نداری (۱۵ MP)!", show_alert=True); return
                p["mp"] -= 15
                dmg = max(30, int(total_skill_atk(p) * 1.85 * random.uniform(0.9, 1.15)) - raid["boss_def"])
                raid["boss_hp"] -= dmg
                logs.append(f"🗡️ {p['name']} مهارت زد: {dmg} آسیب سنگین!")
                raid["members"][uid]["last_action"] = now

            elif data.startswith("grhp:"):
                if p["hp_potions"] <= 0:
                    await query.answer("معجون جان نداری!", show_alert=True); return
                p["hp_potions"] -= 1
                heal = int(total_max_hp(p) * 0.55) + 40
                p["hp"] = min(total_max_hp(p), p["hp"] + heal)
                raid["dead"].discard(uid)
                logs.append(f"🧪 {p['name']} معجون جان خورد: +{heal} جان")
                raid["members"][uid]["last_action"] = now

            elif data.startswith("grmp:"):
                if p["mp_potions"] <= 0:
                    await query.answer("معجون مانا نداری!", show_alert=True); return
                p["mp_potions"] -= 1
                rest = int(total_max_mp(p) * 0.55) + 25
                p["mp"] = min(total_max_mp(p), p["mp"] + rest)
                logs.append(f"💧 {p['name']} معجون مانا خورد: +{rest} مانا.")
                raid["members"][uid]["last_action"] = now

            if raid["boss_hp"] > 0 and not data.startswith(("grhp:", "grmp:")):
                edmg = max(15, raid["boss_atk"] - int(total_def(p) * 0.6) + random.randint(-10, 30))
                p["hp"] -= edmg
                logs.append(f"💥 باس زد به {p['name']}: {edmg} آسیب!")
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
                    mp = SAVE_DATA.get(m_uid)
                    if not mp:
                        continue
                    ex = int((raid["exp"] + m_info["level"] * 100) * premium_mult(mp))
                    gd = int((raid["gold"] + m_info["level"] * 80) * premium_mult(mp))
                    mp["exp"] += ex; mp["gold"] += gd
                    mp["special_kills"] += 1
                    wp = int((20 + raid["weapon_lv"] * 2.2) * random.uniform(1.0, 1.5))
                    ws = int((18 + raid["weapon_lv"] * 2.0) * random.uniform(1.0, 1.5))
                    _, eq = give_weapon(mp, f"🐉 سلاح رید {raid['boss_name']}", wp, ws, "رید-حماسی", "S")
                    lv_m = check_level_up(mp)
                    reward_lines.append(f"🎁 {m_info['name']}: +{ex}EXP, +{gd}💰, سلاح(⚔{wp}|🗡{ws})" + (" ✅" if eq else ""))
                    if lv_m:
                        reward_lines.append("   " + lv_m.replace("\n", " | "))
                save_data()
                await query.edit_message_text(
                    "\n".join(logs) + f"\n\n🎉🎉 <b>باس رید {raid['boss_name']} شکست خورد!</b>\n"
                    "━━━━━━━━━━━━━━━━━━\n" + "\n".join(reward_lines),
                    parse_mode="HTML"
                )
                return

            if len(raid["dead"]) >= len(raid["members"]):
                raid["active"] = False
                raid["finished"] = True
                save_data()
                await query.edit_message_text(
                    "\n".join(logs) + "\n\n💀 تمام اعضا ناک‌داون شدند! رید شکست خورد.",
                    parse_mode="HTML"
                )
                return

            save_data()
            await query.edit_message_text(
                "\n".join(logs[-8:]) + "\n\n" + raid_fight_text(raid),
                parse_mode="HTML", reply_markup=raid_fight_kb(chat_id)
            )
            return

def main():
    load_data()
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("name", name_cmd))
    app.add_handler(CommandHandler("top", top_cmd))
    app.add_handler(CommandHandler("raid", raid_cmd))
    app.add_handler(CommandHandler("reset", reset_cmd))
    app.add_handler(CommandHandler("paysupport", paysupport_cmd))
    app.add_handler(PreCheckoutQueryHandler(precheckout_callback))
    app.add_handler(MessageHandler(filters.SUCCESSFUL_PAYMENT, successful_payment_callback))
    app.add_handler(CallbackQueryHandler(callback_handler))
    print("Solo Leveling Bot (Ultimate Edition) روشن شد...")
    app.run_polling()

if __name__ == "__main__":
    main()
