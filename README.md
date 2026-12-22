# Emoji Pong Bot
https://github.com/user-attachments/assets/521b32a4-653b-4a21-8dde-264f74a37031

You should do these to use this bot.

## Prepare the phone

**Step 1: Turn off Auto Blocker (Samsung only)**

1. Open **Settings**.
2. Tap **Security and privacy**.
3. Tap **Auto Blocker**.
4. Switch it **Off** and confirm with your PIN or fingerprint if asked.

If your phone doesn't have Auto Blocker, skip to Step 2.

**Step 2: Enable Developer Options**

1. Open **Settings**.
2. Tap **About phone** (or **About device**).
3. Find **Build number**:
   - **Samsung:** About phone > Software information > Build number
   - **Google Pixel:** About phone > Build number
   - **Xiaomi / Redmi / POCO:** About phone > **OS version** or **MIUI version**
   - **Oppo / Realme / OnePlus:** About device > Version > Build number
4. Tap it **7 times** quickly.
5. Enter your PIN if asked.

**Step 3: Turn on USB debugging**

1. Go back to **Settings**.
2. Open **Developer options**. It may be under **System** or **Additional settings**, or you can search for it.
3. Make sure it is **On**.
4. Scroll to the **Debugging** section.
5. Turn on **USB debugging** and tap **OK**.
6. Xiaomi only: also turn on **USB debugging (Security settings)**, then restart the phone.

**Step 4: Connect to a computer (if needed)**

1. Connect the phone with a USB cable.
2. When **Allow USB debugging?** appears, tap **Allow** only if you trust the computer.
3. If the phone asks how to use USB, choose **File Transfer**.

## Prepare the PC

**Step 1: Install Python and libraries (only once)**

1. Install [Python](https://www.python.org/downloads/) 3.10 or newer.
2. Open the project folder, right-click an empty area and select **Open in Terminal**.
3. Paste this command and press **Enter**:

```
py -m pip install -r requirements.txt
```

**Step 2: Open two terminals**

1. Download **scrcpy-win64** (the screen mirroring app) from the [official releases page](https://github.com/Genymobile/scrcpy/releases) and extract the ZIP file. Open the folder that contains **scrcpy.exe**. Right-click an empty area and select **Open in Terminal**.
2. Open the folder that contains the downloaded Python file, **emojipong_bot_window.py**, and open a second terminal the same way.
3. Click the first terminal and press **Windows key + Left Arrow** to move it to the left.
4. Click the second terminal and press **Windows key + Right Arrow** to move it to the right.

**Step 3: Start screen mirroring (left terminal)**

Paste this command and press **Enter**:

```
.\scrcpy.exe --window-title=emojipong --window-x=700 --window-y=40 --window-height=850 --stay-awake --max-fps=60 --max-size=1024 --video-bit-rate=16M --no-audio
```

Your phone screen will appear in a window called **emojipong**. Keep it open and fully visible.

**Step 4: Open the game**

Open only this game and press play.

**Step 5: Start the script (right terminal)**

Paste this command and press **Enter**:

```
py emojipong_bot_window.py
```

Within 4 seconds, click the **title bar** of the **emojipong** window once. The bot moves the black paddle for you.

Press **ESC** to stop the bot.

**When you're finished,** turn USB debugging off and Auto Blocker back on. Don't follow these steps if a stranger, caller or unknown website asked you to.

## Warning

This project is not affiliated with Instagram or Meta. Using bots may break the game's rules and get your account restricted. Use it at your own risk.

## Third-party software

This project uses [scrcpy](https://github.com/Genymobile/scrcpy), which is not included in this repository. Download it from its official page.
