import discord
from discord.ext import commands
import os
from dotenv import load_dotenv
from datetime import datetime
import asyncio
import json

# ── AUDIOOP SHIM FOR PYTHON 3.13 ──
try:
    import audioop
except ImportError:
    import sys
    try:
        import audioop_lts
        sys.modules['audioop'] = audioop_lts
    except ImportError:
        pass

# Load environment variables
load_dotenv()

TOKEN = os.getenv('DISCORD_TOKEN')
CATEGORY_ID = int(os.getenv('CATEGORY_ID', 0))
STAFF_ROLE_ID = int(os.getenv('STAFF_ROLE_ID', 0))
VOUCH_CHANNEL_ID = int(os.getenv('VOUCH_CHANNEL_ID', 0))

CONFIG_FILE = "config.json"

def load_config():
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, "r") as f:
            return json.load(f)
    return {"VOUCHES": {}}

def save_config(config):
    with open(CONFIG_FILE, "w") as f:
        json.dump(config, f, indent=4)

# ══════════════════════════════════════════════
#  TICKET SYSTEM UI
# ══════════════════════════════════════════════

class TicketControlView(discord.ui.View):
    def __init__(self, creator_id: int, game: str):
        super().__init__(timeout=None)
        self.creator_id = creator_id
        self.game = game

    @discord.ui.button(label="⭐ Vouch Staff", style=discord.ButtonStyle.success, custom_id="vouch_button", emoji="⭐")
    async def vouch_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        # Find who to vouch for (everyone who chatted except the voucher and bots)
        participants = set()
        async for message in interaction.channel.history(limit=100):
            if not message.author.bot and message.author.id != interaction.user.id:
                participants.add(message.author)

        if not participants:
            await interaction.response.send_message("⚠️ No other people found in the chat to vouch for!", ephemeral=True)
            return

        config = load_config()
        vouches_data = config.get("VOUCHES", {})
        results = []

        for p in participants:
            p_id = str(p.id)
            new_count = vouches_data.get(p_id, 0) + 1
            vouches_data[p_id] = new_count
            results.append(f"⭐ **{p.name}**: {new_count} total vouches")

        config["VOUCHES"] = vouches_data
        save_config(config)

        # Log to vouch channel
        v_chan_id = int(os.getenv('VOUCH_CHANNEL_ID', 0))
        if v_chan_id != 0:
            vouch_channel = interaction.guild.get_channel(v_chan_id)
            if vouch_channel:
                log_embed = discord.Embed(
                    title="🌟 New Ticket Vouch!",
                    description=f"**{interaction.user.name}** vouched for helpers in {interaction.channel.mention}",
                    color=0xF1C40F,
                    timestamp=datetime.now()
                )
                log_embed.add_field(name="Vouched Users", value="\n".join(results), inline=False)
                log_embed.set_footer(text="Paradox Bot 💜 | Vouch System")
                await vouch_channel.send(embed=log_embed)

        await interaction.response.send_message(f"✅ Vouched successfully!\n" + "\n".join(results), ephemeral=False)
        button.disabled = True
        await interaction.edit_original_response(view=self)

    @discord.ui.button(label="🔒 Close Ticket", style=discord.ButtonStyle.danger, custom_id="close_button", emoji="🔒")
    async def close_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message("🚨 **Closing ticket thread in 5 seconds...**")
        await asyncio.sleep(5)
        try:
            await interaction.channel.delete()
        except:
            pass

class ParadoxTicketView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.select(
        custom_id="paradox_selector",
        placeholder="Select a game to start your ticket!",
        options=[
            discord.SelectOption(label="Anime Last Stand (ALS)", emoji="⚔️", value="ALS"),
            discord.SelectOption(label="Anime Vanguards (AV)", emoji="🛡️", value="AV"),
            discord.SelectOption(label="All Star Tower Defense (ASTD)", emoji="⭐", value="ASTD"),
            discord.SelectOption(label="Universal Tower Defense (UTD)", emoji="🌍", value="UTD"),
            discord.SelectOption(label="Anime Guardians (AG)", emoji="👻", value="AG"),
            discord.SelectOption(label="Anime Crusaders (AC)", emoji="🗡️", value="AC"),
            discord.SelectOption(label="Bizarre Lineage (BL)", emoji="💫", value="BL"),
            discord.SelectOption(label="Sailor Piece (SP)", emoji="⛵", value="SP"),
            discord.SelectOption(label="Anime Rangers X (ARX)", emoji="🔥", value="ARX"),
            discord.SelectOption(label="Anime Overload (AOL)", emoji="👑", value="AOL"),
        ]
    )
    async def callback(self, interaction: discord.Interaction, select: discord.ui.Select):
        guild = interaction.guild
        user = interaction.user
        
        # Get category from env OR config (if we added it later)
        cat_id = CATEGORY_ID
        category = guild.get_channel(cat_id)

        if not category:
            await interaction.response.send_message("❌ Category not found. Contact Admin.", ephemeral=True)
            return

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(read_messages=False),
            user: discord.PermissionOverwrite(read_messages=True, send_messages=True),
            guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True)
        }

        s_role_id = STAFF_ROLE_ID
        staff_role = guild.get_role(s_role_id)
        if staff_role:
            overwrites[staff_role] = discord.PermissionOverwrite(read_messages=True, send_messages=True)

        channel = await guild.create_text_channel(
            name=f"carry-{select.values[0].lower()}-{user.name}",
            category=category,
            overwrites=overwrites
        )

        await interaction.response.send_message(f"✅ Ticket created: {channel.mention}", ephemeral=True)

        embed = discord.Embed(
            title="⚔️ PARADOX | Carry Service",
            color=0x7289DA,
            description=f"Welcome {user.mention}! A professional booster will help you shortly.\nReact with ⭐ to vouch when complete!"
        )
        embed.add_field(name="🎮 Game", value=select.values[0], inline=True)
        embed.add_field(name="⏱️ Status", value="🟢 Awaiting Booster", inline=True)
        embed.set_footer(text="Paradox Bot 💜 Quality Carries")
        
        await channel.send(embed=embed, view=TicketControlView(user.id, select.values[0]))

# ══════════════════════════════════════════════
#  BOT CLASS
# ══════════════════════════════════════════════

class ParadoxBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        intents.members = True
        super().__init__(command_prefix="!", intents=intents, help_command=None)

    async def setup_hook(self):
        self.add_view(ParadoxTicketView())
        self.add_view(TicketControlView(0, ""))

    async def on_ready(self):
        print(f"✅ Bot logged in as {self.user}")
        activity = discord.Activity(type=discord.ActivityType.watching, name="!help | Paradox Bot 💜")
        await self.change_presence(activity=activity)

bot = ParadoxBot()

# ══════════════════════════════════════════════
#  COMMANDS
# ══════════════════════════════════════════════

@bot.command()
async def help(ctx):
    """Custom help command"""
    embed = discord.Embed(
        title="💜 Paradox Bot Help Menu",
        description="Here are the available commands:",
        color=0x9B59B6,
        timestamp=datetime.now()
    )
    
    embed.add_field(
        name="⭐ Vouch System",
        value=(
            f"`!vouches` - Check your own vouch count\n"
            f"`!vouches @user` - Check someone's vouch count\n"
            "*Vouches are given by clicking the ⭐ button in tickets.*"
        ),
        inline=False
    )
    
    embed.add_field(
        name="🎟️ Ticket System",
        value=(
            f"`!setup` - (Admin) Create the ticket dropdown\n"
            "*Tickets are private channels for carry services.*"
        ),
        inline=False
    )
    
    embed.set_footer(text="Paradox Bot 💜 | Vouch System")
    await ctx.send(embed=embed)

@bot.command()
@commands.has_permissions(administrator=True)
async def setup(ctx):
    """Creates the ticket system embed"""
    if CATEGORY_ID == 0:
        await ctx.send("❌ CATEGORY_ID not set in Railway variables.")
        return

    embed = discord.Embed(
        title="🎮 PARADOX | Carry Requests",
        description="Select a game below to request a professional carry.",
        color=0x7289DA
    )
    embed.add_field(name="🎯 FREE SERVICE", value="Professional boosters earn reputation through customer vouches.", inline=False)
    embed.set_footer(text="Select your game below to get started!")
    
    await ctx.send(embed=embed, view=ParadoxTicketView())

@bot.command()
async def vouches(ctx, member: discord.Member = None):
    """Check vouches for a user"""
    member = member or ctx.author
    config = load_config()
    vouch_count = config.get("VOUCHES", {}).get(str(member.id), 0)
    
    embed = discord.Embed(
        title=f"⭐ Vouch Profile: {member.name}",
        description=f"Total vouches earned: **{vouch_count}** ⭐",
        color=0xF1C40F,
        timestamp=datetime.now()
    )
    embed.set_thumbnail(url=member.display_avatar.url)
    embed.set_footer(text="Paradox Bot 💜 | Total Vouches")
    await ctx.send(embed=embed)

if __name__ == "__main__":
    if not TOKEN:
        print("❌ TOKEN not found!")
    else:
        bot.run(TOKEN)
