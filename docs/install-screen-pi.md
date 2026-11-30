# Screen Pi — set-up guide (MOUL-58)

This guide turns a small Raspberry Pi (1 GB RAM, 2.4 GHz Wi-Fi) into a dedicated
screen for the birds. It shows the screen page of the Mouflon Population App
(`image.mouflon_population_screen`) on an ordinary HDMI screen. A colour e-ink frame
can replace the HDMI screen later.

How it works, in one sentence: every minute the screen Pi asks Home Assistant, on
your home network, "has the bird page changed?", and when it has, it downloads the
picture and shows it. It reads with its own **non-administrator** Home Assistant
user, opens no door on your network, and talks to nothing on the internet except
the Raspberry Pi and Debian update servers.

You need about 45 minutes. You never need to write code; you copy and paste a few
lines, and every one is in this guide.

## What you need

- the Raspberry Pi, with its **5 V 2.5 A micro-USB power supply**;
- a **microSD card of 16 GB or more** (a branded "A1" card lasts longer);
- an **HDMI screen** and an **HDMI cable** (the Pi has a full-size HDMI socket);
- a computer with a microSD card reader and **Raspberry Pi Imager**
  (free, from raspberrypi.com/software);
- your Wi-Fi name and password: the Pi only sees the **2.4 GHz** band, so your
  Wi-Fi must offer it (almost every home router does);
- access to Home Assistant as an administrator, to create the screen's user.

Words used below: *Terminal* is the "Terminal" app on a Mac (or "PowerShell" on
Windows). Text in `<angle brackets>` is a placeholder: replace it, brackets
included, with your own value.

## 1. Flash the card with Raspberry Pi Imager

1. Put the microSD card in your computer and open **Raspberry Pi Imager**.
2. **Device:** choose your Raspberry Pi's family in the list. This board supports
   the 64-bit system.
3. **Operating system:** *Raspberry Pi OS (other)* → **Raspberry Pi OS Lite (64-bit)**
   (Lite means no desktop: lighter and safer on 1 GB).
4. **Storage:** your microSD card.
5. Click **Next**, then **Edit settings** (in recent versions the settings are steps
   of the wizard; the fields are the same):
   - **Hostname:** `mouflon-screen`
   - **Username and password:** a user name of your choice (below:
     `<pi-user>`) and a strong password. Write the password in your password
     manager; it is needed for administration on the Pi.
   - **Wireless LAN:** your Wi-Fi name and password, and **your country** (Wi-Fi
     stays off without it).
   - **Locale:** your time zone (the offline page shows the time).
   - **Services:** turn on **Enable SSH** and choose **Allow public-key
     authentication only**. If the box below is empty, click **Run SSH-keygen**
     (Imager makes a key for your computer and fills it in).
   - **Options:** turn off telemetry if offered.
6. Save, click **Yes** to apply the settings, confirm, and wait for "Write
   successful". Do **not** eject the card yet.

## 2. Copy the screen program onto the card

1. On GitHub, open the repository, click **Code → Download ZIP**, and unzip it.
2. After flashing, the card shows up on your computer as a drive named **bootfs**.
   (If it does not, take the card out and put it back in.)
3. Copy the folder **`screen_pi`** from the unzipped repository onto **bootfs**.
4. Eject the card properly.

## 3. Plug everything in

1. Put the card in the Pi.
2. Connect the **HDMI screen first**, switch it on.
3. Plug in the power supply last. The first start takes a few minutes (the Pi
   resizes the card and joins your Wi-Fi). For now the screen shows a login text.

## 4. Create the screen's Home Assistant user and its token

The screen gets its **own user**, not an administrator, so that its token can do
as little as possible. Home Assistant cannot limit a token to one picture; a
separate non-admin user is the next best thing, and you can delete it at any time.

1. In Home Assistant, as an administrator: **Settings → People → Add person**.
2. Name: `Screen` (any name works). Turn on **Allow person to login**.
3. Give it a user name (`screen`) and a long random password (keep it in your
   password manager: you need it once, below).
4. Leave **Administrator** **off**. Turn **on** **Can only log in from the local
   network**, if it is shown. Click **Create**.
5. Open a **private browser window**, go to your Home Assistant address and log in
   as `screen`.
6. Click the user's initial at the bottom left (**Profile**) → **Security** tab →
   **Long-lived access tokens** → **Create token**. Name it `screen-pi`.
7. Home Assistant shows the token **once**. Click the copy button and keep the
   window open until step 5.3 below. Do not paste it in an email, chat, note or
   document.
8. While you are in Home Assistant, note its **address on your home network**:
   **Settings → System → Network** shows the IP address; the full address is
   `http://<ip-address>:8123`. (`http://homeassistant.local:8123` usually works
   too, but the IP address is the most reliable.)

## 5. Install the program on the screen Pi

1. On your computer, open **Terminal** and connect to the Pi:

   ```
   ssh <pi-user>@mouflon-screen.local
   ```

   The first time, type `yes` when asked whether to continue connecting.
2. Run the installer (one line):

   ```
   sudo bash /boot/firmware/screen_pi/install.sh
   ```

   It asks for your Pi user's password once, then installs everything. It takes
   5 to 15 minutes. It asks two questions:
   - **Address:** paste `http://<ip-address>:8123` from step 4.8.
   - **Language** of the offline page: press Enter for French, or type `en`.
3. It then asks for the **token**: paste it (on a Mac, Cmd+V) and press Enter.
   **Nothing is shown while you paste; that is normal.** The token is stored on
   the Pi, readable only by the system, and never shown or logged. You can now
   close the private browser window and log out the `screen` user.
4. At the end the installer tests the connection and prints **OK** or
   **NOT OK** with a reason.
5. Restart the Pi once:

   ```
   sudo reboot
   ```

## 6. Verify

After the restart (about a minute):

- The HDMI screen shows the **bird page** on taupe paper, with taupe margins on
  each side (the page is portrait, the screen landscape). No text, no cursor.
- It changes by itself when the bird page changes in Home Assistant (within about a
  minute), and is refreshed every five minutes anyway.
- If Home Assistant cannot be reached, it keeps the last page for 10 minutes, then
  shows a calm page **"Écran hors ligne"** ("Screen offline" in English) with the
  reason and the time, and tries again by itself.

To check from your computer at any time:

```
ssh <pi-user>@mouflon-screen.local
sudo mouflon-screen-check
```

| What it says | What to do |
|---|---|
| `OK: Home Assistant answered; screen image 480x800 …` | All good |
| `NOT OK: Home Assistant refused the token (401)` | Make a new token (step 4.5–4.7), then `sudo mouflon-screen-token` and paste it |
| `NOT OK: cannot reach Home Assistant …` | Check the address in step 4.8; to change it, `sudo nano /etc/mouflon-screen/config.toml`, fix the `home_assistant_url` line, save (Ctrl+O, Enter, Ctrl+X), then `sudo systemctl restart mouflon-screen` |
| `NOT OK: … does not know … (404)` | The Mouflon Population App is not installed or its screen is not published yet |
| `NOT OK: the screen image is not available …` | The App is stopped; start it in Home Assistant |

The screen page itself also says what is wrong ("Home Assistant refuse le jeton de
cet écran", "Home Assistant ne répond pas", …).

## What the installer set up for you

- The program runs as its own **unprivileged user** under the system's service
  manager. If it stops or freezes, it is restarted within a minute; if the whole
  Pi freezes, its **hardware watchdog** restarts it.
- **Automatic security updates** every day; when an update needs a restart, the Pi
  restarts itself at **04:30** (the screen is dark for a minute).
- **Logs stay in memory** and there is no swap file, to spare the SD card. (A fully
  read-only card would block the automatic updates, so we kept updates.)
- **SSH accepts keys only** (no passwords), and **nothing else can connect** to the
  Pi: a firewall drops every incoming connection except SSH.
- The program can only reach addresses on your **home network**; it could not send
  the token to the internet even by mistake.
- Bluetooth and the text login on the HDMI screen are turned off.

Optional: to turn SSH off completely once everything works, run
`sudo bash /boot/firmware/screen_pi/install.sh --disable-ssh`. You then need a USB
keyboard on the Pi to administer it.

## Change the token later

```
ssh <pi-user>@mouflon-screen.local
sudo mouflon-screen-token
```

Paste the new token and press Enter. Then delete the old token in Home Assistant
(next section).

## Remove or revoke

**Revoke the token** (do this if the Pi is lost, given away or replaced): in
Home Assistant, log in as `screen` → **Profile → Security → Long-lived access
tokens** → delete `screen-pi`. Or, simpler and stronger, as an administrator:
**Settings → People → Screen → Delete**, which removes the user and all its tokens.
The screen then shows "Home Assistant refuse le jeton de cet écran".

**Remove the program from the Pi:**

```
ssh <pi-user>@mouflon-screen.local
sudo /opt/mouflon-screen/uninstall.sh
```

**Wipe everything:** flash the card again with Raspberry Pi Imager, or erase it.

## Updating the program

Repeat step 2 with a fresh download (replace the `screen_pi` folder on the card:
it is on the Pi at `/boot/firmware/`, so the simplest way is to power off, take the
card out, copy, put it back), then run the installer again. It keeps your settings
and token.
