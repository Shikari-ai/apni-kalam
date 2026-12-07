# If something breaks at a demo: what to do

Start everything: `powershell -ExecutionPolicy Bypass -File tools\finale\start.ps1`
Check everything: `powershell -ExecutionPolicy Bypass -File tools\finale\check.ps1`

The app itself needs **no internet** once the Docker images are built. Build them at home
(`docker compose -f docker-compose.yml -f docker-compose.gpu.yml build`), not on venue Wi-Fi.
A phone hotspot is still worth having for anything that does need the network.

## Docker
- **Start Docker Desktop from the Start menu, and run start.ps1 in your own PowerShell window.** A Docker
  started from another app's terminal (Claude Code's too) closes when that app closes. start.ps1 itself
  starts Docker through Windows' launcher, so it stays up.
- **Docker Desktop error "initializing Secrets Engine ... engine.sock ... cannot be accessed":** a leftover
  from a Docker that died. **Never click "Reset to factory defaults"**: it deletes the app and every saved
  exam. Click Quit, then run start.ps1: it removes the leftover and starts Docker again (by itself also when
  Docker crashes this way during its start). By hand: with Docker Desktop closed, in PowerShell
  `cmd /c del /f /q "$env:LOCALAPPDATA\docker-secrets-engine\engine.sock"`, then start Docker Desktop.
  Drilled 7 Dec with Docker Desktop killed and the leftover in place: start.ps1 had the app ready in 21 s.
- **Docker Desktop does not start / "WSL" error:** open PowerShell as admin, run `wsl --shutdown`, then start
  Docker Desktop again. Still stuck: restart the laptop.
- **"port is already allocated" (8790):** an old copy is running. `docker compose down`, then start again.
  Something else on 8790: `netstat -ano | findstr 8790` shows its PID; close that program.

## Compose / build
- **Build fails while downloading:** it is the network. The local `models\` folder is copied into the image, so
  with `models\` complete (check.ps1: "all model files present") a rebuild needs only the base images.
- **Out of disk:** `docker system df`; `docker image prune` removes old images (not the app's data volume).

## Not ready / the ear is slow
- **check.ps1 says the ears are not ready:** the Hindi model takes 15-60 s to load after a start. Wait.
- **No GPU at the venue / "CUDA" errors in `docker compose logs`:** start the CPU build:
  `start.ps1 -Cpu`. It works on any laptop: Hindi answers about 1 s (Koyal), English and maths about 7 s.
- **RAM: "only N GB free":** check.ps1 first clears Docker's file cache by itself (it stops nothing). Still low:
  close Chrome tabs, other Claude sessions, renders and recorders. By hand, the same clearing is
  `wsl -d docker-desktop sh -c "sync; echo 1 > /proc/sys/vm/drop_caches"`.
  The app itself no longer grows over the day (server/memtrim.py): about 0.75 GB after any number of
  exams, plus about 0.8 GB for the Hindi ear. No restart is needed for memory.
- **She said galat after a word fix:** only that change is taken back ("... हटाया, फिर से ... लिखा");
  a second galat asks for the whole line. A word Kalam cannot fix never costs her the line: from the
  second try Kalam says "यह शब्द मैं आवाज़ से ठीक नहीं कर पा रहा" and she says सही है (keep it) or गलत.
- **Settings in `.env` (no rebuild):** add the line, `docker compose down`, start.ps1. check.ps1 then shows
  them ("listens for the paper's words: off" is the default: greedy decoding, `KOYAL_HOTWORDS=0`).
- **A long answer (one-key mode sends everything since her last send, up to 5 min):** Koyal hears it in
  pieces of up to 20 s cut at her pauses (`KOYAL_PIECE_MAX_S`); a 99 s answer comes back in about 1.3 s
  on the GPU. Nothing to do.
- **GPU hot (over 83 C):** lift the laptop for airflow, close other GPU programs, let it cool.
- **CPU: "answers run on the CPU":** the GPU build did not start or found no GPU. `docker compose down`, then
  `start.ps1` (not `-Cpu`). On a laptop without an NVIDIA GPU the CPU build is all there is: Hindi answers are
  still about 1 s (Koyal); English and maths answers wait about 7 s, so demo in Hindi.
- **Slow: "a test answer took N s":** something else is using the GPU. Close renders (Blender, ffmpeg), OBS,
  games and the Shorts pipeline; the app needs about 2 GB of the 4 GB card. Then run check.ps1 again.
- **GPU stalled: "the Hindi ear moved to the CPU":** an answer waited too long on the GPU (a game or render on
  it), so Koyal moved to the CPU by itself. That answer came back about 15 s late, every later one in about
  1 s: the exam goes on, nothing to do mid-exam. Between exams: close the other GPU program, `docker compose
  down`, start.ps1. Drilled 6 Dec with the GPU ear frozen: about 17 s for that answer, then 2 s.
- **Koyal: "Hindi ear is ..., not Koyal" / "no Hindi ear":** the image was built without Koyal's files
  (`models\koyal-hi-120m-onnx`). The models are copied into the image when it is built, so put the files back
  and **rebuild** (no internet needed). From the repo folder:
  `Expand-Archive "$env:USERPROFILE\Desktop\koyal-hi-120m-onnx.zip" -DestinationPath models -Force`
  (this makes `models\koyal-hi-120m-onnx\`; Windows "Extract All" would nest it one folder too deep), then
  `docker compose -f docker-compose.yml -f docker-compose.gpu.yml build`, then start.ps1. The Desktop zip is the
  official one (checked 6 Dec: same size and SHA-256 as `server/fetch_models.py` expects). With internet, a
  rebuild also downloads it from Cloudflare R2 (`KOYAL_ZIP_URL`). Without Koyal, Hindi answers fall back to
  Whisper: slower and less accurate, but the exam still works.

## Microphone and sound
- **Chrome/Edge asks for the mic:** Allow. Blocked earlier: click the lock icon in the address bar,
  Microphone = Allow, reload.
- **Kalam cannot hear / hears the room:** setup step 04 picks the mic and the speaker. Choose the headset.
  A loud room (a GPU fan, a crowd): use key mode (hold Space to send), never wait for silence.
- **No sound from Kalam:** the speaker picker in setup step 04; the system volume; a headset unplugged mid-exam
  pauses the exam: plug it back and press Resume.
- **Kalam said "माइक एक पल के लिए रुक गया था":** the laptop's audio device stopped for a moment and Kalam
  restarted it by itself (a few seconds); she says her last words again. Often: Bluetooth or a loose USB headset.
  If it cannot restart, the exam pauses with "माइक नहीं मिल रहा": fix the headset (or pick another mic), Resume.

## In the exam
- **A word is wrong in the read-back:** say "<wrong word> नहीं <right word>" ("भाव नहीं भाप"), or "galat"
  and say the line again.
- **The page looks stuck:** Esc pauses (invigilator). Still stuck: reload (F5). Home then shows **Continue the
  exam**: press Space. Same session, every saved line, her question and the minutes she had left.
- **The browser crashed / the laptop restarted:** start the app (start.ps1), open http://localhost:8790 on the
  same laptop, press Space on **Continue the exam**. **New exam** (top right) drops it instead.
- **Old page after an update:** Ctrl+Shift+R (hard reload).

## Room mode (other laptops or phones on the same Wi-Fi)
- Set a teacher PIN, then in `.env`: `APP_BIND=0.0.0.0`, `APP_TLS=1`, `APP_HOSTS=<this laptop's IPv4 from ipconfig>`.
  `docker compose up -d`. Other devices open **https://<that address>:8790**, Advanced -> Proceed once, allow the mic.
- **No microphone on the other device:** it opened http://, not https://. Or the address changed (new Wi-Fi):
  update `APP_HOSTS` and restart; the certificate is made again for the new address.
- **check.ps1 says "room mode is on but no teacher PIN is set":** on this laptop open Teacher -> Teacher PIN and
  set one (anyone on the Wi-Fi could otherwise open the papers and every answer book). Or leave room mode: remove
  the three lines from `.env` and `docker compose up -d`.
- **start.ps1 says "Port 8790 is not free yet":** Docker still holds the port for a few seconds after a restart; it
  tries again by itself (6 times). Still failing: `docker compose down`, wait 10 s, run start.ps1 again.
- **The other device cannot reach the laptop:** both on the same Wi-Fi; Windows Firewall: allow Docker on private
  networks. Venue Wi-Fi often blocks device-to-device traffic: use your own phone hotspot or router.

## Data
- Answer books and recordings live in the Docker volume `apni-kalam_kalam-data` (`/data/sessions`).
  `docker compose down` keeps them; only `docker compose down -v` deletes them. Never use `-v` at a demo.
