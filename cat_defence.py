"""
Cat Defence - Python version (Pygame)

A cat defends its cardboard box castle from waves of purple blobs.

How to run:
    pip install pygame
    python cat_defence.py

Controls:
    Up / Down arrows  move the cat
    Space             shoot (hold to keep firing)
    Mouse             click the menu buttons
    Esc               back to the home screen

Your badges, unlocks, gun and cat are saved in cat_defence_save.json
next to this file.
"""

import json
import math
import os
import random
import threading
import time
import urllib.error
import urllib.request

import pygame
import pygame.gfxdraw

# ---------------------------------------------------------------- settings
W, H = 960, 540          # size of the play field
HUD_H = 50               # strip above the field for the title and info
TOP, BOT = 40, H - 20
CASTLE = 48              # width of the cardboard castle on the left
WALL = 70                # thickness of the castle wall on the walk out
PAN_TIME = 1.8           # seconds for the walk from home to the desert
INSIDE_CAT = (170, H - 128)  # where the cat sits on its cushion at home
INSIDE_SCREENS = ("home", "gun", "skin", "badges", "reset", "pan", "reveal", "log", "leader", "code", "run", "playmenu", "account", "acform", "profile", "accounts")
REVEAL_GROW = 2.2         # seconds the silhouette grows before the new cat or weapon is revealed
WAVES = 10
TNT_DMG, TNT_RADIUS = 20, 140
CASTLE_HP = 50
# damage a blob does when it reaches the castle (king = instant game over)
HIT = {"axe": 10, "armour": 10, "backup": 10, "sword": 15, "shield": 15, "bow": 0}

PIXEL_FONT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Jersey10.ttf")  # pixel font with clear numbers (Oli)
# global leaderboard (Oli): times are shared online through Supabase; the computer's own board still works offline
SB_URL = "https://wmiwgrwdjooqwupdcyck.supabase.co"
SB_KEY = "sb_publishable_72h2AHZnF1XiPqljm-0SJg_pzIhScRA"
MEDAL_COL = {1: ("#ffd23f", "#b8860b"), 2: ("#e3e8ee", "#8b95a3"), 3: ("#e09a5a", "#8a4a1a")}


def most_used(items):
    c = {}
    for x in items:
        if x:
            c[x] = c.get(x, 0) + 1
    return max(c, key=c.get) if c else None


def ordinal(n):
    return f"{n}{'th' if 10 < n % 100 < 14 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


# tutorial (Oli): learn to move and shoot, then 1v1 battles against every kind of blob, ending with a 200 health King
TUT_STEPS = [
    dict(k="move", title="Moving", tip="Press Up and Down to move"),
    dict(k="shoot", title="Shooting", tip="Press Space to shoot. Hold it to keep firing!"),
    dict(k="axe", title="Battle 1: Axe blob", tip="Shoot it before it reaches your castle!"),
    dict(k="sword", title="Battle 2: Sword blob", tip="Sword blobs are tougher: 60 health"),
    dict(k="bow", title="Battle 3: Archer blob", tip="Its arrows stun you for 1 second. Dodge them!"),
    dict(k="shield", title="Battle 4: Shield blob", tip="Its shield blocks some of your shots. Keep firing!"),
    dict(k="armour", title="Battle 5: Armour blob", tip="Armour blobs have 100 health!"),
    dict(k="tnt", title="Battle 6: TNT blob", tip="It runs up and down. Hit it to blow it up!"),
    dict(k="king", title="Final battle: King blob", tip="200 health, and he summons backup! Don't let him reach the castle"),
]
PIX = 3                  # pixel-art block size
SAVE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cat_defence_save.json")

GUNS = {
    "blaster": dict(name="Flame Gun", dmg=10, cool=.22, speed=620, size=1, shots=1, info="The original: 10 damage"),
    "scatter": dict(name="Scatter Gun", dmg=5, cool=.3, speed=620, size=.7, shots=3, info="3 bullets, 5 damage each"),
    "cannon": dict(name="Big Gun", dmg=20, cool=.55, speed=520, size=1.6, shots=1, info="20 damage, long cooldown"),
    # won by beating King blob
    "minigun": dict(name="Minigun", dmg=2, kb=1.5, cool=.05, speed=760, size=.45, shots=1,
                    info="2 damage, very little cooldown", unlock="kills", lock_msg="Get gold on Blob Buster"),
    # gold badge reward for Kaboom: shoots dynamite that explodes like a TNT blob
    "dynamite": dict(name="Dynamite Pistol", dmg=0, cool=.55, speed=520, size=1, shots=1, dyn=True,
                     info="Explodes like a TNT blob, long cooldown", unlock="tnt", lock_msg="Get gold on Kaboom"),
    # gold badge reward for Sharpshooter: sniper, 35 damage (Oli), 1.5 bullets/s, small bullet hitbox
    "awpaw": dict(name="AWPaw", dmg=35, cool=1 / 1.5, speed=1100, size=.5, shots=1, snipe=True, hit_r=3,
                  info="Sniper: 35 damage, tiny bullet, long cooldown", badge="archers"),
    # gold badge reward for Protection Bypasser: a thrown spear, 20 damage, 35 to armour blobs
    "spear": dict(name="Spear", dmg=20, cool=.55, speed=700, size=1, shots=1, spear=True,
                  info="Thrown: 20 damage, 35 to armour blobs, long cooldown", badge="armours"),
    # reward for gold on every badge (with Goldie): 3 flaming arrows, 10 damage each, Big Gun cooldown
    "wildfire": dict(name="Wildfire Bow", dmg=10, cool=.55, speed=640, size=1, shots=3, fire_arrow=True,
                     info="3 flaming arrows, 10 damage each, long cooldown", unlock="allgold", lock_msg="Get gold on every badge"),
    # secret weapon (Oli): typing CHICKEN DEFENCE also unlocks the Clucker: 3 eggs in a row, 5 damage each, 8 eggs a second
    "clucker": dict(name="The Clucker", dmg=5, cool=3 / 8, speed=680, size=1, shots=3, egg=True,
                    info="3 eggs in a row, 5 damage each", unlock="chicken", lock_msg="Secret!"),
}
MINIGUN = GUNS["minigun"]

# update log (Oli): every update, oldest first. Size by lines of code changed:
# Versions are big.update.small (Oli): "M" = 500+ lines (3.0.0), "m" = 100-499 lines (2.9.0), "p" = 1-99 lines (2.8.9).
# Each number only resets when a bigger one goes up, so 2.8.9 + small = 2.8.10, never 2.9.0.
# Add each new update to the end of this list (and to UPDATES in index.html).
UPDATES = [
    ("O", "The original game: the cat moves up and down and shoots fire at 5 axe blobs. Kill them all to win."),
    ("m", "Moved the fight to the desert and added waves of blobs."),
    ("m", "Blobs got health bars (axe blob 20, fire does 10) and sword and archer blobs joined in."),
    ("p", "Blobs got tougher and a bit faster: axe blob 40, sword blob 60, archer blob 30."),
    ("m", "5 more levels (10 in total): shield blobs, armour blobs and King blob, who summons backup."),
    ("p", "TNT blobs now run across the map. Hit one and it explodes for 20 damage."),
    ("p", "The cat now defends its cardboard box castle."),
    ("M", "Home screen with Play, guns and cats. New guns: Scatter Gun and Big Gun, plus the Minigun for beating King blob. Hold space to keep firing."),
    ("p", "The Minigun stays in the gun picker after you beat King blob."),
    ("p", "New cat: Oreo."),
    ("p", "Cats renamed: Muffin, Shadow, Stormzy, Daisy and Cheesecake. Cat picker renamed to Pick your cat."),
    ("p", "Home screen buttons renamed to Choose gun and Choose cat."),
    ("m", "The castle now has 50 health, shown as a %. Each blob does different damage, and the castle gets scratched up."),
    ("p", "Level 10 now tells you about the gun you win from King blob."),
    ("p", "Level 10 stops mentioning the Minigun once you have it."),
    ("p", "Minigun damage set to 1 with less knockback."),
    ("p", "Minigun damage set to 2 instead of 1."),
    ("m", "Badges! Bronze, Silver and Gold for Blob Buster, Kaboom, They Really Hate You and more."),
    ("m", "Every gold badge now unlocks a gun or a cat, including the Dynamite Pistol."),
    ("p", "The Minigun now comes from Blob Buster gold, and Grape from your first King blob win."),
    ("p", "Reset button added to the home screen."),
    ("p", "Loyal Guard badge set to 1, 3 and 5 games."),
    ("p", "Castle Champion badge removed."),
    ("p", "Goldie now unlocks from gold on every badge."),
    ("p", "Loyal Guard badge set to 1, 4 and 8 games."),
    ("p", "King Slayer badge set to 1, 3 and 5 wins."),
    ("p", "New badge: Sharpshooter. Its gold unlocks the AWPaw sniper (50 damage)."),
    ("p", "Secret code added."),
    ("m", "The home screen is now inside the cardboard castle, and Play walks your cat out to the desert."),
    ("p", "Pause button on every level, with Resume game and Retreat to castle."),
    ("p", "AWPaw damage set to 40 instead of 50. Big Gun, Dynamite Pistol and AWPaw now say long cooldown."),
    ("p", "The Minigun now fires small bullets and pops out bullet shells."),
    ("p", "Badges button added to the pause menu."),
    ("p", "New badge: Protection Bypasser, with the Knight cat as its gold reward."),
    ("p", "Knight cat replaced by the Spear, a thrown weapon. Guns are now called weapons."),
    ("p", "New legendary weapon: the Wildfire Bow, for gold on every badge."),
    ("p", "Wildfire Bow arrows set to 10 damage instead of 15, with a longer cooldown."),
    ("p", "Wildfire Bow now has the same cooldown as the Big Gun."),
    ("p", "Weapons now have rarities: Common, Rare, Epic and Legendary."),
    ("p", "Cats now have rarities too, plus a new one: Special."),
    ("p", "Weapons and cats are now sorted by rarity."),
    ("p", "New special cat: Moshi & Maali, two brothers who share one gun."),
    ("p", "Resume game renamed to Resume defending."),
    ("p", "Spear damage to armour blobs set to 35 instead of 45, and no extra damage to shield blobs."),
    ("p", "New special cat: Vesper & Saffy."),
    ("p", "Weapon cards now show damage and bullets-per-second bars."),
    ("p", "Special ability renamed to Description on weapon cards."),
    ("p", "New unlocks now have a reveal cutscene: press Unlock to see what you got."),
    ("p", "Spear now bypasses shield blob shields."),
    ("p", "Flame Gun description: Original, Simple, Effective."),
    ("m", "Update log added to the home screen."),
    ("p", "Version numbers now have 3 parts, like 2.8.9, so lots of small updates never jump to the next big number."),
    ("p", "Pick your cat now has 2 sections: Normal Cats and Special Cats."),
    ("p", "Menus and cat pictures are now the same size on a phone as on a laptop."),
    ("p", "Cat Defence now fits a phone held sideways, with Up and Down on the left and Fire on the right."),
    ("p", "Buttons can no longer be highlighted on a phone."),
    ("m", "A secret cat has appeared... can you find the code to unlock it?"),
    ("p", "New red Secret rarity. Secret cats stay hidden behind a question mark."),
    ("p", "Update log no longer gives away secrets."),
    ("p", "A secret code has changed... what does it do now?"),
    ("p", "Update log keeps secret codes secret."),
    ("m", "New rooms in the castle! The update log is on a notice board, badges sit on a trophy shelf, weapons on wall shelves and cats in a cushion fort."),
    ("p", "Choose weapon now scrolls left to the armoury."),
    ("p", "Axe blobs now carry real axes instead of scythes."),
    ("p", "Axes now look like orange splitting axes."),
    ("m", "A secret weapon has appeared... the same code might work twice."),
    ("p", "The secret weapon now has a longer cooldown."),
    ("p", "AWPaw damage set to 35 instead of 40, and it fires 1.5 bullets per second. Minigun is now Rare and the Spear is now Epic."),
    ("m", "New Leaderboard in the trophy room: beat all 10 levels as fast as you can and save your time. A timer now shows while you play."),
    ("p", "Retreating to the castle resets the leaderboard timer."),
    ("p", "The level and timer no longer show on the home screen."),
    ("p", "The version number now shows next to the title on the home screen."),
    ("p", "The secret weapon now fires 6.8 bullets per second."),
    ("m", "The whole game is now pixel art! Chunky pixels, a pixel font and square buttons everywhere."),
    ("m", "The leaderboard is now global! See the fastest times in the whole world, or switch to just your own device."),
    ("p", "New congratulations message when you beat all 10 levels, and it asks what name you want on the leaderboard."),
    ("p", "New pixel font with much clearer numbers."),
    ("p", "The world leaderboard now shows which weapon each player used."),
    ("p", "Wildfire Bow arrows now bypass shield blob shields."),
    ("p", "The secret weapon now fires 8 bullets per second."),
    ("m", "New Use code button: a safe drops into the castle, type a secret code to open it! Leaderboards now show the top 100 times. Scroll down to see them all."),
    ("m", "Click any run on the leaderboard to see its info page: weapon, cat, time on each level, and its place with that weapon."),
    ("M", "Big update! Play now lets you choose Levels or a new Tutorial. Accounts are here: Sign In or Create an Account with a 4 digit PIN, and click a run to see the player's profile with weapon medals. A secret cat has appeared... The update size key was removed from the Update log."),
    ("p", "The tutorial's King blob now has 200 health and his backup has 20 health."),
    ("p", "Your progress (badges, unlocked cats and weapons) is now saved to your account, so signing in on another device brings it with you."),
    ("p", "Signing out now leaves a fresh guest game on that device. Your account keeps all its progress, ready for when you sign back in."),
    ("p", "Signing back in always gives the Champion cat back if you still hold a top 3 world run."),
    ("p", "Switching straight to another account no longer carries the last account's progress or Champion cat over."),
    ("p", "A secret master key has been added..."),
    ("p", "If the Champion is the cat you use most, it now wears your second most used cat instead."),
    ("p", "New special cat: Toby & Tillie."),
    ("p", "Pick your cat cards are a bit smaller, so every cat fits without scrolling."),
    ("p", "Something special now happens every 1st of January..."),
    ("p", "New dark green sign next to the title: Pythons in Program Studios, with a pixel python slithering through it."),
]


def fmt_time(s):
    return f"{int(s // 60)}:{s % 60:04.1f}"


def versions():
    out, a, b, c = [], 0, 0, 0
    for sz, txt in UPDATES:
        if sz == "O":
            a, b, c = 1, 0, 0
        elif sz == "M":
            a, b, c = a + 1, 0, 0
        elif sz == "m":
            b, c = b + 1, 0
        else:
            c += 1
        out.append((f"{a}.{b}.{c}", sz, txt))
    return out


# weapon stats for the picker: damage per bullet, bullets per second and each weapon's special ability
ABILITY = {"blaster": "Original, Simple, Effective.", "scatter": "Fires 3 bullets in a spread",
           "cannon": "Big bullets with big knockback", "minigun": "Sprays bullets, tiny knockback",
           "dynamite": "Explodes like a TNT blob, hurting every blob nearby", "awpaw": "Tiny bullet, so aim carefully",
           "spear": "Does 35 damage to armour blobs and bypasses shield blob shields", "wildfire": "3 flaming arrows in a spread that bypass shield blob shields",
           "clucker": "Lays 3 eggs in a row"}
MAX_DMG, MAX_BPS = 40, 20

# weapon rarities (Oli): the card background shows the rarity colour
RARITY = {"common": ("Common", "#c9ccd1"), "rare": ("Rare", "#8ec5ff"), "epic": ("Epic", "#c9a2f2"),
          "legendary": ("Legendary", "#f5c84a"), "special": ("Special", "#8fdc8a"),
          "secret": ("Secret", "#ff6b6b")}
GUN_RARITY = {"blaster": "common", "scatter": "common", "cannon": "common", "awpaw": "rare", "spear": "epic",
              "minigun": "rare", "dynamite": "epic", "wildfire": "legendary", "clucker": "secret"}
SKIN_RARITY = {"ginger": "common", "black": "common", "calico": "common", "white": "common", "grape": "rare",
               "ninja": "rare", "sandy": "rare", "kingcat": "epic", "cardboard": "epic", "goldie": "legendary",
               "oreo": "special", "tabby": "special", "moshimaali": "special", "vespersaffy": "special", "tobytillie": "special", "chicken": "secret", "champion": "secret"}

# the two brothers drawn by the Moshi & Maali skin (not pickable on their own)
DUO_SKINS = {
    "moshi": dict(name="Moshi", body="#9a8f84", tail="#7d7268", belly="#ece6dc", stripe="#4a3f36", eye="#8a9a3c",
                  whisk="#ffffff88", tabby=True, acc="witch", hat="#f07a1a", hat_dk="#c45a0a"),
    "vesper": dict(name="Vesper", body="#8f949c", tail="#80858d", belly="#a3a8b0", stripe="#8f949c", eye="#6fa86a",
                   whisk="#ffffff88", big_ears=True, collar="#e9e4d8", tag="silver"),
    "saffy": dict(name="Saffy", body="#868a90", tail="#777b81", belly="#9ca0a6", stripe="#6d7177", eye="#c2c96a",
                  whisk="#ffffff88", big_ears=True, collar="#5f8f96", tag="bell"),
    # Toby & Tillie (Oli, from photos): Toby is fluffy black with a white chest, white paws and a huge tail;
    # Tillie is short-haired black and white with a white blaze, a white side patch and a black spot on her pink nose
    "toby": dict(name="Toby", body="#1f1d22", tail="#1a181d", belly="#f4f1ea", stripe="#1f1d22", eye="#a3b05a",
                 whisk="#ffffff88", fluffy=True, paws="#f4f1ea"),
    "tillie": dict(name="Tillie", body="#1f1d22", tail="#1f1d22", belly="#f7f5f0", stripe="#1f1d22", eye="#b4c972",
                   whisk="#ffffff88", blaze=True, paws="#f7f5f0"),
    "maali": dict(name="Maali", body="#6e6253", tail="#5a4f43", belly="#b8ab98", stripe="#2e261f", eye="#5fae6a",
                  whisk="#ffffff88", tabby=True, acc="witch", hat="#8f6bc4", hat_dk="#6a4a9c"),
}

SKINS = {
    "ginger": dict(name="Muffin", body="#f3922b", tail="#e07a1a", belly="#ffd9a8", stripe="#c8651a", eye="#1d3b12", whisk="#ffffff88"),
    "black": dict(name="Shadow", body="#2b2b33", tail="#1f1f26", belly="#4a4a55", stripe="#2b2b33", eye="#f5d000", whisk="#ffffff88"),
    "tabby": dict(name="Stormzy", body="#8d939c", tail="#767c85", belly="#d7dadf", stripe="#5a5f67", eye="#2f6db5", whisk="#ffffff88"),
    "white": dict(name="Daisy", body="#f4f1ea", tail="#e2ddd2", belly="#ffffff", stripe="#f4f1ea", eye="#3a7bd5", whisk="#9a8f80"),
    "calico": dict(name="Cheesecake", body="#f4f1ea", tail="#2b2b33", belly="#ffffff", stripe="#f4f1ea", eye="#1d3b12", whisk="#9a8f80", patch=("#f3922b", "#2b2b33")),
    "moshimaali": dict(name="Moshi & Maali", duo=("moshi", "maali")),  # two tabby brothers sharing one gun
    "vespersaffy": dict(name="Vesper & Saffy", duo=("saffy", "vesper")),  # two grey sisters, Vesper behind on the left
    "tobytillie": dict(name="Toby & Tillie", duo=("tillie", "toby")),  # Oli: Toby sits behind, Tillie holds the gun
    # Champion (Oli): secret cat for a top 3 world run: your most used cat wearing a gold, silver or bronze medal
    "champion": dict(name="Champion", body="#e8893a", tail="#d0702a", belly="#fff1dc", stripe="#c4621f", eye="#2f9e44", whisk="#ffffff", unlock="medal", lock_msg="Secret!"),
    "chicken": dict(name="Nugget", body="#fbf8f1", tail="#e6dfd0", belly="#ffffff", stripe="#fbf8f1", eye="#111111", whisk="#fbf8f1", chicken=True, unlock="chicken", lock_msg="Secret! Type the code on the home screen"),  # a chicken who thinks it's a cat
    "oreo": dict(name="Oreo", body="#f7f5f0", tail="#2a2522", belly="#ffffff", stripe="#4a3e35", eye="#8f9a3c", whisk="#9a8f80", oreo=True),
    # gold badge rewards
    "grape": dict(name="Grape", body="#9b5de5", tail="#7a3fc4", belly="#d9b8ff", stripe="#6a2fb0", eye="#ffd23f", whisk="#ffffff88", unlock="king", lock_msg="Beat King blob to unlock"),
    "sandy": dict(name="Sandy", body="#e2b77a", tail="#c99a5a", belly="#f7e3c0", stripe="#b8864a", eye="#1d3b12", whisk="#ffffff88", acc="shades", badge="best"),
    "kingcat": dict(name="King Muffin", body="#f3922b", tail="#e07a1a", belly="#ffd9a8", stripe="#c8651a", eye="#1d3b12", whisk="#ffffff88", acc="crown", badge="kings"),
    "goldie": dict(name="Goldie", body="#f5c518", tail="#d4a017", belly="#fff1a8", stripe="#c99a0e", eye="#7a3fc4", whisk="#ffffff88", unlock="allgold", lock_msg="Get gold on every badge"),
    "ninja": dict(name="Ninja", body="#2b2b33", tail="#1f1f26", belly="#4a4a55", stripe="#2b2b33", eye="#f5d000", whisk="#ffffff88", acc="band", badge="blocked"),
    "cardboard": dict(name="Cardboard", body="#c8955a", tail="#b98446", belly="#e0c08a", stripe="#8a5a2b", eye="#1d3b12", whisk="#ffffff88", acc="tape", badge="games"),
}

BADGES = [
    dict(id="kills", name="Blob Buster", what="Blobs defeated", goals=(10, 100, 250), reward="Minigun"),
    dict(id="best", name="Desert Explorer", what="Highest level reached", goals=(3, 6, 10), reward="Sandy cat"),
    dict(id="tnt", name="Kaboom", what="TNT blobs blown up", goals=(1, 10, 100), reward="Dynamite Pistol"),
    dict(id="kings", name="King Slayer", what="Times King blob beaten", goals=(1, 3, 5), reward="King Muffin cat"),
    dict(id="blocked", name="They Really Hate You", what="Shots blocked by shields", goals=(1, 10, 25), reward="Ninja cat"),
    dict(id="games", name="Loyal Guard", what="Games played", goals=(1, 4, 8), reward="Cardboard cat"),
    dict(id="archers", name="Sharpshooter", what="Archer blobs defeated", goals=(5, 25, 50), reward="AWPaw"),
    dict(id="armours", name="Protection Bypasser", what="Armour blobs defeated", goals=(5, 15, 30), reward="Spear"),
]
BADGE_BY_ID = {b["id"]: b for b in BADGES}
TIERS = [("#7a6a5a55", "-", "Not yet"), ("#cd7f32", "B", "Bronze"), ("#c9d1db", "S", "Silver"), ("#ffd23f", "G", "Gold")]

# blob kinds: health, speed multiplier, size
KINDS = {
    "axe": dict(hp=40, sp=1, r=30), "sword": dict(hp=60, sp=1.15, r=32), "bow": dict(hp=30, sp=.8, r=28),
    "shield": dict(hp=60, sp=1.15, r=32), "armour": dict(hp=100, sp=.85, r=32),
    "king": dict(hp=200, sp=.55, r=44), "backup": dict(hp=20, sp=1.1, r=24),
}
BLOB_COL = {"axe": "#9b4fe0", "backup": "#a861e0", "sword": "#7a3cc0", "shield": "#7a3cc0",
            "armour": "#8a44d0", "king": "#9a50e0", "bow": "#b070f0"}
BLOB_HI = {"axe": "#c77dff", "backup": "#d79cff", "sword": "#a866e8", "shield": "#a866e8",
           "armour": "#b56cf0", "king": "#d38bff", "bow": "#dd9cff"}

# fixed spots for scratches and tears on the castle; more show as health drops
MARKS = [dict(x=6 + (i * 37) % 34, y=70 + (i * 131) % 420, k=i % 3, a=((i * 53) % 10) / 10 - .5) for i in range(16)]

INK = "#3a1d10"
CREAM = "#fff4e0"
ORANGE = "#ff8a1f"


def lane_y(l):
    return TOP + 50 + l * ((BOT - TOP - 100) / 4)


# ---------------------------------------------------------------- save data
class Save:
    def __init__(self):
        self.data = {"stats": {}, "mini": False, "gun": "blaster", "skin": "ginger"}
        try:
            with open(SAVE_FILE) as f:
                self.data.update(json.load(f))
        except (OSError, ValueError):
            pass

    on_write = None  # the game sets this to save your progress to your account too

    def write(self):
        try:
            with open(SAVE_FILE, "w") as f:
                json.dump(self.data, f)
        except OSError:
            pass
        if self.on_write:
            self.on_write()

    @property
    def stats(self):
        return self.data["stats"]


def new_year():
    """True on the 1st of January (the computer's own clock)."""
    d = time.localtime()
    return d.tm_mon == 1 and d.tm_mday == 1


def tier_of(badge, v):
    return sum(1 for g in badge["goals"] if v >= g)


# ---------------------------------------------------------------- drawing pen
def parse(c, alpha=1.0):
    """'#rgb', '#rgba', '#rrggbb' or '#rrggbbaa' -> (r, g, b, a)"""
    c = c.lstrip("#")
    if len(c) in (3, 4):
        c = "".join(ch * 2 for ch in c)
    r, g, b = int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)
    a = int(c[6:8], 16) if len(c) == 8 else 255
    return (r, g, b, max(0, min(255, int(a * alpha))))


class Pen:
    """Small canvas-style helper: translate/rotate/scale, then draw shapes as polygons."""

    def __init__(self, surf):
        self.surf = surf
        self.m = (1, 0, 0, 1, 0, 0)
        self.stack = []
        self.alpha = 1.0

    fonts = {}  # shared by every pen
    defer = None   # list while the field is drawn: small text is kept crisp after pixelating
    square = False  # pixel style: square corners on menu boxes

    def save(self):
        self.stack.append((self.m, self.alpha))

    def restore(self):
        self.m, self.alpha = self.stack.pop()

    def translate(self, x, y):
        a, b, c, d, e, f = self.m
        self.m = (a, b, c, d, e + a * x + c * y, f + b * x + d * y)

    def rotate(self, r):
        a, b, c, d, e, f = self.m
        co, si = math.cos(r), math.sin(r)
        self.m = (a * co + c * si, b * co + d * si, -a * si + c * co, -b * si + d * co, e, f)

    def scale(self, sx, sy=None):
        sy = sx if sy is None else sy
        a, b, c, d, e, f = self.m
        self.m = (a * sx, b * sx, c * sy, d * sy, e, f)

    def pt(self, x, y):
        a, b, c, d, e, f = self.m
        return (a * x + c * y + e, b * x + d * y + f)

    def k(self):
        a, b, c, d, _, _ = self.m
        return math.sqrt(abs(a * d - b * c))

    def col(self, c):
        return parse(c, self.alpha)

    def poly(self, pts, color):
        col = self.col(color)
        if col[3] <= 0 or len(pts) < 3:
            return
        tp = [(int(round(x)), int(round(y))) for x, y in (self.pt(*p) for p in pts)]
        pygame.gfxdraw.filled_polygon(self.surf, tp, col)
        if col[3] == 255:
            pygame.gfxdraw.aapolygon(self.surf, tp, col)

    @staticmethod
    def ellipse_pts(cx, cy, rx, ry, rot=0.0, a0=0.0, a1=math.tau, n=28):
        co, si = math.cos(rot), math.sin(rot)
        out = []
        for i in range(n + 1):
            t = a0 + (a1 - a0) * i / n
            x, y = rx * math.cos(t), ry * math.sin(t)
            out.append((cx + x * co - y * si, cy + x * si + y * co))
        return out

    def ellipse(self, cx, cy, rx, ry, color, rot=0.0):
        if rx > 0 and ry > 0:
            self.poly(self.ellipse_pts(cx, cy, rx, ry, rot), color)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def rect(self, x, y, w, h, color):
        if w > 0 and h > 0:
            self.poly([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], color)

    def rrect_pts(self, x, y, w, h, r):
        r = max(0, min(r, w / 2, h / 2))
        pts = []
        for cx, cy, a0 in ((x + w - r, y + r, -math.pi / 2), (x + w - r, y + h - r, 0),
                           (x + r, y + h - r, math.pi / 2), (x + r, y + r, math.pi)):
            pts += self.ellipse_pts(cx, cy, r, r, 0, a0, a0 + math.pi / 2, 6)
        return pts

    def rrect(self, x, y, w, h, r, color):
        if Pen.square:
            r = 0
        if w > 0 and h > 0:
            self.poly(self.rrect_pts(x, y, w, h, r), color)

    def stroke(self, pts, color, width, closed=False):
        if closed:
            pts = list(pts) + [pts[0]]
        hw = width / 2
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            dx, dy = x1 - x0, y1 - y0
            ln = math.hypot(dx, dy) or 1
            nx, ny = -dy / ln * hw, dx / ln * hw
            self.poly([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny), (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)], color)
        if width >= 4:
            for x, y in pts[1:-1]:
                self.ellipse(x, y, hw, hw, color)

    def line(self, x0, y0, x1, y1, color, width):
        self.stroke([(x0, y0), (x1, y1)], color, width)

    @staticmethod
    def quad(p0, p1, p2, n=12):
        return [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
                 (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1])
                for t in (i / n for i in range(n + 1))]

    def font(self, size, big=False):
        key = (size, big)
        if key not in self.fonts:
            if os.path.exists(PIXEL_FONT):
                f = pygame.font.Font(PIXEL_FONT, round(size * 1.18))  # sized up to match the old font
            else:
                f = pygame.font.SysFont("arialblack,impact,arial" if big else "arial,helvetica", size, bold=True)
            self.fonts[key] = f
        return self.fonts[key]

    def text(self, s, x, y, size, color, align="left", big=False, outline=None, ow=3):
        """Draw text with its baseline at local (x, y)."""
        fs = max(6, int(size * self.k()))
        if Pen.defer is not None and fs < 22:
            Pen.defer.append((self.surf, self.m, self.alpha, (s, x, y, size, color, align, big, outline, ow)))
            return self.font(fs, big).size(s)[0]
        f = self.font(fs, big)
        col = self.col(color)
        img = f.render(s, True, col[:3])
        if col[3] < 255:
            img.set_alpha(col[3])
        px, py = self.pt(x, y)
        w, h = img.get_size()
        if align == "center":
            px -= w / 2
        elif align == "right":
            px -= w
        py -= f.get_ascent()
        if outline:
            o = f.render(s, True, parse(outline)[:3])
            if col[3] < 255:
                o.set_alpha(col[3])
            for dx in range(-ow, ow + 1, max(1, ow)):
                for dy in range(-ow, ow + 1, max(1, ow)):
                    if dx or dy:
                        self.surf.blit(o, (px + dx, py + dy))
        self.surf.blit(img, (px, py))
        return w


# ---------------------------------------------------------------- the game
class Game:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption("Cat Defence")
        self.win = pygame.display.set_mode((W, H + HUD_H))
        self.field = pygame.Surface((W, H))
        self.p = Pen(self.field)
        self.clock = pygame.time.Clock()
        self.save = Save()
        self.cloud_ok, self.cloud_timer = False, None
        self.save.on_write = self.cloud_soon
        if self.account() and SB_URL.startswith("http"):
            threading.Thread(target=lambda: (self.cloud_pull(), self.refresh_fav()), daemon=True).start()
        self.t = 0.0
        self.S = None
        self.screen = "home"
        self.end_title, self.end_text = "", ""
        self.buttons = []
        self.space_down = False
        if not GUNS.get(self.save.data["gun"]) or self.locked(GUNS[self.save.data["gun"]]):
            self.save.data["gun"] = "blaster"
        if not SKINS.get(self.save.data["skin"]) or self.locked(SKINS[self.save.data["skin"]]):
            self.save.data["skin"] = "ginger"
        self.bg = self.make_background()
        self.castle_img = self.make_castle()
        self.inside_img = self.make_inside()
        self.weapon_img, self.trophy_img, self.fort_img = self.make_weapon_room(), self.make_trophy_room(), self.make_fort()
        self.lb_pending, self.lb_name = None, ""
        self.lb_tab, self.world, self.world_err = "world", None, False
        self.room, self.cam, self.cam_t, self.board_t = "hq", [0.0, 0.0], 0.0, -1.0
        self.pan = -1.0
        self.log_scroll, self.log_max = 0, 0

    # ------------------------------------------------ unlocks and badges
    def locked(self, item):
        if item.get("unlock") == "kills":
            return self.save.stats.get("kills", 0) < 250
        if item.get("unlock") == "allgold":
            return any(tier_of(b, self.save.stats.get(b["id"], 0)) < 3 for b in BADGES)
        if item.get("unlock") == "king":
            return self.save.stats.get("kings", 0) < 1
        if item.get("unlock") == "tnt":
            return self.save.stats.get("tnt", 0) < 100
        if item.get("unlock") == "chicken":
            return not self.save.stats.get("chicken")
        if item.get("unlock") == "medal":
            return not self.save.stats.get("medal")
        if item.get("badge"):
            b = BADGE_BY_ID[item["badge"]]
            return self.save.stats.get(b["id"], 0) < b["goals"][2]
        return False

    def is_new(self, key, iid, item):
        """Unlocked but not revealed yet: shows as a silhouette with an Unlock button."""
        unlockable = item.get("unlock") or item.get("badge")
        return bool(unlockable) and not self.locked(item) and f"{key}:{iid}" not in self.save.data.get("revealed", [])

    def render_preview(self, key, iid, k):
        """The cat holding the gun (as on a picker card) drawn onto its own surface, scaled by k."""
        surf = pygame.Surface((int(170 * k), int(120 * k)), pygame.SRCALPHA)
        pen = Pen(surf)
        pen.scale(k)
        pen.translate(52 - (CASTLE + 38), 0)
        self.draw_cat(pen, 66, iid if key == "skin" else self.save.data["skin"],
                      iid if key == "gun" else self.save.data["gun"])
        return surf

    @staticmethod
    def silhouette(surf):
        sil = surf.copy()
        sil.fill((17, 17, 17, 255), special_flags=pygame.BLEND_RGBA_MIN)
        return sil

    def start_reveal(self, key, iid):
        img = self.render_preview(key, iid, 2.4)
        self.rev = dict(key=key, iid=iid, t0=self.t, img=img, sil=self.silhouette(img), done=False)
        self.screen = "reveal"

    def finish_reveal(self):
        key = self.rev["key"]
        self.rev = None
        self.screen = "gun" if key == "gun" else "skin"

    def draw_reveal(self):
        """Unlock cutscene: the silhouette grows and shakes, flashes white, then the new cat or weapon appears."""
        self.dim()
        p, rv = self.p, self.rev
        T = self.t - rv["t0"]
        item = (GUNS if rv["key"] == "gun" else SKINS)[rv["iid"]]
        ra = RARITY.get((GUN_RARITY if rv["key"] == "gun" else SKIN_RARITY).get(rv["iid"]), RARITY["common"])
        q = min(1.0, T / REVEAL_GROW)
        done = T >= REVEAL_GROW
        cx, cy = W / 2, 220
        p.save()
        p.translate(cx, cy)
        p.rotate(T * (.6 if done else 1.5 + 3 * q))
        p.alpha = .55 if done else .15 + .4 * q
        for _ in range(12):  # spinning light rays in the rarity colour
            p.rotate(math.pi / 6)
            p.poly([(0, 0), (-20, -170), (20, -170)], ra[1])
        p.alpha = 1
        p.restore()
        img = rv["img"] if done else rv["sil"]
        k = (1 + math.sin(T * 3) * .02) if done else (.5 + 1.9 * q ** 3) / 2.4
        sw, sh = max(1, int(img.get_width() * k)), max(1, int(img.get_height() * k))
        shake = 0 if done else math.sin(T * 50) * q * 4
        self.field.blit(pygame.transform.smoothscale(img, (sw, sh)), (cx - sw / 2 + shake, cy + 8 - sh / 2))
        if REVEAL_GROW - .15 < T < REVEAL_GROW + .5:  # white flash
            flash = pygame.Surface((W, H), pygame.SRCALPHA)
            flash.fill((255, 255, 255, int(255 * max(0, 1 - abs(T - REVEAL_GROW) / .5))))
            self.field.blit(flash, (0, 0))
        if done:
            if not rv["done"]:
                rv["done"] = True
                self.save.data.setdefault("revealed", []).append(f"{rv['key']}:{rv['iid']}")
                self.save.write()
            tag = ra[0].upper()
            tw = p.font(14).size(tag)[0] + 18
            nw = p.font(40, True).size(item["name"] + "!")[0]
            x0 = W / 2 - (tw + 12 + nw) / 2
            p.rrect(x0, 412, tw, 24, 12, ra[1])
            p.text(tag, x0 + 9, 430, 14, INK)
            p.text(item["name"] + "!", x0 + tw + 12, 438, 40, ORANGE, big=True)
            self.button("Awesome!", W / 2 - 90, 458, 180, 48, self.finish_reveal, True)

    def lock_msg(self, item):
        if item.get("lock_msg"):
            return item["lock_msg"]
        return "Get gold on " + BADGE_BY_ID[item["badge"]]["name"]

    def stat(self, sid, v, keep_max=False):
        if self.S and self.S.get("tut"):
            return  # the tutorial doesn't count toward badges
        b = BADGE_BY_ID[sid]
        st = self.save.stats
        old = st.get(sid, 0)
        st[sid] = max(old, v) if keep_max else old + v
        self.save.write()
        a, n = tier_of(b, old), tier_of(b, st[sid])
        if n > a and self.S:
            gold_reward = n == 3 and b.get("reward")
            txt = f"{TIERS[n][2]} badge: {b['name']}!" + (f" {b['reward']} unlocked!" if gold_reward else "")
            if n == 3 and not self.locked(SKINS["goldie"]):
                txt += " Every badge is gold: Goldie and the Wildfire Bow unlocked!"
            self.S["toast"] = dict(text=txt, t=5 if gold_reward else 3, c=TIERS[n][0])

    # ------------------------------------------------ waves
    def pick(self, n):
        pool = [("axe", 35), ("sword", 20), ("bow", 20)]
        if n >= 6:
            pool.append(("shield", 25))
        if n >= 8:
            pool.append(("armour", 15))
        r = random.random() * sum(w for _, w in pool)
        for k, w in pool:
            r -= w
            if r < 0:
                return k
        return "axe"

    def kind_for(self, n, i):
        if n == 1:
            return "axe"
        if n == 2:
            return "sword" if i % 3 == 2 else "axe"
        if n == 10 and i == 2:
            return "king"
        if n >= 8 and i == 4:
            return "armour"
        if n >= 6 and i == 3:
            return "shield"
        if i < 3:
            return ("axe", "sword", "bow")[i]
        return self.pick(n)

    @staticmethod
    def make_blob(kind, x, y, n):
        K = KINDS[kind]
        base = 12 + min(n, 5) * 4 + max(0, n - 5) * 1.5
        return dict(kind=kind, hp=K["hp"], max=K["hp"], flash=0, block=0, shot=1.5 + random.random() * 2,
                    summon=4, x=x, y=y, r=K["r"], ph=random.random() * 6,
                    sp=(base + random.random() * 8) * K["sp"] * 1.15, dead=False)

    def wave(self, n):
        count = 3 + n * 2 if n <= 5 else (12 if n == 10 else 8 + n)
        blobs = []
        for i in range(count):
            lane = i if i < 5 else random.randrange(5)
            kind = self.kind_for(n, i)
            if kind == "king":
                x, y = W + 260, lane_y(lane)
            else:
                x = W + 40 + (random.random() * 120 if i < 5 else 140 + (i - 5) * 90 + random.random() * 60)
                y = lane_y(lane) + random.random() * 20 - 10
            blobs.append(self.make_blob(kind, x, y, n))
        return blobs

    def banner_time(self):
        return 4.5 if self.S["wave"] == 10 and not self.save.stats.get("kings") else 2.5

    def start(self):
        self.lb_pending = None
        # home is inside the castle: Play first walks the cat out through the wall to the desert
        if self.screen in ("home", "playmenu"):
            self.screen, self.pan = "pan", 0.0
            return
        self.S = dict(mode="play", wave=1, banner=2, cat_y=H / 2, fires=[], blobs=self.wave(1), arrows=[],
                      stun=0, cool=0, puffs=[], castle=CASTLE_HP, shake=0, gun=self.save.data["gun"],
                      up=False, msg=0, tnts=[], booms=[], tnt_t=6 + random.random() * 5, toast=None,
                      first_king=False, why="")
        self.screen = "play"
        if getattr(self, "tut_mode", False):
            self.S.update(blobs=[], banner=0, tnt_t=1e9, tut=dict(i=0, up=0, down=0, shots=0, started=False, done=0, again=0, ban=0))
            self.tut_begin()
            return
        self.stat("games", 1)
        self.stat("best", 1, True)

    # ------------------------------------------------ accounts (Oli): a 1-16 character username and a 4 digit PIN
    # Supabase sign-in needs an email and a 6+ character password, so both are made from the username and PIN
    @staticmethod
    def acct_email(n):
        return "u" + n.strip().lower().encode().hex() + "@catdefence.app"

    @staticmethod
    def acct_pass(pin):
        return "catdef-" + pin + "-meow"

    def account(self):
        return self.save.data.get("account")

    def save_account(self, d):
        if d:
            old = self.account() or {}
            self.save.data["account"] = dict(id=d["user"]["id"], name=(d["user"].get("user_metadata") or {}).get("username") or old.get("name"),
                                             at=d["access_token"], rt=d["refresh_token"], exp=time.time() + d.get("expires_in", 3600))
        else:
            self.save.data.pop("account", None)
        self.save.write()

    def auth_post(self, path, body):
        req = urllib.request.Request(SB_URL + "/auth/v1/" + path, data=json.dumps(body).encode(), method="POST",
                                     headers={"apikey": SB_KEY, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            raise RuntimeError(e.read().decode(errors="replace"))

    def token(self):
        a = self.account()
        if not a:
            return None
        if a["exp"] - 60 < time.time():
            try:
                self.save_account(self.auth_post("token?grant_type=refresh_token", {"refresh_token": a["rt"]}))
            except Exception:
                return None
        return self.account()["at"]

    def open_acform(self, mode):
        self.ac_mode, self.ac_name, self.ac_pin, self.ac_field, self.ac_msg, self.ac_busy = mode, "", "", 0, "", False
        self.screen = "acform"

    def ac_submit(self):
        if self.ac_busy:
            return
        n, pin = self.ac_name.strip(), self.ac_pin
        if not (1 <= len(n) <= 16 and all(c.isascii() and (c.isalnum() or c in " _.-") for c in n)):
            self.ac_msg = "Usernames are 1 to 16 letters, numbers, spaces, _ - or ."
            return
        if not (len(pin) == 4 and pin.isdigit()):
            self.ac_msg = "Your PIN must be exactly 4 digits"
            return
        self.ac_busy, self.ac_msg = True, "Creating your account..." if self.ac_mode == "new" else "Signing in..."
        threading.Thread(target=self.ac_job, args=(n, pin), daemon=True).start()

    def ac_job(self, n, pin):
        try:
            if self.ac_mode == "new":
                d = self.auth_post("signup", {"email": self.acct_email(n), "password": self.acct_pass(pin), "data": {"username": n}})
                if not d.get("access_token"):
                    raise RuntimeError('Accounts need "Confirm email" turned off in Supabase')
            else:
                d = self.auth_post("token?grant_type=password", {"email": self.acct_email(n), "password": self.acct_pass(pin)})
            old = self.account()
            if old and old["id"] != d["user"]["id"]:  # switching straight to another account starts fresh, like signing out first (Oli)
                self.cloud_ok = False
                if self.cloud_timer:
                    self.cloud_timer.cancel()
                self.reset_progress()
                for k in ("favcat", "myruns"):
                    self.save.data.pop(k, None)
            self.save_account(d)
            self.save.data["name"] = self.account()["name"]
            got = self.claim_runs()
            self.world = None
            self.refresh_fav()
            self.cloud_pull()
            self.ac_msg = ""
            self.ac_note = f"Welcome, {self.account()['name']}!" + (f" {got} old run{'s are' if got > 1 else ' is'} now yours." if got > 0 else "")
            self.screen = "account"
        except Exception as e:
            t = str(e)
            self.ac_msg = (t if "Confirm email" in t else "That username is taken. Try another!" if any(w in t.lower() for w in ("already", "registered", "exists"))
                           else "Wrong username or PIN" if "invalid" in t.lower() else "Too many tries. Wait a minute and try again" if "rate" in t.lower()
                           else "Couldn't reach the server. Check your internet!")
        self.ac_busy = False

    def claim_runs(self):
        """Every run saved under your name before you made the account becomes yours."""
        try:
            return int(json.loads(self.sb("rpc/claim_runs", b"{}")))
        except Exception:
            return 0

    def refresh_fav(self):
        """Your most used cat (from your runs on the world board) wears the medal on the secret cat."""
        a = self.account()
        if not a:
            return
        try:
            d = json.loads(self.sb(f"scores?select=skin&user_id=eq.{a['id']}"))
            f = most_used([x.get("skin") for x in d if x.get("skin") != "champion"])  # Oli: Champion wears your next most used cat
            if f:
                self.save.data["favcat"] = f
                self.save.write()
        except Exception:
            pass

    def check_medal(self, rows=None):
        """Secret cat (Oli): a top 3 world run earns your most used cat a medal (gold 1st, silver 2nd, bronze 3rd)."""
        a, mine = self.account(), self.save.data.get("myruns", [])
        for i, e in enumerate(((self.world if rows is None else rows) or [])[:3]):
            if (e.get("uid") == a["id"]) if a else (e.get("id") is not None and e["id"] in mine):
                st = self.save.stats
                if not st.get("medal") or i + 1 < st["medal"]:
                    st["medal"] = i + 1
                    self.save.write()
                break

    # your progress (badges, unlocked cats and weapons, the medal) is kept in your account so it follows you to any computer
    def sb_auth(self, path, body=None, prefer=None):
        headers = {"apikey": SB_KEY, "Content-Type": "application/json"}
        tok = self.token()
        if tok:
            headers["Authorization"] = "Bearer " + tok
        if prefer:
            headers["Prefer"] = prefer
        req = urllib.request.Request(SB_URL + "/rest/v1/" + path, data=body, headers=headers, method="POST" if body else "GET")
        with urllib.request.urlopen(req, timeout=8) as r:
            return r.read()

    def cloud_pull(self):
        a = self.account()
        if not a:
            return
        self.cloud_ok = False
        try:  # the medal comes from the world board itself, so it is checked even if the saved progress can't be loaded
            w = json.loads(self.sb("scores?select=id,user_id&order=time.asc&limit=3"))
            self.save.stats.pop("medal", None)  # it belongs to the account alone, never carried over
            self.check_medal([{"id": e.get("id"), "uid": e.get("user_id")} for e in w])
        except Exception:
            pass
        try:
            rows = json.loads(self.sb_auth(f"progress?select=data&user_id=eq.{a['id']}"))
        except Exception:
            return
        if not self.account():
            return
        d = (rows[0].get("data") if rows else None) or {}
        st = self.save.stats
        for k, x in (d.get("stats") or {}).items():
            if isinstance(x, (int, float)):
                if k != "medal":
                    st[k] = max(st.get(k, 0), x)
        rev = self.save.data.setdefault("revealed", [])
        rev.extend(x for x in d.get("revealed") or [] if x not in rev)
        self.cloud_ok = True
        self.save.write()
        self.cloud_push()

    def cloud_soon(self):
        if not (self.cloud_ok and self.account()):
            return
        if self.cloud_timer:
            self.cloud_timer.cancel()
        self.cloud_timer = threading.Timer(1.5, self.cloud_push)
        self.cloud_timer.daemon = True
        self.cloud_timer.start()

    def cloud_push(self):
        a = self.account()
        if not (self.cloud_ok and a):
            return
        row = {"user_id": a["id"], "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "data": {"stats": dict(self.save.stats), "revealed": list(self.save.data.get("revealed", []))}}
        try:
            self.sb_auth("progress?on_conflict=user_id", json.dumps(row).encode(), "resolution=merge-duplicates")
        except Exception:
            pass

    def draw_medal(self, p, place):
        c, d = MEDAL_COL.get(place, MEDAL_COL[3])
        p.poly([(-14, 2), (-8, 2), (-3, 20), (-9, 20)], "#d62828")
        p.poly([(4, 2), (10, 2), (-1, 20), (-7, 20)], "#2a6fd6")
        p.circle(-5, 26, 9, d)
        p.circle(-5, 26, 7, c)

    def draw_account(self):
        self.dim()
        p, a = self.p, self.account()
        self.title("Account", 150)
        p.text(f"Signed in as {a['name']}" if a else "Sign in to keep your name on the world leaderboard", W / 2, 190, 18, CREAM, "center")
        bx = W / 2 - 130
        if a:
            self.button("My profile", bx, 214, 260, 50, lambda: self.open_profile(a["id"], a["name"], "account"), True)

            def out():  # signing out leaves a fresh guest game behind (Oli); the account keeps its progress online
                self.cloud_ok = False
                if self.cloud_timer:
                    self.cloud_timer.cancel()
                self.save_account(None)
                self.reset_progress()
                for k in ("favcat", "myruns", "name"):
                    self.save.data.pop(k, None)
                self.save.write()
                self.screen = "account"
                self.ac_note = "Signed out"
            self.button("Sign out", bx, 274, 260, 50, out)
        else:
            self.button("Sign In", bx, 214, 260, 50, lambda: self.open_acform("in"), True)
            self.button("Create an Account", bx, 274, 260, 50, lambda: self.open_acform("new"))
        p.text(getattr(self, "ac_note", ""), W / 2, 356, 18, "#ffd23f", "center")
        self.button("Back", W / 2 - 70, 380, 140, 44, lambda: self.go("home"))

    def draw_acform(self):
        self.dim()
        p = self.p
        new = self.ac_mode == "new"
        self.title("Create an Account" if new else "Sign In", 110)
        p.text("Pick a username (1 to 16 letters or numbers) and a 4 digit PIN. Don't use a real password!" if new
               else "Type your username and 4 digit PIN", W / 2, 146, 15, CREAM, "center")
        caret = "|" if int(self.t * 2) % 2 else ""
        for i, (val, ph, y) in enumerate(((self.ac_name, "Username", 166), ("*" * len(self.ac_pin), "PIN", 226))):
            r = pygame.Rect(W / 2 - 140, y, 280, 46)
            p.rect(r.x, r.y, r.w, r.h, ORANGE if self.ac_field == i else INK)
            p.rect(r.x + 4, r.y + 4, r.w - 8, r.h - 8, "#fff4e0")
            p.text((val + (caret if self.ac_field == i else "")) if val or self.ac_field == i else ph, W / 2, y + 31, 22, INK if val else "#3a1d1077", "center")
            self.buttons.append((r, lambda i=i: setattr(self, "ac_field", i)))
        p.text(self.ac_msg, W / 2, 304, 17, "#ffd23f", "center")
        self.button("Create account" if new else "Sign in", W / 2 - 190, 330, 180, 50, self.ac_submit, True)
        self.button("Back", W / 2 + 10, 330, 180, 50, lambda: self.go("account"))

    # ------------------------------------------------ user profile (Oli)
    def open_profile(self, uid, name, back):
        self.prof = dict(name=name, state="loading", back=back)
        self.screen = "profile"
        threading.Thread(target=self.load_profile, args=(uid, self.prof), daemon=True).start()

    def count_faster(self, q):
        req = urllib.request.Request(SB_URL + "/rest/v1/scores?select=id&" + q, headers={"apikey": SB_KEY, "Prefer": "count=exact", "Range": "0-0"})
        with urllib.request.urlopen(req, timeout=8) as r:
            cr = r.headers.get("Content-Range") or ""
        return int(cr.split("/")[-1]) if "/" in cr and cr.split("/")[-1].isdigit() else 0

    def load_profile(self, uid, pr):
        try:
            runs = json.loads(self.sb(f"scores?select=*&order=time.asc&user_id=eq.{uid}"))
            if not runs:
                pr["state"] = "empty"
                return
            best = runs[0]
            pr["best"], pr["runs"] = best["time"], len(runs)
            pr["place"] = self.count_faster(f"time=lt.{best['time']}") + 1
            medals = []
            for gn in dict.fromkeys(r.get("gun") for r in runs if r.get("gun") in GUNS):
                b = next(r for r in runs if r.get("gun") == gn)
                pl = self.count_faster(f"gun=eq.{gn}&time=lt.{b['time']}") + 1
                if pl <= 3:
                    medals.append((gn, pl))
            pr["medals"] = sorted(medals, key=lambda m: m[1])
            pr["fg"], pr["fc"] = most_used([r.get("gun") for r in runs]), most_used([r.get("skin") for r in runs])
            pr["state"] = "ok"
        except Exception:
            pr["state"] = "error"

    def draw_profile(self):
        self.dim()
        p, pr = self.p, self.prof
        self.title(f"{pr['name']}'s profile", 92)
        if pr["state"] != "ok":
            p.text({"loading": "Loading...", "empty": "No runs yet.", "error": "Couldn't load this profile. Check your internet!"}[pr["state"]], W / 2, 220, 18, CREAM, "center")
        else:
            fg = pr["fg"] if pr["fg"] in GUNS else None
            fc = pr["fc"] if pr["fc"] in SKINS else None
            p.rect(W / 2 - 250, 112, 500, 150, "#f2c77a")
            surf = pygame.Surface((170, 120), pygame.SRCALPHA)
            pen = Pen(surf)
            pen.translate(52 - (CASTLE + 38), 0)
            self.draw_cat(pen, 66, fc or "ginger", fg or "blaster")
            self.field.blit(surf, (W / 2 - 240, 128))
            tx = W / 2 - 60
            p.text(f"Best run: {fmt_time(pr['best'])} ({ordinal(pr['place'])} in the world)", tx, 146, 19, "#b8430a")
            p.text(f"Runs on the world board: {pr['runs']}", tx, 178, 16, INK)
            p.text(f"Most used weapon: {GUNS[fg]['name'] if fg else 'not recorded'}", tx, 204, 16, INK)
            p.text(f"Most used cat: {SKINS[fc]['name'] if fc else 'not recorded'}", tx, 230, 16, INK)
            p.text("Weapon medals", W / 2, 292, 18, CREAM, "center")
            ms = pr["medals"]
            if not ms:
                p.text("No top 3 places with any weapon yet.", W / 2, 330, 15, CREAM, "center")
            for j, (gn, pl) in enumerate(ms):
                cx, cy = W / 2 + (j - (len(ms) - 1) / 2) * 112, 350
                c, d = MEDAL_COL[pl]
                hexa = [(cx + math.cos(a) * 46, cy + math.sin(a) * 40) for a in (i * math.tau / 6 for i in range(6))]
                p.poly(hexa, d)
                p.poly([(cx + (x - cx) * .88, cy + (y - cy) * .88) for x, y in hexa], c)
                p.save()
                p.translate(cx - 38, cy - 4)
                p.scale(.8)
                self.draw_gun(p, gn, False)
                p.restore()
                p.text(f"{ordinal(pl)} - {GUNS[gn]['name']}", cx, cy + 58, 12, CREAM, "center")

        def back():
            self.screen = pr["back"] if pr["back"] in ("run", "accounts") else "account"
        self.button("Back", W / 2 - 70, 440, 140, 44, back)

    def tut_begin(self):
        T = self.S["tut"]
        T.update(started=False, done=0, ban=0 if TUT_STEPS[T["i"]]["k"] in ("move", "shoot") else 2)

    def tut_step(self, dt, keys):
        S = self.S
        T, st = S["tut"], TUT_STEPS[S["tut"]["i"]]
        T["ban"] = max(0, T["ban"] - dt)
        T["again"] = max(0, T["again"] - dt)
        if T["done"]:
            T["done"] -= dt
            if T["done"] <= 0:
                T["done"] = 0
                T["i"] += 1
                if T["i"] >= len(TUT_STEPS):
                    S["mode"] = "tutdone"
                    self.screen = "tutend"
                else:
                    self.tut_begin()
            return
        if st["k"] == "move":
            T["up"] += dt if keys[pygame.K_UP] else 0
            T["down"] += dt if keys[pygame.K_DOWN] else 0
            if T["up"] > .35 and T["down"] > .35:
                T["done"] = 1.2
            return
        if st["k"] == "shoot":
            if T["shots"] >= 5:
                T["done"] = 1.2
            return
        if T["ban"] > 0:
            return
        if not T["started"]:
            T["started"] = True
            if st["k"] == "tnt":
                S["tnts"].append(dict(x=620, y=TOP + 40, vy=170, ph=0, gone=False, bounce=True))
            else:
                b = self.make_blob(st["k"], W + 40, lane_y(2), 3)
                if st["k"] == "king":
                    b["summon"] = 3
                S["blobs"].append(b)
            return
        if (not S["tnts"]) if st["k"] == "tnt" else all(b["dead"] for b in S["blobs"]):
            T["done"] = 1.4

    def draw_tut(self):
        p, S = self.p, self.S
        T = S["tut"]
        st = TUT_STEPS[min(T["i"], len(TUT_STEPS) - 1)]
        p.rect(W / 2 - 330, TOP + 8, 660, 62, "#3a1d10e6")
        p.text("Nice!" if T["done"] else st["title"], W / 2, TOP + 34, 21, "#ffd23f", "center")
        if T["done"]:
            tip = "Get ready for the next one..." if T["i"] + 1 < len(TUT_STEPS) else "You did it!"
        elif T["again"]:
            tip = "It reached your castle! Try again"
        elif st["k"] == "shoot":
            tip = f"{st['tip']} ({min(5, T['shots'])}/5)"
        else:
            tip = st["tip"]
        p.text(tip, W / 2, TOP + 58, 18, CREAM, "center")
        if T["ban"] > 0 and not T["done"]:
            p.alpha = min(1, T["ban"] * 1.5)
            p.text(st["title"], W / 2, H / 2, 54, ORANGE, "center", True, INK, 4)
            p.alpha = 1
        if st["k"] == "move" and not T["done"]:  # arrows next to the cat turn green once you've moved that way
            x, y, bob = CASTLE + 150, S["cat_y"], math.sin(self.t * 6) * 4
            p.poly([(x, y - 62 + bob), (x - 18, y - 34 + bob), (x + 18, y - 34 + bob)], "#2f9e44" if T["up"] > .35 else INK)
            p.poly([(x, y + 52 - bob), (x - 18, y + 24 - bob), (x + 18, y + 24 - bob)], "#2f9e44" if T["down"] > .35 else INK)

    def draw_playmenu(self):
        self.dim()
        self.title("Play", 150)
        bx = W / 2 - 130

        def levels():
            self.tut_mode = False
            self.start()

        def tutorial():
            self.tut_mode = True
            self.start()
        self.button("Levels", bx, 200, 260, 52, levels, True)
        self.button("Tutorial", bx, 264, 260, 52, tutorial)
        self.p.text("New to Cat Defence? Try the tutorial first!", W / 2, 352, 16, CREAM, "center")
        self.button("Back", W / 2 - 70, 380, 140, 44, lambda: self.go("home"))

    def draw_tutend(self):
        self.dim()
        self.title("Tutorial complete!", 200)
        self.p.text("Amazing! You beat every kind of blob, even the King.", W / 2, 244, 18, CREAM, "center")
        self.p.text("You're ready to defend the cardboard castle for real.", W / 2, 268, 18, CREAM, "center")

        def play1():
            self.tut_mode = False
            self.start()
        self.button("Play level 1", W / 2 - 190, 300, 180, 52, play1, True)
        self.button("Retreat to castle", W / 2 + 10, 300, 200, 52, lambda: self.go("home"))

    def end(self, win):
        S = self.S
        S["mode"] = "win" if win else "lose"
        if win:
            self.end_title = "Congratulations!"
            self.end_text = "You beat all 10 levels and defeated the mighty King blob! The blobs have fled the desert and your cardboard castle is safe. You're a true cat hero!"
            # leaderboard (Oli): a win records how long the whole run took, paused time not counted
            self.lb_pending = dict(t=S.get("time", 0), gun=S["gun"], skin=self.save.data["skin"], sp=S.get("splits", []))
            self.lb_name = self.account()["name"] if self.account() else self.save.data.get("name", "")
            self.end_text += f" Your time: {fmt_time(self.lb_pending['t'])}."
        else:
            self.end_title = "Game over"
            why = ("King blob smashed straight into your cardboard castle" if S["why"] == "king"
                   else "Your cardboard castle fell apart")
            self.end_text = f"{why} on level {S['wave']} of {WAVES}. Try again!"
        self.screen = "end"

    def gun_now(self):
        return MINIGUN if self.S["up"] else GUNS[self.S["gun"]]

    # ------------------------------------------------ actions
    def shoot(self):
        S = self.S
        if not S or S["mode"] != "play" or S["cool"] > 0 or S["stun"] > 0:
            return
        if S.get("tut"):
            S["tut"]["shots"] += 1
        G = self.gun_now()
        spread = (0, 0, 0) if G.get("egg") else (-.17, 0, .17) if G["shots"] > 1 else (0,)
        for i, a in enumerate(spread):  # the Clucker's eggs fly one behind the other
            S["fires"].append(dict(x=CASTLE + 96 - (i * 20 if G.get("egg") else 0), egg=G.get("egg", False), y=S["cat_y"] - 6, size=G["size"], vx=G["speed"] * math.cos(a),
                                   vy=G["speed"] * math.sin(a), dyn=G.get("dyn", False), snipe=G.get("snipe", False), spear=G.get("spear", False), fire_arrow=G.get("fire_arrow", False),
                                   hit_r=G.get("hit_r", 12), mini=G is MINIGUN, hit=False))
        if G is MINIGUN:  # an empty shell pops out for every bullet, gone after 0.25s
            S.setdefault("shells", []).append(dict(x=CASTLE + 62, y=S["cat_y"] - 4, vx=-30 - random.random() * 70,
                                                   vy=-160 - random.random() * 90, rot=random.random() * 6,
                                                   spin=(random.random() - .5) * 30, life=.25))
        S["cool"] = G["cool"]

    def puff(self, x, y, n, speed=(60, 220), life=.6, **kind):
        for _ in range(n):
            a = random.random() * math.tau
            s = random.uniform(*speed)
            self.S["puffs"].append(dict(x=x, y=y, vx=math.cos(a) * s, vy=math.sin(a) * s, life=life, **kind))

    def hurt(self, b, d, kb=6):
        S = self.S
        b["hp"] -= d
        b["flash"] = .12
        b["x"] += kb / 3 if b["kind"] == "king" else kb
        if b["hp"] <= 0 and not b["dead"]:
            b["dead"] = True
            self.stat("kills", 1)
            if b["kind"] == "bow":
                self.stat("archers", 1)
            if b["kind"] == "armour":
                self.stat("armours", 1)
            if b["kind"] == "king" and not S.get("tut"):
                self.stat("kings", 1)
                S["msg"] = 3
                S["first_king"] = self.save.stats.get("kings", 0) == 1
            self.puff(b["x"], b["y"], 16)
        else:
            self.puff(b["x"], b["y"], 5, life=.3)

    def boom(self, x, y, from_gun=False):
        S = self.S
        if not from_gun:
            self.stat("tnt", 1)
        S["booms"].append(dict(x=x, y=y, life=.5))
        for b in S["blobs"]:
            if not b["dead"] and math.hypot(b["x"] - x, b["y"] - y) < TNT_RADIUS + b["r"] * .5:
                self.hurt(b, TNT_DMG)
        self.puff(x, y, 24, (80, 340))

    # ------------------------------------------------ update
    def update(self, dt, keys):
        S = self.S
        if S["mode"] != "play":
            return
        S["time"] = S.get("time", 0) + dt
        S["stun"] = max(0, S["stun"] - dt)
        if not S["stun"]:
            if keys[pygame.K_UP]:
                S["cat_y"] -= 330 * dt
            if keys[pygame.K_DOWN]:
                S["cat_y"] += 330 * dt
        S["cat_y"] = max(TOP + 30, min(BOT - 40, S["cat_y"]))
        S["cool"] = max(0, S["cool"] - dt)
        S["shake"] = max(0, S["shake"] - dt)
        if keys[pygame.K_SPACE]:
            self.shoot()
        for f in S["fires"]:
            f["x"] += f["vx"] * dt
            f["y"] += f["vy"] * dt
        S["banner"] = max(0, S["banner"] - dt)
        S["msg"] = max(0, S["msg"] - dt)
        if S["toast"]:
            S["toast"]["t"] -= dt
            if S["toast"]["t"] <= 0:
                S["toast"] = None

        spawn = []
        for b in S["blobs"]:
            if b["dead"] or S["banner"] > 0:
                continue
            b["x"] -= b["sp"] * dt
            b["ph"] += dt * 3
            b["flash"] = max(0, b["flash"] - dt)
            if b["kind"] == "king" and b["x"] < W - 30:
                b["summon"] -= dt
                if b["summon"] <= 0:
                    b["summon"] = 6 + random.random() * 3
                    for k in range(3):
                        y = max(TOP + 50, min(lane_y(4), b["y"] + (k - 1) * 95))
                        spawn.append(self.make_blob("backup", b["x"] + 10 + random.random() * 30, y, S["wave"]))
                        self.puff(b["x"], y, 6, (20, 80), .4)
            if b["kind"] == "bow" and b["x"] < W - 20:
                b["shot"] -= dt
                if b["shot"] <= 0:
                    b["shot"] = 3 + random.random() * 1.5
                    S["arrows"].append(dict(x=b["x"] - b["r"] - 10, y=b["y"] - 4, hit=False))
            for f in S["fires"]:
                if f["hit"]:
                    continue
                if math.hypot(f["x"] - b["x"], f["y"] - b["y"]) < b["r"] + f["hit_r"]:
                    f["hit"] = True
                    if f["dyn"]:
                        self.boom(f["x"], f["y"], True)
                    elif b["kind"] == "shield" and not f.get("spear") and not f.get("fire_arrow") and random.random() < .3:
                        b["block"] = .4
                        self.stat("blocked", 1)
                        for _ in range(5):
                            S["puffs"].append(dict(x=b["x"] - b["r"], y=b["y"], vx=-40 - random.random() * 80,
                                                   vy=(random.random() - .5) * 140, life=.3, grey=True))
                    else:
                        G = self.gun_now()
                        d = 35 if f.get("spear") and b["kind"] == "armour" else G["dmg"]
                        self.hurt(b, d, G.get("kb", 6))
                    break
            b["block"] = max(0, b["block"] - dt)
            if not b["dead"] and b["x"] - b["r"] <= CASTLE - 8 and S.get("tut"):
                # tutorial: nothing gets hurt, the blob just goes back to try again
                if b["kind"] == "backup":
                    b["dead"] = True
                else:
                    b["x"] = W + 40
                    S["tut"]["again"] = 2
                continue
            if not b["dead"] and b["x"] - b["r"] <= CASTLE - 8:
                if b["kind"] == "king":
                    S["castle"] = 0
                    S["why"] = "king"
                    self.end(False)
                    return
                b["dead"] = True
                d = HIT.get(b["kind"], 10)
                S["castle"] = max(0, S["castle"] - d)
                if d:
                    S["shake"] = .3
                    for _ in range(12):
                        S["puffs"].append(dict(x=CASTLE, y=b["y"], vx=random.random() * 120,
                                               vy=(random.random() - .5) * 200, life=.5, card=True))
                if S["castle"] <= 0:
                    S["why"] = "hp"
                    self.end(False)
                    return
        S["blobs"] += spawn

        if S["banner"] <= 0:
            self.tnt_step(dt)
        if S.get("tut"):
            self.tut_step(dt, keys)
            if S["mode"] != "play":
                return
        S["fires"] = [f for f in S["fires"] if not f["hit"] and f["x"] < W + 30 and -30 < f["y"] < H + 30]
        for a in S["arrows"]:
            a["x"] -= 380 * dt
            if not a["hit"] and CASTLE + 6 < a["x"] < CASTLE + 76 and abs(a["y"] - (S["cat_y"] + 5)) < 34:
                a["hit"] = True
                S["stun"] = 1
        S["arrows"] = [a for a in S["arrows"] if not a["hit"] and a["x"] > -30]
        for p in S["puffs"]:
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
            p["life"] -= dt
        S["puffs"] = [p for p in S["puffs"] if p["life"] > 0]
        for c in S.get("shells", []):
            c["x"] += c["vx"] * dt
            c["y"] += c["vy"] * dt
            c["vy"] += 900 * dt
            c["rot"] += c["spin"] * dt
            c["life"] -= dt
        S["shells"] = [c for c in S.get("shells", []) if c["life"] > 0]

        if not any(not b["dead"] for b in S["blobs"]) and not S.get("tut"):
            # run info (Oli): remember how long each level took
            sp = S.setdefault("splits", [])
            if len(sp) < S["wave"]:
                sp.append(round(S.get("time", 0) - sum(sp), 1))
            if S["wave"] >= WAVES:
                self.end(True)
            else:
                S["wave"] += 1
                self.stat("best", S["wave"], True)
                S["blobs"] = self.wave(S["wave"])
                S["banner"] = self.banner_time()
                S["fires"], S["arrows"], S["tnts"] = [], [], []

    def tnt_step(self, dt):
        S = self.S
        S["tnt_t"] -= dt
        if S["tnt_t"] <= 0:
            S["tnt_t"] = 8 + random.random() * 6
            down = random.random() < .5
            S["tnts"].append(dict(x=260 + random.random() * (W - 380), y=TOP - 30 if down else H + 30,
                                  vy=(1 if down else -1) * (130 + random.random() * 40), ph=0, gone=False))
        for n in S["tnts"]:
            n["y"] += n["vy"] * dt
            n["ph"] += dt * 14
            for f in S["fires"]:
                if not f["hit"] and math.hypot(f["x"] - n["x"], f["y"] - n["y"]) < 38:
                    f["hit"] = True
                    n["gone"] = True
                    self.boom(n["x"], n["y"])
                    break
            if n.get("bounce"):  # the tutorial's TNT blob runs up and down until you hit it
                if n["y"] < TOP + 30:
                    n["vy"] = abs(n["vy"])
                if n["y"] > BOT - 30:
                    n["vy"] = -abs(n["vy"])
            elif n["y"] < TOP - 50 or n["y"] > H + 50:
                n["gone"] = True
        S["tnts"] = [n for n in S["tnts"] if not n["gone"]]
        for k in S["booms"]:
            k["life"] -= dt
        S["booms"] = [k for k in S["booms"] if k["life"] > 0]

    # ------------------------------------------------ static pictures
    def make_background(self):
        surf = pygame.Surface((W, H))
        p = Pen(surf)
        for y in range(H):  # sand gradient
            k = y / H
            c = (int(0xf2 + (0xdc - 0xf2) * k), int(0xc7 + (0x9f - 0xc7) * k), int(0x7a + (0x55 - 0x7a) * k))
            pygame.draw.line(surf, c, (0, y), (W, y))
        for r in range(14):  # wind ripples
            y0 = TOP + 20 + r * 36
            p.stroke([(x, y0 + math.sin(x / 90 + r * 1.7) * 8) for x in range(0, W + 20, 20)], "#c98a4433", 3)
        for dx, dy, rx, ry in ((260, 170, 190, 40), (640, 420, 240, 46), (820, 220, 150, 30), (180, 470, 160, 30)):
            p.ellipse(dx, dy, rx, ry, "#b97a3a22")
        for i in range(50):  # pebbles
            p.ellipse((i * 157) % W, TOP + (i * 89) % (BOT - TOP), 4, 2.5, "#a8743c")
        for x, y, k in ((300, 72, 1), (560, 64, .8), (860, 80, .9), (430, 520, .9), (720, 512, 1.1), (150, 508, .7)):
            self.cactus(p, x, y, k)
        p.circle(690, 360, 9, "#fbf1dc")  # a bleached skull
        p.rect(684, 364, 12, 7, "#fbf1dc")
        p.circle(686, 359, 2.5, "#6b4423")
        p.circle(694, 359, 2.5, "#6b4423")
        p.rect(0, 0, W, TOP - 6, "#00000044")
        return surf

    @staticmethod
    def cactus(p, x, y, k):
        p.save()
        p.translate(x, y)
        p.scale(k)
        p.ellipse(6, 4, 16, 5, "#00000022")
        for a, b, w, h in ((-7, -46, 14, 50), (-22, -30, 10, 20), (-22, -16, 18, 8), (12, -38, 10, 18), (4, -24, 18, 8)):
            p.rrect(a - 1, b - 1, w + 2, h + 2, w / 2 + 1, "#3b6b2c")
            p.rrect(a, b, w, h, w / 2, "#4f8a3c")
        p.restore()

    # ---- rooms inside the castle (Oli): weapons to the left, trophy shelf below, cushion fort above, notice board for the log ----
    ROOM_POS = {"hq": (0, 0), "weapons": (-W, 0), "badges": (0, H), "cats": (0, -H)}
    ROOM_OF = {"gun": "weapons", "badges": "badges", "skin": "cats", "leader": "badges", "run": "badges", "profile": "badges"}

    @staticmethod
    def cb_wall(p, a, b):
        ca, cb = pygame.Color(a), pygame.Color(b)
        for y in range(0, H, 4):
            c = ca.lerp(cb, y / H)
            p.rect(0, y, W, 4, "#%02x%02x%02x" % (c.r, c.g, c.b))
        for x in range(8, W, 14):
            p.line(x, 0, x, H, "#a8743c44", 2)

    def make_weapon_room(self):
        surf = pygame.Surface((W, H))
        p = Pen(surf)
        self.cb_wall(p, "#d2a062", "#b8844a")
        p.rrect(24, 52, W - 48, H - 130, 12, "#6b4423")
        p.rrect(28, 56, W - 56, H - 138, 10, "#b07a40")
        for y in range(70, H - 86, 22):
            for x in range(42, W - 30, 22):
                p.circle(x, y, 2.2, "#7a4c22")
        for cx, s in ((70, 1), (W - 70, -1)):  # crossed swords
            for a in (-.7, .7):
                r = a * s
                ca, sa = math.cos(r), math.sin(r)
                rot = lambda x, y: (cx + x * ca - y * sa, 96 + x * sa + y * ca)
                p.poly([rot(-3, -34), rot(3, -34), rot(3, 18), rot(-3, 18)], "#cfd6de")
                p.poly([rot(-10, 16), rot(10, 16), rot(10, 21), rot(-10, 21)], "#8a5a2b")
        p.rect(0, H - 70, W, 70, "#8a5a2b")
        p.line(0, H - 70, W, H - 70, "#6b4423", 3)
        for x, w2, h2 in ((40, 90, 60), (120, 70, 46), (W - 150, 110, 64)):
            p.rect(x, H - 20 - h2, w2, h2, "#c8955a")
            p.stroke([(x, H - 20 - h2), (x + w2, H - 20 - h2), (x + w2, H - 20), (x, H - 20)], "#8a5a2b", 3, True)
            p.line(x, H - 20 - h2, x + w2, H - 20, "#8a5a2b", 3)
        p.text("AMMO", W - 122, H - 46, 13, INK)
        return surf

    def make_trophy_room(self):
        surf = pygame.Surface((W, H))
        p = Pen(surf)
        for i, x in enumerate(range(0, W, 40)):
            p.rect(x, 0, 40, H, "#6b4023" if i % 2 else "#774a28")
            p.line(x, 0, x, H, "#4a2a14", 2)
        p.rect(0, 26, W, 6, "#d4a017")
        p.rect(0, H - 96, W, 6, "#d4a017")
        for x in (160, 480, 800):  # spotlights
            p.poly([(x - 16, 0), (x + 16, 0), (x + 170, H - 96), (x - 170, H - 96)], "#fff3c022")
            p.rrect(x - 14, 0, 28, 12, 4, "#2c3038")
        p.rect(0, H - 90, W, 90, "#a8232a")
        p.rect(0, H - 90, W, 10, "#c0392b")
        for x in (64, W - 64):  # big gold cups
            p.rect(x - 30, H - 64, 60, 50, INK)
            p.poly([(x - 24, H - 150), (x + 24, H - 150)] + p.quad((x + 24, H - 150), (x + 22, H - 104), (x, H - 100), 8)
                   + p.quad((x, H - 100), (x - 22, H - 104), (x - 24, H - 150), 8), "#ffd23f")
            for s in (-1, 1):
                p.stroke(Pen.ellipse_pts(x + s * 26, H - 134, 11, 11, 0, math.pi / 2 if s < 0 else -math.pi / 2,
                                         math.pi * 1.5 if s < 0 else math.pi / 2, 10), "#ffd23f", 5)
            p.rect(x - 6, H - 100, 12, 20, "#d4a017")
            p.rect(x - 18, H - 82, 36, 10, "#d4a017")
        return surf

    def make_fort(self):
        surf = pygame.Surface((W, H))
        p = Pen(surf)
        self.cb_wall(p, "#cfa06a", "#bb8a55")
        roof = [(0, 0), (W, 0), (W, 70)]
        for x in range(W, 0, -120):
            roof += p.quad((x, 70), (x - 60, 112), (x - 120, 70), 8)
        p.poly(roof, "#7d5fd1")
        for x in range(30, W, 60):
            p.line(x, 0, x + (10 if (x // 60) % 2 else -10), 78, "#9b80e6", 8)
        cols = ("#e8507a", "#5a7bd6", "#ffd23f", "#5fc47a", "#ff8a1f", "#c9a2f2")
        for side in (0, 1):
            for r in range(6):
                x = (W - 80 if side else -8) + (r % 2) * 8
                y = H - 60 - r * 62
                p.rrect(x, y, 88, 56, 20, cols[(r + side * 3) % 6])
                p.ellipse(x + 44, y + 18, 28, 8, "#ffffff33")
        p.rect(0, H - 18, W, 18, "#8a5a2b")
        for i in range(10):
            p.ellipse(60 + i * 94, H - 22, 62, 22, cols[i % 6])
        return surf

    def draw_notice_board(self, p):
        q = min(1.0, (self.t - self.board_t) / .8)
        n, d = 7.5625, 2.75
        if q < 1 / d:
            b = n * q * q
        elif q < 2 / d:
            q -= 1.5 / d; b = n * q * q + .75
        elif q < 2.5 / d:
            q -= 2.25 / d; b = n * q * q + .9375
        else:
            q -= 2.625 / d; b = n * q * q + .984375
        p.save()
        p.translate(0, -H * (1 - b))
        for x in (230, 730):
            p.line(x, -H, x, 22, "#5a3418", 3)
        p.rrect(118, 16, 724, 478, 12, "#7a4a26")
        p.rrect(134, 32, 692, 446, 6, "#c9925a")
        for i in range(160):
            p.circle(140 + (i * 97) % 680, 38 + (i * 53) % 434, 1.6, "#a8743c")
        for x, y in ((150, 48), (810, 48), (150, 462), (810, 462)):
            p.circle(x, y, 6, "#e8303a")
        p.restore()

    def cam_ready(self):
        tx, ty = self.ROOM_POS[self.room]
        if abs(self.cam[0] - tx) > 3 or abs(self.cam[1] - ty) > 3:
            return False
        return self.screen != "log" or self.t - self.board_t > .8

    def make_inside(self):
        """Inside the cardboard castle (the home screen), plus the thick wall you walk through."""
        surf = pygame.Surface((W + WALL, H))
        p = Pen(surf)
        FL = H - 120
        for y in range(FL):
            k = y / H
            surf.fill((int(0xd9 + (0xc0 - 0xd9) * k), int(0xa8 + (0x8a - 0xa8) * k), int(0x66 + (0x4c - 0x66) * k)), (0, y, W, 1))
        for x in range(8, W, 14):  # corrugation
            p.line(x, 0, x, FL, "#a8743c55", 2)
        for x in (240, 520, 800):  # panel seams with tape
            p.rect(x - 9, 0, 18, FL, "#e8cc94bb")
            p.line(x, 0, x, FL, "#8a5a2b", 3)
        for x in range(0, W, 160):  # ceiling flaps
            pts = [(x, 0), (x + 160, 0), (x + 140, 22), (x + 20, 22)]
            p.poly(pts, "#b98446")
            p.stroke(pts, "#8a5a2b", 2, True)
        # window cut into the wall, looking out at the desert
        win = [(640, 96), (760, 90), (768, 170), (644, 176)]
        p.poly(win, "#a9defc")
        p.circle(735, 112, 11, "#ffe58a")
        p.poly([(644, 160)] + p.quad((644, 160), (700, 138), (766, 156)) + [(768, 170), (644, 176)], "#e6b066")
        p.rect(668, 136, 6, 26, "#4f8a3c")
        p.rect(662, 142, 4, 10, "#4f8a3c")
        p.rect(676, 140, 4, 9, "#4f8a3c")
        p.ellipse(742, 158, 7, 5, "#9a50e0")
        p.stroke(win, "#6b4423", 4, True)
        # crayon drawing of a blob, crossed out
        p.save()
        p.translate(110, 150)
        p.rotate(-.06)
        p.rect(-46, -40, 92, 84, "#fff8ea")
        p.rect(-6, -46, 12, 10, "#e8453c")
        p.ellipse(0, 6, 24, 20, "#b070f0")
        p.circle(-8, 2, 5, "#ffffff")
        p.circle(8, 2, 5, "#ffffff")
        p.line(-28, -22, 28, 34, "#e8453c", 5)
        p.line(28, -22, -28, 34, "#e8453c", 5)
        p.text("NO BLOBS!", 0, 40, 11, INK, "center")
        p.restore()
        # CAT HQ sign and a shelf with a trophy and a fish
        p.rrect(830, 166, 108, 34, 6, "#8a5a2b")
        p.text("CAT HQ", 884, 192, 20, "#ffd23f", "center", True)
        p.rect(830, 230, 110, 8, "#8a5a2b")
        p.poly([(850, 206), (870, 206), (866, 220), (854, 220)], "#ffd23f")
        p.rect(857, 220, 6, 6, "#ffd23f")
        p.rect(852, 226, 16, 4, "#ffd23f")
        p.ellipse(906, 220, 16, 8, "#7fb4d6")
        p.poly([(920, 220), (932, 210), (932, 230)], "#7fb4d6")
        p.circle(898, 218, 2, "#1d2a33")
        # floor
        for y in range(FL, H):
            k = (y - FL) / 120
            surf.fill((int(0xa8 + (0x8a - 0xa8) * k), int(0x74 + (0x5a - 0x74) * k), int(0x3c + (0x2b - 0x3c) * k)), (0, y, W, 1))
        for i in range(-8, 9):
            p.line(W / 2 + i * 70, FL, W / 2 + i * 150, H, "#6b442355", 2)
        p.line(0, FL, W, FL, "#6b4423", 3)
        # rug, cushion, yarn and a toy mouse
        p.ellipse(W / 2, H - 52, 230, 34, "#c0392b")
        p.stroke(Pen.ellipse_pts(W / 2, H - 52, 210, 26), "#ffd23f", 3)
        cx, cy = INSIDE_CAT
        p.ellipse(cx + 10, cy + 50, 76, 20, "#5a7bd6")
        p.ellipse(cx + 10, cy + 44, 64, 13, "#7a98e8")
        p.circle(780, H - 60, 16, "#e8507a")
        for a in (0, .8, 1.6):
            p.stroke(Pen.ellipse_pts(780, H - 60, 16, 6, a), "#b8335a", 2)
        p.stroke(p.quad((796, H - 58), (830, H - 30), (870, H - 48)), "#b8335a", 2)
        p.ellipse(640, H - 30, 14, 8, "#9aa3ad")
        p.circle(652, H - 36, 4, "#9aa3ad")
        p.stroke(p.quad((626, H - 30), (612, H - 24), (604, H - 34)), "#9aa3ad", 2)
        p.poly([(W, H / 2 - 110), (W, FL), (W - 120, FL)], "#ffe9b022")
        # the thick cardboard wall, cut open, with a doorway
        p.rect(W, 0, WALL, H, "#c8955a")
        p.stroke([(W + WALL / 2 + math.sin(y / 8) * (WALL / 2 - 8), y) for y in range(0, H + 4, 4)], "#a8743c", 2)
        p.line(W + 1.5, 0, W + 1.5, H, "#8a5a2b", 3)
        p.line(W + WALL - 1.5, 0, W + WALL - 1.5, H, "#8a5a2b", 3)
        p.rrect(W + 8, H / 2 - 90, WALL - 16, 180, 20, "#3a1d10aa")
        return surf

    def draw_inside(self):
        """Home screen view, or the walk out to the desert while self.pan runs 0..1."""
        p, t = self.p, self.t
        q = max(0.0, self.pan)
        e = 2 * q * q if q < .5 else 1 - (-2 * q + 2) ** 2 / 2
        cam = e * (W + WALL)
        # glide the camera to the room for the open menu (reveal keeps the room it came from)
        if self.screen != "reveal":
            self.room = self.ROOM_OF.get(self.screen, "hq")
        if self.screen == "log" and self.board_t < 0:
            self.board_t = self.t
        elif self.screen != "log":
            self.board_t = -1.0
        dt = min(.05, max(0.0, self.t - self.cam_t))
        self.cam_t = self.t
        k = 1 - math.exp(-dt * 7)
        tx, ty = self.ROOM_POS[self.room]
        self.cam = [c + (g - c) * k if abs(g - c) > .5 else g for c, g in zip(self.cam, (tx, ty))]
        cx0, cy0 = self.cam
        if q > 0:
            self.field.blit(self.bg, (0, 0))
            self.draw_castle()
            desert = self.field.copy()
            self.field.blit(self.inside_img, (-cam - cx0, -cy0))
            self.field.blit(desert, (W + WALL - cam - cx0, -cy0))
        else:
            self.field.blit(self.inside_img, (-cx0, -cy0))
            if cx0 < 0:
                self.field.blit(self.weapon_img, (-W - cx0, -cy0))
        if cy0 > 0:
            self.field.blit(self.trophy_img, (-cx0, H - cy0))
        if cy0 < 0:
            self.field.blit(self.fort_img, (-cx0, -H - cy0))
        colors = ("#ff5a5a", "#ffd23f", "#5fd35a", "#5ab4ff", "#d38bff")
        p.save()
        p.translate(-cam - cx0, -cy0)
        p.stroke([(x, 34 + math.sin(x / 48 * math.pi) * 10) for x in range(0, W + 10, 10)], INK, 1.5)
        for i in range(20):  # twinkling fairy lights
            x = 24 + i * 48
            y = 34 + math.sin(x / 48 * math.pi) * 10 + 8
            on = math.sin(t * 3 + i) > -.3
            if on:
                p.circle(x, y, 11, colors[i % 5] + "33")
            p.ellipse(x, y, 4, 6, colors[i % 5] + ("" if on else "77"))
        p.restore()
        cx, cy = INSIDE_CAT
        sx = cx + (CASTLE + 38 - cx) * e
        sy = cy + (H / 2 - cy) * e - (abs(math.sin(q * math.pi * 7)) * 14 * (1 - e * e) if q > 0 else 0)
        p.save()
        p.translate(sx - (CASTLE + 38) - cx0, -cy0)
        self.draw_cat(p, sy, self.save.data["skin"], self.save.data["gun"])
        p.restore()
        if self.board_t >= 0:
            p.save()
            p.translate(-cx0, -cy0)
            self.draw_notice_board(p)
            p.restore()

    def make_castle(self):
        surf = pygame.Surface((CASTLE + 24, H), pygame.SRCALPHA)
        p = Pen(surf)
        w, bh = CASTLE, 58
        p.rect(w, 0, 8, H, "#00000022")
        r, y = 0, H - bh
        while y > -bh:
            off = -w / 2 if r % 2 else 0
            x = off
            while x < w:
                p.rect(x, y, w, bh, "#c8955a" if (r + round(x)) % 3 else "#b98446")
                p.stroke([(x + 1, y + 1), (x + w - 1, y + 1), (x + w - 1, y + bh - 1), (x + 1, y + bh - 1)], "#8a5a2b", 2, True)
                p.rect(x + w / 2 - 4, y + 2, 8, bh - 4, "#e0c08a99")
                x += w
            r += 1
            y -= bh
        for y in range(TOP + 6, H, 46):  # battlements on the wall face
            p.rect(w, y, 10, 22, "#c8955a")
            p.stroke([(w, y), (w + 10, y), (w + 10, y + 22), (w, y + 22)], "#8a5a2b", 2, True)
        for ty in (TOP - 2, H - 112):  # towers
            p.rect(0, ty, w + 16, 80, "#d6a468")
            p.stroke([(1, ty), (w + 15, ty), (w + 15, ty + 80), (1, ty + 80)], "#8a5a2b", 2, True)
            p.rect(w - 6, ty + 24, 10, 20, "#8a5a2b")
            for x in range(0, w + 16, 16):
                p.rect(x, ty - 12, 10, 12, "#d6a468")
                p.stroke([(x, ty - 12), (x + 10, ty - 12), (x + 10, ty), (x, ty)], "#8a5a2b", 2, True)
        img = Pen(surf).font(12).render("THIS SIDE UP ^", True, parse("#8a5a2b")[:3])
        img = pygame.transform.rotate(img, 90)
        surf.blit(img, (w / 2 + 2 - img.get_width() / 2, H / 2 - 70 - img.get_height() / 2))
        return surf

    # ------------------------------------------------ drawing the field
    def draw_castle(self):
        p, S = self.p, self.S
        hp = S["castle"] if S else CASTLE_HP
        shake = (random.random() - .5) * 8 * S["shake"] / .3 if S and S["shake"] > 0 else 0
        self.field.blit(self.castle_img, (shake, 0))
        p.save()
        p.translate(shake, 0)
        for ty in (TOP - 2, H - 112):  # flags
            p.line(14, ty - 12, 14, ty - 40, "#5a3418", 3)
            p.poly([(14, ty - 40), (40 + math.sin(self.t * 5) * 3, ty - 33), (14, ty - 26)], ORANGE)
            p.circle(22, ty - 33, 2.5, INK)
        n = round((1 - hp / CASTLE_HP) * len(MARKS))
        for m in MARKS[:n]:  # scratches, tears and dents
            p.save()
            p.translate(m["x"], m["y"])
            p.rotate(m["a"])
            if m["k"] == 0:
                for o in (-5, 0, 5):
                    p.line(o - 6, -10, o + 6, 10, "#6b4423", 2)
            elif m["k"] == 1:
                p.poly([(-8, -6), (-2, -2), (-6, 4), (2, 2), (8, 8), (4, -2), (8, -8), (0, -4)], INK)
            else:
                p.ellipse(0, 0, 10, 6, "#8a5a2b88")
                p.line(-8, 0, 8, 1, "#6b4423", 1.5)
            p.restore()
        if hp / CASTLE_HP <= .4:  # a bent, drooping flap
            pts = [(CASTLE, 250), (CASTLE + 16, 262), (CASTLE + 12, 300), (CASTLE, 292)]
            p.poly(pts, "#b98446")
            p.stroke(pts, "#8a5a2b", 2, True)
        p.restore()
        pct = round(hp / CASTLE_HP * 100)
        x = CASTLE + 28
        p.text(f"Castle {pct}%", x, 26, 15, CREAM)
        p.rrect(x + 100, 14, 154, 16, 8, "#3a1d10cc")
        p.rrect(x + 102, 16, 150 * hp / CASTLE_HP, 12, 6, "#5fd35a" if pct > 50 else "#ffc02e" if pct > 25 else "#ff4a3a")
        p.text("BLOBS INCOMING >", W - 130, 26, 15, CREAM, "right")

    def draw_cat(self, p, y, skin, gun, up=False, no_gun=False, dx=0):
        if skin == "champion":
            fav = self.save.data.get("favcat") or "ginger"
            fav = fav if fav in SKINS and fav != "champion" else "ginger"
            self.draw_cat(p, y, fav, gun, up, no_gun, dx)
            p.save()
            p.translate(CASTLE + 38 + dx, y)
            self.draw_medal(p, self.save.stats.get("medal") or 3)
            p.restore()
            return
        K = SKINS.get(skin) or DUO_SKINS.get(skin) or SKINS["ginger"]
        t = self.t
        if K.get("duo"):  # second brother sits behind, the first holds the gun, both get a paw on it
            self.draw_cat(p, y - 10, K["duo"][1], gun, up, True, -30)
            self.draw_cat(p, y + 4, K["duo"][0], gun, up, False, 6)
            p.save()
            p.translate(CASTLE + 44, y + 4)
            p.circle(42, 9, 7, DUO_SKINS[K["duo"][1]]["belly"])
            p.restore()
            return
        p.save()
        p.translate(CASTLE + 38 + dx, y)
        if K.get("chicken"):  # Nugget the chicken: tail feathers, white body, red comb and wattle, orange beak and legs
            for lx in (-8, 8):
                p.stroke([(lx, 38), (lx, 50)], "#e89a2c", 3)
                p.stroke([(lx - 6, 52), (lx, 50), (lx + 6, 52)], "#e89a2c", 3)
            wag = math.sin(t * 4) * 3
            for a, c in ((-.9, "#d9d2c4"), (-.45, "#f4efe4"), (0, "#e6dfd0")):
                r = a + wag * .02
                ca, sa = math.cos(r), math.sin(r)
                p.ellipse(-20 - 16 * ca, 12 - 16 * sa, 18, 7, c, r)
                p.ellipse(-20 - 30 * ca, 12 - 30 * sa, 5, 4, "#4a4038", r)
            p.ellipse(0, 18, 27, 23, "#fbf8f1")
            p.ellipse(-6, 16, 15, 10, "#e9e2d4", -.3)
            p.ellipse(-8, 20, 9, 5, "#dcd4c4", -.3)
            p.ellipse(8, -4, 13, 14, "#fbf8f1")
            p.circle(10, -18, 16, "#fbf8f1")
            for cx, cy, rr in ((2, -34, 5), (9, -37, 6), (16, -34, 5)):
                p.circle(cx, cy, rr, "#e8303a")
            p.ellipse(25, -5, 4, 6, "#e8303a")
            p.poly([(23, -18), (36, -13), (23, -9)], "#f2a22c")
            p.poly([(23, -13), (36, -13), (23, -9)], "#c97a12")
            p.circle(17, -21, 3, "#111111")
            p.circle(18, -22, 1, "#ffffff")
        else:
            p.stroke(p.quad((-18, 20), (-48, 10 + math.sin(t * 4) * 8), (-38, -18)), K["tail"], 17 if K.get("fluffy") else 10)  # tail
            p.ellipse(0, 18, 26, 24, K["body"])  # body
            if K.get("patch"):
                p.ellipse(-12, 10, 12, 14, K["patch"][0], .4)
                p.ellipse(-8, 32, 10, 8, K["patch"][1])
            if K.get("oreo"):  # Oreo's dark tabby saddle on the back
                p.ellipse(-11, 10, 13, 17, "#2a2522", .25)
                for yy in (-2, 6, 14):
                    p.stroke(p.quad((-22, yy), (-14, yy - 4), (-4, yy + 2), 6), "#5a4a3e", 1.5)
            if K.get("blaze"):  # Tillie's white side patch with a black spot in it
                p.ellipse(-10, 12, 13, 11, K["belly"], -.2)
                p.ellipse(-8, 14, 7, 5, K["body"], -.2)
            p.ellipse(6, 24, 13, 15, K["belly"])
            if K.get("paws"):
                for px in (0, 15):
                    p.ellipse(px, 40, 7, 4, K["paws"])
            if K.get("tabby"):  # tabby stripes on the back
                for yy in (2, 12, 22):
                    p.stroke(p.quad((-24, yy), (-15, yy - 7), (-7, yy - 1), 6), K["stripe"], 3)
            p.circle(4, -18, 22, K["body"])  # head
            if K.get("patch"):
                p.circle(-8, -26, 11, K["patch"][0])
                p.circle(16, -30, 8, K["patch"][1])
            if K.get("oreo"):  # dark cap over head and eyes, white blaze down the middle
                p.poly(p.ellipse_pts(4, -18, 22, 22, 0, math.pi - .18, math.tau + .18), "#2a2522")
                p.ellipse(-4, -16, 9, 6, "#2a2522")
                p.ellipse(18, -16, 8, 6, "#2a2522")
                for xx in (-10, -4, 16, 22):
                    p.line(xx, -36, xx + 1, -28, "#5a4a3e", 1.5)
                p.poly([(9, -40), (8, -22), (4, -8), (18, -8), (12, -22), (11, -40)], K["body"])
            if K.get("fluffy"):  # fluffy cheek tufts
                for s in (-1, 1):
                    ex = 4 + s * 20
                    p.poly([(ex, -14), (ex + s * 8, -7), (ex - s, -3)], K["body"])
            if K.get("blaze"):  # white muzzle and blaze
                p.ellipse(12, -8, 11, 9, K["belly"])
                p.poly([(10, -39), (13, -39), (19, -14), (5, -14)], K["belly"])
            for s in (-1, 1):  # ears
                c = "#2a2522" if K.get("oreo") else (K["patch"][0 if s < 0 else 1] if K.get("patch") else K["body"])
                eb = 1 if K.get("big_ears") else 0
                p.poly([(4 + s * 8, -34), (4 + s * (20 + 6 * eb), -50 - 14 * eb), (4 + s * (22 + 4 * eb), -26)], c)
                p.poly([(4 + s * 11, -33), (4 + s * (18 + 6 * eb), -44 - 14 * eb), (4 + s * (19 + 3 * eb), -30)],
                       "#d9b3c4" if eb else "#ffb3b3")
            for d in (-6, 0, 6):  # stripes
                p.line(4 + d, -39, 4 + d, -31, K["stripe"], 3)
            for s in (-1, 1):  # eyes
                p.ellipse(6 + s * 8, -20, 5, 6, "#ffffff")
                p.ellipse(8 + s * 8, -20, 3, 4.5, K["eye"])
                p.ellipse(8 + s * 8, -20, 1.3, 3.5, "#111111")
            p.poly([(10, -12), (16, -12), (13, -8)], "#e9a3a3" if K.get("oreo") or K.get("blaze") else "#e8507a")  # nose
            if K.get("blaze"):
                p.circle(14.5, -10.5, 1.2, "#1f1d22")
            for d in (-3, 1):  # whiskers
                p.line(18, -10 + d, 34, -12 + d * 2, K["whisk"], 1.5)
                p.line(8, -10 + d, -8, -12 + d * 2, K["whisk"], 1.5)
            acc = K.get("acc")
            if acc == "crown":
                pts = [(-8, -36), (-10, -52), (-2, -44), (4, -56), (10, -44), (18, -52), (16, -36)]
                p.poly(pts, "#ffd23f")
                p.stroke(pts, "#b8860b", 1.5, True)
                p.circle(4, -42, 2.5, "#e8304a")
            elif acc == "shades":
                p.rrect(-5, -25, 12, 9, 3, "#1a1a1a")
                p.rrect(11, -25, 12, 9, 3, "#1a1a1a")
                p.rect(6, -23, 6, 2, "#1a1a1a")
            elif acc == "band":
                p.rect(-18, -33, 44, 6, "#d62828")
                p.poly([(-16, -31), (-30, -38 + math.sin(t * 8) * 3), (-28, -28 + math.sin(t * 8) * 3)], "#d62828")
            if K.get("collar"):
                p.rrect(-13, 1, 35, 6, 3, K["collar"])
                if K.get("tag") == "silver":
                    p.circle(8, 12, 6.5, "#8f949c")
                    p.circle(8, 12, 5.5, "#c9ced6")
                else:
                    p.circle(8, 11, 4.5, "#d4a62a")
                    p.rect(6, 12, 4, 1.5, "#7a5a10")
            if acc == "witch":  # knitted witch hat with a green band
                p.poly([(-14, -38)] + p.quad((-14, -38), (-2, -60), (6, -72), 6) + p.quad((6, -72), (16, -82), (26, -74 + math.sin(t * 3) * 2), 6)
                       + p.quad((26, -74 + math.sin(t * 3) * 2), (14, -70), (12, -60), 6) + [(22, -38)], K["hat"])
                for yy in (-46, -54, -62):
                    p.line(-8 + (yy + 38) * -.3, yy, 19 + (yy + 38) * .15, yy, K["hat_dk"], 1.5)
                p.rect(-11, -46, 31, 6, "#2f8a4a")
                p.rect(2, -46, 6, 6, "#5fc47a")
                p.ellipse(4, -37, 29, 7, K["hat_dk"])
                p.ellipse(4, -38, 27, 5.5, K["hat"])
            elif acc == "tape":
                p.rect(0, -40, 8, 44, "#e0c08acc")
                p.text("FRAGILE", -12, 30, 7, "#8a5a2b")
            if K.get("tabby"):  # cheek stripes
                for sx in (-1, 1):
                    p.line(4 + sx * 15, -14, 4 + sx * 22, -16, K["stripe"], 2)
                    p.line(4 + sx * 15, -9, 4 + sx * 21, -9, K["stripe"], 2)
        if not no_gun:
            self.draw_gun(p, gun, up)
            p.circle(22, 8, 7, K["belly"])  # paw on the gun
        p.restore()

    def draw_gun(self, p, gun, up):
        t = self.t
        if up or gun == "minigun":
            p.rrect(10, -4, 30, 22, 5, "#3a3f48")
            for k in range(3):
                p.rect(38, 3 + math.sin(t * 40 + k * 2.09) * 5, 40, 4, "#8b95a3")
            p.rect(36, -6, 6, 26, "#2c3038")
            p.rect(74, -4, 6, 22, "#2c3038")
            p.rect(20, 16, 10, 12, "#2c3038")
            p.rect(14, 0, 20, 4, "#d4a017")
        elif gun == "cannon":
            p.rrect(12, -6, 50, 22, 6, "#6b2f1f")
            p.rrect(58, -9, 14, 28, 4, "#2c3038")
            p.rect(20, 14, 10, 14, "#2c3038")
            p.rect(26, 0, 24, 5, "#ff6a1f")
            p.circle(66, 5, 6, "#ffb020")
        elif gun == "wildfire":
            bow = p.quad((40, -24), (62, 6), (40, 36), 10)
            p.stroke(bow, "#7a3e14", 5)
            p.stroke(bow, "#ff8a1f", 2)
            p.stroke([(40, -24), (18, 6), (40, 36)], "#f4ead2", 1.5)
            p.rect(18, 4.5, 52, 3, "#8a5a2b")
            p.ellipse(72, 6, 8 + math.sin(t * 40) * 2, 5, "#ff4d00" if math.sin(t * 30) > 0 else "#ffa31a")
            p.ellipse(73, 6, 3, 2, "#fff0a0")
        elif gun == "spear":
            if not (self.S and self.S["cool"] > 0 and self.screen == "play"):
                p.rect(-14, 3, 92, 5, "#8a5a2b")
                p.rect(14, 2, 10, 7, "#6b4423")
                p.poly([(76, -1), (98, 5.5), (76, 12)], "#cfd6de")
                p.poly([(76, 5.5), (98, 5.5), (76, 12)], "#8b95a3")
        elif gun == "awpaw":
            p.rrect(6, 0, 34, 12, 3, "#4b5a3a")
            p.rect(36, 3, 52, 5, "#2c3038")
            p.rect(84, 1, 8, 9, "#2c3038")
            p.rect(20, 10, 9, 16, "#2c3038")
            p.rect(52, 8, 3, 12, "#2c3038")
            p.rrect(26, -10, 26, 8, 3, "#1a1d22")
            p.circle(52, -6, 3.5, "#7fd6ff")
        elif gun == "dynamite":
            p.rrect(14, 0, 34, 12, 3, "#5a3418")
            p.rect(20, 10, 10, 16, "#2c3038")
            p.rect(44, -2, 8, 16, "#2c3038")
            p.rrect(48, 1, 20, 9, 2, "#d62828")
            p.line(68, 5, 74, 0, INK, 2)
            p.circle(75, -1, 3, "#ffe14a" if math.sin(t * 40) > 0 else "#ff7a1a")
        elif gun == "clucker":  # yellow chicken-shaped blaster, red comb, orange beak muzzle
            p.ellipse(36, 4, 24, 11, "#f5c518")
            p.ellipse(30, 7, 11, 6, "#e0a800", -.2)
            for cx, r in ((40, 4), (46, 5), (52, 4)):
                p.circle(cx, -7, r, "#e8303a")
            p.poly([(58, -2), (72, 4), (58, 10)], "#ff8a1f")
            p.circle(52, 0, 2, "#111111")
            p.ellipse(57, 13, 3, 4, "#e8303a")
            p.rect(20, 12, 9, 14, "#2c3038")
        elif gun == "scatter":
            p.rect(14, 0, 36, 12, "#7a4a24")
            p.poly([(46, 1), (72, -9), (72, 21), (46, 11)], "#8b95a3")
            p.rect(70, -9, 5, 30, "#2c3038")
            p.rect(20, 10, 10, 16, "#2c3038")
            for yy in (-4, 6, 16):
                p.circle(73, yy - 1, 2, "#ff6a1f")
        else:
            p.rect(14, 0, 46, 12, "#4a4f5a")
            p.rect(56, -3, 10, 18, "#2c3038")
            p.rect(20, 10, 10, 16, "#2c3038")
            p.rect(30, 2, 16, 4, "#ff6a1f")

    def draw_fire(self, f):
        p, t = self.p, self.t
        p.save()
        p.translate(f["x"], f["y"])
        if f["dyn"]:
            p.rotate(t * 12)
            p.rrect(-14, -5, 28, 10, 3, "#d62828")
            p.rect(-4, -5, 3, 10, INK)
            p.line(14, 0, 20, -4, INK, 2)
            p.circle(21, -5, 3.5, "#ffe14a" if math.sin(t * 40) > 0 else "#ff7a1a")
        elif f.get("egg"):
            p.rotate(t * 10 + f["y"])
            p.ellipse(0, 0, 9, 7, "#d9ccb0")
            p.ellipse(0, 0, 8, 6, "#fdf6e3")
            p.ellipse(-2, -2, 3, 1.6, "#ffffff")
        elif f.get("fire_arrow"):
            p.rotate(math.atan2(f["vy"], f["vx"]))
            fl = math.sin(t * 30 + f["y"]) * 3
            p.ellipse(-4, 0, 18 + fl, 7, "#ff4d00aa")
            p.ellipse(2, 0, 10, 4.5, "#ffa31a")
            p.rect(-34, -1.5, 40, 3, "#8a5a2b")
            p.poly([(-34, 0), (-42, -5), (-38, 0), (-42, 5)], "#e8453c")
            p.poly([(6, -4), (16, 0), (6, 4)], "#cfd6de")
        elif f.get("spear"):
            p.rect(-70, -2.5, 86, 5, "#8a5a2b")
            p.rect(-40, -3.5, 10, 7, "#6b4423")
            p.poly([(-70, 0), (-80, -7), (-76, 0), (-80, 7)], "#e8453c")
            p.poly([(14, -7), (38, 0), (14, 7)], "#cfd6de")
            p.poly([(14, 0), (38, 0), (14, 7)], "#8b95a3")
        elif f.get("mini"):
            p.scale(1.4)
            p.rect(-26, -1, 20, 2, "#fff6c044")
            p.rect(-7, -2.5, 9, 5, "#c9962e")
            p.poly([(2, -2.5)] + p.quad((2, -2.5), (8, -2.5), (9, 0), 4) + p.quad((9, 0), (8, 2.5), (2, 2.5), 4), "#b87333")
            p.rect(-6, -2, 10, 1, "#ffffff66")
        elif f.get("snipe"):
            p.rect(-46, -1.5, 40, 3, "#fff6c055")
            p.ellipse(0, 0, 9, 2.5, "#ffe14a")
            p.ellipse(3, 0, 4, 1.3, "#ffffff")
        else:
            p.scale(f["size"])
            fl = math.sin(t * 30 + f["y"]) * 3
            p.ellipse(-8, 0, 22 + fl, 10, "#ff4d00")
            p.ellipse(-2, 0, 15, 7, "#ffa31a")
            p.ellipse(3, 0, 7, 4, "#fff0a0")
        p.restore()

    def draw_blob(self, b):
        p = self.p
        king = b["kind"] == "king"
        R = 30 if king else b["r"]
        sq = math.sin(b["ph"]) * 3
        p.save()
        p.translate(b["x"], b["y"] + math.sin(b["ph"] * .7) * 4)
        if king:
            p.scale(b["r"] / 30)
        p.ellipse(0, R + 4, R * .9, 6, "#00000033")  # shadow
        sw = math.sin(b["ph"] * 1.4) * .5 - .3
        p.save()
        p.translate(-R + 6, 4)
        kind = b["kind"]
        if kind in ("axe", "armour", "king", "backup"):
            p.rotate(sw)
            # splitting axe (Oli's photo): light wood handle with an orange grip, steel collar, orange head with a shiny steel edge
            p.rect(-3, -46, 6, 58, "#d9a066")
            p.line(-1, -30, -1, 8, "#b97f45", 1)
            p.rrect(-4, 0, 8, 16, 3, "#f05a24")
            p.poly([(-2, -50), (-15, -52), (-15, -30), (-2, -34)], "#f05a24")
            p.rect(3, -50, 7, 13, "#f05a24")
            p.poly([(-15, -52), (-23, -57)] + p.quad((-23, -57), (-31, -41), (-23, -24), 8) + [(-15, -30)], "#d5dbe2")
            p.stroke(p.quad((-22, -55), (-29, -41), (-22, -26), 8), "#f7fafc", 2.5)
            p.rect(-5, -46, 10, 12, "#9aa3ad")
            p.rect(-5, -46, 4, 12, "#c4cbd3")
        elif kind in ("sword", "shield"):
            p.rotate(sw - .5)
            blade = [(-4, -8), (-4, -58), (0, -66), (4, -58), (4, -8)]
            p.poly(blade, "#dfe6ee")
            p.stroke(blade, "#8b95a3", 1.5, True)
            p.rect(-12, -10, 24, 6, "#d4a017")
            p.rect(-3, -4, 6, 14, "#5a3418")
            p.circle(0, 12, 4, "#d4a017")
        else:  # bow
            pull = max(0, 1 - b["shot"]) * 10
            arc = Pen.ellipse_pts(8, 0, 30, 30, 0, 2.1, 4.18, 12)
            p.stroke(arc, "#7a4a24", 4)
            p.stroke([arc[0], (-6 + pull, 0), arc[-1]], "#f5ecd7", 1.5)
            if b["shot"] < 1.2:
                p.line(-6 + pull, 0, -40 + pull, 0, "#5a3418", 2.5)
                p.poly([(-46 + pull, 0), (-38 + pull, -4), (-38 + pull, 4)], "#8b95a3")
        p.restore()
        # body with a lighter highlight
        p.ellipse(0, 0, R + sq, R - sq, BLOB_COL[kind])
        p.ellipse(-6, -8, (R + sq) * .6, (R - sq) * .55, BLOB_HI[kind])
        # angry eyes looking at the cat
        for d in (-12, 2):
            p.circle(d, -6, 6, "#ffffff")
            p.circle(d - 2, -5, 3, "#1a0730")
        p.line(-19, -16, -7, -12, "#1a0730", 3)
        p.line(9, -16, -3, -12, "#1a0730", 3)
        p.stroke(Pen.ellipse_pts(-5, 10, 7, 7, 0, 3.6, 5.8, 8), "#1a0730", 3)
        if kind == "sword":  # helmet
            p.poly(Pen.ellipse_pts(0, -R + 14, R - 6, R - 6, 0, 3.3, 6.12, 12), "#9aa4b1")
            p.rect(-2, -R - 4, 4, 10, "#9aa4b1")
        if kind == "bow":  # green hood band
            p.rect(-R + 4, -R + 8, 2 * R - 8, 6, "#3f7d3a")
            p.poly([(R - 6, -R + 8), (R + 8, -R + 2), (R + 4, -R + 14)], "#3f7d3a")
        if kind == "armour":
            chest = Pen.ellipse_pts(0, 0, R - 2, R - 2, 0, .35, 2.8, 12) + [(-R + 6, 4), (R - 6, 4)]
            p.poly(chest, "#8f99a6")
            p.stroke(chest, "#5d6672", 2, True)
            helm = Pen.ellipse_pts(0, -R + 16, R - 4, R - 4, 0, 3.25, 6.17, 12)
            p.poly(helm, "#8f99a6")
            p.stroke(helm, "#5d6672", 2, True)
            for x in (-14, 0, 14):
                p.circle(x, 14, 2.5, "#5d6672")
        if king:
            crown = [(-18, -R + 4), (-20, -R - 18), (-9, -R - 6), (0, -R - 22), (9, -R - 6), (20, -R - 18), (18, -R + 4)]
            p.poly(crown, "#ffd23f")
            p.stroke(crown, "#b8860b", 2, True)
            p.circle(0, -R - 6, 3, "#e8304a")
            for x in (-12, 12):
                p.circle(x, -R - 4, 2.2, "#3fa9f5")
        if kind == "shield":
            p.ellipse(-R + 2, 6, 13, 20, "#d4a017")
            p.ellipse(-R + 2, 6, 10.5, 17.5, "#fff3b0" if b["block"] > 0 else "#b5651d")
            p.circle(-R + 2, 6, 4, "#d4a017")
            if b["block"] > 0:
                p.text("Blocked!", -R - 6, -R + 2, 13, INK, "center")
        if b["flash"] > 0:
            p.ellipse(0, 0, R + sq, R - sq, "#ffffffaa")
        p.circle(-R + 6, 4, 7, "#8a3fd1")  # hand
        bw, fr = 46, max(0, b["hp"] / b["max"])  # health bar
        p.rrect(-bw / 2 - 2, -R - 22, bw + 4, 10, 5, "#3a1d10cc")
        p.rrect(-bw / 2, -R - 20, bw * fr, 6, 3, "#5fd35a" if fr > .5 else "#ffc02e" if fr > .25 else "#ff4a3a")
        p.text(str(max(0, b["hp"])), 0, -R - 26, 12, INK, "center")
        p.restore()

    def draw_tnt(self, n):
        p, t = self.p, self.t
        p.save()
        p.translate(n["x"], n["y"] - abs(math.sin(n["ph"])) * 6)
        p.ellipse(0, 30, 22, 5, "#00000033")
        for s in (-1, 1):  # running feet
            p.ellipse(s * 10, 24 + math.sin(n["ph"] + (3.14 if s > 0 else 0)) * 4, 7, 5, "#6a1fb0")
        p.circle(0, 0, 26, "#a04ee0")
        p.ellipse(-5, -7, 16, 14, "#e3a6ff")
        for d in (-9, 9):  # panicked eyes
            p.circle(d, -6, 7, "#ffffff")
            p.circle(d, -6, 2.5, "#1a0730")
        p.ellipse(0, 9, 5, 6, "#1a0730")
        p.save()
        p.translate(0, -34)  # dynamite overhead
        for x in (-12, -4, 4):
            p.rrect(x, -8, 8, 22, 2, "#d62828")
        p.rect(-13, 0, 26, 4, INK)
        p.text("TNT", 0, -10, 9, "#ffffff", "center")
        p.stroke(p.quad((0, -8), (6, -16), (10, -20), 6), INK, 2)
        p.circle(10, -21, 4, "#ffe14a" if math.sin(t * 40) > 0 else "#ff7a1a")
        p.restore()
        p.line(-18, -14, -14, -30, "#8a2fd0", 6)  # arms up
        p.line(18, -14, 12, -30, "#8a2fd0", 6)
        p.restore()

    def draw_field(self):
        p, S, t = self.p, self.S, self.t
        if self.screen in INSIDE_SCREENS:
            self.draw_inside()
            return
        self.field.blit(self.bg, (0, 0))
        self.draw_castle()
        if not S:
            self.draw_cat(p, H / 2, self.save.data["skin"], self.save.data["gun"])
            return
        for b in S["blobs"]:
            if not b["dead"]:
                self.draw_blob(b)
        for n in S["tnts"]:
            self.draw_tnt(n)
        for k in S["booms"]:
            q = 1 - k["life"] / .5
            p.alpha = 1 - q
            rr = TNT_RADIUS * (.3 + .7 * q)
            p.circle(k["x"], k["y"], rr, "#ffb020")
            p.circle(k["x"], k["y"], TNT_RADIUS * .5 * (1 - q), "#fff3b0")
            p.stroke(Pen.ellipse_pts(k["x"], k["y"], rr, rr), "#ff4d00", 6)
            p.alpha = 1
        for f in S["fires"]:
            self.draw_fire(f)
        for a in S["arrows"]:
            p.line(a["x"], a["y"], a["x"] + 36, a["y"], "#5a3418", 3)
            p.poly([(a["x"] - 8, a["y"]), (a["x"] + 2, a["y"] - 5), (a["x"] + 2, a["y"] + 5)], "#8b95a3")
            p.poly([(a["x"] + 30, a["y"]), (a["x"] + 40, a["y"] - 6), (a["x"] + 36, a["y"]), (a["x"] + 40, a["y"] + 6)], "#e8e2d0")
        for pf in S["puffs"]:
            p.alpha = max(0, pf["life"] / .6)
            c = "#c8955a" if pf.get("card") else "#d9dde3" if pf.get("grey") else "#ffb020" if pf["life"] > .3 else "#b06ae8"
            p.circle(pf["x"], pf["y"], 6 * pf["life"] + 2, c)
        p.alpha = 1
        self.draw_cat(p, S["cat_y"], self.save.data["skin"], S["gun"], S["up"])
        for c in S.get("shells", []):
            p.save()
            p.translate(c["x"], c["y"])
            p.rotate(c["rot"])
            p.rect(-4, -2, 8, 4, "#e0b040")
            p.rect(-4, -2, 2, 4, "#a87a1e")
            p.restore()
        if self.screen == "play":  # pause button, top right of every level
            self.button("|| Pause", W - 116, 4, 104, 30, self.pause, True, small=True)
        if S["stun"] > 0:
            for i in range(3):
                a = t * 6 + i * 2.09
                p.circle(CASTLE + 42 + math.cos(a) * 26, S["cat_y"] - 58 + math.sin(a) * 7, 5, "#ffe14a")
            p.text("Stunned!", CASTLE + 12, S["cat_y"] - 72, 15, INK)
        if self.screen == "play" and S["banner"] > 0:
            p.alpha = min(1, S["banner"] * 1.5)
            p.text(f"Level {S['wave']}", W / 2, H / 2, 60, ORANGE, "center", True, INK, 4)
            sub = {2: "Sword blobs join in!", 3: "Archer blobs join in! Dodge their arrows",
                   6: "Shield blobs join in! They block 30% of fire", 8: "Armour blobs join in! 100 health",
                   10: "King blob is coming!"}.get(S["wave"], f"{len(S['blobs'])} blobs incoming")
            p.text(sub, W / 2, H / 2 + 40, 20, INK, "center")
            if S["wave"] == 10 and not self.save.stats.get("kings"):
                p.text("Defeat him to unlock a new cat: Grape!", W / 2, H / 2 + 84, 28, "#ffd23f", "center", True, INK, 3)
            p.alpha = 1
        if S.get("tut") and self.screen == "play":
            self.draw_tut()
        if S["toast"]:
            to = S["toast"]
            p.alpha = min(1, to["t"] * 2)
            tw = p.font(18).size(to["text"])[0] + 70
            p.rrect(W - tw - 16, H - 64, tw, 44, 22, "#3a1d10e6")
            p.circle(W - tw + 8, H - 42, 12, to["c"])
            p.text(to["text"], W - tw + 30, H - 36, 18, CREAM)
            p.alpha = 1
        if self.screen == "play" and S["msg"] > 0:
            p.alpha = min(1, S["msg"] * 1.5)
            p.text("King blob defeated!", W / 2, H / 2 - 10, 42, "#ffd23f", "center", True, INK, 4)
            if S["first_king"]:
                p.text("Grape cat unlocked! It is now in your cat choices", W / 2, H / 2 + 26, 20, INK, "center")
            p.alpha = 1

    # ------------------------------------------------ menus
    def button(self, label, x, y, w, h, action, primary=False, enabled=True, small=False):
        p = self.p
        if small:
            hover = pygame.Rect(x, y, w, h).collidepoint(self.mouse)
            p.rrect(x, y, w, h, h / 2, "#ffa040" if hover else ORANGE)
            p.text(label, x + w / 2, y + h / 2 + 5, 15, INK, "center")
            self.buttons.append((pygame.Rect(x, y, w, h), action))
            return
        hover = pygame.Rect(x, y, w, h).collidepoint(self.mouse)
        if primary:
            p.rrect(x, y, w, h, h / 2, "#ffa040" if hover else ORANGE)
            p.text(label, x + w / 2, y + h / 2 + 7, 20, INK, "center")
        else:
            p.rrect(x, y, w, h, h / 2, "#ffffff99" if hover else "#ffffff55")
            p.rrect(x + 2, y + 2, w - 4, h - 4, h / 2 - 2, "#4a2a14" if hover else "#3a1d10")
            p.text(label, x + w / 2, y + h / 2 + 7, 20, CREAM, "center")
        if enabled:
            self.buttons.append((pygame.Rect(x, y, w, h), action))

    def dim(self):
        shade = pygame.Surface((W, H), pygame.SRCALPHA)
        shade.fill((42, 20, 10, 70 if self.screen in INSIDE_SCREENS else 205))
        self.field.blit(shade, (0, 0))

    def title(self, s, y):
        self.p.text(s, W / 2, y, 50, ORANGE, "center", True)

    def draw_home(self):
        self.dim()
        p = self.p
        self.title("Cat Defence", 110)
        tw = p.font(50, True).size("Cat Defence")[0]
        p.text("v" + versions()[-1][0], W / 2 + tw / 2 + 8, 104, 16, CREAM)  # version next to the title (Oli)
        if new_year():
            p.text("Happy New Year!", W / 2, 131, 20, "#ffd23f" if int(self.t * 1.6) % 2 else "#ff8fd0", "center", True)
        p.text("Blobs are marching across the desert toward your cardboard box castle.", W / 2, 150, 17, CREAM, "center")
        p.text("Survive all 10 levels!", W / 2, 174, 17, CREAM, "center")
        bx = W / 2 - 130
        self.button("Play", bx, 196, 260, 48, lambda: self.go("playmenu"), True)
        self.button("Choose weapon", bx, 252, 260, 48, lambda: self.go("gun"))
        self.button("Choose cat", bx, 308, 260, 48, lambda: self.go("skin"))
        self.button("Badges", bx, 364, 260, 48, lambda: self.go("badges"))
        self.button("Leaderboard", bx, 420, 260, 48, lambda: self.go("leader"))
        self.button("Reset", W - 126, 12, 110, 40, lambda: self.go("reset"))
        self.button("Account", W - 126, 60, 110, 40, lambda: self.go("account"))
        self.button("Update log", 16, 12, 150, 40, lambda: self.go("log"))
        self.button("Use code", 16, 60, 150, 40, lambda: self.go("code"))
        d = self.save.data
        p.text(f"Weapon: {GUNS[d['gun']]['name']}  -  Cat: {SKINS[d['skin']]['name']}", W / 2, 492, 15, CREAM, "center")
        p.text("Up/Down to move, Space to shoot (hold to keep firing)", W / 2, 514, 14, "#fff4e0aa", "center")

    def pause(self):
        if self.screen == "play" and self.S:
            self.screen = "pause"

    def resume(self):
        if self.screen == "pause":
            self.screen = "play"

    def draw_log(self):
        """Update log: newest at the top. Scroll with the mouse wheel or Up/Down."""
        self.dim()
        p = self.p
        self.title("Update log", 60)
        top, bottom = 96, H - 62
        clip = self.field.get_clip()
        self.field.set_clip(pygame.Rect(0, top, W, bottom - top))
        y = top + 4 - self.log_scroll
        for name, sz, txt in reversed(versions()):
            big, mid = sz in ("O", "M"), sz == "m"
            fs = 16 if big else 14 if mid else 13
            lines = self.wrap(txt, fs, 600 - 120)
            h = max(56 if big else 40 if mid else 32, 14 + len(lines) * (fs + 4))
            if y + h > top - 10 and y < bottom + 10:
                if big:
                    p.rrect(W / 2 - 304, y - 3, 608, h + 6, 14, "#ffffff")
                p.rrect(W / 2 - 300, y, 600, h, 12, "#ffd23f" if big else "#ffe0a8" if mid else "#f2c77a")
                bw = 96 if big else 76 if mid else 62
                p.rrect(W / 2 - 290, y + h / 2 - (16 if big else 12), bw, 32 if big else 24, 12,
                        "#e8453c" if big else ORANGE if mid else INK)
                p.text(name, W / 2 - 290 + bw / 2, y + h / 2 + (9 if big else 6), 24 if big else 16 if mid else 13,
                       CREAM if not mid else INK, "center", big)
                for j, ln in enumerate(lines):
                    p.text(ln, W / 2 - 290 + bw + 14, y + h / 2 - (len(lines) - 1) * (fs + 4) / 2 + 5 + j * (fs + 4), fs, INK)
            y += h + 8
        self.field.set_clip(clip)
        self.log_max = max(0, y + self.log_scroll - bottom)
        self.button("Back", W / 2 - 70, H - 54, 140, 44, lambda: self.go("home"))

    def draw_pause(self):
        self.dim()
        self.title("Paused", 230)
        self.button("Resume defending", W / 2 - 300, 270, 190, 52, self.resume, True)
        self.button("Badges", W / 2 - 95, 270, 190, 52, lambda: self.go("pbadges"))
        self.button("Retreat to castle", W / 2 + 110, 270, 190, 52, lambda: self.go("home"))

    def go(self, screen):
        self.screen = screen
        self.lb_pending = None  # leaving the win screen without saving skips the leaderboard
        if screen == "leader":
            self.lb_scroll = 0
        if screen == "account":
            self.ac_note = ""
        if screen == "leader" and (self.world is None or self.world_err):
            self.load_world()
        if screen == "log":
            self.log_scroll = 0
        if screen == "code":  # a fresh safe drops in every time
            self.code_text, self.code_msg = "", "Type a code and open the safe"
            self.code_t0, self.code_open_t, self.code_shake_t, self.code_to = self.t, None, -9, None
        if screen in INSIDE_SCREENS:
            self.S = None

    def choose(self, key, item_id):
        self.save.data[key] = item_id
        self.save.write()

    def draw_picker(self, title, items, key, card_w, card_h, cols):
        self.dim()
        p = self.p
        self.title(title, 64)
        order = ("common", "special", "rare", "epic", "legendary", "secret")
        rm = GUN_RARITY if key == "gun" else SKIN_RARITY
        ids = sorted(items, key=lambda i: order.index(rm.get(i, "common")))
        gap = 10
        slots = []
        if key == "skin":
            # cat picker has 2 sections (Oli): Normal Cats and Special Cats, side by side
            groups = [("Normal Cats", [i for i in ids if rm.get(i) not in ("special", "secret")], 5),
                      ("Special Cats", [i for i in ids if rm.get(i) in ("special", "secret")], 4)]
            widths = [gc * card_w + (gc - 1) * gap for _, _, gc in groups]
            sx = (W - sum(widths) - 40) / 2
            for (gname, gids, gc), gw in zip(groups, widths):
                grow = (len(gids) + gc - 1) // gc
                p.rrect(sx - 8, 80, gw + 16, 34 + grow * (card_h + gap), 14, "#3a1d1055")
                p.text(gname, sx + gw / 2, 104, 22, "#ffd23f", "center", True)
                for i, iid in enumerate(gids):
                    r, c = divmod(i, gc)
                    slots.append((iid, sx + c * (card_w + gap), 112 + r * (card_h + gap)))
                sx += gw + 40
        else:
            for i, iid in enumerate(ids):
                r, c = divmod(i, cols)
                n_in_row = min(cols, len(ids) - r * cols)
                rx0 = (W - (n_in_row * card_w + (n_in_row - 1) * gap)) / 2
                slots.append((iid, rx0 + c * (card_w + gap), 84 + r * (card_h + gap)))
        for iid, x, y in slots:
            item = items[iid]
            lk = self.locked(item)
            chosen = self.save.data[key] == iid
            if key == "gun":  # each weapon sits on its own shelf
                p.rrect(x - 6, y + card_h + 1, card_w + 12, 8, 3, "#7a4a26")
            else:  # each cat sits on a cushion
                p.ellipse(x + card_w / 2, y + card_h + 1, card_w / 2 - 4, 7, "#5a7bd6" if rm.get(iid) in ("special", "secret") else "#e8507a")
            if chosen:
                p.rrect(x - 3, y - 3, card_w + 6, card_h + 6, 16, "#ffffff")
            ra = RARITY.get((GUN_RARITY if key == "gun" else SKIN_RARITY).get(iid))
            p.rrect(x, y, card_w, card_h, 14, ra[1] if ra else "#ffd99a" if chosen else "#f2c77a")
            if self.is_new(key, iid, item):  # silhouette with an Unlock button until revealed
                sc = (card_w - 20) / 150 if key != "gun" else .7
                sil = self.silhouette(self.render_preview(key, iid, sc))
                self.field.blit(sil, (x + (card_w - 150 * sc) / 2, y + 4))
                ra = RARITY.get((GUN_RARITY if key == "gun" else SKIN_RARITY).get(iid))
                if ra:
                    tw = p.font(11).size(ra[0].upper())[0] + 14
                    p.rrect(x + 6, y + 6, tw, 17, 8, INK)
                    p.text(ra[0].upper(), x + 13, y + 19, 11, CREAM)
                if key == "gun":
                    p.text("New weapon!", x + card_w / 2, y + card_h - 44, 15, INK, "center")
                bw = min(120, card_w - 20)
                self.button("Unlock", x + (card_w - bw) / 2, y + card_h - 36, bw, 30, lambda k=key, v=iid: self.start_reveal(k, v), True, small=True)
                continue
            if lk and rm.get(iid) == "secret":  # secret cats (Oli): only a question mark, no silhouette or name
                p.rrect(x + 6, y + 6, p.font(11).size("SECRET")[0] + 14, 17, 8, INK)
                p.text("SECRET", x + 13, y + 19, 11, CREAM)
                p.text("?", x + card_w / 2, y + card_h / 2 + 26, 72, "#7a1010", "center", True)
                continue
            # preview of the cat holding this gun / this cat holding your gun
            p.save()
            sc = (card_w - 20) / 150 if key != "gun" else .7
            p.translate(x + (card_w - 150 * sc) / 2 - (CASTLE + 38 - 52) * sc, y + 4)
            p.scale(sc)
            pv = Pen(self.field)
            pv.m, pv.alpha = p.m, p.alpha
            self.draw_cat(pv, 62, iid if key == "skin" else self.save.data["skin"],
                          iid if key == "gun" else self.save.data["gun"])
            p.restore()
            if ra:  # rarity tag in the corner
                tw = p.font(11).size(ra[0].upper())[0] + 14
                p.rrect(x + 6, y + 6, tw, 17, 8, INK)
                p.text(ra[0].upper(), x + 13, y + 19, 11, CREAM)
            name = item["name"]
            if key == "gun":
                self.draw_gun_stats(iid, item, x, y, card_w, lk)
                if not lk:
                    self.buttons.append((pygame.Rect(x, y, card_w, card_h), lambda k=key, v=iid: self.choose(k, v)))
            elif lk:
                p.rrect(x, y, card_w, card_h, 14, "#3a1d10cc")
                ls = 14 if p.font(14).size("LOCKED: " + name)[0] < card_w - 8 else 11
                p.text("LOCKED: " + name, x + card_w / 2, y + 34, ls, CREAM, "center")
                for j, ln in enumerate(self.wrap(self.lock_msg(item), 12, card_w - 16)):
                    p.text(ln, x + card_w / 2, y + 58 + j * 16, 12, CREAM, "center")
            else:
                lines = self.wrap(item.get("info", ""), 12, card_w - 10) if item.get("info") else []
                p.text(name, x + card_w / 2, y + card_h - 14 - 16 * len(lines), 15, INK, "center")
                for j, ln in enumerate(lines):
                    p.text(ln, x + card_w / 2, y + card_h - 12 - 15 * (len(lines) - 1 - j), 12, INK, "center")
                self.buttons.append((pygame.Rect(x, y, card_w, card_h), lambda k=key, v=iid: self.choose(k, v)))
        by = max(y for _, _, y in slots) + card_h + gap + 6
        self.button("Back", W / 2 - 70, min(by, H - 54), 140, 44, lambda: self.go("home"))

    def draw_gun_stats(self, iid, G, x, y, w, lk):
        """Name, damage and bullets-per-second bars, and the special ability on a weapon card."""
        p = self.p
        p.text(G["name"], x + w / 2, y + 102, 15, INK, "center")
        dmg = TNT_DMG if G.get("dyn") else G["dmg"]
        bps = G["shots"] / G["cool"]
        for j, (lbl, v, mx, txt, c) in enumerate((
                ("Damage", dmg, MAX_DMG, f"{dmg}" + (f" x{G['shots']}" if G["shots"] > 1 else ""), "#e8453c"),
                ("Bullets/s", bps, MAX_BPS, f"{round(bps, 1):g}", "#2f7fd6"))):
            by = y + 112 + j * 16
            p.text(lbl, x + 10, by + 9, 11, INK)
            p.rrect(x + 72, by + 2, w - 122, 8, 4, "#00000022")
            p.rrect(x + 72, by + 2, max(8, (w - 122) * min(1, v / mx)), 8, 4, c)
            p.text(txt, x + w - 10, by + 9, 11, INK, "right")
        p.text("DESCRIPTION", x + w / 2, y + 160, 10, "#3a1d10bb", "center")
        txt = self.lock_msg(G) if lk else ABILITY.get(iid, "")
        for j, ln in enumerate(self.wrap(txt, 12, w - 14)[:2]):
            p.text(ln, x + w / 2, y + 174 + j * 14, 12, INK, "center")
        if lk:
            p.rrect(x, y, w, 190, 14, "#3a1d1066")
            p.rrect(x + w / 2 - 40, y + 40, 80, 22, 11, INK)
            p.text("LOCKED", x + w / 2, y + 56, 13, CREAM, "center")

    def wrap(self, text, size, width):
        f, lines, cur = self.p.font(size), [], ""
        for word in text.split():
            test = (cur + " " + word).strip()
            if f.size(test)[0] > width and cur:
                lines.append(cur)
                cur = word
            else:
                cur = test
        return lines + [cur]

    def draw_badges(self):
        self.dim()
        p = self.p
        self.title("Badges", 64)
        cw, ch, gap = 300, 96, 10
        st = self.save.stats
        for i, b in enumerate(BADGES):
            r, c = divmod(i, 3)
            n_in_row = min(3, len(BADGES) - r * 3)
            x = (W - (n_in_row * cw + (n_in_row - 1) * gap)) / 2 + c * (cw + gap)
            y = 84 + r * (ch + gap)
            v = st.get(b["id"], 0)
            n = tier_of(b, v)
            p.rrect(x - 6, y + ch + 1, cw + 12, 8, 3, "#d4a017")  # trophy shelf
            p.rrect(x, y, cw, ch, 14, "#f2c77a")
            p.circle(x + 34, y + ch / 2, 24, "#00000033")
            p.circle(x + 34, y + ch / 2, 21, TIERS[n][0])
            p.text(TIERS[n][1], x + 34, y + ch / 2 + 8, 22, INK, "center", True)
            p.text(f"{b['name']} - {TIERS[n][2]}", x + 66, y + 24, 15, INK)
            nxt = b["goals"][n] if n < 3 else None
            p.text(f"{b['what']}: {v}" + (f"  ({TIERS[n + 1][2]} at {nxt})" if nxt else "  (Gold!)"), x + 66, y + 44, 12, INK)
            p.text("Gold reward: " + b["reward"] + (" (unlocked!)" if n == 3 else ""), x + 66, y + 62, 12, INK)
            for k in range(3):
                p.rrect(x + 66 + k * 28, y + 74, 24, 7, 3, TIERS[k + 1][0] if k < n else "#3a1d1033")
        self.button("Back", W / 2 - 70, 84 + 3 * (ch + gap) + 6, 140, 44, lambda: self.go("pause" if self.screen == "pbadges" else "home"))

    def reset_progress(self):
        old = self.save.data
        # back to only the 6 free cats, the 3 starter guns and no badges
        self.save.data = {"stats": {}, "mini": False, "gun": "blaster", "skin": "ginger",
                          "leaderboard": self.save.data.get("leaderboard", [])}  # Reset keeps the leaderboard
        for k in ("account", "favcat", "myruns", "name"):  # ...and your account
            if k in old:
                self.save.data[k] = old[k]
        self.save.write()
        self.screen = "home"

    def redeem(self, raw):
        """Every secret code lives here; returns the screen to open, or None for a wrong code."""
        c = "".join(ch for ch in raw.lower() if ch.isalpha())
        if c == "chickendefence":  # secret code (Oli): unlocks Nugget the chicken and the Clucker
            self.save.stats["chicken"] = 1
            self.save.write()
            return "skin"
        if c == "mifn":  # master key (Oli): every account that has been made
            self.accts, self.accts_err, self.lb_scroll = None, False, 0
            self.online(self.load_accounts)
            return "accounts"
        if c in ("hacking", "hackinglol"):  # secret code (Oli): every gold badge
            for b in BADGES:
                self.save.stats[b["id"]] = max(self.save.stats.get(b["id"], 0), b["goals"][2])
            self.save.write()
            return "badges"
        return None

    def try_code(self):
        if self.code_open_t is not None:
            return
        if not self.code_text.strip():
            self.code_msg = "Type a code first!"
            return
        to = self.redeem(self.code_text)
        if not to:
            self.code_msg, self.code_shake_t = "Wrong code! The safe stays shut.", self.t
            return
        self.code_msg, self.code_open_t, self.code_to = "Code accepted! The safe swings open...", self.t, to

    def draw_code(self):
        """Use code (Oli): a safe drops into the middle of the castle; type a code on its screen to open it."""
        self.dim()
        p = self.p
        self.title("Use code", 70)
        drop = min(1, (self.t - self.code_t0) / .5)
        st = self.t - self.code_shake_t
        x = W / 2 - 200 + (math.sin(st * 45) * 10 if st < .4 else 0)
        y = 100 - 420 * (1 - drop) ** 2
        w, h = 400, 280
        p.rect(x + 20, y + h + 4, 44, 16, "#1b1f24")
        p.rect(x + w - 64, y + h + 4, 44, 16, "#1b1f24")
        p.rect(x - 6, y - 6, w + 12, h + 12, "#1b1f24")
        p.rect(x + 10, y + 10, w - 20, h - 20, "#6b4a08")
        for r, col in ((150, "#d4a017"), (90, "#f0c030"), (40, "#ffe27a")):
            p.ellipse(x + w / 2, y + h / 2, min(r * 1.3, w / 2 - 12), min(r, h / 2 - 12), col)
        o = 0 if self.code_open_t is None else min(1, (self.t - self.code_open_t) / .9)
        o = o * o * (3 - 2 * o)
        if o > 0:  # the door swings open on its left hinge
            dw = w * math.cos(o * math.radians(80))
            grow = 40 * o
            p.poly([(x, y), (x + dw, y - grow), (x + dw, y + h + grow), (x, y + h)], "#3d434b")
            p.poly([(x + 4, y + 4), (x + dw - 4, y - grow + 6), (x + dw - 4, y + h + grow - 6), (x + 4, y + h - 4)], "#7d8792")
            if self.t - self.code_open_t > 1.4:
                self.go(self.code_to)
                return
        else:
            p.rect(x, y, w, h, "#3d434b")
            p.rect(x + 4, y + 4, w - 8, h - 8, "#7d8792")
            p.rect(x + 4, y + 4, w - 8, 6, "#9aa4b0")
            for rx, ry in ((x + 10, y + 10), (x + w - 20, y + 10), (x + 10, y + h - 20), (x + w - 20, y + h - 20)):
                p.rect(rx, ry, 10, 10, "#c9ced6")
            cx, cy = x + 70, y + 112
            p.circle(cx, cy, 46, "#3d434b")
            p.circle(cx, cy, 40, "#c9ced6")
            for i in range(20):
                a = i / 20 * math.tau
                p.line(cx + math.cos(a) * 28, cy + math.sin(a) * 28, cx + math.cos(a) * 40, cy + math.sin(a) * 40, "#3d434b", 3)
            p.circle(cx, cy, 22, "#3d434b")
            p.rect(x + 134, y + 70, 246, 58, "#3d434b")
            p.rect(x + 138, y + 74, 238, 50, "#0f2a14")
            caret = "_" if int(self.t * 2) % 2 else ""
            if self.code_text:
                p.text(self.code_text.upper() + caret, x + 150, y + 110, 26, "#5dff7a")
            else:
                p.text("Type a code" + caret, x + 150, y + 110, 26, "#5dff7a66")
            p.rect(x + 250, y + 150, 120, 18, "#3d434b")
            p.rect(x + 253, y + 153, 114, 12, "#c9ced6")
            p.rect(x + 300, y + 136, 22, 46, "#3d434b")
            p.rect(x + 303, y + 139, 16, 40, "#9aa4b0")
            p.text(self.code_msg, x + w / 2, y + h - 30, 16, CREAM, "center")
        if o > 0:
            p.text(self.code_msg, W / 2, y + h + 50, 16, CREAM, "center")
        self.button("Open safe", W / 2 - 170, 440, 160, 48, self.try_code, True)
        self.button("Back", W / 2 + 10, 440, 160, 48, lambda: self.go("home"))

    def draw_reset(self):
        self.dim()
        self.title("Are You Sure?", 210)
        self.p.text("All your cats, badges and guns will be reset.", W / 2, 252, 18, CREAM, "center")
        self.button("Yes", W / 2 - 170, 290, 160, 52, self.reset_progress, True)
        self.button("No", W / 2 + 10, 290, 160, 52, lambda: self.go("home"))

    def draw_end(self):
        self.dim()
        p = self.p
        self.title(self.end_title, 210)
        y = 300
        if self.lb_pending:  # a win: long message over two lines, then ask for a name
            words, lines = self.end_text.split(" "), [""]
            for w_ in words:
                if p.font(16).size(lines[-1] + " " + w_)[0] > 680:
                    lines.append("")
                lines[-1] = (lines[-1] + " " + w_).strip()
            for i, ln in enumerate(lines):
                p.text(ln, W / 2, 250 + i * 24, 16, CREAM, "center")
            y = 250 + len(lines) * 24 + 14
            p.text(f"Saving as {self.account()['name']} (signed in)" if self.account() else "What name or username do you want on the leaderboard?", W / 2, y, 18, ORANGE, "center")
            y += 14
        else:
            p.text(self.end_text, W / 2, 260, 18, CREAM, "center")
        if self.lb_pending:  # type your name, Enter or the button saves your time
            p.rrect(W / 2 - 200, y, 220, 46, 23, ORANGE)
            p.rrect(W / 2 - 197, y + 3, 214, 40, 20, "#fff4e0")
            caret = "|" if int(self.t * 2) % 2 else ""
            p.text((self.lb_name or "Name or username") + caret, W / 2 - 182, y + 30, 18, INK if self.lb_name else "#3a1d1077")
            self.button("Save my time", W / 2 + 30, y, 170, 46, self.save_time, True)
            y += 64
        def again():
            self.tut_mode = False
            self.start()
        self.button("Play again", W / 2 - 170, y, 160, 52, again, not self.lb_pending)
        self.button("Home", W / 2 + 10, y, 160, 52, lambda: self.go("home"))

    def save_time(self):
        if not self.lb_pending:
            return
        name = self.account()["name"] if self.account() else (self.lb_name.strip() or "Mystery cat")[:16]
        lb_t, lb_gun, lb_skin, lb_sp = self.lb_pending["t"], self.lb_pending["gun"], self.lb_pending["skin"], self.lb_pending["sp"]
        self.save.data["name"] = name
        lb = self.save.data.setdefault("leaderboard", [])
        lb.append(dict(n=name, **self.lb_pending))
        lb.sort(key=lambda e: e["t"])
        del lb[100:]
        self.save.write()
        self.lb_pending = None
        self.lb_tab, self.world, self.world_err = "world", [], False
        self.go("leader")
        self.world = None
        self.online(lambda: (self.send_world(name, lb_t, lb_gun, lb_skin, lb_sp), self.load_world_now()))

    def online(self, job):
        """Run a web request in the background so the game never freezes."""
        if SB_URL.startswith("http"):
            threading.Thread(target=job, daemon=True).start()
        else:
            self.world_err = True

    def sb(self, path, data=None):
        headers = {"apikey": SB_KEY, "Content-Type": "application/json", "Prefer": "return=representation"}
        tok = self.token() if data else None
        if tok:
            headers["Authorization"] = "Bearer " + tok
        req = urllib.request.Request(SB_URL + "/rest/v1/" + path, data=data, headers=headers, method="POST" if data else "GET")
        with urllib.request.urlopen(req, timeout=8) as r:
            return r.read()

    def send_world(self, name, t, gun, skin, sp):
        row = {"name": name, "time": round(t, 1)}
        if self.account():
            row["user_id"] = self.account()["id"]
        # newer columns first; if the database doesn't have them yet, save with fewer details
        for r in (dict(row, gun=gun, skin=skin, splits=sp), dict(row, gun=gun), row):
            try:
                d = json.loads(self.sb("scores?select=id", json.dumps(r).encode()) or b"[]")
                if d and d[0].get("id") is not None:
                    self.save.data.setdefault("myruns", []).append(d[0]["id"])
                    self.save.write()
                self.refresh_fav()
                return
            except Exception:
                pass
        if not self.account():
            self.world_note = "Saved on this computer, but that name belongs to an account. Sign in to use it!"

    def load_world_now(self):
        self.world_seq = getattr(self, "world_seq", 0) + 1
        seq = self.world_seq  # only the newest request may fill the board
        try:
            d = json.loads(self.sb("scores?select=*&order=time.asc&limit=100"))
            if seq == self.world_seq:
                self.world, self.world_err = [dict(n=e["name"], t=e["time"], gun=e.get("gun"), skin=e.get("skin"), sp=e.get("splits"), d=(e.get("created_at") or "")[:10], id=e.get("id"), uid=e.get("user_id")) for e in d], False
                self.check_medal()
        except Exception:
            if seq == self.world_seq:
                self.world_err = True

    def load_world(self):
        self.world_err = False
        self.online(self.load_world_now)

    def draw_leader(self):
        self.dim()
        p = self.p
        self.title("Leaderboard", 110)
        def tab(t):
            self.lb_tab, self.lb_scroll = t, 0
            if t == "world":
                self.load_world()
        self.button("World", W / 2 - 150, 122, 140, 34, lambda: tab("world"), self.lb_tab == "world")
        self.button("This computer", W / 2 + 10, 122, 140, 34, lambda: tab("mine"), self.lb_tab == "mine")
        if self.lb_tab == "world":
            p.text(getattr(self, "world_note", "") or "Top 100 fastest times in the whole world (scroll for more)", W / 2, 174, 14, CREAM, "center")
            lb = self.world or []
            empty = ("Can't reach the world leaderboard right now. Check your internet!" if self.world_err
                     else "Loading..." if self.world is None else "No times yet. Be the first in the world!")
        else:
            p.text("Top 100 fastest times on this computer (scroll for more)", W / 2, 174, 14, CREAM, "center")
            lb = self.save.data.get("leaderboard", [])
            empty = "No times yet. Beat all 10 levels to get on the board!"
        if not lb:
            p.text(empty, W / 2, 230, 17, CREAM, "center")
        # top 100 (Oli): 10 rows fit, scroll with the mouse wheel or Up/Down for the rest
        self.lb_max = max(0, len(lb) - 10) * 28
        self.lb_scroll = max(0, min(getattr(self, "lb_scroll", 0), self.lb_max))
        for i, e in enumerate(lb):
            y = 184 + i * 28 - self.lb_scroll
            if y < 180 or y > 440:
                continue
            # click a row to see that run (Oli)
            self.buttons.append((pygame.Rect(W / 2 - 280, y, 560, 24), lambda lb=lb, i=i: self.show_run(lb, i)))
            if pygame.Rect(W / 2 - 280, y, 560, 24).collidepoint(self.mouse):
                p.rect(W / 2 - 284, y - 2, 568, 28, "#fff4e0")
            p.rrect(W / 2 - 280, y, 560, 24, 9, "#f2c77a")
            p.rect(W / 2 - 286, y + 24, 572, 3, "#d4a017")
            p.circle(W / 2 - 262, y + 13, 11, ("#ffd23f", "#c9ced6", "#cd7f32")[i] if i < 3 else INK)
            p.text(str(i + 1), W / 2 - 262, y + 18, 13, INK if i < 3 else CREAM, "center")
            p.text(e["n"], W / 2 - 240, y + 19, 15, INK)
            p.text(GUNS.get(e.get("gun"), {}).get("name", ""), W / 2 + 120, y + 18, 12, "#3a1d10aa", "right")
            p.text(fmt_time(e["t"]), W / 2 + 268, y + 20, 18, INK, "right", True)
        self.button("Back", W / 2 - 70, 470, 140, 44, lambda: self.go("home"))

    def load_accounts(self):
        """Master key page: usernames come from the list_accounts database function (never PINs)."""
        try:
            req = urllib.request.Request(SB_URL + "/rest/v1/rpc/list_accounts", data=b"{}", method="POST",
                                         headers={"apikey": SB_KEY, "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=8) as r:
                acc = json.loads(r.read())
            best, cnt = {}, {}
            try:
                for x in json.loads(self.sb("scores?select=user_id,time&user_id=not.is.null&limit=10000")):
                    u = x["user_id"]
                    cnt[u] = cnt.get(u, 0) + 1
                    best[u] = min(best.get(u, x["time"]), x["time"])
            except Exception:
                pass
            for a in acc:
                a["runs"], a["best"] = cnt.get(a["id"], 0), best.get(a["id"])
            self.accts = acc
        except Exception:
            self.accts_err = True

    def draw_accounts(self):
        self.dim()
        p = self.p
        self.title("All accounts", 110)
        acc = getattr(self, "accts", None)
        if getattr(self, "accts_err", False):
            p.text("Couldn't load the accounts. Check your internet!", W / 2, 174, 14, CREAM, "center")
        elif acc is None:
            p.text("Loading...", W / 2, 174, 14, CREAM, "center")
        else:
            p.text(f"{len(acc)} account{' has' if len(acc) == 1 else 's have'} been made. Click one to see its profile", W / 2, 174, 14, CREAM, "center")
        acc = acc or []
        self.lb_max = max(0, len(acc) - 10) * 28
        self.lb_scroll = max(0, min(getattr(self, "lb_scroll", 0), self.lb_max))
        for i, a in enumerate(acc):
            y = 184 + i * 28 - self.lb_scroll
            if y < 180 or y > 440:
                continue
            r = pygame.Rect(W / 2 - 280, y, 560, 24)
            self.buttons.append((r, lambda a=a: self.open_profile(a["id"], a.get("name") or "?", "accounts")))
            if r.collidepoint(self.mouse):
                p.rect(W / 2 - 284, y - 2, 568, 28, "#fff4e0")
            p.rrect(W / 2 - 280, y, 560, 24, 9, "#f2c77a")
            p.rect(W / 2 - 286, y + 24, 572, 3, "#d4a017")
            p.circle(W / 2 - 262, y + 13, 11, INK)
            p.text(str(i + 1), W / 2 - 262, y + 18, 13, CREAM, "center")
            p.text(a.get("name") or "?", W / 2 - 240, y + 19, 15, INK)
            p.text(f"Joined {str(a.get('joined') or '')[:10]} - {a['runs']} run{'' if a['runs'] == 1 else 's'}", W / 2 + 150, y + 18, 12, "#3a1d10aa", "right")
            p.text(fmt_time(a["best"]) if a.get("best") else "-", W / 2 + 268, y + 20, 18, INK, "right", True)
        self.button("Back", W / 2 - 70, 470, 140, 44, lambda: self.go("home"))

    def show_run(self, lb, i):
        self.run_lb, self.run_i, self.screen = lb, i, "run"

    def draw_run(self):
        """Run info (Oli): weapon, cat, level times and the run's place overall and with its weapon."""
        self.dim()
        p = self.p
        lb, i = self.run_lb, self.run_i
        e = lb[i]
        G, K = GUNS.get(e.get("gun")), SKINS.get(e.get("skin"))
        ordn = lambda n: f"{n}{'th' if 10 < n % 100 < 14 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"
        self.title(f"{e['n']}'s run", 92)
        p.rect(W / 2 - 220, 112, 440, 150, "#f2c77a")
        if G or K:
            surf = pygame.Surface((170, 120), pygame.SRCALPHA)
            pen = Pen(surf)
            pen.translate(52 - (CASTLE + 38), 0)
            self.draw_cat(pen, 66, e.get("skin") if K else "ginger", e.get("gun") if G else "blaster")
            self.field.blit(surf, (W / 2 - 210, 128))
        tx = W / 2 - 30
        where = "in the world" if self.lb_tab == "world" else "on this computer"
        p.text(f"{ordn(i + 1)} overall {where}", tx, 140, 19, "#b8430a")
        y = 166
        if G:
            wr = sum(1 for x in lb[:i] if x.get("gun") == e.get("gun")) + 1
            p.text(f"{ordn(wr)} with the {G['name']}", tx, y, 19, "#b8430a")
            y += 26
        for label, val in (("Time", fmt_time(e["t"])), ("Weapon", G["name"] if G else "not recorded"), ("Cat", K["name"] if K else "not recorded")) + ((("Date", e["d"]),) if e.get("d") else ()):
            p.text(f"{label}: {val}", tx, y, 15, INK)
            y += 20
        p.text("Time on each level", W / 2, 292, 18, CREAM, "center")
        sp = e.get("sp") or []
        if sp:
            best = min(sp)
            for j, t in enumerate(sp[:10]):
                x, yy = W / 2 - 350 + (j % 5) * 142, 304 + (j // 5) * 60
                p.rect(x, yy, 132, 52, "#ffd23f" if t == best else "#f2c77a")
                p.text(f"Level {j + 1}", x + 66, yy + 18, 12, "#3a1d10aa", "center")
                p.text(fmt_time(t), x + 66, yy + 42, 18, INK, "center")
        else:
            p.text("Level times were not recorded for this run.", W / 2, 340, 16, CREAM, "center")

        def back():
            self.screen = "leader"  # keeps your place in the list
        if e.get("uid"):
            self.button("User Profile", W / 2 - 250, 440, 200, 44, lambda: self.open_profile(e["uid"], e["n"], "run"), True)
            self.button("Back to leaderboard", W / 2 - 30, 440, 240, 44, back)
        else:
            self.button("Back to leaderboard", W / 2 - 120, 440, 240, 44, back)

    def draw_hud(self):
        self.win.fill(parse(INK)[:3])
        hp = Pen(self.win)
        ny = new_year()
        if ny:  # Oli: a Happy New Year sign under every Cat Defence title on the 1st of January
            hp.text("Cat Defence", 16, 27, 24, ORANGE, big=True)
            hp.text("Happy New Year!", 16, 45, 14, "#ffd23f" if int(self.t * 1.6) % 2 else "#ff8fd0", big=True)
        else:
            hp.text("Cat Defence", 16, 38, 30, ORANGE, big=True)
        # Oli: a dark green studio sign next to the top title
        sx = 16 + hp.font(24 if ny else 30, True).size("Cat Defence")[0] + 14
        sw = hp.font(14).size("Pythons in Program Studios")[0] + 20
        hp.rrect(sx + 3, 14, sw, 26, 3, "#00000066")
        hp.rrect(sx - 2, 9, sw + 4, 30, 3, "#0f3318")
        hp.rrect(sx, 11, sw, 26, 2, "#1d5a2c")
        # Oli: a pixel python slithers through the sign, weaving behind and in front of the words
        P, T, L = 3, self.t, 18
        gw, gh = (sw + 2) // P, 26 // P
        head = (T * 9) % (gw + L + 6) - 3
        segs = []
        for i in range(L, -1, -1):
            x = round(head - i)
            if 0 <= x < gw:
                y = round(gh / 2 - 1 + math.sin(x * .42) * (gh / 2 - 2.5))
                segs.append((i, x, y, math.cos(x * .42) > 0))

        def snake(front):
            for i, x, y, f in segs:
                if f != front:
                    continue
                px, py = sx + x * P, 11 + y * P
                hp.rect(px, py, P, P * (1 if i > L - 3 else 2), "#5f8f22" if i == 0 else "#3e6b1a" if i % 4 == 2 else "#a6d84e")
                if i == 0:
                    hp.rect(px + P, py, P, 2 * P, "#5f8f22")
                    hp.rect(px + P, py, P, P, "#111111")
                    if math.sin(T * 12) > 0:
                        hp.rect(px + 2 * P, py + P, P, P, "#e8303a")
        snake(False)
        hp.text("Pythons in Program Studios", sx + 10, 30, 14, "#eafbe8")
        snake(True)
        S = self.S
        if S and S.get("tut") and self.screen in ("play", "pause", "tutend"):
            hp.text(f"Tutorial  -  Step {min(S['tut']['i'] + 1, len(TUT_STEPS))} of {len(TUT_STEPS)}", W - 16, 32, 16, CREAM, "right")
        elif S and self.screen in ("play", "end"):
            left = sum(1 for b in S["blobs"] if not b["dead"])
            info = f"Time {fmt_time(S.get('time', 0))}  -  Level {S['wave']} of {WAVES}  -  Blobs left: {left}" + ("  -  Minigun!" if S["up"] else "") + \
                   f"  -  Castle {round(S['castle'] / CASTLE_HP * 100)}%"
            hp.text(info, W - 16, 32, 16, CREAM, "right")

    # ------------------------------------------------ main loop
    def run(self, max_frames=None, script=None):
        frame = 0
        running = True
        while running:
            dt = min(.05, self.clock.tick(60) / 1000)
            self.t += dt
            self.mouse = (-1, -1)
            mx, my = pygame.mouse.get_pos()
            self.mouse = (mx, my - HUD_H)
            events = pygame.event.get()
            if script:
                events += script(self, frame)
            for e in events:
                if e.type == pygame.QUIT:
                    running = False
                elif e.type == pygame.KEYDOWN and self.screen == "acform":
                    if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                        self.ac_submit()
                    elif e.key in (pygame.K_TAB, pygame.K_DOWN, pygame.K_UP):
                        self.ac_field = 1 - self.ac_field
                    elif e.key == pygame.K_BACKSPACE:
                        if self.ac_field:
                            self.ac_pin = self.ac_pin[:-1]
                        else:
                            self.ac_name = self.ac_name[:-1]
                    elif e.key == pygame.K_ESCAPE:
                        self.go("account")
                    elif e.unicode and e.unicode.isprintable():
                        if self.ac_field and e.unicode.isdigit() and len(self.ac_pin) < 4:
                            self.ac_pin += e.unicode
                        elif not self.ac_field and len(self.ac_name) < 16:
                            self.ac_name += e.unicode
                elif e.type == pygame.KEYDOWN and self.screen == "code":
                    # typing a code into the safe (Use code, Oli)
                    if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                        self.try_code()
                    elif e.key == pygame.K_BACKSPACE:
                        self.code_text = self.code_text[:-1]
                    elif e.key == pygame.K_ESCAPE:
                        self.go("home")
                    elif e.unicode and e.unicode.isprintable() and len(self.code_text) < 16 and self.code_open_t is None:
                        self.code_text += e.unicode
                elif e.type == pygame.KEYDOWN and self.screen == "end" and self.lb_pending:
                    # typing a name for the leaderboard
                    if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                        self.save_time()
                    elif e.key == pygame.K_BACKSPACE:
                        self.lb_name = self.lb_name[:-1]
                    elif e.key == pygame.K_ESCAPE:
                        self.go("home")
                    elif e.unicode and e.unicode.isprintable() and len(self.lb_name) < 16 and not self.account():
                        self.lb_name += e.unicode
                elif e.type == pygame.KEYDOWN:
                    if e.key in (pygame.K_p, pygame.K_ESCAPE) and self.screen in ("play", "pause"):
                        self.pause() if self.screen == "play" else self.resume()
                    elif e.key == pygame.K_SPACE and self.screen == "play":
                        self.shoot()
                    elif self.screen == "home" and e.unicode:
                        # secret code: type HACKING on the home screen (Oli) to get every gold badge
                        self.typed = (getattr(self, "typed", "") + e.unicode.lower())[-20:]
                        if self.typed.replace(" ", "").endswith("chickendefence"):  # secret code (Oli): unlocks Nugget the chicken
                            self.typed = ""
                            self.screen = self.redeem("chickendefence")
                        if self.typed.endswith("hacking"):
                            self.typed = ""
                            self.screen = self.redeem("hacking")
                    elif e.key in (pygame.K_UP, pygame.K_DOWN) and self.screen in ("leader", "accounts"):
                        self.lb_scroll = max(0, min(getattr(self, "lb_max", 0), getattr(self, "lb_scroll", 0) + (56 if e.key == pygame.K_DOWN else -56)))
                    elif e.key in (pygame.K_UP, pygame.K_DOWN) and self.screen == "log":
                        self.log_scroll = max(0, min(self.log_max, self.log_scroll + (60 if e.key == pygame.K_DOWN else -60)))
                    elif e.key == pygame.K_ESCAPE and self.screen == "run":
                        self.screen = "leader"
                    elif e.key == pygame.K_ESCAPE and self.screen == "pbadges":
                        self.screen = "pause"
                    elif e.key == pygame.K_ESCAPE and self.screen != "home":
                        self.screen = "home"
                elif e.type == pygame.MOUSEWHEEL and self.screen in ("leader", "accounts"):
                    self.lb_scroll = max(0, min(getattr(self, "lb_max", 0), getattr(self, "lb_scroll", 0) - e.y * 56))
                elif e.type == pygame.MOUSEWHEEL and self.screen == "log":
                    self.log_scroll = max(0, min(self.log_max, self.log_scroll - e.y * 40))
                elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                    pos = (e.pos[0], e.pos[1] - HUD_H)
                    for rect, action in self.buttons:
                        if rect.collidepoint(pos):
                            action()
                            break
            if self.screen == "pan":
                self.pan += dt / PAN_TIME
                if self.pan >= 1:
                    self.pan, self.screen = -1.0, "desert"
                    self.start()
            if self.screen == "play" and self.S:
                self.update(dt, pygame.key.get_pressed())
            self.buttons = []
            Pen.square, Pen.defer = False, []
            self.draw_field()
            small = pygame.transform.scale(self.field, (W // PIX, H // PIX))
            self.field.blit(pygame.transform.scale(small, (W, H)), (0, 0))
            later, Pen.defer = Pen.defer, None
            for surf, m, a, args in later:
                pen = Pen(surf)
                pen.m, pen.alpha = m, a
                pen.text(*args)
            Pen.square = True
            if self.screen in ("home", "gun", "skin", "badges", "log", "reset", "leader", "code", "run", "playmenu", "account", "acform", "profile", "accounts") and not self.cam_ready():
                pass  # menus appear once the camera reaches their room
            elif self.screen == "home":
                self.draw_home()
            elif self.screen == "gun":
                self.draw_picker("Pick your weapon", GUNS, "gun", 178, 192, 5)
            elif self.screen == "skin":
                self.draw_picker("Pick your cat", SKINS, "skin", 92, 114, 7)  # smaller cards so every cat fits (Oli)
            elif self.screen in ("badges", "pbadges"):
                self.draw_badges()
            elif self.screen == "end":
                self.draw_end()
            elif self.screen == "reset":
                self.draw_reset()
            elif self.screen == "pause":
                self.draw_pause()
            elif self.screen == "reveal":
                self.draw_reveal()
            elif self.screen == "log":
                self.draw_log()
            elif self.screen == "leader":
                self.draw_leader()
            elif self.screen == "code":
                self.draw_code()
            elif self.screen == "run":
                self.draw_run()
            elif self.screen == "playmenu":
                self.draw_playmenu()
            elif self.screen == "account":
                self.draw_account()
            elif self.screen == "acform":
                self.draw_acform()
            elif self.screen == "profile":
                self.draw_profile()
            elif self.screen == "accounts":
                self.draw_accounts()
            elif self.screen == "tutend":
                self.draw_tutend()
            self.draw_hud()
            self.win.blit(self.field, (0, HUD_H))
            pygame.display.flip()
            frame += 1
            if max_frames and frame >= max_frames:
                break
        pygame.quit()


if __name__ == "__main__":
    Game().run()
