# Video analysis

Facebook, Instagram and TikTok links can expose a downloadable video through HTML video tags, Open Graph fields or embedded playback data. The reader downloads the media into a temporary directory. Sites sometimes return login pages, signed links that have expired, regional restrictions, playlists or a JavaScript player without a video file. In those cases, upload a copy of the clip through the bot.

## Automatic English translation

Both tools run locally without a translation API key. They work independently.

1. For speech, install whisper.cpp and a multilingual model such as `ggml-base.bin`. Set `VIDEO_WHISPER_MODEL` to its path and configure the CLI as described below. The bot uses automatic language detection and English translation before selecting speech excerpts.
2. For captions, on-screen text and page metadata, run Ollama on the same machine as the process doing the analysis. Set `OLLAMA_NO_CLOUD=1` on the Ollama server. Download a local multilingual model with `ollama pull qwen2.5:1.5b`, set `VIDEO_TRANSLATION_MODEL=qwen2.5:1.5b` on the bot and web service and restart them. Choose a model tested for your languages.
3. Send a new video with a non-English caption. A successful text translation shows "English analysis" in the review. If the service is unavailable the bot uses original text. YouTube links use available metadata and captions. Titles remain in their original language.

The standard Docker image includes OCR. Whisper binaries, weights and the Ollama server require separate installation. A Vercel container cannot reach a laptop through its own loopback address. For local testing use a separate test bot or stop the existing poller before running the same bot locally. Local inference uses CPU, memory and disk space.

## What gets analyzed

The reader samples up to eight frames distributed from the beginning to near the end. It reads on-screen words and keeps up to four distinct excerpts with approximate timestamps. Frames between samples can contain details the reader misses. Windows uses its installed OCR languages, and its desktop speech recognizer can transcribe audio in the installed recognition language. This requires access to a Windows speech profile under the account running the bot. Linux uses Tesseract. The default Docker image includes English, Khmer and Simplified Chinese OCR. Installing backend requirements supplies an FFmpeg binary on supported desktop platforms.

Configure either of these optional local models to recognize more content. Restart the bot after changing its environment.

| Content | Configuration |
| --- | --- |
| Spoken words | For multilingual speech or systems without Windows desktop speech recognition, install whisper.cpp and a multilingual GGML Whisper model. Set `VIDEO_WHISPER_MODEL` to the model file and `VIDEO_WHISPER_CLI` to the `whisper-cli` executable, or put the executable on PATH. The reader decodes the full audio track to 16 kHz mono PCM. Long transcripts contribute excerpts from the beginning, middle and end. [whisper.cpp setup and models](https://github.com/ggml-org/whisper.cpp) |
| Actions, objects and scenes | Run Ollama on the same host as the bot, install a local vision model that supports multiple images, and set `VIDEO_VISION_MODEL` to its installed name. The reader sends the sampled frames to `127.0.0.1:11434` for a short visual summary. For containers, this address is inside the bot container. [Ollama vision models](https://docs.ollama.com/capabilities/vision) |
| Additional OCR languages | Install Tesseract and the appropriate trained language data, then set `VIDEO_OCR_LANGUAGE` to its language code or combination, such as `eng+khm`. With native Windows OCR, install the desired Windows OCR language pack. |
| Alternate video decoder | Set `VIDEO_FFMPEG` to a local FFmpeg executable. |

These optional models run locally. The app does not download model weights. With only OCR available, clips without readable captions may yield no topic evidence. Windows dictation can omit or mishear words, especially when the speaker uses a different language from the installed recognizer. Without a vision model, the bot presents caption and speech excerpts.

## Input and resource limits

The reader accepts MP4, MOV and WebM files up to 64 MiB and 10 minutes. Telegram can impose a smaller transfer limit. Each process analyzes up to two videos concurrently. Downloads have a 35-second budget and decoding and analysis have a 180-second budget. Temporary media, frames and audio are removed when the call finishes.

Each download checks the provider host and every redirect, verifies public IP addresses and connects directly to one validated address with TLS hostname verification. FFmpeg only reads local files and accepts a restricted list of media containers.
