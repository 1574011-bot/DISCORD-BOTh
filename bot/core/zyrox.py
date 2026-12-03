# ╔══════════════════════════════════════════════════════════════════╗
# ║                                                                  ║
# ║   UND — All In One                                               ║
# ║                                                                  ║
# ║                                                                  ║
# ║   © 2026 KURAPIKA — All Rights Reserved                          ║
# ║   Built & owned by Kurapika                                      ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations
from discord.ext import commands, tasks
import discord
import aiohttp
import json
import jishaku
import asyncio
import typing
from typing import List
import aiosqlite
from utils.config import OWNER_IDS, BotName
# NOTE: getConfig is imported lazily inside the methods below. Importing it here
# created a circular import (utils -> utils.Tools -> core -> core.zyrox -> utils).
from .Context import Context
from colorama import Fore, Style, init
import importlib
import inspect
import traceback

init(autoreset=True)

# Corrected the extensions list
extensions: List[str] = [
    "cogs"
]

def _install_ui_safety() -> None:
    """Never let a button/modal die silently: answer with a friendly message."""
    async def _on_component_error(self, interaction, error, item=None):
        original = getattr(error, "original", error)
        if isinstance(original, discord.NotFound) and getattr(original, "code", None) in (10062, 10013):
            return  # interaction expired
        traceback.print_exception(type(original), original, original.__traceback__)
        text = (
            "❌ This menu expired — run the command again."
            if isinstance(original, discord.NotFound)
            else f"❌ Something went wrong (`{type(original).__name__}`). Try again in a moment."
        )
        try:
            if interaction.response.is_done():
                await interaction.followup.send(text, ephemeral=True)
            else:
                await interaction.response.send_message(text, ephemeral=True)
        except discord.HTTPException:
            pass

    if not getattr(discord.ui.View, "_und_safe_error", False):
        discord.ui.View.on_error = _on_component_error
        discord.ui.Modal.on_error = _on_component_error
        discord.ui.View._und_safe_error = True
        discord.ui.Modal._und_safe_error = True


_install_ui_safety()


class zyrox(commands.AutoShardedBot):
    def __init__(self, *arg, **kwargs):
        intents = discord.Intents.all()
        intents.presences = True
        intents.members = True
        super().__init__(command_prefix=self.get_prefix,
                         case_insensitive=True,
                         intents=intents,
                         # The status is already set to Do Not Disturb here
                         status=discord.Status.do_not_disturb,
                         strip_after_prefix=True,
                         owner_ids=OWNER_IDS,
                         allowed_mentions=discord.AllowedMentions(
                             everyone=False, replied_user=False, roles=False),
                         sync_commands_debug=True,
                         sync_commands=True,
                         shard_count=1)
        self.status_index = 0
        self.status_list = []

    async def setup_hook(self):
        # Without this every slash-command error is silent and Discord only
        # shows "The application did not respond".
        self.tree.on_error = self.on_app_command_error
        # setup_hook runs again after every reconnect/crash-restart — don't load
        # the same extensions twice (discord.py raises ExtensionAlreadyLoaded).
        if not getattr(self, "_und_loaded", False):
            self._und_loaded = True
            await self.load_extensions()
        if not self.status_task.is_running():
            self.status_task.start()
        if not self.db_backup_task.is_running():
            self.db_backup_task.start()

    # ── error handling ────────────────────────────────────────────────────────

    @staticmethod
    def _unwrap(error: BaseException) -> BaseException:
        """Dig through HybridCommandError/CommandInvokeError to the real cause."""
        seen = set()
        while True:
            nxt = getattr(error, "original", None)
            if nxt is None or id(nxt) in seen or id(error) in seen:
                return error
            seen.add(id(error))
            error = nxt

    @staticmethod
    def _short_reason(error: BaseException) -> str:
        """One-line reason for the generic error reply (kept short and clean)."""
        text = str(error).replace("`", "'").replace("\n", " ").strip()
        return text[:140]

    @staticmethod
    def _log_command_error(kind: str, name: str, user, error: BaseException) -> None:
        try:
            import os, datetime
            os.makedirs("logs", exist_ok=True)
            with open("logs/commands.log", "a", encoding="utf-8") as fh:
                fh.write(f"[{datetime.datetime.now():%Y-%m-%d %H:%M:%S}] {kind} {name} by {user}\n")
                traceback.print_exception(type(error), error, error.__traceback__, file=fh)
                fh.write("\n")
        except Exception:
            pass

    async def on_app_command_error(self, interaction: discord.Interaction, error: Exception) -> None:
        """Answer /app commands instead of failing silently."""
        original = self._unwrap(error)
        self._log_command_error("APP", getattr(interaction.command, "qualified_name", "?"), interaction.user, original)
        if isinstance(original, discord.NotFound) and original.code in (10062, 10013):
            return  # interaction expired (slow gateway) — nothing left to answer
        traceback.print_exception(type(original), original, original.__traceback__)

        ac = discord.app_commands
        if isinstance(original, ac.CommandOnCooldown):
            message = f"⏳ Slow down — try again in **{original.retry_after:.1f}s**."
        elif isinstance(original, ac.MissingPermissions):
            perms = ", ".join(f"`{p}`" for p in original.missing_permissions)
            message = f"🔒 You need: {perms}"
        elif isinstance(original, ac.BotMissingPermissions):
            perms = ", ".join(f"`{p}`" for p in original.missing_permissions)
            message = f"🤖 I need these permissions: {perms}"
        elif isinstance(original, ac.CheckFailure):
            message = f"🔒 {original}" if str(original) else "🔒 You can't use this command here."
        elif isinstance(original, ac.TransformerError):
            # TransformerError has no `.param` — use the option type instead.
            option = getattr(original, "param", None) or original.type.name
            message = (
                f"❌ I couldn't read the `{option}` option. Pick it again from Discord's "
                "list, or use the prefix form: `>client setup #channel`."
                if option == "channel"
                else f"❌ I couldn't read the `{option}` option — pick it again from Discord's list."
            )
        else:
            reason = self._short_reason(original)
            message = f"❌ Something went wrong (`{type(original).__name__}`" + (f": {reason}" if reason else "") + "). It was logged — report it if it keeps happening."

        try:
            if interaction.response.is_done():
                await interaction.followup.send(message, ephemeral=True)
            else:
                await interaction.response.send_message(message, ephemeral=True)
        except discord.HTTPException:
            pass

    async def on_command_error(self, ctx: Context, error: Exception) -> None:
        """Answer prefixed commands instead of dying silently."""
        if isinstance(error, (commands.CommandNotFound, commands.DisabledCommand)):
            return

        original = self._unwrap(error)
        if isinstance(original, discord.NotFound) and original.code in (10062, 10013):
            return  # interaction expired (slow gateway) — nothing left to answer
        traceback.print_exception(type(original), original, original.__traceback__)
        self._log_command_error("CMD", getattr(ctx.command, "qualified_name", "?"), ctx.author, original)

        if isinstance(original, commands.CommandOnCooldown):
            text = f"⏳ Slow down — try again in **{original.retry_after:.1f}s**."
        elif isinstance(original, commands.MissingPermissions):
            text = "🔒 You need: " + ", ".join(f"`{p}`" for p in original.missing_permissions)
        elif isinstance(original, commands.BotMissingPermissions):
            text = "🤖 I need: " + ", ".join(f"`{p}`" for p in original.missing_permissions)
        elif isinstance(original, commands.MissingRequiredArgument):
            text = f"❌ Missing `{original.param.name}`. Usage: `{ctx.prefix}{ctx.command.qualified_name} {ctx.command.signature}`"
        elif isinstance(original, (commands.BadArgument, commands.BadUnionArgument)):
            text = f"❌ {original}"
        elif isinstance(original, commands.CheckFailure):
            text = f"🔒 {original}" if str(original) else "🔒 You can't use this command here."
        else:
            reason = self._short_reason(original)
            text = f"❌ Something went wrong (`{type(original).__name__}`" + (f": {reason}" if reason else "") + "). It was logged — report it if it keeps happening."

        try:
            await ctx.send(embed=discord.Embed(description=text, color=0xFF0000))
        except discord.HTTPException:
            pass

    async def on_command(self, ctx: Context) -> None:
        try:
            import os, datetime
            os.makedirs("logs", exist_ok=True)
            with open("logs/commands.log", "a", encoding="utf-8") as fh:
                fh.write(f"[{datetime.datetime.now():%Y-%m-%d %H:%M:%S}] RUN {ctx.command.qualified_name} by {ctx.author}\n")
        except Exception:
            pass

    async def on_app_command_completion(self, interaction: discord.Interaction, command) -> None:
        try:
            import os, datetime
            os.makedirs("logs", exist_ok=True)
            with open("logs/commands.log", "a", encoding="utf-8") as fh:
                fh.write(f"[{datetime.datetime.now():%Y-%m-%d %H:%M:%S}] RUN /{command.qualified_name} by {interaction.user}\n")
        except Exception:
            pass

    async def load_extensions(self):
        for extension in extensions:
            try:
                await self.load_extension(extension)
                print(Fore.GREEN + Style.BRIGHT + f"Loaded extension: {extension}")
            except Exception as e:
                print(f"{Fore.RED}{Style.BRIGHT}Failed to load extension {extension}. {e}")
        print(Fore.GREEN + Style.BRIGHT + "*" * 20)

    @tasks.loop(minutes=5)
    async def db_backup_task(self):
        """Keep a copy of every SQLite file on the volume, even if db/ is a mount."""
        try:
            from utils.storage import snapshot_databases
            copied = await asyncio.to_thread(snapshot_databases)
            if copied:
                print(f"[storage] backed up {copied} database file(s)")
        except Exception as exc:
            print(f"[storage] backup failed — {exc}")

    async def close(self):
        try:
            from utils.storage import snapshot_databases
            await asyncio.to_thread(snapshot_databases)
        except Exception:
            pass
        await super().close()

    @tasks.loop(seconds=30)
    async def status_task(self):
        await self.wait_until_ready()
        if not self.guilds:
            return

        guild = self.guilds[0]  # Use first available guild for prefix
        try:
            from utils import getConfig
            config = await getConfig(guild.id)
            prefix = config.get("prefix", ">")
        except:
            prefix = ">"

        user_count = sum(g.member_count or 0 for g in self.guilds)
        guild_count = len(self.guilds)

        command_count = len(set(self.commands))
        ping = max(0, round(self.latency * 1000))
        invite = "discord.gg/Q2tB8xHuTD"

        # A real rotation: stats first, then the clan flavour, then the invite.
        # Activities are built here so the custom status can carry a clickable
        # invite in its state instead of a plain "Playing ...".
        self.status_list = [
            discord.Activity(
                type=discord.ActivityType.playing,
                name=f"{prefix}help · {BotName} Clan",
            ),
            discord.Activity(
                type=discord.ActivityType.watching,
                name=f"{guild_count} villages · {user_count:,} shinobi",
            ),
            discord.Activity(
                type=discord.ActivityType.listening,
                name="Akatsuki · Itachi",
            ),
            discord.Activity(
                type=discord.ActivityType.listening,
                name="Akatsuki Theme — Yasuharu Takanashi",
            ),
            discord.Activity(
                type=discord.ActivityType.listening,
                name="Girei (Pain's Theme) — Yasuharu Takanashi",
            ),
            discord.Activity(
                type=discord.ActivityType.playing,
                name=f"{command_count} commands · {prefix}help",
            ),
            discord.Activity(
                type=discord.ActivityType.watching,
                name=f"{ping}ms · Amegakure",
            ),
            discord.Activity(
                type=discord.ActivityType.competing,
                name="Genin → Chūnin → Jōnin → Kage",
            ),
            discord.Activity(
                type=discord.ActivityType.playing,
                name=f"Protector {BotName} · security online",
            ),
        ]

        # This task only changes the activity, not the online status (dnd, idle, etc.)
        current = self.status_list[self.status_index % len(self.status_list)]
        # Advance before sending so one rejected activity cannot block the
        # rotation on the same entry forever.
        self.status_index += 1

        # A bot cannot build the Spotify card itself (a presence has no assets,
        # cover art or buttons), but it can stack several activities at once: the
        # profile then shows the playing card plus the invite custom status.
        custom = discord.Activity(
            type=discord.ActivityType.custom,
            name="",
            state=f"{BotName} Clan · {invite}",
        )
        try:
            await self.change_presence(activities=[current, custom])
        except (discord.HTTPException, ConnectionError, asyncio.TimeoutError, ValueError):
            # Some gateways reject multi-activity presences — fall back to one.
            try:
                await self.change_presence(activity=current)
            except (discord.HTTPException, ConnectionError, asyncio.TimeoutError):
                # Gateway is reconnecting — try again on the next tick.
                return

    async def send_raw(self, channel_id: int, content: str, **kwargs) -> typing.Optional[discord.Message]:
        await self.http.send_message(channel_id, content, **kwargs)

    async def invoke_help_command(self, ctx: Context) -> None:
        return await ctx.send_help(ctx.command)

    async def fetch_message_by_channel(self, channel: discord.TextChannel, messageID: int) -> typing.Optional[discord.Message]:
        async for msg in channel.history(limit=1, before=discord.Object(messageID + 1), after=discord.Object(messageID - 1)):
            return msg

    async def get_prefix(self, message: discord.Message):
        if message.guild:
            guild_id = message.guild.id
            async with aiosqlite.connect('db/np.db') as db:
                async with db.execute("SELECT id FROM np WHERE id = ?", (message.author.id,)) as cursor:
                    row = await cursor.fetchone()
            from utils import getConfig
            data = await getConfig(guild_id)
            prefix = data["prefix"]
            # Always accept "!" next to the guild prefix so both styles work.
            extra = ["!"] if prefix != "!" else []
            if row:
                return commands.when_mentioned_or(prefix, *extra, '')(self, message)
            else:
                return commands.when_mentioned_or(prefix, *extra)(self, message)
        else:
            async with aiosqlite.connect('db/np.db') as db:
                async with db.execute("SELECT id FROM np WHERE id = ?", (message.author.id,)) as cursor:
                    row = await cursor.fetchone()
            if row:
                return commands.when_mentioned_or('?', '!', '')(self, message)
            else:
                return commands.when_mentioned_or('?', '!')(self, message)

    async def on_message_edit(self, before, after):
        ctx: Context = await self.get_context(after, cls=Context)
        if before.content != after.content:
            if after.guild is None or after.author.bot:
                return
            if ctx.command is None:
                return
            if type(ctx.channel) == "public_thread":
                return
            await self.invoke(ctx)

def setup_bot():
    intents = discord.Intents.all()
    bot = zyrox(intents=intents)
    return bot
