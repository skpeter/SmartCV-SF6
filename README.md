# SmartCV-SF6

https://github.com/user-attachments/assets/f1c46930-3639-43b1-b6b0-a7d512f58d5a

SmartCV-SF6 is a tool designed to provide data on Street Fighter 6 without the need for installing mods on your game, or the need for a powerful PC to read game data in real time. 

It's a project that uses pixel detection to recognize certain situations in the game to take the opportunity to read data from using OCR. Due to this, it's able to gather enough data to report the results on a match (some assumptions given). Look for the **How does it work?** section to get a more in-depth explanation.

## Requirements
- [OBS (optional if streaming)](https://obsproject.com/download)
- Your copy of Street Fighter 6 must be in **English**. Support for other languages is being looked into.
- You must disable all mods that change the UI or in-game text in any way.

## Step 1: Installation
- Follow either one of the two steps below:
### Step 1.1: Installing the CPU version
- Installing the CPU version is very easy. Just download the compiled release.zip [here](https://github.com/skpeter/smartcv-sf6/releases).
- You can skip to step 2 from here.
### Step 1.2: Installing the GPU version
- Download **source.zip** from the [latest release](https://github.com/skpeter/SmartCV-SF6/releases/latest/download/source.zip). Do not use GitHub's auto-generated "Source code" zip — it is missing the `core` files.
- Install Python if you haven't done so already [here](https://www.python.org/downloads/). **Recommended version is 3.12**.
- Open a command prompt terminal on the installed directory and type `pip install -r core/requirements.txt`
- First run downloads PaddlePaddle into AppData (CPU, or GPU cu126 when an NVIDIA GPU is detected). Optional: install a matching wheel yourself from the [Paddle install docs](https://www.paddlepaddle.org.cn/install/quick) before launch.

## Step 2: Setup
- Follow either one of the two steps below:
### Step 1.1: Game Setup
If you are running the game on the same device you are running SmartCV, you pretty much do not need to do anything else. Just open the game alongside SmartCV and it should detect the game's window by itself.
### Step 2.2: OBS Setup 
The first time you run SmartCV, it asks whether to capture the game from OBS or from a game window. If you pick OBS, it also asks for the name of your OBS source. Your answers are saved to `config.ini`.

**Make sure OBS Websocket is enabled** (in OBS, under Tools > WebSocket Server Settings). If it has a password, or doesn't use the default port, set `password` and `port` under `[obs]` in `config.ini`.

Optional: `width` and `height` in `config.ini` are the resolution of the image OBS sends. You can lower them to save some CPU usage (keep a 16:9 aspect ratio), but some things may not behave like normal if you do.

## Step 3: Usage
- To run the GPU/source version, open a launch script: `smartcv.bat` (Windows), `smartcv.sh` (Linux), `smartcv.command` (macOS). Git clone: same files live under `core/`. CPU/release: `smartcv.exe`.
**From here all you need to do is follow the on-screen instructions for the game detection to start.**
**If using OBS, make sure it is open and do not disable the game capture source!**

## Troubleshooting
- **When I run the app it says a bunch of code that ends with `ModuleNotFoundError: No module named 'paddle'` (or paddleocr)! What do I do?**

First launch needs internet to download PaddlePaddle into `%LOCALAPPDATA%\SmartCV\paddle`. OCR models download into `%LOCALAPPDATA%\SmartCV\paddle\paddlex`. Check the console for setup errors. Delete that paddle folder and rerun to force setup again (wheels and models). For source installs, also confirm `pip install -r core/requirements.txt` completed (`paddleocr` is required; `paddlepaddle` is bootstrapped on first run).

## Where do I use this?
SmartCV opens a websocket server (on port 6565 by default) to send data to.
As of this writing, only [S.M.A.R.T.](https://skpeter.github.io/smart-user-guide) has integrations to it. If you want to integrate SmartCV into your own app, you can look at what the data output looks like on the example JSON files.

## Known Issues

## How does it work?

Explanation coming soon

## Check out also:
- [SmartCV-SSBU for Super Smash Bros. Ultimate](https://github.com/skpeter/SmartCV-SSBU)

## Contact

[I am mostly available on my team's Discord Server if you'd like to talk about SmartCV or have any additional questions.](https://discord.gg/zecMKvF8b5)
