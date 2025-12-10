import discord
from discord.ext import commands
from discord import app_commands
import os
import json
import asyncio
from datetime import datetime
from typing import Optional
from flask import Flask
from threading import Thread

# Flask app for keeping Replit alive
app = Flask('')

@app.route('/')
def home():
    return """
    <html>
        <head>
            <title>Discord Message Forwarder</title>
            <style>
                body { font-family: Arial, sans-serif; text-align: center; padding: 50px; }
                .container { max-width: 600px; margin: 0 auto; }
                .button { 
                    background-color: #5865F2; 
                    color: white; 
                    padding: 15px 30px; 
                    text-decoration: none; 
                    border-radius: 5px; 
                    display: inline-block;
                    margin: 10px;
                }
            </style>
        </head>
        <body>
            <div class="container">
                <h1>🤖 Discord Message Forwarder</h1>
                <p>Bot is online and running!</p>
                <p>Add this bot to your server:</p>
                <a href="https://discord.com/api/oauth2/authorize?client_id=YOUR_CLIENT_ID&permissions=268437504&scope=bot%20applications.commands" 
                   class="button" target="_blank">Add to Discord</a>
                <p>Replace YOUR_CLIENT_ID with your bot's actual client ID</p>
            </div>
        </body>
    </html>
    """

def run():
    app.run(host='0.0.0.0', port=8080)

def keep_alive():
    t = Thread(target=run)
    t.start()

# Bot setup
intents = discord.Intents.default()
intents.message_content = True
intents.guilds = True
intents.members = True

bot = commands.Bot(command_prefix='!', intents=intents)
tree = app_commands.CommandTree(bot)

# Configuration file path
CONFIG_FILE = 'config.json'

def load_config():
    """Load configuration from file"""
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, 'r') as f:
            return json.load(f)
    return {"forwarding_rules": []}

def save_config(config):
    """Save configuration to file"""
    with open(CONFIG_FILE, 'w') as f:
        json.dump(config, f, indent=4)

class SetupView(discord.ui.View):
    """Interactive view for setting up forwarding"""
    
    def __init__(self, user_id):
        super().__init__(timeout=300)  # 5 minutes timeout
        self.user_id = user_id
        self.source_channel = None
        self.dest_channel = None
        self.step = 0

@bot.event
async def on_ready():
    print(f'✅ {bot.user} is online!')
    print(f'🌐 Serving {len(bot.guilds)} servers')
    
    # Sync slash commands
    try:
        synced = await tree.sync()
        print(f"✅ Synced {len(synced)} slash commands")
    except Exception as e:
        print(f"❌ Error syncing commands: {e}")
    
    # Set bot status
    await bot.change_presence(
        activity=discord.Activity(
            type=discord.ActivityType.watching,
            name="your messages | /setup"
        )
    )
    
    # Display invite link
    print(f"\n📋 Invite Link:")
    print(f"https://discord.com/api/oauth2/authorize?client_id={bot.user.id}&permissions=268437504&scope=bot%20applications.commands")

@bot.event
async def on_message(message):
    if message.author.bot:
        return
    
    # Process commands
    await bot.process_commands(message)
    
    # Forward messages
    config = load_config()
    
    for rule in config["forwarding_rules"]:
        try:
            source_id = int(rule["source_channel"])
            dest_id = int(rule["destination_channel"])
            
            if message.channel.id == source_id:
                dest_channel = bot.get_channel(dest_id)
                if dest_channel:
                    await forward_message(message, dest_channel, rule.get("webhook", False))
                    
        except Exception as e:
            print(f"Error forwarding message: {e}")
            continue

async def forward_message(message, dest_channel, use_webhook=False):
    """Forward a message to another channel"""
    try:
        if use_webhook:
            # Try to use webhook for better appearance
            webhooks = await dest_channel.webhooks()
            webhook = None
            
            # Find existing webhook
            for wh in webhooks:
                if wh.name == f"ForwardBot-{message.guild.id}":
                    webhook = wh
                    break
            
            # Create new webhook if not found
            if not webhook:
                webhook = await dest_channel.create_webhook(
                    name=f"ForwardBot-{message.guild.id}",
                    reason="Created for message forwarding"
                )
            
            # Prepare files
            files = []
            for attachment in message.attachments:
                try:
                    file = await attachment.to_file()
                    files.append(file)
                except:
                    pass
            
            # Send via webhook
            await webhook.send(
                content=message.content[:2000] if message.content else None,
                username=f"{message.author.display_name}",
                avatar_url=message.author.avatar.url if message.author.avatar else message.author.default_avatar.url,
                files=files if files else None,
                embeds=message.embeds,
                suppress_embeds=False
            )
            
        else:
            # Use embed method
            embed = discord.Embed(
                description=message.content[:4096] if message.content else "*No content*",
                color=discord.Color.blue(),
                timestamp=datetime.utcnow()
            )
            
            embed.set_author(
                name=f"{message.author.display_name} ({message.author.name}#{message.author.discriminator})",
                icon_url=message.author.avatar.url if message.author.avatar else message.author.default_avatar.url
            )
            
            # Add attachments
            if message.attachments:
                attachment_text = ""
                for attachment in message.attachments[:5]:  # Limit to 5 attachments
                    attachment_text += f"🔗 [{attachment.filename}]({attachment.url})\n"
                if attachment_text:
                    embed.add_field(name="Attachments", value=attachment_text, inline=False)
            
            # Add channel and server info
            embed.add_field(name="📌 Channel", value=f"{message.channel.mention}", inline=True)
            embed.add_field(name="🏠 Server", value=f"{message.guild.name}", inline=True)
            
            # Add jump link
            embed.add_field(name="🔗 Original Message", value=f"[Click to jump]({message.jump_url})", inline=False)
            
            await dest_channel.send(embed=embed)
            
            # Send attachments that couldn't be embedded
            if len(message.attachments) > 5:
                extra_attachments = message.attachments[5:]
                await dest_channel.send(f"*Plus {len(extra_attachments)} more attachments...*")
            
    except Exception as e:
        print(f"Error in forward_message: {e}")
        try:
            # Fallback method
            await dest_channel.send(
                f"**From {message.author.display_name} in #{message.channel.name}:**\n"
                f"{message.content[:1900]}"
            )
        except:
            pass

# Slash Commands
@tree.command(name="setup", description="Setup message forwarding between channels")
@app_commands.default_permissions(administrator=True)
async def setup_command(interaction: discord.Interaction):
    """Interactive setup command"""
    embed = discord.Embed(
        title="🔧 Message Forwarding Setup",
        description="I'll guide you through setting up message forwarding!",
        color=discord.Color.blue()
    )
    
    embed.add_field(
        name="Step 1: Select Source Channel",
        value="Use the button below to select the channel you want to forward FROM",
        inline=False
    )
    
    embed.add_field(
        name="Step 2: Select Destination Channel",
        value="Then select the channel you want to forward TO",
        inline=False
    )
    
    embed.add_field(
        name="Step 3: Confirm Setup",
        value="Review and confirm your settings",
        inline=False
    )
    
    view = ChannelSelectView(interaction.user.id)
    await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

class ChannelSelectView(discord.ui.View):
    def __init__(self, user_id):
        super().__init__(timeout=180)
        self.user_id = user_id
        self.source_channel = None
        self.dest_channel = None
        self.step = 0

    @discord.ui.select(cls=discord.ui.ChannelSelect, channel_types=[discord.ChannelType.text], 
                      placeholder="Select source channel (FROM)...", min_values=1, max_values=1)
    async def select_source(self, interaction: discord.Interaction, select: discord.ui.ChannelSelect):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("❌ This is not your setup session!", ephemeral=True)
            return
        
        self.source_channel = select.values[0]
        self.step = 1
        
        embed = discord.Embed(
            title="✅ Source Channel Selected",
            description=f"Now select the destination channel where messages should be forwarded TO",
            color=discord.Color.green()
        )
        embed.add_field(name="Source Channel", value=f"{self.source_channel.mention}", inline=False)
        
        # Update select menu for destination
        self.select_source.placeholder = f"FROM: {self.source_channel.name}"
        self.select_source.disabled = True
        
        # Add destination select
        self.add_item(DestinationSelect(self.source_channel))
        
        await interaction.response.edit_message(embed=embed, view=self)

class DestinationSelect(discord.ui.ChannelSelect):
    def __init__(self, source_channel):
        super().__init__(
            placeholder="Select destination channel (TO)...",
            channel_types=[discord.ChannelType.text],
            min_values=1,
            max_values=1
        )
        self.source_channel = source_channel

    async def callback(self, interaction: discord.Interaction):
        view = self.view
        view.dest_channel = self.values[0]
        view.step = 2
        
        embed = discord.Embed(
            title="🎯 Forwarding Setup",
            description="Review your settings below:",
            color=discord.Color.blue()
        )
        
        embed.add_field(
            name="📤 Source (FROM)",
            value=f"{self.source_channel.mention}\n`{self.source_channel.id}`",
            inline=True
        )
        
        embed.add_field(
            name="📥 Destination (TO)",
            value=f"{view.dest_channel.mention}\n`{view.dest_channel.id}`",
            inline=True
        )
        
        # Clear existing items and add confirm buttons
        view.clear_items()
        view.add_item(ConfirmButton(self.source_channel, view.dest_channel))
        view.add_item(CancelButton())
        
        await interaction.response.edit_message(embed=embed, view=view)

class ConfirmButton(discord.ui.Button):
    def __init__(self, source_channel, dest_channel):
        super().__init__(label="✅ Confirm Setup", style=discord.ButtonStyle.green)
        self.source_channel = source_channel
        self.dest_channel = dest_channel

    async def callback(self, interaction: discord.Interaction):
        # Save to config
        config = load_config()
        
        # Check if rule already exists
        for rule in config["forwarding_rules"]:
            if int(rule["source_channel"]) == self.source_channel.id:
                embed = discord.Embed(
                    title="⚠️ Rule Already Exists",
                    description=f"Forwarding from {self.source_channel.mention} is already set up!",
                    color=discord.Color.orange()
                )
                await interaction.response.edit_message(embed=embed, view=None)
                return
        
        # Add new rule
        new_rule = {
            "source_channel": str(self.source_channel.id),
            "destination_channel": str(self.dest_channel.id),
            "server_id": str(interaction.guild_id),
            "created_at": datetime.utcnow().isoformat(),
            "created_by": str(interaction.user.id),
            "webhook": True  # Default to using webhooks
        }
        
        config["forwarding_rules"].append(new_rule)
        save_config(config)
        
        embed = discord.Embed(
            title="✅ Forwarding Setup Complete!",
            description=f"Messages from {self.source_channel.mention} will now be forwarded to {self.dest_channel.mention}",
            color=discord.Color.green()
        )
        
        embed.add_field(
            name="Source Channel",
            value=f"{self.source_channel.mention}\n`{self.source_channel.id}`",
            inline=True
        )
        
        embed.add_field(
            name="Destination Channel",
            value=f"{self.dest_channel.mention}\n`{self.dest_channel.id}`",
            inline=True
        )
        
        embed.set_footer(text="Messages will start forwarding immediately!")
        
        await interaction.response.edit_message(embed=embed, view=None)

class CancelButton(discord.ui.Button):
    def __init__(self):
        super().__init__(label="❌ Cancel", style=discord.ButtonStyle.red)

    async def callback(self, interaction: discord.Interaction):
        embed = discord.Embed(
            title="❌ Setup Cancelled",
            description="Forwarding setup has been cancelled.",
            color=discord.Color.red()
        )
        await interaction.response.edit_message(embed=embed, view=None)

@tree.command(name="quick_setup", description="Quick setup with channel IDs")
@app_commands.describe(
    source_channel_id="The channel ID to forward FROM",
    dest_channel_id="The channel ID to forward TO"
)
@app_commands.default_permissions(administrator=True)
async def quick_setup(interaction: discord.Interaction, source_channel_id: str, dest_channel_id: str):
    """Quick setup using channel IDs"""
    try:
        source_id = int(source_channel_id)
        dest_id = int(dest_channel_id)
        
        source_channel = bot.get_channel(source_id)
        dest_channel = bot.get_channel(dest_id)
        
        if not source_channel:
            await interaction.response.send_message(
                f"❌ Source channel with ID `{source_channel_id}` not found!",
                ephemeral=True
            )
            return
            
        if not dest_channel:
            await interaction.response.send_message(
                f"❌ Destination channel with ID `{dest_channel_id}` not found!",
                ephemeral=True
            )
            return
        
        # Save to config
        config = load_config()
        
        # Check if rule already exists
        for rule in config["forwarding_rules"]:
            if int(rule["source_channel"]) == source_id:
                await interaction.response.send_message(
                    f"⚠️ Forwarding from {source_channel.mention} is already set up!",
                    ephemeral=True
                )
                return
        
        # Add new rule
        new_rule = {
            "source_channel": str(source_id),
            "destination_channel": str(dest_id),
            "server_id": str(interaction.guild_id),
            "created_at": datetime.utcnow().isoformat(),
            "created_by": str(interaction.user.id),
            "webhook": True
        }
        
        config["forwarding_rules"].append(new_rule)
        save_config(config)
        
        embed = discord.Embed(
            title="✅ Quick Setup Complete!",
            description=f"Messages from {source_channel.mention} will now be forwarded to {dest_channel.mention}",
            color=discord.Color.green()
        )
        
        await interaction.response.send_message(embed=embed)
        
    except ValueError:
        await interaction.response.send_message(
            "❌ Invalid channel IDs! Please provide valid numeric IDs.",
            ephemeral=True
        )
    except Exception as e:
        await interaction.response.send_message(
            f"❌ Error: {str(e)}",
            ephemeral=True
        )

@tree.command(name="server_forward", description="Forward ALL messages from this server")
@app_commands.describe(destination_channel_id="The channel ID to forward ALL messages to")
@app_commands.default_permissions(administrator=True)
async def server_forward(interaction: discord.Interaction, destination_channel_id: str):
    """Forward all messages from server"""
    try:
        dest_id = int(destination_channel_id)
        dest_channel = bot.get_channel(dest_id)
        
        if not dest_channel:
            await interaction.response.send_message(
                f"❌ Destination channel with ID `{destination_channel_id}` not found!",
                ephemeral=True
            )
            return
        
        config = load_config()
        added = 0
        skipped = 0
        
        for channel in interaction.guild.text_channels:
            # Skip if no permission
            if not channel.permissions_for(interaction.guild.me).view_channel:
                skipped += 1
                continue
            
            # Check if rule exists
            exists = False
            for rule in config["forwarding_rules"]:
                if int(rule["source_channel"]) == channel.id:
                    exists = True
                    skipped += 1
                    break
            
            if not exists:
                new_rule = {
                    "source_channel": str(channel.id),
                    "destination_channel": str(dest_id),
                    "server_id": str(interaction.guild_id),
                    "created_at": datetime.utcnow().isoformat(),
                    "created_by": str(interaction.user.id),
                    "webhook": True
                }
                config["forwarding_rules"].append(new_rule)
                added += 1
        
        save_config(config)
        
        embed = discord.Embed(
            title=f"🌐 Server-wide Forwarding",
            description=f"Set up forwarding for {added} channels to {dest_channel.mention}",
            color=discord.Color.green()
        )
        
        embed.add_field(name="✅ Added", value=f"{added} channels", inline=True)
        embed.add_field(name="⏭️ Skipped", value=f"{skipped} channels", inline=True)
        
        await interaction.response.send_message(embed=embed)
        
    except Exception as e:
        await interaction.response.send_message(f"❌ Error: {str(e)}", ephemeral=True)

@tree.command(name="my_rules", description="Show your active forwarding rules")
async def my_rules(interaction: discord.Interaction):
    """Show forwarding rules for this server"""
    config = load_config()
    server_rules = [
        rule for rule in config["forwarding_rules"] 
        if int(rule.get("server_id", 0)) == interaction.guild_id
    ]
    
    if not server_rules:
        await interaction.response.send_message(
            "📭 No forwarding rules set up for this server.",
            ephemeral=True
        )
        return
    
    embed = discord.Embed(
        title="📋 Active Forwarding Rules",
        description=f"Found {len(server_rules)} rule(s) for this server",
        color=discord.Color.blue()
    )
    
    for i, rule in enumerate(server_rules[:10], 1):  # Limit to 10 rules
        source_channel = bot.get_channel(int(rule["source_channel"]))
        dest_channel = bot.get_channel(int(rule["destination_channel"]))
        
        source_name = source_channel.mention if source_channel else f"`{rule['source_channel']}`"
        dest_name = dest_channel.mention if dest_channel else f"`{rule['destination_channel']}`"
        
        embed.add_field(
            name=f"Rule #{i}",
            value=f"**From:** {source_name}\n**To:** {dest_name}",
            inline=False
        )
    
    if len(server_rules) > 10:
        embed.set_footer(text=f"And {len(server_rules) - 10} more rules...")
    
    await interaction.response.send_message(embed=embed, ephemeral=True)

@tree.command(name="remove_rule", description="Remove a forwarding rule")
@app_commands.describe(source_channel_id="The source channel ID to remove")
@app_commands.default_permissions(administrator=True)
async def remove_rule(interaction: discord.Interaction, source_channel_id: str):
    """Remove a forwarding rule"""
    try:
        source_id = int(source_channel_id)
        config = load_config()
        
        for i, rule in enumerate(config["forwarding_rules"]):
            if int(rule["source_channel"]) == source_id and int(rule.get("server_id", 0)) == interaction.guild_id:
                removed = config["forwarding_rules"].pop(i)
                save_config(config)
                
                source_channel = bot.get_channel(source_id)
                dest_channel = bot.get_channel(int(removed["destination_channel"]))
                
                embed = discord.Embed(
                    title="🗑️ Rule Removed",
                    description=f"Stopped forwarding from {source_channel.mention if source_channel else 'channel ' + source_channel_id}",
                    color=discord.Color.orange()
                )
                
                if dest_channel:
                    embed.add_field(name="Was forwarding to", value=dest_channel.mention)
                
                await interaction.response.send_message(embed=embed)
                return
        
        await interaction.response.send_message(
            f"❌ No forwarding rule found for channel ID `{source_channel_id}` in this server.",
            ephemeral=True
        )
        
    except ValueError:
        await interaction.response.send_message("❌ Invalid channel ID!", ephemeral=True)
    except Exception as e:
        await interaction.response.send_message(f"❌ Error: {str(e)}", ephemeral=True)

@tree.command(name="bot_info", description="Get bot information and invite link")
async def bot_info(interaction: discord.Interaction):
    """Show bot information"""
    embed = discord.Embed(
        title="🤖 Message Forwarder Bot",
        description="Forward messages between channels with ease!",
        color=discord.Color.blue()
    )
    
    embed.add_field(
        name="📊 Stats",
        value=f"**Servers:** {len(bot.guilds)}\n**Rules:** {len(load_config()['forwarding_rules'])}",
        inline=True
    )
    
    embed.add_field(
        name="🕒 Uptime",
        value=f"<t:{int(datetime.utcnow().timestamp())}:R>",
        inline=True
    )
    
    embed.add_field(
        name="🔗 Invite Link",
        value=f"[Click to invite](https://discord.com/api/oauth2/authorize?client_id={bot.user.id}&permissions=268437504&scope=bot%20applications.commands)",
        inline=False
    )
    
    embed.add_field(
        name="📚 Commands",
        value="• `/setup` - Interactive setup\n• `/quick_setup` - Setup with IDs\n• `/my_rules` - View rules\n• `/remove_rule` - Remove a rule",
        inline=False
    )
    
    await interaction.response.send_message(embed=embed, ephemeral=True)

# Run the bot
if __name__ == "__main__":
    keep_alive()
    bot.run(os.environ['DISCORD_TOKEN'])
