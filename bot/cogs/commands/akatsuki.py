# ╔══════════════════════════════════════════════════════════════════╗
# ║                                                                  ║
# ║   UND — All In One                                               ║
# ║                                                                  ║
# ║   © 2026 KURAPIKA — All Rights Reserved                          ║
# ║   Built & owned by Kurapika                                      ║
# ╚══════════════════════════════════════════════════════════════════╝

"""Akatsuki Clan server automation.

One command builds the whole clan layer:

    >akatsuki setup [#channel]

* creates the rank roles (Genin → Kage) and the clan roles,
* maps them to the leveling system so members are promoted automatically,
* posts the "I accept" verification panel,
* posts the ticket panel,
* then `>akatsuki welcome #channel` turns on the join message.
"""

from __future__ import annotations

import asyncio
import io
import math
import os
from datetime import datetime, timezone

import aiosqlite
import discord
from discord.ext import commands, tasks

from utils.config import BRAND_NAME, OWNER_IDS
from utils.emoji import (
    ARROWRED,
    CHANNEL,
    CROSS,
    DENIED,
    GAMES,
    ICONS_PLUS,
    INFO,
    LEVEL_UP,
    LOCK,
    MINECRAFT,
    MUSIC,
    NEW,
    PIN,
    RED_BUTTON,
    STAR,
    SWORD,
    TICK,
    TICKET,
    WARNING,
    WIFI,
    ZARROW,
    ZBOT,
    ZCROSS,
    ZMODULE,
    ZPEOPLE,
    ZPLUS,
    ZSAFE,
    ZSETTINGS,
    CODEBASE,
    HANDSHAKE,
    HEART3,
    MESSAGE,
    TARGET,
    TIME,
    ZBAN,
    ZWARNING,
)

from .j2c import ControlPanelView
from .logging import LOG_CATEGORIES

CLAN_INVITE = "https://discord.gg/Q2tB8xHuTD"

DB_PATH = "db/akatsuki.db"
LEVELING_DB = "db/leveling.db"
BANNER_FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "assets",
    "akatsuki_banner.png",
)

# level, role name, colour — taken from the Akatsuki Clan template
RANKS = [
    (5, "🍃 Genin", 0x80ED99),
    (15, "🌀 Chūnin", 0x4CC9F0),
    (30, "⚡ Jōnin", 0xC77DFF),
    (50, "🔥 Kage", 0xFFD60A),
]

CLAN_ROLES = [
    ("☁ Akatsuki Member", 0xF25C54),
    ("🎯 Recruit", 0xFFBA08),
    ("✅ Verified", 0xFF0000),
]

PING_ROLES = ["🔔 Announcements", "🎉 Events", "☕ Java", "📱 Bedrock"]

STAFF_ROLE_NAMES = ["👑 Leader", "🩸 Co-Leader", "🛡 Moderator"]

# one channel per log type — no more "everything in #logs"
LOG_CHANNEL_NAMES = {
    "message_events": ("logs-messages", "Message edits, deletes and bulk deletes"),
    "join_leave_events": ("logs-members", "Joins, leaves and nickname changes"),
    "member_moderation": ("logs-moderation", "Bans, kicks, timeouts and warnings"),
    "voice_events": ("logs-voice", "Voice join, leave and move"),
    "channel_events": ("logs-channels", "Channel and permission changes"),
    "role_events": ("logs-roles", "Role create, delete, update and member roles"),
    "emoji_events": ("logs-emojis", "Emoji and sticker changes"),
    "reaction_events": ("logs-reactions", "Reactions added and removed"),
    "system_events": ("logs-system", "Bot and server settings"),
}

SELF_ROLE_GROUPS = [
    {
        "key": "platform",
        "title": "🎮 Platform",
        "description": "Which version do you play on? You can pick **both**.",
        "placeholder": "Pick Java, Bedrock, or both…",
        "max_values": 2,
        "options": [("🟩", "Java", "☕ Java"), ("🟦", "Bedrock", "📱 Bedrock")],
    },
    {
        "key": "identity",
        "title": "🪪 Identity",
        "description": "So the clan knows how to talk to you. Pick the one that fits.",
        "placeholder": "Pick one…",
        "max_values": 1,
        "options": [
            ("👦", "Boy", "Boy"),
            ("👧", "Girl", "Girl"),
            ("🏳️‍🌈", "Gay", "Gay"),
            ("💜", "Bi", "Bi"),
        ],
    },
    {
        "key": "age",
        "title": "🔞 Age group",
        "description": "Age group only — we never ask for your birthday.",
        "placeholder": "Pick one…",
        "max_values": 1,
        "options": [("🔞", "+18", "+18"), ("🧒", "-18", "-18")],
    },
]

VERIFY_EMBED = discord.Embed(
    title=f"{ZCROSS} AKATSUKI CLAN — RULES",
    description=(
        f"{ZSAFE} **We are a clan, not a lobby.** Respect the people you play with, "
        "keep the base coordinates between members, and play fair.\n\n"
        f"{ZARROW} **Fifteen rules** — one minute of reading. Press **I accept** at the "
        "bottom and the whole server unlocks instantly.\n\n"
        f"{ZWARNING} Breaking a rule costs you a rank before it costs you the clan."
    ),
    color=0xFF0000,
)
VERIFY_EMBED.add_field(
    name=f"{ZPEOPLE} 01 · Respect",
    value="No insults, no racism, no harassment — in chat, in voice and in game. Warning first, mute if it continues.",
    inline=False,
)
VERIFY_EMBED.add_field(
    name=f"{WIFI} 02 · No spam",
    value="No flooding, no caps spam, no pointless pings. Use the right channel for the right thing.",
    inline=False,
)
VERIFY_EMBED.add_field(
    name=f"{ZBOT} 03 · No advertising",
    value="No Discord invites, no other servers, no ads in DMs. Partnerships go through a ticket.",
    inline=False,
)
VERIFY_EMBED.add_field(
    name=f"{WARNING} 04 · Content",
    value="Nothing shocking, NSFW or illegal — not in text, not in images, not in voice.",
    inline=False,
)
VERIFY_EMBED.add_field(
    name=f"{LOCK} 05 · Clan secrets",
    value="What is said in the clan stays in the clan. Leaking base coords or the seed is an instant ban.",
    inline=False,
)
VERIFY_EMBED.add_field(
    name=f"{SWORD} 06 · Fair play",
    value="No cheats, no x-ray, no duping, no hacked clients. Found a bug? Report it instead of abusing it.",
    inline=False,
)
VERIFY_EMBED.add_field(
    name=f"{DENIED} 07 · No betrayal",
    value="Stealing from or griefing a clan member's base means permanent removal — no appeal.",
    inline=False,
)
VERIFY_EMBED.add_field(
    name=f"{ZSAFE} 08 · Staff has the final say",
    value="Staff decisions are final. Disagree? Open a ticket instead of arguing in public.",
    inline=False,
)
VERIFY_EMBED.add_field(
    name=f"{ZMODULE} 09 · Nickname",
    value="Your Discord nickname must match your Minecraft username so we can find you in game.",
    inline=False,
)
VERIFY_EMBED.add_field(
    name=f"{MESSAGE} 10 · Channel use",
    value="Chat in #general, Minecraft talk in #minecraft, problems in a ticket. Do not hijack other channels.",
    inline=False,
)
VERIFY_EMBED.add_field(
    name=f"{MUSIC} 11 · Voice chat",
    value="No mic spam, no screaming, no soundboards. Mute yourself when you are not talking.",
    inline=False,
)
VERIFY_EMBED.add_field(
    name=f"{HEART3} 12 · No drama",
    value="Take personal fights to DMs or a ticket. No public call-outs, no witch hunts, no screenshot wars.",
    inline=False,
)
VERIFY_EMBED.add_field(
    name=f"{CODEBASE} 13 · One account",
    value="One account per person. An alt used to dodge a sanction gets both accounts removed.",
    inline=False,
)
VERIFY_EMBED.add_field(
    name=f"{TIME} 14 · Activity",
    value="Silent for 30 days? You get pinged. 60 days and we free your slot — you can always come back.",
    inline=False,
)
VERIFY_EMBED.add_field(
    name=f"{TICKET} 15 · Tickets",
    value="One ticket per issue, no fake or troll tickets. Close your own ticket once it is solved.",
    inline=False,
)
VERIFY_EMBED.set_footer(text=f"{BRAND_NAME} Clan · warning → mute → kick → ban")

TICKET_EMBED = discord.Embed(
    title=f"{TICKET} AKATSUKI SUPPORT",
    description=(
        f"{INFO} Need help, a report, a ban appeal or a partnership? Everything goes "
        "through a ticket — no DMs to staff.\n\n"
        f"{RED_BUTTON} Press **Open a ticket** below: a private channel opens and only "
        "you and the staff can read it.\n\n"
        f"{ZARROW} One ticket per issue · close it yourself once it is solved."
    ),
    color=0xFF0000,
)
TICKET_EMBED.add_field(
    name=f"{TICKET} Ticket types",
    value=(
        f"{ZPEOPLE} **Support** — a question, a lost role, a bug\n"
        f"{SWORD} **Report** — a cheater, a scammer, a rule breaker\n"
        f"{ZBAN} **Appeal** — a mute, a kick, a ban\n"
        f"{HANDSHAKE} **Partnership** — another clan or server"
    ),
    inline=False,
)
TICKET_EMBED.add_field(
    name=f"{PIN} What to include",
    value=(
        "Your Minecraft username, what happened, when it happened, and screenshots "
        "if you have them. Coordinates only if they are yours."
    ),
    inline=False,
)
TICKET_EMBED.add_field(
    name=f"{TIME} Response time",
    value="Staff answers within **48 h**, usually much faster. Do not open a second ticket to hurry us.",
    inline=False,
)
TICKET_EMBED.add_field(
    name=f"{INFO} How it works",
    value=(
        "The bot creates a private channel for you. Talk there, add screenshots freely, "
        "then press **Close** — the transcript stays with the staff."
    ),
    inline=False,
)
TICKET_EMBED.add_field(
    name=f"{ZWARNING} Before you open",
    value="Read the rules, search the channel history, and never ping staff in DMs. Fake tickets = sanction.",
    inline=False,
)
TICKET_EMBED.add_field(
    name=f"{DENIED} What we do not handle",
    value="Free Nitro scams, bans from other servers, and account recovery — Discord support handles those, not us.",
    inline=False,
)
TICKET_EMBED.add_field(
    name=f"{HEART3} Partnerships",
    value="Active clan or server with 150+ members, no NSFW, no toxicity. Open a ticket with your invite link.",
    inline=False,
)
TICKET_EMBED.add_field(
    name=f"{ZSAFE} Reports stay private",
    value="A report never leaves the staff channel. No public call-outs, no retaliation, no drama.",
    inline=False,
)
TICKET_EMBED.add_field(
    name=f"{HANDSHAKE} Claim",
    value="A staff member claims the ticket first, so you always know who is handling it.",
    inline=False,
)
TICKET_EMBED.add_field(
    name=f"{STAR} After we close",
    value=(
        "You get a DM with the transcript and five stars to rate the support. "
        "The average is shown on the staff ticket board."
    ),
    inline=False,
)
TICKET_EMBED.set_footer(text=f"{BRAND_NAME} Clan · private support")


_db_ready = False


async def _init_db() -> None:
    global _db_ready
    if _db_ready:
        return
    os.makedirs("db", exist_ok=True)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS akatsuki_config (
                guild_id INTEGER PRIMARY KEY,
                welcome_channel_id INTEGER,
                verified_role_id INTEGER,
                verify_message_id INTEGER,
                ticket_message_id INTEGER,
                verify_channel_id INTEGER,
                ticket_channel_id INTEGER,
                banner_url TEXT
            )
            """
        )
        async with db.execute("PRAGMA table_info(akatsuki_config)") as cursor:
            columns = {row[1] for row in await cursor.fetchall()}
        for column, sql_type in (
            ("verify_message_id", "INTEGER"),
            ("ticket_message_id", "INTEGER"),
            ("verify_channel_id", "INTEGER"),
            ("ticket_channel_id", "INTEGER"),
            ("banner_url", "TEXT"),
            ("roles_channel_id", "INTEGER"),
            ("top_channel_id", "INTEGER"),
            ("top_message_id", "INTEGER"),
            ("tickets_channel_id", "INTEGER"),
            ("tickets_message_id", "INTEGER"),
            ("setup_at", "TEXT"),
        ):
            if column not in columns:
                await db.execute(
                    f"ALTER TABLE akatsuki_config ADD COLUMN {column} {sql_type}"
                )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS ticket_ratings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER,
                ticket TEXT,
                user_id INTEGER,
                stars INTEGER,
                created_at TEXT
            )
            """
        )
        await db.commit()
    _db_ready = True


async def _get_config(guild_id: int) -> dict:
    await _init_db()
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT welcome_channel_id, verified_role_id, verify_message_id, "
            "ticket_message_id, verify_channel_id, ticket_channel_id, banner_url, "
            "roles_channel_id, top_channel_id, top_message_id, tickets_channel_id, "
            "tickets_message_id, setup_at "
            "FROM akatsuki_config WHERE guild_id = ?",
            (guild_id,),
        ) as cursor:
            row = await cursor.fetchone()
    if not row:
        return {
            "welcome_channel_id": None,
            "verified_role_id": None,
            "verify_message_id": None,
            "ticket_message_id": None,
            "verify_channel_id": None,
            "ticket_channel_id": None,
            "banner_url": None,
            "roles_channel_id": None,
            "top_channel_id": None,
            "top_message_id": None,
            "tickets_channel_id": None,
            "tickets_message_id": None,
            "setup_at": None,
        }
    return {
        "welcome_channel_id": row[0],
        "verified_role_id": row[1],
        "verify_message_id": row[2],
        "ticket_message_id": row[3],
        "verify_channel_id": row[4],
        "ticket_channel_id": row[5],
        "banner_url": row[6],
        "roles_channel_id": row[7],
        "top_channel_id": row[8],
        "top_message_id": row[9],
        "tickets_channel_id": row[10],
        "tickets_message_id": row[11],
        "setup_at": row[12],
    }


async def _set_config(guild_id: int, **fields) -> None:
    await _init_db()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO akatsuki_config (guild_id) VALUES (?)", (guild_id,)
        )
        for column, value in fields.items():
            await db.execute(
                f"UPDATE akatsuki_config SET {column} = ? WHERE guild_id = ?",
                (value, guild_id),
            )
        await db.commit()


def _env_flag(name: str, default: bool) -> bool:
    raw = (os.getenv(name) or "").strip().lower()
    if not raw:
        return default
    return raw in ("1", "true", "yes", "on")


def _channel_from_env(guild: discord.Guild, key: str) -> discord.TextChannel | None:
    raw = (os.getenv(key) or "").strip().strip("<#>")
    if raw.isdigit():
        channel = guild.get_channel(int(raw))
        if isinstance(channel, discord.TextChannel):
            return channel
    return None


def _find_channel(
    guild: discord.Guild, keywords: tuple[str, ...], exclude: tuple[int, ...] = ()
) -> discord.TextChannel | None:
    me = guild.me
    for channel in guild.text_channels:
        if channel.id in exclude or me is None:
            continue
        if not channel.permissions_for(me).send_messages:
            continue
        name = channel.name.lower()
        if any(keyword in name for keyword in keywords):
            return channel
    return None


def _normalise(name: str) -> str:
    """`📋・LOGS`, `• logs` and `logs-messages` collapse to comparable keys."""
    return "".join(ch for ch in (name or "").lower() if ch.isalnum())


def _text_channel(
    guild: discord.Guild, name: str, stored_id: int | None = None
) -> discord.TextChannel | None:
    """Find a managed channel by saved id, then by normalised name.

    Members rename their channels (`logs • messages`, `• top`, …), so the
    lookup ignores emoji, bullets, spaces and dashes. When old duplicates
exist, the oldest match wins: it is the channel the member renamed first,
    and reusing it stops the setup from adding another copy.
    """
    if stored_id:
        try:
            channel = guild.get_channel(int(stored_id))
        except (TypeError, ValueError):
            channel = None
        if isinstance(channel, discord.TextChannel):
            return channel
    wanted = _normalise(name)
    if not wanted:
        return None
    matches = [
        channel
        for channel in guild.text_channels
        if _normalise(channel.name) == wanted
    ]
    if not matches:
        return None
    return min(matches, key=lambda channel: channel.created_at)


def _category(guild: discord.Guild, *names: str) -> discord.CategoryChannel | None:
    """Find a category by normalised name, so renamed emoji categories match."""
    wanted = {_normalise(name) for name in names if name}
    for category in guild.categories:
        if _normalise(category.name) in wanted:
            return category
    return None


def _ticket_panel_channel(
    guild: discord.Guild, exclude: tuple[int, ...] = ()
) -> discord.TextChannel | None:
    """Where the ticket panel goes: #open-a-ticket, never a log/board channel."""
    me = guild.me
    fallback = None
    for channel in guild.text_channels:
        if channel.id in exclude or me is None:
            continue
        if not channel.permissions_for(me).send_messages:
            continue
        name = channel.name.lower()
        if "ticket" not in name and "support" not in name:
            continue
        if any(hint in name for hint in ("log", "board", "transcript")):
            continue
        if any(hint in name for hint in ("open", "create", "new", "support", "help")):
            return channel
        fallback = fallback or channel
    return fallback


def _first_writable(guild: discord.Guild) -> discord.TextChannel | None:
    me = guild.me
    for channel in guild.text_channels:
        if me is not None and channel.permissions_for(me).send_messages:
            return channel
    return None


RULES_HINTS = ("rules", "regle", "règle", "reglement", "règlement", "verify", "accept")
WELCOME_HINTS = ("welcome", "bienvenue", "👋")


def _panel_channel(guild: discord.Guild) -> discord.TextChannel | None:
    """Where the I accept panel goes: the rules channel first, never #welcome."""
    return (
        _channel_from_env(guild, "AKATSUKI_PANEL_CHANNEL_ID")
        or _find_channel(guild, RULES_HINTS)
        or guild.system_channel
        or _first_writable(guild)
    )


def _welcome_channel(guild: discord.Guild) -> discord.TextChannel | None:
    return (
        _channel_from_env(guild, "AKATSUKI_WELCOME_CHANNEL_ID")
        or _find_channel(guild, WELCOME_HINTS)
        or guild.system_channel
    )


DEFAULT_BANNER_URL = (
    "https://i.postimg.cc/HLBFtsm7/"
    "Le5Ad83l-E2Im-TMp-Qy-UP7Sv-1796222206743-na1fn-L2hvb-WUvd-WJ1bn-R1L2Fr-"
    "YXRzd-Wtp-LWNs-YW4t-Ym-Fubm-V.webp"
)


def _banner_url(config: dict | None, guild: discord.Guild | None = None) -> str | None:
    """Welcome image: `>akatsuki banner`, the env var, the clan banner, guild banner."""
    if config and config.get("banner_url") == "-":
        return None  # explicit `>akatsuki banner clear`
    if config and config.get("banner_url"):
        return config["banner_url"]
    from_env = (os.getenv("AKATSUKI_BANNER_URL") or "").strip()
    if from_env:
        return from_env
    if DEFAULT_BANNER_URL:
        return DEFAULT_BANNER_URL
    if guild is not None and guild.banner:
        return guild.banner.url
    return None


def _banner_custom(config: dict | None) -> str | None:
    """A banner the admin set by hand; the bundled PNG is safer otherwise."""
    value = ((config or {}).get("banner_url") or "").strip()
    if value == "-":
        return None
    if not value:
        value = (os.getenv("AKATSUKI_BANNER_URL") or "").strip()
    if value.startswith("https://cdn.discordapp.com/attachments/") and value.split(
        "?"
    )[0].endswith("/akatsuki_banner.png"):
        return None  # old upload — use the file that ships with the bot
    return value or None


def _staff_roles(guild: discord.Guild) -> list[discord.Role]:
    roles = []
    for name in STAFF_ROLE_NAMES:
        role = discord.utils.get(guild.roles, name=name)
        if role and role not in roles:
            roles.append(role)
    return roles


async def _resolve_verified_role(
    guild: discord.Guild, configured_id: int | None = None
) -> discord.Role | None:
    if configured_id:
        role = guild.get_role(configured_id)
        if role:
            return role
    for name in ("✅ Verified", "Verified"):
        role = discord.utils.get(guild.roles, name=name)
        if role:
            return role
    return None


def _has_staff_power(member: discord.Member) -> bool:
    if member.id == member.guild.owner_id:
        return True
    if member.guild_permissions.administrator or member.guild_permissions.manage_channels:
        return True
    return bool(set(_staff_roles(member.guild)) & set(member.roles))


TICKET_MARKER = "akatsuki-ticket:"


def _ticket_topic(creator_id: int, number: int, claimed_by: int = 0) -> str:
    return f"{TICKET_MARKER}{creator_id}:{claimed_by}:{number}"


def _parse_ticket_topic(topic: str | None) -> dict | None:
    if not topic or not topic.startswith(TICKET_MARKER):
        return None
    parts = topic[len(TICKET_MARKER):].split(":")
    try:
        creator = int(parts[0])
    except (ValueError, IndexError):
        return None
    claimed = number = 0
    if len(parts) > 1:
        try:
            claimed = int(parts[1])
        except ValueError:
            claimed = 0
    if len(parts) > 2:
        try:
            number = int(parts[2])
        except ValueError:
            number = 0
    return {"creator": creator, "claimed": claimed, "number": number}


async def _ticket_transcript(channel: discord.TextChannel) -> str:
    """Plain-text transcript of a ticket channel."""
    lines = [f"Transcript — #{channel.name} — {channel.guild.name}", ""]
    async for message in channel.history(limit=None, oldest_first=True):
        lines.append(
            f"[{message.created_at:%Y-%m-%d %H:%M}] "
            f"{message.author} ({message.author.id}): {message.clean_content}"
        )
        for attachment in message.attachments:
            lines.append(f"    [file] {attachment.url}")
        for embed in message.embeds:
            if embed.title or embed.description:
                lines.append(
                    f"    [embed] {embed.title or ''} — {embed.description or ''}"
                )
        if not message.content and not message.attachments and not message.embeds:
            lines.append(f"[{message.created_at:%Y-%m-%d %H:%M}] {message.author}: (system message)")
    return "\n".join(lines)


def _level_for(xp: int) -> int:
    return int(math.sqrt(max(0, xp) / 100))


class VerifyView(discord.ui.View):
    """Persistent "I accept" panel."""

    def __init__(self, bot: commands.Bot):
        super().__init__(timeout=None)
        self.bot = bot

    @discord.ui.button(
        label="I accept",
        emoji=discord.PartialEmoji.from_str(TICK),
        style=discord.ButtonStyle.danger,
        custom_id="akatsuki_verify_accept",
    )
    async def accept(self, interaction: discord.Interaction, button: discord.ui.Button):
        guild = interaction.guild
        if guild is None:
            return await interaction.response.send_message(
                "This only works inside the server.", ephemeral=True
            )

        config = await _get_config(guild.id)
        role = await _resolve_verified_role(guild, config["verified_role_id"])
        if role is None:
            return await interaction.response.send_message(
                f"{CROSS} The **✅ Verified** role no longer exists — an admin must run "
                "`>akatsuki setup` again.",
                ephemeral=True,
            )

        if role >= guild.me.top_role:
            return await interaction.response.send_message(
                f"{CROSS} I can't give **{role.name}** because it is above my own role. "
                "Move my role higher, then try again.",
                ephemeral=True,
            )

        member = interaction.user
        if role in member.roles:
            return await interaction.response.send_message(
                f"{TICK} You are already verified — welcome back to the Akatsuki.",
                ephemeral=True,
            )

        try:
            await member.add_roles(role, reason="Akatsuki — accepted the rules")
        except discord.Forbidden:
            return await interaction.response.send_message(
                f"{CROSS} I'm missing the **Manage Roles** permission.", ephemeral=True
            )

        await interaction.response.send_message(
            f"{TICK} Welcome to the **Akatsuki**, {member.mention}! The server is unlocked.",
            ephemeral=True,
        )


class TicketPanelView(discord.ui.View):
    """Persistent panel that opens a private support channel."""

    def __init__(self, bot: commands.Bot):
        super().__init__(timeout=None)
        self.bot = bot

    @discord.ui.button(
        label="Open a ticket",
        emoji=discord.PartialEmoji.from_str(TICKET),
        style=discord.ButtonStyle.danger,
        custom_id="akatsuki_ticket_open",
    )
    async def open_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        guild = interaction.guild
        if guild is None:
            return await interaction.response.send_message(
                "This only works inside the server.", ephemeral=True
            )

        # one open ticket per member
        for existing_channel in guild.text_channels:
            existing_info = _parse_ticket_topic(existing_channel.topic)
            if existing_info and existing_info["creator"] == interaction.user.id:
                return await interaction.response.send_message(
                    f"{CROSS} You already have a ticket open: {existing_channel.mention}",
                    ephemeral=True,
                )

        await interaction.response.defer(ephemeral=True, thinking=True)

        numbers = [
            info["number"]
            for info in (
                _parse_ticket_topic(channel.topic) for channel in guild.text_channels
            )
            if info
        ]
        number = 1 + max(numbers or [0])

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                attach_files=True,
                read_message_history=True,
                add_reactions=True,
            ),
            guild.me: discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                manage_channels=True,
                manage_messages=True,
                attach_files=True,
                embed_links=True,
            ),
        }
        for role in _staff_roles(guild):
            overwrites[role] = discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                read_message_history=True,
                manage_messages=True,
            )

        category = interaction.channel.category if isinstance(
            interaction.channel, discord.TextChannel
        ) else None
        safe_name = "".join(c for c in interaction.user.name.lower() if c.isalnum() or c == "-")
        try:
            channel = await guild.create_text_channel(
                name=f"ticket-{number:04d}-{safe_name or interaction.user.id}",
                category=category,
                overwrites=overwrites,
                topic=_ticket_topic(interaction.user.id, number),
                reason=f"Akatsuki ticket #{number:04d} opened by {interaction.user}",
            )
        except discord.Forbidden:
            return await interaction.followup.send(
                f"{CROSS} I need **Manage Channels** to open a ticket.", ephemeral=True
            )

        pings = " ".join(role.mention for role in _staff_roles(guild))
        embed = discord.Embed(
            title=f"🎫 Akatsuki Support · #{number:04d}",
            description=(
                f"Welcome {interaction.user.mention}.\n\n"
                "Describe your problem with as much detail as you can "
                "(screenshots and usernames help).\n\n"
                "A member of the staff will **claim** this ticket, then answer here. "
                "Press **Close** when you are done — you will get the transcript and "
                "a rating by DM."
            ),
            color=0xFF0000,
        )
        embed.add_field(name="Opened by", value=interaction.user.mention, inline=True)
        embed.add_field(name="Status", value="🕓 unclaimed", inline=True)
        embed.set_footer(text=f"{BRAND_NAME} Clan · private ticket · transcript kept")
        await channel.send(
            content=pings or None, embed=embed, view=TicketActionsView(self.bot)
        )
        await interaction.followup.send(
            f"{TICK} Your ticket is ready: {channel.mention}", ephemeral=True
        )
        cog = self.bot.get_cog("Akatsuki")
        if cog is not None:
            asyncio.create_task(cog._refresh_ticket_board(guild))


class TicketActionsView(discord.ui.View):
    """Claim / transcript / close — persistent across restarts."""

    def __init__(self, bot: commands.Bot):
        super().__init__(timeout=None)
        self.bot = bot

    @staticmethod
    def _info(interaction: discord.Interaction) -> dict | None:
        channel = interaction.channel
        if not isinstance(channel, discord.TextChannel):
            return None
        return _parse_ticket_topic(channel.topic)

    @discord.ui.button(
        label="Claim",
        emoji="🙋",
        style=discord.ButtonStyle.danger,
        custom_id="akatsuki_ticket_claim",
    )
    async def claim(self, interaction: discord.Interaction, button: discord.ui.Button):
        info = self._info(interaction)
        if info is None:
            return await interaction.response.send_message(
                f"{CROSS} This is not a ticket channel.", ephemeral=True
            )
        if not _has_staff_power(interaction.user):
            return await interaction.response.send_message(
                f"{CROSS} Only staff can claim a ticket.", ephemeral=True
            )
        if info["claimed"]:
            return await interaction.response.send_message(
                f"{CROSS} This ticket is already claimed by <@{info['claimed']}>.",
                ephemeral=True,
            )
        try:
            await interaction.channel.edit(
                topic=_ticket_topic(
                    info["creator"], info["number"], interaction.user.id
                )
            )
        except (discord.Forbidden, discord.HTTPException):
            return await interaction.response.send_message(
                f"{CROSS} I can't edit this channel.", ephemeral=True
            )
        await interaction.response.send_message(
            f"🙋 {interaction.user.mention} claimed this ticket."
        )
        cog = self.bot.get_cog("Akatsuki")
        if cog is not None:
            log = await cog._ticket_log_channel(interaction.guild)
            if log is not None:
                embed = discord.Embed(
                    title="🙋 Ticket claimed",
                    description=(
                        f"{interaction.channel.mention} · <@{info['creator']}> "
                        f"→ claimed by {interaction.user.mention}"
                    ),
                    color=0xFF0000,
                )
                try:
                    await log.send(embed=embed)
                except (discord.Forbidden, discord.HTTPException):
                    pass
            await cog._refresh_ticket_board(interaction.guild)

    @discord.ui.button(
        label="Transcript",
        emoji="📄",
        style=discord.ButtonStyle.danger,
        custom_id="akatsuki_ticket_transcript",
    )
    async def transcript(self, interaction: discord.Interaction, button: discord.ui.Button):
        info = self._info(interaction)
        allowed = info is not None and (
            interaction.user.id == info["creator"]
            or _has_staff_power(interaction.user)
        )
        if not allowed:
            return await interaction.response.send_message(
                f"{CROSS} Only the author or staff can pull the transcript.",
                ephemeral=True,
            )
        await interaction.response.defer(ephemeral=True, thinking=True)
        text = await _ticket_transcript(interaction.channel)
        file = discord.File(
            io.BytesIO(text.encode()),
            filename=f"transcript-{interaction.channel.name}.txt",
        )
        await interaction.followup.send(
            f"📄 Transcript of {interaction.channel.mention}:",
            file=file,
            ephemeral=True,
        )

    @discord.ui.button(
        label="Close",
        emoji="🔒",
        style=discord.ButtonStyle.danger,
        custom_id="akatsuki_ticket_close",
    )
    async def close(self, interaction: discord.Interaction, button: discord.ui.Button):
        info = self._info(interaction)
        if info is None:
            return await interaction.response.send_message(
                f"{CROSS} This is not a ticket channel.", ephemeral=True
            )
        if interaction.user.id != info["creator"] and not _has_staff_power(
            interaction.user
        ):
            return await interaction.response.send_message(
                f"{CROSS} Only the author or staff can close it.", ephemeral=True
            )

        await interaction.response.send_message(
            "🔒 Closing in 5 seconds — the transcript and a rating request are on the way."
        )
        channel = interaction.channel
        guild = interaction.guild
        cog = self.bot.get_cog("Akatsuki")
        text = await _ticket_transcript(channel)
        filename = f"transcript-{channel.name}.txt"

        if cog is not None:
            log = await cog._ticket_log_channel(guild)
            if log is not None:
                embed = discord.Embed(
                    title=f"🔒 Ticket #{info['number']:04d} closed",
                    description=(
                        f"Owner: <@{info['creator']}>\n"
                        f"Closed by: {interaction.user.mention}\n"
                        f"Claimed by: "
                        + (f"<@{info['claimed']}>" if info["claimed"] else "*unclaimed*")
                    ),
                    color=0xFF0000,
                )
                try:
                    await log.send(
                        embed=embed,
                        file=discord.File(
                            io.BytesIO(text.encode()), filename=filename
                        ),
                    )
                except (discord.Forbidden, discord.HTTPException):
                    pass

        creator = guild.get_member(info["creator"])
        if creator is None:
            try:
                creator = await self.bot.fetch_user(info["creator"])
            except (discord.NotFound, discord.HTTPException):
                creator = None
        if creator is not None:
            dm = discord.Embed(
                title=f"🔒 Ticket #{info['number']:04d} closed",
                description=(
                    f"Thanks for reaching out to **{guild.name}**.\n\n"
                    "Your transcript is attached below.\n\n"
                    "**How was the support?** Tap a star — it takes one second and "
                    "helps the staff a lot."
                ),
                color=0xFF0000,
            )
            dm.set_footer(text=f"{BRAND_NAME} Clan · support rating")
            try:
                await creator.send(
                    embed=dm,
                    file=discord.File(io.BytesIO(text.encode()), filename=filename),
                    view=RatingView(guild.id, str(info["number"])),
                )
            except (discord.Forbidden, discord.HTTPException):
                pass  # closed DMs — nothing we can do

        await asyncio.sleep(5)
        try:
            await channel.delete(
                reason=f"Akatsuki ticket closed by {interaction.user}"
            )
        except (discord.Forbidden, discord.NotFound):
            pass
        if cog is not None:
            await cog._refresh_ticket_board(guild)


class SelfRoleView(discord.ui.View):
    """One select per role group; roles are added and removed in place."""

    def __init__(self, cog: "Akatsuki", group: dict):
        super().__init__(timeout=None)
        self.cog = cog
        self.group = group
        select = discord.ui.Select(
            placeholder=group["placeholder"],
            min_values=0,
            max_values=group["max_values"],
            options=[
                discord.SelectOption(label=label, value=role_name, emoji=emoji)
                for emoji, label, role_name in group["options"]
            ],
            custom_id=f"akatsuki_selfrole:{group['key']}",
        )
        select.callback = self._selected
        self.add_item(select)

    async def _selected(self, interaction: discord.Interaction):
        await self.cog._apply_self_roles(
            interaction, self.group["key"], list(interaction.data.get("values") or [])
        )


class RatingView(discord.ui.View):
    """Five red stars sent by DM after a ticket is closed."""

    def __init__(self, guild_id: int, ticket: str):
        super().__init__(timeout=None)
        for stars in range(1, 6):
            self.add_item(
                discord.ui.Button(
                    label=f"{stars} ★",
                    style=discord.ButtonStyle.danger,
                    custom_id=f"akatsuki_rate:{guild_id}:{ticket}:{stars}",
                )
            )


class Akatsuki(commands.Cog):
    """Builds and maintains the Akatsuki Clan structure."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._autosetup_ran = False

    async def cog_load(self):
        print("[akatsuki] cog loaded")
        await _init_db()
        # Persistent views must be registered once per process, otherwise the
        # buttons die after a restart.
        self.bot.add_view(VerifyView(self.bot))
        self.bot.add_view(TicketPanelView(self.bot))
        self.bot.add_view(TicketActionsView(self.bot))
        for group in SELF_ROLE_GROUPS:
            self.bot.add_view(SelfRoleView(self, group))
        self.top_board.start()
        self.ticket_board.start()

    def cog_unload(self):
        self.top_board.cancel()
        self.ticket_board.cancel()

    # ── background boards ─────────────────────────────────────────────────

    @tasks.loop(minutes=10)
    async def top_board(self):
        for guild in list(self.bot.guilds):
            try:
                await self._refresh_top(guild)
            except Exception:
                pass

    @top_board.before_loop
    async def _before_top_board(self):
        await self.bot.wait_until_ready()

    @tasks.loop(minutes=5)
    async def ticket_board(self):
        for guild in list(self.bot.guilds):
            try:
                await self._refresh_ticket_board(guild)
            except Exception:
                pass

    @ticket_board.before_loop
    async def _before_ticket_board(self):
        await self.bot.wait_until_ready()

    # ── ratings ───────────────────────────────────────────────────────────

    async def _store_rating(
        self, guild_id: int, ticket: str, user_id: int, stars: int
    ) -> None:
        await _init_db()
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "INSERT INTO ticket_ratings (guild_id, ticket, user_id, stars, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    guild_id,
                    ticket,
                    user_id,
                    stars,
                    datetime.now(timezone.utc).isoformat(),
                ),
            )
            await db.commit()

        guild = self.bot.get_guild(guild_id)
        if guild is None:
            return
        log = await self._ticket_log_channel(guild)
        if log is not None:
            embed = discord.Embed(
                title=f"{STAR} New rating — {stars}/5",
                description=f"Ticket **#{ticket}** · rated by <@{user_id}>",
                color=0xFF0000,
            )
            try:
                await log.send(embed=embed)
            except (discord.Forbidden, discord.HTTPException):
                pass
        await self._refresh_ticket_board(guild)

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction):
        if interaction.type is not discord.InteractionType.component:
            return
        custom_id = (interaction.data or {}).get("custom_id", "")
        if not custom_id.startswith("akatsuki_rate:"):
            return
        try:
            _, raw_guild, ticket, raw_stars = custom_id.split(":")
            guild_id, stars = int(raw_guild), int(raw_stars)
        except ValueError:
            return
        await self._store_rating(guild_id, ticket, interaction.user.id, stars)
        try:
            await interaction.response.send_message(
                f"{STAR} Thanks — **{stars}/5** recorded. It helps the staff a lot.",
                ephemeral=True,
            )
        except discord.HTTPException:
            pass
        try:
            await interaction.message.edit(view=None)
        except (discord.Forbidden, discord.HTTPException):
            pass

    # ── helpers ───────────────────────────────────────────────────────────

    async def _ensure_role(
        self, guild: discord.Guild, name: str, colour: int | None
    ) -> tuple[discord.Role, bool]:
        role = discord.utils.get(guild.roles, name=name)
        if role:
            return role, False
        role = await guild.create_role(
            name=name,
            colour=discord.Colour(colour) if colour is not None else discord.Colour.default(),
            reason=f"{BRAND_NAME} setup",
        )
        return role, True

    async def _map_rank_roles(self, guild: discord.Guild, ranks: dict[int, discord.Role]) -> None:
        if not os.path.exists(LEVELING_DB):
            return
        async with aiosqlite.connect(LEVELING_DB) as db:
            try:
                await db.execute(
                    """
                    CREATE TABLE IF NOT EXISTS level_roles (
                        guild_id INTEGER,
                        level INTEGER,
                        role_id INTEGER,
                        PRIMARY KEY (guild_id, level)
                    )
                    """
                )
                for level, role in ranks.items():
                    await db.execute(
                        "INSERT OR REPLACE INTO level_roles (guild_id, level, role_id) VALUES (?, ?, ?)",
                        (guild.id, level, role.id),
                    )
                # The leveling cog owns leveling_settings: only touch the flag,
                # never create the table with a partial schema.
                cursor = await db.execute(
                    "UPDATE leveling_settings SET enabled = 1 WHERE guild_id = ?",
                    (guild.id,),
                )
                if cursor.rowcount == 0:
                    await db.execute(
                        "INSERT INTO leveling_settings (guild_id, enabled) VALUES (?, 1)",
                        (guild.id,),
                    )
                await db.commit()
            except aiosqlite.Error:
                await db.rollback()

    async def _setup_j2c(self, guild: discord.Guild) -> str:
        """Create the Join to Create voice channel and its control panel."""
        cog = self.bot.get_cog("JoinToCreate")
        if cog is None:
            return "the J2C cog is not loaded"
        # The J2C cog loads its saved setup in its own on_ready, which can run
        # after this listener. Read the database first: otherwise a redeploy
        # builds a second category/voice/panel next to the existing one.
        try:
            await cog.init_db()
            await cog.load_data()
        except Exception as exc:
            print(f"[akatsuki] J2C data reload failed: {exc}")

        data = getattr(cog, "setup_data", {}).get(guild.id)
        if data:
            panel = guild.get_channel(data.get("control_channel_id") or 0)
            if isinstance(panel, discord.TextChannel):
                message_id = data.get("control_message_id")
                if message_id:
                    try:
                        message = await panel.fetch_message(message_id)
                        view = ControlPanelView(cog, guild)
                        await message.edit(view=view)
                        self.bot.add_view(view, message_id=message.id)
                        return "panel refreshed — all buttons red"
                    except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                        pass
                # The saved panel message is gone: repost it in the same channel.
                view = ControlPanelView(cog, guild)
                message = await panel.send(view=view)
                self.bot.add_view(view, message_id=message.id)
                data = {**data, "control_message_id": message.id}
                cog.setup_data[guild.id] = data
                await cog.save_guild_setup(guild.id, data)
                return "panel reposted in the existing channel"
            # Stale row: the saved panel channel was deleted. Rebuild below.
            print("[akatsuki] J2C setup points to a deleted channel — rebuilding")

        category = _category(guild, "🔊 VOICE", "VOICE", "J2C")
        if category is None:
            category = await guild.create_category("🔊 VOICE", reason=f"{BRAND_NAME} setup")
        if guild.me is not None:
            try:
                await category.set_permissions(guild.me, view_channel=True)
            except (discord.Forbidden, discord.HTTPException):
                pass

        # Adopt the channel /j2csetup made (it uses other names) instead of
        # adding a second "Join to Create" on every boot.
        join_channel = discord.utils.find(
            lambda channel: "join to create" in channel.name.lower(),
            guild.voice_channels,
        )
        if join_channel is None:
            join_channel = await guild.create_voice_channel(
                "➕ Join to Create", category=category, reason=f"{BRAND_NAME} setup"
            )
            if guild.me is not None:
                try:
                    await join_channel.set_permissions(
                        guild.me, view_channel=True, connect=True
                    )
                except (discord.Forbidden, discord.HTTPException):
                    pass

        panel = _text_channel(guild, "ctrl-panel") or _text_channel(
            guild, "voice-panel"
        )
        if panel is None:
            panel = await guild.create_text_channel(
                "voice-panel", category=category, reason=f"{BRAND_NAME} setup"
            )
            if guild.me is not None:
                try:
                    await panel.set_permissions(
                        guild.me, view_channel=True, send_messages=True
                    )
                except (discord.Forbidden, discord.HTTPException):
                    pass

        view = ControlPanelView(cog, guild)
        message = await panel.send(view=view)
        self.bot.add_view(view, message_id=message.id)

        data = {
            "join_channel_id": join_channel.id,
            "control_channel_id": panel.id,
            "control_message_id": message.id,
            "category_id": category.id,
        }
        cog.setup_data[guild.id] = data
        await cog.save_guild_setup(guild.id, data)
        return f"{join_channel.mention} · panel in {panel.mention}"

    async def _ensure_banner(self, guild: discord.Guild) -> str | None:
        """The banner ships inside the deploy, so it can never 404."""
        if not os.path.exists(BANNER_FILE):
            return "`assets/akatsuki_banner.png` is missing from this deploy"
        size = os.path.getsize(BANNER_FILE) // 1024
        return (
            "`akatsuki_banner.png` is attached to every welcome card "
            f"({size} KB) — no CDN link that can break"
        )

    async def _post_panel(
        self,
        guild: discord.Guild,
        channel: discord.TextChannel,
        embed: discord.Embed,
        view: discord.ui.View,
        message_field: str,
        channel_field: str,
        force: bool = False,
    ) -> tuple[str, str | None]:
        """Post a panel, replacing it when it was deleted, moved or redesigned."""
        config = await _get_config(guild.id)
        current_id = config.get(message_field)
        old = None

        # a panel left behind in another channel (e.g. #welcome) is cleaned up
        old_channel_id = config.get(channel_field)
        if current_id and old_channel_id and old_channel_id != channel.id:
            stale_channel = guild.get_channel(old_channel_id)
            if stale_channel is not None:
                try:
                    stale = await stale_channel.fetch_message(current_id)
                    await stale.delete()
                except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                    pass

        if current_id and not force:
            try:
                old = await channel.fetch_message(current_id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                old = None
            if old is not None and old.embeds:
                if old.embeds[0].to_dict() == embed.to_dict():
                    return "already posted", old.jump_url
            if old is not None:
                try:
                    await old.delete()
                except (discord.Forbidden, discord.HTTPException):
                    pass

        message = await channel.send(embed=embed, view=view)
        await _set_config(
            guild.id, **{message_field: message.id, channel_field: channel.id}
        )
        return "posted", message.jump_url

    # ── self roles ────────────────────────────────────────────────────────

    async def _setup_roles(self, guild: discord.Guild) -> str:
        """#roles with one panel per group, locked behind ✅ Verified."""
        settings = await _get_config(guild.id)
        for group in SELF_ROLE_GROUPS:
            for _, _, role_name in group["options"]:
                await self._ensure_role(guild, role_name, None)

        category = _category(guild, "🎭・ROLES", "ROLES")
        if category is None:
            category = await guild.create_category(
                "🎭・ROLES", reason=f"{BRAND_NAME} setup"
            )
        if guild.me is not None:
            try:
                await category.set_permissions(guild.me, view_channel=True)
            except (discord.Forbidden, discord.HTTPException):
                pass
        channel = _text_channel(guild, "roles", settings["roles_channel_id"])
        if channel is None:
            channel = await guild.create_text_channel(
                "roles",
                category=category,
                topic="Self roles — pick what fits you, it saves instantly",
                reason=f"{BRAND_NAME} setup",
            )

        verified = await _resolve_verified_role(guild)
        await channel.set_permissions(
            guild.default_role, view_channel=False, send_messages=False
        )
        if verified is not None:
            await channel.set_permissions(
                verified, view_channel=True, send_messages=False
            )
        me = guild.me
        if me is not None:
            await channel.set_permissions(
                me,
                view_channel=True,
                send_messages=True,
                read_message_history=True,
                manage_messages=True,
            )

        # keep the existing panels: edit them in place, post the missing ones
        existing: dict[str, discord.Message] = {}
        if me is not None:
            async for message in channel.history(limit=50):
                if message.author.id != me.id:
                    continue
                for embed in message.embeds:
                    footer = embed.footer.text or ""
                    if not footer.startswith("self-roles"):
                        continue
                    key = footer.split(":", 1)[1].split(" ", 1)[0] if ":" in footer else ""
                    if key in {group["key"] for group in SELF_ROLE_GROUPS}:
                        existing[key] = message
                    else:
                        try:
                            await message.delete()
                        except (discord.Forbidden, discord.HTTPException):
                            pass
                    break

        for group in SELF_ROLE_GROUPS:
            embed = discord.Embed(
                title=group["title"],
                description=group["description"],
                color=0xFF0000,
            )
            embed.set_footer(
                text=f"self-roles:{group['key']} · pick or un-pick, it saves instantly"
            )
            view = SelfRoleView(self, group)
            message = existing.get(group["key"])
            if message is not None:
                try:
                    await message.edit(embed=embed, view=view)
                    continue
                except (discord.Forbidden, discord.HTTPException):
                    pass
            await channel.send(embed=embed, view=view)

        await _set_config(guild.id, roles_channel_id=channel.id)
        return f"{len(SELF_ROLE_GROUPS)} panels in {channel.mention} — hidden until ✅ Verified"

    async def _apply_self_roles(
        self, interaction: discord.Interaction, key: str, values: list[str]
    ) -> None:
        guild = interaction.guild
        group = next((g for g in SELF_ROLE_GROUPS if g["key"] == key), None)
        if guild is None or group is None:
            return

        await interaction.response.defer(ephemeral=True)
        member = interaction.user
        added, removed, failed = [], [], []
        for _, label, role_name in group["options"]:
            role = discord.utils.get(guild.roles, name=role_name)
            if role is None:
                failed.append(f"{label} (role missing)")
                continue
            if guild.me is not None and role >= guild.me.top_role:
                failed.append(f"{label} (above my role)")
                continue
            try:
                if role_name in values:
                    if role not in member.roles:
                        await member.add_roles(role, reason="Akatsuki self-role")
                        added.append(label)
                elif role in member.roles:
                    await member.remove_roles(role, reason="Akatsuki self-role")
                    removed.append(label)
            except (discord.Forbidden, discord.HTTPException):
                failed.append(label)

        lines = []
        if added:
            lines.append(f"{TICK} Added: **{', '.join(added)}**")
        if removed:
            lines.append(f"{CROSS} Removed: **{', '.join(removed)}**")
        if failed:
            lines.append(f"{WARNING} Could not change: {', '.join(failed)}")
        await interaction.followup.send(
            "\n".join(lines) or "No change — pick an option first.", ephemeral=True
        )

    # ── leaderboard ───────────────────────────────────────────────────────

    async def _top_embed(self, guild: discord.Guild) -> discord.Embed:
        rows: list[tuple[int, int, int]] = []
        if os.path.exists(LEVELING_DB):
            async with aiosqlite.connect(LEVELING_DB) as db:
                async with db.execute(
                    "SELECT user_id, xp, messages FROM user_xp "
                    "WHERE guild_id = ? ORDER BY xp DESC LIMIT 10",
                    (guild.id,),
                ) as cursor:
                    rows = await cursor.fetchall()

        embed = discord.Embed(title=f"{STAR} Akatsuki leaderboard", color=0xFF0000)
        if not rows:
            embed.description = "No XP yet — chat to get on the board."
            embed.set_footer(text="Updates automatically · chat to climb")
            return embed

        top = rows[0]
        top_member = guild.get_member(top[0])
        top_name = top_member.mention if top_member else f"<@{top[0]}>"
        embed.description = (
            f"{LEVEL_UP} **#1 of the clan** — {top_name}\n"
            f"Level **{_level_for(top[1])}** · **{top[1]:,}** XP · {top[2]:,} messages"
        )
        if top_member is not None:
            embed.set_thumbnail(url=top_member.display_avatar.url)

        medals = {1: "🥇", 2: "🥈", 3: "🥉"}
        lines = []
        for index, (user_id, xp, _messages) in enumerate(rows[:10], 1):
            member = guild.get_member(user_id)
            name = member.mention if member else f"<@{user_id}>"
            badge = medals.get(index, f"`#{index}`")
            lines.append(f"{badge} {name} — level **{_level_for(xp)}** · **{xp:,}** XP")
        embed.add_field(name="Top 10", value="\n".join(lines), inline=False)
        embed.set_footer(text="Updates automatically · chat to climb")
        return embed

    async def _refresh_top(self, guild: discord.Guild) -> None:
        config = await _get_config(guild.id)
        if not config["top_channel_id"] or not config["top_message_id"]:
            return
        channel = guild.get_channel(config["top_channel_id"])
        if not isinstance(channel, discord.TextChannel):
            return
        try:
            message = await channel.fetch_message(config["top_message_id"])
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            return
        try:
            await message.edit(embed=await self._top_embed(guild))
        except (discord.Forbidden, discord.HTTPException):
            pass

    async def _setup_top_channel(self, guild: discord.Guild) -> str:
        config = await _get_config(guild.id)
        anchor = _panel_channel(guild)
        category = anchor.category if anchor is not None else None
        channel = _text_channel(guild, "top", config["top_channel_id"])
        if channel is None:
            overwrites = {
                guild.default_role: discord.PermissionOverwrite(view_channel=False),
                guild.me: discord.PermissionOverwrite(
                    view_channel=True, send_messages=True, read_message_history=True
                ),
            }
            verified = await _resolve_verified_role(guild)
            if verified is not None:
                overwrites[verified] = discord.PermissionOverwrite(
                    view_channel=True, send_messages=False
                )
            channel = await guild.create_text_channel(
                "top",
                category=category,
                overwrites=overwrites,
                topic="Akatsuki leaderboard — top members by XP, updated automatically",
                reason=f"{BRAND_NAME} setup",
            )

        embed = await self._top_embed(guild)
        message = None
        if config["top_message_id"] and config["top_channel_id"] == channel.id:
            try:
                message = await channel.fetch_message(config["top_message_id"])
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                message = None
        if message is not None:
            await message.edit(embed=embed)
        else:
            message = await channel.send(embed=embed)
        await _set_config(
            guild.id, top_channel_id=channel.id, top_message_id=message.id
        )
        return f"live in {channel.mention} — refreshes every 10 min"

    # ── live ticket board ─────────────────────────────────────────────────

    async def _ticket_log_channel(
        self, guild: discord.Guild
    ) -> discord.TextChannel | None:
        channel = _text_channel(guild, "ticket-logs")
        if channel is not None:
            return channel
        category = _category(guild, "🔒 STAFF", "STAFF")
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            guild.me: discord.PermissionOverwrite(
                view_channel=True, send_messages=True, attach_files=True
            ),
        }
        for role in _staff_roles(guild):
            overwrites[role] = discord.PermissionOverwrite(
                view_channel=True, send_messages=True, read_message_history=True
            )
        try:
            return await guild.create_text_channel(
                "ticket-logs",
                category=category,
                overwrites=overwrites,
                topic="Ticket transcripts, claims and ratings — staff only",
                reason=f"{BRAND_NAME} setup",
            )
        except (discord.Forbidden, discord.HTTPException):
            return None

    async def _rating_stats(self, guild_id: int) -> tuple[float, int]:
        await _init_db()
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "SELECT AVG(stars), COUNT(*) FROM ticket_ratings WHERE guild_id = ?",
                (guild_id,),
            ) as cursor:
                row = await cursor.fetchone()
        return (float(row[0]) if row and row[0] else 0.0, int(row[1]) if row else 0)

    async def _ticket_board_embed(self, guild: discord.Guild) -> discord.Embed:
        tickets = []
        for channel in guild.text_channels:
            info = _parse_ticket_topic(channel.topic)
            if info is not None:
                tickets.append((channel, info))
        tickets.sort(key=lambda item: item[0].created_at)

        embed = discord.Embed(title=f"{TICKET} Ticket board", color=0xFF0000)
        if not tickets:
            embed.description = "No open tickets right now — everything is handled."
        else:
            now = datetime.now(timezone.utc)
            lines = []
            for channel, info in tickets[:20]:
                owner = guild.get_member(info["creator"])
                owner_text = owner.mention if owner else f"<@{info['creator']}>"
                claimed = (
                    f"claimed by <@{info['claimed']}>"
                    if info["claimed"]
                    else "*unclaimed*"
                )
                created = channel.created_at
                if created.tzinfo is None:
                    created = created.replace(tzinfo=timezone.utc)
                minutes = int((now - created).total_seconds() // 60)
                age = f"{minutes} min" if minutes < 60 else f"{minutes // 60} h"
                lines.append(
                    f"**#{channel.name}** · {owner_text} · {claimed} · open **{age}**"
                )
            embed.description = (
                f"**{len(tickets)} open ticket(s)**\n\n" + "\n".join(lines)
            )

        average, total = await self._rating_stats(guild.id)
        if total:
            embed.add_field(
                name=f"{STAR} Support rating",
                value=f"**{average:.1f}/5** from **{total}** rating(s)",
                inline=False,
            )
        embed.set_footer(text="Refreshes every 5 minutes · staff only")
        return embed

    async def _refresh_ticket_board(self, guild: discord.Guild) -> None:
        config = await _get_config(guild.id)
        if not config["tickets_channel_id"] or not config["tickets_message_id"]:
            return
        channel = guild.get_channel(config["tickets_channel_id"])
        if not isinstance(channel, discord.TextChannel):
            return
        try:
            message = await channel.fetch_message(config["tickets_message_id"])
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            return
        try:
            await message.edit(embed=await self._ticket_board_embed(guild))
        except (discord.Forbidden, discord.HTTPException):
            pass

    async def _setup_tickets_channel(self, guild: discord.Guild) -> str:
        await self._ticket_log_channel(guild)
        config = await _get_config(guild.id)
        channel = _text_channel(
            guild, "ticket-board", config["tickets_channel_id"]
        )
        if channel is None:
            category = _category(guild, "🔒 STAFF", "STAFF")
            overwrites = {
                guild.default_role: discord.PermissionOverwrite(view_channel=False),
                guild.me: discord.PermissionOverwrite(
                    view_channel=True, send_messages=True
                ),
            }
            for role in _staff_roles(guild):
                overwrites[role] = discord.PermissionOverwrite(
                    view_channel=True, send_messages=True, read_message_history=True
                )
            channel = await guild.create_text_channel(
                "ticket-board",
                category=category,
                overwrites=overwrites,
                topic="Live board: every open ticket, its owner, claim and age",
                reason=f"{BRAND_NAME} setup",
            )

        message = None
        if config["tickets_message_id"] and config["tickets_channel_id"] == channel.id:
            try:
                message = await channel.fetch_message(config["tickets_message_id"])
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                message = None
        embed = await self._ticket_board_embed(guild)
        if message is not None:
            await message.edit(embed=embed)
        else:
            message = await channel.send(embed=embed)
        await _set_config(
            guild.id,
            tickets_channel_id=channel.id,
            tickets_message_id=message.id,
        )
        return f"live in {channel.mention} — owner, claim and age"

    async def _setup_logging(self, guild: discord.Guild) -> str:
        """One staff-only channel per log type, inside a dedicated category."""
        cog = self.bot.get_cog("Logging")
        if cog is None:
            return "the Logging cog is not loaded"

        existing = await cog._get_log_config(guild.id) or {}
        channels = dict(existing.get("log_channels") or {})

        category = _category(guild, "📋・LOGS", "LOGS")
        if category is None:
            category = await guild.create_category(
                "📋・LOGS", reason=f"{BRAND_NAME} setup"
            )
        if guild.me is not None:
            try:
                await category.set_permissions(guild.me, view_channel=True)
            except (discord.Forbidden, discord.HTTPException):
                pass

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            guild.me: discord.PermissionOverwrite(
                view_channel=True, send_messages=True, read_message_history=True
            ),
        }
        for role in _staff_roles(guild):
            overwrites[role] = discord.PermissionOverwrite(
                view_channel=True, send_messages=True, read_message_history=True
            )

        for key in LOG_CATEGORIES:
            name, topic = LOG_CHANNEL_NAMES.get(key, (f"logs-{key}", key))
            stored = channels.get(key)
            channel = _text_channel(
                guild, name, stored if isinstance(stored, int) else None
            )
            if channel is None:
                channel = await guild.create_text_channel(
                    name,
                    category=category,
                    overwrites=overwrites,
                    topic=topic,
                    reason=f"{BRAND_NAME} setup — {key}",
                )
            channels[key] = channel.id

        enabled = {key: True for key in LOG_CATEGORIES}
        await cog._save_log_config(guild.id, channels, enabled, [], [], [], None)
        return (
            f"**{len(LOG_CATEGORIES)} channels** in {category.mention} — "
            "messages, members, moderation, voice, roles, emojis, reactions…"
        )

    async def _apply_gate(
        self,
        guild: discord.Guild,
        verified: discord.Role | None,
        keep_visible: list[discord.abc.GuildChannel | None],
    ) -> tuple[int, int, int]:
        """Hide every channel from @everyone until the member accepts the rules.

        The rules/welcome area stays readable for everyone (no sending), every
        other category opens only for ✅ Verified and the staff roles. Staff
        categories keep their own permissions.
        """
        everyone = guild.default_role
        staff = _staff_roles(guild)
        keep_ids = {channel.id for channel in keep_visible if channel is not None}
        for channel in keep_visible:
            if channel is not None and channel.category_id:
                keep_ids.add(channel.category_id)

        targets: list[discord.abc.GuildChannel] = list(guild.categories)
        targets += [channel for channel in guild.channels if channel.category is None]

        locked = kept = failed = 0
        for target in targets:
            name = getattr(target, "name", "").lower()
            if any(hint in name for hint in ("staff", "logs")):
                continue
            try:
                if target.id in keep_ids:
                    await target.set_permissions(
                        everyone, view_channel=True, send_messages=False
                    )
                    kept += 1
                else:
                    await target.set_permissions(everyone, view_channel=False)
                    locked += 1
                if verified is not None:
                    await target.set_permissions(verified, view_channel=True)
                for role in staff:
                    await target.set_permissions(role, view_channel=True)
                if guild.me is not None:
                    # Never lock the bot out of a category: a hidden category
                    # drops out of the cache and the next setup run would
                    # create a duplicate channel next to the original.
                    await target.set_permissions(guild.me, view_channel=True)
            except (discord.Forbidden, discord.HTTPException):
                failed += 1

        return locked, kept, failed

    # ── commands ──────────────────────────────────────────────────────────

    @commands.hybrid_group(
        name="akatsuki",
        invoke_without_command=True,
        description="Akatsuki Clan setup — ranks, verification, tickets, welcome",
    )
    @commands.guild_only()
    async def akatsuki(self, ctx: commands.Context):
        if ctx.invoked_subcommand is None:
            await ctx.send_help(ctx.command)

    async def _run_setup(
        self,
        guild: discord.Guild,
        verify_channel: discord.TextChannel,
        ticket_channel: discord.TextChannel | None = None,
        welcome_channel: discord.TextChannel | None = None,
        force_panels: bool = False,
    ) -> discord.Embed:
        """Create the clan roles, wire the ranks and post each panel once."""
        ticket_channel = ticket_channel or verify_channel
        created, existing = [], []
        rank_roles: dict[int, discord.Role] = {}

        for level, name, colour in RANKS:
            role, is_new = await self._ensure_role(guild, name, colour)
            rank_roles[level] = role
            (created if is_new else existing).append(role.name)

        clan_roles: dict[str, discord.Role] = {}
        for name, colour in CLAN_ROLES:
            role, is_new = await self._ensure_role(guild, name, colour)
            clan_roles[name] = role
            (created if is_new else existing).append(role.name)

        for name in PING_ROLES:
            role, is_new = await self._ensure_role(guild, name, None)
            (created if is_new else existing).append(role.name)

        await self._map_rank_roles(guild, rank_roles)

        verified = clan_roles.get("✅ Verified")
        locked = kept = failed = 0
        if verified is not None:
            locked, kept, failed = await self._apply_gate(
                guild, verified, [verify_channel, welcome_channel or verify_channel]
            )

        j2c_note = ""
        try:
            j2c_note = await self._setup_j2c(guild)
        except (discord.Forbidden, discord.HTTPException) as exc:
            j2c_note = f"could not create it ({exc})"

        logs_note = ""
        try:
            logs_note = await self._setup_logging(guild)
        except (discord.Forbidden, discord.HTTPException) as exc:
            logs_note = f"could not create it ({exc})"

        roles_note = ""
        try:
            roles_note = await self._setup_roles(guild)
        except (discord.Forbidden, discord.HTTPException) as exc:
            roles_note = f"could not create it ({exc})"

        top_note = ""
        try:
            top_note = await self._setup_top_channel(guild)
        except (discord.Forbidden, discord.HTTPException) as exc:
            top_note = f"could not create it ({exc})"

        tickets_note = ""
        try:
            tickets_note = await self._setup_tickets_channel(guild)
        except (discord.Forbidden, discord.HTTPException) as exc:
            tickets_note = f"could not create it ({exc})"

        banner_note = ""
        try:
            banner_note = await self._ensure_banner(guild) or ""
        except (discord.Forbidden, discord.HTTPException) as exc:
            banner_note = f"could not upload it ({exc})"

        config = await _get_config(guild.id)
        updates: dict[str, int] = {}
        if verified:
            updates["verified_role_id"] = verified.id
        if welcome_channel:
            updates["welcome_channel_id"] = welcome_channel.id
        if updates:
            await _set_config(guild.id, **updates)

        verify_state, verify_url = await self._post_panel(
            guild,
            verify_channel,
            VERIFY_EMBED,
            VerifyView(self.bot),
            "verify_message_id",
            "verify_channel_id",
            force_panels,
        )
        ticket_state, ticket_url = await self._post_panel(
            guild,
            ticket_channel,
            TICKET_EMBED,
            TicketPanelView(self.bot),
            "ticket_message_id",
            "ticket_channel_id",
            force_panels,
        )

        summary = discord.Embed(
            title=f"🩸 {BRAND_NAME} — setup complete",
            description=(
                f"Verification panel: {verify_channel.mention} — {verify_state}"
                + (f" · [open]({verify_url})" if verify_url else "")
                + "\n"
                f"Ticket panel: {ticket_channel.mention} — {ticket_state}"
                + (f" · [open]({ticket_url})" if ticket_url else "")
            ),
            color=0xFF0000,
        )
        summary.add_field(
            name="Ranks (automatic)",
            value="\n".join(
                f"{role.mention} — level **{level}**" for level, role in rank_roles.items()
            ),
            inline=False,
        )
        if welcome_channel:
            summary.add_field(
                name="Welcome",
                value=f"New members are greeted in {welcome_channel.mention}.",
                inline=False,
            )
        if verified is not None:
            summary.add_field(
                name=f"{LOCK} Access gate",
                value=(
                    f"{locked} channel(s) locked · {kept} readable before verification"
                    + (f" · ⚠ {failed} failed" if failed else "")
                ),
                inline=False,
            )
        if j2c_note:
            summary.add_field(
                name=f"{ICONS_PLUS} Join to Create",
                value=j2c_note,
                inline=False,
            )
        if logs_note:
            summary.add_field(
                name=f"{ZBOT} Logs",
                value=logs_note,
                inline=False,
            )
        if roles_note:
            summary.add_field(
                name=f"{ZPEOPLE} Self roles",
                value=roles_note,
                inline=False,
            )
        if top_note:
            summary.add_field(
                name=f"{STAR} Leaderboard",
                value=top_note,
                inline=False,
            )
        if tickets_note:
            summary.add_field(
                name=f"{TICKET} Ticket board",
                value=tickets_note,
                inline=False,
            )
        if banner_note:
            summary.add_field(
                name=f"{NEW} Banner",
                value=(
                    f"[Akatsuki banner]({banner_note})"
                    if banner_note.startswith("http")
                    else banner_note
                ),
                inline=False,
            )
        if created:
            summary.add_field(name="Created", value=", ".join(created), inline=False)
        if existing:
            summary.add_field(name="Already existed", value=", ".join(existing), inline=False)
        summary.set_footer(text="Move my role above the ranks so I can hand them out.")
        # Persist the one-shot marker: the next redeploy must not rebuild this.
        await _set_config(
            guild.id, setup_at=datetime.now(timezone.utc).isoformat()
        )
        return summary

    @akatsuki.command(name="setup", description="Create the clan roles and post the panels")
    @commands.has_permissions(administrator=True)
    async def setup(self, ctx: commands.Context, channel: discord.TextChannel = None):
        channel = channel or ctx.channel
        try:
            summary = await self._run_setup(
                ctx.guild,
                channel,
                ticket_channel=_ticket_panel_channel(
                    ctx.guild, exclude=(channel.id,)
                )
                or channel,
                welcome_channel=_welcome_channel(ctx.guild),
            )
        except discord.Forbidden:
            return await ctx.send(
                f"{CROSS} I need **Manage Roles** and **Manage Channels** to build the clan."
            )
        await ctx.send(embed=summary)

    @staticmethod
    def _owner_present(guild: discord.Guild) -> bool:
        for user_id in OWNER_IDS:
            member = guild.get_member(user_id)
            if member and (
                member.id == guild.owner_id or member.guild_permissions.administrator
            ):
                return True
        return False

    @commands.Cog.listener()
    async def on_ready(self):
        """First boot: build the clan automatically, no command needed.

        Runs once per process, only in the guild set by AKATSUKI_GUILD_ID or,
        when it is not set, only in guilds where a bot owner is an admin.
        Set AKATSUKI_AUTOSETUP=false to turn it off.
        """
        print(f"[akatsuki] on_ready (autosetup_ran={self._autosetup_ran})")
        if self._autosetup_ran:
            return
        self._autosetup_ran = True
        if not _env_flag("AKATSUKI_AUTOSETUP", True):
            return

        pinned_guild = (os.getenv("AKATSUKI_GUILD_ID") or "").strip()
        print(
            f"[akatsuki] auto-setup check: guilds={len(self.bot.guilds)} "
            f"owners={OWNER_IDS} pinned={pinned_guild or 'none'}"
        )
        for guild in list(self.bot.guilds):
            if pinned_guild.isdigit() and guild.id != int(pinned_guild):
                print(f"[akatsuki] {guild.name}: skipped (not the pinned guild)")
                continue
            if not pinned_guild.isdigit() and not self._owner_present(guild):
                print(f"[akatsuki] {guild.name}: skipped (no bot owner with admin here)")
                continue

            config = await _get_config(guild.id)
            if config.get("setup_at") and not _env_flag(
                "AKATSUKI_SETUP_REFRESH", False
            ):
                print(
                    f"[akatsuki] {guild.name}: already set up at "
                    f"{config['setup_at']} — skipping auto-setup"
                )
                continue

            channel = _panel_channel(guild)
            if channel is None:
                print(f"[akatsuki] {guild.name}: no channel I can post in")
                continue
            print(f"[akatsuki] {guild.name}: setting up in #{channel.name}")

            ticket_channel = (
                _ticket_panel_channel(guild, exclude=(channel.id,)) or channel
            )
            try:
                await self._run_setup(
                    guild,
                    channel,
                    ticket_channel=ticket_channel,
                    welcome_channel=_welcome_channel(guild),
                )
                print(f"[akatsuki] auto-setup complete in {guild.name}")
            except discord.Forbidden as exc:
                print(f"[akatsuki] auto-setup skipped in {guild.name}: missing permissions ({exc})")
            except Exception as exc:  # never let setup break the boot
                import traceback

                print(f"[akatsuki] auto-setup failed in {guild.name}: {exc}")
                traceback.print_exc()

    @akatsuki.command(name="roles", description="Post the self-role panels in #roles")
    @commands.has_permissions(administrator=True)
    async def roles_cmd(self, ctx: commands.Context):
        try:
            note = await self._setup_roles(ctx.guild)
        except discord.Forbidden:
            return await ctx.send(
                f"{CROSS} I need **Manage Roles** and **Manage Channels** for that."
            )
        await ctx.send(f"{TICK} Self roles — {note}")

    @akatsuki.command(name="top", description="Show the clan leaderboard")
    async def top_cmd(self, ctx: commands.Context):
        await ctx.send(embed=await self._top_embed(ctx.guild))

    @akatsuki.command(name="ticketboard", description="Refresh the live ticket board")
    @commands.has_permissions(administrator=True)
    async def ticketboard_cmd(self, ctx: commands.Context):
        await self._refresh_ticket_board(ctx.guild)
        await ctx.send(f"{TICK} Ticket board refreshed.")

    @akatsuki.command(name="debug", description="Why the automatic setup did or did not run")
    @commands.has_permissions(administrator=True)
    async def debug(self, ctx: commands.Context):
        guild = ctx.guild
        config = await _get_config(guild.id)
        me = guild.me
        perms = me.guild_permissions if me else None

        commit = "local"
        for var in ("RAILWAY_GIT_COMMIT_SHA", "GIT_COMMIT", "SOURCE_VERSION", "COMMIT_SHA"):
            value = (os.getenv(var) or "").strip()
            if value:
                commit = value[:7]
                break

        wanted = [name for _, name, _ in RANKS] + [name for name, _ in CLAN_ROLES]
        roles = {name: discord.utils.get(guild.roles, name=name) for name in wanted}
        panel = _panel_channel(guild)
        ticket = _find_channel(guild, ("ticket", "support"))
        welcome = _welcome_channel(guild)

        lines = [
            f"**Build:** `{commit}`",
            f"**Auto-setup:** env=`{_env_flag('AKATSUKI_AUTOSETUP', True)}` ran=`{self._autosetup_ran}`",
            f"**Guild:** `{guild.id}` · pinned=`{os.getenv('AKATSUKI_GUILD_ID') or 'none'}`",
            f"**Owner with admin here:** `{self._owner_present(guild)}`",
            f"**Panel channel:** {panel.mention if panel else '`not found`'}",
            f"**Ticket channel:** {ticket.mention if ticket else '`not found`'}",
            f"**Welcome channel:** {welcome.mention if welcome else '`not found`'}",
            f"**Permissions:** manage_roles=`{getattr(perms, 'manage_roles', False)}` "
            f"manage_channels=`{getattr(perms, 'manage_channels', False)}`",
            "**Roles:** "
            + ", ".join(f"{name}={'ok' if role else 'missing'}" for name, role in roles.items()),
            f"**Saved panels:** verify=`{config['verify_message_id']}` ticket=`{config['ticket_message_id']}`",
        ]
        embed = discord.Embed(
            title="🩺 Akatsuki diagnostics",
            description="\n".join(lines),
            color=0xFF0000,
        )
        embed.set_footer(text="Send this to your developer if something looks wrong")
        await ctx.send(embed=embed)

    @akatsuki.command(name="ranks", description="Show the rank ladder")
    async def ranks_cmd(self, ctx: commands.Context):
        embed = discord.Embed(
            title="🔥 Akatsuki ranks",
            description="The bot promotes members automatically based on their activity level.",
            color=0xFF0000,
        )
        if not os.path.exists(LEVELING_DB):
            await ctx.send(f"{CROSS} The leveling database does not exist yet — run `>akatsuki setup` first.")
            return
        async with aiosqlite.connect(LEVELING_DB) as db:
            async with db.execute(
                "SELECT level, role_id FROM level_roles WHERE guild_id = ? ORDER BY level",
                (ctx.guild.id,),
            ) as cursor:
                rows = await cursor.fetchall()
        mapped = {level: role_id for level, role_id in rows}

        for level, name, _colour in RANKS:
            role_id = mapped.get(level)
            role = ctx.guild.get_role(role_id) if role_id else None
            value = role.mention if role else "_not configured_"
            embed.add_field(name=f"{name} — level {level}", value=value, inline=False)

        embed.set_footer(text=">akatsuki sync re-applies the correct rank to everyone")
        await ctx.send(embed=embed)

    @akatsuki.command(name="sync", description="Re-apply every member's correct rank")
    @commands.has_permissions(administrator=True)
    async def sync(self, ctx: commands.Context):
        guild = ctx.guild
        if not os.path.exists(LEVELING_DB):
            return await ctx.send(f"{CROSS} The leveling database does not exist yet — run `>akatsuki setup` first.")

        levels: dict[int, int] = {}
        async with aiosqlite.connect(LEVELING_DB) as db:
            async with db.execute(
                "SELECT user_id, xp FROM user_xp WHERE guild_id = ?", (guild.id,)
            ) as cursor:
                async for user_id, xp in cursor:
                    levels[user_id] = int(math.sqrt(max(xp or 0, 0) / 100))

        async with aiosqlite.connect(LEVELING_DB) as db:
            async with db.execute(
                "SELECT level, role_id FROM level_roles WHERE guild_id = ? ORDER BY level DESC",
                (guild.id,),
            ) as cursor:
                rank_rows = await cursor.fetchall()

        changed = 0
        for user_id, level in levels.items():
            member = guild.get_member(user_id)
            if member is None or member.bot:
                continue
            best = next(((lvl, rid) for lvl, rid in rank_rows if lvl <= level), None)
            if best is None:
                continue
            role = guild.get_role(best[1])
            if role is None or role in member.roles:
                continue
            try:
                await member.add_roles(role, reason=f"{BRAND_NAME} rank sync")
                changed += 1
            except (discord.Forbidden, discord.HTTPException):
                continue

        await ctx.send(f"{TICK} Rank sync finished — updated **{changed}** member(s).")

    @akatsuki.command(name="verifypanel", description="Post the I accept panel again")
    @commands.has_permissions(administrator=True)
    async def verifypanel(self, ctx: commands.Context, channel: discord.TextChannel = None):
        channel = channel or ctx.channel
        state, url = await self._post_panel(
            ctx.guild,
            channel,
            VERIFY_EMBED,
            VerifyView(self.bot),
            "verify_message_id",
            "verify_channel_id",
            force=True,
        )
        link = f" — [open]({url})" if url else ""
        await ctx.send(f"{TICK} Verification panel {state} in {channel.mention}{link}.")

    @akatsuki.command(name="ticketpanel", description="Post the ticket panel again")
    @commands.has_permissions(administrator=True)
    async def ticketpanel(self, ctx: commands.Context, channel: discord.TextChannel = None):
        channel = channel or ctx.channel
        state, url = await self._post_panel(
            ctx.guild,
            channel,
            TICKET_EMBED,
            TicketPanelView(self.bot),
            "ticket_message_id",
            "ticket_channel_id",
            force=True,
        )
        link = f" — [open]({url})" if url else ""
        await ctx.send(f"{TICK} Ticket panel {state} in {channel.mention}{link}.")

    @akatsuki.command(name="gate", description="Hide every channel until a member accepts the rules")
    @commands.has_permissions(administrator=True)
    async def gate(self, ctx: commands.Context):
        guild = ctx.guild
        config = await _get_config(guild.id)
        verified = await _resolve_verified_role(guild, config["verified_role_id"])
        if verified is None:
            return await ctx.send(
                f"{CROSS} Run `>akatsuki setup` first — there is no ✅ Verified role yet."
            )

        rules = _find_channel(guild, RULES_HINTS) or _panel_channel(guild)
        welcome = _welcome_channel(guild)
        locked, kept, failed = await self._apply_gate(guild, verified, [rules, welcome])

        text = (
            f"{TICK} Gate applied — 🔒 **{locked}** channel(s) locked, "
            f"👁 **{kept}** readable before verification."
        )
        if failed:
            text += f"\n{CROSS} **{failed}** channel(s) could not be changed (missing permission)."
        await ctx.send(text)

    @akatsuki.command(name="banner", description="Set the image used on the welcome card")
    @commands.has_permissions(administrator=True)
    async def banner(self, ctx: commands.Context, url: str = None):
        if url is None:
            config = await _get_config(ctx.guild.id)
            current = _banner_url(config, ctx.guild)
            if not current:
                return await ctx.send(
                    f"{INFO} No welcome banner — send `>akatsuki banner <image url>`."
                )
            embed, file = self._welcome_card(ctx.author, config)
            return await ctx.send(
                f"{INFO} Current welcome banner: {current}\n"
                f"{ZARROW} This is what a new member sees:",
                embed=embed,
                file=file,
            )

        if url.lower() in ("off", "clear", "none"):
            await _set_config(ctx.guild.id, banner_url="-")
            return await ctx.send(f"{TICK} Welcome banner removed.")

        if not url.startswith("http"):
            return await ctx.send(
                f"{CROSS} Send a direct image link (`https://…`), or reply with the image."
            )

        await _set_config(ctx.guild.id, banner_url=url)
        config = await _get_config(ctx.guild.id)
        note = "" if _banner_url(config, ctx.guild) else " (the image did not load)"
        embed, file = self._welcome_card(ctx.author, config)
        await ctx.send(
            f"{TICK} Welcome banner set{note}.",
            embed=embed,
            file=file,
        )

    @akatsuki.command(name="logs", description="Wire every log type to the #logs channel")
    @commands.has_permissions(administrator=True)
    async def logs(self, ctx: commands.Context):
        try:
            note = await self._setup_logging(ctx.guild)
        except discord.Forbidden:
            return await ctx.send(f"{CROSS} I need **Manage Channels** to create the logs channel.")
        await ctx.send(f"{TICK} Logging — {note}.")

    @akatsuki.command(name="j2c", description="Create the Join to Create voice channel and its panel")
    @commands.has_permissions(administrator=True)
    async def j2c(self, ctx: commands.Context):
        try:
            note = await self._setup_j2c(ctx.guild)
        except discord.Forbidden:
            return await ctx.send(
                f"{CROSS} I need **Manage Channels** to build the voice system."
            )
        await ctx.send(f"{TICK} Join to Create — {note}.")

    @akatsuki.command(name="welcome", description="Set (or clear) the welcome channel")
    @commands.has_permissions(administrator=True)
    async def welcome(self, ctx: commands.Context, channel: discord.TextChannel = None):
        await _set_config(ctx.guild.id, welcome_channel_id=channel.id if channel else None)
        if channel:
            await ctx.send(f"{TICK} New members will be welcomed in {channel.mention}.")
        else:
            await ctx.send(f"{TICK} Welcome messages are now off.")

    def _welcome_card(
        self, member: discord.Member, config: dict
    ) -> tuple[discord.Embed, discord.File | None]:
        """The welcome card; the banner is attached so it can never 404."""
        rules_channel = _find_channel(member.guild, RULES_HINTS)
        rules_hint = rules_channel.mention if rules_channel else "the rules channel"

        embed = discord.Embed(
            title=f"{ZCROSS} Welcome to the Akatsuki, {member.display_name}!",
            description=(
                f"{ZPEOPLE} You are the **{member.guild.member_count}th** shinobi here.\n\n"
                f"{ARROWRED} Read the rules and press **I accept** in {rules_hint} — "
                "the whole server unlocks instantly.\n"
                f"{ARROWRED} Want the clan? Drop your application in the applications channel.\n"
                f"{ARROWRED} Take your **Java** or **Bedrock** role so we know how you play.\n\n"
                f"{ZSAFE} **{member.guild.name}**"
            ),
            color=0xFF0000,
        )

        custom = _banner_custom(config)
        file = None
        if custom:
            embed.set_image(url=custom)
        elif os.path.exists(BANNER_FILE):
            file = discord.File(BANNER_FILE, filename="akatsuki_banner.png")
            embed.set_image(url="attachment://akatsuki_banner.png")
        elif DEFAULT_BANNER_URL:
            embed.set_image(url=DEFAULT_BANNER_URL)
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.set_footer(
            text=f"{BRAND_NAME} Clan · welcome home",
            icon_url=member.guild.icon.url if member.guild.icon else None,
        )
        return embed, file

    def _welcome_dm(self, member: discord.Member, config: dict) -> discord.Embed:
        """Short private version of the welcome, sent on join."""
        guild = member.guild

        def _name(hints: tuple[str, ...], fallback: str) -> str:
            channel = _find_channel(guild, hints)
            return f"#{channel.name}" if channel else fallback

        rules_hint = _name(RULES_HINTS, "#rules")
        roles_hint = _name(("roles", "self-role", "selfrole"), "#roles")
        tickets_hint = _name(("ticket", "support"), "#open-a-ticket")

        embed = discord.Embed(
            title=f"{ZCROSS} Welcome to the {BRAND_NAME} Clan!",
            description=(
                f"{ZPEOPLE} You just joined **{guild.name}** — "
                f"{guild.member_count} members strong.\n\n"
                f"**1 · Accept the rules**\n{rules_hint} → read, then press **I accept**. "
                "The whole server unlocks instantly.\n\n"
                f"**2 · Pick your roles**\n{roles_hint} → Java/Bedrock, boy/girl, +18/-18.\n\n"
                f"**3 · Need help?**\n{tickets_hint} → open a private ticket, never DM staff.\n\n"
                f"{ZSAFE} Invite your friends: {CLAN_INVITE}"
            ),
            color=0xFF0000,
        )
        embed.set_thumbnail(
            url=guild.icon.url if guild.icon else member.display_avatar.url
        )
        embed.set_footer(text=f"{BRAND_NAME} Clan · this message is private")
        return embed

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        if member.bot:
            return
        config = await _get_config(member.guild.id)
        channel_id = config["welcome_channel_id"]
        if not channel_id:
            return
        channel = member.guild.get_channel(channel_id)
        if channel is None:
            return

        embed, file = self._welcome_card(member, config)

        try:
            await channel.send(content=member.mention, embed=embed, file=file)
        except (discord.Forbidden, discord.HTTPException):
            pass

        try:
            await member.send(embed=self._welcome_dm(member, config))
        except (discord.Forbidden, discord.HTTPException):
            pass  # DMs closed — the channel card is still there


async def setup(bot: commands.Bot):
    await bot.add_cog(Akatsuki(bot))
