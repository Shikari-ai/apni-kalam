# If something breaks at a demo: what to do

Start everything: `powershell -ExecutionPolicy Bypass -File tools\finale\start.ps1`
Check everything: `powershell -ExecutionPolicy Bypass -File tools\finale\check.ps1`

The app itself needs **no internet** once the Docker images are built. Build them at home
(`docker compose -f docker-compose.yml -f docker-compose.gpu.yml build`), not on venue Wi-Fi.
A phone hotspot is still worth having for anything that does need the network.

## Docker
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
  `start.ps1 -Cpu`. It works on any laptop; Hindi is slower (about 7 s a line) and less accurate.
- **GPU hot (over 83 C):** lift the laptop for airflow, close other GPU programs, let it cool.

## Microphone and sound
- **Chrome/Edge asks for the mic:** Allow. Blocked earlier: click the lock icon in the address bar,
  Microphone = Allow, reload.
- **Kalam cannot hear / hears the room:** setup step 04 picks the mic and the speaker. Choose the headset.
  A loud room (a GPU fan, a crowd): use key mode (hold Space to send), never wait for silence.
- **No sound from Kalam:** the speaker picker in setup step 04; the system volume; a headset unplugged mid-exam
  pauses the exam: plug it back and press Resume.

## In the exam
- **A word is wrong in the read-back:** say "<wrong word> नहीं <right word>" ("भाव नहीं भाप"), or "galat"
  and say the line again.
- **The page looks stuck:** Esc pauses (invigilator). Reload keeps every saved line: the answer book is
  on disk from the moment she says "sahi hai".
- **Old page after an update:** Ctrl+Shift+R (hard reload).

## Data
- Answer books and recordings live in the Docker volume `apni-kalam_kalam-data` (`/data/sessions`).
  `docker compose down` keeps them; only `docker compose down -v` deletes them. Never use `-v` at a demo.
