import os, json, subprocess, logging
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
import config

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

TEMP_DIR = "/tmp/movie_audio"
os.makedirs(TEMP_DIR, exist_ok=True)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🎬 Send me any video (movie) and I'll extract all audio tracks (languages) as MP3 files."
    )

async def handle_video(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message
    if not message.video and not message.document:
        return

    status = await message.reply_text("⬇️ Downloading video...")
    try:
        file = message.video or message.document
        file_obj = await context.bot.get_file(file.file_id)
        video_path = os.path.join(TEMP_DIR, file.file_unique_id + ".mp4")
        await file_obj.download_to_drive(video_path)

        await status.edit_text("🔍 Scanning audio tracks...")
        result = subprocess.run([
            "ffprobe", "-v", "error",
            "-show_entries", "stream=index,codec_type,stream_tags=language",
            "-of", "json",
            video_path
        ], capture_output=True, text=True)

        if result.returncode != 0:
            await status.edit_text("❌ Invalid video file.")
            return

        info = json.loads(result.stdout)
        audio_streams = [s for s in info.get("streams", []) if s["codec_type"] == "audio"]

        if not audio_streams:
            await status.edit_text("⚠️ No audio tracks found.")
            return

        extracted = []
        for idx, stream in enumerate(audio_streams):
            lang = stream.get("tags", {}).get("language", f"track_{idx}")
            out_file = os.path.join(TEMP_DIR, f"{lang}.mp3")
            subprocess.run([
                "ffmpeg", "-y", "-i", video_path,
                "-map", f"0:a:{stream['index']}",
                "-acodec", "libmp3lame", "-ab", "128k",
                out_file
            ], capture_output=True)
            if os.path.exists(out_file) and os.path.getsize(out_file) > 0:
                extracted.append((lang, out_file))

        await status.edit_text(f"📤 Uploading {len(extracted)} audio files...")
        for lang, path in extracted:
            try:
                with open(path, "rb") as f:
                    await message.reply_audio(audio=f, filename=f"{lang}.mp3", title=lang)
            except Exception as e:
                await message.reply_text(f"⚠️ {lang}.mp3 too large (>50MB).")
            os.remove(path)

        await status.edit_text("✅ All audio tracks sent!")
    except Exception as e:
        await status.edit_text("❌ Something went wrong.")
    finally:
        if os.path.exists(video_path):
            os.remove(video_path)

def main():
    app = Application.builder().token(config.BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.VIDEO | filters.Document.VIDEO, handle_video))
    logger.info("Bot running...")
    app.run_polling()

if __name__ == "__main__":
    main()
