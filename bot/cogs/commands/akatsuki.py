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
import math
import os

import aiosqlite
import discord
from discord.ext import commands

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
        ):
            if column not in columns:
                await db.execute(
                    f"ALTER TABLE akatsuki_config ADD COLUMN {column} {sql_type}"
                )
        await db.commit()
    _db_ready = True


async def _get_config(guild_id: int) -> dict:
    await _init_db()
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT welcome_channel_id, verified_role_id, verify_message_id, "
            "ticket_message_id, verify_channel_id, ticket_channel_id, banner_url "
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
        }
    return {
        "welcome_channel_id": row[0],
        "verified_role_id": row[1],
        "verify_message_id": row[2],
        "ticket_message_id": row[3],
        "verify_channel_id": row[4],
        "ticket_channel_id": row[5],
        "banner_url": row[6],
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

        marker = f"akatsuki-ticket:{interaction.user.id}"
        existing = discord.utils.get(guild.text_channels, topic=marker)
        if existing:
            return await interaction.response.send_message(
                f"{CROSS} You already have a ticket open: {existing.mention}",
                ephemeral=True,
            )

        await interaction.response.defer(ephemeral=True, thinking=True)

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
                name=f"ticket-{safe_name or interaction.user.id}",
                category=category,
                overwrites=overwrites,
                topic=marker,
                reason=f"Akatsuki ticket opened by {interaction.user}",
            )
        except discord.Forbidden:
            return await interaction.followup.send(
                f"{CROSS} I need **Manage Channels** to open a ticket.", ephemeral=True
            )

        pings = " ".join(role.mention for role in _staff_roles(guild))
        embed = discord.Embed(
            title="🎫 Akatsuki Support",
            description=(
                f"Welcome {interaction.user.mention}.\n\n"
                "Describe your problem with as much detail as you can "
                "(screenshots and usernames help).\n\n"
                "A member of the staff will answer here. Click **Close** when you are done."
            ),
            color=0xFF0000,
        )
        embed.set_footer(text=f"{BRAND_NAME} Clan · private ticket")
        await channel.send(content=pings or None, embed=embed, view=TicketActionsView(self.bot))
        await interaction.followup.send(f"{TICK} Your ticket is ready: {channel.mention}", ephemeral=True)


class TicketActionsView(discord.ui.View):
    """Persistent controls inside a ticket channel."""

    def __init__(self, bot: commands.Bot):
        super().__init__(timeout=None)
        self.bot = bot

    @discord.ui.button(
        label="Close",
        emoji="🔒",
        style=discord.ButtonStyle.danger,
        custom_id="akatsuki_ticket_close",
    )
    async def close(self, interaction: discord.Interaction, button: discord.ui.Button):
        channel = interaction.channel
        creator_id = None
        if isinstance(channel, discord.TextChannel) and channel.topic:
            if channel.topic.startswith("akatsuki-ticket:"):
                try:
                    creator_id = int(channel.topic.split(":", 1)[1])
                except ValueError:
                    creator_id = None

        allowed = interaction.user.id == creator_id or _has_staff_power(interaction.user)
        if not allowed:
            return await interaction.response.send_message(
                f"{CROSS} Only the ticket author or the staff can close it.", ephemeral=True
            )

        await interaction.response.send_message(
            f"🔒 Closing this ticket in 5 seconds — thanks for reaching out."
        )
        await asyncio.sleep(5)
        try:
            await channel.delete(reason=f"Akatsuki ticket closed by {interaction.user}")
        except (discord.Forbidden, discord.NotFound):
            pass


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
        if guild.id in getattr(cog, "setup_data", {}):
            return "already configured"

        category = (
            discord.utils.get(guild.categories, name="🔊 VOICE")
            or discord.utils.get(guild.categories, name="VOICE")
            or discord.utils.get(guild.categories, name="J2C")
        )
        if category is None:
            category = await guild.create_category("🔊 VOICE", reason=f"{BRAND_NAME} setup")

        join_channel = discord.utils.get(guild.voice_channels, name="➕ Join to Create")
        if join_channel is None:
            join_channel = await guild.create_voice_channel(
                "➕ Join to Create", category=category, reason=f"{BRAND_NAME} setup"
            )

        panel = discord.utils.get(guild.text_channels, name="voice-panel")
        if panel is None:
            panel = await guild.create_text_channel(
                "voice-panel", category=category, reason=f"{BRAND_NAME} setup"
            )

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
        """Upload the clan banner once and reuse Discord's own CDN link."""
        config = await _get_config(guild.id)
        current = config.get("banner_url") or ""
        if current.startswith("https://cdn.discordapp.com/attachments/"):
            return current
        if current == "-" or not os.path.exists(BANNER_FILE):
            return None

        channel = _find_channel(guild, ("logs", "log")) or _find_channel(
            guild, ("welcome", "bienvenue")
        )
        if channel is None:
            return None

        try:
            message = await channel.send(
                f"{ZPLUS} **{BRAND_NAME} banner** — used by the welcome card. "
                "Do not delete this message, the welcome image would break.",
                file=discord.File(BANNER_FILE, filename="akatsuki_banner.png"),
            )
        except (discord.Forbidden, discord.HTTPException):
            return None

        url = message.attachments[0].url
        await _set_config(guild.id, banner_url=url)
        return url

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

    async def _setup_logging(self, guild: discord.Guild) -> str:
        """Point every logging category at one staff-only #logs channel."""
        cog = self.bot.get_cog("Logging")
        if cog is None:
            return "the Logging cog is not loaded"

        existing = await cog._get_log_config(guild.id) or {}
        channels = dict(existing.get("log_channels") or {})

        channel = _find_channel(guild, ("logs", "log"))
        if channel is None:
            staff_category = discord.utils.get(guild.categories, name="🔒 STAFF")
            overwrites = None
            if staff_category is None:
                overwrites = {
                    guild.default_role: discord.PermissionOverwrite(view_channel=False)
                }
            channel = await guild.create_text_channel(
                "logs",
                category=staff_category,
                overwrites=overwrites,
                topic="Akatsuki logs — messages, members, voice, roles, channels",
                reason=f"{BRAND_NAME} setup",
            )

        for category in LOG_CATEGORIES:
            if not channels.get(category):
                channels[category] = channel.id
        enabled = {category: True for category in LOG_CATEGORIES}

        await cog._save_log_config(guild.id, channels, enabled, [], [], [], None)
        return f"{len(LOG_CATEGORIES)} log types → {channel.mention}"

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
        return summary

    @akatsuki.command(name="setup", description="Create the clan roles and post the panels")
    @commands.has_permissions(administrator=True)
    async def setup(self, ctx: commands.Context, channel: discord.TextChannel = None):
        channel = channel or ctx.channel
        try:
            summary = await self._run_setup(
                ctx.guild,
                channel,
                ticket_channel=_find_channel(
                    ctx.guild, ("ticket", "support"), exclude=(channel.id,)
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

            channel = _panel_channel(guild)
            if channel is None:
                print(f"[akatsuki] {guild.name}: no channel I can post in")
                continue
            print(f"[akatsuki] {guild.name}: setting up in #{channel.name}")

            ticket_channel = (
                _find_channel(guild, ("ticket", "support"), exclude=(channel.id,))
                or channel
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
            return await ctx.send(
                f"{INFO} Current welcome banner: {current}\n"
                f"{ZARROW} This is what a new member sees:",
                embed=self._welcome_embed(ctx.author, config),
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
        await ctx.send(
            f"{TICK} Welcome banner set{note}.",
            embed=self._welcome_embed(ctx.author, config),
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

    def _welcome_embed(self, member: discord.Member, config: dict) -> discord.Embed:
        """The welcome card, shared by real joins and the `>akatsuki banner` preview."""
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
        banner = _banner_url(config, member.guild)
        if banner:
            embed.set_image(url=banner)
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.set_footer(
            text=f"{BRAND_NAME} Clan · welcome home",
            icon_url=member.guild.icon.url if member.guild.icon else None,
        )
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

        embed = self._welcome_embed(member, config)

        try:
            await channel.send(content=member.mention, embed=embed)
        except (discord.Forbidden, discord.HTTPException):
            pass


async def setup(bot: commands.Bot):
    await bot.add_cog(Akatsuki(bot))
