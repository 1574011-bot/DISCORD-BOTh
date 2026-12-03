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

from utils.config import BRAND_NAME
from utils.emoji import CROSS, TICK

DB_PATH = "db/akatsuki.db"
LEVELING_DB = "db/leveling.db"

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
    title="✅ Verification — Akatsuki Clan",
    description=(
        "**Read the rules, then click the button below.**\n\n"
        "Clicking **I accept** confirms that you read and accept the clan rules:\n"
        "> 1. Respect every member — no insults, no harassment.\n"
        "> 2. No spam, no advertising, no leaks of clan coordinates.\n"
        "> 3. Fair play only — no cheats, no x-ray, no duping.\n\n"
        "Once accepted you get the **✅ Verified** role and the whole server opens up."
    ),
    color=0xFF0000,
)
VERIFY_EMBED.set_footer(text=f"{BRAND_NAME} Clan · one click and you are in")

TICKET_EMBED = discord.Embed(
    title="🎫 Akatsuki Support",
    description=(
        "Got a problem, a report or a question for the staff?\n\n"
        "Click **Open a ticket** — a private channel opens that only you and the staff can see.\n"
        "One ticket at a time, please. Close it yourself when it is done."
    ),
    color=0xFF0000,
)
TICKET_EMBED.set_footer(text=f"{BRAND_NAME} Clan · staff answers as soon as possible")


async def _init_db() -> None:
    os.makedirs("db", exist_ok=True)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS akatsuki_config (
                guild_id INTEGER PRIMARY KEY,
                welcome_channel_id INTEGER,
                verified_role_id INTEGER
            )
            """
        )
        await db.commit()


async def _get_config(guild_id: int) -> dict:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT welcome_channel_id, verified_role_id FROM akatsuki_config WHERE guild_id = ?",
            (guild_id,),
        ) as cursor:
            row = await cursor.fetchone()
    if not row:
        return {"welcome_channel_id": None, "verified_role_id": None}
    return {"welcome_channel_id": row[0], "verified_role_id": row[1]}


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
        emoji="✅",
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
        emoji="🎫",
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

    async def cog_load(self):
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

    @akatsuki.command(name="setup", description="Create the clan roles and post the panels")
    @commands.has_permissions(administrator=True)
    async def setup(self, ctx: commands.Context, channel: discord.TextChannel = None):
        channel = channel or ctx.channel
        guild = ctx.guild

        created, existing = [], []
        rank_roles: dict[int, discord.Role] = {}

        try:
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
        except discord.Forbidden:
            return await ctx.send(
                f"{CROSS} I need the **Manage Roles** permission to create the clan roles."
            )

        await self._map_rank_roles(guild, rank_roles)

        verified = clan_roles.get("✅ Verified")
        if verified:
            await _set_config(guild.id, verified_role_id=verified.id)

        await channel.send(embed=VERIFY_EMBED, view=VerifyView(self.bot))
        await channel.send(embed=TICKET_EMBED, view=TicketPanelView(self.bot))

        summary = discord.Embed(
            title=f"🩸 {BRAND_NAME} — setup complete",
            description=(
                f"Panels posted in {channel.mention}.\n"
                f"Run `>akatsuki welcome #{channel.name}` to turn on the join message."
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
        if created:
            summary.add_field(name="Created", value=", ".join(created), inline=False)
        if existing:
            summary.add_field(name="Already existed", value=", ".join(existing), inline=False)
        summary.set_footer(text="Move my role above the ranks so I can hand them out.")
        await ctx.send(embed=summary)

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
        await channel.send(embed=VERIFY_EMBED, view=VerifyView(self.bot))
        await ctx.send(f"{TICK} Verification panel posted in {channel.mention}.")

    @akatsuki.command(name="ticketpanel", description="Post the ticket panel again")
    @commands.has_permissions(administrator=True)
    async def ticketpanel(self, ctx: commands.Context, channel: discord.TextChannel = None):
        channel = channel or ctx.channel
        await channel.send(embed=TICKET_EMBED, view=TicketPanelView(self.bot))
        await ctx.send(f"{TICK} Ticket panel posted in {channel.mention}.")

    @akatsuki.command(name="welcome", description="Set (or clear) the welcome channel")
    @commands.has_permissions(administrator=True)
    async def welcome(self, ctx: commands.Context, channel: discord.TextChannel = None):
        await _set_config(ctx.guild.id, welcome_channel_id=channel.id if channel else None)
        if channel:
            await ctx.send(f"{TICK} New members will be welcomed in {channel.mention}.")
        else:
            await ctx.send(f"{TICK} Welcome messages are now off.")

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

        embed = discord.Embed(
            title=f"☁ Welcome to the Akatsuki, {member.display_name}!",
            description=(
                f"You are the **{member.guild.member_count}th** shinobi here.\n\n"
                "📜 Read the rules and click **I accept** to unlock the server.\n"
                "📝 Want the clan? Drop your application in the applications channel.\n\n"
                f"🩸 {member.guild.name}"
            ),
            color=0xFF0000,
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        if member.guild.icon:
            embed.set_footer(text=f"{BRAND_NAME} Clan", icon_url=member.guild.icon.url)

        try:
            await channel.send(content=member.mention, embed=embed)
        except (discord.Forbidden, discord.HTTPException):
            pass


async def setup(bot: commands.Bot):
    await bot.add_cog(Akatsuki(bot))
