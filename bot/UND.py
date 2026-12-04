# ╔══════════════════════════════════════════════════════════════════╗
# ║                                                                  ║
# ║   UND — All In One                                               ║
# ║                                                                  ║
# ║                                                                  ║
# ║   © 2026 KURAPIKA — All Rights Reserved                          ║
# ║   Built & owned by Kurapika                                      ║
# ╚══════════════════════════════════════════════════════════════════╝

import os
import sys

# Persist db/, jsondb/, clients/ and logs/ before ANY other import opens a
# database file: cogs imported below touch SQLite at import time, which made the
# volume link fail with "Directory not empty".
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from utils.storage import persist_runtime_dirs, restore_databases

persist_runtime_dirs()
restore_databases()
print("[build] commit=" + (os.getenv("RAILWAY_GIT_COMMIT_SHA") or "local")[:7] + " branch=" + (os.getenv("RAILWAY_GIT_BRANCH") or "-"))

import subprocess
# os.system("")
import asyncio
import traceback
from threading import Thread
from datetime import datetime
import random
import time

import aiohttp
import discord
from discord import Spotify
from discord.ext import commands, tasks

from core import Context
from core.Cog import Cog
from core.zyrox import zyrox
from utils.Tools import *
from utils.config import *
from utils.theme import apply_theme
from utils.emoji import SUCCESS, ERROR, TICK, CROSS, REACTION_TEST_EMOJIS

apply_theme()
from utils.sync_emojis import run_sync

import jishaku
import cogs


os.environ["JISHAKU_NO_DM_TRACEBACK"] = "False"
os.environ["JISHAKU_HIDE"] = "True"
os.environ["JISHAKU_NO_UNDERSCORE"] = "True"
os.environ["JISHAKU_FORCE_PAGINATOR"] = "True"

from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))


TOKEN = os.getenv("TOKEN")

# --- Configuration ---
# Channel IDs are per-server: set STATS_SERVER_CHANNEL_ID, STATS_USER_CHANNEL_ID
# and JOIN_LOG_CHANNEL_ID in Railway → Variables. The defaults below are the
# original ones; a missing channel is skipped instead of raising.
def _channel_id(name: str, default: int) -> int:
    raw = (os.getenv(name) or "").strip()
    return int(raw) if raw.isdigit() else default


SERVER_COUNT_CHANNEL_ID = _channel_id("STATS_SERVER_CHANNEL_ID", 1419729255977189467)
USER_COUNT_CHANNEL_ID = _channel_id("STATS_USER_CHANNEL_ID", 1419729283861184632)
LOG_CHANNEL_ID = _channel_id("JOIN_LOG_CHANNEL_ID", 1396794297386532978)


client = zyrox()
tree = client.tree

# --- Background Task for Stats ---
async def update_stats():
    """A background task to update server and user stats in channel names."""
    await client.wait_until_ready()
    while not client.is_closed():
        try:
            servers = len(client.guilds)
            users = sum(guild.member_count for guild in client.guilds if guild.member_count is not None)
            
            server_channel = client.get_channel(SERVER_COUNT_CHANNEL_ID)
            user_channel = client.get_channel(USER_COUNT_CHANNEL_ID)
            
            if server_channel:
                await server_channel.edit(name=f"Servers: {servers}")
            
            if user_channel:
                await user_channel.edit(name=f"Users: {users}")
                
        except Exception as e:
            print(f"Error updating stats: {e}")
        
        await asyncio.sleep(600) # Update every 10 minutes

# --- Event Handlers ---
@client.event
async def on_ready():
    await client.wait_until_ready()
    
    print("""
        \033[1;31m
 █████╗  ██╗  ██╗ ████████╗ ███████╗ ██╗   ██╗ ██╗  ██╗ ██╗
██╔══██╗ ██║ ██╔╝ ╚══██╔══╝ ██╔════╝ ██║   ██║ ██║ ██╔╝ ██║
███████║ █████╔╝     ██║    ███████╗ ██║   ██║ █████╔╝  ██║
██╔══██║ ██╔═██╗     ██║    ╚════██║ ██║   ██║ ██╔═██╗  ██║
██║  ██║ ██║  ██╗    ██║    ███████║ ╚██████╔╝ ██║  ██╗ ██║
╚═╝  ╚═╝ ╚═╝  ╚═╝    ╚═╝    ╚══════╝  ╚═════╝  ╚═╝  ╚═╝ ╚═╝
        \033[0m
       """)
    print("Loaded & Online!")
    print(f"Logged in as: {client.user}")
    print(f"Connected to: {len(client.guilds)} guilds")
    print(f"Connected to: {len(client.users)} users")

    # Sync application emojis on startup
    await run_sync(TOKEN)

    async def sync_commands():
        try:
            synced = await client.tree.sync()
            all_commands = list(client.commands)
            print(f"Synced Total {len(all_commands)} Client Commands and {len(synced)} Slash Commands")
        except Exception as e:
            print(f"Error syncing command tree: {e}")
        # Global sync can take up to an hour to reach clients. Copying the same
        # commands per guild makes them show up in the picker immediately.
        for guild in client.guilds:
            try:
                client.tree.copy_global_to(guild=guild)
                await client.tree.sync(guild=guild)
            except Exception as guild_error:
                print(f"Error syncing commands for {guild.name}: {guild_error}")

    client.loop.create_task(sync_commands())
    client.loop.create_task(update_stats())


@client.event
async def on_guild_join(guild: discord.Guild):
    # Log when the bot joins a server
    log_channel = client.get_channel(LOG_CHANNEL_ID)
    if log_channel:
        await log_channel.send(f"{BRAND_NAME} has been added to the server: **{guild.name}** (ID: `{guild.id}`)")

@client.event
async def on_command_completion(context: commands.Context) -> None:
    if context.author.id in OWNER_IDS:
        return

    full_command_name = context.command.qualified_name
    split = full_command_name.split("\n")
    executed_command = str(split[0])
    webhook_url = CMD_WEBHOOK_URL
    if not webhook_url:
        return  # command logging disabled (empty CMD_WEBHOOK_URL)

    async with aiohttp.ClientSession() as session:
        webhook = discord.Webhook.from_url(webhook_url, session=session)

        embed_color = 0xFF0000
        embed = discord.Embed(color=embed_color)
        avatar_url = context.author.display_avatar.url

        embed.set_author(name=f"Cmd Executed: {executed_command}", icon_url=avatar_url)
        embed.set_thumbnail(url=avatar_url)

        if context.guild is not None:
            embed.add_field(name="User", value=f"{context.author.mention} (`{context.author.id}`)", inline=False)
            embed.add_field(name="Server", value=f"{context.guild.name} (`{context.guild.id}`)", inline=False)
            embed.add_field(name="Channel", value=f"{context.channel.mention} (`{context.channel.id}`)", inline=False)
        else:
            embed.add_field(name="User (DM)", value=f"{context.author.mention} (`{context.author.id}`)", inline=False)
        
        embed.timestamp = discord.utils.utcnow()
        embed.set_footer(text=f"{BRAND_NAME} Development™ ❤️", icon_url=client.user.display_avatar.url)
        
        try:
            await webhook.send(embed=embed)
        except Exception as e:
            print(f'Command log webhook failed: {e}')


# --- Utility Commands ---
def _clock(seconds: float) -> str:
    minutes, seconds = divmod(max(0, int(seconds)), 60)
    return f"{minutes:02d}:{seconds:02d}"


@client.command(name='spotify', aliases=['sp'])
async def spotify(ctx: Context, user: discord.Member = None):
    """Shows what a member is listening to on Spotify, as a now-playing card."""
    user = user or ctx.author
    activity = next(
        (item for item in getattr(user, "activities", []) if isinstance(item, Spotify)), None
    )

    if not activity:
        return await ctx.send(
            embed=discord.Embed(
                description=(
                    f"**{user.display_name}** is not listening to Spotify right now.\n"
                    "They must have Spotify connected and **Display Spotify as your status** enabled."
                ),
                color=0xFF0000,
            )
        )

    # Spotify episodes expose the episode name in `album` and leave `title` empty.
    title = activity.title or activity.album or "Unknown track"
    artists = ", ".join(activity.artists) or "Unknown artist"

    total = elapsed = None
    if activity.start and activity.end:
        total = max(0, int((activity.end - activity.start).total_seconds()))
        elapsed = min(total, max(0, int((discord.utils.utcnow() - activity.start).total_seconds())))

    lines = [f"**{title}**", f"by **{artists}**"]
    if elapsed is not None and total:
        length = 16
        filled = min(length, round(length * elapsed / total)) if total else 0
        bar = "█" * filled + "░" * (length - filled)
        lines.append(f"`{_clock(elapsed)}` {bar} `{_clock(total)}`")
    if activity.album and activity.album != title:
        lines.append(f"💿 {activity.album}")

    embed = discord.Embed(
        title=f"🎧 {user.display_name} is listening to",
        description="\n".join(lines),
        color=0xFF0000,
    )
    if activity.album_cover_url:
        embed.set_thumbnail(url=activity.album_cover_url)
    embed.set_footer(text="Spotify · now playing", icon_url=user.display_avatar.url)

    view = None
    if activity.track_url:
        view = discord.ui.View()
        view.add_item(
            discord.ui.Button(
                label="Play on Spotify",
                emoji="▶️",
                style=discord.ButtonStyle.link,
                url=activity.track_url,
            )
        )

    await ctx.send(embed=embed, view=view)


@client.command(name='makeinvite', aliases=['createinvite', 'makeinv'])
@commands.is_owner()
async def make_invite(ctx: Context, guild_id: int = None):
    """Creates an invite for a specified server (owner only)."""
    if guild_id is None:
        return await ctx.send("Please provide a Guild ID.")
        
    guild = client.get_guild(guild_id)
    if not guild:
        return await ctx.send("Invalid Guild ID. I am not in that server.")

    if guild.system_channel and guild.system_channel.permissions_for(guild.me).create_instant_invite:
        try:
            invite = await guild.system_channel.create_invite(max_age=0, max_uses=0, unique=True, reason="Owner requested invite.")
            return await ctx.send(f"Invite for **{guild.name}**:\n{invite.url}")
        except Exception:
            pass

    for channel in guild.text_channels:
        if channel.permissions_for(guild.me).create_instant_invite:
            try:
                invite = await channel.create_invite(max_age=0, max_uses=0, unique=True, reason="Owner requested invite.")
                return await ctx.send(f"Invite for **{guild.name}** (from #{channel.name}):\n{invite.url}")
            except Exception:
                continue
                
    await ctx.send(f"I don't have 'Create Instant Invite' permission in any channel in **{guild.name}**.")


# --- Webhook Management Commands ---
@client.command(name='create_hook', aliases=['makehook'])
@commands.has_permissions(administrator=True)
async def create_hook(ctx: Context, *, name: str = None):
    """Creates a webhook in the current channel."""
    if name is None:
        return await ctx.send("Please provide a name for the webhook.")
    
    try:
        webhook = await ctx.channel.create_webhook(name=name, reason=f"Created by {ctx.author}")
        embed = discord.Embed(
            title=f"{SUCCESS} Webhook Created",
            description=f"A webhook named **{webhook.name}** was created.",
            color=0xFF0000
        )
        await ctx.author.send(f"Webhook URL for **{webhook.name}** in **{ctx.channel.name}**:\n||{webhook.url}||", embed=embed)
        await ctx.send("Webhook created. I've sent the URL to your DMs.")
    except discord.Forbidden:
        await ctx.send("I don't have permission to create webhooks here.")
    except Exception:
        await ctx.send(f"Webhook created: **{webhook.name}**\n||{webhook.url}||\n(I could not DM you the URL.)")


@client.command(name='delete_hook', aliases=['delhook'])
@commands.has_permissions(administrator=True)
async def delete_hook(ctx: Context, webhook_url: str = None):
    """Deletes a webhook using its URL."""
    if webhook_url is None:
        return await ctx.send("Please provide the webhook URL to delete.")

    try:
        async with aiohttp.ClientSession() as session:
            webhook = await discord.Webhook.from_url(webhook_url, session=session)
            await webhook.delete(reason=f"Deleted by {ctx.author}")
        await ctx.send(f"{SUCCESS} Webhook deleted successfully.")
    except (discord.NotFound, ValueError):
        await ctx.send(f"{ERROR} Webhook not found or URL is invalid.")


@client.command(name='list_hooks', aliases=['hooks'])
@commands.has_permissions(administrator=True)
async def list_hooks(ctx: Context):
    """Lists all webhooks in the current channel."""
    try:
        webhooks = await ctx.channel.webhooks()
        if not webhooks:
            return await ctx.send("No webhooks found in this channel.")

        embed = discord.Embed(title=f"Webhooks in #{ctx.channel.name}", color=0xFF0000)
        description = "\n".join([f"**Name:** {wh.name} | **ID:** `{wh.id}`" for wh in webhooks])
        embed.description = description
        await ctx.send(embed=embed)
    except discord.Forbidden:
        await ctx.send("I don't have permission to view webhooks in this channel.")


# --- Game Command ---
@client.command()
async def reaction(ctx: Context):
    """See how fast you can react to the correct emoji."""
    emojis = ["🍪", "🎉", "🧋", "🍒", "🍑", "💸", "🌙", "💕"]
    correct_emoji = random.choice(emojis)
    random.shuffle(emojis)
    
    embed = discord.Embed(
        title="Reaction Test",
        description="I will show an emoji in a few seconds. Get ready to click it!",
        color=0xFF0000
    )
    message = await ctx.send(embed=embed)
    
    for emoji in emojis:
        await message.add_reaction(emoji)
        
    await asyncio.sleep(random.uniform(2.0, 7.0))
    
    embed.description = f"**GET THE {correct_emoji} EMOJI!**"
    await message.edit(embed=embed)
    start_time = time.time()

    def check(reaction, user):
        return (
            reaction.message.id == message.id
            and str(reaction.emoji) == correct_emoji
            and user == ctx.author
        )

    try:
        reaction, user = await client.wait_for("reaction_add", timeout=15.0, check=check)
        end_time = time.time()
        reaction_time = end_time - start_time
        
        embed.description = f"{user.mention} got the {correct_emoji} in **{reaction_time:.2f} seconds**!"
        await message.edit(embed=embed)
    except asyncio.TimeoutError:
        embed.description = "Timeout! You were too slow."
        await message.edit(embed=embed)


# ---API Server for Dashboard Backend ---
import uvicorn
from api.server import create_app
from api.dependencies import set_bot

fastapi_app = create_app()
fastapi_app.state.bot = client
set_bot(client)

API_ENABLED = os.getenv("API_ENABLED", "true").strip().lower() == "true"
API_PORT = int(os.getenv("API_PORT", "8000"))

def run_api():
    uvicorn.run(fastapi_app, host='0.0.0.0', port=API_PORT, log_level="warning")

def keep_alive():
    if not API_ENABLED:
        print(f"\033[33m◈ API Server: Disabled via API_ENABLED=false\033[0m")
        return
    print(f"\033[32m◈ API Server: Starting on port {API_PORT}\033[0m")
    server = Thread(target=run_api, daemon=True)
    server.start()

keep_alive()

# --- Cloudflare Tunnel (HTTPS for API) ---
from utils.tunnel import start_tunnel
start_tunnel()

# --- Main Bot Execution ---
def _log_crash(text: str) -> None:
    try:
        os.makedirs("logs", exist_ok=True)
        with open("logs/crash.log", "a", encoding="utf-8") as fh:
            fh.write(f"[{datetime.datetime.now():%Y-%m-%d %H:%M:%S}]\n{text}\n\n")
    except Exception:
        pass


async def main():
    attempt = 0
    while True:
        attempt += 1
        try:
            async with client:
                if attempt == 1:
                    os.system("clear")
                    await client.load_extension("jishaku")
                await client.start(TOKEN)
            # start() only returns when the bot was closed on purpose
            return
        except (KeyboardInterrupt, SystemExit):
            return
        except Exception as error:
            import traceback as _tb
            _log_crash(_tb.format_exc())
            wait_time = min(5 * attempt, 60)
            print(f"\033[31m◈ Crashed ({type(error).__name__}: {error}) — restarting in {wait_time}s\033[0m")
            traceback.print_exc()
            await asyncio.sleep(wait_time)


if __name__ == "__main__":
    import datetime
    import traceback
    import faulthandler
    import sys
    if not TOKEN:
        print("\033[31m◈ TOKEN is missing. Set it in Railway → Variables (or bot/.env) and redeploy.\033[0m")
        _log_crash("TOKEN is missing — refusing to start.")
        sys.exit(1)
    try:
        os.makedirs("logs", exist_ok=True)
        _crash_file = open("logs/crash.log", "a", encoding="utf-8")
        faulthandler.enable(file=_crash_file)
    except Exception:
        pass
    asyncio.run(main())
