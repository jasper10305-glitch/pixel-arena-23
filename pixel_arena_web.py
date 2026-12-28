#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PIXEL ARENA 23+ (Python 網頁多人伺服器版)
====================================================================
特色：
  1. 完全使用 Python 內建標準函式庫（零 pip install，直接就能跑！）
  2. 所有遊戲核心運算（60 FPS 物理、23+ AI、7 大專屬武器、雙重 3.0s 護盾、
     場上唯一 1 顆英雄變身器、隱藏角色「電腦老師!」與 Python 隨堂考定身）
     全部由 Python 後端權威模擬，透過純 Python WebSocket (RFC 6455) 即時同步。
  3. 啟動後自動開啟瀏覽器，朋友只要在瀏覽器輸入螢幕顯示的網址
     （例如 http://你的區網IP:8080）免安裝任何軟體就能立刻進房同樂！

執行方式：
    python pixel_arena_web.py
    python pixel_arena_web.py --port 8080 --no-browser
"""

import argparse
import asyncio
import base64
import hashlib
import json
import math
import random
import socket
import struct
import time
import webbrowser

# =============================================================================
# 1. 遊戲常數、角色設定、地圖與 Python 隨堂考題庫
# =============================================================================
WORLD_SIZE = 2400
WALL_T = 40
PLAYER_R = 14
MAX_PLAYERS = 32
MIN_AI_FILL = 23

SPAWN_SHIELD_SEC = 3.0   # 復活護盾：3.0s，開火即解除
ITEM_SHIELD_SEC = 3.0    # 戰鬥護盾道具：3.0s，攻擊保留
SPEED_BOOST_SEC = 5.0    # 疾風加速道具：5.0s
HERO_DUR_SEC = 10.0      # 英雄變身持續時間：10.0s
HERO_HP = 500            # 柯爾特 & Ado 藍薔薇覺醒血量：500
RESPAWN_SEC = 2.5
PICKUP_RESPAWN = 15.0

BASE_SPEED = 225.0
BOOST_MULT = 1.45
DASH_SPEED = 650.0
DASH_DUR = 0.16
DASH_CD = 1.8

BURN_DURATION = 3.0      # 星界法師燃燒 3 秒，每 0.5s 2.5 傷，共 15 傷
BURN_INTERVAL = 0.5
BURN_TICK_DMG = 2.5
BELL_BLAST_R = 92.0      # 喵星突擊鈴鐺爆炸半徑
TEACHER_SKILL_R = 340.0  # 電腦老師 [E] 全體隨堂考半徑
TEACHER_SKILL_CD = 8.0   # 電腦老師 [E] 全體隨堂考冷卻

TEACHER_SECRET_NAME = "電腦老師!"

CHAR_LIST = [
    {
        "id": "agent", "name": "標準特工", "hp": 100, "fireCd": 1.0, "dmg": 20,
        "speedMult": 1.0, "weapon": "標準脈衝彈", "defaultColor": "#38bdf8",
        "desc": "均衡型特工：血量 100、攻速 1.0s、傷害 20、移速 1.0x。"
    },
    {
        "id": "ninja", "name": "暗影忍者", "hp": 90, "fireCd": 0.5, "dmg": 10,
        "speedMult": 1.5, "weapon": "手裏劍", "defaultColor": "#a78bfa",
        "desc": "超高機動刺客：血量 90、移速 1.5x，每 0.5s 擲出旋轉四刃手裏劍。"
    },
    {
        "id": "knight", "name": "鐵血騎士", "hp": 120, "fireCd": 2.0, "dmg": 40,
        "speedMult": 0.9, "weapon": "飛行寶劍", "defaultColor": "#facc15",
        "desc": "重甲高爆發：血量 120、每 2.0s 斬出重型飛行寶劍，單發 40 傷害。"
    },
    {
        "id": "mecha", "name": "賽博機甲", "hp": 150, "fireCd": 0.1, "dmg": 2,
        "speedMult": 0.9, "weapon": "雙軌交替激光", "defaultColor": "#22d3ee",
        "desc": "重裝壓制：血量 150、0.1s 極速射擊，左先 1 發、右 1 發雙軌交替激光！"
    },
    {
        "id": "mage", "name": "星界法師", "hp": 90, "fireCd": 1.0, "dmg": 20,
        "speedMult": 1.0, "weapon": "燃燒火球", "defaultColor": "#fb923c",
        "desc": "發射火球造成 20 傷害，命中後使敵人持續燃燒 3 秒（共 15 傷）。"
    },
    {
        "id": "cat", "name": "喵星突擊", "hp": 100, "fireCd": 1.1, "dmg": 20,
        "speedMult": 1.2, "weapon": "爆炸鈴鐺", "defaultColor": "#f472b6",
        "desc": "敏捷爆破手：移速 1.2x，發射金色鈴鐺碰到敵人立刻引爆範圍爆炸！"
    },
    {
        "id": "ado", "name": "歌姬·藍薔薇", "hp": 100, "fireCd": 0.5, "dmg": 10,
        "speedMult": 1.1, "weapon": "穿透聲波 (2x射程)", "defaultColor": "#2563eb",
        "desc": "1/12 圓（30°）電光藍聲波（2倍射程 640px），可穿透牆壁與敵人！"
    },
    {
        "id": "teacher", "name": "電腦老師", "hp": 999, "fireCd": 0.8, "dmg": 0,
        "speedMult": 1.15, "weapon": "Python 隨堂考 (0傷)", "defaultColor": "#22c55e",
        "hidden": True,
        "desc": "【隱藏角色】永遠無敵、傷害 0。命中定身答 Python 題；按 [E] 發動全體隨堂考！"
    }
]
CHAR_MAP = {c["id"]: c for c in CHAR_LIST}
PUBLIC_CHARS = [c for c in CHAR_LIST if not c.get("hidden")]

ACC_IDS = ["none", "crown", "halo", "shades", "horns", "rose"]

BOT_NAMES = [
    "夜隼", "星芒", "幻影07", "赤焰", "冰刃", "像素獵手", "雷霆", "青龍",
    "銀狐", "蒼穹", "零號機", "白狼", "影舞", "霜雪", "流星", "黑豹",
    "熾羽", "紫電", "鐵衛", "疾風", "琥珀", "緋紅", "北極星", "幽靈",
    "破曉", "暮光", "烈陽", "深海", "霓虹", "玄武", "朱雀", "鷹眼"
]

PYTHON_QUIZZES = [
    {"q": "以下 Python 程式碼的輸出結果是什麼？", "code": "print(2 ** 3)", "opts": ["6", "8", "9", "23"], "ans": 1},
    {"q": "以下 Python 程式碼的輸出結果是什麼？", "code": "print(7 // 2)", "opts": ["3.5", "3", "4", "1"], "ans": 1},
    {"q": "以下 Python 程式碼的輸出結果是什麼？", "code": "print(10 % 3)", "opts": ["3", "0", "1", "3.33"], "ans": 2},
    {"q": "以下 Python 程式碼的輸出結果是什麼？", "code": 'print(len("Python"))', "opts": ["5", "6", "7", "Error"], "ans": 1},
    {"q": "以下 Python 程式碼的輸出結果是什麼？", "code": 'print("Hi" * 3)', "opts": ["Hi3", "HiHiHi", "Hi Hi Hi", "Error"], "ans": 1},
    {"q": "以下 Python 程式碼的輸出結果是什麼？", "code": "a = [10, 20, 30]\nprint(a[-1])", "opts": ["10", "20", "30", "Error"], "ans": 2},
    {"q": "以下 Python 程式碼的輸出結果是什麼？", "code": 's = "ABCDEF"\nprint(s[1:4])', "opts": ["ABC", "BCD", "BCDE", "CDE"], "ans": 1},
    {"q": "在 Python 中，定義函式要使用哪個關鍵字？", "code": '___ hello():\n    print("Hi")', "opts": ["func", "function", "def", "fn"], "ans": 2},
    {"q": "以下 Python 程式碼的輸出結果是什麼？", "code": "print(type(3.14).__name__)", "opts": ["int", "float", "str", "double"], "ans": 1},
    {"q": "以下 Python 程式碼的輸出結果是什麼？", "code": "print(list(range(3)))", "opts": ["[1, 2, 3]", "[0, 1, 2]", "[0, 1, 2, 3]", "(0, 1, 2)"], "ans": 1},
    {"q": "以下 Python 程式碼的輸出結果是什麼？", "code": "print(bool(0))", "opts": ["True", "False", "0", "None"], "ans": 1},
    {"q": "以下 Python 程式碼的輸出結果是什麼？", "code": "x = [1, 2]\nx.append(3)\nprint(len(x))", "opts": ["2", "3", "4", "Error"], "ans": 1},
    {"q": "以下 Python 程式碼的輸出結果是什麼？", "code": 'print("1" + "2")', "opts": ["3", "12", "1 2", "Error"], "ans": 1},
    {"q": "在 Python 中，單行註解應該使用哪個符號開頭？", "code": "___ 這是註解", "opts": ["//", "#", "--", "/*"], "ans": 1},
    {"q": "以下 Python 程式碼的輸出結果是什麼？", "code": 'd = {"a": 1, "b": 2}\nprint(d["b"])', "opts": ['"b"', "1", "2", "KeyError"], "ans": 2},
    {"q": "以下 Python 程式碼的輸出結果是什麼？", "code": "print(True and False)", "opts": ["True", "False", "1", "None"], "ans": 1},
    {"q": "以下 Python 程式碼的輸出結果是什麼？", "code": "print(sum([1, 2, 3, 4]))", "opts": ["9", "10", "11", "4"], "ans": 1},
    {"q": "以下 Python 程式碼的輸出結果是什麼？", "code": 'print(int("5") + 3)', "opts": ["53", "8", "Error", "5.3"], "ans": 1}
]

WALLS = [
    {"x": 0, "y": 0, "w": WORLD_SIZE, "h": WALL_T, "t": "stone"},
    {"x": 0, "y": WORLD_SIZE - WALL_T, "w": WORLD_SIZE, "h": WALL_T, "t": "stone"},
    {"x": 0, "y": WALL_T, "w": WALL_T, "h": WORLD_SIZE - WALL_T * 2, "t": "stone"},
    {"x": WORLD_SIZE - WALL_T, "y": WALL_T, "w": WALL_T, "h": WORLD_SIZE - WALL_T * 2, "t": "stone"},
    {"x": 980, "y": 980, "w": 120, "h": 40, "t": "stone"},
    {"x": 980, "y": 1020, "w": 40, "h": 80, "t": "stone"},
    {"x": 1300, "y": 980, "w": 120, "h": 40, "t": "stone"},
    {"x": 1380, "y": 1020, "w": 40, "h": 80, "t": "stone"},
    {"x": 980, "y": 1380, "w": 120, "h": 40, "t": "stone"},
    {"x": 980, "y": 1300, "w": 40, "h": 80, "t": "stone"},
    {"x": 1300, "y": 1380, "w": 120, "h": 40, "t": "stone"},
    {"x": 1380, "y": 1300, "w": 40, "h": 80, "t": "stone"},
    {"x": 340, "y": 340, "w": 240, "h": 40, "t": "stone"},
    {"x": 340, "y": 380, "w": 40, "h": 180, "t": "stone"},
    {"x": 1820, "y": 340, "w": 240, "h": 40, "t": "stone"},
    {"x": 2020, "y": 380, "w": 40, "h": 180, "t": "stone"},
    {"x": 340, "y": 2020, "w": 240, "h": 40, "t": "stone"},
    {"x": 340, "y": 1840, "w": 40, "h": 180, "t": "stone"},
    {"x": 1820, "y": 2020, "w": 240, "h": 40, "t": "stone"},
    {"x": 2020, "y": 1840, "w": 40, "h": 180, "t": "stone"},
    {"x": 1120, "y": 520, "w": 160, "h": 44, "t": "wood"},
    {"x": 1120, "y": 1836, "w": 160, "h": 44, "t": "wood"},
    {"x": 520, "y": 1120, "w": 44, "h": 160, "t": "wood"},
    {"x": 1836, "y": 1120, "w": 44, "h": 160, "t": "wood"},
    {"x": 680, "y": 680, "w": 80, "h": 80, "t": "wood"},
    {"x": 1640, "y": 680, "w": 80, "h": 80, "t": "wood"},
    {"x": 680, "y": 1640, "w": 80, "h": 80, "t": "wood"},
    {"x": 1640, "y": 1640, "w": 80, "h": 80, "t": "wood"},
    {"x": 780, "y": 360, "w": 120, "h": 40, "t": "wood"},
    {"x": 1500, "y": 360, "w": 120, "h": 40, "t": "wood"},
    {"x": 780, "y": 2000, "w": 120, "h": 40, "t": "wood"},
    {"x": 1500, "y": 2000, "w": 120, "h": 40, "t": "wood"},
    {"x": 360, "y": 780, "w": 40, "h": 120, "t": "wood"},
    {"x": 360, "y": 1500, "w": 40, "h": 120, "t": "wood"},
    {"x": 2000, "y": 780, "w": 40, "h": 120, "t": "wood"},
    {"x": 2000, "y": 1500, "w": 40, "h": 120, "t": "wood"}
]

SPAWNS = [
    (180, 180), (1200, 180), (2220, 180), (2220, 1200),
    (2220, 2220), (1200, 2220), (180, 2220), (180, 1200),
    (620, 220), (1780, 220), (2180, 660), (2180, 1740),
    (1780, 2180), (620, 2180), (220, 1740), (220, 660),
    (840, 640), (1560, 640), (1760, 840), (1760, 1560),
    (1560, 1760), (840, 1760), (640, 1560), (640, 840)
]

# 唯一 1 顆英雄變身器的 4 個中央出口候選點
HERO_SPAWN_PTS = [(1200, 950), (1200, 1450), (950, 1200), (1450, 1200)]

PICKUP_DEFS = [
    (1200, 1200, "shield"), (1200, 740, "shield"), (1200, 1660, "shield"),
    (740, 1200, "shield"), (1660, 1200, "shield"),
    (460, 460, "med"), (1940, 460, "med"), (460, 1940, "med"), (1940, 1940, "med"),
    (900, 900, "med"), (1500, 900, "med"), (900, 1500, "med"), (1500, 1500, "med"),
    (1200, 320, "speed"), (1200, 2080, "speed"), (320, 1200, "speed"), (2080, 1200, "speed"),
    (1200, 950, "hero")  # 場上至多 1 個英雄變身器
]


def clamp(v, a, b):
    return a if v < a else (b if v > b else v)


def angle_diff(a, b):
    d = a - b
    while d > math.pi:
        d -= math.pi * 2
    while d < -math.pi:
        d += math.pi * 2
    return d


def is_teacher_name(name):
    return str(name or "").strip() == TEACHER_SECRET_NAME


def get_local_ip():
    """取得本機區網 IP，方便直接印給朋友連線。"""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


# =============================================================================
# 2. 純 Python RFC 6455 WebSocket 編解碼工具（免外部套件）
# =============================================================================
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def ws_make_accept(key: str) -> str:
    digest = hashlib.sha1((key.strip() + WS_GUID).encode("utf-8")).digest()
    return base64.b64encode(digest).decode("ascii")


def ws_encode_frame(payload: bytes, opcode: int = 0x1) -> bytes:
    """將資料封裝成未遮罩的 Server->Client WebSocket Frame。"""
    n = len(payload)
    first = 0x80 | (opcode & 0x0F)
    if n < 126:
        header = struct.pack("!BB", first, n)
    elif n < 65536:
        header = struct.pack("!BBH", first, 126, n)
    else:
        header = struct.pack("!BBQ", first, 127, n)
    return header + payload


def ws_encode_text(text: str) -> bytes:
    return ws_encode_frame(text.encode("utf-8"), 0x1)


async def ws_read_message(reader: asyncio.StreamReader):
    """讀取一個完整的 WebSocket 訊息，回傳 (opcode, bytes)；斷線回傳 (None, b'')。"""
    fragments = []
    msg_opcode = None
    while True:
        try:
            hdr = await reader.readexactly(2)
        except (asyncio.IncompleteReadError, ConnectionError, OSError):
            return None, b""

        b1, b2 = hdr[0], hdr[1]
        fin = (b1 & 0x80) != 0
        opcode = b1 & 0x0F
        masked = (b2 & 0x80) != 0
        length = b2 & 0x7F

        try:
            if length == 126:
                length = struct.unpack("!H", await reader.readexactly(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", await reader.readexactly(8))[0]
            if length > 524288:  # 防止惡意超大封包
                return None, b""
            mask = await reader.readexactly(4) if masked else b""
            data = await reader.readexactly(length) if length > 0 else b""
        except (asyncio.IncompleteReadError, ConnectionError, OSError):
            return None, b""

        if masked and data:
            data = bytes(b ^ mask[i & 3] for i, b in enumerate(data))

        if opcode in (0x8, 0x9, 0xA):  # 控制幀（Close / Ping / Pong）
            return opcode, data

        if opcode != 0x0:
            msg_opcode = opcode
        fragments.append(data)
        if fin:
            return msg_opcode or 0x1, b"".join(fragments)


# =============================================================================
# 3. Python 權威遊戲引擎（60 FPS 模擬 + 20Hz 快照廣播）
# =============================================================================
class PythonWebArenaEngine:
    def __init__(self):
        self.ai_fill = True
        self.bot_seq = 1
        self.kf_seq = 1
        self.entities = []
        self.bullets = []
        self.waves = []
        self.pickups = [
            {"id": i, "x": float(x), "y": float(y), "type": t, "active": True, "respawn": 0.0}
            for i, (x, y, t) in enumerate(PICKUP_DEFS)
        ]
        for p in self.pickups:
            if p["type"] == "hero":
                self._relocate_hero_pickup(p)

        self.kill_feed = []
        self.pending_events = []
        # cid -> {"writer": StreamWriter, "entity_id": str|None, "input": dict}
        self.clients = {}
        self._cid_seq = 1
        self._reconcile_bots()

    # -------------------- 碰撞與實體工具 --------------------
    @staticmethod
    def _circle_hits_wall(cx, cy, r, w):
        nx = clamp(cx, w["x"], w["x"] + w["w"])
        ny = clamp(cy, w["y"], w["y"] + w["h"])
        dx = cx - nx
        dy = cy - ny
        return dx * dx + dy * dy < r * r

    @staticmethod
    def _point_in_wall(px, py, pad=0.0):
        for w in WALLS:
            if w["x"] - pad <= px <= w["x"] + w["w"] + pad and w["y"] - pad <= py <= w["y"] + w["h"] + pad:
                return True
        return False

    @staticmethod
    def _resolve_wall_collisions(e):
        for w in WALLS:
            nx = clamp(e["x"], w["x"], w["x"] + w["w"])
            ny = clamp(e["y"], w["y"], w["y"] + w["h"])
            dx = e["x"] - nx
            dy = e["y"] - ny
            d2 = dx * dx + dy * dy
            if d2 < PLAYER_R * PLAYER_R:
                if d2 > 0.0001:
                    d = math.sqrt(d2)
                    push = PLAYER_R - d
                    e["x"] += (dx / d) * push
                    e["y"] += (dy / d) * push
                else:
                    left = abs(e["x"] - w["x"])
                    right = abs(w["x"] + w["w"] - e["x"])
                    top = abs(e["y"] - w["y"])
                    bot = abs(w["y"] + w["h"] - e["y"])
                    m = min(left, right, top, bot)
                    if m == left:
                        e["x"] = w["x"] - PLAYER_R
                    elif m == right:
                        e["x"] = w["x"] + w["w"] + PLAYER_R
                    elif m == top:
                        e["y"] = w["y"] - PLAYER_R
                    else:
                        e["y"] = w["y"] + w["h"] + PLAYER_R
        e["x"] = clamp(e["x"], WALL_T + PLAYER_R, WORLD_SIZE - WALL_T - PLAYER_R)
        e["y"] = clamp(e["y"], WALL_T + PLAYER_R, WORLD_SIZE - WALL_T - PLAYER_R)

    @staticmethod
    def _is_teacher(e):
        return bool(e and e.get("skin", {}).get("body") == "teacher")

    @staticmethod
    def _relocate_hero_pickup(p):
        p["x"], p["y"] = random.choice(HERO_SPAWN_PTS)

    def _pick_safe_spawn(self):
        best = random.choice(SPAWNS)
        best_dist = -1.0
        for _ in range(8):
            sx, sy = random.choice(SPAWNS)
            min_d = 99999.0
            for e in self.entities:
                if not e["alive"]:
                    continue
                d = math.hypot(e["x"] - sx, e["y"] - sy)
                if d < min_d:
                    min_d = d
            if min_d > best_dist:
                best_dist = min_d
                best = (sx, sy)
        return best[0] + random.uniform(-18, 18), best[1] + random.uniform(-18, 18)

    def _get_fire_cd(self, e):
        if self._is_teacher(e):
            return CHAR_MAP["teacher"]["fireCd"]
        if e["heroId"] == "colt":
            return 0.2
        if e["heroId"] == "ado_awake":
            return 0.5
        return CHAR_MAP.get(e["skin"]["body"], CHAR_MAP["agent"])["fireCd"]

    def _get_speed_mult(self, e):
        if self._is_teacher(e):
            return CHAR_MAP["teacher"]["speedMult"]
        if e["heroId"] == "colt":
            return 1.2
        return CHAR_MAP.get(e["skin"]["body"], CHAR_MAP["agent"])["speedMult"]

    def _create_entity(self, eid, name, is_bot, skin):
        sx, sy = self._pick_safe_spawn()
        body = (skin.get("body") if isinstance(skin, dict) else "agent") or "agent"
        if body not in CHAR_MAP:
            body = "agent"
        # 後端權威防護：AI 或非「電腦老師!」暱稱絕不可使用電腦老師
        if body == "teacher" and (is_bot or not is_teacher_name(name)):
            body = "agent"
        cdef = CHAR_MAP[body]
        acc = (skin.get("acc") if isinstance(skin, dict) else "none") or "none"
        if acc not in ACC_IDS:
            acc = "none"
        final_skin = {
            "body": body,
            "color": (skin.get("color") if isinstance(skin, dict) else None) or cdef["defaultColor"],
            "acc": acc
        }
        return {
            "id": eid,
            "name": str(name or "特工")[:12],
            "isBot": bool(is_bot),
            "skin": final_skin,
            "color": final_skin["color"],
            "x": sx, "y": sy, "aim": random.uniform(0, math.pi * 2),
            "hp": float(cdef["hp"]), "maxHp": float(cdef["hp"]), "alive": True,
            "respawn": 0.0, "kills": 0, "deaths": 0, "lastKiller": "",
            "fireCd": 0.0, "dashCd": 0.0, "dashTimer": 0.0, "dashDx": 0.0, "dashDy": 0.0,
            "skillCd": 0.0,
            "spawnShield": SPAWN_SHIELD_SEC, "itemShield": 0.0, "speedBoost": 0.0,
            "heroId": "", "heroTimer": 0.0,
            "burnTimer": 0.0, "burnTick": 0.0, "burnById": "", "burnByName": "",
            "quizLocked": False, "quizTimer": 0.0, "quizImmune": 0.0, "quizRetries": 0,
            "gunSide": 0, "hitFlash": 0.0, "walkPhase": random.uniform(0, 10),
            "aiDirX": math.cos(random.uniform(0, math.pi * 2)),
            "aiDirY": math.sin(random.uniform(0, math.pi * 2)),
            "aiTurn": random.uniform(0.6, 2.2),
            "aiStrafe": 1 if random.random() < 0.5 else -1
        }

    def _apply_skin(self, e, skin, keep_ratio=True):
        if not isinstance(skin, dict):
            return
        body = skin.get("body", "agent")
        if body not in CHAR_MAP or (body == "teacher" and (e["isBot"] or not is_teacher_name(e["name"]))):
            body = "agent"
        cdef = CHAR_MAP[body]
        acc = skin.get("acc", "none")
        if acc not in ACC_IDS:
            acc = "none"
        ratio = clamp(e["hp"] / max(1.0, e["maxHp"]), 0.0, 1.0)
        e["skin"] = {"body": body, "color": skin.get("color") or cdef["defaultColor"], "acc": acc}
        e["color"] = e["skin"]["color"]
        if body == "teacher":
            e["burnTimer"] = 0.0
            e["heroId"] = ""
            e["heroTimer"] = 0.0
            e["maxHp"] = float(cdef["hp"])
            e["hp"] = float(cdef["hp"])
        elif not e["heroId"]:
            e["maxHp"] = float(cdef["hp"])
            e["hp"] = max(1.0, round(cdef["hp"] * ratio)) if keep_ratio else float(cdef["hp"])
        if not e["alive"]:
            e["hp"] = 0.0

    def _add_bot(self, force_ado=False):
        idx = self.bot_seq
        self.bot_seq += 1
        base = "藍薔薇歌姬" if force_ado else BOT_NAMES[(idx - 1) % len(BOT_NAMES)]
        suffix = str(idx) if (not force_ado and idx > len(BOT_NAMES)) else ""
        cdef = CHAR_MAP["ado"] if force_ado else PUBLIC_CHARS[idx % len(PUBLIC_CHARS)]
        acc = "rose" if force_ado else (random.choice(ACC_IDS[1:]) if random.random() < 0.45 else "none")
        bot = self._create_entity(
            f"bot_{idx}", base + suffix, True,
            {"body": cdef["id"], "color": "#2563eb" if force_ado else cdef["defaultColor"], "acc": acc}
        )
        self.entities.append(bot)
        return bot

    def _reconcile_bots(self):
        humans = [e for e in self.entities if not e["isBot"]]
        bots = [e for e in self.entities if e["isBot"]]
        target = max(0, MIN_AI_FILL - len(humans)) if self.ai_fill else 0
        has_ado = any(b["skin"]["body"] == "ado" for b in bots)
        while len(bots) < target and len(self.entities) < MAX_PLAYERS:
            bots.append(self._add_bot(force_ado=(not has_ado and len(bots) == 0)))
            has_ado = True
        while len(bots) > target:
            rem = bots.pop()
            if rem in self.entities:
                self.entities.remove(rem)

    def _emit_event(self, ev):
        if len(self.pending_events) < 64:
            self.pending_events.append(ev)

    def _push_kf(self, k, v="", is_sys=False):
        self.kill_feed.insert(0, {"id": self.kf_seq, "k": k, "v": v, "sys": is_sys, "ts": time.time()})
        self.kf_seq += 1
        del self.kill_feed[5:]

    # -------------------- 客戶端管理與封包處理 --------------------
    def register_client(self, writer):
        cid = f"w_{self._cid_seq}"
        self._cid_seq += 1
        self.clients[cid] = {
            "writer": writer,
            "entity_id": None,
            "input": {"mx": 0.0, "my": 0.0, "aim": 0.0, "fire": False, "dash": False, "skill": False}
        }
        return cid

    def unregister_client(self, cid):
        rec = self.clients.pop(cid, None)
        if rec and rec["entity_id"]:
            self.entities = [e for e in self.entities if e["id"] != rec["entity_id"]]
            self._reconcile_bots()

    def _send_to_client(self, cid, payload_obj):
        rec = self.clients.get(cid)
        if not rec:
            return
        writer = rec["writer"]
        try:
            if writer.is_closing():
                return
            writer.write(ws_encode_text(json.dumps(payload_obj, separators=(",", ":"))))
        except Exception:
            pass

    def _send_to_entity(self, entity_id, payload_obj):
        for cid, rec in self.clients.items():
            if rec["entity_id"] == entity_id:
                self._send_to_client(cid, payload_obj)
                break

    def handle_client_msg(self, cid, msg):
        if not isinstance(msg, dict):
            return
        rec = self.clients.get(cid)
        if not rec:
            return
        t = msg.get("t")

        if t == "join":
            if rec["entity_id"]:
                self.entities = [e for e in self.entities if e["id"] != rec["entity_id"]]
                rec["entity_id"] = None
            humans = [e for e in self.entities if not e["isBot"]]
            if len(humans) >= MAX_PLAYERS:
                self._send_to_client(cid, {"t": "full"})
                return
            eid = f"p_{cid}"
            name = str(msg.get("name") or "特工").strip()[:12] or "特工"
            ent = self._create_entity(eid, name, False, msg.get("skin"))
            self.entities.append(ent)
            rec["entity_id"] = eid
            self._reconcile_bots()
            self._send_to_client(cid, {"t": "welcome", "id": eid, "aiFill": self.ai_fill})

        elif t == "leave":
            if rec["entity_id"]:
                self.entities = [e for e in self.entities if e["id"] != rec["entity_id"]]
                rec["entity_id"] = None
                self._reconcile_bots()

        elif t == "inp":
            inp = rec["input"]
            inp["mx"] = clamp(float(msg.get("mx", 0)), -1.0, 1.0)
            inp["my"] = clamp(float(msg.get("my", 0)), -1.0, 1.0)
            inp["aim"] = float(msg.get("aim", 0))
            inp["fire"] = bool(msg.get("fire"))
            if msg.get("dash"):
                inp["dash"] = True
            if msg.get("skill"):
                inp["skill"] = True

        elif t == "skin":
            eid = rec["entity_id"]
            if eid:
                for e in self.entities:
                    if e["id"] == eid:
                        self._apply_skin(e, msg.get("skin"), keep_ratio=True)
                        break

        elif t == "toggle_ai":
            self.ai_fill = not self.ai_fill
            self._reconcile_bots()
            self._push_kf("🤖 AI 機器人已開啟（補滿 23 人）" if self.ai_fill else "🤖 AI 機器人已關閉", "", True)

        elif t == "quiz_pass":
            eid = rec["entity_id"]
            if eid:
                for e in self.entities:
                    if e["id"] == eid and e["quizLocked"]:
                        e["quizLocked"] = False
                        e["quizImmune"] = 1.5
                        self._emit_event(["qok", round(e["x"]), round(e["y"])])
                        break

    # -------------------- 戰鬥技能、武器與傷害 --------------------
    def _try_dash(self, e, mx, my):
        if not e["alive"] or e["quizLocked"] or e["dashCd"] > 0 or e["dashTimer"] > 0:
            return
        dx, dy = mx, my
        if math.hypot(dx, dy) < 0.1:
            dx, dy = math.cos(e["aim"]), math.sin(e["aim"])
        ln = math.hypot(dx, dy) or 1.0
        e["dashDx"], e["dashDy"] = dx / ln, dy / ln
        e["dashTimer"] = DASH_DUR
        e["dashCd"] = DASH_CD
        self._emit_event(["ds", round(e["x"]), round(e["y"])])

    def _try_teacher_skill(self, e):
        if not e["alive"] or e["quizLocked"] or not self._is_teacher(e) or e["skillCd"] > 0:
            return
        e["skillCd"] = TEACHER_SKILL_CD
        cnt = 0
        for t in self.entities:
            if not t["alive"] or t["id"] == e["id"] or self._is_teacher(t):
                continue
            if math.hypot(t["x"] - e["x"], t["y"] - e["y"]) <= TEACHER_SKILL_R + PLAYER_R:
                if self._trigger_quiz_hit(t, e["name"], from_aoe=True):
                    cnt += 1
        self._emit_event(["qaoe", round(e["x"]), round(e["y"]), int(TEACHER_SKILL_R), cnt])
        if cnt > 0:
            self._push_kf(f"📢 {e['name']} 發動全體隨堂考！{cnt} 位同學開始解題", "", True)

    def _add_bullet(self, b):
        if len(self.bullets) >= 260:
            self.bullets.pop(0)
        self.bullets.append(b)

    def _try_shoot(self, e):
        if not e["alive"] or e["quizLocked"] or e["fireCd"] > 0:
            return
        e["fireCd"] = self._get_fire_cd(e)
        # 嚴格獨立規則：開火只解除「復活護盾」，絕不解除「戰鬥護盾道具」
        if e["spawnShield"] > 0:
            e["spawnShield"] = 0.0

        cos, sin = math.cos(e["aim"]), math.sin(e["aim"])
        px, py = -sin, cos

        # 0. 隱藏角色「電腦老師」：0 傷 Python 隨堂考子彈
        if self._is_teacher(e):
            bx, by = e["x"] + cos * (PLAYER_R + 12), e["y"] + sin * (PLAYER_R + 12)
            self._add_bullet({
                "x": bx, "y": by, "vx": cos * 780, "vy": sin * 780, "r": 7.5, "dmg": 0,
                "life": 1.4, "style": "python_quiz", "ownerId": e["id"], "ownerName": e["name"], "color": "#22c55e"
            })
            self._emit_event(["sfx", round(e["x"]), round(e["y"]), "quiz_shot"])
            return

        # 1. 柯爾特英雄變身：雙左輪交替（0.2s、20 傷）
        if e["heroId"] == "colt":
            side = -1 if e["gunSide"] == 0 else 1
            e["gunSide"] = 1 - e["gunSide"]
            bx = e["x"] + cos * (PLAYER_R + 11) + px * side * 8
            by = e["y"] + sin * (PLAYER_R + 11) + py * side * 8
            self._add_bullet({
                "x": bx, "y": by, "vx": cos * 920, "vy": sin * 920, "r": 4.5, "dmg": 20,
                "life": 1.25, "style": "colt", "ownerId": e["id"], "ownerName": e["name"], "color": "#fde047"
            })
            self._emit_event(["sfx", round(e["x"]), round(e["y"]), "colt"])
            return

        # 2. Ado 藍薔薇覺醒：100° 雙倍射程穿透聲波（740px、傷害 10）
        if e["heroId"] == "ado_awake":
            if len(self.waves) >= 60:
                self.waves.pop(0)
            self.waves.append({
                "x": e["x"], "y": e["y"], "aim": e["aim"], "halfArc": math.radians(50),
                "r": 22.0, "maxR": 740.0, "speed": 960.0, "dmg": 10, "knockback": 18.0,
                "awake": True, "ownerId": e["id"], "ownerName": e["name"], "hitIds": set()
            })
            self._emit_event(["sfx", round(e["x"]), round(e["y"]), "wave"])
            return

        body = e["skin"]["body"]
        cdef = CHAR_MAP.get(body, CHAR_MAP["agent"])

        # 3. 歌姬·藍薔薇（Ado）：1/12 圓（30°）雙倍射程穿透牆壁與敵人聲波（640px）
        if body == "ado":
            if len(self.waves) >= 60:
                self.waves.pop(0)
            self.waves.append({
                "x": e["x"], "y": e["y"], "aim": e["aim"], "halfArc": math.pi / 12.0,
                "r": 20.0, "maxR": 640.0, "speed": 880.0, "dmg": cdef["dmg"], "knockback": 6.0,
                "awake": False, "ownerId": e["id"], "ownerName": e["name"], "hitIds": set()
            })
            self._emit_event(["sfx", round(e["x"]), round(e["y"]), "wave"])
            return

        # 4. 賽博機甲：左先 1 發、右 1 發交替激光
        if body == "mecha":
            side = -1 if e["gunSide"] == 0 else 1
            e["gunSide"] = 1 - e["gunSide"]
            bx = e["x"] + cos * (PLAYER_R + 12) + px * side * 9
            by = e["y"] + sin * (PLAYER_R + 12) + py * side * 9
            self._add_bullet({
                "x": bx, "y": by, "vx": cos * 1050, "vy": sin * 1050, "r": 3.5, "dmg": cdef["dmg"],
                "life": 1.0, "style": "laser", "ownerId": e["id"], "ownerName": e["name"], "color": e["color"]
            })
            self._emit_event(["sfx", round(e["x"]), round(e["y"]), "laser"])
            return

        bx, by = e["x"] + cos * (PLAYER_R + 11), e["y"] + sin * (PLAYER_R + 11)
        if body == "ninja":
            self._add_bullet({"x": bx, "y": by, "vx": cos * 880, "vy": sin * 880, "r": 6.0, "dmg": cdef["dmg"],
                              "life": 1.15, "style": "shuriken", "ownerId": e["id"], "ownerName": e["name"], "color": "#e2e8f0"})
            self._emit_event(["sfx", round(e["x"]), round(e["y"]), "shuriken"])
        elif body == "knight":
            self._add_bullet({"x": bx, "y": by, "vx": cos * 720, "vy": sin * 720, "r": 9.0, "dmg": cdef["dmg"],
                              "life": 1.45, "style": "sword", "ownerId": e["id"], "ownerName": e["name"], "color": "#fde047"})
            self._emit_event(["sfx", round(e["x"]), round(e["y"]), "sword"])
        elif body == "mage":
            self._add_bullet({"x": bx, "y": by, "vx": cos * 680, "vy": sin * 680, "r": 7.5, "dmg": cdef["dmg"],
                              "life": 1.45, "style": "fireball", "ownerId": e["id"], "ownerName": e["name"], "color": "#fb923c"})
            self._emit_event(["sfx", round(e["x"]), round(e["y"]), "fireball"])
        elif body == "cat":
            self._add_bullet({"x": bx, "y": by, "vx": cos * 740, "vy": sin * 740, "r": 7.0, "dmg": cdef["dmg"],
                              "life": 1.35, "style": "bell", "ownerId": e["id"], "ownerName": e["name"], "color": "#fde047"})
            self._emit_event(["sfx", round(e["x"]), round(e["y"]), "bell"])
        else:
            self._add_bullet({"x": bx, "y": by, "vx": cos * 820, "vy": sin * 820, "r": 4.5, "dmg": cdef["dmg"],
                              "life": 1.35, "style": "normal", "ownerId": e["id"], "ownerName": e["name"], "color": e["color"]})
            self._emit_event(["sfx", round(e["x"]), round(e["y"]), "shoot"])

    def _apply_damage(self, target, dmg, attacker_id, attacker_name, is_burn=False, apply_burn=False, silent_block=False):
        if not target["alive"]:
            return False
        if self._is_teacher(target):
            if not silent_block:
                self._emit_event(["tinv", round(target["x"]), round(target["y"])])
            return False
        if target["spawnShield"] > 0 or target["itemShield"] > 0:
            if not silent_block:
                self._emit_event(["blk", round(target["x"]), round(target["y"])])
            return False

        target["hp"] -= dmg
        target["hitFlash"] = 0.09
        self._emit_event(["burn" if is_burn else "hit", round(target["x"]), round(target["y"])])

        if apply_burn and target["hp"] > 0:
            target["burnTimer"] = BURN_DURATION
            target["burnTick"] = BURN_INTERVAL
            target["burnById"] = attacker_id
            target["burnByName"] = attacker_name

        if target["hp"] <= 0:
            target["hp"] = 0.0
            target["alive"] = False
            target["deaths"] += 1
            target["respawn"] = RESPAWN_SEC
            target["spawnShield"] = 0.0
            target["itemShield"] = 0.0
            target["speedBoost"] = 0.0
            target["burnTimer"] = 0.0
            target["heroId"] = ""
            target["heroTimer"] = 0.0
            target["lastKiller"] = attacker_name or "未知"
            if target["quizLocked"]:
                target["quizLocked"] = False
                target["quizTimer"] = 0.0
                self._send_to_entity(target["id"], {"t": "quiz_clear"})
            for k in self.entities:
                if k["id"] == attacker_id and k["id"] != target["id"]:
                    k["kills"] += 1
                    break
            self._push_kf(target["lastKiller"], target["name"], False)
            self._emit_event(["die", round(target["x"]), round(target["y"]), target["color"]])
        return True

    def _trigger_quiz_hit(self, target, attacker_name, from_aoe=False):
        if not target["alive"]:
            return False
        if self._is_teacher(target):
            if not from_aoe:
                self._emit_event(["tinv", round(target["x"]), round(target["y"])])
            return False
        if target["quizLocked"] or target["quizImmune"] > 0:
            return False

        q_idx = random.randrange(len(PYTHON_QUIZZES))
        target["quizLocked"] = True
        target["dashTimer"] = 0.0
        target["quizRetries"] = 0
        if not from_aoe:
            self._emit_event(["qhit", round(target["x"]), round(target["y"])])

        if target["isBot"]:
            target["quizTimer"] = random.uniform(3.5, 5.8)
        else:
            self._send_to_entity(target["id"], {"t": "quiz_lock", "qIdx": q_idx, "by": attacker_name or "電腦老師!"})
        return True

    # -------------------- AI 與主模擬 --------------------
    def _get_ai_input(self, bot, dt, now_s):
        mx = my = 0.0
        aim = bot["aim"]
        fire = dash = False
        is_ado = (bot["skin"]["body"] == "ado" or bot["heroId"] == "ado_awake")
        engage = 680.0 if bot["heroId"] == "ado_awake" else (580.0 if is_ado else 520.0)

        nearest = None
        nearest_d = engage + 80.0
        for other in self.entities:
            if not other["alive"] or other["id"] == bot["id"]:
                continue
            d = math.hypot(other["x"] - bot["x"], other["y"] - bot["y"])
            if d < nearest_d:
                nearest_d = d
                nearest = other

        want_item = None
        want_dist = 360.0
        for p in self.pickups:
            if not p["active"]:
                continue
            d = math.hypot(p["x"] - bot["x"], p["y"] - bot["y"])
            pri = (
                p["type"] == "hero"
                or (p["type"] == "med" and bot["hp"] < bot["maxHp"] * 0.7)
                or (p["type"] == "shield" and bot["itemShield"] <= 0)
                or (p["type"] == "speed" and bot["speedBoost"] <= 0)
            )
            eff = d * 0.55 if p["type"] == "hero" else d
            if pri and eff < want_dist:
                want_dist = eff
                want_item = p

        if want_item and want_item["type"] == "hero" and (not nearest or nearest_d > 200):
            dx, dy = want_item["x"] - bot["x"], want_item["y"] - bot["y"]
            ln = math.hypot(dx, dy) or 1.0
            mx, my = dx / ln, dy / ln
            aim = math.atan2(dy, dx)
        elif nearest:
            dx, dy = nearest["x"] - bot["x"], nearest["y"] - bot["y"]
            aim = math.atan2(dy, dx) + math.sin(now_s * 5.0 + bot["walkPhase"]) * 0.07
            if nearest_d < engage:
                fire = True
            ux, uy = dx / (nearest_d or 1.0), dy / (nearest_d or 1.0)
            if nearest_d > 300:
                mx += ux
                my += uy
            elif nearest_d < 155:
                mx -= ux
                my -= uy
            mx += -uy * bot["aiStrafe"] * 0.85
            my += ux * bot["aiStrafe"] * 0.85
            bot["aiTurn"] -= dt
            if bot["aiTurn"] <= 0:
                bot["aiStrafe"] = -bot["aiStrafe"]
                bot["aiTurn"] = random.uniform(0.9, 2.1)
            if bot["hitFlash"] > 0 and random.random() < 0.08:
                dash = True
        elif want_item:
            dx, dy = want_item["x"] - bot["x"], want_item["y"] - bot["y"]
            ln = math.hypot(dx, dy) or 1.0
            mx, my = dx / ln, dy / ln
            aim = math.atan2(dy, dx)
        else:
            bot["aiTurn"] -= dt
            if bot["aiTurn"] <= 0:
                a = random.uniform(0, math.pi * 2)
                bot["aiDirX"], bot["aiDirY"] = math.cos(a), math.sin(a)
                bot["aiTurn"] = random.uniform(1.2, 2.8)
            mx, my = bot["aiDirX"], bot["aiDirY"]
            aim = math.atan2(my, mx)

        if self._point_in_wall(bot["x"] + mx * 44, bot["y"] + my * 44, PLAYER_R):
            a = math.atan2(my, mx) + math.pi * 0.65 * bot["aiStrafe"]
            bot["aiDirX"], bot["aiDirY"] = math.cos(a), math.sin(a)
            mx, my = bot["aiDirX"], bot["aiDirY"]
            bot["aiTurn"] = 0.7

        return {"mx": mx, "my": my, "aim": aim, "fire": fire, "dash": dash, "skill": False}

    def step(self, dt, now_s):
        # 1. 道具重生
        for p in self.pickups:
            if not p["active"]:
                p["respawn"] -= dt
                if p["respawn"] <= 0:
                    p["active"] = True
                    if p["type"] == "hero":
                        self._relocate_hero_pickup(p)
                        self._push_kf("◆ 英雄變身器已刷新於中央廣場！", "", True)

        # 建立玩家輸入查找表
        human_inputs = {}
        for rec in self.clients.values():
            if rec["entity_id"]:
                human_inputs[rec["entity_id"]] = rec["input"]

        # 2. 更新角色
        for e in self.entities:
            if not e["alive"]:
                e["respawn"] -= dt
                if e["respawn"] <= 0:
                    sx, sy = self._pick_safe_spawn()
                    cdef = CHAR_MAP.get(e["skin"]["body"], CHAR_MAP["agent"])
                    e["x"], e["y"] = sx, sy
                    e["maxHp"], e["hp"] = float(cdef["hp"]), float(cdef["hp"])
                    e["alive"] = True
                    e["spawnShield"] = SPAWN_SHIELD_SEC
                    e["itemShield"] = 0.0
                    e["speedBoost"] = 0.0
                    e["heroId"] = ""
                    e["heroTimer"] = 0.0
                    e["burnTimer"] = 0.0
                    e["quizLocked"] = False
                    e["dashCd"] = e["dashTimer"] = e["fireCd"] = e["skillCd"] = 0.0
                continue

            for key in ("spawnShield", "itemShield", "speedBoost", "fireCd", "dashCd", "skillCd", "hitFlash", "quizImmune"):
                if e[key] > 0:
                    e[key] = max(0.0, e[key] - dt)

            if e["burnTimer"] > 0:
                if self._is_teacher(e):
                    e["burnTimer"] = 0.0
                else:
                    e["burnTimer"] -= dt
                    e["burnTick"] -= dt
                    if e["burnTick"] <= 0:
                        e["burnTick"] += BURN_INTERVAL
                        self._apply_damage(e, BURN_TICK_DMG, e["burnById"], e["burnByName"], is_burn=True, silent_block=True)
                        if not e["alive"]:
                            continue
                    if e["burnTimer"] <= 0:
                        e["burnTimer"] = 0.0

            if e["heroTimer"] > 0:
                e["heroTimer"] -= dt
                if e["heroTimer"] <= 0:
                    ratio = clamp(e["hp"] / max(1.0, e["maxHp"]), 0.0, 1.0)
                    cdef = CHAR_MAP.get(e["skin"]["body"], CHAR_MAP["agent"])
                    e["heroId"] = ""
                    e["heroTimer"] = 0.0
                    e["maxHp"] = float(cdef["hp"])
                    e["hp"] = max(1.0, round(cdef["hp"] * ratio))

            if e["quizLocked"]:
                e["dashTimer"] = 0.0
                if e["isBot"]:
                    e["quizTimer"] -= dt
                    if e["quizTimer"] <= 0:
                        if e["quizRetries"] < 1 and random.random() < 0.25:
                            e["quizRetries"] += 1
                            e["quizTimer"] = 2.0
                            self._emit_event(["qbad", round(e["x"]), round(e["y"])])
                        else:
                            e["quizLocked"] = False
                            e["quizImmune"] = 1.5
                            self._emit_event(["qok", round(e["x"]), round(e["y"])])
                self._resolve_wall_collisions(e)
                continue

            if e["isBot"]:
                inp = self._get_ai_input(e, dt, now_s)
            else:
                raw = human_inputs.get(e["id"])
                if raw:
                    inp = dict(raw)
                    raw["dash"] = False
                    raw["skill"] = False
                else:
                    inp = {"mx": 0.0, "my": 0.0, "aim": e["aim"], "fire": False, "dash": False, "skill": False}

            e["aim"] = inp["aim"]
            if inp["dash"]:
                self._try_dash(e, inp["mx"], inp["my"])
            if inp["skill"]:
                self._try_teacher_skill(e)

            if e["dashTimer"] > 0:
                e["dashTimer"] = max(0.0, e["dashTimer"] - dt)
                e["x"] += e["dashDx"] * DASH_SPEED * dt
                e["y"] += e["dashDy"] * DASH_SPEED * dt
            else:
                spd = BASE_SPEED * self._get_speed_mult(e) * (BOOST_MULT if e["speedBoost"] > 0 else 1.0)
                ml = math.hypot(inp["mx"], inp["my"])
                if ml > 0.05:
                    nx, ny = inp["mx"] / max(1.0, ml), inp["my"] / max(1.0, ml)
                    e["x"] += nx * spd * dt
                    e["y"] += ny * spd * dt
                    e["walkPhase"] += dt * (18.0 if e["speedBoost"] > 0 else 13.0)

            self._resolve_wall_collisions(e)
            if inp["fire"]:
                self._try_shoot(e)

            for p in self.pickups:
                if not p["active"]:
                    continue
                if math.hypot(e["x"] - p["x"], e["y"] - p["y"]) <= PLAYER_R + 16:
                    if p["type"] == "med" and (e["hp"] >= e["maxHp"] or self._is_teacher(e)):
                        continue
                    p["active"] = False
                    p["respawn"] = PICKUP_RESPAWN
                    if p["type"] == "med":
                        e["hp"] = min(e["maxHp"], e["hp"] + 40.0)
                        self._emit_event(["pu", round(p["x"]), round(p["y"]), "med"])
                    elif p["type"] == "shield":
                        e["itemShield"] = ITEM_SHIELD_SEC
                        self._emit_event(["pu", round(p["x"]), round(p["y"]), "shield"])
                    elif p["type"] == "speed":
                        e["speedBoost"] = SPEED_BOOST_SEC
                        self._emit_event(["pu", round(p["x"]), round(p["y"]), "speed"])
                    elif p["type"] == "hero":
                        if self._is_teacher(e):
                            self._emit_event(["pu", round(p["x"]), round(p["y"]), "hero", "老師永遠無敵!"])
                        elif e["skin"]["body"] == "ado":
                            e["heroId"] = "ado_awake"
                            e["heroTimer"] = HERO_DUR_SEC
                            e["maxHp"] = float(HERO_HP)
                            e["hp"] = float(HERO_HP)
                            self._emit_event(["pu", round(p["x"]), round(p["y"]), "hero", "藍薔薇覺醒 500HP!"])
                        else:
                            e["heroId"] = "colt"
                            e["heroTimer"] = HERO_DUR_SEC
                            e["maxHp"] = float(HERO_HP)
                            e["hp"] = float(HERO_HP)
                            self._emit_event(["pu", round(p["x"]), round(p["y"]), "hero", "變身柯爾特 500HP!"])

        # 3. 更新子彈
        for i in range(len(self.bullets) - 1, -1, -1):
            b = self.bullets[i]
            b["life"] -= dt
            if b["life"] <= 0:
                self.bullets.pop(i)
                continue
            step_d = math.hypot(b["vx"] * dt, b["vy"] * dt)
            subs = 2 if step_d > 16 else 1
            sdt = dt / subs
            hit = False
            for _ in range(subs):
                b["x"] += b["vx"] * sdt
                b["y"] += b["vy"] * sdt
                for w in WALLS:
                    if self._circle_hits_wall(b["x"], b["y"], b["r"], w):
                        hit = True
                        break
                if hit:
                    break
                for t in self.entities:
                    if not t["alive"] or t["id"] == b["ownerId"]:
                        continue
                    if math.hypot(b["x"] - t["x"], b["y"] - t["y"]) <= PLAYER_R + b["r"]:
                        if b["style"] == "python_quiz":
                            self._trigger_quiz_hit(t, b["ownerName"])
                        elif b["style"] == "bell":
                            self._emit_event(["boom", round(b["x"]), round(b["y"])])
                            for o in self.entities:
                                if o["alive"] and o["id"] != b["ownerId"]:
                                    if math.hypot(o["x"] - b["x"], o["y"] - b["y"]) <= BELL_BLAST_R + PLAYER_R:
                                        self._apply_damage(o, b["dmg"], b["ownerId"], b["ownerName"])
                        else:
                            self._apply_damage(t, b["dmg"], b["ownerId"], b["ownerName"], apply_burn=(b["style"] == "fireball"))
                        hit = True
                        break
                if hit:
                    break
            if hit:
                self.bullets.pop(i)

        # 4. 更新穿透聲波
        for i in range(len(self.waves) - 1, -1, -1):
            wv = self.waves[i]
            prev_r = wv["r"]
            wv["r"] += wv["speed"] * dt
            for t in self.entities:
                if not t["alive"] or t["id"] == wv["ownerId"] or t["id"] in wv["hitIds"]:
                    continue
                dx, dy = t["x"] - wv["x"], t["y"] - wv["y"]
                dist = math.hypot(dx, dy)
                if prev_r - PLAYER_R - 22 <= dist <= wv["r"] + PLAYER_R:
                    if abs(angle_diff(math.atan2(dy, dx), wv["aim"])) <= wv["halfArc"] + 0.08:
                        wv["hitIds"].add(t["id"])
                        dealt = self._apply_damage(t, wv["dmg"], wv["ownerId"], wv["ownerName"])
                        if dealt and wv["knockback"] > 0 and not self._is_teacher(t):
                            ln = dist or 1.0
                            t["x"] += (dx / ln) * wv["knockback"]
                            t["y"] += (dy / ln) * wv["knockback"]
                            self._resolve_wall_collisions(t)
            if wv["r"] >= wv["maxR"]:
                self.waves.pop(i)

        # 清理過期播報
        self.kill_feed = [k for k in self.kill_feed if now_s - k["ts"] < 6.5]

    def broadcast_snapshot(self):
        if not self.clients:
            self.pending_events.clear()
            return
        snap = {
            "t": "snap",
            "ai": 1 if self.ai_fill else 0,
            "ents": [
                [
                    e["id"], e["name"], round(e["x"]), round(e["y"]), round(e["aim"], 2),
                    math.ceil(e["hp"]), int(e["maxHp"]), 1 if e["alive"] else 0, e["kills"], e["deaths"],
                    e["skin"]["body"], e["skin"]["color"], e["skin"]["acc"],
                    round(e["spawnShield"], 1), round(e["itemShield"], 1), round(e["speedBoost"], 1),
                    e["heroId"], round(e["heroTimer"], 1), round(e["fireCd"], 2),
                    round(e["burnTimer"], 1), round(e["respawn"], 1),
                    1 if e["quizLocked"] else 0, round(e["skillCd"], 1), round(e["dashCd"], 1),
                    e["lastKiller"]
                ]
                for e in self.entities
            ],
            "buls": [
                [round(b["x"]), round(b["y"]), round(b["vx"]), round(b["vy"]), b["r"], b["style"], b["color"]]
                for b in self.bullets
            ],
            "waves": [
                [round(w["x"]), round(w["y"]), round(w["aim"], 2), round(w["halfArc"], 2),
                 round(w["r"]), w["maxR"], w["speed"], 1 if w["awake"] else 0]
                for w in self.waves
            ],
            "pus": [[round(p["x"]), round(p["y"]), 1 if p["active"] else 0] for p in self.pickups],
            "evs": list(self.pending_events),
            "kf": [[k["id"], k["k"], k["v"], 1 if k["sys"] else 0] for k in self.kill_feed[:5]]
        }
        self.pending_events.clear()
        frame = ws_encode_text(json.dumps(snap, separators=(",", ":")))
        for rec in list(self.clients.values()):
            w = rec["writer"]
            try:
                if w.is_closing():
                    continue
                # 若單一客戶端網路嚴重壅塞則略過此幀，不拖慢其他玩家
                if w.transport and w.transport.get_write_buffer_size() > 262144:
                    continue
                w.write(frame)
            except Exception:
                pass


# =============================================================================
# 4. 內嵌輕量網頁渲染客戶端（由 Python 伺服器直接提供）
# =============================================================================
def build_html_page(lan_url: str) -> bytes:
    """組裝由 Python 伺服器直接回傳的瀏覽器端畫面與 WebSocket 客戶端。"""
    static_data = json.dumps({
        "lanUrl": lan_url,
        "worldSize": WORLD_SIZE,
        "playerR": PLAYER_R,
        "maxPlayers": MAX_PLAYERS,
        "heroHp": HERO_HP,
        "dashCd": DASH_CD,
        "teacherSkillR": TEACHER_SKILL_R,
        "teacherSecret": TEACHER_SECRET_NAME,
        "chars": CHAR_LIST,
        "quizzes": PYTHON_QUIZZES,
        "walls": WALLS,
        "pickups": [{"x": x, "y": y, "type": t} for (x, y, t) in PICKUP_DEFS]
    }, ensure_ascii=False)
    html = HTML_TEMPLATE.replace("__PYTHON_BOOTSTRAP__", static_data)
    return html.encode("utf-8")


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no" />
<title>PIXEL ARENA 23+ (Python 網頁多人版)</title>
<style>
  :root {
    --bg: #0b0f17;
    --panel: rgba(15, 23, 42, 0.92);
    --border: #334155;
    --accent: #38bdf8;
    --gold: #fbbf24;
    --green: #22c55e;
    --red: #ef4444;
    --text: #f1f5f9;
    --muted: #94a3b8;
  }
  * { box-sizing: border-box; user-select: none; -webkit-user-select: none; }
  html, body {
    margin: 0; padding: 0; width: 100%; height: 100%; overflow: hidden;
    background: var(--bg); color: var(--text);
    font-family: "Inter", "Noto Sans TC", "Microsoft JhengHei", system-ui, sans-serif;
  }
  canvas#game { display: block; width: 100vw; height: 100vh; image-rendering: pixelated; cursor: crosshair; outline: none; }
  .pixel-box {
    background: var(--panel); border: 2px solid var(--border);
    box-shadow: 0 0 0 2px #020617, 0 10px 28px rgba(0,0,0,0.5);
    border-radius: 6px; backdrop-filter: blur(5px);
  }
  button {
    font-family: inherit; cursor: pointer; border: 2px solid #475569;
    background: #1e293b; color: var(--text); padding: 7px 12px;
    border-radius: 5px; font-weight: 700; font-size: 13px;
    transition: transform 0.08s, background 0.15s, border-color 0.15s;
  }
  button:hover { background: #334155; border-color: var(--accent); }
  button:active { transform: translateY(1px); }
  button.primary {
    background: linear-gradient(180deg, #0ea5e9, #0284c7);
    border-color: #7dd3fc; color: #fff; box-shadow: 0 3px 0 #0369a1;
  }
  input[type="text"] {
    font-family: inherit; background: #0f172a; border: 2px solid #334155;
    color: var(--text); padding: 8px 11px; border-radius: 5px; font-size: 14px;
    outline: none; user-select: text; -webkit-user-select: text; width: 100%;
  }
  input[type="text"]:focus { border-color: var(--accent); }

  #lobby {
    position: fixed; inset: 0; display: flex; align-items: center; justify-content: center;
    background: rgba(2, 6, 23, 0.45); z-index: 50; padding: 14px; overflow-y: auto;
  }
  #lobby.hidden { display: none; }
  .lobby-grid {
    display: grid; grid-template-columns: minmax(290px, 380px) minmax(300px, 430px);
    gap: 14px; width: 100%; max-width: 830px; align-items: stretch;
  }
  @media (max-width: 780px) { .lobby-grid { grid-template-columns: 1fr; max-width: 450px; } }
  .lobby-card { padding: 18px 20px; display: flex; flex-direction: column; justify-content: space-between; }
  .title { margin: 0 0 2px; font-size: 25px; letter-spacing: 2px; text-align: center; color: #e0f2fe; text-shadow: 3px 3px 0 #0284c7; }
  .subtitle { margin: 0 0 12px; text-align: center; font-size: 12px; color: #86efac; font-weight: 700; }
  .server-box {
    background: #020617; border: 1px solid #166534; border-radius: 6px;
    padding: 8px 10px; margin-bottom: 12px; font-size: 12px;
  }
  .server-url-row { display: flex; gap: 6px; align-items: center; margin-top: 5px; }
  .server-url {
    flex: 1; background: #0f172a; border: 1px solid #334155; border-radius: 4px;
    padding: 5px 8px; font-family: ui-monospace, Consolas, monospace; font-size: 12px;
    color: #7dd3fc; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
    user-select: text; -webkit-user-select: text;
  }
  .field { margin-bottom: 10px; }
  .field label { display: block; font-size: 12px; color: var(--muted); margin-bottom: 4px; font-weight: 700; }
  #startBtn { width: 100%; padding: 11px; font-size: 15px; letter-spacing: 1px; margin-top: 4px; }
  #lobbyMsg { margin-top: 8px; font-size: 12px; text-align: center; min-height: 16px; color: var(--gold); font-weight: 700; }
  #lobbyMsg.err { color: #f87171; }
  .controls-hint { margin-top: 10px; padding-top: 10px; border-top: 1px solid #334155; font-size: 11px; color: var(--muted); line-height: 1.65; text-align: center; }
  .key { display: inline-block; padding: 1px 5px; background: #1e293b; border: 1px solid #475569; border-radius: 3px; color: #e2e8f0; font-size: 10px; margin: 0 1px; }

  .skin-panel { display: flex; flex-direction: column; gap: 10px; }
  .skin-top { display: flex; gap: 12px; align-items: stretch; }
  .preview-col { display: flex; flex-direction: column; align-items: center; gap: 6px; flex-shrink: 0; }
  canvas.skin-preview { width: 124px; height: 124px; border: 2px solid #334155; border-radius: 6px; background: #09101a; image-rendering: pixelated; }
  .stat-card {
    flex: 1; background: rgba(2, 6, 23, 0.55); border: 1px solid #334155; border-radius: 6px;
    padding: 8px 10px; display: flex; flex-direction: column; justify-content: space-between; min-width: 0;
  }
  .stat-card-head { display: flex; justify-content: space-between; align-items: center; gap: 6px; margin-bottom: 6px; }
  .stat-char-name { font-size: 14px; font-weight: 800; color: #e0f2fe; }
  .stat-weapon-tag { font-size: 10px; font-weight: 700; padding: 2px 6px; border-radius: 4px; background: #1e293b; border: 1px solid #475569; color: #7dd3fc; white-space: nowrap; }
  .stat-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 4px; margin-bottom: 6px; }
  .stat-pill { display: flex; justify-content: space-between; background: #0f172a; border: 1px solid #1e293b; border-radius: 4px; padding: 3px 6px; font-size: 11px; }
  .stat-pill .k { color: var(--muted); } .stat-pill .v { color: #f8fafc; font-weight: 700; }
  .stat-desc { font-size: 11px; color: #cbd5e1; line-height: 1.45; }
  .sec-label { font-size: 11px; font-weight: 700; color: var(--muted); margin-bottom: 5px; }
  .char-btns { display: grid; grid-template-columns: repeat(4, 1fr); gap: 5px; }
  @media (max-width: 440px) { .char-btns { grid-template-columns: repeat(2, 1fr); } }
  .char-btn { padding: 6px 4px; font-size: 11px; background: #0f172a; border-color: #334155; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .char-btn.active { background: #0c4a6e; border-color: #38bdf8; color: #fff; }
  .char-btn.ado-char { border-color: #2563eb; color: #93c5fd; }
  .char-btn.ado-char.active { background: #1e3a8a; border-color: #60a5fa; color: #fff; }
  .char-btn.teacher-char { background: linear-gradient(135deg, #052e16, #0f172a); border-color: #22c55e; color: #86efac; }
  .char-btn.teacher-char.active { background: linear-gradient(135deg, #15803d, #065f46); border-color: #4ade80; color: #fff; }
  .color-grid { display: grid; grid-template-columns: repeat(12, 1fr); gap: 4px; }
  .swatch { width: 100%; aspect-ratio: 1/1; padding: 0; border-radius: 4px; border: 2px solid #0f172a; }
  .swatch.active { border-color: #fff; box-shadow: 0 0 0 2px #38bdf8; transform: scale(1.08); }
  .acc-btns { display: grid; grid-template-columns: repeat(6, 1fr); gap: 4px; }
  .acc-btn { padding: 5px 3px; font-size: 11px; background: #0f172a; border-color: #334155; }
  .acc-btn.active { background: #0c4a6e; border-color: #38bdf8; color: #fff; }
  .skin-actions { display: flex; gap: 6px; }
  .skin-actions button { flex: 1; padding: 7px 8px; font-size: 12px; }
  .ado-preset-btn { background: linear-gradient(135deg, #1e3a8a, #0f172a); border-color: #3b82f6; color: #dbeafe; }
  .ado-music-box { background: rgba(15, 23, 42, 0.85); border: 1px solid #1d4ed8; border-radius: 5px; padding: 7px 9px; display: flex; flex-direction: column; gap: 6px; }
  .ado-music-row { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }
  .ado-music-row button { padding: 4px 8px; font-size: 11px; }
  .ado-track-name { font-size: 11px; color: #93c5fd; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; flex: 1; }

  #skinModal, #quizModal {
    position: fixed; inset: 0; display: flex; align-items: center; justify-content: center;
    background: rgba(2, 6, 23, 0.72); z-index: 65; padding: 14px;
  }
  #skinModal.hidden, #quizModal.hidden { display: none; }
  .modal-card { width: 100%; max-width: 450px; padding: 16px 18px; }
  .modal-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; }
  .modal-head h3 { margin: 0; font-size: 16px; color: #e0f2fe; }

  .quiz-card { width: 100%; max-width: 480px; padding: 18px 20px; border-color: #22c55e; box-shadow: 0 0 0 2px #020617, 0 0 30px rgba(34,197,94,0.45); }
  .quiz-card.shake { animation: quizShake 0.28s ease-in-out; }
  @keyframes quizShake { 0%,100%{transform:translateX(0)} 25%{transform:translateX(-8px)} 75%{transform:translateX(8px)} }
  .quiz-badge { display: inline-block; font-size: 11px; font-weight: 800; color: #052e16; background: #4ade80; padding: 2px 8px; border-radius: 4px; margin-bottom: 8px; }
  .quiz-title { margin: 0 0 8px; font-size: 16px; color: #f0fdf4; }
  .quiz-code { background: #020617; border: 1px solid #166534; border-radius: 5px; padding: 10px 12px; margin: 0 0 12px; font-family: ui-monospace, Consolas, monospace; font-size: 13px; color: #86efac; white-space: pre-wrap; }
  .quiz-opts { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
  .quiz-opt { text-align: left; padding: 10px 12px; font-size: 13px; background: #0f172a; border: 2px solid #334155; color: #e2e8f0; }
  .quiz-opt:hover { background: #14532d; border-color: #4ade80; color: #fff; }
  .quiz-msg { margin-top: 10px; min-height: 18px; font-size: 12px; font-weight: 700; text-align: center; color: #86efac; }

  #hud { position: fixed; inset: 0; pointer-events: none; z-index: 20; }
  #hud.hidden { display: none; }
  .hud-interactive { pointer-events: auto; }
  #musicBanner { position: absolute; top: 12px; left: 50%; transform: translateX(-50%); display: flex; align-items: center; gap: 10px; padding: 6px 14px; border-color: #3b82f6; }
  #musicBanner.hidden { display: none; }
  .eq-bars { display: flex; align-items: flex-end; gap: 2px; height: 14px; }
  .eq-bar { width: 3px; background: #60a5fa; border-radius: 1px; animation: eqPulse 0.45s ease-in-out infinite alternate; }
  .eq-bar:nth-child(2){animation-delay:.12s} .eq-bar:nth-child(3){animation-delay:.25s} .eq-bar:nth-child(4){animation-delay:.08s}
  @keyframes eqPulse { from{height:3px} to{height:14px} }
  #hudTL { position: absolute; top: 12px; left: 12px; display: flex; flex-direction: column; gap: 8px; max-width: 280px; }
  #statusBadge { display: inline-flex; align-items: center; gap: 8px; padding: 6px 10px; font-size: 12px; font-weight: 700; }
  .dot { width: 9px; height: 9px; border-radius: 50%; background: var(--green); box-shadow: 0 0 8px var(--green); }
  .dot.err { background: var(--red); box-shadow: 0 0 8px var(--red); }
  #killFeed { display: flex; flex-direction: column; gap: 4px; }
  .kf-item { background: rgba(15, 23, 42, 0.8); border-left: 3px solid var(--accent); padding: 3px 8px; font-size: 11px; border-radius: 0 4px 4px 0; }
  .kf-item.sys { border-left-color: #f0abfc; color: #fae8ff; font-weight: 700; }
  #hudTR { position: absolute; top: 12px; right: 12px; display: flex; flex-direction: column; align-items: flex-end; gap: 8px; width: 250px; }
  .top-actions { display: flex; gap: 5px; flex-wrap: wrap; justify-content: flex-end; }
  .mini-btn { padding: 4px 7px; font-size: 11px; }
  .mini-btn.ai-on { background: #14532d; border-color: #4ade80; color: #dcfce7; }
  .mini-btn.ai-off { background: #450a0a; border-color: #f87171; color: #fecaca; }
  #leaderboard { width: 100%; padding: 8px 10px; font-size: 12px; }
  .lb-title { font-size: 11px; color: var(--gold); font-weight: 700; margin-bottom: 5px; display: flex; justify-content: space-between; }
  .lb-row { display: flex; justify-content: space-between; padding: 2px 4px; border-radius: 3px; gap: 6px; }
  .lb-row.me { background: rgba(56,189,248,0.24); color: #e0f2fe; font-weight: 700; }
  #hudBC { position: absolute; bottom: 12px; left: 50%; transform: translateX(-50%); display: flex; flex-direction: column; align-items: center; gap: 6px; }
  #buffRow { display: flex; gap: 5px; flex-wrap: wrap; justify-content: center; min-height: 20px; }
  .buff { font-size: 11px; font-weight: 700; padding: 3px 8px; border-radius: 4px; border: 1px solid; white-space: nowrap; }
  .buff.spawn{background:rgba(14,116,144,.9);border-color:#7dd3fc;color:#e0f2fe}
  .buff.item{background:rgba(30,58,138,.9);border-color:#fbbf24;color:#fef3c7}
  .buff.speed{background:rgba(161,98,7,.9);border-color:#fde047;color:#fef9c3}
  .buff.hero{background:rgba(134,25,143,.92);border-color:#f0abfc;color:#fae8ff}
  .buff.ado{background:rgba(29,78,216,.92);border-color:#93c5fd;color:#eff6ff}
  .buff.burn{background:rgba(154,52,18,.92);border-color:#fb923c;color:#ffedd5}
  .buff.teacher{background:rgba(5,46,22,.94);border-color:#4ade80;color:#bbf7d0}
  .buff.quiz{background:rgba(127,29,29,.94);border-color:#f87171;color:#fecaca}
  .stat-panel { width: 300px; padding: 8px 10px; display: flex; flex-direction: column; gap: 5px; }
  .bar-wrap { position: relative; height: 16px; background: #0f172a; border: 1px solid #475569; border-radius: 3px; overflow: hidden; }
  .bar-wrap.slim { height: 12px; } .bar-wrap.xs { height: 7px; }
  .bar-fill { height: 100%; transition: width 0.06s linear; }
  .bar-fill.hp { background: linear-gradient(90deg, #dc2626, #22c55e); }
  .bar-fill.hp.boss-colt { background: linear-gradient(90deg, #f59e0b, #fde047, #f97316); }
  .bar-fill.hp.boss-ado { background: linear-gradient(90deg, #1d4ed8, #38bdf8, #93c5fd); }
  .bar-fill.hp.invincible { background: linear-gradient(90deg, #16a34a, #4ade80, #fde047); }
  .bar-fill.cd { background: linear-gradient(90deg, #f59e0b, #38bdf8); }
  .bar-fill.dash { background: var(--accent); }
  .bar-text { position: absolute; inset: 0; display: flex; align-items: center; justify-content: space-between; padding: 0 6px; font-size: 10px; font-weight: 700; text-shadow: 0 1px 2px #000; }
  .kd-line { display: flex; justify-content: space-between; font-size: 11px; color: var(--muted); }
  #hudBR { position: absolute; bottom: 12px; right: 12px; padding: 4px; }
  canvas#radar { display: block; width: 152px; height: 152px; background: #09101a; image-rendering: pixelated; }
  #overlay { position: fixed; inset: 0; display: flex; align-items: center; justify-content: center; pointer-events: none; z-index: 30; }
  #overlay.hidden { display: none; }
  .overlay-card { padding: 18px 26px; text-align: center; pointer-events: auto; }
</style>
</head>
<body>
<canvas id="game" tabindex="0"></canvas>

<div id="lobby">
  <div class="lobby-grid">
    <div class="lobby-card pixel-box">
      <div>
        <h1 class="title">PIXEL ARENA 23+</h1>
        <p class="subtitle">🐍 Python 權威伺服器驅動 · 瀏覽器免下載即時連線</p>

        <div class="server-box">
          <div style="color:#86efac;font-weight:700">📡 分享給同 Wi-Fi / 電腦教室朋友（點開即玩）：</div>
          <div class="server-url-row">
            <div class="server-url" id="lanUrlText"></div>
            <button type="button" id="copyUrlBtn" class="mini-btn">複製網址</button>
          </div>
        </div>

        <div class="field">
          <label for="nameInput">玩家暱稱（輸入「電腦老師!」可解鎖隱藏角色）</label>
          <input id="nameInput" type="text" maxlength="12" placeholder="輸入暱稱" />
        </div>

        <button type="button" id="startBtn" class="primary">🚀 連線 Python 伺服器開戰！</button>
        <div id="lobbyMsg"></div>
      </div>

      <div class="controls-hint">
        移動 <span class="key">WASD</span> / <span class="key">方向鍵</span> ·
        射擊 <span class="key">左鍵</span> ·
        衝刺 <span class="key">Space</span> ·
        隨堂考 <span class="key">E</span> ·
        換裝 <span class="key">C</span><br />
        復活護盾 <b>3.0s（開火解除）</b> · 戰鬥護盾 <b>3.0s（攻擊保留）</b><br />
        場上唯一 <b>◆ 英雄變身器</b>：柯爾特 <b>500HP</b> ／ Ado 覺醒 <b>500HP</b>
      </div>
    </div>

    <div class="lobby-card pixel-box" id="lobbySkinHost"></div>
  </div>
</div>

<div id="skinModal" class="hidden">
  <div class="modal-card pixel-box">
    <div class="modal-head">
      <h3>🎨 更換角色與造型（快捷鍵 C）</h3>
      <button type="button" id="closeSkinBtn" class="mini-btn">完成</button>
    </div>
    <div id="modalSkinHost"></div>
  </div>
</div>

<div id="hud" class="hidden">
  <div id="musicBanner" class="pixel-box hidden">
    <div class="eq-bars"><div class="eq-bar"></div><div class="eq-bar"></div><div class="eq-bar"></div><div class="eq-bar"></div></div>
    <span id="musicBannerText" style="font-size:12px;font-weight:800;color:#dbeafe">♪ PLAYING</span>
  </div>
  <div id="hudTL">
    <div id="statusBadge" class="pixel-box">
      <span class="dot" id="netDot"></span>
      <span id="netText">🐍 Python 伺服器連線中...</span>
    </div>
    <div id="killFeed"></div>
  </div>
  <div id="hudTR" class="hud-interactive">
    <div class="top-actions">
      <button type="button" class="mini-btn" id="hudCopyBtn" title="複製遊戲網址給朋友">🔗 網址</button>
      <button type="button" class="mini-btn ai-on" id="aiToggleBtn">🤖 AI:開</button>
      <button type="button" class="mini-btn" id="openSkinBtn">🎨 造型</button>
      <button type="button" class="mini-btn" id="muteBtn">🔊</button>
      <button type="button" class="mini-btn" id="backBtn">大廳</button>
    </div>
    <div id="leaderboard" class="pixel-box">
      <div class="lb-title"><span>TOP 5 排行</span><span id="playerCountLabel">0 / 32</span></div>
      <div id="lbList"></div>
    </div>
  </div>
  <div id="hudBC">
    <div id="buffRow"></div>
    <div class="stat-panel pixel-box">
      <div class="bar-wrap"><div class="bar-fill hp" id="hpFill" style="width:100%"></div><div class="bar-text"><span id="charHudTag">標準特工</span><span id="hpText">100 / 100</span></div></div>
      <div class="bar-wrap slim"><div class="bar-fill cd" id="cdFill" style="width:100%"></div><div class="bar-text"><span id="weaponHudName">標準脈衝彈</span><span id="cdText">就緒</span></div></div>
      <div class="bar-wrap xs"><div class="bar-fill dash" id="dashFill" style="width:100%"></div></div>
      <div class="kd-line"><span id="kdText">擊殺 0 / 死亡 0</span><span id="dashText">衝刺就緒</span></div>
    </div>
  </div>
  <div id="hudBR" class="pixel-box"><canvas id="radar" width="152" height="152"></canvas></div>
</div>

<div id="overlay" class="hidden">
  <div class="overlay-card pixel-box">
    <h2 id="ovTitle" style="margin:0 0 6px;color:#fca5a5">你被擊敗了</h2>
    <p id="ovSub" style="margin:0 0 10px;color:#cbd5e1">正在重生...</p>
    <button type="button" id="ovBtn" class="primary" style="display:none">重新連線</button>
  </div>
</div>

<div id="quizModal" class="hidden">
  <div class="quiz-card pixel-box" id="quizCard">
    <div class="quiz-badge">🐍 電腦老師隨堂考 · 定身中</div>
    <h3 class="quiz-title" id="quizQuestion"></h3>
    <pre class="quiz-code" id="quizCode"></pre>
    <div class="quiz-opts" id="quizOpts"></div>
    <div class="quiz-msg" id="quizMsg"></div>
  </div>
</div>

<input type="file" id="adoFileInput" accept="audio/*" style="display:none" />

<script>
(() => {
  'use strict';
  const BOOT = __PYTHON_BOOTSTRAP__;
  const CHAR_LIST = BOOT.chars;
  const CHAR_MAP = Object.fromEntries(CHAR_LIST.map(c => [c.id, c]));
  const PUBLIC_CHARS = CHAR_LIST.filter(c => !c.hidden);
  const WALLS = BOOT.walls;
  const QUIZZES = BOOT.quizzes;
  const WORLD_SIZE = BOOT.worldSize;
  const PLAYER_R = BOOT.playerR;
  const HERO_HP = BOOT.heroHp;
  const DASH_CD = BOOT.dashCd;
  const TEACHER_SKILL_R = BOOT.teacherSkillR;

  const COLOR_PALETTE = ['#38bdf8','#2563eb','#a78bfa','#f472b6','#f87171','#fb923c','#facc15','#4ade80','#2dd4bf','#22d3ee','#e2e8f0','#64748b'];
  const ACC_LIST = [{id:'none',name:'無'},{id:'crown',name:'皇冠'},{id:'halo',name:'光環'},{id:'shades',name:'墨鏡'},{id:'horns',name:'小角'},{id:'rose',name:'藍玫瑰'}];

  const $ = id => document.getElementById(id);
  const esc = s => String(s || '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const isTeacherName = n => String(n || '').trim() === BOOT.teacherSecret;
  const isTeacherEnt = e => !!(e && e.skin && e.skin.body === 'teacher');

  const canvas = $('game'), ctx = canvas.getContext('2d');
  const radar = $('radar'), rctx = radar.getContext('2d');
  let viewW = window.innerWidth, viewH = window.innerHeight;
  function resize() { viewW = window.innerWidth; viewH = window.innerHeight; canvas.width = viewW; canvas.height = viewH; ctx.imageSmoothingEnabled = false; }
  resize(); window.addEventListener('resize', resize);

  // WebSocket 連線到 Python 伺服器
  let ws = null, wsConnected = false, aiFillServer = true;
  let appState = 'lobby', myId = '', myName = '特工' + Math.floor(10 + Math.random() * 89);
  let mySkin = (() => {
    try {
      const s = JSON.parse(localStorage.getItem('pa23_pyweb_skin') || 'null');
      if (s && CHAR_MAP[s.body] && !CHAR_MAP[s.body].hidden) return s;
    } catch (_) {}
    return { body: 'agent', color: '#38bdf8', acc: 'none' };
  })();

  const remoteMap = new Map();
  let bullets = [], waves = [], pickups = BOOT.pickups.map(p => ({...p, active: true}));
  let particles = [], floats = [], rings = [], killFeed = [];
  let camX = 1200 - viewW / 2, camY = 1200 - viewH / 2, shakeT = 0, shakeAmt = 0;

  // 輸入
  const keys = Object.create(null);
  let mouseX = viewW / 2, mouseY = viewH / 2, mouseDown = false, dashQueued = false, skillQueued = false;
  let quizOpen = false, activeQuizIdx = -1;

  // 音效 & Ado 音樂
  let audioCtx = null, muted = false, adoVol = 0.55, adoUrl = '', adoName = '內建 148BPM 暗黑搖滾合成曲';
  let adoAudio = null, adoTimer = null, adoStep = 0, adoPreview = false;
  const ADO_LEAD = [440,0,523.25,587.33,659.25,0,587.33,523.25,440,523.25,659.25,783.99,880,0,783.99,659.25,587.33,0,659.25,587.33,523.25,493.88,440,392,440,0,523.25,659.25,880,783.99,659.25,0];
  const ADO_BASS = [110,110,110,130.81,146.83,146.83,130.81,110,98,98,110,110,130.81,130.81,146.83,164.81];

  function unlockAudio() {
    try {
      if (!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)();
      if (audioCtx.state === 'suspended') audioCtx.resume();
    } catch (_) {}
  }
  function tone(f0, f1, dur, vol = 0.05, type = 'square') {
    if (muted || !audioCtx || audioCtx.state !== 'running') return;
    try {
      const now = audioCtx.currentTime, o = audioCtx.createOscillator(), g = audioCtx.createGain();
      o.type = type; o.frequency.setValueAtTime(f0, now);
      o.frequency.exponentialRampToValueAtTime(Math.max(40, f1), now + dur);
      g.gain.setValueAtTime(vol, now); g.gain.exponentialRampToValueAtTime(0.001, now + dur);
      o.connect(g); g.connect(audioCtx.destination); o.start(now); o.stop(now + dur + 0.02);
    } catch (_) {}
  }
  function playSfx(k, x, y) {
    const d = Math.hypot(x - camX - viewW / 2, y - camY - viewH / 2);
    if (d > 850) return;
    const f = clamp(1 - d / 850, 0.15, 1);
    const m = {
      shoot:[520,150,.06,.04,'square'], shuriken:[880,420,.05,.035,'triangle'], sword:[320,95,.14,.06,'sawtooth'],
      laser:[1240,620,.035,.024,'square'], fireball:[260,85,.13,.06,'sawtooth'], bell:[980,1320,.09,.045,'sine'],
      boom:[160,42,.22,.085,'sawtooth'], wave:[660,330,.11,.055,'sine'], colt:[680,190,.05,.045,'square'],
      hit:[260,100,.05,.05,'triangle'], burn:[340,180,.04,.03,'sawtooth'], block:[980,1380,.09,.065,'sine'],
      die:[220,52,.24,.09,'sawtooth'], dash:[320,740,.09,.05,'triangle'], pu:[560,1120,.14,.07,'sine'],
      hero:[440,1320,.2,.08,'triangle'], quiz_shot:[740,1180,.08,.05,'square'], quiz_hit:[420,180,.15,.07,'sawtooth'],
      quiz_ok:[523,1046,.15,.07,'sine'], quiz_bad:[180,105,.16,.08,'sawtooth'], quiz_aoe:[587,1174,.28,.08,'triangle'],
      tinv:[1080,1480,.07,.05,'sine']
    }[k];
    if (m) tone(m[0], m[1], m[2], m[3] * f, m[4]);
  }
  function startAdoMusic(preview = false) {
    unlockAudio(); stopAdoMusic(true); adoPreview = preview;
    if (!preview && appState === 'playing') {
      $('musicBannerText').textContent = '♪ PLAYING · ' + adoName;
      $('musicBanner').classList.remove('hidden');
    }
    if (adoUrl) {
      try {
        adoAudio = new Audio(adoUrl); adoAudio.loop = true; adoAudio.volume = muted ? 0 : adoVol;
        adoAudio.play().catch(() => startAdoSynth());
        return;
      } catch (_) {}
    }
    startAdoSynth();
  }
  function startAdoSynth() {
    if (adoTimer) clearInterval(adoTimer);
    adoStep = 0;
    adoTimer = setInterval(() => {
      if (muted || !audioCtx || audioCtx.state !== 'running') return;
      const v = adoVol * 0.08, lead = ADO_LEAD[adoStep % ADO_LEAD.length], bass = ADO_BASS[(adoStep >> 1) % ADO_BASS.length];
      if (lead) tone(lead, lead * 0.995, 0.11, v, 'sawtooth');
      if (adoStep % 2 === 0) tone(bass, bass * 0.96, 0.14, v * 0.9, 'square');
      if (adoStep % 4 === 0) tone(145, 48, 0.08, v * 1.15, 'triangle');
      adoStep++;
    }, Math.round(60000 / 148 / 4));
  }
  function stopAdoMusic(imm = false) {
    adoPreview = false; $('musicBanner').classList.add('hidden');
    if (adoTimer) { clearInterval(adoTimer); adoTimer = null; }
    if (adoAudio) { try { adoAudio.pause(); adoAudio.currentTime = 0; } catch (_) {} adoAudio = null; }
  }

  function spawnParts(x, y, col, cnt, spd = 160, sz = 4) {
    for (let i = 0; i < cnt; i++) {
      if (particles.length >= 240) particles.shift();
      const a = Math.random() * Math.PI * 2, s = spd * (0.35 + Math.random() * 0.65);
      particles.push({ x, y, vx: Math.cos(a) * s, vy: Math.sin(a) * s, col, life: 0.25 + Math.random() * 0.18, max: 0.43, sz });
    }
  }
  function spawnFloat(x, y, txt, col) {
    if (floats.length >= 40) floats.shift();
    floats.push({ x, y, txt, col, life: 0.8, max: 0.8 });
  }
  function applyEvent(ev) {
    const k = ev[0], x = ev[1], y = ev[2];
    if (k === 'blk') { spawnParts(x, y, '#bae6fd', 6, 150, 3); spawnFloat(x, y - 20, 'BLOCKED', '#7dd3fc'); playSfx('block', x, y); }
    else if (k === 'hit') { spawnParts(x, y, '#fca5a5', 5, 130, 3); playSfx('hit', x, y); }
    else if (k === 'burn') { spawnParts(x, y, '#fb923c', 4, 90, 3); spawnFloat(x, y - 18, '-2.5 🔥', '#fb923c'); playSfx('burn', x, y); }
    else if (k === 'boom') { spawnParts(x, y, '#fde047', 16, 250, 5); spawnParts(x, y, '#fb923c', 10, 190, 4); playSfx('boom', x, y); }
    else if (k === 'die') { spawnParts(x, y, ev[3] || '#f87171', 16, 220, 5); playSfx('die', x, y); }
    else if (k === 'pu') {
      const pt = ev[3], c = pt === 'med' ? '#4ade80' : (pt === 'shield' ? '#fbbf24' : (pt === 'hero' ? '#f0abfc' : '#fde047'));
      spawnParts(x, y, c, pt === 'hero' ? 18 : 10, 200, 4);
      spawnFloat(x, y - 20, ev[4] || (pt === 'med' ? '+40 HP' : (pt === 'shield' ? '戰鬥護盾 3s' : '疾風加速!')), c);
      playSfx(pt === 'hero' ? 'hero' : 'pu', x, y);
    }
    else if (k === 'sfx') playSfx(ev[3], x, y);
    else if (k === 'ds') playSfx('dash', x, y);
    else if (k === 'tinv') { spawnParts(x, y, '#4ade80', 6, 140, 3); spawnFloat(x, y - 22, '永遠無敵!', '#86efac'); playSfx('tinv', x, y); }
    else if (k === 'qhit') { spawnParts(x, y, '#4ade80', 10, 150, 4); spawnFloat(x, y - 24, '🐍 回答Python題!', '#86efac'); playSfx('quiz_hit', x, y); }
    else if (k === 'qok') { spawnParts(x, y, '#4ade80', 8, 130, 3); spawnFloat(x, y - 22, '✅ Python過關!', '#4ade80'); playSfx('quiz_ok', x, y); }
    else if (k === 'qbad') { spawnParts(x, y, '#f87171', 6, 110, 3); spawnFloat(x, y - 22, '❌ SyntaxError!', '#fca5a5'); playSfx('quiz_bad', x, y); }
    else if (k === 'qaoe') {
      rings.push({ x, y, r: 24, maxR: ev[3] || TEACHER_SKILL_R, life: 0.55, max: 0.55 });
      spawnParts(x, y, '#4ade80', 18, 250, 4);
      spawnFloat(x, y - 34, ev[4] > 0 ? `📢 全體隨堂考! (${ev[4]}人)` : '📢 全體隨堂考!', '#86efac');
      playSfx('quiz_aoe', x, y);
    }
  }

  // WebSocket 連線
  function wsSend(obj) {
    if (ws && ws.readyState === WebSocket.OPEN) {
      try { ws.send(JSON.stringify(obj)); } catch (_) {}
    }
  }
  function connectWS() {
    if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) return;
    const proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
    ws = new WebSocket(`${proto}//${location.host}/ws`);
    ws.onopen = () => {
      wsConnected = true;
      $('netDot').className = 'dot';
      $('netText').textContent = '🐍 已連線 Python 伺服器';
      if (appState === 'playing') wsSend({ t: 'join', name: myName, skin: mySkin });
    };
    ws.onclose = () => {
      wsConnected = false;
      $('netDot').className = 'dot err';
      $('netText').textContent = '連線中斷，嘗試重連...';
      if (appState === 'playing') {
        $('ovTitle').textContent = '與 Python 伺服器斷線';
        $('ovSub').textContent = '請確認 python pixel_arena_web.py 仍在執行';
        $('ovBtn').style.display = 'inline-block';
        $('overlay').classList.remove('hidden');
      }
      setTimeout(connectWS, 1500);
    };
    ws.onmessage = ev => {
      let msg; try { msg = JSON.parse(ev.data); } catch (_) { return; }
      if (msg.t === 'welcome') {
        myId = msg.id;
        aiFillServer = !!msg.aiFill;
        updateAiBtn();
        $('overlay').classList.add('hidden');
      } else if (msg.t === 'full') {
        $('lobbyMsg').textContent = '伺服器人數已滿（32/32）！';
        $('lobbyMsg').className = 'err';
      } else if (msg.t === 'quiz_lock') {
        openQuiz(msg.qIdx || 0, msg.by);
      } else if (msg.t === 'quiz_clear') {
        closeQuiz();
      } else if (msg.t === 'snap') {
        aiFillServer = msg.ai === 1;
        updateAiBtn();
        const seen = new Set();
        for (const d of (msg.ents || [])) {
          const id = d[0]; seen.add(id);
          let e = remoteMap.get(id);
          if (!e) { e = { id, x: d[2], y: d[3], tx: d[2], ty: d[3], walk: 0, hitFlash: 0, heroId: '', hp: d[5] }; remoteMap.set(id, e); }
          e.name = d[1]; e.tx = d[2]; e.ty = d[3]; e.aim = d[4];
          if (d[5] < e.hp) { e.hitFlash = 0.09; if (id === myId) { shakeT = 0.12; shakeAmt = 5; } }
          e.hp = d[5]; e.maxHp = d[6]; e.alive = d[7] === 1; e.kills = d[8]; e.deaths = d[9];
          e.skin = { body: d[10], color: d[11], acc: d[12] }; e.color = d[11];
          e.spawnShield = d[13]; e.itemShield = d[14]; e.speedBoost = d[15];
          const prevH = e.heroId;
          e.heroId = d[16]; e.heroTimer = d[17]; e.fireCd = d[18]; e.burnTimer = d[19];
          e.respawn = d[20]; e.quizLocked = d[21] === 1; e.skillCd = d[22]; e.dashCd = d[23]; e.lastKiller = d[24] || '';
          if (id === myId) {
            if (e.heroId === 'ado_awake' && prevH !== 'ado_awake') startAdoMusic(false);
            else if (prevH === 'ado_awake' && e.heroId !== 'ado_awake') stopAdoMusic(false);
          }
        }
        for (const k of remoteMap.keys()) if (!seen.has(k)) remoteMap.delete(k);
        bullets = (msg.buls || []).map(b => ({ x: b[0], y: b[1], vx: b[2], vy: b[3], r: b[4], style: b[5], color: b[6], life: 0.2 }));
        waves = (msg.waves || []).map(w => ({ x: w[0], y: w[1], aim: w[2], halfArc: w[3], r: w[4], maxR: w[5], speed: w[6], awake: w[7] === 1 }));
        (msg.pus || []).forEach((p, i) => { if (pickups[i]) { pickups[i].x = p[0]; pickups[i].y = p[1]; pickups[i].active = p[2] === 1; } });
        (msg.evs || []).forEach(applyEvent);
        killFeed = (msg.kf || []).map(k => ({ k: k[1], v: k[2], sys: k[3] === 1 }));
      }
    };
  }

  // Python 隨堂考視窗
  function openQuiz(idx, by) {
    const q = QUIZZES[idx] || QUIZZES[0];
    activeQuizIdx = idx; quizOpen = true; clearInputs();
    $('skinModal').classList.add('hidden');
    $('quizQuestion').textContent = q.q;
    $('quizCode').textContent = q.code;
    $('quizMsg').textContent = `被 ${by || '電腦老師!'} 命中！答對這題 Python 問題才能繼續移動。`;
    $('quizMsg').style.color = '#86efac';
    $('quizOpts').innerHTML = q.opts.map((o, i) => `<button type="button" class="quiz-opt" data-i="${i}">${String.fromCharCode(65 + i)}. ${esc(o)}</button>`).join('');
    $('quizOpts').querySelectorAll('.quiz-opt').forEach(b => b.addEventListener('click', () => {
      if (Number(b.dataset.i) === q.ans) {
        closeQuiz();
        wsSend({ t: 'quiz_pass' });
      } else {
        const c = $('quizCard'); c.classList.remove('shake'); void c.offsetWidth; c.classList.add('shake');
        $('quizMsg').textContent = '❌ 答錯了！電腦老師搖了搖頭，請重新作答！';
        $('quizMsg').style.color = '#fca5a5';
        tone(180, 105, 0.16, 0.08, 'sawtooth');
      }
    }));
    $('quizModal').classList.remove('hidden');
  }
  function closeQuiz() { quizOpen = false; activeQuizIdx = -1; $('quizModal').classList.add('hidden'); if (appState === 'playing') canvas.focus(); }

  // 角色與造型面板
  function isTeacherUnlocked() { return isTeacherName(appState === 'playing' ? myName : $('nameInput').value); }
  function buildSkinHTML(prefix) {
    const unlocked = isTeacherUnlocked();
    if (!unlocked && mySkin.body === 'teacher') { mySkin.body = 'agent'; mySkin.color = '#38bdf8'; }
    const chars = unlocked ? CHAR_LIST : PUBLIC_CHARS;
    const def = CHAR_MAP[mySkin.body] || CHAR_MAP.agent;
    return `<div class="skin-panel">
      <div class="skin-top">
        <div class="preview-col"><canvas class="skin-preview" id="${prefix}_prev" width="124" height="124"></canvas></div>
        <div class="stat-card">
          <div class="stat-card-head"><span class="stat-char-name">${esc(def.name)}</span><span class="stat-weapon-tag">${esc(def.weapon)}</span></div>
          <div class="stat-grid">
            <div class="stat-pill"><span class="k">血量</span><span class="v">${def.id === 'teacher' ? '∞無敵' : def.hp}</span></div>
            <div class="stat-pill"><span class="k">攻速</span><span class="v">${def.fireCd}s</span></div>
            <div class="stat-pill"><span class="k">傷害</span><span class="v">${def.dmg}</span></div>
            <div class="stat-pill"><span class="k">移速</span><span class="v">${def.speedMult}x</span></div>
          </div>
          <div class="stat-desc">${esc(def.desc)}</div>
        </div>
      </div>
      <div>
        <div class="sec-label">選擇角色（${unlocked ? '🔓 已解鎖隱藏角色：電腦老師！' : '7 位專屬武器'}）</div>
        <div class="char-btns">${chars.map(c => `<button type="button" class="char-btn ${c.id==='ado'?'ado-char':''} ${c.id==='teacher'?'teacher-char':''} ${mySkin.body===c.id?'active':''}" data-body="${c.id}">${c.id==='teacher'?'💻 ':''}${esc(c.name)}</button>`).join('')}</div>
      </div>
      <div>
        <div class="sec-label">主配色</div>
        <div class="color-grid">${COLOR_PALETTE.map(h => `<button type="button" class="swatch ${mySkin.color===h?'active':''}" data-col="${h}" style="background:${h}"></button>`).join('')}</div>
      </div>
      <div>
        <div class="sec-label">頭飾配件</div>
        <div class="acc-btns">${ACC_LIST.map(a => `<button type="button" class="acc-btn ${mySkin.acc===a.id?'active':''}" data-acc="${a.id}">${esc(a.name)}</button>`).join('')}</div>
      </div>
      <div class="skin-actions">
        <button type="button" class="js-ado ado-preset-btn">🌹 一鍵套用 Ado 藍薔薇</button>
        <button type="button" class="js-rand">🎲 隨機造型</button>
      </div>
      <div class="ado-music-box">
        <div class="ado-music-row">
          <span class="ado-track-name">🎵 ${esc(adoName)}</span>
          <button type="button" class="js-load">匯入歌曲</button>
          <button type="button" class="js-test">${adoPreview ? '⏹ 停止' : '▶ 試聽'}</button>
        </div>
      </div>
    </div>`;
  }
  function bindSkin(root) {
    root.querySelectorAll('.char-btn').forEach(b => b.addEventListener('click', () => { mySkin.body = b.dataset.body; mySkin.color = CHAR_MAP[mySkin.body].defaultColor; onSkinChange(); }));
    root.querySelectorAll('.swatch').forEach(b => b.addEventListener('click', () => { mySkin.color = b.dataset.col; onSkinChange(); }));
    root.querySelectorAll('.acc-btn').forEach(b => b.addEventListener('click', () => { mySkin.acc = b.dataset.acc; onSkinChange(); }));
    root.querySelector('.js-ado').addEventListener('click', () => { mySkin = { body: 'ado', color: '#2563eb', acc: 'rose' }; onSkinChange(); });
    root.querySelector('.js-rand').addEventListener('click', () => {
      const pool = isTeacherUnlocked() ? CHAR_LIST : PUBLIC_CHARS;
      const c = pool[Math.floor(Math.random() * pool.length)];
      mySkin = { body: c.id, color: COLOR_PALETTE[Math.floor(Math.random() * COLOR_PALETTE.length)], acc: ACC_LIST[Math.floor(Math.random() * ACC_LIST.length)].id };
      onSkinChange();
    });
    root.querySelector('.js-load').addEventListener('click', () => $('adoFileInput').click());
    root.querySelector('.js-test').addEventListener('click', () => { if (adoPreview) stopAdoMusic(true); else startAdoMusic(true); refreshSkins(); });
  }
  function refreshSkins() {
    $('lobbySkinHost').innerHTML = buildSkinHTML('lobby'); bindSkin($('lobbySkinHost'));
    $('modalSkinHost').innerHTML = buildSkinHTML('modal'); bindSkin($('modalSkinHost'));
  }
  function onSkinChange() {
    try { if (mySkin.body !== 'teacher') localStorage.setItem('pa23_pyweb_skin', JSON.stringify(mySkin)); } catch (_) {}
    refreshSkins();
    if (appState === 'playing') wsSend({ t: 'skin', skin: mySkin });
  }

  // 輸入事件
  function isTyping() { const el = document.activeElement; return el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA'); }
  function isModal() { return !$('skinModal').classList.contains('hidden') || quizOpen; }
  function clearInputs() { for (const k in keys) delete keys[k]; mouseDown = false; dashQueued = false; skillQueued = false; }

  window.addEventListener('keydown', e => {
    if (quizOpen || isTyping()) return;
    if (appState === 'playing' && e.code === 'KeyC' && !e.repeat) {
      if ($('skinModal').classList.contains('hidden')) { clearInputs(); refreshSkins(); $('skinModal').classList.remove('hidden'); }
      else { $('skinModal').classList.add('hidden'); canvas.focus(); }
      return;
    }
    if (isModal()) { if (e.code === 'Escape') { $('skinModal').classList.add('hidden'); canvas.focus(); } return; }
    if (appState === 'playing') {
      if (['ArrowUp','ArrowDown','ArrowLeft','ArrowRight','Space'].includes(e.code)) e.preventDefault();
      if ((e.code === 'Space' || e.code === 'ShiftLeft' || e.code === 'ShiftRight') && !keys[e.code]) dashQueued = true;
      if (e.code === 'KeyE' && !e.repeat) skillQueued = true;
    }
    keys[e.code] = true;
  });
  window.addEventListener('keyup', e => { delete keys[e.code]; });
  window.addEventListener('blur', clearInputs);
  canvas.addEventListener('mousemove', e => { const r = canvas.getBoundingClientRect(); mouseX = e.clientX - r.left; mouseY = e.clientY - r.top; });
  canvas.addEventListener('mousedown', e => { if (e.button === 0 && appState === 'playing' && !isModal()) { unlockAudio(); canvas.focus(); mouseDown = true; } });
  window.addEventListener('mouseup', e => { if (e.button === 0) mouseDown = false; });
  canvas.addEventListener('contextmenu', e => e.preventDefault());

  // 繪圖函式
  function drawGun(c, aim, col, len, off = 0) {
    c.save(); c.rotate(aim);
    c.fillStyle = '#0f172a'; c.fillRect(6, off - 3, len, 6);
    c.fillStyle = col; c.fillRect(10, off - 2, len - 4, 4);
    c.restore();
  }
  function drawChar(c, e, x, y, sc, now) {
    c.save(); c.translate(x, y); c.scale(sc, sc);
    const bob = Math.sin(e.walk || 0) * 1.4, body = (e.skin && e.skin.body) || 'agent', col = (e.skin && e.skin.color) || '#38bdf8';
    c.fillStyle = 'rgba(0,0,0,0.42)'; c.beginPath(); c.ellipse(0, 12, 13, 6, 0, 0, Math.PI * 2); c.fill();
    if (e.burnTimer > 0) { c.fillStyle = 'rgba(251,146,60,0.32)'; c.beginPath(); c.arc(0, 0, PLAYER_R + 8, 0, Math.PI * 2); c.fill(); }
    if (e.heroId === 'colt') { c.strokeStyle = 'rgba(251,191,36,0.88)'; c.lineWidth = 2.5; c.beginPath(); c.arc(0, 0, PLAYER_R + 13, 0, Math.PI * 2); c.stroke(); }
    else if (e.heroId === 'ado_awake') { c.strokeStyle = 'rgba(96,165,250,0.92)'; c.lineWidth = 3; c.beginPath(); c.arc(0, 0, PLAYER_R + 14, 0, Math.PI * 2); c.stroke(); }
    else if (isTeacherEnt(e)) { c.strokeStyle = 'rgba(74,222,128,0.82)'; c.lineWidth = 2.5; c.beginPath(); c.arc(0, 0, PLAYER_R + 12, 0, Math.PI * 2); c.stroke(); }
    if (e.quizLocked) { c.save(); c.strokeStyle = '#4ade80'; c.lineWidth = 2.5; c.setLineDash([4, 3]); c.strokeRect(-21, -21, 42, 42); c.restore(); }
    if (e.spawnShield > 0 && (e.spawnShield > 1 || Math.floor(now / 90) % 2 === 0)) {
      c.save(); c.rotate(now * 0.004); c.strokeStyle = '#7dd3fc'; c.lineWidth = 2.4; c.setLineDash([6, 4]);
      c.beginPath(); c.arc(0, 0, PLAYER_R + 8, 0, Math.PI * 2); c.stroke(); c.restore();
    }
    if (e.itemShield > 0 && (e.itemShield > 1 || Math.floor(now / 90) % 2 === 0)) {
      c.strokeStyle = '#38bdf8'; c.lineWidth = 3; c.beginPath(); c.arc(0, 0, PLAYER_R + 11, 0, Math.PI * 2); c.stroke();
      c.strokeStyle = '#fbbf24'; c.lineWidth = 1.8; c.beginPath(); c.arc(0, 0, PLAYER_R + 14.5, 0, Math.PI * 2); c.stroke();
    }
    if (e.heroId === 'colt') {
      c.fillStyle = '#1d4ed8'; c.fillRect(-10, -2 + bob, 20, 14);
      c.fillStyle = '#facc15'; c.fillRect(3, 1 + bob, 4, 4);
      c.fillStyle = '#dc2626'; c.fillRect(-7, -3 + bob, 14, 3);
      c.fillStyle = '#fde68a'; c.fillRect(-8, -13 + bob, 16, 11);
      c.fillStyle = '#ef4444'; c.fillRect(-9, -19 + bob, 18, 7); c.fillRect(-5, -22 + bob, 12, 4);
      c.fillStyle = '#0f172a'; c.fillRect(-5, -9 + bob, 3, 3); c.fillRect(2, -9 + bob, 3, 3);
      drawGun(c, e.aim, '#cbd5e1', 15, -8); drawGun(c, e.aim, '#cbd5e1', 15, 8);
    } else if (body === 'ado') {
      const sw = Math.sin(now * 0.006 + (e.walk || 0)) * 2;
      c.fillStyle = '#020617'; c.fillRect(-12 + sw * 0.4, -14 + bob, 24, 26);
      c.fillStyle = '#1d4ed8'; c.fillRect(-11 + sw * 0.5, -2 + bob, 3, 13); c.fillRect(8 + sw * 0.5, -2 + bob, 3, 13);
      c.fillStyle = '#0f172a'; c.fillRect(-10, -2 + bob, 20, 14);
      c.fillStyle = '#f8fafc'; c.fillRect(-4, -2 + bob, 8, 11);
      c.fillStyle = '#020617'; c.fillRect(-4, bob, 8, 3); c.fillStyle = '#2563eb'; c.fillRect(-1.5, bob, 3, 3);
      c.fillStyle = '#fff1f2'; c.fillRect(-7.5, -13 + bob, 15, 11);
      c.fillStyle = '#020617'; c.fillRect(-9, -17 + bob, 18, 6); c.fillRect(-2, -20 + bob, 2, 4);
      c.fillStyle = '#2563eb'; c.fillRect(-5.5, -9 + bob, 3.5, 3.5); c.fillRect(2, -9 + bob, 3.5, 3.5);
      c.fillStyle = '#0f172a'; c.fillRect(4.5, -4.5 + bob, 1.3, 1.3);
      c.fillStyle = '#1d4ed8'; c.beginPath(); c.arc(-9, -13 + bob, 4.5, 0, Math.PI * 2); c.fill();
      c.fillStyle = '#60a5fa'; c.beginPath(); c.arc(-9, -13 + bob, 2.2, 0, Math.PI * 2); c.fill();
      drawGun(c, e.aim, '#93c5fd', 14, 0);
    } else if (body === 'teacher') {
      c.fillStyle = '#1e293b'; c.fillRect(-11, -2 + bob, 22, 14);
      c.fillStyle = '#f8fafc'; c.fillRect(-4, -2 + bob, 8, 11);
      c.fillStyle = '#22c55e'; c.fillRect(-1.5, bob, 3, 9);
      c.fillStyle = '#fde68a'; c.fillRect(-8, -13 + bob, 16, 11);
      c.fillStyle = '#0f172a'; c.fillRect(-9, -17 + bob, 18, 6);
      c.fillStyle = '#020617'; c.fillRect(-8, -9 + bob, 7, 5); c.fillRect(1, -9 + bob, 7, 5);
      c.fillStyle = '#4ade80'; c.fillRect(-7, -8 + bob, 5, 3); c.fillRect(2, -8 + bob, 5, 3);
      drawGun(c, e.aim, '#4ade80', 14, 0);
    } else if (body === 'mecha') {
      c.fillStyle = '#334155'; c.fillRect(-12, -12 + bob, 24, 24);
      c.fillStyle = col; c.fillRect(-9, -9 + bob, 18, 5); c.fillRect(-1, -19 + bob, 2, 7);
      drawGun(c, e.aim, '#22d3ee', 15, -8); drawGun(c, e.aim, '#22d3ee', 15, 8);
    } else if (body === 'ninja') {
      c.fillStyle = '#1e1b4b'; c.fillRect(-10, -12 + bob, 20, 24);
      c.fillStyle = col; c.fillRect(-11, -13 + bob, 22, 4);
      c.fillStyle = '#fde68a'; c.fillRect(-7, -8 + bob, 14, 5);
      c.fillStyle = '#0f172a'; c.fillRect(-5, -7 + bob, 3, 3); c.fillRect(2, -7 + bob, 3, 3);
      drawGun(c, e.aim, '#e2e8f0', 12, 0);
    } else if (body === 'knight') {
      c.fillStyle = '#64748b'; c.fillRect(-11, -13 + bob, 22, 25);
      c.fillStyle = col; c.fillRect(-3, -20 + bob, 6, 7);
      c.fillStyle = '#0f172a'; c.fillRect(-8, -8 + bob, 16, 3); c.fillRect(-2, -8 + bob, 4, 8);
      drawGun(c, e.aim, '#fde047', 17, 0);
    } else if (body === 'mage') {
      c.fillStyle = col; c.fillRect(-11, -4 + bob, 22, 16);
      c.fillStyle = '#fde68a'; c.fillRect(-7, -12 + bob, 14, 9);
      c.fillStyle = '#312e81'; c.beginPath(); c.moveTo(-13, -11 + bob); c.lineTo(13, -11 + bob); c.lineTo(0, -24 + bob); c.fill();
      drawGun(c, e.aim, '#fb923c', 15, 0);
    } else if (body === 'cat') {
      c.fillStyle = col; c.fillRect(-10, -11 + bob, 20, 23);
      c.beginPath(); c.moveTo(-10, -11 + bob); c.lineTo(-7, -19 + bob); c.lineTo(-2, -11 + bob); c.fill();
      c.beginPath(); c.moveTo(10, -11 + bob); c.lineTo(7, -19 + bob); c.lineTo(2, -11 + bob); c.fill();
      c.fillStyle = '#0f172a'; c.fillRect(-5, -7 + bob, 3, 3); c.fillRect(2, -7 + bob, 3, 3);
      drawGun(c, e.aim, '#fde047', 13, 0);
    } else {
      c.fillStyle = col; c.fillRect(-10, -11 + bob, 20, 23);
      c.fillStyle = '#0f172a'; c.fillRect(-8, -8 + bob, 16, 5);
      c.fillStyle = '#e0f2fe'; c.fillRect(-6, -7 + bob, 5, 2); c.fillRect(2, -7 + bob, 4, 2);
      drawGun(c, e.aim, '#94a3b8', 14, 0);
    }
    const acc = !e.heroId && e.skin && e.skin.acc;
    if (acc === 'crown') { c.fillStyle = '#facc15'; c.fillRect(-7, -20 + bob, 14, 5); c.fillRect(-7, -23 + bob, 3, 4); c.fillRect(-1.5, -24 + bob, 3, 5); c.fillRect(4, -23 + bob, 3, 4); }
    else if (acc === 'halo') { c.strokeStyle = '#fde047'; c.lineWidth = 2; c.beginPath(); c.ellipse(0, -21 + bob, 9, 3, 0, 0, Math.PI * 2); c.stroke(); }
    else if (acc === 'shades') { c.fillStyle = '#020617'; c.fillRect(-8, -8 + bob, 7, 4); c.fillRect(1, -8 + bob, 7, 4); }
    else if (acc === 'horns') { c.fillStyle = '#ef4444'; c.fillRect(-9, -20 + bob, 3, 6); c.fillRect(6, -20 + bob, 3, 6); }
    else if (acc === 'rose') { c.fillStyle = '#1d4ed8'; c.beginPath(); c.arc(9, -13 + bob, 5, 0, Math.PI * 2); c.fill(); c.fillStyle = '#38bdf8'; c.beginPath(); c.arc(9, -13 + bob, 2.5, 0, Math.PI * 2); c.fill(); }
    if (e.hitFlash > 0) { c.fillStyle = 'rgba(255,255,255,0.58)'; c.beginPath(); c.arc(0, 0, PLAYER_R + 1, 0, Math.PI * 2); c.fill(); }
    c.restore();
  }

  function updateAiBtn() {
    const b = $('aiToggleBtn');
    b.textContent = aiFillServer ? '🤖 AI:開' : '🤖 AI:關';
    b.className = 'mini-btn ' + (aiFillServer ? 'ai-on' : 'ai-off');
  }

  function copyText(t, btn, orig) {
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(t).catch(() => {});
    const ta = document.createElement('textarea'); ta.value = t; document.body.appendChild(ta); ta.select();
    try { document.execCommand('copy'); } catch (_) {}
    ta.remove();
    if (btn) { btn.textContent = '已複製!'; setTimeout(() => { btn.textContent = orig; }, 1400); }
  }

  // 主迴圈
  let lastTs = performance.now(), inpAcc = 0, hudAcc = 0;
  function loop(now) {
    const dt = clamp((now - lastTs) / 1000, 0.001, 0.05); lastTs = now;

    // 傳送操作輸入到 Python 伺服器（30Hz）
    if (appState === 'playing' && wsConnected) {
      inpAcc += dt;
      if (inpAcc >= 0.033) {
        inpAcc = 0;
        let mx = 0, my = 0;
        if (!isModal()) {
          if (keys.KeyW || keys.ArrowUp) my -= 1;
          if (keys.KeyS || keys.ArrowDown) my += 1;
          if (keys.KeyA || keys.ArrowLeft) mx -= 1;
          if (keys.KeyD || keys.ArrowRight) mx += 1;
          const l = Math.hypot(mx, my); if (l > 1) { mx /= l; my /= l; }
        }
        const me = remoteMap.get(myId);
        const aim = me ? Math.atan2(mouseY + camY - me.y, mouseX + camX - me.x) : 0;
        wsSend({ t: 'inp', mx: +mx.toFixed(2), my: +my.toFixed(2), aim: +aim.toFixed(2), fire: !isModal() && mouseDown, dash: dashQueued, skill: skillQueued });
        dashQueued = false; skillQueued = false;
      }
    }

    // 插值與粒子更新
    const lf = clamp(dt * 15, 0, 1);
    for (const e of remoteMap.values()) {
      if (e.alive && Math.hypot(e.tx - e.x, e.ty - e.y) < 220) { e.x += (e.tx - e.x) * lf; e.y += (e.ty - e.y) * lf; }
      else { e.x = e.tx; e.y = e.ty; }
      e.walk += dt * 11;
      for (const k of ['hitFlash','fireCd','skillCd','dashCd','spawnShield','itemShield','speedBoost','heroTimer','burnTimer']) {
        if (e[k] > 0) e[k] = Math.max(0, e[k] - dt);
      }
    }
    for (let i = bullets.length - 1; i >= 0; i--) { bullets[i].x += bullets[i].vx * dt; bullets[i].y += bullets[i].vy * dt; bullets[i].life -= dt; if (bullets[i].life <= 0) bullets.splice(i, 1); }
    for (let i = waves.length - 1; i >= 0; i--) { waves[i].r += waves[i].speed * dt; if (waves[i].r >= waves[i].maxR) waves.splice(i, 1); }
    for (let i = particles.length - 1; i >= 0; i--) { const p = particles[i]; p.x += p.vx * dt; p.y += p.vy * dt; p.vx *= 0.92; p.vy *= 0.92; p.life -= dt; if (p.life <= 0) particles.splice(i, 1); }
    for (let i = floats.length - 1; i >= 0; i--) { floats[i].y -= 30 * dt; floats[i].life -= dt; if (floats[i].life <= 0) floats.splice(i, 1); }
    for (let i = rings.length - 1; i >= 0; i--) { const rg = rings[i]; rg.life -= dt; const pr = 1 - clamp(rg.life / rg.max, 0, 1); rg.r = 24 + (rg.maxR - 24) * (1 - (1 - pr) ** 2); if (rg.life <= 0) rings.splice(i, 1); }
    if (shakeT > 0) shakeT = Math.max(0, shakeT - dt);

    const me = appState === 'playing' ? remoteMap.get(myId) : null;
    if (me) {
      camX += (clamp(me.x - viewW / 2, 0, Math.max(0, WORLD_SIZE - viewW)) - camX) * clamp(dt * 9, 0, 1);
      camY += (clamp(me.y - viewH / 2, 0, Math.max(0, WORLD_SIZE - viewH)) - camY) * clamp(dt * 9, 0, 1);
    } else {
      const t = now * 0.00022;
      camX = clamp(1200 + Math.cos(t) * 240 - viewW / 2, 0, Math.max(0, WORLD_SIZE - viewW));
      camY = clamp(1200 + Math.sin(t) * 200 - viewH / 2, 0, Math.max(0, WORLD_SIZE - viewH));
    }

    // 渲染世界
    const sx = camX + (shakeT > 0 ? (Math.random() - 0.5) * shakeAmt * 2 : 0);
    const sy = camY + (shakeT > 0 ? (Math.random() - 0.5) * shakeAmt * 2 : 0);
    ctx.fillStyle = '#0d1520'; ctx.fillRect(0, 0, viewW, viewH);
    ctx.strokeStyle = 'rgba(51,65,85,0.28)'; ctx.lineWidth = 1; ctx.beginPath();
    for (let x = Math.floor(sx / 80) * 80; x <= sx + viewW + 80; x += 80) { ctx.moveTo(x - sx, 0); ctx.lineTo(x - sx, viewH); }
    for (let y = Math.floor(sy / 80) * 80; y <= sy + viewH + 80; y += 80) { ctx.moveTo(0, y - sy); ctx.lineTo(viewW, y - sy); }
    ctx.stroke();
    ctx.strokeStyle = 'rgba(56,189,248,0.14)'; ctx.lineWidth = 2; ctx.strokeRect(940 - sx, 940 - sy, 520, 520);
    for (const w of WALLS) {
      const wx = w.x - sx, wy = w.y - sy;
      if (wx + w.w < -20 || wx > viewW + 20 || wy + w.h < -20 || wy > viewH + 20) continue;
      ctx.fillStyle = w.t === 'stone' ? '#334155' : '#78350f'; ctx.fillRect(wx, wy, w.w, w.h);
      ctx.fillStyle = w.t === 'stone' ? '#475569' : '#92400e'; ctx.fillRect(wx + 2, wy + 2, w.w - 4, w.t === 'stone' ? 5 : w.h - 4);
    }

    for (let i = 0; i < pickups.length; i++) {
      const p = pickups[i]; if (!p.active) continue;
      const px = p.x - sx, py = p.y - sy + Math.sin(now * 0.005 + i) * 3;
      if (p.type === 'med') { ctx.fillStyle = '#f8fafc'; ctx.fillRect(px - 10, py - 9, 20, 18); ctx.fillStyle = '#22c55e'; ctx.fillRect(px - 3, py - 6, 6, 12); ctx.fillRect(px - 6, py - 3, 12, 6); }
      else if (p.type === 'shield') { ctx.fillStyle = '#1d4ed8'; ctx.strokeStyle = '#fbbf24'; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(px, py, 11, 0, Math.PI * 2); ctx.fill(); ctx.stroke(); }
      else if (p.type === 'speed') { ctx.fillStyle = '#fde047'; ctx.beginPath(); ctx.moveTo(px + 3, py - 12); ctx.lineTo(px - 7, py + 1); ctx.lineTo(px, py + 1); ctx.lineTo(px - 3, py + 12); ctx.lineTo(px + 7, py - 1); ctx.lineTo(px, py - 1); ctx.fill(); }
      else if (p.type === 'hero') {
        ctx.strokeStyle = 'rgba(240,171,252,0.8)'; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(px, py, 20 + Math.sin(now * 0.008) * 5, 0, Math.PI * 2); ctx.stroke();
        ctx.save(); ctx.translate(px, py); ctx.rotate(now * 0.0025);
        ctx.fillStyle = '#c026d3'; ctx.strokeStyle = '#fde047'; ctx.lineWidth = 2.5;
        ctx.beginPath(); ctx.moveTo(0, -13); ctx.lineTo(13, 0); ctx.lineTo(0, 13); ctx.lineTo(-13, 0); ctx.closePath(); ctx.fill(); ctx.stroke(); ctx.restore();
      }
    }

    if (me && me.alive && isTeacherEnt(me)) {
      ctx.save(); ctx.strokeStyle = (me.skillCd || 0) <= 0.05 ? 'rgba(74,222,128,0.3)' : 'rgba(148,163,184,0.14)';
      ctx.lineWidth = 2; ctx.setLineDash([10, 8]); ctx.beginPath(); ctx.arc(me.x - sx, me.y - sy, TEACHER_SKILL_R, 0, Math.PI * 2); ctx.stroke(); ctx.restore();
    }
    for (const rg of rings) {
      ctx.save(); ctx.globalAlpha = clamp(rg.life / rg.max, 0, 1); ctx.strokeStyle = '#4ade80'; ctx.lineWidth = 4;
      ctx.beginPath(); ctx.arc(rg.x - sx, rg.y - sy, rg.r, 0, Math.PI * 2); ctx.stroke(); ctx.restore();
    }

    for (const e of remoteMap.values()) {
      if (!e.alive) continue;
      const ex = e.x - sx, ey = e.y - sy;
      if (ex < -60 || ex > viewW + 60 || ey < -60 || ey > viewH + 60) continue;
      drawChar(ctx, e, ex, ey, 1, now);
      const isT = isTeacherEnt(e), isB = !isT && e.maxHp >= HERO_HP, bw = (isB || isT) ? 54 : 34, bh = (isB || isT) ? 6 : 3;
      ctx.fillStyle = '#020617'; ctx.fillRect(ex - bw / 2 - 1, ey - 31, bw + 2, bh + 2);
      ctx.fillStyle = isT ? '#4ade80' : (isB ? (e.heroId === 'ado_awake' ? '#60a5fa' : '#facc15') : (e.id === myId ? '#38bdf8' : '#22c55e'));
      ctx.fillRect(ex - bw / 2, ey - 30, isT ? bw : bw * clamp(e.hp / (e.maxHp || 100), 0, 1), bh);
      ctx.font = 'bold 11px sans-serif'; ctx.textAlign = 'center';
      ctx.fillStyle = isT ? '#86efac' : (isB ? '#fef08a' : (e.id === myId ? '#7dd3fc' : '#f1f5f9'));
      const pfx = isT ? '💻 ' : (e.heroId === 'colt' ? '👑 ' : (e.heroId === 'ado_awake' ? '🌹★ ' : (e.skin.body === 'ado' ? '🌹 ' : '')));
      ctx.fillText(pfx + e.name + (isT ? ' [∞]' : (isB ? ` [${Math.ceil(e.hp)}]` : '')), ex, ey - 35);
      if (e.quizLocked) { ctx.fillStyle = '#4ade80'; ctx.fillText('🐍 Python解題中...', ex, ey - 49); }
    }

    for (const b of bullets) {
      const bx = b.x - sx, by = b.y - sy;
      if (b.style === 'python_quiz') {
        ctx.fillStyle = '#052e16'; ctx.fillRect(bx - 10, by - 7, 20, 14);
        ctx.strokeStyle = '#4ade80'; ctx.strokeRect(bx - 10, by - 7, 20, 14);
        ctx.fillStyle = '#fde047'; ctx.font = 'bold 9px monospace'; ctx.textAlign = 'center'; ctx.fillText('PY', bx, by + 3);
      } else if (b.style === 'shuriken') {
        ctx.save(); ctx.translate(bx, by); ctx.rotate(now * 0.028); ctx.fillStyle = '#e2e8f0'; ctx.fillRect(-7, -2, 14, 4); ctx.fillRect(-2, -7, 4, 14); ctx.restore();
      } else if (b.style === 'sword') {
        ctx.save(); ctx.translate(bx, by); ctx.rotate(Math.atan2(b.vy, b.vx)); ctx.fillStyle = '#fef08a'; ctx.fillRect(-10, -3.5, 22, 7); ctx.fillStyle = '#f59e0b'; ctx.fillRect(-12, -7, 4, 14); ctx.restore();
      } else if (b.style === 'laser') {
        ctx.save(); ctx.translate(bx, by); ctx.rotate(Math.atan2(b.vy, b.vx)); ctx.fillStyle = b.color; ctx.fillRect(-9, -2, 18, 4); ctx.fillStyle = '#fff'; ctx.fillRect(-6, -1, 12, 2); ctx.restore();
      } else if (b.style === 'fireball') {
        ctx.fillStyle = '#f97316'; ctx.beginPath(); ctx.arc(bx, by, 7.5, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = '#fef08a'; ctx.beginPath(); ctx.arc(bx, by, 3.8, 0, Math.PI * 2); ctx.fill();
      } else if (b.style === 'bell') {
        ctx.fillStyle = '#fbbf24'; ctx.beginPath(); ctx.arc(bx, by, 6.5, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = '#78350f'; ctx.fillRect(bx - 5, by, 10, 2);
      } else {
        ctx.fillStyle = b.color || '#38bdf8'; ctx.beginPath(); ctx.arc(bx, by, b.r || 4.5, 0, Math.PI * 2); ctx.fill();
      }
    }
    for (const wv of waves) {
      ctx.save(); ctx.globalAlpha = clamp(1 - wv.r / wv.maxR, 0.15, 1);
      ctx.strokeStyle = wv.awake ? '#60a5fa' : '#38bdf8'; ctx.lineWidth = wv.awake ? 7 : 5;
      ctx.beginPath(); ctx.arc(wv.x - sx, wv.y - sy, wv.r, wv.aim - wv.halfArc, wv.aim + wv.halfArc); ctx.stroke();
      ctx.strokeStyle = '#e0f2fe'; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(wv.x - sx, wv.y - sy, Math.max(4, wv.r - 4), wv.aim - wv.halfArc, wv.aim + wv.halfArc); ctx.stroke(); ctx.restore();
    }
    for (const p of particles) { ctx.save(); ctx.globalAlpha = clamp(p.life / p.max, 0, 1); ctx.fillStyle = p.col; ctx.fillRect(p.x - sx - p.sz / 2, p.y - sy - p.sz / 2, p.sz, p.sz); ctx.restore(); }
    ctx.font = 'bold 12px sans-serif'; ctx.textAlign = 'center';
    for (const f of floats) { ctx.save(); ctx.globalAlpha = clamp(f.life / f.max, 0, 1); ctx.fillStyle = f.col; ctx.fillText(f.txt, f.x - sx, f.y - sy); ctx.restore(); }

    // 預覽畫布
    for (const id of ['lobby_prev', 'modal_prev']) {
      const cv = $(id); if (!cv || cv.offsetParent === null) continue;
      const c = cv.getContext('2d'); c.fillStyle = '#09101a'; c.fillRect(0, 0, 124, 124);
      drawChar(c, { skin: mySkin, aim: 0, walk: now * 0.008 }, 62, 68, 1.9, now);
    }

    // 雷達與 HUD
    if (appState === 'playing') {
      const sc = 152 / WORLD_SIZE;
      rctx.fillStyle = '#09101a'; rctx.fillRect(0, 0, 152, 152);
      rctx.fillStyle = '#334155'; WALLS.forEach(w => rctx.fillRect(w.x * sc, w.y * sc, Math.max(1, w.w * sc), Math.max(1, w.h * sc)));
      pickups.forEach(p => {
        if (!p.active) return;
        const rx = p.x * sc, ry = p.y * sc;
        if (p.type === 'hero') {
          rctx.fillStyle = Math.floor(now / 180) % 2 === 0 ? '#f0abfc' : '#fde047';
          rctx.beginPath(); rctx.moveTo(rx, ry - 4.5); rctx.lineTo(rx + 4.5, ry); rctx.lineTo(rx, ry + 4.5); rctx.lineTo(rx - 4.5, ry); rctx.fill();
        } else { rctx.fillStyle = p.type === 'med' ? '#4ade80' : (p.type === 'shield' ? '#38bdf8' : '#fde047'); rctx.fillRect(rx - 1.5, ry - 1.5, 3, 3); }
      });
      for (const e of remoteMap.values()) {
        if (!e.alive) continue;
        const rx = e.x * sc, ry = e.y * sc;
        rctx.fillStyle = e.id === myId ? '#fff' : (isTeacherEnt(e) ? '#4ade80' : (e.heroId ? '#fbbf24' : '#f87171'));
        rctx.fillRect(rx - 1.5, ry - 1.5, e.id === myId ? 4 : 3, e.id === myId ? 4 : 3);
      }

      hudAcc += dt;
      if (hudAcc >= 0.08) {
        hudAcc = 0;
        const list = Array.from(remoteMap.values());
        $('playerCountLabel').textContent = `${list.length} / ${BOOT.maxPlayers}`;
        const sorted = list.slice().sort((a, b) => b.kills - a.kills || a.deaths - b.deaths);
        $('lbList').innerHTML = sorted.slice(0, 5).map((p, i) => `<div class="lb-row ${p.id===myId?'me':''}"><span>${i+1}. ${esc(p.name)}</span><span>${p.kills}</span></div>`).join('');
        $('killFeed').innerHTML = killFeed.map(k => k.sys ? `<div class="kf-item sys">${esc(k.k)}</div>` : `<div class="kf-item"><b style="color:#38bdf8">${esc(k.k)}</b> 擊敗 <b style="color:#f87171">${esc(k.v)}</b></div>`).join('');
        if (me) {
          const isT = isTeacherEnt(me), def = CHAR_MAP[me.skin.body] || CHAR_MAP.agent;
          $('charHudTag').textContent = isT ? '💻 電腦老師 · 永遠無敵' : (me.heroId === 'colt' ? '👑 柯爾特 (BOSS)' : (me.heroId === 'ado_awake' ? '🌹 藍薔薇覺醒 (BOSS)' : def.name));
          $('hpFill').style.width = isT ? '100%' : `${clamp(me.hp / (me.maxHp || 100) * 100, 0, 100)}%`;
          $('hpFill').className = 'bar-fill hp' + (isT ? ' invincible' : (me.heroId === 'colt' ? ' boss-colt' : (me.heroId === 'ado_awake' ? ' boss-ado' : '')));
          $('hpText').textContent = isT ? '∞ / ∞' : `${Math.ceil(me.hp)} / ${me.maxHp}`;
          const cdMax = isT ? def.fireCd : (me.heroId === 'colt' ? 0.2 : (me.heroId === 'ado_awake' ? 0.5 : def.fireCd));
          $('cdFill').style.width = `${clamp((1 - me.fireCd / cdMax) * 100, 0, 100)}%`;
          $('weaponHudName').textContent = me.heroId === 'colt' ? '柯爾特雙左輪' : (me.heroId === 'ado_awake' ? '藍薔薇覺醒聲波' : def.weapon);
          $('cdText').textContent = me.fireCd <= 0.01 ? `就緒 (${cdMax}s)` : `${me.fireCd.toFixed(1)}s`;
          $('dashFill').style.width = `${clamp((1 - (me.dashCd || 0) / DASH_CD) * 100, 0, 100)}%`;
          $('dashText').textContent = (me.dashCd || 0) <= 0.05 ? '衝刺就緒' : `衝刺 ${me.dashCd.toFixed(1)}s`;
          $('kdText').textContent = `擊殺 ${me.kills} / 死亡 ${me.deaths}`;
          const tags = [];
          if (isT) tags.push(`<span class="buff teacher">${(me.skillCd||0)<=0.05 ? '📢 [E] 全體隨堂考就緒' : '📢 [E] 全體隨堂考 '+me.skillCd.toFixed(1)+'s'}</span>`);
          if (me.quizLocked) tags.push('<span class="buff quiz">🐍 解題定身中</span>');
          if (me.spawnShield > 0) tags.push(`<span class="buff spawn">┄ 復活護盾 ${me.spawnShield.toFixed(1)}s</span>`);
          if (me.itemShield > 0) tags.push(`<span class="buff item">◎ 戰鬥護盾 ${me.itemShield.toFixed(1)}s</span>`);
          if (me.speedBoost > 0) tags.push(`<span class="buff speed">⚡ 加速 ${me.speedBoost.toFixed(1)}s</span>`);
          if (me.heroId === 'colt') tags.push(`<span class="buff hero">👑 柯爾特 500HP (${me.heroTimer.toFixed(1)}s)</span>`);
          if (me.heroId === 'ado_awake') tags.push(`<span class="buff ado">🌹 藍薔薇覺醒 500HP (${me.heroTimer.toFixed(1)}s)</span>`);
          if (me.burnTimer > 0) tags.push(`<span class="buff burn">🔥 燃燒 ${me.burnTimer.toFixed(1)}s</span>`);
          $('buffRow').innerHTML = tags.join('');
          if (wsConnected) {
            if (!me.alive) {
              $('ovTitle').textContent = '你被擊敗了';
              $('ovSub').textContent = `${me.lastKiller ? '擊殺者：' + me.lastKiller + ' · ' : ''}${Math.max(0.1, me.respawn).toFixed(1)} 秒後復活`;
              $('ovBtn').style.display = 'none';
              $('overlay').classList.remove('hidden');
            } else $('overlay').classList.add('hidden');
          }
        }
      }
    }
    requestAnimationFrame(loop);
  }

  // 介面綁定
  const shareUrl = /^localhost$|^127\.0\.0\.1$/.test(location.hostname) ? BOOT.lanUrl : location.href;
  $('lanUrlText').textContent = shareUrl;
  $('nameInput').value = myName;
  $('nameInput').addEventListener('input', () => {
    refreshSkins();
    $('lobbyMsg').textContent = isTeacherUnlocked() ? '🔓 已解鎖隱藏角色「電腦老師」！' : '';
  });
  $('copyUrlBtn').addEventListener('click', () => copyText(shareUrl, $('copyUrlBtn'), '複製網址'));
  $('hudCopyBtn').addEventListener('click', () => { copyText(shareUrl, $('hudCopyBtn'), '🔗 網址'); canvas.focus(); });
  $('startBtn').addEventListener('click', () => {
    unlockAudio(); stopAdoMusic(true);
    myName = ($('nameInput').value.trim() || '特工').slice(0, 12);
    if (mySkin.body === 'teacher' && !isTeacherName(myName)) { mySkin.body = 'agent'; mySkin.color = '#38bdf8'; }
    appState = 'playing';
    $('lobby').classList.add('hidden'); $('hud').classList.remove('hidden');
    if (wsConnected) wsSend({ t: 'join', name: myName, skin: mySkin });
    else connectWS();
    canvas.focus();
  });
  $('aiToggleBtn').addEventListener('click', () => { wsSend({ t: 'toggle_ai' }); canvas.focus(); });
  $('openSkinBtn').addEventListener('click', () => { clearInputs(); refreshSkins(); $('skinModal').classList.remove('hidden'); });
  $('closeSkinBtn').addEventListener('click', () => { if (adoPreview) stopAdoMusic(true); $('skinModal').classList.add('hidden'); canvas.focus(); });
  $('muteBtn').addEventListener('click', () => { muted = !muted; $('muteBtn').textContent = muted ? '🔇' : '🔊'; if (adoAudio) adoAudio.volume = muted ? 0 : adoVol; canvas.focus(); });
  $('backBtn').addEventListener('click', () => {
    wsSend({ t: 'leave' }); stopAdoMusic(true); closeQuiz();
    $('skinModal').classList.add('hidden'); $('overlay').classList.add('hidden'); $('hud').classList.add('hidden');
    appState = 'lobby'; myId = ''; $('lobby').classList.remove('hidden'); refreshSkins();
  });
  $('ovBtn').addEventListener('click', () => connectWS());
  $('adoFileInput').addEventListener('change', e => {
    const f = e.target.files && e.target.files[0]; if (!f) return;
    if (adoUrl) try { URL.revokeObjectURL(adoUrl); } catch (_) {}
    adoUrl = URL.createObjectURL(f); adoName = f.name.replace(/\.[^.]+$/, '').slice(0, 26);
    refreshSkins(); e.target.value = '';
  });

  refreshSkins();
  connectWS();
  requestAnimationFrame(loop);
})();
</script>
</body>
</html>
"""


# =============================================================================
# 5. 單埠純 Python HTTP + WebSocket 伺服器與主迴圈
# =============================================================================
async def run_server(port: int, open_browser: bool):
    lan_ip = get_local_ip()
    engine = PythonWebArenaEngine()
    html_bytes = b""

    async def handle_connection(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        cid = None
        try:
            raw_req = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=5.0)
        except Exception:
            try:
                writer.close()
            except Exception:
                pass
            return

        lines = raw_req.decode("latin-1", errors="ignore").split("\r\n")
        if not lines:
            writer.close()
            return
        req_parts = lines[0].split(" ")
        path = req_parts[1].split("?")[0] if len(req_parts) >= 2 else "/"
        headers = {}
        for ln in lines[1:]:
            if ":" in ln:
                k, v = ln.split(":", 1)
                headers[k.strip().lower()] = v.strip()

        # WebSocket 升級（/ws）
        if headers.get("upgrade", "").lower() == "websocket" and "sec-websocket-key" in headers:
            accept = ws_make_accept(headers["sec-websocket-key"])
            resp = (
                "HTTP/1.1 101 Switching Protocols\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
            ).encode("ascii")
            writer.write(resp)
            await writer.drain()

            cid = engine.register_client(writer)
            try:
                while True:
                    opcode, data = await ws_read_message(reader)
                    if opcode is None or opcode == 0x8:  # Close / EOF
                        break
                    if opcode == 0x9:  # Ping -> Pong
                        writer.write(ws_encode_frame(data, 0xA))
                        continue
                    if opcode == 0x1 and data:
                        try:
                            msg = json.loads(data.decode("utf-8"))
                            engine.handle_client_msg(cid, msg)
                        except Exception:
                            pass
            finally:
                engine.unregister_client(cid)
                try:
                    writer.close()
                except Exception:
                    pass
            return

        # 一般 HTTP 請求（提供網頁版主畫面）
        if path in ("/", "/index.html"):
            resp_hdr = (
                "HTTP/1.1 200 OK\r\n"
                "Content-Type: text/html; charset=utf-8\r\n"
                f"Content-Length: {len(html_bytes)}\r\n"
                "Cache-Control: no-cache\r\n"
                "Connection: close\r\n\r\n"
            ).encode("ascii")
            writer.write(resp_hdr + html_bytes)
            await writer.drain()
        else:
            body = b"Not Found"
            resp_hdr = (
                "HTTP/1.1 404 Not Found\r\n"
                "Content-Type: text/plain; charset=utf-8\r\n"
                f"Content-Length: {len(body)}\r\n"
                "Connection: close\r\n\r\n"
            ).encode("ascii")
            writer.write(resp_hdr + body)
            await writer.drain()
        try:
            writer.close()
        except Exception:
            pass

    # 嘗試綁定指定埠口，若已被佔用則自動往後找可用埠口
    server = None
    bound_port = port
    for p in range(port, port + 15):
        try:
            server = await asyncio.start_server(handle_connection, "0.0.0.0", p)
            bound_port = p
            break
        except OSError:
            continue
    if server is None:
        raise RuntimeError(f"無法綁定埠口 {port}~{port + 14}，請改用 --port 指定其他埠口。")

    local_url = f"http://127.0.0.1:{bound_port}"
    lan_url = f"http://{lan_ip}:{bound_port}"
    html_bytes = build_html_page(lan_url)

    print("=" * 62)
    print("  PIXEL ARENA 23+ (Python 網頁多人伺服器) 已啟動！")
    print(f"  👉 本機遊玩網址 : {local_url}")
    print(f"  📡 朋友連線網址 : {lan_url}  （同 Wi-Fi / 區網直接開！）")
    print("  💡 按 Ctrl+C 即可關閉伺服器")
    print("=" * 62)

    if open_browser:
        try:
            webbrowser.open(local_url)
        except Exception:
            pass

    # 60Hz Python 遊戲模擬迴圈 + 20Hz 快照廣播
    async def game_loop():
        last = time.perf_counter()
        snap_acc = 0.0
        while True:
            t0 = time.perf_counter()
            dt = clamp(t0 - last, 0.001, 0.05)
            last = t0
            engine.step(dt, time.time())
            snap_acc += dt
            if snap_acc >= 0.05:
                snap_acc = 0.0
                engine.broadcast_snapshot()
            elapsed = time.perf_counter() - t0
            await asyncio.sleep(max(0.002, (1.0 / 60.0) - elapsed))

    loop_task = asyncio.create_task(game_loop())
    try:
        async with server:
            await server.serve_forever()
    finally:
        loop_task.cancel()


def main():
    parser = argparse.ArgumentParser(description="PIXEL ARENA 23+ Python 網頁多人伺服器")
    parser.add_argument("--port", type=int, default=8080, help="伺服器埠口（預設 8080）")
    parser.add_argument("--no-browser", action="store_true", help="啟動時不自動開啟瀏覽器")
    args = parser.parse_args()

    try:
        asyncio.run(run_server(args.port, open_browser=not args.no_browser))
    except KeyboardInterrupt:
        print("\n伺服器已安全關閉，感謝遊玩 PIXEL ARENA 23+！")


if __name__ == "__main__":
    main()
