<h1 align="center">
  <img src="showcase/cover.jpg" width="100%" alt="RE:MediaOverlay — Every song deserves a painting">
</h1>

<p align="center">
  <strong>Every song deserves a painting.</strong><br>
  Keep playback controls and lyrics in view on Windows 10 and 11.<br>
  With each new song, RE:MediaOverlay paints a background from the cover art.
</p>

<p align="center">
  <a href="#quick-start"><strong>Quick start</strong></a> ·
  <a href="#windows-10-flyout">Windows 10</a> ·
  <a href="#windows-11-flyout">Windows 11</a> ·
  <a href="showcase/film.mp4">▶ Watch with sound · 48s</a> ·
  <a href="guide.md">Full guide in Russian</a> ·
  <a href="../README.md">Русский</a>
</p>

<p align="center">
  <img src="showcase/player.gif" width="100%" alt="The player highlights words, folds into a drop of ink and opens as a mini player">
</p>

## Quick start

Open [Releases](https://github.com/Holodechik/RE-MediaOverlay/releases) → **v1.2.0 → Assets** and download one ZIP for your system.

| System | Archive | Volume flyout |
| --- | --- | --- |
| Windows 10 x64 | `RE-MediaOverlay-1.2.0-win10-x64.zip` | [Optional replacement](#windows-10-flyout) |
| Windows 11 x64 | `RE-MediaOverlay-1.2.0-win11-x64.zip` | [Appears alongside the Windows indicator](#windows-11-flyout) |

Each ZIP includes its own guide and the same **RE-MediaOverlay.exe**, which detects your Windows version. Extract the ZIP, run the EXE and start playback. Python is included. If several sources are active, choose one from the menu in the upper left.

The overlay reads Windows media sessions. Yandex Music, Spotify, VLC and browsers appear when they share a session with Windows. Available controls depend on the source. Some browsers group several tabs into one session.

The interface starts in English. Switch languages at **Settings → Player → Language**.

On startup, the player checks the [latest stable release](https://github.com/Holodechik/RE-MediaOverlay/releases/latest). If a newer version is available, its release page opens in your browser. Download and installation are manual.

<details>
<summary>Verify the download or update an existing installation</summary>

The x64 build is unsigned. Open PowerShell in your downloads folder and compare the result with the entry for this ZIP in `SHA256SUMS-1.2.0.txt` from the same release.

```powershell
Get-FileHash .\RE-MediaOverlay-1.2.0-win*-x64.zip -Algorithm SHA256
```

Choose **Exit** from the RE: system tray menu before launching a new version. To [build the app yourself](#run-from-source), use the shared `RE-MediaOverlay-1.2.0-source.zip` for both systems.

</details>

## From cover to canvas

<p align="center">
  <img src="showcase/palettes.gif" width="100%" alt="Brush strokes build three paintings from amber, turquoise and violet covers">
</p>

At maximum detail, the colors and contours of the cover guide the brush strokes and highlights. Even two tracks on the same album can produce different paintings.

Open **Settings → Appearance** to try the effects shown above.

- **Player background → Brush strokes → Detail level** changes the painting itself. Choose **Maximum** to see fine lines and droplets.
- **Brush → Animation power** changes how the painting unfolds. Choose **Custom**, adjust brush width and pauses, then click **Replay animation**.
- **Ink edges (beta)** lets the paint spread beyond the window. This effect is off by default.

<details>
<summary>Adjust performance and ink quality</summary>

Under **Settings → Player → Performance**, try reducing the ink frame rate to 30 fps or limiting the number of rendering threads. **Low power mode** disables ink edges and displays the finished painting immediately.

<p align="center">
  <img src="images/edges.png" width="47%" alt="Ink settings and the reset button in the Russian interface">
  <img src="images/settings.png" width="47%" alt="Flyout, mini player and performance controls on Windows 10 in Russian">
</p>

The screenshot on the right shows Windows 10. On Windows 11, the [flyout switch](#windows-11-flyout) is called **Show the RE:MediaOverlay flyout**.

</details>

## Lyrics and mini player

**Karaoke** highlights each word when word timings are available. With line timings, the current line stays in focus. When there are no lyrics, the cover and controls move to the center.

Click the button next to the settings gear to enter the **mini player**. It keeps the cover, track, artist and up to two lines of lyrics. Drag anywhere to reposition it. Double-click to expand.

<details>
<summary>Import your own lyrics or turn off online lookup</summary>

Play the track and choose **Settings → Lyrics → Current track → Import LRC**. Use a UTF-8 or Windows-1251 file of up to 500 KB with at least two timestamped lines. Imported lyrics take priority. You can correct the timing for each track.

Online lookup is on by default. The overlay sends the track title, artist and available metadata to LRCLIB and Better Lyrics. To use only local files and cached lyrics, turn off **Search online for lyrics** under **Lyrics**.

The cache and logs are stored in `%LOCALAPPDATA%\YandexMusicOverlay`.

</details>

## Controls

| Action | Default shortcut |
| --- | --- |
| Play or pause | <kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>Space</kbd> |
| Previous or next track | <kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>←</kbd> / <kbd>→</kbd> |
| Show or hide the overlay | <kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>M</kbd> |
| Toggle click-through | <kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>O</kbd> |

- **Seek.** Click or drag in a free area below the header in the full player.
- **Player volume.** Hover over the speaker to adjust the level. Click to mute or unmute.
- **Sleep timer, repeat and shuffle.** Right-click a free area in the player.

## Windows 10 flyout

Under **Settings → Player → Windows flyout**, turn on **Replace the Windows volume flyout**. The RE: card appears in the upper left by default. To restore the system flyout, turn off this option in the tray or exit the app.

## Windows 11 flyout

<p align="center">
  <img src="showcase/windows.gif" width="612" alt="The RE:MediaOverlay flyout with system volume, cover art and playback controls">
</p>

For a one-time view, right-click the RE: tray icon and select **Show flyout now**.

For automatic display, open **Settings → Player → Windows flyout**. Click **Preview flyout**, then turn on **Show the RE:MediaOverlay flyout**. The card appears in the lower-right corner when you adjust system volume, mute or unmute, pause or resume playback. Enable **Show on track or player change** separately if you want the card to appear when you switch tracks or sources.

Automatic display is off by default. Windows 11 keeps its own volume indicator, so both can appear together. Only Windows 10 offers the option to replace the system flyout.

## Run from source

Use Windows x64 with Python 3.11 or later and the `py` launcher. Run both scripts from the project root.

```powershell
.\install.bat
.\scripts\run.bat
```

The installer creates `.venv` and installs the [dependencies](../requirements.txt), including PySide6. For later launches, use `.\scripts\run.bat` on its own. It works without VBScript. If VBScript is available, you can also use `start.vbs`.

Run [build_exe.bat](../scripts/build_exe.bat) to test both Windows profiles and create the two Windows ZIPs, shared source archive and checksums in `dist/release/`. Run the built-in check and the test suite with `.\scripts\run.bat --test`.

[Build and testing guide in Russian](guide.md#запуск-из-исходников) · [Third-party components](../licenses/THIRD_PARTY.md) · [Icon credits](../src/assets/ATTRIBUTION.md)

---

## Feedback

[Report a bug](https://github.com/Holodechik/RE-MediaOverlay/issues/new?template=bug.yml) · [Suggest a feature](https://github.com/Holodechik/RE-MediaOverlay/issues/new?template=idea.yml) · [Open issues](https://github.com/Holodechik/RE-MediaOverlay/issues)

In **1.2.0**, choose **Report a bug** in Settings or the RE: tray menu. Preview the report and choose whether to include diagnostics, up to 30 seconds of app events or a player screenshot. After an unexpected exit, you can review the previous session on the next launch.

Save a ZIP offline or copy the report and paste it into a new GitHub issue. Screenshots stay in the ZIP unless you attach them yourself. Review everything before uploading. Issues and attachments are public.

The demos on this page use fictional tracks and original artwork.
