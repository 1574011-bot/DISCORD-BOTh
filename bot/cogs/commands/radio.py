# ╔══════════════════════════════════════════════════════════════════╗
# ║                                                                  ║
# ║   UND — All In One                                               ║
# ║                                                                  ║
# ║                                                                  ║
# ║   © 2026 KURAPIKA — All Rights Reserved                          ║
# ║   Built & owned by Kurapika                                      ║
# ╚══════════════════════════════════════════════════════════════════╝

"""Lavalink-free voice player: internet radio + direct audio streams.

Lavalink (and YouTube in general) is unreliable from a datacenter host:
YouTube answers "Sign in to confirm you're not a bot" to most playback
requests coming from Railway/Hetzner/AWS IPs. Direct audio streams do not
have that problem, so this cog keeps voice music working with nothing but
ffmpeg, which is already installed in the Docker image.

Commands
    >radio                     list the stations
    >radio play <station>      join your voice channel and start a station
    >stream <url>              play any direct audio URL (or upload a file)
    >radio pause|resume|stop   playback controls
    >radio volume <0-100>      output volume
    >radio now                 what is playing
    >radio leave               disconnect
"""

from __future__ import annotations

import logging
import time
from typing import Optional

import discord
from discord.ext import commands

from utils.Tools import blacklist_check, ignore_check
from utils.emoji import CROSS, TICK

log = logging.getLogger("akatsuki.radio")

COLOR = 0xFF0000

# name -> (stream url, human description)
STATIONS: dict[str, tuple[str, str]] = {
    "lofi": ("https://ice1.somafm.com/fluid-128-mp3", "SomaFM Fluid — lofi / future soul"),
    "groove": ("https://ice1.somafm.com/groovesalad-256-mp3", "SomaFM Groove Salad — chillout"),
    "drone": ("https://ice1.somafm.com/dronezone-256-mp3", "SomaFM Drone Zone — ambient"),
    "indie": ("https://ice1.somafm.com/indiepop-128-mp3", "SomaFM Indie Pop Rocks — indie"),
    "jazz": ("https://ice1.somafm.com/sonicuniverse-128-mp3", "SomaFM Sonic Universe — jazz"),
    "lounge": ("https://ice1.somafm.com/secretagent-128-mp3", "SomaFM Secret Agent — lounge"),
    "paradise": ("https://stream.radioparadise.com/mp3-192", "Radio Paradise — eclectic rock"),
}

ALIASES = {
    "chill": "lofi",
    "chillout": "groove",
    "ambient": "drone",
    "sleep": "drone",
    "rock": "paradise",
    "radio": "paradise",
}

FFMPEG_BEFORE = (
    "-hide_banner -loglevel error -nostdin "
    "-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5"
)


def _error(text: str) -> discord.Embed:
    return discord.Embed(description=f"{CROSS} {text}", color=COLOR)


class GuildPlayer:
    """Everything needed to keep one guild's native stream alive."""

    def __init__(self) -> None:
        self.voice: Optional[discord.VoiceClient] = None
        self.source = None
        self.label: Optional[str] = None
        self.url: Optional[str] = None
        self.volume = 0.5
        self.started_at: Optional[float] = None


class Radio(commands.Cog):
    """Internet radio and direct streams without Lavalink."""

    def __init__(self, bot) -> None:
        self.bot = bot
        self.players: dict[int, GuildPlayer] = {}

    # ── helpers ──────────────────────────────────────────────────────────────

    def _player(self, guild_id: int) -> GuildPlayer:
        return self.players.setdefault(guild_id, GuildPlayer())

    async def _ensure_voice(self, ctx: commands.Context, player: GuildPlayer):
        channel = ctx.author.voice.channel
        if player.voice and player.voice.is_connected():
            if player.voice.channel_id != channel.id:
                await player.voice.move_to(channel)
        else:
            player.voice = await channel.connect(self_deaf=True, timeout=20)
        return player.voice

    async def _start(self, ctx: commands.Context, player: GuildPlayer, label: str, url: str) -> None:
        if not ctx.author.voice or not ctx.author.voice.channel:
            return await ctx.send(embed=_error("You need to be in a voice channel first."))

        try:
            voice = await self._ensure_voice(ctx, player)
        except discord.ClientException as exc:
            return await ctx.send(embed=_error(f"Could not join the voice channel: `{exc}`"))
        except TimeoutError:
            return await ctx.send(embed=_error("Joining the voice channel timed out — try again."))

        if voice.is_playing() or voice.is_paused():
            voice.stop()

        try:
            source = discord.PCMVolumeTransformer(
                discord.FFmpegPCMAudio(url, before_options=FFMPEG_BEFORE, options="-vn"),
                volume=player.volume,
            )
        except Exception as exc:  # ffmpeg missing, bad URL, …
            log.warning("radio: could not build source for %s: %s", url, exc)
            return await ctx.send(embed=_error(f"Could not start the stream: `{exc}`"))

        def _after(error: Optional[Exception]) -> None:
            if error:
                log.warning("radio: stream %s stopped: %s", url, error)

        voice.play(source, after=_after)
        player.source = source
        player.label = label
        player.url = url
        player.started_at = time.time()

        await ctx.send(
            embed=discord.Embed(
                description=f"{TICK} Playing **{label}** in {voice.channel.mention}\n`{url}`",
                color=COLOR,
            )
        )

    # ── commands ─────────────────────────────────────────────────────────────

    @commands.group(name="radio", invoke_without_command=True, aliases=["stations"])
    @blacklist_check()
    @ignore_check()
    async def radio(self, ctx: commands.Context):
        """List the built-in internet radio stations."""
        embed = discord.Embed(
            title="📻 Radio — no Lavalink, no API key",
            description=(
                "`>radio play <station>` to start · `>stream <url>` for a direct link\n"
                "Controls: `>radio pause`, `resume`, `stop`, `volume`, `now`, `leave`"
            ),
            color=COLOR,
        )
        for name, (_, description) in STATIONS.items():
            embed.add_field(name=f"`{name}`", value=description, inline=True)
        embed.set_footer(text="Akatsuki · internet radio")
        await ctx.send(embed=embed)

    @radio.command(name="play", aliases=["p"])
    @blacklist_check()
    @ignore_check()
    @commands.guild_only()
    async def radio_play(self, ctx: commands.Context, station: str):
        """Start a station (lofi, groove, drone, indie, jazz, lounge, paradise)."""
        key = ALIASES.get(station.lower(), station.lower())
        if key not in STATIONS:
            options = ", ".join(f"`{name}`" for name in STATIONS)
            return await ctx.send(embed=_error(f"Unknown station **{station}**. Pick one of: {options}"))
        url, description = STATIONS[key]
        await self._start(ctx, self._player(ctx.guild.id), f"{key} · {description}", url)

    @radio.command(name="pause")
    @blacklist_check()
    @ignore_check()
    @commands.guild_only()
    async def radio_pause(self, ctx: commands.Context):
        """Pause the current stream."""
        player = self.players.get(ctx.guild.id)
        if not player or not player.voice or not player.voice.is_playing():
            return await ctx.send(embed=_error("Nothing is playing right now."))
        player.voice.pause()
        await ctx.send(embed=discord.Embed(description=f"{TICK} Paused **{player.label}**.", color=COLOR))

    @radio.command(name="resume")
    @blacklist_check()
    @ignore_check()
    @commands.guild_only()
    async def radio_resume(self, ctx: commands.Context):
        """Resume a paused stream."""
        player = self.players.get(ctx.guild.id)
        if not player or not player.voice or not player.voice.is_paused():
            return await ctx.send(embed=_error("Nothing is paused right now."))
        player.voice.resume()
        await ctx.send(embed=discord.Embed(description=f"{TICK} Resumed **{player.label}**.", color=COLOR))

    @radio.command(name="stop")
    @blacklist_check()
    @ignore_check()
    @commands.guild_only()
    async def radio_stop(self, ctx: commands.Context):
        """Stop the stream but stay in the channel."""
        player = self.players.get(ctx.guild.id)
        if not player or not player.voice or not (player.voice.is_playing() or player.voice.is_paused()):
            return await ctx.send(embed=_error("Nothing is playing right now."))
        player.voice.stop()
        player.label = None
        player.url = None
        player.source = None
        await ctx.send(embed=discord.Embed(description=f"{TICK} Stream stopped.", color=COLOR))

    @radio.command(name="leave", aliases=["disconnect", "dc"])
    @blacklist_check()
    @ignore_check()
    @commands.guild_only()
    async def radio_leave(self, ctx: commands.Context):
        """Disconnect the bot from voice."""
        player = self.players.pop(ctx.guild.id, None)
        if not player or not player.voice or not player.voice.is_connected():
            return await ctx.send(embed=_error("I am not in a voice channel."))
        await player.voice.disconnect(force=True)
        await ctx.send(embed=discord.Embed(description=f"{TICK} Disconnected.", color=COLOR))

    @radio.command(name="volume", aliases=["vol"])
    @blacklist_check()
    @ignore_check()
    @commands.guild_only()
    async def radio_volume(self, ctx: commands.Context, level: int):
        """Set the volume (0-100)."""
        if not 0 <= level <= 100:
            return await ctx.send(embed=_error("Volume must be between **0** and **100**."))
        player = self._player(ctx.guild.id)
        player.volume = level / 100
        if player.source is not None:
            player.source.volume = player.volume
        await ctx.send(embed=discord.Embed(description=f"{TICK} Volume set to **{level}%**.", color=COLOR))

    @radio.command(name="now", aliases=["playing"])
    @blacklist_check()
    @ignore_check()
    @commands.guild_only()
    async def radio_now(self, ctx: commands.Context):
        """Show what is currently playing."""
        player = self.players.get(ctx.guild.id)
        if not player or not player.voice or not (player.voice.is_playing() or player.voice.is_paused()):
            return await ctx.send(embed=_error("Nothing is playing right now."))
        state = "paused" if player.voice.is_paused() else "playing"
        minutes, seconds = divmod(int(time.time() - (player.started_at or time.time())), 60)
        embed = discord.Embed(
            title="📻 Now playing",
            description=(
                f"**{player.label}**\n"
                f"Channel: {player.voice.channel.mention}\n"
                f"State: {state} · uptime `{minutes:02d}:{seconds:02d}` · volume `{int(player.volume * 100)}%`"
            ),
            color=COLOR,
        )
        await ctx.send(embed=embed)

    @commands.command(name="stream", aliases=["playurl", "radio-url"])
    @blacklist_check()
    @ignore_check()
    @commands.guild_only()
    async def stream(self, ctx: commands.Context, url: Optional[str] = None):
        """Play a direct audio URL (mp3/aac/ogg/m3u8) or an uploaded audio file."""
        if not url and ctx.message.attachments:
            url = ctx.message.attachments[0].url
        if not url or not url.lower().startswith(("http://", "https://")):
            return await ctx.send(
                embed=_error(
                    "Give me a direct audio URL (`https://…mp3`) or attach an audio file.\n"
                    "YouTube/Spotify links need Lavalink — use `>radio` instead."
                )
            )
        label = "direct stream"
        try:
            label = f"direct stream · {discord.utils.escape_markdown(url.split('/')[2])}"
        except IndexError:
            pass
        await self._start(ctx, self._player(ctx.guild.id), label, url)

    # ── listeners ────────────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_voice_state_update(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ) -> None:
        # Someone else disconnected the bot: forget the stale player.
        if self.bot.user and member.id == self.bot.user.id and after.channel is None:
            self.players.pop(member.guild.id, None)


async def setup(bot) -> None:
    await bot.add_cog(Radio(bot))
