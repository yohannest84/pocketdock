# PocketDock

Mirror your Google Pixel on Windows, browse the phone’s camera roll, and copy files in both directions over Wi-Fi. You can also rehearse camera moves in practice mode. A gimbal is optional.

**[Download PocketDock for Windows x64](https://github.com/yohannest84/pocketdock/releases/latest/download/PocketDock-v1.0.0-win-x64.zip)** · [Release notes](https://github.com/yohannest84/pocketdock/releases) · [Setup guide](Setup.txt)

![PocketDock Gallery displaying a multi-file selection with sample media](docs/gallery.png)

## Get started

1. Extract the **entire ZIP** into a writable folder. Run **PocketDock.exe**. The portable build includes Python and the desktop libraries.
2. Connect your PC and Pixel to the same trusted Wi-Fi network. Click **Open Pixel**. On first use, approve the download of [scrcpy 5.1](https://github.com/Genymobile/scrcpy/releases/tag/v5.1) from its official GitHub release. The launcher verifies the archive’s SHA-256 before extraction.
3. On the Pixel, tap **Settings → About phone → Build number** seven times to enable developer options. Open **Settings → System → Developer options → Wireless debugging**.
4. Choose **Pair device with QR code** in Wireless debugging and scan the code in the launcher. For manual pairing, enter the temporary pairing address and code in **Pair with code**. If needed, use **Connect by IP** with the port on the main Wireless debugging screen.
5. Open Camera on your phone. **Control Pixel** brings the interactive mirror forward. Use the camera app’s own record button, then switch to **Gallery** when the recording finishes.

Tested on Windows 10 x64 with a Pixel 8 Pro. Wireless pairing requires Android 11 or later. The phone and PC must be able to reach each other over the local network.

## File transfers

| Direction | How to copy | Destination |
| --- | --- | --- |
| Pixel → PC | Select local photos or videos and drag into Explorer, or use **Copy to folder**. | Your chosen Windows folder |
| PC → Pixel | Drop individual files onto **Gallery**, or choose **Send to Pixel**. | **Files → Downloads → PocketDock** |

- Hold Ctrl or Shift for multiple items. Search by filename or filter by folder and media type. Click **Refresh** after recording.
- The gallery lists media stored locally and indexed by Android. Cloud-only photos must be downloaded to the phone first. Documents sent to the Pixel appear in Files.
- Windows drag-and-drop uses virtual files. Transfers run on background threads. Keep the app open and use **Cancel copy** to interrupt a transfer. Completed files remain in place.
- Uploads use temporary files. PocketDock checks their SHA-256 on the phone before saving them under the final name. Duplicates get numbered names. **Copy to folder** also preserves existing files. Explorer handles its own name conflicts.
- Files are copied, never deleted from the source. If the phone disconnects mid-upload a hidden partial file can remain in the destination.

## Screenshots

These are captures of the app with generated sample images, filenames and transfer progress. The camera demonstration uses the built-in simulator.

| Camera monitor | Practice and saved positions |
| --- | --- |
| ![Camera setup](docs/camera.png) | ![Practice mode](docs/practice.png) |
| **Search and filter videos** | **Copy progress and cancellation** |
| ![Video filter](docs/videos.png) | ![Background copy progress](docs/transfer.png) |

![PocketDock after sending sample files to Downloads](docs/send.png)

## Optional Bluetooth control

**Experimental and unofficial.** The panel targets the DJI Osmo Mobile SE. Pairing over Bluetooth does not establish that this gimbal accepts motor commands. A connected SE has been observed to ignore the small test movement. If you see no movement, choose **No** and use the physical controls. Do not assume the estimated offsets are actual motor positions.

Use **Try practice mode** to test the arrow keys, save A and B, and run a single move without touching hardware. See [the setup guide](Setup.txt) for clearance precautions, stop behavior and limits. Gallery and mirroring work with no gimbal connected.

## Privacy

Wireless debugging grants the paired computer broad access. Only pair a trusted computer. Turn debugging off when finished and use **Forget** under paired devices to revoke access. The mirror can show private notifications. The gallery runs a temporary thumbnail helper on the Pixel, removes it after each batch, and caches previews in memory. PocketDock has no upload service or account.

## Build and test

Use Windows x64, Python 3.12 and the .NET Framework 4.x compiler. From PowerShell in the repository, run

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt pyinstaller==6.22.3
.\.venv\Scripts\python.exe -m unittest -v test_desk test_transfers
.\build.ps1 -Python .\.venv\Scripts\python.exe
```

The portable build is in `dist/PocketDock`. Launch `PocketDock.exe` from that folder or distribute the ZIP. The build includes a headless startup check. Running `desk.py` directly uses a developer installation of Mirror My Pixel in the current user's local Programs folder.

The included `thumbs.jar` is a small Android DEX archive built from `PixelThumb.java`. To rebuild it with a JDK and Android SDK 36, set `ANDROID_HOME` and put the JDK and Android build tools on PATH.

```powershell
javac --release 11 -cp "$env:ANDROID_HOME\platforms\android-36\android.jar" PixelThumb.java
d8 --min-api 30 --lib "$env:ANDROID_HOME\platforms\android-36\android.jar" --output thumbs.jar (Get-ChildItem PixelThumb*.class).FullName
```

See [third-party notices](THIRD_PARTY.md) and [OM Research attribution](NOTICE.txt). PocketDock is independent of Google, DJI and Genymobile.
